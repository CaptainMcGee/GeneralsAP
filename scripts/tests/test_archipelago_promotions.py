"""Separate per-general promotion ownership, without gameplay or synthetic XP."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
import copy
import importlib
from pathlib import Path
from types import SimpleNamespace
import unittest

from test_foundry_content import c, fixtures, Route
from test_foundry_ap_state import MultiWorld, CollectionState, Location
from _foundry_offline.rules import install_foundry_camp_rules
from archipelago_generate_promotions import generated_sources

p = importlib.import_module('_foundry_offline.promotions')
items = importlib.import_module('_foundry_offline.items')
ready = importlib.import_module('_foundry_offline.foundry_readiness')
ROOT = Path(__file__).resolve().parents[2]


def science_fixture():
    args = fixtures()
    unit = args[0]['unitBuildRules'][0]
    unit.update(general='Infantry', gameCodeLabels=['Infa_ChinaVehicleNukeLauncher'],
                allRequiredItemIds=['Shared_Artillery', 'Shared_WarFactoriesArmsDealers', 'Shared_BaseDefenses'])
    facts = unit['sourceBuildFacts']
    facts['engineLabel'] = 'Infa_ChinaVehicleNukeLauncher'
    facts['paths'][0].update(general='Infantry', requirements={'all': [
        *({'item': item} for item in unit['allRequiredItemIds']), {'science': 'SCIENCE_NukeLauncher'}]})
    row = args[1]['recommendations'][0]
    row['attackerVariants'] = [facts['engineLabel']]
    for trial in row['trials']:
        trial['attackerTemplate'] = facts['engineLabel']
    return c.compile_content(*args)[0]


class PromotionTests(unittest.TestCase):
    def test_registry_has_stable_separate_ids_and_no_base_or_toxin_alias_duplicates(self):
        self.assertEqual([row.id for row in p.PROMOTIONS], list(range(270100200, 270100210)))
        self.assertEqual(len(p.BY_GENERAL_SCIENCE), 10)
        self.assertIsNone(p.promotion_item('tank', 'SCIENCE_NukeLauncher'))
        self.assertIsNone(p.promotion_item('laser', 'SCIENCE_PaladinTank'))
        self.assertIsNone(p.promotion_item('gla', 'SCIENCE_Hijacker'))
        self.assertEqual(len(items.ITEM_NAME_TO_ID), len(set(items.ITEM_NAME_TO_ID.values())))
        self.assertEqual(items.ITEM_NAME_TO_ID['Shared Rocket Infantry'], 270100001)

    def test_actual_ap_rule_requires_promotion_unit_and_every_building_on_one_general(self):
        bundle = science_fixture()
        before = copy.deepcopy(bundle)
        locations = {f'Cluster Unit - Air Force General c00 u{n:02d}': Location(1, address=270010000+n) for n in range(1, 7)}
        class Harness:
            player = 1
            game = c.GAME_NAME
            starter_generals = (0, 4, 6)
            options = SimpleNamespace(general_promotions=SimpleNamespace(value=1))
            def get_location(self, name): return locations[name]
        world = Harness()
        multi = MultiWorld(1)
        multi.worlds[1] = world
        state = CollectionState(multi)
        install_foundry_camp_rules(world, bundle)
        rule = next(iter(locations.values())).access_rule
        for name in ('Shared Artillery', 'Shared War Factories and Arms Dealers', 'Shared Base Defenses'):
            state.prog_items[1][name] += 1
        self.assertFalse(rule(state))
        state.prog_items[1][p.promotion_item('infantry', 'SCIENCE_NukeLauncher')] += 1
        self.assertTrue(rule(state))
        for name in ('Shared Artillery', 'Shared War Factories and Arms Dealers', 'Shared Base Defenses'):
            state.prog_items[1][name] -= 1
            self.assertFalse(rule(state), name)
            state.prog_items[1][name] += 1
        world.starter_generals = (0, 3, 6)
        install_foundry_camp_rules(world, bundle)
        self.assertFalse(next(iter(locations.values())).access_rule(state))
        self.assertEqual(bundle, before)

    def test_earned_mode_never_assumes_rank_or_spends_same_point_twice(self):
        class State:
            def has(self, *args): return True
        for row in p.PROMOTIONS:
            self.assertFalse(p.can_use_science(State(), 1, row.general, row.science, 'earned'))
        self.assertEqual(p.promotion_mode(SimpleNamespace()), 'earned')
        for value in (True, -1, 3, 'shuffled'):
            with self.assertRaises(ValueError):
                p.promotion_mode(SimpleNamespace(options=SimpleNamespace(general_promotions=SimpleNamespace(value=value))))

    def test_no_cross_general_science_or_money_substitute(self):
        own = {p.promotion_item('toxin', 'SCIENCE_MarauderTank'), 'Progressive Starting Money', 'Progressive Production'}
        state = SimpleNamespace(has=lambda item, player: item in own)
        self.assertTrue(p.can_use_science(state, 1, 'toxin', 'SCIENCE_MarauderTank', 'shuffled'))
        self.assertFalse(p.can_use_science(state, 1, 'demolition', 'SCIENCE_MarauderTank', 'shuffled'))
        self.assertFalse(p.can_use_science(state, 1, 'toxin', 'SCIENCE_ScudLauncher', 'shuffled'))

    def test_pool_contains_only_selected_referenced_promotions_and_no_truncation(self):
        bundle = science_fixture()
        names = p.referenced_promotion_items(bundle, (0, 4, 6))
        self.assertEqual(names, [p.promotion_item('infantry', 'SCIENCE_NukeLauncher')])
        self.assertEqual(p.referenced_promotion_items(bundle, (0, 3, 6)), [])
        legacy = items.item_pool_for_location_count(30)
        pool = items.item_pool_for_location_count(30, (), names)
        self.assertEqual(pool[:18], legacy[:18])
        self.assertEqual(pool.count(names[0]), 1)
        with self.assertRaises(ValueError): items.item_pool_for_location_count(18, (), names)
        with self.assertRaises(ValueError): items.item_pool_for_location_count(30, (), names * 2)

    def test_readiness_distinguishes_shuffled_ownership_from_unproved_earned_route(self):
        bundle = science_fixture()
        earned = ready.seed_readiness(bundle, (0, 4, 6), 'earned')
        shuffled = ready.seed_readiness(bundle, (0, 4, 6), 'shuffled')
        self.assertIn('promotion_rule', {b['kind'] for b in earned['blockers']})
        self.assertNotIn('promotion_rule', {b['kind'] for b in shuffled['blockers']})
        self.assertFalse(shuffled['readyForGeneration'])  # Mission rules remain independent and absent.
        self.assertEqual(len(shuffled['missionRuleGaps']), 16)

    def test_versioned_seed_policy_and_legacy_payload_are_explicit(self):
        bundle = science_fixture()
        legacy = c.build_seed_data(bundle, 'fixture', 'Tester', 'nonce', starter_generals=(0, 4, 6))
        self.assertNotIn('promotionPolicy', legacy)
        slot = c.build_seed_data(bundle, 'fixture', 'Tester', 'nonce', starter_generals=(0, 4, 6),
                                 promotion_policy={'schemaVersion': 1, 'mode': 'shuffled'})
        self.assertEqual(slot['promotionPolicy'], {'schemaVersion': 1, 'mode': 'shuffled'})
        self.assertEqual(slot['logicModel'], p.SHUFFLED_MODEL)
        self.assertNotEqual(slot['logicModel'], legacy['logicModel'])
        self.assertEqual(slot['maps'], legacy['maps'])
        for policy in ({}, {'schemaVersion': True, 'mode': 'earned'}, {'schemaVersion': 1, 'mode': 'free'}):
            with self.assertRaises(ValueError): p.validate_policy(policy)

    def test_generated_tables_are_exactly_the_same_registry(self):
        for name, expected in generated_sources().items():
            self.assertEqual((ROOT / name).read_text(), expected)


if __name__ == '__main__':
    unittest.main()
