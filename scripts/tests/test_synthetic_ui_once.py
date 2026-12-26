"""Real one-shot lifecycle against temporary grants and inert runner; no processes."""
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

_THIS_DIR = str(Path(__file__).resolve().parent)
_SCRIPTS_DIR = str(Path(__file__).resolve().parents[1])
for _p in (_SCRIPTS_DIR, _THIS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import archipelago_ui_once as ui
import test_synthetic_ui_admission as admission_tests


@unittest.skipUnless(admission_tests.POLICY.is_file(), 'Archived 46e5 native_case_permit.py not present')
class UiOnceTests(unittest.TestCase):
    def setUp(self):
        fixture = admission_tests.UiAdmissionTests('test_scope_rejections')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.f = fixture
        self.p = fixture.policy
        self.plan = copy.deepcopy(fixture.plan)
        self.plan.update(schemaVersion=1,launchAuthorized=False)
        self.path = fixture.repo/'build/archipelago/ap-synthetic-ui-case-test/launch-plan.json'
        self.path.parent.mkdir()
        fixture.plan_path=self.path
        fixture.plan=self.plan
        manifest=json.loads(fixture.manifest.read_text())
        for file in (fixture.runtime/'Game').rglob('*'):
            if file.is_file(): manifest['files'][file.relative_to(fixture.runtime).as_posix()]=self.p.digest(file)
        fixture.manifest.write_text(json.dumps(manifest))
        self.p.UI_MANIFEST_HASH=self.p.digest(fixture.manifest)
        self.plan['runtimeManifestSha256']=self.p.UI_MANIFEST_HASH
        fixture.record['harnessArgs']=['--plan',str(self.path),'--launch']
        fixture.record['inputs']=str(self.path)
        fixture.save()
        for name,value in [('ROOT',fixture.repo),('MANIFEST',fixture.manifest),
                           ('NATIVE_POLICY',Path(self.p.__file__)),('__file__',self.plan['runnerPath'])]:
            mock=patch.object(ui,name,value);mock.start();self.addCleanup(mock.stop)
        mock=patch.object(ui,'policy_module',return_value=self.p);mock.start();self.addCleanup(mock.stop)

    def test_offline_preflight_never_admits_and_does_not_read_archives(self):
        plan,deferred=ui.preflight(self.path)
        self.assertEqual(plan,self.plan);self.assertEqual(deferred,[])
        self.assertFalse((self.p.AUTHORITY/'exclusive-native-owner.json').exists())
        self.assertFalse((self.path.parent/'one-shot-reserved.json').exists())

    def test_disabled_launch_cannot_reach_runner_or_mutate_case(self):
        with patch.object(ui,'foreground_game') as runner:
            with self.assertRaises(RuntimeError):ui.execute(self.path)
            runner.assert_not_called()
        self.assertEqual({p.name for p in self.path.parent.iterdir()},{'launch-plan.json'})

    def test_actual_lifecycle_once_and_matching_reservation_cleanup(self):
        self.p.UI_ADMISSION_QUALIFIED=True # Isolated test module only.
        def inert(plan,permit):
            self.assertTrue(permit.reserved);self.assertTrue(permit.consumed)
            self.assertTrue(permit.used.exists());permit.validate()
            return dict(status='exited',exitCode=0)
        with patch.object(ui,'foreground_game',side_effect=inert) as runner:
            self.assertEqual(ui.execute(self.path)['exitCode'],0)
            self.assertEqual(runner.call_count,1)
            with self.assertRaises(ValueError):ui.execute(self.path)
            self.assertEqual(runner.call_count,1)
        self.assertFalse((self.p.AUTHORITY/'exclusive-native-owner.json').exists())
        self.assertEqual(json.loads((self.path.parent/'attempt-result.json').read_text())['status'],'exited')

    def test_failure_preserves_attempt_and_does_not_clear_foreign_ownership(self):
        self.p.UI_ADMISSION_QUALIFIED=True
        def inert(plan,permit):
            permit.reservation.write_bytes(b'FOREIGN')
            raise RuntimeError('synthetic interruption')
        with patch.object(ui,'foreground_game',side_effect=inert):
            with self.assertRaises(RuntimeError):ui.execute(self.path)
        self.assertEqual((self.p.AUTHORITY/'exclusive-native-owner.json').read_bytes(),b'FOREIGN')
        result=json.loads((self.path.parent/'attempt-result.json').read_text())
        self.assertEqual(result['status'],'interrupted_or_failed')
        self.assertFalse(result['automaticRetryAllowed'])
        self.assertTrue((self.p.AUTHORITY/('a'*32+'.consumed')).exists())

    def test_duplicate_json_and_changed_runtime_rejected(self):
        self.path.write_text('{"schemaVersion":1,"schemaVersion":1}')
        with self.assertRaises(ValueError):ui.preflight(self.path)
        self.f.save()
        self.plan['schemaVersion']=True;self.f.save()
        with self.assertRaises(ValueError):ui.preflight(self.path)
        self.plan['schemaVersion']=1;self.f.save()
        self.f.exe.write_bytes(b'CHANGED')
        with self.assertRaises(ValueError):ui.preflight(self.path)

    def test_prepare_refuses_existing_output_and_launch_combination(self):
        with self.assertRaises(ValueError):ui.make_plan(self.path.parent)
        with patch.object(ui,'execute') as runner:
            with self.assertRaises(SystemExit):ui.main(['--prepare',str(self.path.parent),'--launch'])
            runner.assert_not_called()

    def test_changed_source_helper_and_extra_profile_fail_closed(self):
        helper=Path(self.plan['runnerPath'])
        before=helper.read_bytes();helper.write_bytes(before+b'changed')
        with self.assertRaises(ValueError):ui.preflight(self.path)
        helper.write_bytes(before)
        source=self.f.repo/'source.cpp';source.write_text('original')
        lock=self.f.runtime.parent/'source-lock.json'
        lock.write_text(json.dumps({str(source):self.p.digest(source)}))
        manifest=json.loads(self.f.manifest.read_text())
        manifest['sourceLockSha256']=self.p.digest(lock)
        self.f.manifest.write_text(json.dumps(manifest))
        self.p.UI_MANIFEST_HASH=self.p.digest(self.f.manifest)
        self.plan['runtimeManifestSha256']=self.p.UI_MANIFEST_HASH;self.f.save()
        ui.preflight(self.path)
        source.write_text('changed')
        with self.assertRaises(ValueError):ui.preflight(self.path)
        source.write_text('original')
        extra=self.f.runtime/'Game/UserData/unapproved-save.sav';extra.write_text('not accepted')
        with self.assertRaises(ValueError):ui.preflight(self.path)

    def test_archive_reads_are_explicit_and_full_check_catches_changed_bytes(self):
        archive=self.f.runtime/'Game/retail.big';archive.write_bytes(b'synthetic archive')
        manifest=json.loads(self.f.manifest.read_text())
        manifest['files']['Game/retail.big']=self.p.digest(archive)
        self.f.manifest.write_text(json.dumps(manifest))
        self.p.UI_MANIFEST_HASH=self.p.digest(self.f.manifest)
        self.plan['runtimeManifestSha256']=self.p.UI_MANIFEST_HASH;self.f.save()
        original=ui.sha
        def no_archive(path):
            self.assertNotEqual(Path(path),archive)
            return original(path)
        with patch.object(ui,'sha',side_effect=no_archive):
            self.assertEqual(ui.preflight(self.path)[1],['Game/retail.big'])
        archive.write_bytes(b'changed')
        with self.assertRaises(ValueError):ui.preflight(self.path,include_archives=True)


if __name__=='__main__':unittest.main()
