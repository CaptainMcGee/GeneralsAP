"""Real saved-source permissions and proposed Tank accounting. Never starts a game."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
import unittest

from test_foundry_content import c, Route
from test_foundry_ap_state import MultiWorld, CollectionState
from archipelago_build_foundry import REPO, read
from archipelago_prepare_mission_readiness import prepare, map_review
from _foundry_offline import mission_readiness as m, authoring_playtest as playtest
from _foundry_offline.foundry_source import GENERAL_ROUTES
from _foundry_offline.permanent_rewards import RewardPolicy
from _foundry_offline.reinforcements import policy as reinforcement_policy
from _foundry_offline.reward_access import state_has


ROOT = REPO / 'build/archipelago'
INPUTS = (
    ROOT / 'medium-placement-tank-check-20261108-a/candidate/content.json',
    ROOT / 'mission-readiness-20261116-a/native-ledger-r2.json',
    ROOT / 'mission-readiness-v2-placement-20261109-a/toxin-opening.reviewed-v2-r2.json',
    ROOT / 'mission-readiness-v2-20261109-a/content/decoded-mission-sources.json',
)


@unittest.skipUnless(all(path.is_file() for path in INPUTS), 'Local preserved source-review artifacts required')
class MissionProposalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = [read(path) for path in INPUTS]
        cls.pack, cls.report = prepare(*cls.inputs)
        cls.bundle = deepcopy(cls.inputs[0])
        cls.bundle['missionRules'] = cls.pack
        cls.bundle['bundleHash'] = c.digest({k: v for k, v in cls.bundle.items() if k != 'bundleHash'})
        cls.policy = replace(RewardPolicy(), initial_cash=3000)
        cls.reinforcements = reinforcement_policy((0, 6))

    def state(self, case):
        multi = MultiWorld(1)
        multi.worlds[1] = SimpleNamespace(game=c.GAME_NAME)
        state = CollectionState(multi)
        for name in case['declaredItems']:
            state.prog_items[1][name] = 1
        plan = next(p for p in self.pack['plans'] if p['id'] == case['planId'])
        from _foundry_offline.reinforcements import BY_KEY
        for key, count in plan['startingReinforcements'].items():
            state.prog_items[1][BY_KEY[key]['name']] = count
        return state, plan

    def check(self, state, plan, stage='win', route=None, policy=None):
        bundle = deepcopy(self.bundle)
        bundle['missionRules']['plans'] = [deepcopy(plan)]
        rules = bundle['missionRules']
        rules['rulesHash'] = m.digest({k: v for k, v in rules.items() if k != 'rulesHash'})
        route = route or Route(*GENERAL_ROUTES[plan['general']], native_science_has=lambda _: False)
        return m.readiness(bundle, policy or self.policy, 'tank', stage, route,
            state_has(state), state.count, 1, reinforcement_policy=self.reinforcements)

    def test_deterministic_derived_pack_preserves_original_source_and_root_ids(self):
        before = deepcopy(self.inputs)
        pack, report = prepare(*self.inputs)
        self.assertEqual((pack, report), (self.pack, self.report))
        self.assertEqual(before, self.inputs)
        c.validate_bundle(self.bundle)
        self.assertEqual(self.bundle['authoredSource'], before[0]['authoredSource'])
        self.assertEqual(self.bundle['identityRegistry'], before[0]['identityRegistry'])
        self.assertEqual(self.bundle['camps'], before[0]['camps'])
        self.assertEqual(sum(len(camp['units']) for camp in self.bundle['camps']), 24)

    def test_actual_ap_state_supports_all_three_same_general_approaches(self):
        for case in self.report['cases']:
            state, plan = self.state(case)
            for stage in m.STAGES:
                with self.subTest(plan=plan['id'], stage=stage):
                    self.assertEqual(self.check(state, plan, stage)['status'], 'supported')
            wrong = Route('China', 'Tank')
            self.assertNotEqual(self.check(state, plan, route=wrong)['status'], 'supported')
            self.assertFalse(self.check(state, plan)['gameplayQualified'])

    def test_missing_unit_building_or_technology_cannot_be_replaced_by_cash(self):
        for case in self.report['cases']:
            for missing in ('Shared Artillery', 'Shared Strategy Buildings', 'Shared War Factories and Arms Dealers'):
                state, plan = self.state(case)
                self.assertGreater(state.count(missing, 1), 0, (plan['id'], missing))
                state.prog_items[1][missing] = 0
                state.prog_items[1]['Progressive Starting Money'] = 8
                result = self.check(state, plan)
                with self.subTest(plan=plan['id'], missing=missing):
                    self.assertNotEqual(result['status'], 'supported', result)
            for missing in ('Shared Artillery', 'Shared Strategy Buildings'):
                state, plan = self.state(case)
                state.prog_items[1][missing] = 0
                self.assertEqual(self.check(state, plan, 'hold')['status'], 'supported')

    def test_reinforcement_copies_are_not_invented_and_extra_owned_items_are_monotonic(self):
        from _foundry_offline.reinforcements import BY_KEY
        for case in self.report['cases']:
            state, plan = self.state(case)
            for key, count in plan['startingReinforcements'].items():
                name = BY_KEY[key]['name']
                state.prog_items[1][name] = count - 1
                self.assertNotEqual(self.check(state, plan)['status'], 'supported')
                state.prog_items[1][name] = count
            for name in ('Progressive Starting Money', 'Progressive Production',
                         'Infantry Discount', 'Vehicle Discount', 'Aircraft Discount'):
                state.prog_items[1][name] = 2
                self.assertEqual(self.check(state, plan)['status'], 'supported', (plan['id'], name))

    def test_actual_playtest_helper_uses_the_new_rules_without_weakening_strict_qualification(self):
        from _foundry_offline.foundry_missions import PROVEN_MISSION_ALTERNATIVES
        self.assertEqual(PROVEN_MISSION_ALTERNATIVES, ())
        case = self.report['cases'][0]
        state, plan = self.state(case)
        route = Route(*GENERAL_ROUTES[plan['general']], native_science_has=lambda _: False)
        self.assertTrue(playtest.mission_access(self.bundle, self.policy, 'tank', 'win', route,
            state_has(state), 1, count=state.count, reinforcement_policy=self.reinforcements))
        for map_key in ('air_force', 'laser', 'toxin', 'nuke', 'stealth', 'superweapon', 'boss'):
            self.assertFalse(playtest.mission_access(self.bundle, self.policy, map_key, 'win', route,
                state_has(state), 1, count=state.count, reinforcement_policy=self.reinforcements))

    def test_eight_map_review_retains_native_routes_and_different_victory_conditions(self):
        review = map_review(self.inputs[3])
        self.assertEqual(len(review['maps']), 8)
        self.assertEqual(review['legalAllNineCombinations'], 65)
        self.assertEqual(review['legalHistoricalThreeCombinations'], 21)
        stealth = next(row for row in review['maps'] if row['mapKey'] == 'stealth')
        boss = next(row for row in review['maps'] if row['mapKey'] == 'boss')
        self.assertTrue(any(s['name'] == 'Boss is defeated' for s in boss['sourceBackedVictoryScripts']))
        self.assertNotEqual(boss['sourceBackedVictoryScripts'], stealth['sourceBackedVictoryScripts'])
        self.assertNotIn('tank', next(row for row in review['maps'] if row['mapKey'] == 'tank')['legalGenerals'])
        self.assertTrue(all(row['admittedApproaches'] == 0 for row in review['maps'] if row['mapKey'] != 'tank'))

    def test_native_strategy_building_uses_real_alternative_prerequisites(self):
        fact = self.pack['mechanics']['templates']['AirF_AmericaStrategyCenter']
        self.assertEqual(fact['requiresAny'], [['AirF_AmericaWarFactory', 'AirF_AmericaAirfield']])
        self.assertNotIn('AirF_AmericaAirfield', fact['requires'])

    def test_changed_or_unresolved_input_is_rejected_instead_of_relabeling_it(self):
        inputs = deepcopy(self.inputs)
        inputs[1]['unresolved'] = ['Missing native fact']
        with self.assertRaises(ValueError):
            prepare(*inputs)
        inputs = deepcopy(self.inputs)
        inputs[2]['sourceHash'] = 'different-source'
        with self.assertRaises(ValueError):
            prepare(*inputs)


if __name__ == '__main__':
    unittest.main()
