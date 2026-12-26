"""Changed AP ScoreScreen routing only; all game/UI/audio services are inert."""
from pathlib import Path
import os
import subprocess
import sys
import unittest

_THIS_DIR = str(Path(__file__).resolve().parent)
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from test_native_boss_admission import function

ROOT = Path(__file__).resolve().parents[2]
SCORE = ROOT / 'GeneralsMD/Code/GameEngine/Source/GameClient/GUI/GUICallbacks/Menus/ScoreScreen.cpp'
HEADER = ROOT / 'GeneralsMD/Code/GameEngine/Include/GameLogic/ArchipelagoState.h'


class NativeScoreReturnTests(unittest.TestCase):
    def test_ap_route_precedes_retail_and_does_not_report(self):
        source = SCORE.read_text()
        block = function(source, 'else if ( controlID == buttonContinueID )')
        retail_next = 'CheckForCDAtGameStart(' if 'CheckForCDAtGameStart(' in block else 'startNextCampaignGame()'
        self.assertLess(block.index('s_apChallengeScore'), block.index(retail_next))
        early = function(block, 'if (s_apChallengeScore)')
        self.assertIn('return MSG_HANDLED;', early)
        route = function(source, 'static void returnToAPMissionSelectionFromScore(')
        for forbidden in ('MSG_NEW_GAME', 'markRuntimeCheckComplete', 'gotoNextMission', 'setCampaign', 'unlock', 'readTextFile'):
            self.assertNotIn(forbidden, route)
        self.assertLess(route.index('if (s_apScoreExitRequested)'), route.index('popImmediate()'))
        self.assertIn('TheShell->push("Menus/APMissionIntel.wnd")', route)
        finish_sig = 'void finishSinglePlayerInit()\n{' if 'void finishSinglePlayerInit()\n{' in source else 'void finishSinglePlayerInit( void )\n{'
        finish = function(source, finish_sig)
        self.assertIn('if (!s_apChallengeScore)\n\t\t\tTheCampaignManager->gotoNextMission();', finish)
        self.assertIn('else if(TheCampaignManager->getCurrentMap().isEmpty())', finish)
        self.assertIn('s_apChallengeScore ? "GUI:Back" : "GUI:Retry"', finish)
        query = function(HEADER.read_text(), 'Bool hasAPSessionContext(')
        self.assertNotIn('hasVerifiedSlotData', query)
        self.assertIn('m_progressSeedId.isNotEmpty()', query)

    def test_compiled_score_presentation_and_return(self):
        output = os.environ.get('GENERALSAP_SCORE_TEST_OUT')
        compiler = os.environ.get('GENERALSAP_SCORE_TEST_CL')
        if not output or not compiler:
            self.skipTest('Explicit existing compiler and NEW isolated output required')
        folder = Path(output).resolve()
        self.assertTrue(folder.is_relative_to(ROOT / 'build/archipelago'))
        folder.mkdir(exist_ok=False)
        source = SCORE.read_text()
        fixture = Path(__file__).with_name('native_score_return.cpp.in').read_text()
        fixture = fixture.replace('/* AP_CONTEXT */', function(HEADER.read_text(), 'Bool hasAPSessionContext('))
        start = source.index('s_apChallengeScore = screenType ==')
        capture = source[start:source.index(';', start) + 1]
        fixture = fixture.replace('/* CAPTURE */', capture)
        init = function(source, 'void ScoreScreenInit(')
        start = init.index('s_apChallengeScore = FALSE;')
        fixture = fixture.replace('/* RESET_CAPTURE */', init[start:init.index('s_apScoreExitRequested = FALSE;', start) + len('s_apScoreExitRequested = FALSE;')])
        fixture = fixture.replace('/* RETURN_HELPER */', function(source, 'static void returnToAPMissionSelectionFromScore('))
        finish_sig = 'void finishSinglePlayerInit()\n{' if 'void finishSinglePlayerInit()\n{' in source else 'void finishSinglePlayerInit( void )\n{'
        fixture = fixture.replace('/* FINISH_FUNCTION */', function(source, finish_sig))
        continuation = function(source, 'else if ( controlID == buttonContinueID )')
        fixture = fixture.replace('/* CONTINUE_BODY */', continuation[continuation.index('{'):])
        cpp, exe = folder / 'score.cpp', folder / 'score.exe'
        cpp.write_text(fixture, encoding='ascii')
        built = subprocess.run([compiler, '/nologo', '/EHsc', '/std:c++17', '/W3', str(cpp),
            '/Fo' + str(folder / 'score.obj'), '/Fe' + str(exe), '/link', '/SUBSYSTEM:CONSOLE'],
            cwd=folder, capture_output=True, text=True, timeout=30)
        (folder / 'compile.stdout.txt').write_text(built.stdout)
        (folder / 'compile.stderr.txt').write_text(built.stderr)
        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        checked = subprocess.run([str(exe)], cwd=folder, capture_output=True, text=True, timeout=5)
        (folder / 'run.stdout.txt').write_text(checked.stdout)
        (folder / 'run.stderr.txt').write_text(checked.stderr)
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        self.assertRegex(checked.stdout.strip(), r'^PASS [1-9][0-9]+ AP ScoreScreen routing assertions$')


if __name__ == '__main__':
    unittest.main()
