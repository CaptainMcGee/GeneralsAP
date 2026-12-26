"""Source wiring checks; executable projection tests are separate console fixtures."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from pathlib import Path
import unittest
from test_native_boss_admission import function

ROOT = Path(__file__).resolve().parents[2]
SHELL = ROOT/'GeneralsMD/Code/GameEngine/Source/GameClient/GUI/GUICallbacks/Menus/ArchipelagoShell.cpp'


class NativePlayerStatusTests(unittest.TestCase):
    def test_real_screens_do_not_read_review_fixture(self):
        source = SHELL.read_text()
        for name in ('populateHubScreen', 'populateConnectScreen', 'populateCheckTrackerScreen'):
            body = function(source, 'static void '+name+'(')
            self.assertIn('refreshPlayerData(TRUE)', body)
            self.assertNotIn('loadFixtureData(', body)
            self.assertNotIn('s_fixture.', body)
        for name in ('ArchipelagoHubUpdate', 'APConnectUpdate', 'APCheckTrackerUpdate'):
            self.assertIn('refreshPlayerData()', function(source, 'void '+name+'('))

    def test_status_uses_private_userdata_and_never_writes_progress(self):
        source = SHELL.read_text()
        read = function(source, 'static std::string readBridgeStatus(')
        self.assertIn('getPath_UserData()', read)
        self.assertIn('APBridgeStatus::MAX_BYTES', read)
        body = function(source, 'static Bool refreshPlayerData(')
        self.assertIn('getMissionSelectionSlotData()', body)
        self.assertIn('isCheckComplete(', body)
        for forbidden in ('markRuntimeCheckComplete', 'grantCheckForKill', 'unlockGroup', 'loadFixtureData', 'ofstream'):
            self.assertNotIn(forbidden, body)
        screen = function(source, 'static void populateConnectScreen(')
        self.assertEqual(screen.count('winEnable(FALSE)'), 2)
        self.assertNotIn('"Stored"', screen)

    def test_confirmation_is_not_local_submission(self):
        source = (ROOT/'tools/bridge/GeneralsAPBridge/ApNetworkBridge.cs').read_text()
        cycle = function(source, 'private static async Task<BridgeCycleResult> RunNetworkCycleAsync(')
        self.assertNotIn('ServerAcknowledgedLocationIds.Add', cycle)
        self.assertIn('PublishBridgeStatus(', cycle)
        for name in ('SetServerLocationState', 'ApplyRoomUpdate'):
            self.assertIn('ServerAcknowledgedLocationIds.Add', function(source, 'public void '+name+'('))


if __name__ == '__main__':
    unittest.main()
