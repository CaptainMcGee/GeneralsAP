"""Offline proposal, placement and native unlock-group connection tests."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
import copy
import importlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

from test_foundry_content import c, fixtures, Route
from test_foundry_ap_state import MultiWorld, CollectionState, Location
from _foundry_offline.rules import install_foundry_camp_rules
from archipelago_prepare_foundry_followup import propose_camps, item_connections
from archipelago_import_camp_positions import convert_positions
from archipelago_audit_saved_evidence import audit_exports

ROOT = Path(__file__).resolve().parents[2]
groups = importlib.import_module('_foundry_offline.item_groups')


def editor_fixture():
    editor = {'version': 1, 'map_id': 'GC_AirGeneral', 'clusters': [
        {'cluster_id': 'editor-stable-id', 'name': 'Renamable label', 'tier': 'easy',
         'x': 1000, 'y': 1000, 'num_units': 6, 'spread': 200, 'defend_radius': 375,
         'chase_radius': 500, 'center_reserved_radius': 0}]}
    links = {'schemaVersion': 1, 'camps': {'test_camp': {
        'mapId': 'GC_AirGeneral', 'editorClusterId': 'editor-stable-id', 'reviewed': True}}}
    return editor, links


class FollowupTests(unittest.TestCase):
    def test_proposal_preserves_authored_requirements_counts_and_root_identity(self):
        source = fixtures()[0]
        base = copy.deepcopy(source['clusterAccessRules'][0])
        source['missions'] = [{'id': key, 'mapKey': key} for key in ('toxin', 'laser')]
        source['clusterAccessRules'] = []
        source['clusters'] = []
        for cid, mission, old in (
            ('gla_rebel_yard_easy', 'toxin', 'spawn_GLAInfantryRebel'),
            ('elite_air_hard', 'laser', 'spawn_AmericaTankPaladin'),
        ):
            rule = copy.deepcopy(base)
            rule.update(clusterId=cid, missionId=mission)
            rule['enemyUnits'][0]['enemyUnitId'] = old
            source['clusterAccessRules'].append(rule)
            source['clusters'].append({'id': cid, 'tier': 'easy', 'gate': 'none',
                'enemyUnits': copy.deepcopy(rule['enemyUnits']), 'authoredRequirements': {
                    'requiredWeaknessTagIds': ['anti_rifle_infantry'], 'rationale': 'Preserve this note'}})
        toxin = copy.deepcopy(source['enemySpawnableUnits'][0])
        toxin.update(id='spawn_Toxin_GLAInfantryRebel', engineTemplateIds=['Chem_GLAInfantryRebel'])
        source['enemySpawnableUnits'].append(toxin)
        for label, faction, general in (('Chem_GLAInfantryRebel', 'GLA', 'Toxin'),
                                        ('Lazr_AmericaTankCrusader', 'USA', 'Laser')):
            unit = copy.deepcopy(source['unitBuildRules'][0])
            unit.update(unitId=label, gameCodeLabels=[label], faction=faction, general=general)
            unit['sourceBuildFacts'].update(engineLabel=label)
            unit['sourceBuildFacts']['paths'][0]['general'] = general
            source['unitBuildRules'].append(unit)
        saved = copy.deepcopy(source)
        proposal = propose_camps(source)
        self.assertEqual(source, saved)
        proposed = proposal['proposedSource']
        self.assertEqual(proposal['status'], 'draft_not_for_generation')
        self.assertEqual([r['engineTemplate'] for r in proposal['changes']],
                         ['Chem_GLAInfantryRebel', 'Lazr_AmericaTankCrusader'])
        self.assertEqual([r['authoredRequirements'] for r in proposed['clusters']],
                         [r['authoredRequirements'] for r in source['clusters']])
        for old, new in zip(source['clusterAccessRules'], proposed['clusterAccessRules']):
            a, b = old['enemyUnits'][0], new['enemyUnits'][0]
            self.assertEqual(a['count'], b['count'])
            self.assertEqual(b['spawnEntryId'], a['enemyUnitId'])
            self.assertEqual(old['authoredWeaknessTagIds'], new['authoredWeaknessTagIds'])
        laser = next(e for e in proposed['enemySpawnableUnits'] if e['id'] == 'spawn_Lazr_AmericaTankCrusader')
        self.assertEqual(laser['engineTemplateIds'], ['Lazr_AmericaTankCrusader'])
        self.assertEqual(laser['clusterWeaknessTagIds'], ['anti_tank'])
        with self.assertRaises(ValueError): c.validate_logic_foundry_source(proposal)
        with self.assertRaises(ValueError): propose_camps(proposed)

    def test_placement_preserves_spread_radii_ids_and_inputs(self):
        source = fixtures()[0]
        editor, links = editor_fixture()
        before = copy.deepcopy((editor, source, links))
        result, report = convert_positions(editor, source, links)
        self.assertEqual((editor, source, links), before)
        self.assertEqual(report['missingCampIds'], [])
        self.assertEqual(result['camps']['test_camp'], {
            'mapKey': 'air_force', 'center': {'x': 1000, 'y': 1000, 'radius': 200},
            'defendRadius': 375, 'maxChaseRadius': 500})
        editor['clusters'][0]['name'] = 'Different name'
        renamed, _ = convert_positions(editor, source, links)
        self.assertEqual(result, renamed)
        args = list(fixtures())
        args[2] = result
        bundle, errors = c.compile_content(*args)
        self.assertFalse(errors['errors'])
        self.assertEqual([r['apLocationId'] for r in bundle['camps'][0]['units']], list(range(270010001, 270010007)))

    def test_editor_rejects_guesses_bad_values_and_unapproved_positions(self):
        for field, value in (('x', float('nan')), ('y', -1), ('spread', 0), ('spread', True),
                             ('chase_radius', 100), ('num_units', 8), ('num_units', True),
                             ('tier', 'hard'), ('center_reserved_radius', 30)):
            editor, links = editor_fixture()
            editor['clusters'][0][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                convert_positions(editor, fixtures()[0], links)
        editor, links = editor_fixture()
        links['camps']['test_camp']['reviewed'] = False
        with self.assertRaisesRegex(ValueError, 'not been reviewed'):
            convert_positions(editor, fixtures()[0], links)
        links['camps']['test_camp']['reviewed'] = True
        links['camps']['test_camp']['editorClusterId'] = 'Renamable label'
        with self.assertRaises(ValueError): convert_positions(editor, fixtures()[0], links)

    def test_multi_map_identity_partial_and_duplicate_handling(self):
        editor, links = editor_fixture()
        multi = {'version': 1, 'maps': {'GC_AirGeneral': editor}}
        self.assertEqual(convert_positions(editor, fixtures()[0], links)[0],
                         convert_positions(multi, fixtures()[0], links)[0])
        empty, report = convert_positions(multi, fixtures()[0], {'schemaVersion': 1, 'camps': {}})
        self.assertEqual(empty['camps'], {})
        self.assertEqual(report['missingCampIds'], ['test_camp'])
        editor['clusters'].append(copy.deepcopy(editor['clusters'][0]))
        with self.assertRaisesRegex(ValueError, 'Duplicate'): convert_positions(editor, fixtures()[0], links)
        editor['clusters'].pop()
        editor['map_id'] = 'GC_ToxinGeneral'
        with self.assertRaises(ValueError): convert_positions(multi, fixtures()[0], links)

    def test_placement_overlap_duplicate_assignment_and_bad_schema_rejected(self):
        source = fixtures()[0]
        second = copy.deepcopy(source['clusterAccessRules'][0])
        second['clusterId'] = 'second_camp'
        source['clusterAccessRules'].append(second)
        authored = copy.deepcopy(source['clusters'][0])
        authored['id'] = 'second_camp'
        source['clusters'].append(authored)
        editor, links = editor_fixture()
        second_marker = copy.deepcopy(editor['clusters'][0])
        second_marker.update(cluster_id='second-marker', x=1100)
        editor['clusters'].append(second_marker)
        links['camps']['second_camp'] = {'mapId': 'GC_AirGeneral', 'editorClusterId': 'second-marker', 'reviewed': True}
        with self.assertRaisesRegex(ValueError, 'Overlapping'): convert_positions(editor, source, links)
        second_marker['x'] = 2000
        placements, report = convert_positions(editor, source, links)
        self.assertEqual(len(placements['camps']), 2)
        self.assertFalse(report['missingCampIds'])
        links['camps']['second_camp']['editorClusterId'] = 'editor-stable-id'
        with self.assertRaisesRegex(ValueError, 'multiply assigned'): convert_positions(editor, source, links)
        editor['version'] = True
        with self.assertRaisesRegex(ValueError, 'version'): convert_positions(editor, source, links)

    def test_placement_cli_is_no_overwrite(self):
        editor, links = editor_fixture()
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            for key, data in (('editor', editor), ('links', links), ('source', fixtures()[0])):
                (folder / (key + '.json')).write_text(json.dumps(data))
            command = [sys.executable, '-B', str(ROOT / 'scripts/archipelago_import_camp_positions.py'),
                       '--editor', str(folder / 'editor.json'), '--links', str(folder / 'links.json'),
                       '--source', str(folder / 'source.json'), '--out', str(folder / 'out')]
            first = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(first.returncode, 0, first.stderr)
            saved = (folder / 'out/placements.json').read_bytes()
            self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)
            self.assertEqual(saved, (folder / 'out/placements.json').read_bytes())

    def test_all_group_bindings_match_native_registry_and_bridge(self):
        ini = (ROOT / 'Data/INI/Archipelago.ini').read_text()
        bridge = (ROOT / 'tools/bridge/GeneralsAPBridge/ApNetworkBridge.cs').read_text()
        known = set(re.findall(r'^UnlockGroup (\w+)', ini, re.M))
        bridge_pairs = dict(re.findall(r'\["([^"]+)"\] = "([^"]+)"', bridge))
        self.assertEqual(len(c.ITEM_BINDINGS), 17)
        self.assertEqual(len({binding[1] for binding in c.ITEM_BINDINGS.values()}), 17)
        for key, (name, ap_id) in c.ITEM_BINDINGS.items():
            self.assertIn(key, known)
            self.assertEqual(bridge_pairs[name], key)
            self.assertTrue(270100001 <= ap_id <= 270100020)
        self.assertEqual(c.ITEM_BINDINGS['Shared_Tanks'], ('Shared Tanks', 270100002))
        self.assertEqual(c.ITEM_BINDINGS['Shared_BaseDefenses'][1], 270100011)

    def test_each_extra_item_needs_ownership_production_and_correct_general(self):
        for key in groups.FOUNDRY_EXTRA_GROUPS:
            with self.subTest(group=key):
                args = fixtures()
                unit = args[0]['unitBuildRules'][0]
                required = [key, 'Shared_WarFactoriesArmsDealers']
                unit['allRequiredItemIds'] = required
                unit['sourceBuildFacts']['paths'][0]['requirements'] = {'all': [{'item': i} for i in required]}
                bundle, report = c.compile_content(*args)
                self.assertFalse(report['errors'], report)
                locations = {f'Cluster Unit - Air Force General c00 u{n:02d}': Location(1, address=270010000+n)
                             for n in range(1, 7)}
                class Harness:
                    player = 1
                    game = c.GAME_NAME
                    starter_generals = (0, 3, 6)
                    def get_location(self, name): return locations[name]
                world = Harness()
                multi = MultiWorld(1)
                multi.worlds[1] = world
                state = CollectionState(multi)
                install_foundry_camp_rules(world, bundle)
                rule = next(iter(locations.values())).access_rule
                state.prog_items[1]['Progressive Starting Money'] += 100
                state.prog_items[1]['Progressive Production'] += 100
                self.assertFalse(rule(state))
                state.prog_items[1][c.ITEM_BINDINGS[key][0]] += 1
                self.assertFalse(rule(state))
                state.prog_items[1]['Shared War Factories and Arms Dealers'] += 1
                self.assertTrue(rule(state))
                world.starter_generals = (0, 4, 6)
                install_foundry_camp_rules(world, bundle)
                self.assertFalse(next(iter(locations.values())).access_rule(state))

    def test_extra_pool_groups_follow_native_paths_not_unavailable_labels(self):
        args = fixtures()
        unit = args[0]['unitBuildRules'][0]
        unit['allRequiredItemIds'] += ['Shared_MiscVehicles']
        unit['sourceBuildFacts']['paths'][0]['requirements'] = {'any': [
            {'item': 'Shared_ComanchesHelixes'}, {'item': 'Shared_AirFields'}]}
        bundle, _ = c.compile_content(*args)
        self.assertEqual(groups.foundry_extra_item_names(bundle),
                         ['Shared Miscellaneous Vehicles', 'Shared Helicopters', 'Shared Airfields'])
        unit['sourceBuildFacts'].update(status='unavailable', paths=[])
        blocked, _ = c.compile_content(*args)
        self.assertEqual(groups.foundry_extra_item_names(blocked), [])

    def test_extra_catalog_keeps_old_pool_ids_and_never_truncates_required_items(self):
        items = importlib.import_module('_foundry_offline.items')
        extras = [c.ITEM_BINDINGS[key][0] for key in groups.FOUNDRY_EXTRA_GROUPS]
        original = list(items.SKELETON_ITEM_POOL)
        self.assertEqual(len(original), 18)
        self.assertEqual(len(items.ITEM_NAME_TO_ID),len(set(items.ITEM_NAME_TO_ID.values())))
        self.assertEqual(items.ITEM_NAME_TO_ID['Shared Rocket Infantry'],270100001)
        self.assertEqual(items.ITEM_NAME_TO_ID['Supply Cache'],270100008)
        legacy = items.item_pool_for_location_count(51)
        self.assertEqual(legacy[:18], original)
        self.assertEqual(legacy[18:], ['Supply Cache'] * 33)
        expanded = items.item_pool_for_location_count(51, extras)
        self.assertEqual(expanded[:25], original + extras)
        self.assertEqual(expanded[25:], ['Supply Cache'] * 26)
        for name in extras:
            self.assertTrue(items.DEFAULT_ITEM_CLASSIFICATIONS[name] & 1)
            self.assertEqual(expanded.count(name), 1)
        with self.assertRaises(ValueError): items.item_pool_for_location_count(24, extras)
        with self.assertRaises(ValueError): items.item_pool_for_location_count(51, extras * 2)
        with self.assertRaises(ValueError): items.item_pool_for_location_count(51, ['Unknown'])

    def test_mission_proposal_has_sixteen_separate_unapproved_stages(self):
        draft = json.loads((ROOT / 'Docs/Archipelago/Planning/Mission-Requirements-Proposal-2026-10-23.json').read_text())
        self.assertEqual(draft['status'], 'draft_not_for_generation')
        self.assertIs(draft['reviewed'], False)
        self.assertEqual(len(draft['playableGenerals']), 9)
        self.assertEqual({(r['mapKey'], r['stage']) for r in draft['rules']},
                         {(m, stage) for m in c.MAP_SLOTS for stage in ('hold', 'win')})
        self.assertEqual(len(draft['rules']), 16)
        for row in draft['rules']:
            self.assertIn(row['profile'], draft['profiles'])
            self.assertTrue(set(row['jobs']) <= set(draft['missionJobs']))
        self.assertEqual(set(draft['generalPromotions']['choices']), {'earned', 'shuffled'})
        self.assertFalse(draft['generalPromotions']['implemented'])
        self.assertFalse(draft['generalPromotions']['unitUnlockGrantsPromotion'])
        self.assertFalse(draft['policies']['moneyReplacesCampCounter'])
        self.assertEqual(draft['policies']['bossAdmissionMedalCount'], 7)
        with self.assertRaises(ValueError): c.validate_logic_foundry_source(draft)

    def test_audit_does_not_invent_counters_or_grant_promotions(self):
        args = fixtures()
        unit = args[0]['unitBuildRules'][0]
        unit['sourceBuildFacts']['paths'][0]['requirements'] = {'all': [
            {'item': 'Shared_RocketInfantry'}, {'science': 'SCIENCE_TestPromotion'}]}
        bundle, _ = c.compile_content(*args)
        saved = copy.deepcopy(bundle)
        audit = item_connections(bundle)
        row = next(u for u in audit['units'] if u['unitId'] == 'attacker')
        self.assertTrue(row['hasCompatibleCounterEvidence'])
        self.assertTrue(row['promotionAvailabilityStillRequired'])
        self.assertEqual(bundle, saved)
        self.assertFalse(c.camp_access(bundle, bundle['camps'][0], lambda *a: True, 1, [Route('China', 'Tank')]))
        args[1]['recommendations'][0]['trials'].clear()
        empty, _ = c.compile_content(*args)
        self.assertEqual(item_connections(empty)['eligibleCounterCount'], 0)

    def test_saved_evidence_discovery_never_promotes_or_relabels_results(self):
        args = fixtures()
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            evidence = folder / 'evidence.json'
            original = json.dumps(args[1])
            evidence.write_text(original)
            candidate = audit_exports([evidence], args[3])
            self.assertEqual(candidate['preliminaryCounterCount'], 1)
            self.assertEqual(candidate['acceptedCounterCount'], 0)
            self.assertEqual(candidate['files'][0]['status'], 'candidate_needs_case_binding_and_live_qualification')
            wrong = copy.deepcopy(args[3])
            wrong['inputHashes']['x'] = 'different'
            historical = audit_exports([evidence], wrong)
            self.assertEqual(historical['files'][0]['status'], 'different_combat_profile')
            self.assertEqual(historical['preliminaryCounterCount'], 0)
            missing = copy.deepcopy(args[3])
            missing['inputHashes']['missing-native-source.cpp'] = 'not-recorded'
            unproven = audit_exports([evidence], missing)
            self.assertEqual(unproven['files'][0]['status'], 'missing_profile_proof')
            self.assertEqual(unproven['files'][0]['missingProfileProof'], ['missing-native-source.cpp'])
            self.assertEqual(evidence.read_text(), original)
            bad = folder / 'corrupt-evidence.json'
            bad.write_text('{"schemaVersion":2,')
            report = audit_exports([bad], args[3])
            self.assertEqual(report['files'][0]['status'], 'unreadable_or_invalid')


if __name__ == '__main__':
    unittest.main()
