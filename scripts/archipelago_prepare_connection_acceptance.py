"""Inspect or record an UNAUTHORIZED native connection-input acceptance plan. Never launch."""
import argparse
import hashlib
import json
from pathlib import Path
import uuid

ROOT = Path(__file__).resolve().parents[1]
INPUTS = (
    'GeneralsMD/Code/GameEngine/Include/GameLogic/APPrivateBridgeOwner.h',
    'GeneralsMD/Code/GameEngine/Include/GameLogic/APPrivateBridgeWorker.h',
    'GeneralsMD/Code/GameEngine/Include/GameLogic/APPrivateBridgeMenu.h',
    'GeneralsMD/Code/GameEngine/Include/GameLogic/APPrivateBridgePackage.h',
    'GeneralsMD/Code/GameEngine/Include/GameLogic/APBridgeStatus.h',
    'GeneralsMD/Code/GameEngine/Source/GameClient/GUI/GUICallbacks/Menus/ArchipelagoShell.cpp',
    'Data/Archipelago/UI/Wnd/APConnect.wnd',
    'tools/bridge/GeneralsAPBridge/Program.cs',
    'tools/bridge/GeneralsAPBridge/PrivateChild.cs',
    'tools/bridge/GeneralsAPBridge/PrivateConnectionFrame.cs',
    'tools/bridge/GeneralsAPBridge/PrivateConnectionChannel.cs',
    'tools/bridge/GeneralsAPBridge/PrivateProfileLease.cs',
    'tools/bridge/GeneralsAPBridge/PrivateStartup.cs',
    'tools/bridge/GeneralsAPBridge/BridgeStatus.cs',
    'scripts/tests/bridge_receipts/ReceiptTests.cs',
    'scripts/tests/bridge_receipts/PrivateStartupTests.cs',
    'scripts/archipelago_prepare_private_bridge.py',
)


def plain(path, root):
    path, root = Path(path).absolute(), Path(root).absolute()
    if not path.is_relative_to(root) or '..' in path.parts:
        raise ValueError('Acceptance path is outside its required root')
    for parent in (path, *path.parents):
        if parent.exists() and (parent.is_symlink() or parent.is_junction()):
            raise ValueError('Linked acceptance paths are not supported')
        if parent == root: break
    return path


def inspect(root=ROOT):
    root = Path(root).absolute()
    pins = {}
    for name in INPUTS:
        file = plain(root / name, root)
        pins[name] = hashlib.sha256(file.read_bytes()).hexdigest()
    menu = (root / INPUTS[2]).read_text()
    if 'const bool ACTIONS_VERIFIED = false;' not in menu:
        raise ValueError('Production verification gate is not disabled')
    return dict(schemaVersion=1, kind='generalsap_native_connection_acceptance_plan',
        launchAuthorized=False, reservationCreated=False, packagePrepared=False,
        sourceHashes=pins,
        limits=dict(attempts=1, wallSeconds=300, foreground=True, windowed=True,
                    muted=True, missions=0, gameConnections=0, bridgeConnections=0,
                    retries=0, routineVideo=False, screenshots=4),
        prerequisites=['fresh explicit foreground approval and reviewed launch path',
            'FURI closed and exact shared ownership released',
            'new isolated matching native acceptance build and private runtime',
            'synthetic-only bridge entry pinned with all four artifacts',
            'test-only control activation, production gate unchanged',
            'audio-free/muted runtime setup reviewed before launch'],
        blockers=['no matching linked native acceptance executable prepared',
                  'no approved synthetic-only activation mechanism prepared',
                  'background-only native launch refusal remains in force'])


def prepare(output, root=ROOT):
    root = Path(root).absolute()
    output = plain(output, root / 'build')
    if output.exists(): raise ValueError('Acceptance preparation requires NEW output')
    plan = inspect(root)
    plan['caseId'] = 'connection-input-' + uuid.uuid4().hex
    output.mkdir(parents=True, exist_ok=False)
    with (output / 'acceptance-plan.json').open('x', encoding='utf-8') as stream:
        json.dump(plan, stream, indent=2, sort_keys=True)
        stream.write('\n')
    return plan


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare', type=Path, help='Write plan only to NEW build directory')
    args = parser.parse_args()
    print(json.dumps(prepare(args.prepare) if args.prepare else inspect(), indent=2, sort_keys=True))
