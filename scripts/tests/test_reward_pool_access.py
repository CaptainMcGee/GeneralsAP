"""Actual AP CollectionState, synthetic camps and unqualified test-only openings."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
import copy
import importlib
from dataclasses import replace
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from test_foundry_content import c, fixtures, Route
from test_foundry_ap_state import MultiWorld, CollectionState, Location
from _foundry_offline.permanent_rewards import RewardPolicy, PoolMismatch
from _foundry_offline.reward_pool import plan_pool
from _foundry_offline.rules import install_foundry_camp_rules
from _foundry_offline import reward_openings as openings
from _foundry_offline import items
from _foundry_offline.individual_unit_catalog import UNITS


def bundle_with_count(count=6):
    args=list(fixtures())
    args[0]['unitBuildRules'][0]['sourceUnlockGroupIds']=['Shared_RocketInfantry']
    args[0]['clusters'][0]['enemyUnits'][0]['count']=count
    args[0]['clusterAccessRules'][0]['enemyUnits'][0]['count']=count
    for trial in args[1]['recommendations'][0]['trials']:trial['defenderCount']=count
    args[1]['recommendations'][0]['defenderCount']=count
    return c.compile_content(*args)[0]


class RewardPoolAccessTests(unittest.TestCase):
    def test_cosmetic_aliases_keep_build_rules_but_conflicting_aliases_stop(self):
        from _foundry_offline.reward_access import unit_access
        bundle=bundle_with_count()
        alias=copy.deepcopy(bundle['authoredSource']['unitBuildRules'][0])
        alias.update(unitId='cosmetic-alias',displayName='Different display name')
        bundle['authoredSource']['unitBuildRules'].append(alias)
        p=replace(RewardPolicy(),unit_unlock_mode='individual_general')
        self.assertTrue(callable(unit_access(bundle,p)))
        alias['allRequiredItemIds'].append('Shared_StrategyBuildings')
        with self.assertRaisesRegex(ValueError,'Ambiguous'):unit_access(bundle,p)

    def test_generated_readers_match_protected_current_profile(self):
        import json,re
        from archipelago_build_foundry import REPO
        expected=json.loads((REPO/'Data/Archipelago/contracts/foundry_combat_profile.json').read_text())
        native=(REPO/'GeneralsMD/Code/GameEngine/Include/GameLogic/FoundryCombatProfile.h').read_text()
        managed=(REPO/'tools/bridge/GeneralsAPBridge/FoundryProfile.g.cs').read_text()
        self.assertIn(expected['combatProfileHash'],native);self.assertIn(expected['combatProfileHash'],managed)
        self.assertEqual(json.loads(''.join(re.findall(r'R"foundry\((.*?)\)foundry"',native,re.S))),expected['profile'])
        literal=re.search(r'internal const string Json = (".*");',managed)[1]
        self.assertEqual(json.loads(json.loads(literal)),expected['profile'])

    def fit(self, policy=RewardPolicy(), mode='earned', before=None):
        try:plan_pool(bundle_with_count(),policy,(0,3,6),mode,before)
        except PoolMismatch as error:count=error.report['itemCount']-7
        else:count=6
        return bundle_with_count(count)

    def test_exact_counts_caps_ids_and_no_cash_filler(self):
        for mode in ('grouped','individual_general'):
            p=replace(RewardPolicy(),unit_unlock_mode=mode)
            bundle=self.fit(p);before=copy.deepcopy(bundle)
            pool,report=plan_pool(bundle,p,(0,3,6))
            self.assertEqual(len(pool),7+sum(len(camp['units']) for camp in bundle['camps']))
            self.assertEqual(report['difference'],0);self.assertEqual(bundle,before)
            self.assertNotIn('Supply Cache',pool)
            self.assertEqual(pool.count('Vehicle Discount'),2)
            self.assertEqual(pool.count('Progressive Production'),4)
            self.assertTrue(report['rewardPolicy']['vehicle_discount_enabled'])
            self.assertTrue(report['rewardPolicy']['production_enabled'])
            self.assertEqual(pool.count('Progressive Starting Money'),8)
            self.assertEqual(report['classifications']['Progressive Starting Money'],'useful')
            if mode=='individual_general':
                expected={r[4] for r in UNITS if r[3] in (0,3,6)}
                self.assertEqual({name for name in pool if name.startswith('Unit: ')},expected)
                self.assertNotIn('Shared Rocket Infantry',pool)
            self.assertTrue(all(items.ITEM_NAME_TO_ID[name] for name in pool))
            with self.assertRaises(PoolMismatch):plan_pool(bundle_with_count(1),p,(0,3,6))
            with self.assertRaises(PoolMismatch):plan_pool(bundle_with_count(99),p,(0,3,6))

    def test_starting_inventory_disables_dead_copies_and_wrong_routes(self):
        p=RewardPolicy();before={'Progressive Starting Money':3,'Shared Rocket Infantry':1}
        bundle=self.fit(p,before=before);pool,report=plan_pool(bundle,p,(0,3,6),precollected=before)
        self.assertEqual(pool.count('Progressive Starting Money'),5)
        self.assertNotIn('Shared Rocket Infantry',pool)
        for bad in ({'Supply Cache':1},{'Building Repairs':1},{'Vehicle Discount':1},{'Progressive Production':1},{'Progressive Starting Money':9},{'Radar Interference Trap':1},
                    {'Unknown':1},{'Progressive Starting Money':True},['Progressive Starting Money']):
            with self.assertRaises(ValueError):plan_pool(bundle,p,(0,3,6),precollected=bad)
        p=replace(p,unit_unlock_mode='individual_general')
        wrong=next(r[4] for r in UNITS if r[3]==4)
        with self.assertRaises(ValueError):plan_pool(self.fit(p),p,(0,3,6),precollected={wrong:1})

    def test_historical_preset_is_readable_but_cannot_generate_retired_rewards(self):
        from _foundry_offline import authoring_playtest as old
        self.assertEqual(old.OPTIONAL_ITEMS.count('Building Repairs'),2)
        with self.assertRaisesRegex(PoolMismatch,'Historical 31-check') as caught:
            plan_pool(self.fit(),RewardPolicy(),(0,3,6),'shuffled_optional',authoring_playtest=True)
        self.assertEqual(caught.exception.report['retiredItems'],['Building Repairs'])
        self.assertNotIn('Building Repairs',caught.exception.report['counts'])

    def test_optional_promotions_stay_useful_and_traps_bounded(self):
        p=replace(RewardPolicy(),trap_percent=5)
        # Exact accounting includes trap slots; find a supported finite count.
        supported=[]
        for count in range(1,99):
            try:
                bundle=bundle_with_count(count);pool,report=plan_pool(bundle,p,(0,3,6),'shuffled_optional')
                supported.append((pool,report))
                break
            except PoolMismatch:continue
        self.assertTrue(supported)
        pool,report=supported[0]
        from _foundry_offline.optional_promotions import BY_ITEM
        self.assertTrue(all(report['classifications'][n]=='useful' for n in pool if n in BY_ITEM))
        self.assertEqual(report['trapCount'],sum(report['classifications'][n]=='trap' for n in pool))
        self.assertLessEqual(report['trapCount'],len(pool)*.1)

    def harness(self,bundle,p):
        option=importlib.import_module('_foundry_offline.options')
        from _foundry_offline.reward_options import UnitUnlockMode
        options=SimpleNamespace(reward_mode=option.RewardMode(1),unit_unlock_mode=UnitUnlockMode(2),general_promotions=option.GeneralPromotions(0))
        locations={f'Cluster Unit - Air Force General c00 u{r["unitKey"][1:]}':Location(1,address=r['apLocationId']) for r in bundle['camps'][0]['units']}
        class World:
            player=1;game=c.GAME_NAME;starter_generals=(0,3,6);uses_foundry=True
            def require_foundry_content(self):return bundle
            def get_location(self,name):return locations[name]
        world=World();world.options=options
        multi=MultiWorld(1);multi.worlds[1]=world
        install_foundry_camp_rules(world,bundle)
        return next(iter(locations.values())).access_rule,CollectionState(multi),world

    def test_individual_permission_does_not_bypass_tech_facility_or_promotion(self):
        args=list(fixtures());unit=args[0]['unitBuildRules'][0]
        unit['sourceUnlockGroupIds']=['Shared_RocketInfantry']
        unit['allRequiredItemIds']=['Shared_RocketInfantry','Shared_WarFactoriesArmsDealers','Shared_StrategyBuildings']
        unit['sourceBuildFacts']['paths'][0]['requirements']={'all':[{'item':key} for key in unit['allRequiredItemIds']]}
        bundle=c.compile_content(*args)[0];p=replace(RewardPolicy(),unit_unlock_mode='individual_general')
        rule,state,world=self.harness(bundle,p)
        for name in ('Shared Rocket Infantry','Progressive Starting Money','Progressive Production'):
            state.prog_items[1][name]=100
        self.assertFalse(rule(state))
        exact=next(r for r in UNITS if r[2]=='Tank_ChinaInfantryTankHunter')
        state.prog_items[1][exact[4]]=1;self.assertFalse(rule(state))
        state.prog_items[1]['Shared War Factories and Arms Dealers']=1;self.assertFalse(rule(state))
        state.prog_items[1]['Shared Strategy Buildings']=1;self.assertTrue(rule(state))
        state.prog_items[1][exact[4]]=0
        wrong=next(r for r in UNITS if r[3]==4);state.prog_items[1][wrong[4]]=1
        self.assertFalse(rule(state))
        unit['sourceBuildFacts']['paths'][0]['requirements']['all'].append({'science':'SCIENCE_Unknown'})
        bundle=c.compile_content(*args)[0];rule,state,world=self.harness(bundle,p)
        for name in (exact[4],'Shared War Factories and Arms Dealers','Shared Strategy Buildings'):
            state.prog_items[1][name]=1
        self.assertFalse(rule(state))

    def test_only_trusted_openings_can_make_money_and_production_required(self):
        bundle=self.fit();p=RewardPolicy()
        row=openings.Opening('air_force','tank','SYNTHETIC-ONLY',bundle['sourceHash'],1000,2500,25,('Shared_WarFactoriesArmsDealers',))
        with patch.object(openings,'PROVEN_OPENINGS',(row,)):
            with self.assertRaises(ValueError):openings.progression_families(bundle,p,(0,3,6))
            with patch.object(openings,'QUALIFIED_OPENING_REFS',frozenset({'SYNTHETIC-ONLY'})):
                self.assertEqual(openings.progression_families(bundle,p,(0,3,6)),{'starting_money','production'})
                pool,report=plan_pool(bundle,p,(0,3,6))
                self.assertEqual(report['classifications']['Progressive Starting Money'],'progression')
                owned={'Shared_WarFactoriesArmsDealers':1,'Progressive Starting Money':2,'Progressive Production':1}
                has=lambda key,player:owned.get(key,0)>0;count=lambda key,player:owned.get(key,0)
                route=Route('China','Tank')
                self.assertFalse(openings.access(bundle,p,'air_force',route,has,count,1))
                owned['Progressive Starting Money']=3
                self.assertTrue(openings.access(bundle,p,'air_force',route,has,count,1))
                owned['Progressive Production']=0
                self.assertFalse(openings.access(bundle,p,'air_force',route,has,count,1))
        self.assertEqual(openings.PROVEN_OPENINGS,())


if __name__=='__main__':unittest.main()
