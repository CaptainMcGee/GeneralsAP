from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]


class PrivateMenuWiringTests(unittest.TestCase):
    def test_real_layout_has_masked_bounded_entries(self):
        layout = (ROOT/'Data/Archipelago/UI/Wnd/APConnect.wnd').read_text()
        for name in ('EditHost', 'EditPort', 'EditSlot', 'EditPassword'):
            match = re.search(r'WINDOW\s+WINDOWTYPE = (\w+);(?:(?!\n\s*END\b).)*NAME = "APConnect.wnd:' + name + r'";(?:(?!\n\s*END\b).)*', layout, re.S)
            self.assertIsNotNone(match, name)
            block = match.group(0)
            self.assertEqual(match.group(1), 'ENTRYFIELD')
            self.assertIn('TEXTENTRYDATA = MAXLEN:', block)
            self.assertIn('SECRETTEXT: ' + ('1' if name == 'EditPassword' else '0'), block)
        self.assertIn('MAXLEN: 5, SECRETTEXT: 0, NUMERICALONLY: 1', layout)

    def test_actions_remain_gated_and_no_static_text_calls_on_entries(self):
        source = (ROOT/'GeneralsMD/Code/GameEngine/Source/GameClient/GUI/GUICallbacks/Menus/ArchipelagoShell.cpp').read_text()
        header = (ROOT/'GeneralsMD/Code/GameEngine/Include/GameLogic/APPrivateBridgeMenu.h').read_text()
        self.assertIn('const bool ACTIONS_VERIFIED = false;', header)
        self.assertNotRegex(source, r'setStaticText\("APConnect.wnd:Edit')
        self.assertIn('if (!APPrivateBridgeMenu::ACTIONS_VERIFIED || !TheGlobalData) return;', source)
        self.assertIn('identity.bridgeInstance = s_privateInstance;', source)
        self.assertIn('s_privateWorker.start(std::move(task))', source)
        self.assertIn('GadgetTextEntryGetText(field)', source)
        self.assertIn('SecureZeroMemory(&values[3][0]', source)
        shutdown = source[source.index('void APConnectShutdown('):source.index('WindowMsgHandledType APConnectInput(')]
        self.assertIn('clearPrivatePassword();', shutdown)
        self.assertNotIn('requestStop', shutdown)


if __name__ == '__main__': unittest.main()
