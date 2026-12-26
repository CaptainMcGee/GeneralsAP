"""Frozen v2 contract checks; synthetic arithmetic is not gameplay evidence."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from copy import deepcopy
from dataclasses import replace
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import test_mission_readiness as v1
from test_mission_readiness import fixture as v1_fixture, seal
from test_foundry_content import c, fixtures, Route
from _foundry_offline import mission_readiness as m
from _foundry_offline.permanent_rewards import RewardPolicy, REWARD_ITEMS


def fixture():
    pack, plan = v1_fixture()
    pack['schemaVersion'] = 2
    plan['assessments'] = {
        stage: {key: ['Synthetic reviewed estimate only'] for key in
                ('threats', 'defense', 'recovery', 'assumptions', 'sourceRefs')}
        for stage in m.STAGES
    }
    plan['assessments']['win']['objectiveMethod'] = 'Synthetic objective continuation'
    plan['assessments']['hold']['fundedRecoveryActionIds'] = ['investment']
    plan['actions'][2]['defense'] = {'builder': 1}
    return seal(pack), plan


def income_wait_fixture():
    pack, plan = fixture()
    plan['assessments'] = {'opening': plan['assessments']['opening']}
    pack['mechanics']['starts']['tank']['assets'] = dict(builder=1, supply=1, collector=1, factory=1)
    pack['mechanics']['templates']['tank'].update(cost=2200, workFrames=100)
    pack['mechanics']['incomeSources']['near'].update(
        amount=1500, stock=3000, periodFrames=100, firstDelayFrames=100, ratePercent=100)
    plan['actions'] = [dict(id='income', kind='income', source='near'),
        dict(id='first', kind='buy', template='tank'),
        dict(id='second', kind='buy', template='tank', after=['first']),
        dict(id='opening', kind='checkpoint', stage='opening', after=['second'], defense={'tank': 2})]
    return seal(pack), plan


class MissionReadinessV2Tests(unittest.TestCase):
    def run_plan(self, pack=None, plan=None, **kwargs):
        default_pack, default_plan = fixture()
        return v1.MissionReadinessTests.run_plan(
            self, pack or default_pack, plan or default_plan, **kwargs)

    def test_v2_validates_and_binds_bundle_without_changing_authored_source(self):
        bundle, _ = c.compile_content(*fixtures())
        before = deepcopy(bundle['authoredSource'])
        pack, _ = fixture()
        pack['sourceHash'] = bundle['sourceHash']
        bundle['missionRules'] = seal(pack)
        bundle['bundleHash'] = c.digest({k: v for k, v in bundle.items() if k != 'bundleHash'})
        c.validate_bundle(bundle)
        self.assertEqual(bundle['authoredSource'], before)

    def test_v1_evaluation_remains_unchanged(self):
        pack, plan = v1_fixture()
        self.assertEqual(self.run_plan(pack, plan)['status'], 'supported')
        plan['actions'] = [a for a in plan['actions'] if a['id'] != 'second']
        self.assertEqual(self.run_plan(pack, plan)['status'], 'unresolved')
        pack, plan = v1_fixture()
        plan['actions'][8].pop('purpose')
        self.assertIn('investment', self.run_plan(pack, plan)['reason'])

    def test_v2_does_not_require_two_waves_or_named_investment(self):
        pack, plan = fixture()
        plan.pop('investmentId')
        plan['pressureEpisodes'] = 9
        for action in plan['actions']:
            if action['kind'] == 'pressure':
                action['kind'] = 'wait'
        plan['actions'][next(i for i, a in enumerate(plan['actions'])
                             if a['id'] == 'investment')].pop('purpose')
        seal(pack)
        m.validate_rules(pack, 'synthetic')
        self.assertEqual(self.run_plan(pack, plan)['status'], 'supported')

    def test_assessments_are_required_only_through_requested_stage(self):
        for requested in m.STAGES:
            for missing in m.STAGES:
                with self.subTest(requested=requested, missing=missing):
                    pack, plan = fixture()
                    del plan['assessments'][missing]
                    seal(pack)
                    m.validate_rules(pack, 'synthetic')
                    result = self.run_plan(pack, plan, stage=requested)
                    expected = ('unresolved' if m.STAGES.index(missing) <=
                                m.STAGES.index(requested) else 'supported')
                    self.assertEqual(result['status'], expected)

    def test_missing_assessments_and_explicit_unresolved_never_support(self):
        pack, plan = fixture()
        plan.pop('assessments')
        seal(pack)
        m.validate_rules(pack, 'synthetic')
        for stage in m.STAGES:
            self.assertEqual(self.run_plan(pack, plan, stage=stage)['status'], 'unresolved')
        pack, plan = fixture()
        plan['unresolved'] = ['Unreviewed approach']
        self.assertEqual(self.run_plan(pack, plan)['status'], 'unresolved')

    def test_malformed_assessment_containers_fail_validation(self):
        for value in (None, [], '', True):
            pack, plan = fixture()
            plan['assessments'] = value
            seal(pack)
            with self.subTest(value=value), self.assertRaises(ValueError):
                m.validate_rules(pack, 'synthetic')

    def test_supplied_assessment_fields_are_nonempty_string_lists(self):
        for stage in m.STAGES:
            for key in ('threats', 'defense', 'recovery', 'assumptions', 'sourceRefs'):
                for value in (None, [], '', [''], ['   '], [3], [True]):
                    pack, plan = fixture()
                    plan['assessments'][stage][key] = value
                    seal(pack)
                    with self.subTest(stage=stage, key=key, value=value), self.assertRaises(ValueError):
                        m.validate_rules(pack, 'synthetic')
                pack, plan = fixture()
                del plan['assessments'][stage][key]
                seal(pack)
                with self.subTest(stage=stage, missing=key), self.assertRaises(ValueError):
                    m.validate_rules(pack, 'synthetic')

    def test_win_requires_a_nonempty_objective_method(self):
        for value in (None, '', '   ', [], True):
            pack, plan = fixture()
            plan['assessments']['win']['objectiveMethod'] = value
            seal(pack)
            with self.subTest(value=value), self.assertRaises(ValueError):
                m.validate_rules(pack, 'synthetic')
        pack, plan = fixture()
        del plan['assessments']['win']['objectiveMethod']
        seal(pack)
        with self.assertRaises(ValueError):
            m.validate_rules(pack, 'synthetic')

    def test_hashes_and_unsupported_versions_still_fail_closed(self):
        for version in (3, True, 2.0):
            pack, _ = fixture()
            pack['schemaVersion'] = version
            seal(pack)
            with self.assertRaises(ValueError):
                m.validate_rules(pack, 'synthetic')
        pack, plan = fixture()
        plan['assessments']['opening']['threats'].append('Changed without resealing')
        with self.assertRaises(ValueError):
            m.validate_rules(pack, 'synthetic')

    def test_v2_keeps_one_wallet_and_real_losses(self):
        result = self.run_plan()
        self.assertEqual(result['status'], 'supported')
        self.assertEqual(result['stages']['win']['spent'], 4200)
        self.assertEqual(result['stages']['win']['bank'],
                         3000 + result['stages']['win']['income'] - 4200)
        self.assertFalse(result['gameplayQualified'])
        pack, plan = fixture()
        pack['mechanics']['templates']['factory']['cost'] = 2900
        self.assertEqual(self.run_plan(pack, plan)['status'], 'rejected')

    def test_v2_preserves_inventory_prerequisites_and_promotions(self):
        self.assertEqual(self.run_plan(field=False)['status'], 'rejected')
        pack, plan = fixture()
        plan['actions'][4]['sciences'] = ['SCIENCE_Test']
        self.assertIn('promotion', self.run_plan(pack, plan)['reason'])
        self.assertEqual(self.run_plan(pack, plan, science=True)['status'], 'supported')
        pack, plan = fixture()
        pack['mechanics']['templates']['tank']['requires'] = ['airfield']
        self.assertIn('Physical prerequisite', self.run_plan(pack, plan)['reason'])

    def test_v2_preserves_collectors_builders_and_finite_income(self):
        pack, plan = fixture()
        pack['mechanics']['incomeSources']['near']['collectors'] = {'builder': 1}
        self.assertEqual(self.run_plan(pack, plan)['status'], 'rejected')
        pack, plan = fixture()
        plan['actions'][5].update(losses={'collector': 1}, lossRole='income:near')
        self.assertIn('collector', self.run_plan(pack, plan)['reason'])
        pack, plan = fixture()
        plan['actions'].insert(2, dict(id='duplicate', kind='income', source='near'))
        self.assertEqual(self.run_plan(pack, plan)['status'], 'unresolved')

    def test_v2_preserves_queue_deadlines(self):
        pack, plan = fixture()
        pack['mechanics']['starts']['tank']['assets']['factory'] = 1
        pack['mechanics']['templates']['tank']['workFrames'] = 4800
        plan['actions'] = [dict(id='army', kind='buy', template='tank', count=2),
                           dict(id='opening', kind='checkpoint', stage='opening',
                                atFrame=4350, defense={'tank': 2})]
        self.assertEqual(self.run_plan(pack, plan, counts={'Progressive Production': 1},
                                       stage='opening')['status'], 'rejected')

    def test_v2_preserves_stages_objectives_and_home_attack_accounting(self):
        for removed in ('opening', 'hold', 'base'):
            pack, plan = fixture()
            plan['actions'] = [a for a in plan['actions'] if a['id'] != removed]
            self.assertNotEqual(self.run_plan(pack, plan)['status'], 'supported')
        pack, plan = fixture()
        plan['actions'][10]['count'] = 3
        self.assertIn('home force', self.run_plan(pack, plan)['reason'])

    def test_v2_requires_physical_opening_and_hold_defense(self):
        for stage in ('opening', 'hold'):
            for defense in (None, {}):
                pack, plan = fixture()
                action = next(a for a in plan['actions'] if a.get('stage') == stage)
                if defense is None:
                    action.pop('defense')
                else:
                    action['defense'] = defense
                with self.subTest(stage=stage, defense=defense), self.assertRaises(ValueError):
                    self.run_plan(pack, plan)

    def test_v2_requires_home_defense_or_sourced_resolution(self):
        pack, plan = fixture()
        objective = next(a for a in plan['actions'] if a['kind'] == 'objective')
        objective.pop('homeDefense')
        with self.assertRaises(ValueError):
            self.run_plan(pack, plan)
        objective['homeDefense'] = {}
        with self.assertRaises(ValueError):
            self.run_plan(pack, plan)
        objective['homeThreatResolution'] = 'Synthetic cleared home approach; sourceRef synthetic'
        self.assertEqual(self.run_plan(pack, plan)['status'], 'supported')

    def test_v2_prose_alone_cannot_claim_funded_recovery(self):
        pack, plan = fixture()
        del plan['assessments']['hold']['fundedRecoveryActionIds']
        self.assertEqual(self.run_plan(pack, plan)['status'], 'unresolved')
        hold = next(a for a in plan['actions'] if a.get('stage') == 'hold')
        hold['buffer'] = 100
        self.assertEqual(self.run_plan(pack, plan)['status'], 'supported')
        hold['buffer'] = 100000
        self.assertEqual(self.run_plan(pack, plan)['status'], 'rejected')

    def test_v2_recovery_action_must_be_paid_and_completed(self):
        for recovery in ('opening', 'win', 'nonexistent'):
            pack, plan = fixture()
            plan['assessments']['hold']['fundedRecoveryActionIds'] = [recovery]
            seal(pack)
            with self.subTest(recovery=recovery), self.assertRaises(ValueError):
                m.validate_rules(pack, 'synthetic')
        pack, plan = fixture()
        plan['assessments']['hold']['fundedRecoveryActionIds'] = ['investment']
        pack['mechanics']['templates']['tank']['cost'] = 0
        self.assertNotEqual(self.run_plan(pack, plan)['status'], 'supported')
        pack, plan = fixture()
        hold = next(a for a in plan['actions'] if a.get('stage') == 'hold')
        hold.pop('after')
        hold['defense'] = {'tank': 1}
        result = self.run_plan(pack, plan)
        self.assertEqual(result['status'], 'unresolved')
        self.assertIn('recovery', result['reason'])

    def test_v2_inventory_is_monotonic(self):
        for name, _ in REWARD_ITEMS.values():
            with self.subTest(item=name):
                self.assertEqual(self.run_plan(counts={name: 2})['status'], 'supported')

    def test_faster_production_can_wait_for_established_affordable_income(self):
        pack, plan = income_wait_fixture()
        m.validate_rules(pack, 'synthetic')
        for copies, end in ((0, 200), (1, 180), (2, 167)):
            with self.subTest(production=copies):
                result = self.run_plan(pack, plan, counts={'Progressive Production': copies}, stage='opening')
                self.assertEqual(result['status'], 'supported')
                self.assertEqual(result['stages']['opening']['frame'], end)
                second = next(row for row in result['trace'] if row['action'] == 'second')
                self.assertEqual(second['frame'], 100)
                self.assertEqual(second['bank'], 100)

    def test_waiting_does_not_create_income_or_exceed_finite_stock(self):
        for stock in (1000, 1399):
            pack, plan = income_wait_fixture()
            pack['mechanics']['incomeSources']['near']['stock'] = stock
            result = self.run_plan(pack, plan, counts={'Progressive Production': 1}, stage='opening')
            with self.subTest(stock=stock):
                self.assertEqual(result['status'], 'rejected')
                self.assertIn('Cash shortfall', result['reason'])
        pack, plan = income_wait_fixture()
        plan['actions'].pop(0)
        result = self.run_plan(pack, plan, counts={'Progressive Production': 1}, stage='opening')
        self.assertEqual(result['status'], 'rejected')
        self.assertIn('Cash shortfall', result['reason'])

    def test_affordability_wait_cannot_cross_any_declared_timed_action(self):
        for kind in ('pressure', 'wait'):
            pack, plan = income_wait_fixture()
            timed = dict(id='deadline', kind=kind, atFrame=90)
            if kind == 'pressure':
                timed.update(defense={'tank': 1}, losses={})
            plan['actions'].insert(3, timed)
            result = self.run_plan(pack, plan, counts={'Progressive Production': 1}, stage='opening')
            with self.subTest(kind=kind):
                self.assertEqual(result['status'], 'rejected')
                self.assertEqual(result['action'], 'second')
                self.assertIn('Cash shortfall', result['reason'])
        pack, plan = income_wait_fixture()
        pack['mechanics']['incomeSources']['near']['firstDelayFrames'] = 150
        plan['actions'][2]['atFrame'] = 100
        result = self.run_plan(pack, plan, counts={'Progressive Production': 1}, stage='opening')
        self.assertEqual(result['status'], 'rejected')
        self.assertEqual(result['action'], 'second')

    def test_waiting_still_requires_deadline_defense_to_finish(self):
        pack, plan = income_wait_fixture()
        plan['actions'].insert(3, dict(id='pressure', kind='pressure', atFrame=120,
                                      defense={'tank': 2}, losses={}))
        result = self.run_plan(pack, plan, counts={'Progressive Production': 1}, stage='opening')
        self.assertEqual(result['status'], 'rejected')
        self.assertEqual(result['action'], 'pressure')
        self.assertIn('home force', result['reason'])

    def test_v1_does_not_gain_automatic_affordability_waiting(self):
        pack, plan = income_wait_fixture()
        pack['schemaVersion'] = 1
        seal(pack)
        self.assertEqual(self.run_plan(pack, plan, stage='opening')['status'], 'supported')
        result = self.run_plan(pack, plan, counts={'Progressive Production': 1}, stage='opening')
        self.assertEqual(result['status'], 'rejected')
        self.assertIn('Cash shortfall', result['reason'])

    def test_v2_actual_inventory_same_general_and_admission_required(self):
        bundle, _ = c.compile_content(*fixtures())
        pack, plan = fixture()
        pack['sourceHash'] = bundle['sourceHash']
        bundle['missionRules'] = seal(pack)
        policy = replace(RewardPolicy(), initial_cash=3000)
        def check(route=Route('China', 'Tank'), has=lambda name, _: name == 'Shared_RocketInfantry',
                  count=lambda *_: 0):
            return m.readiness(bundle, policy, 'air_force', 'win', route, has, count, 1)['status']
        self.assertEqual(check(), 'supported')
        self.assertEqual(check(has=lambda *_: False), 'rejected')
        self.assertEqual(check(route=Route('GLA', 'Toxin')), 'unresolved')
        self.assertEqual(check(count=None), 'unresolved')
        plan['admittedPlaytest'] = False
        seal(pack)
        self.assertEqual(check(), 'unresolved')
        self.assertEqual(m.used_effects(pack), set())

    def test_two_slot_remote_frontier_distinguishes_delivery_from_a_cycle(self):
        from test_foundry_ap_state import MultiWorld, CollectionState, Location
        from BaseClasses import Item, ItemClassification

        def frontier(circular):
            multi = MultiWorld(2)
            def collect(state, item):
                state.prog_items[item.player][item.name] += 1
                return True
            for player in (1, 2):
                multi.worlds[player] = SimpleNamespace(collect=collect)
            state = CollectionState(multi)
            first = Location(1, 'Slot 1 remote grant', 101)
            second = Location(2, 'Slot 2 remote grant', 201)
            first.item = Item('Remote key 2', ItemClassification.progression, 102, 2)
            second.item = Item('Remote key 1', ItemClassification.progression, 202, 1)
            first.access_rule = lambda s: not circular or s.has('Remote key 1', 1)
            second.access_rule = lambda s: s.has('Remote key 2', 2)
            remaining = [first, second]
            spheres = []
            for _ in range(3):
                reachable = [location for location in remaining if location.access_rule(state)]
                if not reachable:
                    break
                spheres.append([(location.player, location.item.player) for location in reachable])
                for location in reachable:
                    state.collect(location.item, prevent_sweep=True)
                    remaining.remove(location)
            return state, spheres, remaining

        state, spheres, remaining = frontier(False)
        self.assertEqual(spheres, [[(1, 2)], [(2, 1)]])
        self.assertFalse(remaining)
        self.assertTrue(state.has('Remote key 1', 1))
        self.assertFalse(state.has('Remote key 1', 2))
        state, spheres, remaining = frontier(True)
        self.assertEqual(spheres, [])
        self.assertEqual(len(remaining), 2)
        self.assertFalse(state.has('Remote key 1', 1))

    def test_v2_required_useful_only_promotion_cannot_become_progression(self):
        from _foundry_offline.optional_promotions import selected_items
        from _foundry_offline.reward_pool import plan_pool
        bundle, _ = c.compile_content(*fixtures())
        pack, plan = fixture()
        power = selected_items((0, 3, 6))[0]
        plan['actions'][0]['items'] = [power]
        pack['sourceHash'] = bundle['sourceHash']
        bundle['missionRules'] = seal(pack)
        bundle['bundleHash'] = c.digest({k: v for k, v in bundle.items() if k != 'bundleHash'})
        # Isolate the promotion classification guard from unrelated pool sizing.
        with patch('_foundry_offline.authoring_playtest.OPTIONAL_ITEMS', ()), \
                patch('_foundry_offline.authoring_playtest.pool', return_value=([power], {})):
            with self.assertRaisesRegex(ValueError, 'Useful-only promotions'):
                plan_pool(bundle, replace(RewardPolicy(), initial_cash=3000), (0, 3, 6),
                          'shuffled_optional', authoring_playtest=True)

    def test_progression_helper_witnesses_inventory_before_sphere_rewards(self):
        import sys
        from BaseClasses import MultiWorld, Region, Location, Item, ItemClassification
        from archipelago_mission_candidate import progression_report

        multi = MultiWorld(1)
        menu = Region('Menu', 1, multi)
        multi.regions.append(menu)
        def collect(state, item):
            state.prog_items[item.player][item.name] += 1
            return True
        multi.worlds[1] = SimpleNamespace(collect=collect, origin_region_name='Menu',
            get_region=lambda _: menu, explicit_indirect_conditions=True)
        first = Location(1, 'First root', 101, menu)
        second = Location(1, 'Second root', 102, menu)
        victory = Location(1, 'Boss Victory', None, menu)
        menu.locations.extend((first, second, victory))
        first.item = Item('Key', ItemClassification.progression, 201, 1)
        second.item = Item('Final key', ItemClassification.progression, 202, 1)
        victory.place_locked_item(Item('Victory', ItemClassification.progression, None, 1))
        second.access_rule = lambda state: state.has('Key', 1)
        victory.access_rule = lambda state: state.has('Final key', 1)
        multi.completion_condition[1] = lambda state: state.has('Victory', 1)
        bundle = dict(missionRules={'schemaVersion': 2, 'rulesHash': 'synthetic'}, camps=[
            dict(mapKey='air_force', requiredMissionGate='none', clusterId='synthetic',
                 units=[dict(apLocationId=101, rootId='one'), dict(apLocationId=102, rootId='two')])])
        counts = []
        def readiness(bundle, policy, map_key, stage, route, has, count, player):
            counts.append((count('Key', 1), count('Final key', 1), count('Victory', 1), stage))
            return dict(status='supported', general='tank', planId='synthetic',
                        basis='reviewed_estimate', stages={}, effects={})
        aliases = {
            'worlds.generalszh.authoring_playtest': SimpleNamespace(camp_access=lambda *a, **k: True),
            'worlds.generalszh.constants': SimpleNamespace(MAP_SLOTS=('boss',),
                mission_location_name=lambda key: 'Boss Victory'),
            'worlds.generalszh.mission_readiness': SimpleNamespace(readiness=readiness),
            'worlds.generalszh.reward_pool': SimpleNamespace(selected_policy=lambda world: RewardPolicy()),
            'worlds.generalszh.rules': SimpleNamespace(foundry_routes=lambda *a: [Route('China', 'Tank')],
                foundry_state_has=lambda state: state.has),
        }
        with patch.dict(sys.modules, aliases):
            report = progression_report(multi, bundle)
            self.assertEqual(counts, [(0, 0, 0, 'opening'), (1, 0, 0, 'opening'), (1, 1, 0, 'win')])
            self.assertEqual([len(s['locations']) for s in report['spheres']], [1, 1, 1])
            self.assertIsNone(report['spheres'][2]['locations'][0]['address'])
            self.assertEqual(report['spheres'][2]['locations'][0]['item'], 'Victory')
            self.assertTrue(report['logicallyCompletable'])
            self.assertEqual(report['unreachableLocations'], [])
            self.assertEqual(report['rootCount'], 2)
            self.assertFalse(report['gameplayQualified'])
            multi.precollected_items[1].append(first.item)
            with self.assertRaisesRegex(ValueError, 'precollected'):
                progression_report(multi, bundle)


if __name__ == '__main__':
    unittest.main()
