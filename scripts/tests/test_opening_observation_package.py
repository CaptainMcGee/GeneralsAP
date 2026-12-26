"""Private recorder packaging and real preflight checks; no game services."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import archipelago_opening_observation as recorder
import archipelago_tank_once as once
import archipelago_prepare_tank_slice_check as prep
from archipelago_build_foundry import REPO
from archipelago_integration_snapshot import sha
import test_tank_player_case as legacy
write = legacy.write


class RecorderPackageTests(unittest.TestCase):
    def seal(self, case, plan=None):
        if plan is not None: write(case/'launch-plan.json', plan)
        manifest = once.read(case/'case-manifest.json')
        manifest['files'] = {p.relative_to(case).as_posix(): sha(p)
            for p in case.rglob('*') if p.is_file() and p.name != 'case-manifest.json'}
        write(case/'case-manifest.json', manifest)

    def case(self, root):
        case, runtime = legacy.PlayerCaseTests().make_case(root)
        plan = once.read(case/'launch-plan.json')
        case_id = 'tank-mission04-fixture'
        slot = {'seedId': 'OFFLINE-'+case_id.upper(), 'slotName': 'TankSliceReview',
            'sessionNonce': case_id+'-not-live', 'sourceHash': 'a'*64,
            'combatProfileHash': 'b'*64, 'startingMoneyPolicy': {'initialCash': 3000}}
        profile = case/'Profile/UserData/Archipelago'
        for name in ('LocalBridgeSession.json', 'Bridge-Inbound.json'):
            value = once.read(profile/name)
            value.update({k: slot[k] for k in ('seedId', 'slotName', 'sessionNonce', 'startingMoneyPolicy')})
            write(profile/name, value)
        write(profile/'Seed-Slot-Data.json', slot)
        inbound = once.read(profile/'Bridge-Inbound.json')
        inbound['slotDataHash'] = 'sha256:'+sha(profile/'Seed-Slot-Data.json')
        write(profile/'Bridge-Inbound.json', inbound)
        write(runtime/'Inputs/Seed-Slot-Data.fixture.json', slot)
        config = recorder.configuration(case_id, slot, '1'*32)
        candidate = root/'candidate'
        pins = {str(REPO/name): sha(REPO/name) for name in recorder.NATIVE_FILES}
        write(candidate/'source-lock.json', pins)
        receipt = {'sha256': plan['candidateSha256'], 'sourceLockSha256': sha(candidate/'source-lock.json'),
            'openingObservation': recorder.capability(REPO, pins), 'linked': True, 'installed': False, 'launched': False}
        write(candidate/'candidate.json', receipt)
        manifest = once.read(case/'case-manifest.json')
        manifest['sourceLocks'].update({str(candidate/name): sha(candidate/name) for name in ('candidate.json', 'source-lock.json')})
        write(case/'case-manifest.json', manifest)
        plan.update(caseId=case_id, openingCheck={'initialCash': 3000},
            openingObservation={'configuration': config, 'candidateReceipt': str(candidate/'candidate.json')})
        write(profile/recorder.FILENAME, config)
        self.seal(case, plan)
        return case, plan, profile, candidate

    def test_opt_in_is_read_only_and_keeps_launch_refusal(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(once, 'verify_layout'):
            root = Path(temp)
            case, plan, _, _ = self.case(root)
            before = {str(p): p.read_bytes() for p in root.rglob('*') if p.is_file()}
            result = once.preflight(case/'launch-plan.json')
            self.assertEqual(result, plan)
            self.assertFalse(result['launchAuthorized'])
            self.assertEqual(before, {str(p): p.read_bytes() for p in root.rglob('*') if p.is_file()})
            if once.NATIVE_POLICY.is_file():
                with self.assertRaisesRegex(RuntimeError, 'Background-only policy'):
                    once.main(['--plan', str(case/'launch-plan.json'), '--launch'])
            self.assertFalse((case/'one-shot-reserved.json').exists())

    def test_legacy_still_rejects_undeclared_recorder(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(once, 'verify_layout'):
            case, plan, _, _ = self.case(Path(temp))
            del plan['openingObservation']; self.seal(case, plan)
            with self.assertRaisesRegex(ValueError, 'Undeclared'): once.preflight(case/'launch-plan.json')

    def test_missing_config_or_extra_results_never_pass_preflight(self):
        for filename in (recorder.FILENAME, 'TankOpeningObservation.ndjson', 'TankOpeningObservation.status.json'):
            with self.subTest(filename=filename), tempfile.TemporaryDirectory() as temp, patch.object(once, 'verify_layout'):
                case, _, profile, _ = self.case(Path(temp))
                if filename == recorder.FILENAME: (profile/filename).unlink()
                else: write(profile/filename, {'old': 'evidence'})
                self.seal(case)
                with self.assertRaises(ValueError): once.preflight(case/'launch-plan.json')

    def test_wrong_case_or_any_binding_or_scope_is_rejected(self):
        for key, value in (('caseId', 'other'), ('seedId', 'other'), ('slotName', 'other'),
            ('sessionNonce', 'other'), ('sourceHash', 'c'*64), ('combatProfileHash', 'c'*64),
            ('schemaVersion', True), ('enabled', False), ('runId', 'bad')):
            with self.subTest(key=key), tempfile.TemporaryDirectory() as temp, patch.object(once, 'verify_layout'):
                case, plan, profile, _ = self.case(Path(temp))
                plan['openingObservation']['configuration'][key] = value
                write(profile/recorder.FILENAME, plan['openingObservation']['configuration'])
                self.seal(case, plan)
                with self.assertRaises(ValueError): once.preflight(case/'launch-plan.json')

    def test_config_and_plan_must_match_and_no_duplicate_or_oversized_json(self):
        for mode in ('different', 'duplicate', 'oversize'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as temp, patch.object(once, 'verify_layout'):
                case, plan, profile, _ = self.case(Path(temp))
                config = deepcopy(plan['openingObservation']['configuration'])
                if mode == 'different':
                    config['runId'] = '2'*32; raw = json.dumps(config)
                elif mode == 'duplicate': raw = json.dumps(config)[:-1]+',"enabled":true}'
                else: raw = ' '*4097
                (profile/recorder.FILENAME).write_text(raw)
                self.seal(case)
                with self.assertRaises(ValueError): once.preflight(case/'launch-plan.json')

    def test_candidate_capability_is_required_and_exact(self):
        for mode in ('absent', 'version', 'hash', 'unlinked', 'launched', 'wrong_exe', 'wrong_lock'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as temp, patch.object(once, 'verify_layout'):
                case, _, _, candidate = self.case(Path(temp))
                receipt = once.read(candidate/'candidate.json')
                if mode == 'absent': del receipt['openingObservation']
                elif mode == 'version': receipt['openingObservation']['schemaVersion'] = 2
                elif mode == 'hash': receipt['openingObservation']['sourceHashes'][recorder.NATIVE_FILES[0]] = 'd'*64
                elif mode == 'unlinked': receipt['linked'] = False
                elif mode == 'launched': receipt['launched'] = True
                elif mode == 'wrong_exe': receipt['sha256'] = 'wrong'
                else: receipt['sourceLockSha256'] = 'wrong'
                write(candidate/'candidate.json', receipt)
                manifest = once.read(case/'case-manifest.json')
                manifest['sourceLocks'][str(candidate/'candidate.json')] = sha(candidate/'candidate.json')
                write(case/'case-manifest.json', manifest)
                with self.assertRaises(ValueError): once.preflight(case/'launch-plan.json')

    def test_unpinned_candidate_receipt_fails(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(once, 'verify_layout'):
            case, _, _, candidate = self.case(Path(temp))
            manifest = once.read(case/'case-manifest.json')
            del manifest['sourceLocks'][str(candidate/'candidate.json')]
            write(case/'case-manifest.json', manifest)
            with self.assertRaisesRegex(ValueError, 'not pinned'): once.preflight(case/'launch-plan.json')

    def test_recorder_requires_explicit_opening_case_before_copy_or_worker(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); out = root/'build/archipelago/new'
            with patch.object(prep, 'REPO', root), patch.object(prep, 'plain_path'), \
                    patch.object(prep, 'verify_package', return_value=({}, {})), \
                    patch.object(prep, 'collect_assets') as copy, patch.object(prep, 'check') as worker:
                with self.assertRaisesRegex(ValueError, 'explicit opening'):
                    prep.prepare(root, root, root, out, record_opening=True)
                copy.assert_not_called(); worker.assert_not_called()
                self.assertFalse(out.exists())


if __name__ == '__main__': unittest.main()
