"""Only changed native selector/query paths; no UI, network or old medal suite."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from pathlib import Path
import os
import subprocess
import unittest

from test_native_boss_admission import function

ROOT = Path(__file__).resolve().parents[2]
SHELL = ROOT / 'GeneralsMD/Code/GameEngine/Source/GameClient/GUI/GUICallbacks/Menus/ArchipelagoShell.cpp'
STATE = ROOT / 'GeneralsMD/Code/GameEngine/Source/GameLogic/ArchipelagoState.cpp'


class NativeMissionSelectionTests(unittest.TestCase):
    def test_no_fixture_or_launch_fallback(self):
        source = SHELL.read_text()
        refresh = function(source, 'static Bool refreshMissionIntelData(')
        self.assertIn('getMissionSelectionSlotData()', refresh)
        self.assertIn('canEnterChallengeMap(map->mapLeafName)', refresh)
        self.assertNotIn('s_fixture.', refresh)
        self.assertNotIn('readTextFile(', refresh)
        self.assertNotIn('loadFixtureData(', refresh)
        screen = function(source, 'static void populateMissionIntelScreen(')
        self.assertNotIn('loadFixtureData(', screen)
        self.assertIn('buttonLaunch->winEnable(mission && mission->entryAllowed', screen)
        self.assertIn('getMissionSelectionSlotData()', screen)
        self.assertIn('refreshMissionIntelData()', function(source, 'void APMissionIntelUpdate('))
        system = function(source, 'WindowMsgHandledType APMissionIntelSystem(')
        self.assertLess(system.index('msg == GCM_SELECTED'), system.index('msg != GBM_SELECTED'))
        self.assertNotIn('MSG_NEW_GAME', system)
        self.assertIn('beginChallengeMissionSelection(mission->id)', system)
        self.assertIn('TheShell->push("Menus/ChallengeMenu.wnd")', system)
        self.assertNotIn('markRuntimeCheckComplete', source)
        self.assertNotIn('configureMarkerButton(', function(source, 'static void populateMissionIntelMarkers('))
        self.assertIn('return "NOT SET";', function(source, 'static AsciiString holdStatusValue('))
        self.assertIn('return "NOT SET";', function(source, 'static AsciiString winStatusValue('))

    def test_compiled_native_projection_and_selection(self):
        output = os.environ.get('GENERALSAP_SELECTOR_TEST_OUT')
        compiler = os.environ.get('GENERALSAP_SELECTOR_TEST_CL')
        if not output or not compiler:
            self.skipTest('Explicit existing compiler and NEW isolated output required')
        folder = Path(output).resolve()
        self.assertTrue(folder.is_relative_to(ROOT / 'build/archipelago'))
        folder.mkdir(exist_ok=False)
        source = SHELL.read_text()
        fixture = Path(__file__).with_name('native_mission_selection.cpp.in').read_text()
        fixture = fixture.replace('/* NATIVE_QUERY */', function(STATE.read_text(), 'const ArchipelagoSlotData* ArchipelagoState::getMissionSelectionSlotData('))
        signatures = ('static Int defaultSelectedMissionIndex(', 'static Int findMissionIndexById(',
                      'static Int defaultSelectedClusterIndex(', 'static APScreenState &missionIntelState(',
                      'static const APMissionFixture *selectedMissionFixture(', 'static const APClusterFixture *selectedClusterFixture(',
                      'static void selectMissionIntelMission(', 'static Bool refreshMissionIntelData(')
        fixture = fixture.replace('/* SELECTOR_FUNCTIONS */', '\n'.join(function(source, s) for s in signatures))
        system = function(source, 'WindowMsgHandledType APMissionIntelSystem(')
        start = system.index('if (msg == GCM_SELECTED)')
        end = system.index('if (msg != GBM_SELECTED)', start)
        fixture = fixture.replace('/* COMBO_NOTIFICATION */', system[start:end])
        cpp, exe = folder / 'selector.cpp', folder / 'selector.exe'
        cpp.write_text(fixture, encoding='ascii')
        built = subprocess.run([compiler, '/nologo', '/EHsc', '/std:c++17', '/W3', '/I' + str(ROOT / 'GeneralsMD/Code/GameEngine/Include'),
            str(cpp), '/Fo' + str(folder / 'selector.obj'), '/Fe' + str(exe), '/link', '/SUBSYSTEM:CONSOLE'],
            cwd=folder, capture_output=True, text=True, timeout=30)
        (folder / 'compile.stdout.txt').write_text(built.stdout)
        (folder / 'compile.stderr.txt').write_text(built.stderr)
        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        checked = subprocess.run([str(exe)], cwd=folder, capture_output=True, text=True, timeout=5)
        (folder / 'run.stdout.txt').write_text(checked.stdout)
        (folder / 'run.stderr.txt').write_text(checked.stderr)
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        self.assertRegex(checked.stdout.strip(), r'^PASS [1-9][0-9]+ native mission-selector assertions$')


if __name__ == '__main__':
    unittest.main()
