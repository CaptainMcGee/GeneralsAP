"""The combined command is fixed, bounded, fail-closed and never a launcher."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import archipelago_check_tank_opening as checks


class CombinedOpeningChecks(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.out = self.root/'build/archipelago/fresh'
        self.tools = self.root/'build/archipelago/tools'
        folder = self.root/'scripts/tests'
        folder.mkdir(parents=True)
        for name in ('check_reward_native.py', 'check_opening_recorder_native.py'):
            (folder/name).write_text('# inert checker placeholder')
        self.addCleanup(patch.stopall)
        patch.object(checks, 'REPO', self.root).start()
        self.verify = patch.object(checks, 'verify_tools').start()
        self.hashes = patch.object(checks, 'source_lock', return_value={'source': 'hash'}).start()
        self.runner = patch.object(checks, 'check', return_value={'native_exit_code': 0}).start()

    def test_default_inspection_does_not_write_or_run(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(checks.main([]), 0)
            self.assertEqual(checks.main(['--out', str(self.out)]), 0)
        self.assertFalse(self.out.exists())
        self.runner.assert_not_called()
        self.verify.assert_not_called()

    def test_check_requires_both_explicit_inputs(self):
        for args in (['check'], ['check','--out',str(self.out)], ['check','--toolchain',str(self.tools)]):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                checks.main(args)
        self.runner.assert_not_called()

    def test_launch_and_arbitrary_command_options_do_not_exist(self):
        for args in (['--launch'], ['check','--connect'], ['check','--command','generalszh.exe']):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                checks.main(args)
        self.runner.assert_not_called()
        self.verify.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_exact_order_budgets_and_no_launch_interface(self):
        result = checks.run(self.out, self.tools)
        self.assertEqual(result['status'], 'passed')
        self.assertTrue(result['sourceUnchanged'])
        self.assertFalse(result['gameplayVerified'] or result['gameLaunched'])
        expected = checks.commands(self.out.resolve(), self.tools.resolve())
        self.assertEqual([step[2] for step in expected], [180, 480, 600])
        self.assertEqual(len(self.runner.call_args_list), 3)
        for call, (name, command, timeout) in zip(self.runner.call_args_list, expected):
            self.assertEqual(call.args, (command, self.out/(name+'-worker'), timeout))
            self.assertEqual(call.kwargs, {'log_limit': 2*1024*1024})
            self.assertNotIn('--launch', command)
            self.assertNotIn('--connect', command)
            self.assertFalse(any(str(v).endswith('generalszh.exe') for v in command))
        self.assertIn('--opening-only', expected[1][1])
        self.assertIn('test_tank_opening_report', expected[0][1])
        self.assertEqual(json.loads((self.out/'result.json').read_text()), result)

    def test_existing_output_and_outside_paths_refuse_without_touching(self):
        self.out.mkdir(parents=True)
        saved = self.out/'keep.json';saved.write_bytes(b'old results')
        for out in (self.out, self.root/'outside', self.root/'build/archipelago', self.tools/'child'):
            with self.assertRaises(ValueError):checks.run(out, self.tools)
        self.assertEqual(saved.read_bytes(), b'old results')
        self.runner.assert_not_called();self.verify.assert_not_called()

    def test_missing_or_changed_tooling_refuses_before_output(self):
        self.verify.side_effect = ValueError('Changed compiler')
        with self.assertRaisesRegex(ValueError,'Changed compiler'):checks.run(self.out,self.tools)
        self.assertFalse(self.out.exists());self.runner.assert_not_called()
        self.verify.side_effect = None
        (self.root/'scripts/tests/check_opening_recorder_native.py').unlink()
        with self.assertRaisesRegex(ValueError,'checker missing'):checks.run(self.out,self.tools)
        self.assertFalse(self.out.exists());self.runner.assert_not_called()

    def test_failed_step_preserves_receipt_and_never_continues_or_retries(self):
        self.runner.side_effect = [{'native_exit_code':0}, RuntimeError('worker failed')]
        with self.assertRaisesRegex(RuntimeError,'worker failed'):checks.run(self.out,self.tools)
        record = json.loads((self.out/'result.json').read_text())
        self.assertEqual(record['status'],'failed')
        self.assertEqual(record['activeStep'],'native-opening')
        self.assertEqual([r['name'] for r in record['steps']],['python'])
        self.assertEqual(self.runner.call_count,2)
        before = (self.out/'result.json').read_bytes()
        with self.assertRaises(ValueError):checks.run(self.out,self.tools)
        self.assertEqual((self.out/'result.json').read_bytes(), before)

    def test_source_changes_stop_before_next_step(self):
        self.hashes.side_effect = [{'source':'old'}, {'source':'old'}, {'source':'new'}]
        with self.assertRaisesRegex(ValueError,'Source changed'):checks.run(self.out,self.tools)
        self.assertEqual(self.runner.call_count,1)
        self.assertEqual(json.loads((self.out/'result.json').read_text())['status'],'failed')

    def test_change_during_last_step_cannot_pass(self):
        self.hashes.side_effect = [{'source':'old'}]*4 + [{'source':'old','new-file':'new'}]
        with self.assertRaisesRegex(ValueError,'Source changed'):checks.run(self.out,self.tools)
        self.assertEqual(self.runner.call_count,3)
        self.assertFalse(json.loads((self.out/'result.json').read_text())['sourceUnchanged'])

    def test_interrupt_is_recorded_not_retried(self):
        self.runner.side_effect = KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):checks.run(self.out,self.tools)
        record = json.loads((self.out/'result.json').read_text())
        self.assertEqual(record['status'],'failed')
        self.assertEqual(record['activeStep'],'python')
        self.assertEqual(self.runner.call_count,1)


if __name__ == '__main__':
    unittest.main()
