"""Recovery must preserve provenance, suspicion and historical-only boundaries."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
import copy
import json
from pathlib import Path
import tempfile
import unittest
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from archipelago_build_foundry import load_compiler
from archipelago_integration_snapshot import sha
from archipelago_recover_saved_evidence import (bound_cases, identity, proven_source_hashes,
                                              raw_matches, records, same_executable_snapshots)
from test_foundry_content import fixtures


class RecoveryTests(unittest.TestCase):
    def test_core_match_rejects_altered_outcome_health_seed_and_identity(self):
        row = {'experimentId': 'e', 'caseId': 'c', 'attemptId': 'a', 'seed': 7,
               'defenderHealthPct': 20, 'result': 'loss', 'evidenceStatus': 'needs_review'}
        self.assertTrue(raw_matches(row, copy.deepcopy(row)))
        for key, value in (('seed', 8), ('result', 'win'), ('defenderHealthPct', 0),
                           ('experimentId', 'other'), ('attemptId', 'other'), ('evidenceStatus', 'usable')):
            self.assertFalse(raw_matches(row, row | {key: value}), key)

    def test_annotation_does_not_erase_suspicion(self):
        raw = {'attemptId': 'a', 'evidenceStatus': 'usable'}
        exported = raw | {'reviewReasons': ['participation_failure']}
        self.assertTrue(raw_matches(exported, raw))
        self.assertEqual(exported['reviewReasons'], ['participation_failure'])
        self.assertFalse(raw_matches(raw, exported))

    def test_raw_upgrade_and_participation_changes_are_not_ignored(self):
        raw = {'attemptId': 'a', 'defenderUpgrades': ['autoloader'], 'participation': [1, 2]}
        self.assertFalse(raw_matches(raw | {'defenderUpgrades': []}, raw))
        self.assertFalse(raw_matches(raw | {'participation': []}, raw))

    def test_identity_keeps_retries_and_experiments_separate(self):
        first = {'experimentId': 'e', 'caseId': 'c', 'attemptId': 'a'}
        self.assertNotEqual(identity(first), identity(first | {'attemptId': 'retry'}))
        self.assertNotEqual(identity(first), identity(first | {'experimentId': 'other'}))

    def test_extracts_diagnostics_conflicts_and_trials_without_promoting(self):
        document = {'recommendations': [{'trials': [{'id': 1}]}],
                    'diagnosticAttempts': [{'id': 2}], 'conflictingAttempts': [{'attempts': [{'id': 3}]}]}
        self.assertEqual(list(records(document)), [{'id': 1}, {'id': 2}, {'id': 3}])
        self.assertEqual(document['diagnosticAttempts'], [{'id': 2}])

    def test_source_lock_must_be_hash_bound_and_cannot_hide_disagreement(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'lock.json'
            path.write_text(json.dumps({'sources': {'source/a.cpp': 'old'}}))
            hashes = {str(path): sha(path)}
            profile = {'inputHashes': {'a.cpp': 'new'}}
            self.assertEqual(proven_source_hashes({'fileHashes': {}}, [path], hashes, profile), {})
            result = proven_source_hashes({'fileHashes': {'lock': sha(path)}}, [path], hashes, profile)
            self.assertFalse(result['a.cpp'][0]['matchesCurrent'])
            self.assertEqual(result['a.cpp'][0]['hashes'], ['old'])

    def test_unfrozen_case_file_cannot_bind(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'fight.cases.json'
            path.write_text('{"cases": []}')
            self.assertEqual(bound_cases({'manifest': {'fileHashes': {}}}, [path], {str(path): sha(path)}),
                             (None, None, None))

    def test_snapshot_requires_exact_executable_and_reports_missing_or_changed_sources(self):
        manifest = {'fileHashes': {'/runtime/generalszh.exe': 'exe'}}
        profile = {'inputHashes': {'a.cpp': 'new', 'b.cpp': 'same'}}
        snapshots = [(Path('wrong.json'), {'/generalszh.exe': 'other', '/a.cpp': 'new'}),
                     (Path('right.json'), {'/generalszh.exe': 'exe', '/a.cpp': 'old'})]
        result = same_executable_snapshots(manifest, snapshots, profile)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]['mismatchedInputs'], ['a.cpp'])
        self.assertEqual(result[0]['missingInputs'], ['b.cpp'])
        self.assertEqual(result[0]['proofKind'], 'same_executable_snapshot_not_compilation_attestation')

    def test_classification_preserves_suspect_trials(self):
        _, evidence, *_ = fixtures()
        self.assertTrue(evidence['recommendations'])
        # Existing compiler tests cover valid case binding; recovery must retain all records.
        trials = list(records(evidence))
        trials[0]['reviewReasons'] = ['bad_participation']
        from _foundry_offline.foundry_evidence import classify
        self.assertEqual(classify(trials[:3])[0], 'uncertain')
        self.assertEqual(trials[0]['reviewReasons'], ['bad_participation'])

    def test_binding_real_case_content_preserves_diagnostic_purpose(self):
        compiler = load_compiler()
        _, original, *_ = fixtures()
        trial = copy.deepcopy(original['recommendations'][0]['trials'][0])
        case = trial | {'id': trial['matchupId'], 'purpose': 'diagnostic', 'defenderTier': 'easy'}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'fight.cases.json'
            path.write_text(json.dumps({'schemaVersion': 2, 'cases': [case]}))
            manifest = {'schemaVersion': 2, 'kind': 'combat_lab_experiment',
                        'settings': {}, 'fileHashes': {'/frozen/cases': sha(path)}}
            manifest['experimentId'] = compiler.digest(manifest)
            trial['experimentId'] = manifest['experimentId']
            document = {'manifest': manifest, 'diagnosticAttempts': [trial]}
            frozen, _, rebuilt = bound_cases(document, [path], {str(path): sha(path)})
            self.assertEqual(frozen, path)
            self.assertEqual(len(rebuilt['diagnosticAttempts']), 1)
            self.assertEqual(rebuilt['recommendations'], [])
            document['diagnosticAttempts'][0]['attackerCount'] += 1
            _, _, rebuilt = bound_cases(document, [path], {str(path): sha(path)})
            self.assertEqual(rebuilt['diagnosticAttempts'], [])


if __name__ == '__main__':
    unittest.main()
