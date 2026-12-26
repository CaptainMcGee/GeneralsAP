"""Synthetic counter/configuration contracts; no new observed fights."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
import copy
import importlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_foundry_content import c, fixtures, Route
from test_foundry_ap_state import MultiWorld, CollectionState, Location
from _foundry_offline.rules import install_foundry_camp_rules

readiness = importlib.import_module('_foundry_offline.foundry_readiness')
ROOT = Path(__file__).resolve().parents[2]


def configured_fixture(label='AirF_AmericaVehicleComanche', upgrades=None, flags=None):
    args = list(fixtures())
    source = args[0]
    unit = source['unitBuildRules'][-1]
    unit['gameCodeLabels'] = [label]
    unit['sourceBuildFacts']['engineLabel'] = label
    source['enemySpawnableUnits'][0]['engineTemplateIds'] = [label]
    enemy = source['clusterAccessRules'][0]['enemyUnits'][0]
    enemy.update(engineTemplateIds=[label], upgrades=upgrades or [], weaponSetFlags=flags or [])
    row = args[1]['recommendations'][0]
    row['defenderVariants'] = [label]
    for trial in row['trials']:
        trial.update(defenderTemplate=label, defenderUpgrades=upgrades or [], defenderWeaponSetFlags=flags or [])
    return args


class CounterConnectionTests(unittest.TestCase):
    def test_supported_defender_upgrades_round_trip_and_exact_match(self):
        args = configured_fixture(upgrades=['Upgrade_AmericaCountermeasures'])
        before = copy.deepcopy(args)
        bundle, report = c.compile_content(*args)
        self.assertFalse(report['errors'])
        self.assertEqual(args, before)
        self.assertEqual(bundle['counters'][0]['defenderUpgrades'], ['Upgrade_AmericaCountermeasures'])
        self.assertEqual(bundle['counters'][0]['defenderRuntimeTemplates'], ['AirF_AmericaVehicleComanche'])
        c.validate_bundle(json.loads(json.dumps(bundle)))
        camp = bundle['camps'][0]
        self.assertTrue(c.camp_access(bundle, camp, lambda *args: True, 1, [Route('China', 'Tank')]))
        camp['units'][0]['upgrades'] = []
        self.assertFalse(c.camp_access(bundle, camp, lambda *args: True, 1, [Route('China', 'Tank')]))

    def test_base_upgrades_and_salvage_are_not_interchangeable(self):
        for label, upgrades, flags in (
            ('AirF_AmericaTankCrusader', ['Upgrade_AmericaBattleDrone'], []),
            ('Tank_ChinaTankBattleMaster', ['Tank_Upgrade_ChinaTankAutoLoader'], []),
            ('GLATankMarauder', ['Upgrade_GLAToxinShells', 'Upgrade_GLAAnthraxBeta'], ['CRATEUPGRADE_TWO']),
            ('GLAVehicleTechnical', [], ['CRATEUPGRADE_ONE']),
            ('GLAInfantryAngryMobNexus', ['Upgrade_GLAArmTheMob'], []),
        ):
            with self.subTest(label=label):
                args = configured_fixture(label, upgrades, flags)
                counters, issues = c.evidence_counters(args[1], args[3])
                self.assertEqual(len(counters), 1, issues)
                counter = counters[0]
                enemy = {'id': 'enemy_family'}
                camp = {'units': [{'enemyUnitId': 'enemy_family', 'upgrades': list(reversed(upgrades)), 'weaponSetFlags': flags}]}
                self.assertTrue(c.matching_defender_loadout(counter, enemy, camp))
                camp['units'][0]['upgrades'] = []
                camp['units'][0]['weaponSetFlags'] = []
                self.assertFalse(c.matching_defender_loadout(counter, enemy, camp))
                # It cannot stand in for base evidence for another broad-tag member.
                self.assertFalse(c.matching_defender_loadout(counter, enemy, {'units': []}))
        args = configured_fixture(upgrades=['Upgrade_AmericaCountermeasures'])
        row = args[1]['recommendations'][0]
        for mutation in ('mixed', 'unknown', 'duplicate', 'attacker', 'wrong_tier', 'missing_health'):
            changed = copy.deepcopy(args[1])
            trial = changed['recommendations'][0]['trials'][0]
            if mutation == 'mixed': trial['defenderUpgrades'] = []
            if mutation == 'unknown': trial['defenderUpgrades'] = ['Unknown']
            if mutation == 'duplicate': trial['defenderUpgrades'] *= 2
            if mutation == 'attacker': trial['attackerUpgrades'] = ['Upgrade_AmericaCountermeasures']
            if mutation == 'wrong_tier': trial['defenderTier'] = 'hard'
            if mutation == 'missing_health': trial.pop('attackerAlive')
            self.assertFalse(c.evidence_counters(changed, args[3])[0], mutation)

    def test_conflicting_loss_cannot_hide_behind_success(self):
        args = configured_fixture(upgrades=['Upgrade_AmericaCountermeasures'])
        original = args[1]['recommendations'][0]
        for outcome in ('poor', 'partial', 'clears'):
            evidence = copy.deepcopy(args[1])
            other = copy.deepcopy(original)
            other['id'] = 'second-series'
            for n, trial in enumerate(other['trials'], 10):
                trial.update(caseId=f'other-{n}', seed=n)
                if outcome != 'clears':
                    trial.update(result='loss', attackerAlive=0, attackerHealthPct=0,
                                 defenderAlive=2, defenderHealthPct=25 if outcome == 'partial' else 80)
            evidence['recommendations'].append(other)
            with self.assertRaisesRegex(ValueError, 'explicit experiment selection'):
                c.evidence_counters(evidence, args[3])
        # Separate configurations are separate tests, not conflicting duplicates.
        base = copy.deepcopy(original)
        base['id'] = 'base-configuration'
        for trial in base['trials']:
            trial['defenderUpgrades'] = []
        args[1]['recommendations'].append(base)
        self.assertEqual(len(c.evidence_counters(args[1], args[3])[0]), 2)

    def test_marauder_runtime_alias_needs_exact_correction(self):
        args = configured_fixture('GLATankMarauder', [], ['CRATEUPGRADE_TWO'])
        correction = json.loads((ROOT / 'Data/Archipelago/contracts/foundry_combat_profile.json').read_text())['profile']['nativeObjectCorrections']
        args[3]['nativeObjectCorrections'] = correction
        manifest = args[1]['manifest']
        manifest['fileHashes']['/map.ini'] = correction['sha256']
        manifest['experimentId'] = c.digest({k: v for k, v in manifest.items() if k != 'experimentId'})
        for trial in args[1]['recommendations'][0]['trials']:
            trial.update(experimentId=manifest['experimentId'], defenderTemplate='CombatLab_GLATankMarauder')
        counters, issues = c.evidence_counters(args[1], args[3])
        self.assertEqual(len(counters), 1, issues)
        self.assertEqual(counters[0]['defenderVariants'], ['GLATankMarauder'])
        self.assertEqual(counters[0]['defenderRuntimeTemplates'], ['CombatLab_GLATankMarauder'])
        # The uncorrected retail template is not evidence for the corrected one.
        for trial in args[1]['recommendations'][0]['trials']: trial['defenderTemplate'] = 'GLATankMarauder'
        self.assertFalse(c.evidence_counters(args[1], args[3])[0])
        for trial in args[1]['recommendations'][0]['trials']: trial['defenderTemplate'] = 'CombatLab_GLATankMarauder'
        args[3].pop('nativeObjectCorrections')
        self.assertFalse(c.evidence_counters(args[1], args[3])[0])

    def test_native_item_paths_and_route_specific_aliases(self):
        args = fixtures()
        unit = args[0]['unitBuildRules'][0]
        path = unit['sourceBuildFacts']['paths'][0]
        original = copy.deepcopy(path['requirements'])
        path['requirements'] = {'all': [original, {'item': 'UNDOCUMENTED_NATIVE_TECH'}]}
        self.assertTrue(c.compile_content(*args)[1]['errors'])
        path['requirements'] = {'any': [path['requirements'], original]}
        self.assertFalse(c.compile_content(*args)[1]['errors'])
        alternate = copy.deepcopy(unit)
        alternate.update(unitId='unsupported-alias', general='Nuke')
        alternate['allRequiredItemIds'].append('UNSUPPORTED_ALIAS_ITEM')
        alternate['sourceBuildFacts']['paths'][0]['general'] = 'Nuke'
        args[0]['unitBuildRules'].append(alternate)
        bundle, report = c.compile_content(*args)
        self.assertFalse(report['errors'])
        self.assertEqual(report['counterRouteIssues'][0]['unitId'], 'unsupported-alias')
        self.assertTrue(c.camp_access(bundle, bundle['camps'][0], lambda item, _: item in c.ITEM_BINDINGS, 1, [Route('China', 'Tank')]))
        self.assertFalse(c.camp_access(bundle, bundle['camps'][0], lambda item, _: item in c.ITEM_BINDINGS, 1, [Route('China', 'Nuke')]))

    def test_actual_ap_state_requires_matching_loadout_facility_and_general(self):
        args = configured_fixture(upgrades=['Upgrade_AmericaCountermeasures'])
        attacker = args[0]['unitBuildRules'][0]
        attacker['allRequiredItemIds'].append('Shared_WarFactoriesArmsDealers')
        attacker['sourceBuildFacts']['paths'][0]['requirements']['all'].append({'item': 'Shared_WarFactoriesArmsDealers'})
        bundle, _ = c.compile_content(*args)
        locations = {f'Cluster Unit - Air Force General c00 u{n:02d}': Location(1, address=270010000+n) for n in range(1, 7)}
        class Harness:
            game = c.GAME_NAME
            player = 1
            starter_generals = (0, 3, 6)
            def get_location(self, name): return locations[name]
        world = Harness()
        multi = MultiWorld(1)
        multi.worlds[1] = world
        state = CollectionState(multi)
        install_foundry_camp_rules(world, bundle)
        rule = next(iter(locations.values())).access_rule
        state.prog_items[1]['Shared Rocket Infantry'] += 1
        self.assertFalse(rule(state))
        state.prog_items[1]['Shared War Factories and Arms Dealers'] += 1
        self.assertTrue(rule(state))
        world.starter_generals = (0, 4, 6)
        install_foundry_camp_rules(world, bundle)
        self.assertFalse(next(iter(locations.values())).access_rule(state))
        world.starter_generals = (0, 3, 6)
        for trial in args[1]['recommendations'][0]['trials']: trial['defenderUpgrades'] = []
        base, _ = c.compile_content(*args)
        install_foundry_camp_rules(world, base)
        self.assertFalse(next(iter(locations.values())).access_rule(state))

    def test_readiness_uses_selected_generals_without_granting_items(self):
        args = fixtures()
        bundle, _ = c.compile_content(*args)
        before = copy.deepcopy(bundle)
        report = readiness.seed_readiness(bundle, (0, 3, 6))
        self.assertFalse(report['readyForGeneration'])
        self.assertEqual(len(report['missionRuleGaps']), 16)
        self.assertEqual(report['counterAvailability'][0]['generalsWithCounter'], ['tank'])
        wrong = readiness.seed_readiness(bundle, (0, 4, 6))
        self.assertTrue(any(b['kind'] == 'combat_evidence' for b in wrong['blockers']))
        unused = copy.deepcopy(args[0]['unitBuildRules'][-1])
        unused['unitId'] = 'unused_promoted_unit'
        unused['sourceBuildFacts']['paths'][0]['requirements'] = {'science': 'SCIENCE_UnusedPromotion'}
        args[0]['unitBuildRules'].append(unused)
        with_unused, _ = c.compile_content(*args)
        irrelevant = readiness.seed_readiness(with_unused, (0, 3, 6))
        self.assertFalse(irrelevant['nativePromotionReferences'])
        self.assertFalse(any(b['kind'] == 'promotion_rule' for b in irrelevant['blockers']))
        unit = args[0]['unitBuildRules'][0]
        unit['sourceBuildFacts']['paths'][0]['requirements']['all'].append({'science': 'SCIENCE_TestSeparatePromotion'})
        promoted, _ = c.compile_content(*args)
        report = readiness.seed_readiness(promoted, (0, 3, 6))
        self.assertTrue(any(b['kind'] == 'promotion_rule' for b in report['blockers']))
        self.assertEqual(report['nativePromotionReferences'][0]['science'], 'SCIENCE_TestSeparatePromotion')
        self.assertEqual(bundle, before)

    def test_readiness_cli_preserves_bundle_and_previous_output(self):
        bundle, _ = c.compile_content(*fixtures())
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            source = path / 'bundle.json'
            text = json.dumps(bundle)
            source.write_text(text, encoding='utf-8')
            command = [sys.executable, '-B', str(ROOT / 'scripts/archipelago_check_foundry_readiness.py'),
                       '--bundle', str(source), '--out', str(path / 'report'), '--starters', '0,3,6']
            first = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(first.returncode, 2, first.stderr)
            report = path / 'report/readiness.json'
            saved = report.read_bytes()
            second = subprocess.run(command, capture_output=True, text=True)
            self.assertNotEqual(second.returncode, 0)
            self.assertEqual(report.read_bytes(), saved)
            self.assertEqual(source.read_text(encoding='utf-8'), text)


if __name__ == '__main__':
    unittest.main()
