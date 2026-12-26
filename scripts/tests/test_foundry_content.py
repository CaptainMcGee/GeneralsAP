"""Synthetic offline contracts; these fixtures are not observed combat evidence."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from archipelago_build_foundry import load_compiler, read

c = load_compiler()
from _foundry_offline.foundry_source import Route


def fixtures():
    def unit(uid, label, faction, general, items):
        return {'unitId': uid, 'gameCodeLabels': [label], 'general': general, 'faction': faction,
                'allRequiredItemIds': items, 'sourceUnlockGroupIds': [],
                'sourceBuildFacts': {'schemaVersion': 1, 'status': 'verified', 'engineLabel': label,
                    'alwaysUnlocked': False, 'startingItemIds': [], 'paths': [
                        {'general': general, 'producer': 'test_factory', 'requirements': {'all': [
                            {'item': i} for i in items]}}]}}
    source = {'kind': 'generalsap_logic_foundry_ap_world_import', 'schemaVersion': 2,
        'validationSummary': {'blocker': 0}, 'buildFactsVersion': 1,
        'importSemantics': {'sourceOfTruth': 'clusters[].authoredRequirements.requiredWeaknessTagIds',
                           'routePolicy': 'CollectionState', 'productionPolicy': 'allRequiredItemIds'},
        'missions': [{'id': 'air_force', 'mapKey': 'air_force'}],
        'unitBuildRules': [unit('attacker', 'Tank_ChinaInfantryTankHunter', 'China', 'Tank', ['Shared_RocketInfantry']),
                           unit('enemy', 'AirF_AmericaInfantryRanger', 'USA', 'Air Force', [])],
        'clusterWeaknessTags': [{'id': 'anti_rifle_infantry'}],
        'playerUnitGroups': [{'id': 'test_counter_group', 'coveredWeaknessTagIds': ['anti_rifle_infantry'], 'unitIds': ['attacker']}],
        'enemySpawnableUnits': [{'id': 'enemy_family', 'spawnPools': ['easy'],
            'clusterWeaknessTagIds': ['anti_rifle_infantry'], 'engineTemplateIds': ['AirF_AmericaInfantryRanger']}],
        'clusterAccessRules': [{'clusterId': 'test_camp', 'label': 'Synthetic camp', 'missionId': 'air_force',
            'tier': 'easy', 'gate': 'none', 'authoredWeaknessTagIds': ['anti_rifle_infantry'],
            'enemyUnits': [{'enemyUnitId': 'enemy_family', 'count': 6,
                            'engineTemplateIds': ['AirF_AmericaInfantryRanger']}]}]}
    source['clusters'] = [{'id': rule['clusterId'], 'tier': rule['tier'], 'gate': rule['gate'],
                           'enemyUnits': rule['enemyUnits'], 'authoredRequirements': {
                               'requiredWeaknessTagIds': rule['authoredWeaknessTagIds']}}
                          for rule in source['clusterAccessRules']]
    manifest = {'schemaVersion': 2, 'kind': 'combat_lab_experiment', 'settings': {}, 'fileHashes': {'/x': 'abc'}}
    manifest['experimentId'] = c.digest(manifest)
    trials = [{'schemaVersion': 2, 'experimentId': manifest['experimentId'], 'caseId': f'case-{n}',
        'matchupId': 'matchup', 'attackerId': 'attacker', 'defenderId': 'defender',
        'attackerTemplate': 'Tank_ChinaInfantryTankHunter', 'defenderTemplate': 'AirF_AmericaInfantryRanger',
        'result': 'win', 'evidenceStatus': 'usable', 'seed': n, 'elapsedFrames': 100,
        'attackerCount': 10, 'defenderCount': 6, 'attackerAlive': 2, 'defenderAlive': 0,
        'attackerHealthPct': 10, 'defenderHealthPct': 0,
        'attackerStartHealthPct': 100, 'defenderStartHealthPct': 100} for n in (1, 2, 3)]
    row = {'id': 'evidence', 'attackerId': 'attacker', 'defenderId': 'defender', 'tier': 'easy',
        'size': 'current', 'sizingApproved': True, 'attackerCount': 10, 'defenderCount': 6,
        'attackerVariants': ['Tank_ChinaInfantryTankHunter'], 'defenderVariants': ['AirF_AmericaInfantryRanger'],
        'defenderFoundryIds': ['enemy_family'], 'trials': trials}
    evidence = {'schemaVersion': 2, 'kind': 'combat_lab_evidence', 'manifest': manifest, 'recommendations': [row]}
    placements = {'schemaVersion': 1, 'camps': {'test_camp': {'mapKey': 'air_force',
        'center': {'x': 1000, 'y': 1000, 'radius': 100}, 'defendRadius': 300, 'maxChaseRadius': 500}}}
    profile = {'schemaVersion': 1, 'inputHashes': {'x': 'abc'}, 'scaling': {'gameDifficulty': {
        'medium': {'easy': {'hpMult': 1.75, 'dmgMult': .75, 'veterancyRank': 1}}}}}
    return source, evidence, placements, profile, {'schemaVersion': 1, 'camps': {}}


class ContentTests(unittest.TestCase):
    def test_round_trip_integrity_and_strict_json(self):
        bundle, _ = c.compile_content(*fixtures())
        restored = json.loads(json.dumps(bundle))
        c.validate_bundle(restored)
        with self.assertRaises(ValueError): c.build_seed_data(restored, 'synthetic-seed', 'Tester', 'test-only')
        for invalid in ((0,), (0, 1, 3), (0, 0, 6)):
            with self.assertRaises(ValueError): c.build_seed_data(restored, 'synthetic-seed', 'Tester', 'test-only', starter_generals=invalid)
        slot = c.build_seed_data(restored, 'synthetic-seed', 'Tester', 'test-only', starter_generals=(0, 3, 6))
        self.assertEqual(slot['version'], 3)
        self.assertEqual(slot['logicModel'], 'generalszh-foundry-v1')
        self.assertTrue(slot['candidateOnly'])
        self.assertEqual(len(slot['maps']['air_force']['clusters'][0]['units']), 6)
        restored['camps'][0]['units'][0]['defenderTemplate'] = 'OTHER'
        with self.assertRaises(ValueError): c.validate_bundle(restored)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'bad.json'
            for value in ('{"id":1,"id":2}', '{"x":NaN}', '{"x":Infinity}'):
                path.write_text(value, encoding='utf-8')
                with self.assertRaises(ValueError): read(path)

    def test_all_build_requirements_are_needed(self):
        args = fixtures()
        unit = args[0]['unitBuildRules'][0]
        requirements = ['Shared_RocketInfantry', 'Shared_WarFactoriesArmsDealers', 'Shared_StrategyBuildings']
        unit['allRequiredItemIds'] = requirements
        unit['sourceBuildFacts']['paths'][0]['requirements'] = {'all': [
            {'item': i} for i in requirements] + [{'science': 'SCIENCE_Example'}]}
        bundle, _ = c.compile_content(*args)
        camp = bundle['camps'][0]
        route = Route('China', 'Tank', native_science_has=lambda science: True)
        for missing in requirements:
            self.assertFalse(c.camp_access(bundle, camp, lambda item, _: item != missing, 1, [route]))
        self.assertTrue(c.camp_access(bundle, camp, lambda *a: True, 1, [route]))
        self.assertFalse(c.camp_access(bundle, camp, lambda *a: True, 1, [Route('China', 'Tank')]))

    def test_authored_group_membership_is_required_as_well_as_combat_evidence(self):
        args = fixtures()
        bundle, _ = c.compile_content(*args)
        route = [Route('China', 'Tank')]
        self.assertTrue(c.camp_access(bundle, bundle['camps'][0], lambda *a: True, 1, route))
        for groups in ([], [{'id': 'support', 'coveredWeaknessTagIds': [], 'unitIds': ['attacker']}],
                       [{'id': 'wrong_counter', 'coveredWeaknessTagIds': ['anti_rifle_infantry'], 'unitIds': ['enemy']}]):
            with self.subTest(groups=groups):
                changed = copy.deepcopy(args)
                changed[0]['playerUnitGroups'] = groups
                blocked, _ = c.compile_content(*changed)
                self.assertFalse(c.camp_access(blocked, blocked['camps'][0], lambda *a: True, 1, route))

    def test_count_and_ownership(self):
        args = fixtures()
        before = copy.deepcopy(args)
        bundle, report = c.compile_content(*args)
        self.assertEqual(args, before)
        self.assertEqual(report['errors'], [])
        self.assertEqual(report['rootCount'], 6)
        self.assertEqual([u['apLocationId'] for u in bundle['camps'][0]['units']], list(range(270010001, 270010007)))
        camp = bundle['camps'][0]
        self.assertFalse(c.camp_access(bundle, camp, lambda *a: False, 1, [Route('China', 'Tank')]))
        self.assertTrue(c.camp_access(bundle, camp, lambda *a: True, 1, [Route('China', 'Tank')]))
        self.assertFalse(c.camp_access(bundle, camp, lambda *a: True, 1, [Route('USA', 'Laser')]))

    def test_partial_and_bad_evidence(self):
        for change, expected in [('partial', 1), ('duplicate_seed', 0), ('suspect', 0), ('timeout', 0),
                                 ('settings', 0), ('size', 0), ('diagnostic', 0)]:
            with self.subTest(change=change):
                args = fixtures()
                row = args[1]['recommendations'][0]
                if change == 'partial':
                    for trial in row['trials']:
                        trial.update(result='loss', defenderAlive=1, defenderHealthPct=25, attackerAlive=0, attackerHealthPct=0)
                elif change == 'duplicate_seed': row['trials'][1]['seed'] = 1
                elif change == 'suspect': row['trials'][0]['reviewReasons'] = ['idle']
                elif change == 'timeout': row['trials'][0]['result'] = 'timeout'
                elif change == 'settings': args[3]['inputHashes']['x'] = 'different'
                elif change == 'size': row['size'] = 'larger'
                elif change == 'diagnostic': row['purpose'] = 'diagnostic'
                bundle, _ = c.compile_content(*args)
                self.assertEqual(len(bundle['counters']), expected)
                if expected: self.assertTrue(bundle['counters'][0]['replacementTroopsAssumed'])

    def test_registry_reorder_rename_count_and_tombstones(self):
        args = list(fixtures())
        original, _ = c.compile_content(*args)
        args[4] = original['identityRegistry']
        args[0]['clusterAccessRules'][0]['label'] = 'Renamed'
        args[0]['unitBuildRules'].reverse()
        args[0]['clusterAccessRules'][0]['enemyUnits'][0]['count'] = 2
        smaller, _ = c.compile_content(*args)
        self.assertEqual(smaller['identityRegistry'], original['identityRegistry'])
        self.assertEqual(smaller['camps'][0]['units'], original['camps'][0]['units'][:2])
        args[0]['clusterAccessRules'][0]['enemyUnits'][0]['count'] = 7
        larger, _ = c.compile_content(*args)
        self.assertEqual(larger['camps'][0]['units'][:6], original['camps'][0]['units'])
        self.assertEqual(c.compile_content(*args), c.compile_content(*args))

    def test_missing_placement_and_invalid_roster(self):
        args = fixtures()
        args[2]['camps'].clear()
        self.assertIn('Missing reviewed', c.compile_content(*args)[1]['errors'][0]['message'])
        args = fixtures()
        args[0]['clusterAccessRules'][0]['enemyUnits'][0]['engineTemplateIds'] = ['not_a_unit']
        self.assertIn('No verified matching', c.compile_content(*args)[1]['errors'][0]['message'])

    def test_missing_mission_and_promotion_never_grant(self):
        args = fixtures()
        bundle, _ = c.compile_content(*args)
        camp = bundle['camps'][0]
        camp['requiredMissionGate'] = 'hold'
        self.assertFalse(c.camp_access(bundle, camp, lambda *a: True, 1, [Route('China', 'Tank')]))
        self.assertTrue(c.camp_access(bundle, camp, lambda *a: True, 1, [Route('China', 'Tank')], lambda *a: True))
        camp['requiredMissionGate'] = 'none'
        unit = bundle['authoredSource']['unitBuildRules'][0]
        unit['sourceBuildFacts']['paths'][0]['requirements'] = {'science': 'SCIENCE_PaladinTank'}
        self.assertFalse(c.camp_access(bundle, camp, lambda *a: True, 1, [Route('China', 'Tank')]))

    def test_frozen_cases_override_advice_and_exclude_diagnostics(self):
        args = fixtures()
        evidence = args[1]
        row = evidence['recommendations'][0]
        cases = [dict(trial, id='matchup', purpose='calibration', defenderTier='easy', sizes=['current'],
                      attackerVariants=row['attackerVariants'], defenderVariants=row['defenderVariants'],
                      defenderFoundryIds=row['defenderFoundryIds']) for trial in row['trials']]
        evidence['manifest']['fileHashes']['/cases.json'] = 'case-hash'
        manifest = evidence['manifest']
        manifest['experimentId'] = c.digest({k: v for k, v in manifest.items() if k != 'experimentId'})
        for case, trial in zip(cases, row['trials']):
            case['experimentId'] = trial['experimentId'] = manifest['experimentId']
        row['defenderVariants'] = ['FORGED_LABEL']
        bound = c.bind_cases(evidence, {'cases': cases}, 'case-hash')
        self.assertEqual(bound['recommendations'][0]['defenderVariants'], ['AirF_AmericaInfantryRanger'])
        self.assertEqual(len(c.evidence_counters(bound, args[3])[0]), 1)
        for case in cases: case['purpose'] = 'diagnostic'
        self.assertEqual(c.bind_cases(evidence, {'cases': cases}, 'case-hash')['recommendations'], [])
        with self.assertRaises(ValueError): c.bind_cases(evidence, {'cases': cases}, 'wrong-hash')

    def test_ambiguous_and_invalid_inputs(self):
        for mutation in ('duplicate_unit', 'duplicate_camp', 'duplicate_root', 'bad_count', 'bad_radius',
                         'unknown_upgrade', 'unknown_item', 'bad_tier'):
            with self.subTest(mutation=mutation):
                args = list(fixtures())
                camp = args[0]['clusterAccessRules'][0]
                if mutation == 'duplicate_unit': args[0]['unitBuildRules'].append(copy.deepcopy(args[0]['unitBuildRules'][0]))
                if mutation == 'duplicate_camp': args[0]['clusterAccessRules'].append(copy.deepcopy(camp))
                if mutation == 'duplicate_root': camp['enemyUnits'].append(copy.deepcopy(camp['enemyUnits'][0]))
                if mutation == 'bad_count': camp['enemyUnits'][0]['count'] = True
                if mutation == 'bad_radius': args[2]['camps']['test_camp']['maxChaseRadius'] = 1
                if mutation == 'unknown_upgrade': camp['enemyUnits'][0]['upgrades'] = ['unknown']
                if mutation == 'unknown_item': args[0]['unitBuildRules'][0]['allRequiredItemIds'].append('NOT_DELIVERABLE')
                if mutation == 'bad_tier': camp['tier'] = 'hard'
                if mutation in ('duplicate_unit', 'duplicate_camp', 'bad_tier'):
                    with self.assertRaises(ValueError): c.compile_content(*args)
                else:
                    self.assertTrue(c.compile_content(*args)[1]['errors'])

    def test_no_counter_for_upgrade_micro_conflict_or_incomplete_fight(self):
        for mutation in ('upgraded', 'micro', 'missing_trial', 'contradictory', 'settle', 'forged_variant', 'mixed'):
            with self.subTest(mutation=mutation):
                args = fixtures()
                row = args[1]['recommendations'][0]
                trial = row['trials'][0]
                if mutation == 'upgraded': trial['attackerUpgrades'] = ['Upgrade_Example']
                if mutation == 'micro': trial['attackerMicro'] = 'laser_lock'
                if mutation == 'missing_trial': row['trials'].pop()
                if mutation == 'contradictory': trial['defenderHealthPct'] = 70
                if mutation == 'settle': trial['flags'] = 'settle_deadline'
                if mutation == 'forged_variant': row['defenderVariants'] = ['OTHER']
                if mutation == 'mixed': trial.update(result='loss', attackerAlive=0, attackerHealthPct=0, defenderAlive=2, defenderHealthPct=40)
                self.assertEqual(c.compile_content(*args)[0]['counters'], [])

    def test_extra_defenders_and_unproven_variants_stay_blocked(self):
        args = fixtures()
        args[0]['clusterAccessRules'][0]['enemyUnits'][0]['count'] = 7
        bundle, _ = c.compile_content(*args)
        self.assertFalse(c.camp_access(bundle, bundle['camps'][0], lambda *a: True, 1, [Route('China', 'Tank')]))
        args = fixtures()
        args[0]['enemySpawnableUnits'][0]['engineTemplateIds'].append('UNTESTED_VARIANT')
        bundle, _ = c.compile_content(*args)
        self.assertFalse(c.camp_access(bundle, bundle['camps'][0], lambda *a: True, 1, [Route('China', 'Tank')]))

    def test_v2_expanded_seed_data_fields_per_camp_pair_checks_tech_and_victories(self):
        from _foundry_offline.expanded_rewards import policy as exp_policy
        from _foundry_offline.filler_rewards import policy as fill_policy
        from _foundry_offline.permanent_rewards import RewardPolicy
        from _foundry_offline.roster_catalog import CATALOG
        from _foundry_offline.roster_scope import validate as validate_scope, upgrade_policy as scoped_upgrades
        from _foundry_offline.ap_logic_v2 import select_camps_v2
        from _foundry_offline.constants import captured_building_location_id, cluster_clear_location_id

        cand_path = Path(__file__).resolve().parents[2] / 'build/archipelago/v2-8map-candidate-20261205/foundry-content-v2-8maps.json'
        b8 = select_camps_v2(json.loads(cand_path.read_text(encoding='utf-8')), 7)
        sc = validate_scope({
            'schemaVersion': 1, 'roster': 'all_nine', 'units': 'grouped',
            'upgrades': 'shared', 'campsPerMission': 7, 'catalogHash': CATALOG['catalogHash'],
        }, tuple(range(9)))
        slot = c.build_seed_data(
            b8, 'v2-exp-seed', 'Tester', 'nonce',
            starter_generals=tuple(range(9)),
            scope_policy=sc,
            upgrade_policy=scoped_upgrades(sc),
            skip_camp_context_review=True,
            reward_policy=RewardPolicy(unit_unlock_mode='grouped', initial_cash=5000).to_dict(),
            expanded_rewards_policy=exp_policy(),
            filler_policy=fill_policy(),
            medals_required_for_boss=5,
            camp_check_granularity='per_camp',
            pair_specific_camps=True,
            tech_building_checks_enabled=True,
            per_general_victories_enabled=True,
            warnings=['poolOverflowWarning: sample'],
        )
        self.assertEqual(slot['logicModel'], 'generalszh-foundry-v2-expanded-v1')
        self.assertEqual(slot['medalsRequiredForBoss'], 5)
        self.assertEqual(slot['campCheckGranularity'], 'per_camp')
        self.assertTrue(slot['pairSpecificCamps'])
        self.assertTrue(slot['techBuildingChecksEnabled'])
        self.assertTrue(slot['perGeneralVictoriesEnabled'])
        self.assertEqual(slot['warnings'], ['poolOverflowWarning: sample'])
        self.assertEqual(sum(len(m['capturedBuildings']) for m in slot['maps'].values()), len(b8['techBuildings']))
        self.assertEqual(sum(len(m['perGeneralVictories']) for m in slot['maps'].values()), 56)
        self.assertEqual(slot['maps']['boss']['perGeneralVictories'], [])
        # Boss has 0 camps in v3 82-camp pool (any synthetic boss camp stays shared without pairChecks); non-boss camps have pairChecks
        if slot['maps']['boss']['clusters']:
            boss_camp = slot['maps']['boss']['clusters'][0]
            self.assertNotIn('pairChecks', boss_camp)
            self.assertEqual(boss_camp['clearApLocationId'], cluster_clear_location_id('boss', int(boss_camp['clusterKey'][1:])))
        else:
            self.assertEqual(slot['maps']['boss']['clusters'], [])
        tank_camp = slot['maps']['tank']['clusters'][0]
        self.assertIn('pairChecks', tank_camp)
        self.assertNotIn('tank', tank_camp['pairChecks'])  # No mirror match
        self.assertGreater(slot['maps']['air_force']['capturedBuildings'][0]['apLocationId'], 270090000 - 1)
        self.assertEqual(
            slot['maps']['tank']['capturedBuildings'][0]['apLocationId'],
            captured_building_location_id('tank', 1),
        )


if __name__ == '__main__':
    unittest.main()
