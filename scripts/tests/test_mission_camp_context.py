"""Map-local placement invalidation on reviewed source; no seed/save writes."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from copy import deepcopy
from dataclasses import replace
import unittest

from test_foundry_content import fixtures, c, Route
from test_mission_readiness import fixture as readiness_fixture, seal
import test_world_mission_readiness as source
from _foundry_offline import mission_readiness as m
from _foundry_offline.authoring_playtest import mission_access
from _foundry_offline.permanent_rewards import RewardPolicy


class CombatLabScopeTests(unittest.TestCase):
    def test_accepted_camp_counter_does_not_change_challenge_readiness(self):
        route = Route('China', 'Tank')
        policy = replace(RewardPolicy(), initial_cash=3000)
        has = lambda *args: True

        for with_counter in (False, True):
            args = fixtures()
            if not with_counter:
                args[1]['recommendations'].clear()
            bundle, _ = c.compile_content(*args)
            self.assertEqual(c.camp_access(bundle, bundle['camps'][0], has, 1, [route]), with_counter)
            rules, plan = readiness_fixture()
            rules['sourceHash'] = bundle['sourceHash']
            rules['campContextBinding'] = m.camp_context_binding(bundle)
            for admitted in (False, True):
                plan['admittedPlaytest'] = admitted
                bundle['missionRules'] = seal(rules)
                bundle['bundleHash'] = c.digest({k:v for k,v in bundle.items() if k != 'bundleHash'})
                c.validate_bundle(bundle)
                for stage in ('hold', 'win'):
                    with self.subTest(with_counter=with_counter, admitted=admitted, stage=stage):
                        self.assertEqual(mission_access(bundle, policy, 'air_force', stage, route,
                                                        has, 1, count=lambda *args: 0), admitted)


@unittest.skipUnless(all(path.is_file() for path in source.INPUTS), 'Local reviewed source artifacts required')
class CampContextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source.WorldMissionReadinessTests.setUpClass()
        cls.original = source.WorldMissionReadinessTests.bundle
        cls.cases = source.WorldMissionReadinessTests.report['cases']

    def check(self, bundle, map_key='tank'):
        harness = source.WorldMissionReadinessTests()
        harness.bundle = bundle
        case = next(row for row in self.cases if row['mapKey'] == map_key and row['general'] == 'toxin')
        return harness.check(case, harness.state(case), stage='hold')

    def changed(self):
        bundle = deepcopy(self.original)
        bundle['camps'][0]['center']['x'] += 50
        bundle['bundleHash'] = c.digest({k:v for k,v in bundle.items() if k != 'bundleHash'})
        c.validate_bundle(bundle)
        return bundle

    def test_actual_unchanged_review_and_cosmetic_order_are_stable(self):
        self.assertEqual(self.check(self.original)['status'], 'supported')
        clone = deepcopy(self.original)
        clone['camps'].reverse()
        for camp in clone['camps']:
            camp['label'] += ' cosmetic'
            camp['units'].reverse()
            camp['requiredWeaknesses'].reverse()
        self.assertEqual(m.camp_context_binding(clone), m.camp_context_binding(self.original))
        self.assertEqual(self.check(clone)['status'], 'supported')

    def test_moved_tank_camp_invalidates_only_tank(self):
        changed = self.changed()
        self.assertEqual(changed['sourceHash'], self.original['sourceHash'])
        self.assertEqual(changed['missionRules']['rulesHash'], self.original['missionRules']['rulesHash'])
        result = self.check(changed)
        self.assertEqual(result['status'], 'unresolved')
        self.assertIn('placement or effective threats changed', result['reason'])
        self.assertEqual(self.check(self.original, 'air_force')['status'], 'supported')
        self.assertEqual(self.check(changed, 'air_force')['status'], 'supported')
        self.assertTrue(m.camp_context_changed(changed, 'tank'))
        self.assertFalse(m.camp_context_changed(changed, 'air_force'))

    def test_same_source_different_compiler_placement_changes_binding(self):
        args = fixtures()
        before, _ = c.compile_content(*args)
        args[2]['camps']['test_camp']['center']['x'] += 25
        after, _ = c.compile_content(*args)
        self.assertEqual(before['sourceHash'], after['sourceHash'])
        self.assertNotEqual(m.camp_context_hash(before, 'air_force'), m.camp_context_hash(after, 'air_force'))
        self.assertEqual(m.camp_context_hash(before, 'tank'), m.camp_context_hash(after, 'tank'))

    def test_effective_threat_changes_and_new_map_are_not_auto_reviewed(self):
        clone = deepcopy(self.original)
        clone['camps'][0]['tierScaling']['hpMult'] += .25
        self.assertTrue(m.camp_context_changed(clone, 'tank'))
        self.assertFalse(m.camp_context_changed(clone, 'boss'))
        # Hypothetical in-memory context only: an empty reviewed map gains a camp.
        extra = deepcopy(clone['camps'][0]); extra['mapKey'] = 'boss'
        clone['camps'].append(extra)
        self.assertTrue(m.camp_context_changed(clone, 'boss'))
        self.assertEqual(clone['missionRules']['campContextBinding'], self.original['missionRules']['campContextBinding'])

    def test_unmarked_legacy_retains_recorded_semantics(self):
        clone = self.changed()
        clone['missionRules'].pop('campContextBinding')
        clone['missionRules']['rulesHash'] = m.digest({k:v for k,v in clone['missionRules'].items() if k != 'rulesHash'})
        self.assertEqual(self.check(clone)['status'], 'supported')

    def test_bound_played_raid_cannot_bypass_changed_context(self):
        from _foundry_offline.authoring_playtest import camp_access
        from _foundry_offline.foundry_source import GENERAL_ROUTES, Route
        from _foundry_offline.reward_access import state_has
        harness = source.WorldMissionReadinessTests()
        state = harness.state({'declaredInventory': {}})
        camp = next(camp for camp in self.original['camps'] if camp['tier'] == 'easy')
        route = Route(*GENERAL_ROUTES['air_force'], native_science_has=lambda _:False)
        args = (camp, harness.policy, state_has(state), 1, [route])
        self.assertTrue(camp_access(self.original, *args, count=state.count))
        self.assertFalse(camp_access(self.changed(), *args, count=state.count))


if __name__ == '__main__':
    unittest.main()
