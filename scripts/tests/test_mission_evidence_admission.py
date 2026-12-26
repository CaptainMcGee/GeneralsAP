"""Synthetic admission fixtures, never native mission or camp qualification."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from contextlib import contextmanager
import copy
import hashlib
import importlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from test_foundry_mission_defaults import make_bundle, make_world
from test_foundry_content import c, Route

mission = importlib.import_module('_foundry_offline.foundry_missions')
proof = importlib.import_module('_foundry_offline.mission_evidence')
rules = importlib.import_module('_foundry_offline.rules')
promotions = importlib.import_module('_foundry_offline.promotions')


def alternative(stage='hold', reference=None):
    return mission.MissionAlternative('air_force', stage, 'tank', reference or 'synthetic-'+stage, ('attacker',))


def context():
    return {'executableSha256': 'a'*64, 'mapSha256': 'b'*64,
            'loadedDataSha256': 'c'*64, 'observationContractId': 'synthetic-test-only'}


def record(alt, bundle):
    observation = json.dumps({'runId': 'synthetic-run', 'route': proof.route_identity(alt),
                              'complete': True, 'setupValid': True, 'stageEstablished': True})+'\n'
    return {'schemaVersion': 1, 'kind': 'generalsap_mission_evidence', 'evidenceId': alt.evidence_ref,
            'route': proof.route_identity(alt), 'sourceHash': bundle['sourceHash'],
            'combatProfileHash': bundle['combatProfileHash'], 'context': context(),
            'runId': 'synthetic-run', 'observation': observation,
            'observationSha256': hashlib.sha256(observation.encode()).hexdigest()}


def synthetic_verifier(data, expected):
    observed = json.loads(data)
    identity_ok = observed['runId'] == expected['runId'] and observed['route'] == expected['route']
    return proof.MissionObservationCheck(observed['complete'], observed['setupValid'],
        observed['stageEstablished'], () if identity_ok else ('wrong run or route',))


@contextmanager
def admitted(records):
    # Isolated test-only qualification. Production registries stay empty.
    with patch.dict(proof.MISSION_EVIDENCE_RECORDS, {r['evidenceId']: r for r in records}, clear=True), \
         patch.dict(proof.APPROVED_MISSION_EVIDENCE_HASHES,
                    {r['evidenceId']: c.digest(r) for r in records}, clear=True), \
         patch.dict(proof.CURRENT_MISSION_CONTEXTS, {('air_force', 'tank'): context()}, clear=True), \
         patch.dict(proof.OBSERVATION_VERIFIERS, {'synthetic-test-only': synthetic_verifier}, clear=True), \
         patch.object(mission, 'QUALIFIED_EVIDENCE_REFS', frozenset(r['evidenceId'] for r in records)):
        yield


class MissionEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.bundle = make_bundle('medium')
        self.alt = alternative()
        self.record = record(self.alt, self.bundle)

    def test_reference_alone_cannot_admit_route(self):
        self.assertEqual(proof.MISSION_EVIDENCE_RECORDS, {})
        self.assertEqual(proof.OBSERVATION_VERIFIERS, {})
        with patch.object(mission, 'QUALIFIED_EVIDENCE_REFS', frozenset({self.alt.evidence_ref})):
            with self.assertRaisesRegex(ValueError, 'Missing or malformed'):
                mission.validate_alternatives((self.alt,), self.bundle)
        self.assertEqual(mission.PROVEN_MISSION_ALTERNATIVES, ())

    def test_exact_reviewed_record_and_native_contract_are_both_required(self):
        with admitted([self.record]):
            mission.validate_alternatives((self.alt,), self.bundle)
            self.assertTrue(mission.mission_access(self.bundle, 'air_force', 'hold',
                Route('China', 'Tank'), lambda *a: True, 1, (self.alt,)))
            with patch.dict(proof.OBSERVATION_VERIFIERS, {}, clear=True):
                with self.assertRaisesRegex(ValueError, 'No qualified native observer'):
                    mission.validate_alternatives((self.alt,), self.bundle)
            with patch.dict(proof.APPROVED_MISSION_EVIDENCE_HASHES, {}, clear=True):
                with self.assertRaisesRegex(ValueError, 'independently approved'):
                    mission.validate_alternatives((self.alt,), self.bundle)

    def test_invalid_metadata_and_tampering_are_rejected(self):
        changes = ({'schemaVersion': True}, {'kind': 'combat_lab_evidence'}, {'runId': ''},
                   {'observation': ''}, {'observation': 'x'*(proof.OBSERVATION_LIMIT+1)},
                   {'observationSha256': '0'*64}, {'extra': 'self-approved'},
                   {'route': {**self.record['route'], 'stage': 'win'}},
                   {'evidenceId': 'different-reference'})
        for change in changes:
            with self.subTest(change=list(change)), admitted([self.record]):
                changed = {**self.record, **change}
                proof.MISSION_EVIDENCE_RECORDS[self.alt.evidence_ref] = changed
                with self.assertRaises(ValueError):
                    mission.validate_alternatives((self.alt,), self.bundle)
        with admitted([self.record]):
            proof.MISSION_EVIDENCE_RECORDS[self.alt.evidence_ref]['runId'] = 'changed-after-review'
            with self.assertRaisesRegex(ValueError, 'independently approved'):
                mission.validate_alternatives((self.alt,), self.bundle)

    def test_content_and_runtime_freshness_not_wall_clock_age(self):
        for key in ('sourceHash', 'combatProfileHash'):
            changed = {**self.record, key: 'f'*64}
            with self.subTest(key=key), admitted([changed]):
                with self.assertRaisesRegex(ValueError, 'stale content or combat'):
                    mission.validate_alternatives((self.alt,), self.bundle)
        for key in proof.CONTEXT_KEYS:
            with self.subTest(key=key), admitted([self.record]):
                proof.CURRENT_MISSION_CONTEXTS[('air_force', 'tank')] = {**context(), key: 'changed'}
                with self.assertRaisesRegex(ValueError, 'unverified or stale'):
                    mission.validate_alternatives((self.alt,), self.bundle)
        with admitted([self.record]):
            stale = copy.deepcopy(self.bundle)
            stale['authoredSource']['missions'][0]['label'] = 'changed without updating source hash'
            with self.assertRaisesRegex(ValueError, 'current verified content'):
                mission.validate_alternatives((self.alt,), stale)
            with self.assertRaises(ValueError):
                mission.validate_alternatives((self.alt,))

    def test_incomplete_suspect_and_unestablished_stages_never_admitted(self):
        for verdict in (
            proof.MissionObservationCheck(False, True, True, ()),
            proof.MissionObservationCheck(True, False, True, ()),
            proof.MissionObservationCheck(True, True, False, ()),
            proof.MissionObservationCheck(True, True, True, ('interrupted',)),
            proof.MissionObservationCheck(1, True, True, ()),
            {'complete': True, 'setup_valid': True, 'stage_established': True, 'issues': ()},
        ):
            with self.subTest(verdict=verdict), admitted([self.record]):
                with patch.dict(proof.OBSERVATION_VERIFIERS,
                                {'synthetic-test-only': lambda *args, v=verdict: v}):
                    with self.assertRaisesRegex(ValueError, 'incomplete, questionable'):
                        mission.validate_alternatives((self.alt,), self.bundle)
        with admitted([self.record]):
            with patch.dict(proof.OBSERVATION_VERIFIERS,
                            {'synthetic-test-only': lambda *args: (_ for _ in ()).throw(RuntimeError('bad record'))}):
                with self.assertRaisesRegex(ValueError, 'verification failed'):
                    mission.validate_alternatives((self.alt,), self.bundle)

    def test_same_source_proof_cannot_be_borrowed_for_another_general_or_loadout(self):
        for changed in (
            mission.MissionAlternative('air_force', 'hold', 'nuke', self.alt.evidence_ref, ('attacker',)),
            mission.MissionAlternative('air_force', 'win', 'tank', self.alt.evidence_ref, ('attacker',)),
            mission.MissionAlternative('air_force', 'hold', 'tank', self.alt.evidence_ref, ('attacker',), ('SCIENCE_Test',)),
        ):
            with admitted([self.record]), self.assertRaises(ValueError):
                mission.validate_alternatives((changed,), self.bundle)

    def test_real_ap_rules_and_promotion_pool_share_the_admission_gate(self):
        hold, win = self.alt, alternative('win')
        records = [record(hold, self.bundle), record(win, self.bundle)]
        before = copy.deepcopy(self.bundle)
        with admitted(records), patch.object(mission, 'PROVEN_MISSION_ALTERNATIVES', (hold, win)):
            world, locations, _, state = make_world(self.bundle, mode=1)
            rules.set_rules(world)
            location = locations['Mission Victory - Air Force General']
            self.assertFalse(location.access_rule(state))
            for name in ('Shared Rocket Infantry', 'Shared War Factories and Arms Dealers'):
                state.prog_items[1][name] += 1
            self.assertTrue(location.access_rule(state))
            promotions.referenced_promotion_items(self.bundle, world.starter_generals)
            proof.APPROVED_MISSION_EVIDENCE_HASHES.clear()
            with self.assertRaises(ValueError):
                location.access_rule(state)
            with self.assertRaises(ValueError):
                promotions.referenced_promotion_items(self.bundle, world.starter_generals)
        self.assertEqual(self.bundle, before)

    def test_existing_packager_includes_admission_code_in_directory_and_archive(self):
        from archipelago_package_foundry import stage
        profile = {'combatProfileHash': self.bundle['combatProfileHash'], 'profile': self.bundle['combatProfile']}
        with tempfile.TemporaryDirectory() as folder, patch('archipelago_package_foundry.read', return_value=profile):
            output = Path(folder)/'candidate'
            receipt = stage(self.bundle, output)
            name = 'generalszh/mission_evidence.py'
            data = (output/name).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), receipt['files'][name])
            with zipfile.ZipFile(output/'generalszh.apworld') as archive:
                self.assertEqual(archive.read(name), data)
        self.assertEqual(proof.MISSION_EVIDENCE_RECORDS, {})
        self.assertEqual(mission.PROVEN_MISSION_ALTERNATIVES, ())


if __name__ == '__main__':
    unittest.main()
