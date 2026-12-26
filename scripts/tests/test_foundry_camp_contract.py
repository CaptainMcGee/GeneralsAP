"""Imported camps must retain their authored rules. Synthetic offline data only."""
import copy
import importlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

_THIS_DIR = str(Path(__file__).resolve().parent)
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from test_foundry_ap_state import CollectionState, Location, MultiWorld, install_foundry_camp_rules
from test_foundry_content import c, fixtures, Route

package = importlib.import_module('_foundry_offline.foundry_package')


def bundle_for(tier='easy'):
    args = fixtures()
    source, evidence, _, profile, _ = args
    tags = ['anti_rifle_infantry'] + (['anti_tank'] if tier == 'hard' else [])
    source['clusterWeaknessTags'] = [{'id': tag} for tag in tags]
    source['playerUnitGroups'][0]['coveredWeaknessTagIds'] = list(tags)
    source['enemySpawnableUnits'][0].update(spawnPools=[tier], clusterWeaknessTagIds=tags)
    for rule in (source['clusters'][0], source['clusterAccessRules'][0]):
        rule.update(tier=tier, gate={'easy': 'none', 'medium': 'mission_hold', 'hard': 'mission_win'}[tier])
    source['clusters'][0]['authoredRequirements']['requiredWeaknessTagIds'] = tags
    source['clusterAccessRules'][0]['authoredWeaknessTagIds'] = tags
    evidence['recommendations'][0]['tier'] = tier
    profile['scaling']['gameDifficulty']['medium'][tier] = copy.deepcopy(
        profile['scaling']['gameDifficulty']['medium']['easy'])
    result, report = c.compile_content(*args)
    assert not report['errors'], report
    return result


def reseal(bundle):
    bundle['sourceHash'] = c.digest(bundle['authoredSource'])
    bundle['bundleHash'] = c.digest({key: value for key, value in bundle.items() if key != 'bundleHash'})
    return json.dumps(bundle)


class CampContractTests(unittest.TestCase):
    def test_valid_tiers_round_trip_without_mutation_and_keep_gate_separate(self):
        for tier in ('easy', 'medium', 'hard'):
            bundle = bundle_for(tier)
            before = copy.deepcopy(bundle)
            self.assertEqual(package.read_content(json.dumps(bundle)), before)
            route = [Route('China', 'Tank')]
            self.assertFalse(c.camp_access(bundle, bundle['camps'][0], lambda *a: False, 1, route))
            self.assertEqual(c.camp_access(bundle, bundle['camps'][0], lambda *a: True, 1, route), tier == 'easy')
            self.assertTrue(c.camp_access(bundle, bundle['camps'][0], lambda *a: True, 1, route, lambda *a: True))
            self.assertEqual(bundle, before)

    def test_rehashed_empty_or_changed_weaknesses_are_rejected(self):
        for tags in ([], ['anti_tank'], ['anti_rifle_infantry', 'anti_tank']):
            bundle = bundle_for()
            bundle['camps'][0]['requiredWeaknesses'] = tags
            with self.assertRaises(ValueError):
                package.read_content(reseal(bundle))

    def test_rehashed_hold_win_or_tier_downgrade_is_rejected(self):
        for tier in ('medium', 'hard'):
            for field, value in (('requiredMissionGate', 'none'), ('tier', 'easy')):
                bundle = bundle_for(tier)
                bundle['camps'][0][field] = value
                with self.assertRaises(ValueError):
                    package.read_content(reseal(bundle))

    def test_authored_projection_cannot_disagree_with_original(self):
        bundle = bundle_for('medium')
        bundle['authoredSource']['clusterAccessRules'][0]['gate'] = 'none'
        bundle['camps'][0]['requiredMissionGate'] = 'none'
        with self.assertRaises(ValueError):
            package.read_content(reseal(bundle))

    def test_invalid_authored_tier_rule_is_not_legalized_by_projection(self):
        bundle = bundle_for()
        source = bundle['authoredSource']
        source['clusters'][0]['authoredRequirements']['requiredWeaknessTagIds'] = []
        source['clusterAccessRules'][0]['authoredWeaknessTagIds'] = []
        bundle['camps'][0]['requiredWeaknesses'] = []
        with self.assertRaises(ValueError):
            package.read_content(reseal(bundle))

    def test_mixed_requirement_atom_cannot_skip_separate_science(self):
        bundle = bundle_for()
        unit = bundle['authoredSource']['unitBuildRules'][0]
        unit['sourceBuildFacts']['paths'][0]['requirements'] = {
            'item': 'Shared_RocketInfantry', 'science': 'SCIENCE_SeparatePromotion'}
        with self.assertRaisesRegex(ValueError, 'native build requirement'):
            package.read_content(reseal(bundle))

    def test_compiled_map_cannot_change_even_with_consistent_reserved_ids(self):
        bundle = bundle_for()
        camp = bundle['camps'][0]
        camp['mapKey'] = bundle['identityRegistry']['camps'][camp['clusterId']]['mapKey'] = 'laser'
        for index, root in enumerate(camp['units'], 1):
            root['apLocationId'] = c.cluster_unit_location_id('laser', 0, index)
            root['runtimeKey'] = c.cluster_runtime_key('laser', 0, index)
        with self.assertRaisesRegex(ValueError, 'authored requirements'):
            package.read_content(reseal(bundle))

    def test_unrecognized_compiled_camp_cannot_borrow_a_reserved_entry(self):
        bundle = bundle_for()
        entry = bundle['identityRegistry']['camps'].pop('test_camp')
        bundle['identityRegistry']['camps']['not_authored'] = entry
        bundle['camps'][0]['clusterId'] = 'not_authored'
        with self.assertRaisesRegex(ValueError, 'no authored rule'):
            package.read_content(reseal(bundle))

    def test_import_refusal_preserves_existing_actual_ap_location_rules(self):
        bundle = bundle_for('medium')
        locations = {f'Cluster Unit - Air Force General c00 u{n:02d}': Location(1, address=270010000+n)
                     for n in range(1, 7)}
        world = SimpleNamespace(player=1, game=c.GAME_NAME, starter_generals=(0, 3, 6),
                                get_location=locations.__getitem__)
        multi = MultiWorld(1)
        multi.worlds[1] = world
        state = CollectionState(multi)
        install_foundry_camp_rules(world, bundle)
        previous = [location.access_rule for location in locations.values()]
        self.assertTrue(all(not rule(state) for rule in previous))
        bundle['camps'][0].update(requiredWeaknesses=[], requiredMissionGate='none')
        reseal(bundle)
        with self.assertRaises(ValueError):
            install_foundry_camp_rules(world, bundle)
        self.assertEqual(previous, [location.access_rule for location in locations.values()])


if __name__ == '__main__':
    unittest.main()
