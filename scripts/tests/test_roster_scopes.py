"""Roster/pool/ownership/serialization checks; no real seed or game generation."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from copy import deepcopy
from dataclasses import replace
from itertools import product
from types import SimpleNamespace
import random
import unittest

from test_foundry_content import c,Route
import test_foundry_ap_state  # noqa: F401 - ensures real/stubbed AP BaseClasses before world imports
from roster_fixtures import bundle,reviewed_bundle,scope_policy,slot
from _foundry_offline import roster_scope as scope
from _foundry_offline import individual_units as units
from _foundry_offline.permanent_rewards import RewardPolicy,PoolMismatch
from _foundry_offline.reward_pool import plan_pool
from _foundry_offline.items import ITEM_NAME_TO_ID
from _foundry_offline.roster_catalog import CATALOG


class RosterScopeTests(unittest.TestCase):
    def test_all_catalog_ids_and_counts(self):
        self.assertEqual(len(ITEM_NAME_TO_ID),len(set(ITEM_NAME_TO_ID.values())))
        self.assertEqual(len(CATALOG['categories']),65)
        self.assertEqual(sum(r['copies'] for r in scope.upgrade_items(tuple(range(9)),'shared')),56)
        self.assertEqual(sum(r['copies'] for r in scope.upgrade_items(tuple(range(9)),'per_general')),138)
        self.assertEqual([len(units.selected_items(tuple(range(9)),m)) for m in ('grouped_per_general','individual_shared','individual_general')],[65,96,117])
        self.assertFalse(any(e['addonFamily'] for e in CATALOG['effects'] if e['native'].startswith('Upgrade_GLABombTruck')))

    def test_real_ap_state_does_not_borrow_another_generals_upgrade(self):
        from test_foundry_ap_state import MultiWorld,CollectionState
        from _foundry_offline.reward_access import state_has
        multi=MultiWorld(2)
        class World:game=c.GAME_NAME
        multi.worlds[1]=World();multi.worlds[2]=World();state=CollectionState(multi)
        laser=next(r for r in CATALOG['upgrades'] if r['general']==1 and r['family']=='Upgrade_AmericaCountermeasures')
        air=next(r for r in CATALOG['upgrades'] if r['general']==0 and r['family']=='Upgrade_AmericaCountermeasures')
        state.prog_items[1][laser['name']]=1;state.prog_items[2][air['name']]=1
        has=state_has(state);p=scope_policy(upgrades='per_general')
        self.assertFalse(scope.route_has(has,p,Route('USA','Air Force'))('Countermeasures',1))
        self.assertTrue(scope.route_has(has,p,Route('USA','Laser'))('Countermeasures',1))
        state.prog_items[1][air['name']]=1
        self.assertTrue(scope.route_has(has,p,Route('USA','Air Force'))('Countermeasures',1))
        self.assertFalse(scope.route_has(has,p,Route('China','Tank'))('Countermeasures',1))

    def test_yaml_values_and_native_campaign_restrictions(self):
        from _foundry_offline.options import GeneralRoster,UpgradeUnlockMode,CampsPerMission
        from _foundry_offline.reward_options import UnitUnlockMode
        from _foundry_offline.native_mission_routes import native_general_can_enter
        from _foundry_offline.production import GENERAL_KEYS
        from _foundry_offline.constants import MAP_SLOTS
        self.assertEqual(GeneralRoster.from_text('all_nine').value,1)
        self.assertEqual(UpgradeUnlockMode.from_text('per_general').value,1)
        self.assertEqual(UnitUnlockMode.from_text('grouped_per_general').value,3)
        self.assertEqual(CampsPerMission.from_text('authored').value,0)
        self.assertEqual(sum(native_general_can_enter(m,g) for m in MAP_SLOTS for g in GENERAL_KEYS),65)
        for n in (5,10):
            with self.assertRaises(Exception):CampsPerMission.from_any(n)

    def test_r2_r4_new_yaml_options_and_bounds(self):
        from _foundry_offline.options import (
            CampsPerMission, PairSpecificCamps, MedalsRequiredForBoss,
            CampCheckGranularity, TechBuildingCaptureChecks, PerGeneralVictories,
        )
        self.assertEqual(CampsPerMission.from_text('auto').value, 0)
        self.assertEqual(CampsPerMission.from_any(7).value, 7)
        self.assertEqual(PairSpecificCamps.default, 0)
        self.assertEqual(MedalsRequiredForBoss.default, 7)
        self.assertEqual(MedalsRequiredForBoss.from_any(4).value, 4)
        for bad_medals in (3, 8):
            with self.assertRaises(Exception): MedalsRequiredForBoss.from_any(bad_medals)
        self.assertEqual(CampCheckGranularity.from_text('auto').value, 0)
        self.assertEqual(CampCheckGranularity.from_text('per_unit').value, 1)
        self.assertEqual(CampCheckGranularity.from_text('per_camp').value, 2)
        self.assertEqual(TechBuildingCaptureChecks.default, 1)
        self.assertEqual(PerGeneralVictories.default, 0)

    def test_mission_item_mapping_keeps_exact_general_and_unavailable_items_blocked(self):
        p=scope_policy('grouped_per_general','per_general')
        pack={'mechanics':{'templates':{},'incomeSources':{}},'plans':[
            dict(general='tank',admittedPlaytest=True,unresolved=[],actions=[dict(kind='require_items',items=['Shared_RocketInfantry','Autoloader'])])]}
        expected={scope.item_name('Shared_RocketInfantry',p,3),scope.item_name('Autoloader',p,3)}
        self.assertEqual(scope.mission_items(pack,p,tuple(range(9))),expected)
        pack['plans'][0]['general']='infantry'
        with self.assertRaises(ValueError):scope.mission_items(pack,p,tuple(range(9)))

    def test_roster_policy_cannot_disappear_or_change_mid_generation(self):
        from _foundry_offline.world import GeneralsZHWorld
        options=SimpleNamespace(general_roster=SimpleNamespace(value=1),camps_per_mission=SimpleNamespace(value=6))
        world=object.__new__(GeneralsZHWorld);world.options=options
        first=world.scope_policy();world._locked_scope=deepcopy(first);world._scope_locked=True
        options.general_roster.value=0
        with self.assertRaises(ValueError):world.scope_policy()
        options.general_roster.value=1;options.camps_per_mission.value=7
        with self.assertRaises(ValueError):world.scope_policy()

    def test_offline_readiness_does_not_invent_placements_or_hide_pool_gaps(self):
        from archipelago_inspect_roster_readiness import inspect
        b=bundle(5);before=deepcopy(b)
        result=inspect(b,6)
        self.assertTrue(all(v['missing']==1 for v in result['placements'].values()))
        counts={(r['units'],r['upgrades']):r['catalogItemCeiling'] for r in result['choices']}
        self.assertEqual(counts[('grouped','shared')],262);self.assertEqual(counts[('individual_general','per_general')],452)
        self.assertEqual(b,before);self.assertFalse(result['generatedSeed']);self.assertFalse(result['gameLaunched'])

    def test_options_preserve_old_defaults_and_all_nine_does_not_roll_unused_starters(self):
        from _foundry_offline.options import select_starter_generals
        old=SimpleNamespace(**{k:SimpleNamespace(value=v) for k,v in dict(starting_generals_usa=0,starting_generals_china=3,starting_generals_gla=6).items()})
        self.assertIsNone(scope.from_options(old));self.assertEqual(select_starter_generals(old,random.Random(1)),(0,3,6))
        new=SimpleNamespace(general_roster=SimpleNamespace(value=1),camps_per_mission=SimpleNamespace(value=6))
        rng=random.Random(1);before=rng.getstate();self.assertEqual(select_starter_generals(new,rng),tuple(range(9)));self.assertEqual(rng.getstate(),before)
        for bad in (0,5,10,True):
            new.camps_per_mission.value=bad
            with self.assertRaises(ValueError):scope.from_options(new)

    def test_all_unit_research_roster_combinations_and_pool_mismatches(self):
        b=reviewed_bundle();before=deepcopy(b)
        # Exact counts for this fixture's build tree and explicit eight-copy starting-money policy.
        expected={'grouped':(243,325),'grouped_per_general':(304,386),'individual_shared':(335,417),'individual_general':(356,438)}
        for mode,upgrade,roster in product(scope.UNIT_MODES,('shared','per_general'),('one_per_faction','all_nine')):
            p=scope_policy(mode,upgrade,roster);selected=tuple(range(9)) if roster=='all_nine' else (0,3,6)
            active=scope.select_camps(b,p)
            with self.assertRaises(PoolMismatch) as caught:
                plan_pool(active,replace(RewardPolicy(),unit_unlock_mode=mode),selected,'shuffled_optional',scope_policy=p)
            # This synthetic build tree intentionally lacks the full native
            # catalog's optional facilities/categories. Do not invent them.
            if roster=='all_nine':self.assertEqual(caught.exception.report['itemCount'],expected[mode][upgrade=='per_general'])
            s=slot(mode,upgrade,roster)
            self.assertEqual(s['logicModel'],scope.MODEL);self.assertEqual(s['version'],3)
            self.assertEqual(len(s['starterGenerals']),len(selected))
            self.assertEqual(sum(len(c['units']) for m in s['maps'].values() for c in m['clusters']),384)
        self.assertEqual(b,before)

    def test_camp_selection_does_not_rename_relocate_or_renumber_roots(self):
        b=reviewed_bundle();p=scope_policy();a=scope.select_camps(b,p)
        shuffled=deepcopy(b);shuffled['camps'].reverse();shuffled['bundleHash']=c.digest({k:v for k,v in shuffled.items() if k!='bundleHash'})
        self.assertEqual(scope.select_camps(shuffled,p),a)
        original={r['clusterId']:r for r in b['camps']}
        self.assertTrue(all(r==original[r['clusterId']] for r in a['camps']))
        with self.assertRaisesRegex(ValueError,'only 5'):scope.select_camps(bundle(5),p)
        self.assertEqual(a['identityRegistry'],b['identityRegistry'])

    def test_general_category_keeps_building_tech_and_promotion_needs(self):
        from test_ap_free_upgrades import FreeUpgradeTests
        u=FreeUpgradeTests().unit('Tank_ChinaInfantryTankHunter','China','Tank')
        u['sourceUnlockGroupIds']=['Shared_RocketInfantry'];u['allRequiredItemIds']=['Shared_RocketInfantry','Shared_WarFactoriesArmsDealers']
        u['sourceBuildFacts']['paths'][0]['requirements']={'all':[{'item':n} for n in u['allRequiredItemIds']]}
        row=next(r for r in CATALOG['categories'] if r['general']==3 and r['category']=='Shared_RocketInfantry')
        owned={row['name'],'Shared_WarFactoriesArmsDealers'};has=lambda n,p:n in owned
        self.assertTrue(units.can_field(has,1,u,Route('China','Tank'),mode='grouped_per_general'))
        self.assertFalse(units.can_field(has,1,u,Route('China','Nuke'),mode='grouped_per_general'))
        owned.remove('Shared_WarFactoriesArmsDealers');self.assertFalse(units.can_field(has,1,u,Route('China','Tank'),mode='grouped_per_general'))
        owned.add('Shared_WarFactoriesArmsDealers');u['sourceBuildFacts']['paths'][0]['requirements']['all'].append({'science':'SCIENCE_Separate'})
        self.assertFalse(units.can_field(has,1,u,Route('China','Tank'),mode='grouped_per_general'))

    def test_native_variant_and_progressive_research_receipts(self):
        selected=tuple(range(9))
        rows=scope.upgrade_items(selected,'per_general')
        toxin=next(r for r in rows if r['family']=='Chem_Upgrade_GLAAnthraxGamma')
        self.assertEqual(len(scope.receipts([(0,toxin['id']),(1,toxin['id'])],selected,'per_general')),1)
        with self.assertRaises(ValueError):scope.receipts([(0,toxin['id'])],(0,3,8),'per_general')
        with self.assertRaises(ValueError):scope.receipts([(0,toxin['id']),(0,toxin['id'])],selected,'per_general')
        satellite=next(r for r in rows if r['general']==3 and r['copies']==2)
        result=scope.receipts([(2,satellite['id']),(4,satellite['id']),(8,satellite['id'])],selected,'per_general')
        self.assertEqual([r['sequence'] for r in result],[2,4]);self.assertTrue(result[-1]['groupId'].endswith('.level2'))
        self.assertTrue(any(e['native']=='Upgrade_Fanaticism' and e['general']==4 for e in CATALOG['effects']))
        self.assertFalse(scope.owned_upgrade(lambda *args:True,1,'tank','Chem_Upgrade_GLAAnthraxGamma','per_general'))


if __name__=='__main__':unittest.main()
