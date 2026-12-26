"""Actual admission logic with temporary authority/files; never launch or grant live authority."""
import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

POLICY = Path(__file__).resolve().parents[1].parent.parent.parent / '46e5/GeneralsAP/scripts/native_case_permit.py'


@unittest.skipUnless(POLICY.is_file(), 'Archived 46e5 native_case_permit.py not present')
class UiAdmissionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        spec = importlib.util.spec_from_file_location('isolated_ui_policy', POLICY)
        self.policy = importlib.util.module_from_spec(spec); spec.loader.exec_module(self.policy)
        p = self.policy
        p.__file__ = str(root / 'authoring/scripts/native_case_permit.py')
        self.repo = root / 'integration'
        self.runtime = self.repo / 'build/archipelago/case/acceptance-runtime'
        self.runtime.mkdir(parents=True)
        game = self.runtime / 'Game'; private = game / 'UserData'; private.mkdir(parents=True)
        self.exe = game / 'generalszh.exe'; self.exe.write_bytes(b'SYNTHETIC native identity, never executable')
        p.UI_NATIVE_HASH = p.digest(self.exe)
        p.UI_BRIDGE_HASHES = {}
        for name in ('GeneralsAPBridge.exe','GeneralsAPBridge.dll','GeneralsAPBridge.deps.json','GeneralsAPBridge.runtimeconfig.json'):
            file = game / 'Bridge' / name; file.parent.mkdir(exist_ok=True)
            file.write_text('SYNTHETIC ' + name); p.UI_BRIDGE_HASHES[name] = p.digest(file)
        files = {}
        for name in ('Game/Window/Menus/MainMenu.wnd','Game/Window/Menus/APConnect.wnd',
                     'Game/Data/Generals.str','Game/Data/INI/GameData/zz_TankPrivateAudio.ini'):
            file = self.runtime / name; file.parent.mkdir(parents=True,exist_ok=True)
            file.write_text('SYNTHETIC'); files[name] = p.digest(file)
        source = self.runtime.parent / 'source-lock.json'; source.write_text('{}')
        self.manifest = self.runtime / 'acceptance-manifest.json'
        self.manifest.write_text(json.dumps(dict(kind='generalsap_synthetic_input_acceptance_runtime',
            native=dict(syntheticConnectionAcceptance=True),bridgeEntryPoint='GeneralsAP.Bridge.ReceiptTestEntry',
            bridgeSessionDelegate='Program.TestPrivateInertSession',bridgeHashes=p.UI_BRIDGE_HASHES,
            sourceLockSha256=p.digest(source),files=files)))
        p.UI_MANIFEST_HASH = p.digest(self.manifest)
        self.plan_path = self.runtime.parent / 'ui-case/launch-plan.json'; self.plan_path.parent.mkdir()
        runner = self.repo / 'scripts/archipelago_ui_once.py'
        worker = Path(p.__file__).with_name('combat_lab_console_worker.py')
        helpers = [Path(p.__file__),runner,self.repo/'scripts/archipelago_tank_once.py',worker]
        for file in helpers:
            file.parent.mkdir(parents=True,exist_ok=True); file.write_text('SYNTHETIC helper, never executed')
        self.plan = dict(kind='generalsap_synthetic_ui_one_shot_plan',caseId='synthetic-ui',syntheticOnly=True,
            missionAllowed=False,networkAllowed=False,hiddenLaunchAllowed=False,audioMode='disabled-v1',
            maxLaunches=1,timeoutSeconds=300,executable=str(self.exe),workingDirectory=str(game),
            arguments=['-win','-quickstart','-noaudio','-xres','1280','-yres','720','-userDataDir',str(private)+'\\'],
            runtimeManifest=str(self.manifest),runtimeManifestSha256=p.UI_MANIFEST_HASH,
            runnerPath=str(runner),consoleHelperModule=str(worker),helperHashes={str(f.resolve()):p.digest(f) for f in helpers})
        p.AUTHORITY = root / 'authority'; p.AUTHORITY.mkdir()
        self.record = dict(schemaVersion=1,project=p.PROJECT,case=self.plan['caseId'],launcher=p.UI_LAUNCHER,
            phase='native_launch',state='authorized',purpose=p.UI_PURPOSE,foreground=True,muted=True,
            authorizationRef='Matthew: SYNTHETIC TEST REFERENCE, not a live grant',owner='synthetic',resourceOwner='synthetic',
            maxLaunches=1,harnessArgs=['--plan',str(self.plan_path),'--launch'],notBefore=900,expiresAt=1500,
            executable=str(self.exe),executableSha256=p.UI_NATIVE_HASH,inputs=str(self.plan_path),permitId='a'*32)
        self.clock = patch.object(p.time,'time',return_value=1000); self.clock.start();self.addCleanup(self.clock.stop)
        self.save()

    def save(self):
        self.plan_path.write_text(json.dumps(self.plan))
        self.record['inputsSha256'] = self.policy.digest(self.plan_path)
        (self.policy.AUTHORITY/'current.json').write_text(json.dumps(self.record))

    def test_disabled_by_default_and_positive_owned_lifecycle_only_in_fixture(self):
        p = self.policy
        self.assertFalse(p.UI_ADMISSION_QUALIFIED)
        self.assertTrue(p.ui_scope_matches(self.record,self.plan,self.plan_path.resolve()))
        with self.assertRaises(RuntimeError): p.enforce_background_only_policy(self.plan_path)
        self.assertFalse((p.AUTHORITY/'exclusive-native-owner.json').exists())
        p.UI_ADMISSION_QUALIFIED = True  # Isolated module only, never production file.
        permit = p.NativeCasePermit(self.plan['caseId'],self.exe,self.plan_path)
        permit.require_args(self.record['harnessArgs']);permit.reserve();permit.consume();permit.validate()
        self.assertTrue((p.AUTHORITY/('a'*32+'.consumed')).exists())
        with self.assertRaises(RuntimeError): p.NativeCasePermit(self.plan['caseId'],self.exe,self.plan_path)

    def test_scope_rejections(self):
        p = self.policy
        for key,value in [('kind','generalsap_tank_one_shot_plan'),('timeoutSeconds',600),('maxLaunches',True),
                          ('missionAllowed',True),('networkAllowed',True),('hiddenLaunchAllowed',True),
                          ('audioMode','muted-only'),('syntheticOnly',False),('arguments',['-file','mission.map'])]:
            changed = copy.deepcopy(self.plan);changed[key] = value
            with self.subTest(key=key):self.assertFalse(p.ui_scope_matches(self.record,changed,self.plan_path.resolve()))
        for key,value in [('purpose','tank-mission-visible-muted-one-shot'),('launcher',p.LAUNCHER),
                          ('state','consumed'),('foreground',False),('muted',False),('case','other'),
                          ('expiresAt',999),('authorizationRef','not human')]:
            changed = copy.deepcopy(self.record);changed[key] = value
            with self.subTest(key=key):self.assertFalse(p.ui_scope_matches(changed,self.plan,self.plan_path.resolve()))

    def test_malformed_containers_fail_closed(self):
        p = self.policy
        for record, plan in [(None,self.plan),([],self.plan),(self.record,None),(self.record,[])]:
            self.assertFalse(p.ui_scope_matches(record,plan,self.plan_path.resolve()))
        for key,value in [('helperHashes',[]),('arguments',None),('runtimeManifest',{}),
                          ('runnerPath',None),('consoleHelperModule',False)]:
            plan = copy.deepcopy(self.plan);plan[key]=value
            self.assertFalse(p.ui_scope_matches(self.record,plan,self.plan_path.resolve()))

    def test_changed_bytes_and_foreign_owner_refused(self):
        p = self.policy
        for file in [self.exe,self.manifest,*[self.runtime/'Game/Bridge'/name for name in p.UI_BRIDGE_HASHES],
                     *map(Path,self.plan['helperHashes'])]:
            before = file.read_bytes();file.write_bytes(before+b'changed')
            with self.subTest(file=file.name):self.assertFalse(p.ui_scope_matches(self.record,self.plan,self.plan_path.resolve()))
            file.write_bytes(before)
        p.UI_ADMISSION_QUALIFIED = True
        (p.AUTHORITY/'exclusive-native-owner.json').write_text('FOREIGN')
        with self.assertRaises(RuntimeError):p.NativeCasePermit(self.plan['caseId'],self.exe,self.plan_path)
        self.assertEqual((p.AUTHORITY/'exclusive-native-owner.json').read_text(),'FOREIGN')

    def test_tank_exception_is_unchanged(self):
        p = self.policy
        self.plan.update(kind='generalsap_tank_one_shot_plan',playerGeneral=0,timeoutSeconds=600)
        self.record.update(purpose='tank-mission-visible-muted-one-shot',launcher=p.LAUNCHER)
        self.save();p.enforce_background_only_policy(self.plan_path)
        permit = p.NativeCasePermit(self.plan['caseId'],self.exe,self.plan_path)
        permit.validate()
        self.plan['timeoutSeconds'] = 300;self.save()
        with self.assertRaises(RuntimeError):p.enforce_background_only_policy(self.plan_path)


if __name__ == '__main__':unittest.main()
