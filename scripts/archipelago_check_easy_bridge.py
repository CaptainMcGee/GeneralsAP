"""Bounded file-only bridge cycles in a disposable verification profile; no network."""
import argparse
import json
from pathlib import Path
import subprocess
from archipelago_build_foundry import read


def verify(package, out, map_key='toxin'):
    out.mkdir(parents=True, exist_ok=False)
    slot = read(package / 'Inputs/Seed-Slot-Data.fixture.json')
    camps = [c for value in slot['maps'].values() for c in value['clusters']]
    if len(camps) != 1 or len(slot['maps'][map_key]['clusters']) != 1:
        raise ValueError('Expected exactly one component camp')
    roots = slot['maps'][map_key]['clusters'][0]['units']
    exe = (package / 'Bridge/GeneralsAPBridge.exe').resolve()
    command = [str(exe), '--once', '--archipelago-dir', str(out.resolve()),
               '--slot-data', str((package / 'Inputs/Seed-Slot-Data.fixture.json').resolve())]
    def cycle(ok=True):
        result = subprocess.run(command, capture_output=True, text=True, timeout=20,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if (result.returncode == 0) != ok:
            raise ValueError('Bridge expectation failed: ' + result.stdout + result.stderr)
        return result
    cycle()
    payload = {'stateVersion': 1, 'seedId': slot['seedId'], 'slotName': slot['slotName'],
               'completedChecks': [roots[0]['runtimeKey']], 'completedLocations': []}
    outbound = out / 'Bridge-Outbound.json'
    outbound.write_text(json.dumps(payload))
    cycle()
    session = out / 'LocalBridgeSession.json'
    first = read(session)
    if first['completedLocations'] != [roots[0]['apLocationId']] or first['completedChecks'] != [roots[0]['runtimeKey']]:
        raise ValueError('Bridge root translation incorrect')
    cycle()  # Fresh bridge process and unchanged input, not an in-game reconnect claim.
    if read(session) != first:
        raise ValueError('Bridge replay changed saved session')
    payload['completedChecks'] = [root['runtimeKey'] for root in roots]
    outbound.write_text(json.dumps(payload))
    cycle()
    complete = read(session)
    if (set(complete['completedLocations']) != {root['apLocationId'] for root in roots}
            or set(complete['completedChecks']) != set(payload['completedChecks'])
            or len(complete['completedLocations']) != len(roots)
            or len(complete['completedChecks']) != len(roots)):
        raise ValueError('Bridge did not translate every distinct root exactly once')
    cycle()
    if read(session) != complete:
        raise ValueError('Bridge all-root replay changed saved session')
    payload['seedId'] = 'WRONG-SESSION'
    outbound.write_text(json.dumps(payload))
    saved = session.read_bytes()
    cycle(False)
    if session.read_bytes() != saved:
        raise ValueError('Wrong-session progress mutated session')
    receipt = {'schemaVersion': 1, 'fileTranslationPassed': True, 'allRootTranslationsPassed': True, 'replayPassed': True,
               'wrongSessionRejected': True, 'gameLaunched': False, 'serverConnected': False,
               'mapKey': map_key, 'rootCount': len(roots),
               'syntheticCompletionsOnly': True, 'naturalKillVerified': False}
    (out / 'verification.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print('Console bridge: every root translated once, saved-session replay and wrong-session refusal passed; no game/server.')
    return receipt


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--package', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--map-key', default='toxin')
    args = parser.parse_args()
    verify(args.package, args.out, args.map_key)
