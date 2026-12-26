"""Wiring negatives for console-only cancellation; no real signal or socket."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from pathlib import Path
import unittest
from test_native_boss_admission import function

ROOT = Path(__file__).resolve().parents[2]


class BridgeStopWiringTests(unittest.TestCase):
    def test_console_handler_is_scoped_and_menu_controls_stay_disabled(self):
        lifetime = (ROOT/'tools/bridge/GeneralsAPBridge/BridgeLifecycle.cs').read_text()
        body = function(lifetime, 'private static async Task<int> RunNetworkConsoleAsync(')
        self.assertIn('Console.CancelKeyPress += cancel;', body)
        self.assertIn('finally', body)
        self.assertIn('Console.CancelKeyPress -= cancel;', body)
        self.assertIn('request.Cancel = true;', body)
        self.assertIn('RunNetworkBridgeAsync(args, stop.Token)', body)
        main = (ROOT/'tools/bridge/GeneralsAPBridge/Program.cs').read_text()
        self.assertIn('RunNetworkConsoleAsync(parsed).GetAwaiter().GetResult()', main)
        shell = (ROOT/'GeneralsMD/Code/GameEngine/Source/GameClient/GUI/GUICallbacks/Menus/ArchipelagoShell.cpp').read_text()
        self.assertEqual(function(shell, 'static void populateConnectScreen(').count('winEnable(FALSE)'), 2)

    def test_abort_and_receive_drain_are_owned_by_session(self):
        source = (ROOT/'tools/bridge/GeneralsAPBridge/ApNetworkBridge.cs').read_text()
        session = function(source, 'private static async Task<int> RunNetworkSessionAsync(')
        self.assertIn('socket.ConnectAsync(serverUri, stop)', session)
        loop = function(source, 'private static async Task<int> RunNetworkLoopAsync(')
        self.assertIn('Task.Delay(pollDelay, stop)', loop)
        self.assertIn('ReceiveTextMessageAsync(socket, socketCts.Token)', loop)
        self.assertIn('await CloseSocketGracefullyAsync(socket);', loop)
        cleanup = loop[loop.index('finally'):]
        self.assertLess(cleanup.index('socket.Abort()'), cleanup.index('await DrainNetworkReceiveAsync(receiveTask)'))
        receive = function(source, 'private static async Task<string?> ReceiveTextMessageAsync(')
        self.assertIn('using MemoryStream stream', receive)
        self.assertIn('socket.ReceiveAsync(buffer, stop)', receive)


if __name__ == '__main__':
    unittest.main()
