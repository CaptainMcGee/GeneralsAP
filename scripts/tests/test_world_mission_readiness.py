"""Real source/AP-state checks. Provisional accounting is not gameplay proof."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace
import unittest

from archipelago_build_foundry import REPO, read
from archipelago_prepare_world_missions import prepare, stock_for
from test_foundry_content import c, Route
from test_foundry_ap_state import MultiWorld, CollectionState
from _foundry_offline import mission_readiness as m
from _foundry_offline.permanent_rewards import RewardPolicy
from _foundry_offline.reinforcements import policy as reinforcement_policy
from _foundry_offline.reward_access import state_has
from _foundry_offline.foundry_source import GENERAL_ROUTES

BASE=REPO/'build/archipelago'
INPUTS=(BASE/'mission-readiness-20261116-a/proposals-g/content.provisional.json',
    BASE/'mission-world-readiness-20261116-a/native-ledger-r2.json',
    BASE/'mission-openings-20261031-a/source-audit-final.json',
    BASE/'mission-readiness-v2-20261109-a/content/decoded-mission-sources.json',
    BASE/'mission-openings-20261031-a/terrain-survey-final.json')


@unittest.skipUnless(all(p.is_file() for p in INPUTS),'Local reviewed source artifacts required')
class WorldMissionReadinessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs=[read(p) for p in INPUTS]
        cls.bundle,cls.report=prepare(*cls.inputs)
        cls.policy=replace(RewardPolicy(),initial_cash=5000)
        cls.reinforcements=reinforcement_policy((0,3,6))

    def state(self,case):
        multi=MultiWorld(1);multi.worlds[1]=SimpleNamespace(game=c.GAME_NAME)
        state=CollectionState(multi)
        for n,count in case['declaredInventory'].items():state.prog_items[1][n]=count
        return state

    def check(self,case,state,stage='win',route=None,reinforcements=True,policy=None):
        return m.readiness(self.bundle,policy or self.policy,case['mapKey'],stage,
            route or Route(*GENERAL_ROUTES[case['general']],native_science_has=lambda _:False),
            state_has(state),state.count,1,reinforcement_policy=self.reinforcements if reinforcements else None)

    def test_funded_sources_cover_eight_maps_without_changing_authored_logic_or_camps(self):
        self.assertEqual({r['mapKey'] for r in self.report['cases']},
            {'air_force','laser','superweapon','tank','nuke','toxin','stealth','boss'})
        self.assertEqual(self.bundle['authoredSource'],self.inputs[0]['authoredSource'])
        self.assertEqual(self.bundle['camps'],self.inputs[0]['camps'])
        self.assertEqual(self.bundle['identityRegistry'],self.inputs[0]['identityRegistry'])
        self.assertEqual(sum(len(camp['units']) for camp in self.bundle['camps']),24)
        self.assertEqual(prepare(*self.inputs),(self.bundle,self.report))
        self.assertEqual(self.report['initialCash'], self.policy.initial_cash)
        self.assertEqual(self.bundle['missionRules']['reviewedInitialCash'], self.policy.initial_cash)
        c.validate_bundle(self.bundle)

    def test_tank_medium_uses_same_general_production_permissions(self):
        from _foundry_offline.authoring_playtest import camp_access
        from _foundry_offline.item_groups import ITEM_BINDINGS
        from _foundry_offline.roster_scope import item_name
        from roster_fixtures import scope_policy

        case = next(row for row in self.report['cases'] if row['planId'] == 'tank-toxin-infantry-to-vehicles')
        camp = next(camp for camp in self.bundle['camps'] if camp['clusterId'] == 'rocket_tank_hold_medium')
        route = Route(*GENERAL_ROUTES['toxin'], native_science_has=lambda _: False)
        scoped = scope_policy(units='grouped_per_general')
        scoped_policy = replace(self.policy, unit_unlock_mode='grouped_per_general')

        def scoped_inventory(general):
            inventory = {}
            for name, count in case['declaredInventory'].items():
                scoped_name = item_name(name, scoped, general)
                inventory[ITEM_BINDINGS.get(scoped_name, (scoped_name,))[0]] = count
            return inventory

        def access(inventory, policy, scope):
            state = self.state({'declaredInventory': inventory})
            return camp_access(self.bundle, camp, policy, state_has(state), 1, [route],
                               count=state.count, scope_policy=scope)

        self.assertTrue(access(case['declaredInventory'], self.policy, None))
        toxin = scoped_inventory(6)
        # The archived three-camp layout has only its authored-count review.
        self.assertFalse(access(toxin, scoped_policy, scoped))
        self.assertFalse(access(toxin, scoped_policy, None))
        self.assertFalse(access(toxin, self.policy, None))

        factory = 'Shared War Factories and Arms Dealers'
        self.assertIn(factory, case['declaredInventory'])
        without_factory = {name: count for name, count in case['declaredInventory'].items() if name != factory}
        self.assertFalse(access(without_factory, self.policy, None))

    def test_actual_ap_state_replays_every_declared_approach(self):
        from _foundry_offline.items import ITEM_NAME_TO_ID
        for case in self.report['cases']:
            self.assertLessEqual(set(case['declaredInventory']),ITEM_NAME_TO_ID.keys())
            state=self.state(case)
            for stage in m.STAGES:
                result=self.check(case,state,stage)
                expected='unresolved' if stage in ('hold','win') and case['mapKey'] in ('superweapon','boss') else 'supported'
                self.assertEqual(result['status'],expected,(case['planId'],stage,result))
                self.assertFalse(result.get('gameplayQualified',False))
            self.assertNotEqual(self.check(case,state,route=Route('USA','Laser'))['status'],'supported')

    def test_player_file_matches_current_cash_and_historical_packages_keep_their_start(self):
        import yaml
        from _foundry_offline import authoring_playtest

        document = yaml.safe_load((REPO / 'Data/Archipelago/Authored-Playtest.yaml').read_text('utf-8'))
        options = document[document['game']]
        self.assertEqual(options['content_mode'], 'authored_playtest')
        self.assertEqual(options['initial_cash'], 5000)
        current = replace(self.policy, initial_cash=options['initial_cash'])
        historical = replace(current, initial_cash=3000)
        rules = dict(self.bundle['missionRules'])
        world = SimpleNamespace(starter_generals=(0, 3, 6),
                                options=SimpleNamespace(start_inventory=SimpleNamespace(value={})),
                                require_foundry_content=lambda: dict(self.bundle, missionRules=rules))
        authoring_playtest.validate(world, current)
        with self.assertRaisesRegex(ValueError, r'\$5000'):
            authoring_playtest.validate(world, historical)
        del rules['reviewedInitialCash']
        authoring_playtest.validate(world, historical)
        with self.assertRaisesRegex(ValueError, r'\$3000'):
            authoring_playtest.validate(world, current)
        rules['reviewedInitialCash'] = 4500
        with self.assertRaisesRegex(ValueError, 'Unknown authored playtest starting cash'):
            authoring_playtest.validate(world, replace(current, initial_cash=4500))

    def test_missing_income_superweapon_or_detection_permissions_block_only_relevant_routes(self):
        for case in self.report['cases']:
            if case['general']!='toxin' or case['mapKey']=='tank':continue
            for name in ('Income Buildings','Shared Strategy Buildings'):
                state=self.state(case);state.prog_items[1][name]=0
                state.prog_items[1]['Progressive Starting Money']=8
                self.assertNotEqual(self.check(case,state,'hold')['status'],'supported',(case['planId'],name))
            if case['mapKey'] not in ('superweapon','boss'):
                state=self.state(case);state.prog_items[1]['Shared Artillery']=0
                self.assertNotEqual(self.check(case,state)['status'],'supported')
            if case['mapKey'] in ('superweapon','boss'):
                state=self.state(case);state.prog_items[1]['Superweapon Buildings']=0
                self.assertEqual(self.check(case,state,'opening')['status'],'supported')
                self.assertNotEqual(self.check(case,state)['status'],'supported')
            if case['mapKey']=='stealth':
                state=self.state(case);state.prog_items[1]['Upgrade Radar']=0
                self.assertNotEqual(self.check(case,state)['status'],'supported')

    def test_reinforcement_inventory_is_not_invented_or_paid_for_by_cash(self):
        for case in self.report['cases']:
            if case['mapKey']=='tank':continue
            state=self.state(case)
            self.assertNotEqual(self.check(case,state,'opening',reinforcements=False)['status'],'supported')
            for name in list(case['declaredInventory']):
                if not name.startswith('Starting '):continue
                count=state.prog_items[1][name];state.prog_items[1][name]=0
                state.prog_items[1]['Progressive Starting Money']=8
                self.assertNotEqual(self.check(case,state,'opening')['status'],'supported')
                state.prog_items[1][name]=count

    def test_superweapon_setup_does_not_leak_back_into_hold(self):
        for key in ('superweapon','boss'):
            plan=next(p for p in self.bundle['missionRules']['plans'] if p['mapKey']==key)
            self.assertNotIn('Chem_GLAScudStorm',plan['sustain']['defense'])
            hold=next(i for i,a in enumerate(plan['actions']) if a.get('stage')=='hold')
            storms=[i for i,a in enumerate(plan['actions']) if a.get('template')=='Chem_GLAScudStorm']
            self.assertTrue(all(i>hold for i in storms))
            self.assertEqual(sum(a.get('durationFrames',0) for a in plan['actions']),3*360*30)

    def test_paid_air_force_tank_thresholds_use_only_the_same_generals_inventory(self):
        case = next(row for row in self.report['cases'] if row['planId'] == 'tank-air-force-paid')
        state = self.state(case)
        items = state.prog_items[1]
        items.clear()
        # These three group unlocks provide MDs, Humvees/ambulances and their factory.
        for name in ('Shared Rocket Infantry', 'Shared Infantry Vehicles', 'Shared War Factories and Arms Dealers'):
            items[name] = 1
        hold = self.check(case, state, 'hold', reinforcements=False)
        self.assertEqual(hold['planId'], 'tank-air-force-paid', hold)
        self.assertEqual(hold['status'], 'supported', hold)
        self.assertFalse(hold['gameplayQualified'])
        self.assertNotEqual(self.check(case, state, reinforcements=False)['status'], 'supported')
        for name in tuple(items):
            items[name] = 0
            self.assertNotEqual(self.check(case, state, 'hold', reinforcements=False)['status'], 'supported', name)
            items[name] = 1
        for name in ('Shared Artillery', 'Shared Strategy Buildings'):
            items[name] = 1
        self.assertEqual(self.check(case, state, reinforcements=False)['status'], 'supported')
        original_start = replace(self.policy, initial_cash=3000)
        self.assertNotEqual(self.check(case, state, reinforcements=False, policy=original_start)['status'], 'supported')
        items['Vehicle Discount'] = 1
        win = self.check(case, state, reinforcements=False)
        self.assertEqual(win['status'], 'supported', win)
        self.assertEqual(win['planId'], hold['planId'])
        self.assertEqual(win['stages']['win']['spent'], 27415)
        for name in ('Shared Artillery', 'Shared Strategy Buildings'):
            items[name] = 0
            self.assertEqual(self.check(case, state, 'hold', reinforcements=False)['status'], 'supported')
            self.assertNotEqual(self.check(case, state, reinforcements=False)['status'], 'supported')
            items[name] = 1

    def test_paid_tank_screen_preserves_original_force_losses_and_objectives(self):
        plans = {p['id']:p for p in self.bundle['missionRules']['plans']}
        paid = plans['tank-air-force-paid']
        original = plans['tank-air-force-reinforced']
        self.assertEqual(paid['startingReinforcements'], {})
        self.assertEqual(paid['objectives'], original['objectives'])
        self.assertEqual(paid['sustain'], original['sustain'])
        def losses_and_sortie(plan):
            return [a for a in plan['actions'] if a['kind'] in ('pressure', 'assign', 'objective')]
        self.assertEqual(losses_and_sortie(paid), losses_and_sortie(original))
        screen = next(i for i, a in enumerate(paid['actions']) if a.get('stage') == 'opening')
        purchases = Counter(a['template'] for a in paid['actions'][:screen] if a['kind'] == 'buy')
        self.assertEqual(purchases['AirF_AmericaInfantryMissileDefender'], 2)
        self.assertEqual(purchases['AirF_AmericaInfantryRanger'], 2)
        self.assertEqual(sum(purchases.values()), 7)  # Power, Supply Center, Barracks, four infantry.
        self.assertTrue(original['startingReinforcements'])

    def test_boss_stock_is_scripted_and_rounded_by_the_native_rule(self):
        row=next(r for r in self.inputs[2]['maps'] if r['mapKey']=='boss')
        self.assertEqual(stock_for(row)[1],19050)
        self.assertEqual(self.bundle['missionRules']['mechanics']['supplyStocks']['boss-home']['amount'],19050)

    def test_revised_pool_does_not_silently_grant_unoffered_reinforcements(self):
        from _foundry_offline.reward_pool import plan_pool
        with self.assertRaisesRegex(ValueError,'reinforcements absent'):
            plan_pool(self.bundle,self.policy,(0,3,6),'shuffled_optional',authoring_playtest=True)
        from _foundry_offline.foundry_missions import PROVEN_MISSION_ALTERNATIVES
        self.assertEqual(PROVEN_MISSION_ALTERNATIVES,())

    def test_paid_tank_plan_clears_unoffered_reinforcements_in_both_pool_paths(self):
        from _foundry_offline.permanent_rewards import PoolMismatch
        from _foundry_offline.reinforcements import BY_NAME
        from _foundry_offline.reward_pool import plan_pool

        bundle = deepcopy(self.bundle)
        pack = bundle['missionRules']
        pack['plans'] = [plan for plan in pack['plans'] if plan['mapKey'] == 'tank']
        pack['rulesHash'] = m.digest({k: v for k, v in pack.items() if k != 'rulesHash'})
        bundle['bundleHash'] = c.digest({k: v for k, v in bundle.items() if k != 'bundleHash'})
        pool, _ = plan_pool(bundle, self.policy, (0, 3, 6), 'shuffled_optional', authoring_playtest=True)
        self.assertEqual(len(pool), 31)
        self.assertFalse(set(pool) & BY_NAME.keys())
        # The full-world catalog has a separate, real check/item count constraint.
        with self.assertRaises(PoolMismatch) as error:
            plan_pool(bundle, self.policy, (0, 3, 6), 'shuffled_optional')
        self.assertFalse(error.exception.report['counts'].keys() & BY_NAME.keys())

    def test_cash_success_does_not_admit_unresolved_superweapon_operations(self):
        for key in ('superweapon','boss'):
            case=next(r for r in self.report['cases'] if r['mapKey']==key)
            self.assertEqual(case['stages']['win']['status'],'supported')
            self.assertEqual(self.check(case,self.state(case))['status'],'unresolved')
            plan=next(p for p in self.bundle['missionRules']['plans'] if p['mapKey']==key)
            self.assertIn('winDraft',plan)
            self.assertNotIn('win',plan['assessments'])
            self.assertIn('holdDraft',plan)
            self.assertEqual(self.check(case,self.state(case),'hold')['status'],'unresolved')


if __name__=='__main__':unittest.main()
