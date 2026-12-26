from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import archipelago_tank_once as once
from archipelago_prepare_tank_player import prepare, wrapper


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding='utf-8')


def profile(folder):
    slot = {'seedId': 'TEST', 'slotName': 'TEST', 'sessionNonce': 'TEST'}
    session = {**slot, 'receivedItems': deepcopy(once.ITEMS), 'sessionOptions': deepcopy(once.OPTIONS),
        'lastAppliedReceivedItemSequence': -1, 'startingGenerals': [0, 3, 6], 'unlockedGenerals': [0, 3, 6]}
    for name in ('completedChecks', 'completedLocations', 'capturedBuildingState', 'supplyPileState',
                 'unlockedUnits', 'unlockedBuildings', 'unlockedGroupIds'):
        session[name] = []
    write(folder / 'Seed-Slot-Data.json', slot)
    inbound = {**session, 'slotDataVersion': 3, 'slotDataPath': 'Seed-Slot-Data.json',
               'slotDataHash': 'sha256:' + once.sha(folder / 'Seed-Slot-Data.json')}
    write(folder / 'LocalBridgeSession.json', session)
    write(folder / 'Bridge-Inbound.json', inbound)
    (folder / 'Bridge-Events.jsonl').write_text('')
    return session, inbound, slot


class FakePermit:
    def __init__(self, parent):
        self.reserved = False
        self.reservation = parent / 'external-reservation.json'
        self.snapshot = b'owned case'
        self.consume = Mock()
        self.validate = Mock()

    def reserve(self):
        self.reservation.write_bytes(self.snapshot)
        self.reserved = True


class PlayerCaseTests(unittest.TestCase):
    def test_minimal_profile_has_no_progress_or_extra_grants(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            _, _, slot = profile(root)
            result = once.profile_check(root, {'receivedItems': once.ITEMS}, slot)
            self.assertEqual(result['receivedItems'], once.ITEMS)
            self.assertEqual(result['completedChecks'], [])

    def test_extra_progress_unlocks_items_and_changed_settings_fail(self):
        for filename in ('LocalBridgeSession.json', 'Bridge-Inbound.json'):
            for key, value in (('completedChecks', ['fake']), ('completedLocations', [123]),
                    ('unlockedUnits', ['extra']), ('receivedItems', []), ('startingGenerals', [3]),
                    ('sessionOptions', {**once.OPTIONS, 'productionMultiplier': 2})):
                with self.subTest(file=filename, key=key), tempfile.TemporaryDirectory() as folder:
                    root = Path(folder)
                    _, _, slot = profile(root)
                    document = once.read(root / filename)
                    document[key] = value
                    write(root / filename, document)
                    with self.assertRaises(ValueError): once.profile_check(root, {'receivedItems': once.ITEMS}, slot)

    def test_wrong_session_hash_and_consumed_receipt_fail(self):
        for filename, key, value in (('Bridge-Inbound.json', 'seedId', 'WRONG'),
                ('Bridge-Inbound.json', 'slotDataHash', 'wrong'),
                ('LocalBridgeSession.json', 'lastAppliedReceivedItemSequence', 0)):
            with self.subTest(key=key), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                _, _, slot = profile(root)
                document = once.read(root / filename)
                document[key] = value
                write(root / filename, document)
                with self.assertRaises(ValueError): once.profile_check(root, {'receivedItems': once.ITEMS}, slot)

    def test_flags_or_old_outbound_progress_are_rejected(self):
        for name in ('Enable-Runtime-Smoke.flag', 'Bridge-Outbound.json'):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                _, _, slot = profile(root)
                (root / name).write_text('unexpected')
                with self.assertRaisesRegex(ValueError, 'unexpected files'):
                    once.profile_check(root, {'receivedItems': once.ITEMS}, slot)

    def make_case(self, root):
        case = root / 'case'
        runtime = root / 'runtime'
        private = case / 'Profile/UserData'
        _, _, slot = profile(private / 'Archipelago')
        write(runtime / 'Inputs/LocalBridgeSession.fixture.json', {'receivedItems': once.ITEMS})
        write(runtime / 'Inputs/Seed-Slot-Data.fixture.json', slot)
        write(runtime / 'runtime-manifest.json', {'candidateSha256': 'candidate'})
        plan = {'kind': 'generalsap_tank_one_shot_plan', 'launchAuthorized': False,
            'maxLaunches': 1, 'timeoutSeconds': 600, 'runtime': str(runtime), 'candidateSha256': 'candidate',
            'nativePolicyModule': str(once.NATIVE_POLICY), 'consoleHelperModule': str(once.NATIVE_POLICY.parent / 'combat_lab_console_worker.py'),
            'userData': str(private), 'executable': str(runtime / 'Game/generalszh.exe'),
            'workingDirectory': str(runtime / 'Game'), 'arguments': once.arguments(runtime, private)}
        write(case / 'launch-plan.json', plan)
        write(case / 'case-manifest.json', {'kind': 'generalsap_private_tank_player_case', 'launchAuthorized': False,
            'files': {p.relative_to(case).as_posix(): once.sha(p) for p in case.rglob('*') if p.is_file()},
            'sourceLocks': {str(runtime / 'runtime-manifest.json'): once.sha(runtime / 'runtime-manifest.json')}})
        return case, runtime

    def test_offline_preflight_is_read_only_and_rejects_tampering(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(once, 'verify_layout'):
            case, _ = self.make_case(Path(folder))
            before = {str(p): p.read_bytes() for p in case.rglob('*') if p.is_file()}
            self.assertFalse(once.preflight(case / 'launch-plan.json')['launchAuthorized'])
            self.assertEqual(before, {str(p): p.read_bytes() for p in case.rglob('*') if p.is_file()})
            write(case / 'launch-plan.json', {'kind': 'changed'})
            with self.assertRaisesRegex(ValueError, 'changed'): once.preflight(case / 'launch-plan.json')

    def test_offline_preflight_rejects_source_drift_or_previous_attempt(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(once, 'verify_layout'):
            case, runtime = self.make_case(Path(folder))
            write(runtime / 'runtime-manifest.json', {'candidateSha256': 'candidate', 'changed': True})
            with self.assertRaisesRegex(ValueError, 'source lock'): once.preflight(case / 'launch-plan.json')
            write(case / 'one-shot-reserved.json', {'preserve': True})
            with self.assertRaisesRegex(ValueError, 'already reserved'): once.preflight(case / 'launch-plan.json')

    @unittest.skipUnless(once.NATIVE_POLICY.is_file(), 'Archived 46e5 native_case_permit.py not present')
    def test_launch_refuses_before_reading_plan_or_reserving_anything(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(once, 'preflight') as flight:
            missing = Path(folder) / 'missing-plan.json'
            with self.assertRaisesRegex(RuntimeError, 'Background-only policy'):
                once.main(['--plan', str(missing), '--launch'])
            flight.assert_not_called()
            self.assertEqual(list(Path(folder).iterdir()), [])

    @unittest.skipUnless(once.NATIVE_POLICY.is_file(), 'Archived 46e5 native_case_permit.py not present')
    def test_direct_foreground_entry_also_refuses_before_win32_helpers(self):
        with self.assertRaisesRegex(RuntimeError, 'Background-only policy'):
            once.foreground_game({}, None)

    def test_wrapper_defaults_to_check_and_pins_runner(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            python, runner = root / "py'thon.exe", root / 'runner.py'
            python.write_bytes(b'python')
            runner.write_bytes(b'runner')
            text = wrapper(python, runner, root / 'launch-plan.json')
            self.assertIn("py''thon.exe", text)
            self.assertIn("if ($Launch) { $RunnerArguments += '--launch' }", text)
            self.assertIn(once.sha(runner), text)
            self.assertNotIn('Start-Process', text)

    def test_success_is_one_attempt_only_and_preserves_receipt(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            case = root / 'case'
            plan = {'caseId': 'test'}
            write(case / 'launch-plan.json', plan)
            permit = FakePermit(root)
            runner = Mock(return_value={'status': 'exited', 'exitCode': 0})
            once.perform_once(case / 'launch-plan.json', plan, permit, runner)
            runner.assert_called_once()
            permit.consume.assert_called_once()
            saved = (case / 'attempt-result.json').read_bytes()
            with self.assertRaises(FileExistsError):
                once.perform_once(case / 'launch-plan.json', plan, FakePermit(root), runner)
            self.assertEqual((case / 'attempt-result.json').read_bytes(), saved)
            runner.assert_called_once()
            self.assertFalse(permit.reservation.exists())

    def test_failed_creation_or_interrupt_is_recorded_without_retry(self):
        for error in (OSError('mock process creation failed'), KeyboardInterrupt()):
            with self.subTest(error=type(error).__name__), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                case = root / 'case'
                plan = {'caseId': 'test'}
                write(case / 'launch-plan.json', plan)
                permit = FakePermit(root)
                runner = Mock(side_effect=error)
                with self.assertRaises(type(error)): once.perform_once(case / 'launch-plan.json', plan, permit, runner)
                self.assertEqual(once.read(case / 'attempt-result.json')['status'], 'interrupted_or_failed')
                self.assertTrue((case / 'one-shot-reserved.json').exists())
                runner.assert_called_once()
                self.assertFalse(permit.reservation.exists())

    def test_failed_consumption_never_calls_runner(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            case = root / 'case'
            plan = {'caseId': 'test'}
            write(case / 'launch-plan.json', plan)
            permit = FakePermit(root)
            permit.consume.side_effect = RuntimeError('permit changed')
            runner = Mock()
            with self.assertRaisesRegex(RuntimeError, 'permit changed'):
                once.perform_once(case / 'launch-plan.json', plan, permit, runner)
            runner.assert_not_called()

    def test_changed_unrelated_reservation_is_never_removed(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            case = root / 'case'
            plan = {'caseId': 'test'}
            write(case / 'launch-plan.json', plan)
            permit = FakePermit(root)
            def runner(*_):
                permit.reservation.write_bytes(b'someone else')
                return {'status': 'exited', 'exitCode': 0}
            once.perform_once(case / 'launch-plan.json', plan, permit, runner)
            self.assertEqual(permit.reservation.read_bytes(), b'someone else')

    def test_existing_player_case_is_never_replaced(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write(root / 'saved.json', {'preserve': True})
            before = (root / 'saved.json').read_bytes()
            with self.assertRaisesRegex(ValueError, 'NEW'): prepare(root, root)
            self.assertEqual((root / 'saved.json').read_bytes(), before)

    @unittest.skipUnless((once.NATIVE_POLICY.parent / 'combat_lab_console_worker.py').is_file(), 'Archived 46e5 combat_lab_console_worker.py not present')
    def test_foreground_lifecycle_with_mock_kernel_only(self):
        types = once.load_module(once.NATIVE_POLICY.parent / 'combat_lab_console_worker.py', '_tank_test_kernel_types')
        for mode in ('normal', 'timeout', 'assignment-failed'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                events = []
                plan = {'executable': 'fake-game.exe', 'arguments': ['-win'],
                        'workingDirectory': str(root), 'consoleHelperModule': 'mock', 'timeoutSeconds': 600}
                write(root / 'plan.json', plan)
                permit = SimpleNamespace(inputs=root / 'plan.json', executable=Path('fake-game.exe'), validate=Mock())
                def create(exe, command, _, __, inherit, flags, env, cwd, startup, pi):
                    self.assertFalse(inherit)
                    self.assertEqual(flags, 4)
                    self.assertEqual(startup._obj.startup.show, 1)
                    self.assertEqual(startup._obj.startup.cb, once.c.sizeof(types.STARTUP))
                    pi._obj.process, pi._obj.thread, pi._obj.pid = 102, 103, 104
                    events.append('create')
                    return True
                def assign(*_):
                    events.append('assign')
                    return mode != 'assignment-failed'
                def resume(*_):
                    events.append('resume')
                    return 1
                def exit_code(handle, output):
                    output._obj.value = 0
                    return True
                def account(handle, kind, output, *_):
                    output._obj.active = 0
                    return True
                k = SimpleNamespace(CreateJobObjectW=Mock(return_value=101), SetInformationJobObject=Mock(return_value=True),
                    CreateProcessW=Mock(side_effect=create), AssignProcessToJobObject=Mock(side_effect=assign),
                    ResumeThread=Mock(side_effect=resume), WaitForSingleObject=Mock(side_effect=[258, 0] if mode == 'timeout' else [0]),
                    GetExitCodeProcess=Mock(side_effect=exit_code), QueryInformationJobObject=Mock(side_effect=account),
                    TerminateJobObject=Mock(return_value=True), TerminateProcess=Mock(return_value=True), CloseHandle=Mock())
                policy = SimpleNamespace(require_permit=Mock())
                with patch.object(types, '_kernel', return_value=k), \
                        patch.object(once, 'load_module', side_effect=[policy, types]):
                    if mode == 'assignment-failed':
                        with self.assertRaises(OSError): once.foreground_game(plan, permit)
                        k.TerminateProcess.assert_called_once_with(102, 126)
                        k.ResumeThread.assert_not_called()
                    else:
                        result = once.foreground_game(plan, permit)
                        self.assertEqual(result['status'], 'timeout' if mode == 'timeout' else 'exited')
                        self.assertLess(events.index('assign'), events.index('resume'))
                        k.TerminateProcess.assert_not_called()
                    k.CreateProcessW.assert_called_once()
                    self.assertIn(unittest.mock.call(101), k.CloseHandle.call_args_list)
                    self.assertIn(unittest.mock.call(102), k.CloseHandle.call_args_list)


if __name__ == '__main__':
    unittest.main()
