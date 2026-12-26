"""Regression checks for Foundry's editor and reviewed reauthor input."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from copy import deepcopy
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from zipfile import ZipFile
import json

from test_foundry_content import c, fixtures, read
from test_mission_readiness import fixture, seal
from archipelago_build_foundry import REPO
from archipelago_reauthor_mission import TANK_CANDIDATE_PENDING, prepare, revise
from _foundry_offline.mission_readiness import validate_rules


PROPOSAL = REPO / 'build/archipelago/mission-world-readiness-20261116-a/proposals-e'
MATCHED = (REPO / 'build/archipelago/mission-camps-20261108-a/matched-build/native/foundry-contract'
           / 'Data/Archipelago/contracts/foundry_combat_profile.json')


class ReauthorSourceTests(unittest.TestCase):
    def setUp(self):
        source, *inputs = fixtures()
        source['validationIssues'] = [{'id': 'same', 'explanation': 'one'},
                                      {'id': 'same', 'explanation': 'two'},
                                      {'id': 'same', 'explanation': 'two'}]
        source['candidateReview'] = {'kind': 'explicit_authored_playtest_review', 'scope': 'Synthetic review',
                                     'proposalSha256': 'a' * 64, 'strictQualified': False}
        self.reference, _ = c.compile_content(source, *inputs)
        pack, _ = fixture()
        pack['sourceHash'] = self.reference['sourceHash']
        self.reference['missionRules'] = seal(pack)
        self.reference['playtestPoolVersion'] = 2
        self.reference['bundleHash'] = c.digest({key: value for key, value in self.reference.items() if key != 'bundleHash'})
        self.source = source

    def test_advice_and_diagnostic_reordering_preserve_the_exact_reference_source(self):
        source = deepcopy(self.source)
        source['clusters'][0]['derivedWeaknesses'] = [{'tagId': 'anti_rifle_infantry'}]
        source['validationIssues'].reverse()
        reference_before = deepcopy(self.reference)
        source_before = deepcopy(source)
        result = revise(self.reference, source)
        self.assertEqual(result['authoredSource'], self.source)
        self.assertEqual(result['sourceHash'], self.reference['sourceHash'])
        self.assertEqual(result['missionRules'], self.reference['missionRules'])
        self.assertEqual(result['playtestPoolVersion'], 2)
        self.assertEqual(self.reference, reference_before)
        self.assertEqual(source, source_before)

    def test_diagnostic_payload_multiplicity_and_authored_review_are_significant(self):
        def change_diagnostic(source):
            source['validationIssues'][0]['explanation'] = 'different'

        def remove_diagnostic(source):
            source['validationIssues'].pop()

        def change_review(source):
            source['candidateReview']['scope'] = 'Different review'

        def remove_review(source):
            del source['candidateReview']

        for change in (change_diagnostic, remove_diagnostic, change_review, remove_review):
            with self.subTest(change=change.__name__):
                source = deepcopy(self.source)
                change(source)
                result = revise(self.reference, source)
                self.assertEqual(result['authoredSource'], source)
                self.assertNotEqual(result['sourceHash'], self.reference['sourceHash'])
                self.assertNotIn('missionRules', result)
                self.assertEqual(result['playtestPoolVersion'], 2)

    def test_legacy_pool_remains_implicit(self):
        reference, _ = c.compile_content(*fixtures())
        self.assertNotIn('playtestPoolVersion', revise(reference, reference['authoredSource']))


class ReauthorEditorTests(unittest.TestCase):
    @unittest.skipUnless((PROPOSAL / 'content.provisional.json').is_file()
                         and (PROPOSAL / 'pool.arithmetic.json').is_file()
                         and MATCHED.is_file() and shutil.which('node')
                         and (REPO / 'tools/logic-foundry/node_modules/typescript').is_dir(),
                         'Recorded candidate fixtures and installed console TypeScript tooling required')
    def test_download_reopen_and_reauthor_recorded_candidate(self):
        reference_path = PROPOSAL / 'content.provisional.json'
        reference = read(reference_path)
        source = reference['authoredSource']
        self.assertEqual(len(source['missionAlternatives']), 99)
        self.assertEqual(len(reference['missionRules']['plans']), 10)
        self.assertEqual(sum(len(camp['units']) for camp in reference['camps']), 24)
        self.assertEqual(reference['combatProfile']['scaling']['gameDifficulty']['medium']['easy']['hpMult'], 2.5)
        with tempfile.TemporaryDirectory(prefix='generalsap-reauthor-roundtrip-') as temp:
            root = Path(temp)
            driver = REPO / 'tools/logic-foundry/scripts/verify-editor-roundtrip.mjs'
            result = subprocess.run([shutil.which('node'), str(driver), str(reference_path), str(root)],
                                    capture_output=True, text=True, timeout=25,
                                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            self.assertEqual(result.returncode, 0, result.stderr)
            no_edit = read(root / 'no-edit.json')
            self.assertNotEqual(c.digest(no_edit), reference['sourceHash'])
            policy = read(PROPOSAL / 'pool.arithmetic.json')['rewardPolicy']
            args = {'starter_generals': (0, 3, 6), 'reward_policy': policy,
                    'upgrade_policy': {'schemaVersion': 3, 'delivery': 'free'}}
            previous = c.build_seed_data(reference, 'offline-reference', 'OfflineTest', 'temporary', **args)
            output = root / 'revision'
            unchanged, slot = prepare(reference, no_edit, previous, policy, output, candidate_contract=MATCHED)
            self.assertEqual(slot['sourceHash'], reference['sourceHash'])
            self.assertEqual(read(output / 'authored-source.json'), source)
            self.assertEqual(read(output / 'content.json'), unchanged)
            with ZipFile(output / 'APWorld/generalszh.apworld') as archive:
                self.assertEqual(json.loads(archive.read('generalszh/data/foundry-content.json')), unchanged)
            self.assertEqual(unchanged['missionRules'], reference['missionRules'])
            self.assertEqual(unchanged['camps'], reference['camps'])
            self.assertEqual(unchanged['validation']['pending'], reference['validation']['pending'])

            edited_source = read(root / 'edit.json')
            edited = revise(reference, edited_source)
            self.assertEqual(edited['sourceHash'], c.digest(edited_source))
            self.assertNotEqual(edited['sourceHash'], reference['sourceHash'])
            self.assertNotIn('missionRules', edited)
            with self.assertRaisesRegex(ValueError, 'mismatched mission rules'):
                validate_rules(reference['missionRules'], edited['sourceHash'])
            for bundle in (unchanged, edited):
                self.assertEqual(bundle['playtestPoolVersion'], 2)
                self.assertEqual(bundle['combatProfileHash'], reference['combatProfileHash'])
                self.assertIn(TANK_CANDIDATE_PENDING, bundle['validation']['pending'])
                self.assertEqual(bundle['counters'], reference['counters'])
                self.assertEqual(bundle['identityRegistry'], reference['identityRegistry'])
                self.assertEqual([camp['units'] for camp in bundle['camps']],
                                 [camp['units'] for camp in reference['camps']])
            self.assertEqual(read(reference_path), reference)


if __name__ == '__main__':
    unittest.main()
