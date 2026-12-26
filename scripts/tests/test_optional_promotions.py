"""Optional powers are useful, scoped, progressive, and never AP route witnesses."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
import copy
import importlib
from pathlib import Path
from types import SimpleNamespace
import unittest

from test_foundry_content import c, fixtures
from test_archipelago_promotions import science_fixture
from test_foundry_ap_state import MultiWorld, CollectionState, Location
from _foundry_offline.rules import install_foundry_camp_rules
from archipelago_audit_optional_promotions import registry, read_native_blocks
from archipelago_generate_promotions import generated_sources

o = importlib.import_module('_foundry_offline.optional_promotions')
p = importlib.import_module('_foundry_offline.promotions')
items = importlib.import_module('_foundry_offline.items')
ready = importlib.import_module('_foundry_offline.foundry_readiness')
options = importlib.import_module('_foundry_offline.options')
ROOT = Path(__file__).resolve().parents[2]


class OptionalPromotionTests(unittest.TestCase):
    def test_native_catalog_all_generals_and_stable_legacy(self):
        self.assertEqual(len(o.PROMOTIONS), 78)
        self.assertEqual(len(o.BY_PERMISSION), 142)
        self.assertEqual({r.general for r in o.PROMOTIONS}, set(o.GENERAL_KEYS))
        for old in p.PROMOTIONS:
            row = o.BY_ITEM[old.item_name]
            self.assertEqual((row.id, row.general, row.sciences), (old.id, old.general, (old.science,)))
        self.assertEqual(len(items.ITEM_NAME_TO_ID), len(set(items.ITEM_NAME_TO_ID.values())))
        self.assertTrue(all(r['menu'] and r['effectWitnesses'] for r in o.CATALOG['families']))
        self.assertFalse(any('Rank' in s or s == 'SCIENCE_MOAB' for r in o.PROMOTIONS for s in r.sciences))

    def test_option_and_wire_versions_do_not_change_legacy_default(self):
        self.assertEqual(options.GeneralPromotions.default, 0)
        self.assertEqual(p.promotion_mode(SimpleNamespace(options=SimpleNamespace(
            general_promotions=SimpleNamespace(value=2)))), o.MODE)
        self.assertEqual(p.validate_policy(o.POLICY), o.MODE)
        for policy in ({'schemaVersion': 1, 'mode': o.MODE}, {'schemaVersion': 2, 'mode': 'earned'},
                       {'schemaVersion': True, 'mode': o.MODE}):
            with self.assertRaises(ValueError): p.validate_policy(policy)
        bundle, _ = c.compile_content(*fixtures())
        original = copy.deepcopy(bundle)
        slot = c.build_seed_data(bundle, 's', 'p', 'n', starter_generals=(0, 3, 6),
            promotion_policy=o.POLICY, upgrade_policy={'schemaVersion': 3, 'delivery': 'free'})
        self.assertEqual(slot['logicModel'], o.MODEL)
        self.assertEqual(bundle, original)
        with self.assertRaises(ValueError):
            c.build_seed_data(bundle, 's', 'p', 'n', starter_generals=(0, 3, 6), promotion_policy=o.POLICY)

    def test_pool_counts_native_levels_only_for_selected_generals(self):
        names = o.selected_items((0, 3, 6))
        self.assertEqual(set(names), {r.item_name for r in o.PROMOTIONS if r.general in ('air_force', 'tank', 'toxin')})
        for name in set(names): self.assertEqual(names.count(name), len(o.BY_ITEM[name].sciences))
        pool = items.item_pool_for_location_count(200, (), names)
        for name in set(names): self.assertEqual(pool.count(name), names.count(name))
        with self.assertRaises(ValueError): items.item_pool_for_location_count(23, (), names)
        multi = MultiWorld(1)
        for mode in (0, 1, 2):
            world = SimpleNamespace(player=1, game=c.GAME_NAME, multiworld=multi,
                options=SimpleNamespace(general_promotions=SimpleNamespace(value=mode)))
            name = p.PROMOTIONS[0].item_name
            item = items.create_item(world, name)
            self.assertEqual(item.classification, items.ItemClassification.useful if mode == 2 else items.ItemClassification.progression)

    def test_progressive_receipts_keep_sparse_indices_and_ignore_excess(self):
        row = next(r for r in o.PROMOTIONS if r.general == 'air_force' and len(r.sciences) == 3)
        history = [(0, row.id), (4, 270100001), (7, row.id), (9, row.id), (20, row.id)]
        result = o.science_receipts(history, (0, 3, 6))
        self.assertEqual([r['sequence'] for r in result], [0, 7, 9])
        self.assertEqual([r['groupId'] for r in result], [row.general + ':' + s for s in row.sciences])
        self.assertEqual(result, o.science_receipts(history, (0, 3, 6)))
        for bad in ([(0, row.id), (0, row.id)], [(7, row.id), (4, row.id)]):
            with self.assertRaises(ValueError): o.science_receipts(bad, (0, 3, 6))
        with self.assertRaises(ValueError): o.science_receipts(history, (1, 3, 6))

    def test_optional_sciences_cannot_open_actual_ap_locations(self):
        bundle = science_fixture()
        locations = {f'Cluster Unit - Air Force General c00 u{n:02d}': Location(1, address=270010000+n) for n in range(1, 7)}
        class Harness:
            player = 1
            game = c.GAME_NAME
            starter_generals = (0, 4, 6)
            options = SimpleNamespace(general_promotions=SimpleNamespace(value=2))
            def get_location(self, name): return locations[name]
        world = Harness()
        multi = MultiWorld(1)
        multi.worlds[1] = world
        state = CollectionState(multi)
        for name in items.ITEM_NAME_TO_ID: state.prog_items[1][name] += 10
        install_foundry_camp_rules(world, bundle)
        self.assertFalse(any(loc.access_rule(state) for loc in locations.values()))
        for row in o.PROMOTIONS:
            for science in row.sciences:
                self.assertFalse(p.can_use_science(state, 1, row.general, science, o.MODE))
        report = ready.seed_readiness(bundle, world.starter_generals, o.MODE)
        self.assertFalse(report['readyForGeneration'])
        self.assertEqual(len(report['missionRuleGaps']), 16)
        self.assertIn('promotion_rule', {r['kind'] for r in report['blockers']})

    def test_registry_reuses_ids_after_reorder_and_reserves_removed(self):
        audit = {'blockers': [], 'sources': {}, 'families': list(reversed(o.CATALOG['families']))}
        rebuilt = registry(audit, o.CATALOG, p.PROMOTIONS)
        self.assertEqual({r['key']: r['id'] for r in rebuilt['families']},
                         {r['key']: r['id'] for r in o.CATALOG['families']})
        audit['families'] = [r for r in audit['families'] if not r['legacy']][1:] + [r for r in audit['families'] if r['legacy']]
        shortened = registry(audit, o.CATALOG, p.PROMOTIONS)
        self.assertEqual(len(shortened['reservedRetired']), 1)
        bad = copy.deepcopy(audit)
        bad['families'][0]['sciences'] = ['SCIENCE_Fabricated']
        with self.assertRaises(ValueError): registry(bad, o.CATALOG, p.PROMOTIONS)

    def test_retail_assignments_are_audited_and_generated_tables_match(self):
        duplicates = []
        parsed = read_native_blocks('CommandButton T\n Command = PURCHASE_SCIENCE\n X = a\n X = b\nEnd\n', 'CommandButton', duplicates)
        self.assertEqual(parsed['T']['X'], 'b')
        self.assertEqual(len(duplicates), 1)
        for name, expected in generated_sources().items(): self.assertEqual((ROOT / name).read_text(), expected)


if __name__ == '__main__':
    unittest.main()
