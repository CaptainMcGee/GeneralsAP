"""Console-only release packaging checks using disposable placeholder bytes."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from zipfile import ZipFile


REPO = Path(__file__).resolve().parents[2]
POWERSHELL = shutil.which('powershell.exe')
POWERSHELL_7 = shutil.which('pwsh.exe')
PACKAGE = REPO / 'scripts/package_generalsap_alpha.ps1'
VERSION = '0.1.0-inspection'
REQUIRED_RUNTIME = ('generalszh.exe', 'zlib1.dll', 'Data/INI/Archipelago.ini',
                    'Data/INI/ArchipelagoChallengeUnitProtection.ini', 'Data/INI/UnlockableChecksDemo.ini')


@unittest.skipUnless(POWERSHELL, 'Windows PowerShell required')
class AlphaPackageStagingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='generalsap alpha staging ')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.runtime = self.root / 'runtime'
        self.output = self.root / 'output'
        for name in REQUIRED_RUNTIME:
            path = self.runtime / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('placeholder ' + name, encoding='ascii')

    def package(self, version=VERSION, *options, executable=None):
        return subprocess.run([executable or POWERSHELL, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(PACKAGE),
                               '-RuntimeDir', str(self.runtime), '-OutputDir', str(self.output),
                               '-PackageVersion', version, *options],
                              capture_output=True, text=True, timeout=45,
                              creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))

    def test_root_and_zip_are_validated_before_first_publish_and_preserved_on_retry(self):
        result = self.package()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('PACKAGE_VALIDATION_OK', result.stdout)
        self.assertIn('PACKAGE_ZIP_VALIDATION_OK', result.stdout)
        root = self.output / f'GeneralsAP-{VERSION}'
        archive = self.output / f'GeneralsAP-{VERSION}.zip'
        docs = root / 'payload/Docs'
        self.assertEqual((docs / 'LICENSE.md').read_bytes(), (REPO / 'LICENSE.md').read_bytes())
        self.assertIn('not supplied', (docs / 'SOURCE.txt').read_text(encoding='utf-8-sig'))
        self.assertIn('omits the bridge', (docs / 'BRIDGE-SETUP.txt').read_text(encoding='utf-8-sig'))
        lock_rel = 'Data/INI/MappedImages/HandCreated/zz_ArchipelagoLock.ini'
        repo_lock_bytes = (REPO / lock_rel).read_bytes()
        self.assertEqual((root / 'payload/Game' / lock_rel).read_bytes(), repo_lock_bytes)
        with ZipFile(archive) as zipped:
            self.assertEqual(zipped.read('payload/Docs/LICENSE.md'), (REPO / 'LICENSE.md').read_bytes())
            self.assertEqual(zipped.read('payload/Game/' + lock_rel), repo_lock_bytes)
            manifest = json.loads(zipped.read('GeneralsAP-Release-Manifest.json').decode('utf-8-sig'))
        self.assertIn(lock_rel, manifest['payload']['gameOverlayFiles'])
        self.assertEqual(manifest['slotDataVersion'], 2)
        self.assertEqual(manifest['payload']['apworldPayload'], 'folder')
        (root / 'keeper.txt').write_text('previous local work', encoding='ascii')
        before = {path.relative_to(self.output): sha256(path.read_bytes()).hexdigest()
                  for path in self.output.rglob('*') if path.is_file()}
        (self.runtime / 'zlib1.dll').unlink()
        retry = self.package()
        self.assertNotEqual(retry.returncode, 0)
        self.assertIn('already exists', retry.stderr)
        failed = self.package('0.1.1-inspection')
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn('missing required package overlay', failed.stderr)
        self.assertEqual({path.relative_to(self.output): sha256(path.read_bytes()).hexdigest()
                          for path in self.output.rglob('*') if path.is_file()}, before)
        self.assertEqual(set(self.output.iterdir()), {root, archive})

    def test_unsafe_version_is_rejected_without_touching_existing_paths(self):
        keeper = self.root / 'keeper.txt'
        keeper.write_bytes(b'keep')
        for version in (r'x\..\..\keep', 'x/../../keep', '1.0.', 'x:stream', 'x '):
            with self.subTest(version=version):
                result = self.package(version, '-NoZip')
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('PackageVersion', result.stderr)
                self.assertFalse(self.output.exists())
                self.assertEqual(keeper.read_bytes(), b'keep')

    def test_no_zip_honors_a_supplied_corresponding_source_pin(self):
        digest = 'a' * 64
        url = 'https://example.test/generalsap-source.tar.gz'
        result = self.package(VERSION, '-NoZip', '-SourceArchiveUrl', url, '-SourceArchiveSha256', digest)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        root = self.output / f'GeneralsAP-{VERSION}'
        self.assertEqual(set(self.output.iterdir()), {root})
        source = (root / 'payload/Docs/SOURCE.txt').read_text(encoding='utf-8-sig')
        self.assertIn(url, source)
        self.assertIn(digest, source)

    def foundry_fixture(self):
        candidate_asset = self.root / 'assets/Data/APCampMarauder.ini'
        candidate_asset.parent.mkdir(parents=True)
        candidate_asset.write_text('; disposable candidate fixture', encoding='ascii')
        bridge_names = ('GeneralsAPBridge.exe', 'GeneralsAPBridge.dll',
                        'GeneralsAPBridge.deps.json', 'GeneralsAPBridge.runtimeconfig.json')
        bridge_files = {}
        for name in bridge_names:
            path = self.root / name
            path.write_text('placeholder bridge fixture ' + name, encoding='ascii')
            bridge_files[name] = sha256(path.read_bytes()).hexdigest()
        bridge = self.root / bridge_names[0]
        apworld = self.root / 'fixture.apworld'
        content = {'kind': 'generalsap_foundry_content', 'schemaVersion': 1, 'logicModel': 'generalszh-foundry-v1',
                   'bundleHash': '1' * 64, 'sourceHash': '2' * 64, 'combatProfileHash': '3' * 64}
        with ZipFile(apworld, 'w') as archive:
            archive.writestr('generalszh/archipelago.json', json.dumps({
                'game': 'Command & Conquer Generals: Zero Hour', 'world_version': 'fixture-only'}))
            archive.writestr('generalszh/data/foundry-content.json', json.dumps(content))
            for name in ('__init__.py', 'world.py', 'foundry_content.py'):
                archive.writestr('generalszh/' + name, '# placeholder module, never imported')
        binding_path = self.root / 'foundry-binding.json'
        lock_rel = 'Data/INI/MappedImages/HandCreated/zz_ArchipelagoLock.ini'
        game_files = {name: sha256((self.runtime / name).read_bytes()).hexdigest() for name in REQUIRED_RUNTIME}
        game_files[lock_rel] = sha256((REPO / lock_rel).read_bytes()).hexdigest()
        coal_root = REPO / 'Data/Archipelago/runtime_profiles/archipelago-current'
        for coal_rel in (
            'Data/INI/PlayerTemplate/zz_APCoalitionPlayerTemplate.ini',
            'Data/INI/ControlBarScheme/zz_APCoalitionControlBarScheme.ini',
            'Data/INI/CommandButton/zz_APCoalitionCommandButtons.ini',
            'Data/INI/CommandSet/zz_APCoalitionCommandSets.ini',
            'Data/INI/Object/zz_APCoalitionObjects.ini',
        ):
            game_files[coal_rel] = sha256((coal_root / coal_rel).read_bytes()).hexdigest()
        game_files['Data/APCampMarauder.ini'] = sha256(candidate_asset.read_bytes()).hexdigest()
        binding = {'kind': 'generalsap_alpha_foundry_input_binding', 'schemaVersion': 1,
                   'generalsApCommit': 'fixture-only', 'superHackersRef': 'fixture-only',
                   'bridgeVersion': 1, 'apworldVersion': 'fixture-only', 'gameFiles': game_files,
                   'bridgeFiles': bridge_files,
                   'apworldSha256': sha256(apworld.read_bytes()).hexdigest(),
                   **{key: content[key] for key in ('bundleHash', 'sourceHash', 'combatProfileHash')}}
        binding_path.write_text(json.dumps(binding), encoding='ascii')
        options = ['-ApWorldPath', str(apworld), '-CandidateAssetsDir', str(self.root / 'assets'),
                   '-CandidateBinding', str(binding_path), '-BridgePath', str(bridge), '-BridgeKind', 'real']
        return options, candidate_asset, bridge, apworld

    def test_content_bound_inspection_uses_selected_world_and_checks_every_payload_hash(self):
        options, asset, bridge, apworld = self.foundry_fixture()
        result = self.package(VERSION, *options)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        archive = self.output / f'GeneralsAP-{VERSION}.zip'
        with ZipFile(archive) as zipped:
            manifest = json.loads(zipped.read('GeneralsAP-Release-Manifest.json').decode('utf-8-sig'))
            self.assertIs(manifest['contentBoundInspection'], True)
            self.assertEqual(manifest['slotDataVersion'], 3)
            self.assertEqual(manifest['logicModel'], 'generalszh-foundry-v1')
            self.assertIn('inspection', zipped.read('README-PACKAGE.txt').decode('utf-8-sig'))
            self.assertEqual(zipped.read('payload/APWorld/generalszh.apworld'), apworld.read_bytes())
            self.assertEqual(zipped.read('payload/Game/Data/APCampMarauder.ini'), asset.read_bytes())
            for name in ('GeneralsAPBridge.exe', 'GeneralsAPBridge.dll', 'GeneralsAPBridge.deps.json', 'GeneralsAPBridge.runtimeconfig.json'):
                self.assertEqual(zipped.read('payload/Bridge/' + name), (self.root / name).read_bytes())
            self.assertIn('.NET 8 Runtime', zipped.read('payload/Docs/BRIDGE-SETUP.txt').decode('utf-8-sig'))
        original_output = set(self.output.iterdir())
        bridge_dll = self.root / 'GeneralsAPBridge.dll'
        for number, path in enumerate((self.runtime / 'generalszh.exe', bridge, bridge_dll, apworld, asset)):
            with self.subTest(path=path.name):
                original = path.read_bytes()
                path.write_bytes(original + b'+')
                rejected = self.package(f'mismatch-{number}', *options, '-NoZip')
                path.write_bytes(original)
                self.assertNotEqual(rejected.returncode, 0)
                self.assertIn('SHA-256 mismatch', rejected.stderr)
                self.assertEqual(set(self.output.iterdir()), original_output)
        asset.unlink()
        missing = self.package('missing-asset', *options, '-NoZip')
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn('Data/APCampMarauder.ini must exist', missing.stderr)
        self.assertEqual(set(self.output.iterdir()), original_output)
        asset.write_text('; disposable candidate fixture', encoding='ascii')
        bridge_dll.unlink()
        missing_sidecar = self.package('missing-sidecar', *options, '-NoZip')
        self.assertNotEqual(missing_sidecar.returncode, 0)
        self.assertIn('missing its framework-dependent file', missing_sidecar.stderr)
        self.assertEqual(set(self.output.iterdir()), original_output)

    def test_player_setup_binds_first_party_menus_and_verified_release_build(self):
        options, _, _, _ = self.foundry_fixture()
        ui = REPO / 'Data/Archipelago/UI'
        maps = {f'Window/Menus/{name}': ui / 'Wnd' / name for name in (
            'ArchipelagoHub.wnd', 'APConnect.wnd', 'APMissionIntel.wnd', 'APCheckTracker.wnd', 'APLogicMapOverlay.wnd')}
        maps.update({f'Data/Archipelago/Setup/{name}': ui / name for name in (
            'main_menu_patch_recipe.json', 'ap_shell_strings.json')})
        maps['Data/Archipelago/UI/ap_logic_map_theme.json'] = ui / 'ap_logic_map_theme.json'
        maps['Data/Archipelago/UI/Maps/map_geometry.json'] = ui / 'Maps' / 'map_geometry.json'
        maps['Data/INI/MappedImages/HandCreated/zz_ArchipelagoMaps.ini'] = ui / 'Maps' / 'zz_ArchipelagoMaps.ini'
        maps['Data/INI/WindowTransitions/zz_ArchipelagoTransitions.ini'] = (
            REPO / 'Data/INI/WindowTransitions/zz_ArchipelagoTransitions.ini'
        )
        for tga in sorted((ui / 'Maps').glob('APMap_GC_*.tga')):
            maps[f'Art/Textures/{tga.name}'] = tga
        binding_path = self.root / 'foundry-binding.json'
        binding = json.loads(binding_path.read_text(encoding='ascii'))
        binding['generalsApCommit'] = '1' * 40
        binding['gameFiles'].update({name: sha256(path.read_bytes()).hexdigest() for name, path in maps.items()})
        receipt = {'kind': 'generalsap_native_player_release_build', 'schemaVersion': 1, 'configuration': 'Release',
                   'sourceCommit': binding['generalsApCommit'], 'nativeExeSha256': binding['gameFiles']['generalszh.exe'],
                   'candidateBundleHash': binding['bundleHash'], 'combatProfileHash': binding['combatProfileHash'],
                   'sourceLockSha256': '2'*64, 'cacheSha256': '3'*64, 'compileCommandsSha256': '4'*64,
                   'debugCheats': False, 'syntheticConnectionAcceptance': False}
        receipt_path = self.root / 'native-build.json'

        def write_binding():
            receipt_path.write_text(json.dumps(receipt), encoding='ascii')
            binding['nativeBuildReceiptSha256'] = sha256(receipt_path.read_bytes()).hexdigest()
            binding_path.write_text(json.dumps(binding), encoding='ascii')

        write_binding()
        options += ['-NativeBuildReceipt', str(receipt_path)]
        result = self.package(VERSION, *options)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        with ZipFile(self.output / f'GeneralsAP-{VERSION}.zip') as archive:
            manifest = json.loads(archive.read('GeneralsAP-Release-Manifest.json').decode('utf-8-sig'))
            self.assertIs(manifest['playerSetup'], True)
            for name, source in maps.items():
                self.assertEqual(archive.read('payload/Game/' + name), source.read_bytes())
            self.assertNotIn('payload/Game/Window/Menus/MainMenu.wnd', archive.namelist())
            self.assertNotIn('payload/Game/Data/Archipelago/APShellReviewFixture.json', archive.namelist())
            self.assertEqual(archive.read('payload/Docs/Native-Build-Receipt.json'), receipt_path.read_bytes())
            self.assertIn('--prepare-player-clone', archive.read('payload/Docs/BRIDGE-SETUP.txt').decode('utf-8-sig'))

        receipt['debugCheats'] = True
        write_binding()
        rejected = self.package('player-with-debug-cheats', *options, '-NoZip')
        self.assertNotEqual(rejected.returncode, 0)
        self.assertIn('matching native Release build', rejected.stderr)
        self.assertFalse((self.output / 'GeneralsAP-player-with-debug-cheats').exists())

    @unittest.skipUnless(POWERSHELL_7, 'PowerShell 7 required')
    def test_content_bound_package_and_zip_validate_under_powershell_7(self):
        options, _, _, apworld = self.foundry_fixture()
        result = self.package(VERSION, *options, executable=POWERSHELL_7)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('PACKAGE_VALIDATION_OK', result.stdout)
        self.assertIn('PACKAGE_ZIP_VALIDATION_OK', result.stdout)
        with ZipFile(self.output / f'GeneralsAP-{VERSION}.zip') as zipped:
            self.assertEqual(zipped.read('payload/APWorld/generalszh.apworld'), apworld.read_bytes())
            self.assertIn('payload/Game/Data/INI/MappedImages/HandCreated/zz_ArchipelagoLock.ini', zipped.namelist())

    def test_mapped_images_stage_into_data_ini_mapped_images_from_repo_or_runtime(self):
        lock_rel = 'Data/INI/MappedImages/HandCreated/zz_ArchipelagoLock.ini'
        hand_rel = 'Data/INI/MappedImages/HandCreated/HandCreatedMappedImages.INI'
        tex512_rel = 'Data/INI/MappedImages/TextureSize_512/HandCreatedMappedImages.INI'

        # 1) Runtime lacks MappedImages -> zz_ArchipelagoLock.ini falls back to repo Data/INI/MappedImages/...
        res_default = self.package('0.1.0-mapped-repo')
        self.assertEqual(res_default.returncode, 0, res_default.stdout + res_default.stderr)
        pkg_default = self.output / 'GeneralsAP-0.1.0-mapped-repo'
        self.assertEqual(
            (pkg_default / 'payload/Game' / lock_rel).read_bytes(),
            (REPO / lock_rel).read_bytes(),
        )

        # 2) Runtime provides Data/INI/MappedImages/... overrides (+ optional HandCreatedMappedImages.INI)
        custom_lock = b'; custom runtime lock ini\n'
        custom_hand = b'; custom handcreated mapped images\n'
        custom_tex512 = b'; custom tex512 mapped images\n'
        for rel, data in ((lock_rel, custom_lock), (hand_rel, custom_hand), (tex512_rel, custom_tex512)):
            dst = self.runtime / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(data)

        res_override = self.package('0.1.0-mapped-runtime')
        self.assertEqual(res_override.returncode, 0, res_override.stdout + res_override.stderr)
        with ZipFile(self.output / 'GeneralsAP-0.1.0-mapped-runtime.zip') as zipped:
            manifest = json.loads(zipped.read('GeneralsAP-Release-Manifest.json').decode('utf-8-sig'))
            overlay_files = set(manifest['payload']['gameOverlayFiles'])
            for rel, expected in ((lock_rel, custom_lock), (hand_rel, custom_hand), (tex512_rel, custom_tex512)):
                self.assertIn(rel, overlay_files)
                self.assertEqual(zipped.read('payload/Game/' + rel), expected)

    def test_player_release_switch_auto_builds_apworld_receipt_binding_and_rejects_fixture_needles(self):
        bridge_dir = self.root / 'framework-bridge'
        bridge_dir.mkdir(parents=True, exist_ok=True)
        bridge_names = (
            'GeneralsAPBridge.exe',
            'GeneralsAPBridge.dll',
            'GeneralsAPBridge.deps.json',
            'GeneralsAPBridge.runtimeconfig.json',
        )
        for name in bridge_names:
            content = (
                '{"runtimeOptions":{"tfm":"net8.0","framework":{"name":"Microsoft.NETCore.App","version":"8.0.0"}}}'
                if name.endswith('.runtimeconfig.json')
                else f'placeholder framework bridge {name}'
            )
            (bridge_dir / name).write_text(content, encoding='ascii')

        synthetic_bundle = self.root / 'synthetic-foundry-content.json'
        combat_contract = json.loads(
            (REPO / 'Data/Archipelago/contracts/foundry_combat_profile.json').read_text(encoding='utf-8')
        )
        bundle_payload = {
            'kind': 'generalsap_foundry_content',
            'schemaVersion': 1,
            'logicModel': 'generalszh-foundry-v1',
            'bundleHash': 'a' * 64,
            'sourceHash': 'b' * 64,
            'combatProfileHash': combat_contract['combatProfileHash'],
        }
        synthetic_bundle.write_text(json.dumps(bundle_payload), encoding='utf-8')

        args = [
            '-PlayerRelease',
            '-BridgePath', str(bridge_dir / 'GeneralsAPBridge.exe'),
            '-FoundryBundlePath', str(synthetic_bundle),
        ]
        res1 = self.package('0.1.0-player-rel', *args)
        self.assertEqual(res1.returncode, 0, res1.stdout + res1.stderr)
        self.assertIn('PACKAGE_VALIDATION_OK', res1.stdout)
        self.assertIn('PACKAGE_ZIP_VALIDATION_OK', res1.stdout)

        pkg_root = self.output / 'GeneralsAP-0.1.0-player-rel'
        pkg_zip = self.output / 'GeneralsAP-0.1.0-player-rel.zip'
        self.assertTrue(pkg_root.is_dir())
        self.assertTrue(pkg_zip.is_file())

        with ZipFile(pkg_zip) as zipped:
            manifest = json.loads(zipped.read('GeneralsAP-Release-Manifest.json').decode('utf-8-sig'))
            self.assertIs(manifest['playerSetup'], True)
            self.assertIs(manifest['contentBoundInspection'], True)
            self.assertEqual(manifest['bridgeKind'], 'real')
            self.assertEqual(manifest['slotDataVersion'], 3)
            self.assertEqual(manifest['payload']['apworldPayload'], 'apworld')

            binding = json.loads(zipped.read('payload/Docs/Foundry-Input-Binding.json').decode('utf-8-sig'))
            receipt = json.loads(zipped.read('payload/Docs/Native-Build-Receipt.json').decode('utf-8-sig'))
            self.assertIs(receipt['debugCheats'], False)
            self.assertIs(receipt['syntheticConnectionAcceptance'], False)
            self.assertEqual(receipt['nativeExeSha256'], sha256((self.runtime / 'generalszh.exe').read_bytes()).hexdigest())
            self.assertEqual(receipt['sourceCommit'], binding['generalsApCommit'])
            self.assertRegex(receipt['sourceCommit'], r'^[0-9a-f]{40}$')

            expected_marauder_sha = combat_contract['profile']['nativeObjectCorrections']['sha256']
            actual_marauder_sha = sha256(zipped.read('payload/Game/Data/APCampMarauder.ini')).hexdigest()
            self.assertEqual(actual_marauder_sha, expected_marauder_sha)
            self.assertEqual(binding['gameFiles']['Data/APCampMarauder.ini'], expected_marauder_sha)
            self.assertIn('Data/INI/MappedImages/HandCreated/zz_ArchipelagoLock.ini', binding['gameFiles'])
            self.assertIn('Window/Menus/APLogicMapOverlay.wnd', binding['gameFiles'])
            self.assertIn('Data/Archipelago/UI/Maps/map_geometry.json', binding['gameFiles'])

            apworld_bytes = zipped.read('payload/APWorld/generalszh.apworld')
            self.assertEqual(sha256(apworld_bytes).hexdigest(), binding['apworldSha256'])

        with ZipFile(pkg_root / 'payload/APWorld/generalszh.apworld') as apw:
            apw_names = apw.namelist()
            self.assertIn('generalszh/__init__.py', apw_names)
            self.assertIn('generalszh/world.py', apw_names)
            self.assertIn('generalszh/data/foundry-content.json', apw_names)
            self.assertFalse(any('__pycache__' in n or n.endswith('.pyc') or '\\' in n for n in apw_names))

        # Re-running -PlayerRelease replaces prior output cleanly and deterministically
        (self.runtime / 'generalszh.exe').write_text('updated stripped placeholder generalszh.exe', encoding='ascii')
        res2 = self.package('0.1.0-player-rel', *args)
        self.assertEqual(res2.returncode, 0, res2.stdout + res2.stderr)
        with ZipFile(pkg_zip) as zipped2:
            receipt2 = json.loads(zipped2.read('payload/Docs/Native-Build-Receipt.json').decode('utf-8-sig'))
            self.assertEqual(
                receipt2['nativeExeSha256'],
                sha256(b'updated stripped placeholder generalszh.exe').hexdigest(),
            )

        # Fixture-ON needle in generalszh.exe must be rejected before overwriting the good package
        good_zip_bytes = pkg_zip.read_bytes()
        (self.runtime / 'generalszh.exe').write_bytes(b'MZ... -apTestFixture ... APTestFixture ...')
        rejected = self.package('0.1.0-player-rel', *args)
        self.assertNotEqual(rejected.returncode, 0)
        self.assertIn('test-fixture symbol', rejected.stderr)
        self.assertEqual(pkg_zip.read_bytes(), good_zip_bytes)

    def test_run_generalsap_cmd_preflight_checks_fail_with_plain_english(self):
        result = self.package('0.1.0-preflight')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        cmd_src = self.output / 'GeneralsAP-0.1.0-preflight' / 'payload/Game/Run-GeneralsAP.cmd'
        self.assertTrue(cmd_src.is_file())

        env = dict(__import__('os').environ)
        env['GENERALSAP_NONINTERACTIVE'] = '1'
        cmd_dir = self.root / 'cmd_test'
        cmd_dir.mkdir()
        cmd_dst = cmd_dir / 'Run-GeneralsAP.cmd'
        shutil.copyfile(cmd_src, cmd_dst)

        # 1) Missing generalszh.exe
        r1 = subprocess.run(['cmd.exe', '/c', str(cmd_dst)], cwd=str(cmd_dir), env=env,
                            capture_output=True, text=True, timeout=15,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        self.assertNotEqual(r1.returncode, 0)
        self.assertIn('generalszh.exe', r1.stdout)

        # 2) Missing WindowZH.big (retail Zero Hour archive)
        (cmd_dir / 'generalszh.exe').write_text('dummy', encoding='ascii')
        (cmd_dir / 'zlib1.dll').write_text('dummy', encoding='ascii')
        r2 = subprocess.run(['cmd.exe', '/c', str(cmd_dst)], cwd=str(cmd_dir), env=env,
                            capture_output=True, text=True, timeout=15,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        self.assertNotEqual(r2.returncode, 0)
        self.assertIn('WindowZH.big', r2.stdout)

        # 3) Missing MainMenu.wnd -> instructs --prepare-player-clone
        (cmd_dir / 'WindowZH.big').write_text('dummy', encoding='ascii')
        (cmd_dir / 'INIZH.big').write_text('dummy', encoding='ascii')
        r3 = subprocess.run(['cmd.exe', '/c', str(cmd_dst)], cwd=str(cmd_dir), env=env,
                            capture_output=True, text=True, timeout=15,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        self.assertNotEqual(r3.returncode, 0)
        self.assertIn('--prepare-player-clone', r3.stdout)


if __name__ == '__main__':
    unittest.main()
