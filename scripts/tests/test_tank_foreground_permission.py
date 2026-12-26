import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from archipelago_tank_once import load_module, NATIVE_POLICY


class ForegroundPermissionTests(unittest.TestCase):
    @unittest.skipUnless(NATIVE_POLICY.is_file(), 'Archived 46e5 native_case_permit.py not present')
    def test_exception_requires_fresh_exact_muted_case(self):
        policy = load_module(NATIVE_POLICY, '_tank_foreground_permission_tests')
        with tempfile.TemporaryDirectory() as folder, patch.object(policy, 'AUTHORITY', Path(folder)):
            root = Path(folder)
            exe, inputs = root / 'fake.exe', root / 'plan.json'
            exe.write_bytes(b'not executable, no process is started')
            plan = {'caseId': 'test', 'kind': 'generalsap_tank_one_shot_plan', 'executable': str(exe),
                    'audioMode': 'disabled-v1', 'hiddenLaunchAllowed': False, 'playerGeneral': 0,
                    'maxLaunches': 1, 'timeoutSeconds': 600}
            inputs.write_text(json.dumps(plan))
            now = time.time()
            grant = {'purpose': 'tank-mission-visible-muted-one-shot', 'foreground': True, 'muted': True,
                'state': 'authorized', 'maxLaunches': 1, 'project': policy.PROJECT, 'launcher': policy.LAUNCHER,
                'case': 'test', 'authorizationRef': 'Matthew: current test-only mock',
                'notBefore': now - 1, 'expiresAt': now + 60, 'inputs': str(inputs),
                'inputsSha256': policy.digest(inputs), 'executable': str(exe), 'executableSha256': policy.digest(exe)}
            for change in ({'muted': False}, {'purpose': 'historical-lab'}, {'expiresAt': now - 2},
                           {'case': 'different'}, {'inputsSha256': 'wrong'}):
                with self.subTest(change=change):
                    (root / 'current.json').write_text(json.dumps({**grant, **change}))
                    with self.assertRaises(RuntimeError): policy.enforce_background_only_policy(foreground_plan=inputs)
            (root / 'current.json').write_text(json.dumps(grant))
            policy.enforce_background_only_policy(foreground_plan=inputs)
            with self.assertRaises(RuntimeError): policy.enforce_background_only_policy()
            exe.write_bytes(b'changed')
            with self.assertRaises(RuntimeError): policy.enforce_background_only_policy(foreground_plan=inputs)


if __name__ == '__main__':
    unittest.main()
