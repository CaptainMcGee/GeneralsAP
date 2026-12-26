import json
import os
from pathlib import Path
from types import SimpleNamespace
import sys
import struct
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import archipelago_stage_tank_runtime as runtime
import archipelago_audit_tank_runtime as audit


def write(path, data=b'fixture'):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def big(path, entries):
    encoded = [(name.encode('ascii') + b'\0', value) for name, value in entries]
    offset = 16 + sum(8 + len(name) for name, _ in encoded)
    index, body = b'', b''
    for name, value in encoded:
        index += (offset + len(body)).to_bytes(4, 'big') + len(value).to_bytes(4, 'big') + name
        body += value
    return write(path, b'BIGF' + (offset + len(body)).to_bytes(4, 'little') + len(encoded).to_bytes(4, 'big')
                 + offset.to_bytes(4, 'big') + index + body)


class TankRuntimeTests(unittest.TestCase):
    def test_launch_policy_accepts_legacy_and_current_signatures_without_execution(self):
        for arguments in ('', 'foreground_plan=None'):
            with self.subTest(arguments=arguments):
                source = ('raise AssertionError("must not execute source")\n'
                    f'def enforce_background_only_policy({arguments}):\n'
                    '    if False:\n        return\n'
                    '    raise RuntimeError("Background-only policy: foreground approval required")\n')
                runtime.validate_launch_refusal(source)

    def test_launch_policy_rejects_missing_ambiguous_or_fallthrough_guards(self):
        good = 'def enforce_background_only_policy():\n    raise RuntimeError("Background-only policy")\n'
        for source in ('', good + good, 'def enforce_background_only_policy():\n    return True\n',
                       good + '    return True\n', good.replace('RuntimeError', 'Exception'),
                       good.replace('Background-only policy', 'different error'), 'def broken('):
            with self.subTest(source=source), self.assertRaises(ValueError):
                runtime.validate_launch_refusal(source)

    @unittest.skipUnless((runtime.REPO.parent.parent / '46e5/GeneralsAP/scripts/native_case_permit.py').is_file(), 'Archived 46e5 native_case_permit.py not present')
    def test_launch_policy_matches_actual_current_source_without_importing_it(self):
        policy = runtime.REPO.parent.parent / '46e5/GeneralsAP/scripts/native_case_permit.py'
        runtime.validate_launch_refusal(policy.read_text(encoding='utf-8'))

    def test_asset_selection_excludes_lab_mods_and_old_player_data(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in (*runtime.ROOT_ARCHIVES, 'BINKW32.DLL', 'mss32.dll', 'langdata.dat'):
                write(root / name)
            for name in runtime.BASE_ARCHIVES:
                write(root / 'ZH_Generals' / name)
            for name in (*runtime.LOOSE_DIRECTORIES, *('ZH_Generals/' + p for p in runtime.BASE_DIRECTORIES)):
                (root / name).mkdir(parents=True, exist_ok=True)
            extras = ['310_ExpandedLANLobbyMenu.big', '990_DecalsZH.big', 'generalszh.exe',
                'Data/INI/CombatLab.ini', 'UserData/Options.ini', 'Maps/Old.map', 'd3d8.dll']
            for name in extras:
                write(root / name)
            chosen = runtime.collect_assets(root)
            self.assertTrue(set(runtime.ROOT_ARCHIVES).issubset(chosen))
            self.assertEqual(len(chosen), 37)
            self.assertFalse(set(extras).intersection(chosen))
            (root / 'INIZH.big').unlink()
            with self.assertRaisesRegex(ValueError, 'missing'): runtime.collect_assets(root)

    def test_paths_cannot_escape_root(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with self.assertRaisesRegex(ValueError, 'escapes'): runtime.plain_path(root / '../outside', root)

    def test_archive_member_safety(self):
        for name in ('../outside', '/outside', 'C:/outside', 'Data/INI/COMBATLAB.INI',
                     'UserData/Enable-Runtime-Smoke.FLAG', 'Data/INI/ArchipelagoChallengeUnitProtection.ini'):
            with self.subTest(name=name), self.assertRaises(ValueError): runtime.safe_member(name)

    def archive_fixture(self, root):
        packet = root / 'packet'
        write(packet / 'Game/Data/INI/ChallengeMode/ChallengeMode.ini', b'challenge')
        write(packet / 'Game/Maps/GC_TankGeneral/GC_TankGeneral.map', b'map')
        entries = [(name, data) for name, data in (
            ('Data/INI/GameData.ini', b'game'), ('Data/INI/Campaign.ini', b'campaign'),
            ('Data/INI/PlayerTemplate.ini', b'player'), ('Data/INI/ChallengeMode.ini', b'challenge'),
            ('Maps/GC_TankGeneral/GC_TankGeneral.map', b'map'))]
        return packet, {'INIZH.big': big(root / 'INIZH.big', entries)}, entries

    def test_archive_order_is_case_insensitive_and_first_wins(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            packet, assets, _ = self.archive_fixture(root)
            assets['ZH_Generals/INI.big'] = big(root / 'base.big', [('Data/INI/GameData.ini', b'base')])
            report = runtime.archive_review(assets, packet)
            self.assertEqual(report['requiredMemberSources']['Data/INI/GameData.ini'], 'INIZH.big')
            self.assertEqual(report['archiveCount'], 2)
            self.assertFalse(report['nativeArchiveLoadingVerified'])

    def test_different_effective_map_or_challenge_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            packet, assets, _ = self.archive_fixture(root)
            write(packet / 'Game/Maps/GC_TankGeneral/GC_TankGeneral.map', b'different')
            with self.assertRaisesRegex(ValueError, 'precedence'): runtime.archive_review(assets, packet)

    def test_duplicate_archive_members_are_not_accepted(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            packet, assets, entries = self.archive_fixture(root)
            big(assets['INIZH.big'], entries + [('DATA/INI/GAMEDATA.INI', b'duplicate')])
            with self.assertRaisesRegex(ValueError, 'Duplicate'): runtime.archive_review(assets, packet)

    def test_invalid_archive_range_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            packet, assets, _ = self.archive_fixture(root)
            data = bytearray(assets['INIZH.big'].read_bytes())
            data[16:20] = (len(data) + 1).to_bytes(4, 'big')
            assets['INIZH.big'].write_bytes(data)
            with self.assertRaisesRegex(ValueError, 'invalid'): runtime.archive_review(assets, packet)

    def test_retail_zero_length_marker_is_recorded_without_accepting_bad_files(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            packet, assets, _ = self.archive_fixture(root)
            marker = big(root / 'PatchZH.big', [('Data/*', b'')])
            data = bytearray(marker.read_bytes())
            data[16:20] = bytes(4)
            marker.write_bytes(data)
            assets['PatchZH.big'] = marker
            report = runtime.archive_review(assets, packet)
            self.assertEqual(report['emptyRetailIndexMarkers'],
                             [{'archive': 'PatchZH.big', 'member': 'Data/*', 'offset': 0, 'size': 0}])

    def test_review_uses_private_profile_and_never_authorizes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            plan = {'mission': {'campaign': 'CHALLENGE_0', 'mission': 'Mission04',
                    'map': 'Maps\\GC_TankGeneral\\GC_TankGeneral.map'},
                    'playerSetup': {'playerGeneralApIndex': 0}, 'launchAuthorized': False}
            write(root / 'packet/check-plan.json', json.dumps(plan).encode())
            with patch.object(runtime, 'candidate_flag_review', return_value={'gameExecuted': False}):
                result = runtime.launch_review(root / 'runtime', root / 'packet')
                self.assertFalse(result['launchAuthorized'])
                self.assertFalse(result['launcherCreated'])
                self.assertEqual(result['proposedArguments'][-2:], ['-apSmokeChallenge', '0'])
                self.assertEqual(result['proposedArguments'][2], str((root / 'runtime/Game/UserData').resolve()) + '\\')
                self.assertEqual(result['proposedArguments'][4], plan['mission']['map'])
                self.assertFalse((root / 'runtime').exists())
                plan['playerSetup']['playerGeneralApIndex'] = 3
                write(root / 'packet/check-plan.json', json.dumps(plan).encode())
                with self.assertRaisesRegex(ValueError, 'Wrong'): runtime.launch_review(root / 'runtime', root / 'packet')

    def layout(self, root):
        file = write(root / 'Game/generalszh.exe')
        manifest = {'files': {'Game/generalszh.exe': runtime.sha(file)}, 'launchAuthorized': False, 'launched': False}
        write(root / 'runtime-manifest.json', json.dumps(manifest).encode())
        return manifest

    def test_layout_rejects_tampering_and_stray_files(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            manifest = self.layout(root)
            runtime.verify_layout(root, manifest)
            stray = write(root / 'extra')
            with self.assertRaisesRegex(ValueError, 'Unlisted'): runtime.verify_layout(root, manifest)
            stray.unlink()
            write(root / 'Game/generalszh.exe', b'changed')
            with self.assertRaisesRegex(ValueError, 'Changed'): runtime.verify_layout(root, manifest)

    def test_layout_rejects_listed_flags_and_even_empty_profile(self):
        for name in ('Options.INI', 'Enable-Runtime-Smoke.FLAG', 'run.cmd'):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                manifest = self.layout(root)
                path = write(root / 'Game' / name)
                manifest['files']['Game/' + name] = runtime.sha(path)
                with self.assertRaisesRegex(ValueError, 'Forbidden'): runtime.verify_layout(root, manifest)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            manifest = self.layout(root)
            (root / 'Game/UserData').mkdir()
            with self.assertRaisesRegex(ValueError, 'inactive'): runtime.verify_layout(root, manifest)

    def test_layout_rejects_shared_hardlinks(self):
        with tempfile.TemporaryDirectory() as folder:
            parent = Path(folder)
            root = parent / 'runtime'
            manifest = self.layout(root)
            os.link(root / 'Game/generalszh.exe', parent / 'linked.exe')
            with self.assertRaisesRegex(ValueError, 'hardlinked'): runtime.verify_layout(root, manifest)

    def test_existing_runtime_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            file = write(root / 'previous', b'preserve')
            with self.assertRaisesRegex(ValueError, 'NEW'): runtime.stage(root, root, root)
            self.assertEqual(file.read_bytes(), b'preserve')

    def test_changed_source_lock_stops_before_creation(self):
        with tempfile.TemporaryDirectory(dir=runtime.REPO / 'build/archipelago') as folder:
            root = Path(folder)
            packet = root / 'packet'
            source = write(root / 'source')
            write(packet / 'Inspection/protected-inputs.json', json.dumps({str(source): 'wrong'}).encode())
            with patch.object(runtime, 'inspect_packet', return_value={}):
                with self.assertRaisesRegex(ValueError, 'source lock'): runtime.stage(packet, root, root / 'output')
            self.assertFalse((root / 'output').exists())

    def test_low_space_stops_before_copying(self):
        with tempfile.TemporaryDirectory(dir=runtime.REPO / 'build/archipelago') as folder:
            root = Path(folder)
            packet = root / 'packet'
            source = write(packet / 'Game/generalszh.exe')
            write(packet / 'Inspection/protected-inputs.json', b'{}')
            with patch.object(runtime, 'inspect_packet', return_value={'files': {'Game/generalszh.exe': runtime.sha(source)}}), \
                    patch.object(runtime, 'collect_assets', return_value={}), \
                    patch.object(runtime, 'archive_review', return_value={}), \
                    patch.object(runtime.shutil, 'disk_usage', return_value=SimpleNamespace(free=0)):
                with self.assertRaisesRegex(ValueError, 'free space'): runtime.stage(packet, root, root / 'output')
            self.assertFalse((root / 'output').exists())

    def test_pe_inspection_does_not_load_the_image(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'fake.dll'
            data = bytearray(70)
            data[:2] = b'MZ'
            struct.pack_into('<I', data, 60, 64)
            data[64:68] = b'PE\0\0'
            struct.pack_into('<H', data, 68, 0x14c)
            write(path, data)
            self.assertEqual(audit.pe_machine(path), 0x14c)
            struct.pack_into('<I', data, 60, 9000)
            write(path, data)
            with self.assertRaisesRegex(ValueError, 'offset'): audit.pe_machine(path)

    def test_dependency_parser_requires_unique_exact_names(self):
        self.assertEqual(audit.dependency_names('Header\n    KERNEL32.dll\n    binkw32.dll\n'),
                         ['KERNEL32.dll', 'binkw32.dll'])
        for text in ('no dependencies listed', '    Test.dll\n    TEST.DLL\n'):
            with self.assertRaises(ValueError): audit.dependency_names(text)

    def test_final_review_rejects_extra_launch_arguments(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            planned = {'launchAuthorized': False, 'proposedArguments': ['-win']}
            changed = {'launchAuthorized': False, 'proposedArguments': ['-win', '-mod', 'old.big']}
            write(root / 'launch-review.json', json.dumps(changed).encode())
            with patch.object(audit, 'launch_review', return_value=planned):
                with self.assertRaisesRegex(ValueError, 'differs'): audit.verify_launch(root, root)

    def test_registry_fallback_is_compared_without_redirecting_it(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            installed = root / 'installed'
            big(root / 'runtime/Game/ZH_Generals/INI.big', [('Data/INI/Test.ini', b'matching')])
            big(installed / 'INI.big', [('Data/INI/Test.ini', b'matching')])
            registry = {'entries': [{'key': 'SOFTWARE\\Generals', 'values': {'InstallPath': str(installed)}}]}
            review = audit.external_archive_review(root / 'runtime', registry)
            self.assertTrue(review['allFilesMatchStagedArchives'])
            self.assertFalse(review['registryRedirected'])
            big(installed / 'patch.big', [('Data/INI/Test.ini', b'shadowed content')])
            review = audit.external_archive_review(root / 'runtime', registry)
            self.assertFalse(review['allFilesMatchStagedArchives'])
            self.assertTrue(review['allEffectiveMembersCovered'])
            big(installed / 'unknown.big', [('Data/INI/Unexpected.ini', b'unexpected')])
            self.assertFalse(audit.external_archive_review(root / 'runtime', registry)['allEffectiveMembersCovered'])


if __name__ == '__main__':
    unittest.main()
