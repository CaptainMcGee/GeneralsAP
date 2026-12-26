"""Extract actual save-load and cleanup decisions; never open the game or real save."""
from pathlib import Path
import sys
import unittest

_THIS_DIR = str(Path(__file__).resolve().parent)
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from test_native_boss_admission import function

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT/'GeneralsMD/Code/GameEngine/Source/Common/System/SaveGame/GameState.cpp'
_CORE_DISPATCH = ROOT/'Core/GameEngine/Source/GameLogic/System/GameLogicDispatch.cpp'
DISPATCH = _CORE_DISPATCH if _CORE_DISPATCH.is_file() else (ROOT/'GeneralsMD/Code/GameEngine/Source/GameLogic/System/GameLogicDispatch.cpp')
POPUP = ROOT/'GeneralsMD/Code/GameEngine/Source/GameClient/GUI/GUICallbacks/Menus/PopupSaveLoad.cpp'


def native_fixture(state, dispatch):
    cleanup = function(dispatch, 'void GameLogic::clearGameData(')
    if 'if ((quitInitialFile' in cleanup:
        at = cleanup.index('if ((quitInitialFile')
    elif 'if (quitInitialFile' in cleanup:
        at = cleanup.index('if (quitInitialFile')
    else:
        at = cleanup.index('if (TheGlobalData->m_initialFile')
    guard = function(cleanup[at:], 'if (')
    template = Path(__file__).with_name('native_tank_save_transition.cpp.in').read_text()
    return template.replace('/* QUIT_GUARD */', guard).replace(
        '/* LOAD_FUNCTION */', function(state, 'SaveCode GameState::loadGame('))


class SaveTransitionTests(unittest.TestCase):
    def test_all_load_cleanup_paths_opt_out_of_direct_file_exit(self):
        load = function(STATE.read_text(), 'SaveCode GameState::loadGame(')
        self.assertEqual(load.count('clearGameData( FALSE, FALSE )'), 2)
        popup = function(POPUP.read_text(), 'static void doLoadGame()')
        self.assertIn('clearGameData( FALSE, FALSE )', popup)

    def test_actual_quit_request_is_never_reset(self):
        load = function(STATE.read_text(), 'SaveCode GameState::loadGame(')
        self.assertNotIn('setQuitting', load)
        self.assertNotIn('m_initialFile', load)
        self.assertIn('snapshot load failed', load)
        self.assertIn('post-process load failed', load)

    def test_fixture_embeds_production_load_and_cleanup_guard(self):
        state, dispatch = STATE.read_text(), DISPATCH.read_text()
        fixture = native_fixture(state, dispatch)
        self.assertIn(function(state, 'SaveCode GameState::loadGame('), fixture)
        self.assertIn('quitInitialFile && TheGlobalData->m_initialFile', fixture)
        self.assertNotIn('/* LOAD_FUNCTION */', fixture)


if __name__ == '__main__':
    unittest.main()
