"""Small offline check of the actual natural-victory caller; no game libraries."""
from pathlib import Path
import os
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[2]
CALLER = ROOT / 'GeneralsMD/Code/GameEngine/Source/GameClient/GUI/GUICallbacks/Menus/ScoreScreen.cpp'


class NaturalMissionVictoryTests(unittest.TestCase):
    def test_compiled_current_mission_dispatch(self):
        output = os.environ.get('GENERALSAP_MISSION_TEST_OUT')
        compiler = os.environ.get('GENERALSAP_DISPATCH_TEST_CL')
        if not output or not compiler:
            self.skipTest('Explicit isolated console-test output/compiler required')
        folder = Path(output).resolve()
        self.assertTrue(folder.is_relative_to(ROOT / 'build/archipelago'))
        folder.mkdir(exist_ok=False)
        source = CALLER.read_text()
        start = source.index('if (isChallengeCampaign && TheCampaignManager && TheCampaignManager->isVictorious()')
        end = source.index('// Make Sure the layout is visible', start)
        block = source[start:end]
        self.assertLess(len(block), 3500)
        fixture = Path(__file__).with_name('natural_mission_victory.cpp.in').read_text().replace('/* PRODUCTION_CALLER */', block)
        cpp, exe = folder / 'mission.cpp', folder / 'mission.exe'
        cpp.write_text(fixture, encoding='ascii')
        include = ROOT / 'GeneralsMD/Code/GameEngine/Include'
        built = subprocess.run([compiler, '/nologo', '/EHsc', '/std:c++17', '/W3', '/I' + str(include),
            str(cpp), '/Fo' + str(folder / 'mission.obj'), '/Fe' + str(exe),
            '/link', '/SUBSYSTEM:CONSOLE'], cwd=folder, capture_output=True, text=True, timeout=30)
        (folder / 'compile.stdout.txt').write_text(built.stdout)
        (folder / 'compile.stderr.txt').write_text(built.stderr)
        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        checked = subprocess.run([str(exe)], cwd=folder, capture_output=True, text=True, timeout=5)
        (folder / 'run.stdout.txt').write_text(checked.stdout)
        (folder / 'run.stderr.txt').write_text(checked.stderr)
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        self.assertRegex(checked.stdout.strip(), r'^PASS (2[0-9]|[3-9][0-9]) mission-victory cases$')


if __name__ == '__main__':
    unittest.main()
