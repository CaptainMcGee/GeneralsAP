"""Changed AP intent/picker/queue paths only, with no real UI or game services."""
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
BASE = ROOT / 'GeneralsMD/Code/GameEngine/Source'
CORE_BASE = ROOT / 'Core/GameEngine/Source'
STATE = BASE / 'GameLogic/ArchipelagoState.cpp'
SHELL = BASE / 'GameClient/GUI/GUICallbacks/Menus/ArchipelagoShell.cpp'
_PICKER_CORE = CORE_BASE / 'GameClient/GUI/GUICallbacks/Menus/ChallengeMenu.cpp'
PICKER = _PICKER_CORE if _PICKER_CORE.is_file() else (BASE / 'GameClient/GUI/GUICallbacks/Menus/ChallengeMenu.cpp')
_SHELL_CPP_CORE = CORE_BASE / 'GameClient/GUI/Shell/Shell.cpp'
SHELL_CPP = _SHELL_CPP_CORE if _SHELL_CPP_CORE.is_file() else (BASE / 'GameClient/GUI/Shell/Shell.cpp')
CAMPAIGN = BASE / 'GameClient/System/CampaignManager.cpp'


def body(source, signature):
    text = function(source, signature)
    return text[text.index('{'):]


class NativeGeneralHandoffTests(unittest.TestCase):
    def test_existing_reset_retains_challenge_context(self):
        # The post-clear check depends on the existing immediate shell shutdown
        # retaining ChallengeGameInfo, as the retail launch path already does.
        shutdown = function(PICKER.read_text(), 'void ChallengeMenuShutdown(')
        immediate = function(shutdown, 'if( popImmediate )')
        self.assertIn('return;', immediate)
        self.assertNotIn('delete TheChallengeGameInfo', immediate)
        self.assertLess(shutdown.index(immediate), shutdown.index('delete TheChallengeGameInfo'))
        shell = SHELL_CPP.read_text()
        self.assertIn('popImmediate();', function(shell, 'void Shell::reset('))
        self.assertNotIn('cancelChallengeMissionSelection()', function(STATE.read_text(), 'void ArchipelagoState::reset('))

    def test_real_choice_is_rechecked_before_queue(self):
        source = PICKER.read_text()
        play = function(source, 'else if( controlID == buttonPlayID )')
        self.assertLess(play.index('chosenGeneral < 0'), play.index('configureAPGeneralCampaign('))
        order = ['configureAPGeneralCampaign(chosenGeneral)', 'm_pendingFile =', 'clearGameData(',
                 'validateAPChallengeStart(chosenGeneral)', 'appendMessage(', 'cancelChallengeMissionSelection()']
        self.assertEqual(sorted(play.index(s) for s in order), [play.index(s) for s in order])
        self.assertIn('else\n\t\t\t\t\tsetGeneralCampaign(chosenGeneral);', play)
        configure = function(source, 'static Bool configureAPGeneralCampaign(')
        self.assertNotIn('setCampaign(', configure)
        self.assertIn('setCampaignAndMission(persona.getCampaign(), mission->m_name)', configure)
        init = function(source, 'void ChallengeMenuInit(')
        self.assertIn('hasPendingChallengeMissionSelection()', init)
        self.assertIn('if (isAPMissionSelection) lastButtonIndex = -1;', init)
        self.assertIn('cancelChallengeMissionSelection()', function(source, 'else if( controlID == buttonBackID )'))
        self.assertIn('buttonBackID', function(source, 'WindowMsgHandledType ChallengeMenuInput('))
        self.assertIn('findAPChallengeMission(i)', function(source, 'void setEnabledButtons('))

    def test_pending_selection_is_volatile_and_not_a_rule(self):
        source = STATE.read_text()
        for name in ('Bool ArchipelagoState::saveToFile(', 'void ArchipelagoState::exportBridgeState('):
            self.assertNotIn('pendingChallenge', function(source, name))
        self.assertIn('cancelChallengeMissionSelection()', function(source, 'void ArchipelagoState::wipeProgress('))
        self.assertNotIn('cancelChallengeMissionSelection()', function(source, 'void ArchipelagoState::reset('))
        pending = function(source, 'const ArchipelagoSlotMap* ArchipelagoState::getPendingChallengeMission(')
        for requirement in ('getMissionSelectionSlotData()', 'getSeedId()', 'getSlotName()', 'getSlotDataHash()', 'canEnterChallengeMap('):
            self.assertIn(requirement, pending)
        for signature in ('Bool ArchipelagoState::beginChallengeMissionSelection(', 'const ArchipelagoSlotMap* ArchipelagoState::getPendingChallengeMission('):
            block = function(source, signature)
            self.assertNotIn('markRuntimeCheckComplete', block)
            self.assertNotIn('mission_hold', block)
            self.assertNotIn('unlockGeneral', block)
        launch = function(SHELL.read_text(), 'else if (controlID == TheNameKeyGenerator->nameToKey("APMissionIntel.wnd:ButtonLaunch"))')
        self.assertIn('beginChallengeMissionSelection(mission->id)', launch)
        self.assertIn('setCurrentDifficulty(TheCampaignManager->getGameDifficulty())', launch)
        self.assertNotIn('MSG_NEW_GAME', launch)

    def test_compiled_chosen_general_handoff(self):
        output = os.environ.get('GENERALSAP_HANDOFF_TEST_OUT')
        compiler = os.environ.get('GENERALSAP_HANDOFF_TEST_CL')
        if not output or not compiler:
            self.skipTest('Explicit existing compiler and NEW isolated output required')
        folder = Path(output).resolve()
        self.assertTrue(folder.is_relative_to(ROOT / 'build/archipelago'))
        folder.mkdir(exist_ok=False)
        state, shell, picker = STATE.read_text(), SHELL.read_text(), PICKER.read_text()
        fixture = Path(__file__).with_name('native_general_handoff.cpp.in').read_text()
        state_methods = ('const ArchipelagoSlotData* ArchipelagoState::getMissionSelectionSlotData(',
                         'Bool ArchipelagoState::beginChallengeMissionSelection(',
                         'const ArchipelagoSlotMap* ArchipelagoState::getPendingChallengeMission(',
                         'void ArchipelagoState::cancelChallengeMissionSelection(')
        fixture = fixture.replace('/* STATE_METHODS */', '\n'.join(function(state, name) for name in state_methods))
        fixture = fixture.replace('/* CAMPAIGN_LOOKUP */', function(CAMPAIGN.read_text(), 'const Campaign* CampaignManager::findCampaign('))
        helpers = ('static Int getArchipelagoGeneralIndexForPersona(', 'static const Mission* findAPChallengeMission(',
                   'static Bool configureAPGeneralCampaign(', 'static Bool validateAPChallengeStart(')
        fixture = fixture.replace('/* PICKER_HELPERS */', '\n'.join(function(picker, name) for name in helpers))
        fixture = fixture.replace('/* PLAY_BODY */', body(picker, 'else if( controlID == buttonPlayID )'))
        fixture = fixture.replace('/* BACK_BODY */', body(picker, 'else if( controlID == buttonBackID )'))
        fixture = fixture.replace('/* OPEN_PICKER */', body(shell, 'else if (controlID == TheNameKeyGenerator->nameToKey("APMissionIntel.wnd:ButtonLaunch"))'))
        init = function(picker, 'void ChallengeMenuInit(')
        fixture = fixture.replace('/* PICKER_INTENT */', init[init.index('{') + 1:init.index('if( !TheChallengeGameInfo )')])
        cpp, exe = folder / 'handoff.cpp', folder / 'handoff.exe'
        cpp.write_text(fixture, encoding='ascii')
        built = subprocess.run([compiler, '/nologo', '/EHsc', '/std:c++17', '/W3', '/I' + str(ROOT / 'GeneralsMD/Code/GameEngine/Include'),
            str(cpp), '/Fo' + str(folder / 'handoff.obj'), '/Fe' + str(exe), '/link', '/SUBSYSTEM:CONSOLE'],
            cwd=folder, capture_output=True, text=True, timeout=30)
        (folder / 'compile.stdout.txt').write_text(built.stdout)
        (folder / 'compile.stderr.txt').write_text(built.stderr)
        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        checked = subprocess.run([str(exe)], cwd=folder, capture_output=True, text=True, timeout=5)
        (folder / 'run.stdout.txt').write_text(checked.stdout)
        (folder / 'run.stderr.txt').write_text(checked.stderr)
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        self.assertRegex(checked.stdout.strip(), r'^PASS [1-9][0-9]+ chosen-general handoff assertions$')


if __name__ == '__main__':
    unittest.main()
