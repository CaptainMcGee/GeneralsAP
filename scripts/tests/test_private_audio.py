from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import archipelago_private_audio as audio
import archipelago_tank_once as once
from archipelago_build_foundry import REPO
from archipelago_stage_tank_runtime import verify_layout
import test_tank_player_case as player_tests
import test_tank_runtime_stage as runtime_tests
from test_tank_player_case import write


class PrivateAudioTests(unittest.TestCase):
    def test_options_contain_only_all_five_zero_volume_keys(self):
        values = dict(line.split(' = ') for line in audio.OPTIONS.decode().splitlines())
        self.assertEqual(set(values), set(audio.VOLUMES))
        self.assertEqual(set(values.values()), {'0'})

    def test_master_override_is_audio_only(self):
        lines = audio.MASTER.decode().splitlines()
        self.assertEqual((lines[0], lines[-1]), ('GameData', 'End'))
        self.assertEqual({line.strip().split(' = ')[0] for line in lines[1:-1]}, set(audio.SWITCHES))
        self.assertTrue(all(line.endswith(' = No') for line in lines[1:-1]))

    def test_volume_keys_and_boolean_switches_exist_in_actual_source(self):
        opt_prefs = REPO / 'Core/GameEngine/Source/Common/OptionPreferences.cpp'
        options = (opt_prefs if opt_prefs.is_file() else (REPO / 'GeneralsMD/Code/GameEngine/Source/GameClient/GUI/GUICallbacks/Menus/OptionsMenu.cpp')).read_text()
        global_data = (REPO / 'GeneralsMD/Code/GameEngine/Source/Common/GlobalData.cpp').read_text()
        for name in audio.VOLUMES:
            self.assertIn('find("' + name + '")', options)
        for name in audio.SWITCHES:
            line = next(line for line in global_data.splitlines() if '"' + name + '"' in line)
            self.assertIn('INI::parseBool', line)

    def test_master_disables_device_before_startup_and_bink_disables_tracks(self):
        miles = (REPO / 'Core/GameEngineDevice/Source/MilesAudioDevice/MilesAudioManager.cpp').read_text()
        open_sig = 'void MilesAudioManager::openDevice()' if 'void MilesAudioManager::openDevice()' in miles else 'void MilesAudioManager::openDevice( void )'
        method = miles.split(open_sig, 1)[1]
        self.assertLess(method.index('if (!TheGlobalData->m_audioOn)'), method.index('AIL_startup();'))
        self.assertIn('return;', method[:method.index('AIL_startup();')])
        bink = (REPO / 'Core/GameEngineDevice/Source/VideoDevice/Bink/BinkVideoPlayer.cpp').read_text()
        self.assertIn('if( !driver || retVal == 0)', bink)
        self.assertIn('BinkSetSoundTrack ( 0,nullptr );', bink)

    def test_exact_file_validation_rejects_volume_or_unrelated_settings(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            private, runtime = root / 'profile', root / 'runtime'
            private.mkdir()
            target = runtime / audio.OVERLAY
            target.parent.mkdir(parents=True)
            target.write_bytes(audio.MASTER)
            (private / 'Options.ini').write_bytes(audio.OPTIONS)
            audio.validate(private, runtime)
            for bad in (audio.OPTIONS.replace(b'MusicVolume = 0', b'MusicVolume = 1'), audio.OPTIONS + b'GameSpeed = 60\n'):
                (private / 'Options.ini').write_bytes(bad)
                with self.assertRaises(ValueError): audio.validate(private, runtime)

    def test_additive_overlay_does_not_replace_or_weaken_original_files(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = Path(folder)
            manifest = runtime_tests.TankRuntimeTests().layout(runtime)
            target = runtime / audio.OVERLAY
            target.parent.mkdir(parents=True)
            target.write_bytes(audio.MASTER)
            verify_layout(runtime, manifest, audio.overlay_files())
            with self.assertRaisesRegex(ValueError, 'Unlisted'): verify_layout(runtime, manifest)
            with self.assertRaisesRegex(ValueError, 'cannot replace'):
                verify_layout(runtime, manifest, {'Game/generalszh.exe': once.sha(runtime / 'Game/generalszh.exe')})

    def test_muted_preflight_requires_canonical_options_and_master_overlay(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(once, 'verify_layout'):
            case, runtime = player_tests.PlayerCaseTests().make_case(Path(folder))
            private = case / 'Profile/UserData'
            (private / 'Options.ini').write_bytes(audio.OPTIONS)
            target = runtime / audio.OVERLAY
            target.parent.mkdir(parents=True)
            target.write_bytes(audio.MASTER)
            plan = once.read(case / 'launch-plan.json')
            plan.update(audioMode=audio.MODE, optionsPresent=True, audioOverlay=audio.overlay_files())
            write(case / 'launch-plan.json', plan)
            manifest = once.read(case / 'case-manifest.json')
            manifest['files'] = {p.relative_to(case).as_posix(): once.sha(p) for p in case.rglob('*')
                                 if p.is_file() and p.name != 'case-manifest.json'}
            write(case / 'case-manifest.json', manifest)
            self.assertEqual(once.preflight(case / 'launch-plan.json')['audioMode'], audio.MODE)
            target.write_bytes(audio.MASTER + b'GameData\n  MaxCameraHeight = 999\nEnd\n')
            with self.assertRaisesRegex(ValueError, 'master-audio'): once.preflight(case / 'launch-plan.json')


if __name__ == '__main__':
    unittest.main()
