"""Executable fixture extraction for the real promotion loops and lock drawing."""
from pathlib import Path
import re
import sys
import unittest

_THIS_DIR = str(Path(__file__).resolve().parent)
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from test_native_boss_admission import function

ROOT=Path(__file__).resolve().parents[2]
_CORE_GUI=ROOT/'Core/GameEngine/Source/GameClient/GUI'
_MD_GUI=ROOT/'GeneralsMD/Code/GameEngine/Source/GameClient/GUI'
BAR=(_CORE_GUI/'ControlBar/ControlBar.cpp') if (_CORE_GUI/'ControlBar/ControlBar.cpp').is_file() else (_MD_GUI/'ControlBar/ControlBar.cpp')
COMMAND=BAR.with_name('ControlBarCommand.cpp')
GADGET=(_CORE_GUI/'Gadget/GadgetPushButton.cpp') if (_CORE_GUI/'Gadget/GadgetPushButton.cpp').is_file() else (_MD_GUI/'Gadget/GadgetPushButton.cpp')
_CORE_RENDER=ROOT/'Core/GameEngineDevice/Source/W3DDevice/GameClient/GUI/Gadget/W3DPushButton.cpp'
RENDER=_CORE_RENDER if _CORE_RENDER.is_file() else (ROOT/'GeneralsMD/Code/GameEngineDevice/Source/W3DDevice/GameClient/GUI/Gadget/W3DPushButton.cpp')


def native_fixture():
    body=function(BAR.read_text(),'void ControlBar::populatePurchaseScience(')
    loops=[]
    for rank in (1,3,8):
        match=re.search(r'for\( i = 0; i < MAX_PURCHASE_SCIENCE_RANK_'+str(rank)+r'; i\+\+ \)\s*\{',body)
        if not match: raise ValueError('Missing production rank loop')
        loops.append(function(body[match.start():],'for('))
    fixture=Path(__file__).with_name('native_tank_lock_ui.cpp.in').read_text()
    return fixture.replace('/* NEW_BUTTON */',function(GADGET.read_text(),'PushButtonData * getNewPushButtonData()')).replace(
        '/* SET_LOCK */',function(GADGET.read_text(),'void GadgetButtonSetArchipelagoLocked(')).replace(
        '/* DRAW_LOCK */',function(RENDER.read_text(),'static void drawArchipelagoLock(')).replace('/* LOOPS */','\n'.join(loops))


class LockUITests(unittest.TestCase):
    def test_badge_is_independent_of_missing_texture_and_veterancy(self):
        source=COMMAND.read_text()
        self.assertNotIn('getArchipelagoLockImage',source)
        self.assertNotIn('ArchipelagoLock.tga',source)
        self.assertIn('GadgetButtonSetArchipelagoLocked( win,',source)
        setter=function(GADGET.read_text(),'void GadgetButtonSetArchipelagoLocked(')
        self.assertNotIn('overlayImage',setter)

    def test_three_renderer_paths_and_command_reuse_clear_lock(self):
        self.assertEqual(RENDER.read_text().count('if (pData->archipelagoLocked) drawArchipelagoLock('),3)
        reset=function(BAR.read_text(),'void ControlBar::setControlCommand(')
        self.assertIn('GadgetButtonSetArchipelagoLocked( button, FALSE )',reset)

    def test_actual_loops_and_drawing_are_embedded(self):
        text=native_fixture()
        self.assertNotIn('/* LOOPS */',text)
        self.assertEqual(text.count('TheArchipelagoState->mayPurchaseScience(player, st)'),3)


if __name__=='__main__': unittest.main()
