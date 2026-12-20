"""Prepare and inspect one Tank follow-up. No launching, input, grants or profile writes."""
import argparse
import hashlib
import json
from pathlib import Path

from archipelago_build_foundry import REPO, read
from archipelago_integration_snapshot import sha
from archipelago_prepare_tank_slice_check import fresh_slot, initial_session
from archipelago_verify_offline_path import write_new

PHASES = ('before_fight', 'after_kill', 'after_reload', 'after_bridge_replay')
FILES = {'save': 'Save/ArchipelagoState.json', 'outbound': 'Archipelago/Bridge-Outbound.json',
         'session': 'Archipelago/LocalBridgeSession.json', 'slot': 'Archipelago/Seed-Slot-Data.json'}
LIMIT = 4 * 1024 * 1024


def new_output(path):
    path = path.resolve()
    if path.exists() or not path.is_relative_to((REPO/'build/archipelago').resolve()):
        raise ValueError('Use a NEW output inside integration build/archipelago')
    return path


def prepare(package, candidate, rendering, out):
    out = new_output(out)
    manifest, receipt, previous = read(package/'package.json'), read(candidate/'candidate.json'), read(rendering)
    review_path = rendering.with_name('visible-review-and-cleanup.json')
    review = read(review_path)
    if (not previous.get('visibleRenderingAccepted') or not previous.get('mutedAccepted')
            or previous.get('attempt', {}).get('exitCode') != 0
            or not previous.get('exactOwnedReservationReleased')
            or review.get('caseId') != previous.get('caseId')
            or review.get('candidateSha256') != receipt['sha256']):
        raise ValueError('Previous rendering check has not completed successfully')
    if (manifest.get('kind') != 'generalsap_inert_tank_slice_overlay' or manifest.get('rootCount') != 22
            or manifest['candidateSha256'] != receipt['sha256'] or receipt.get('installed')
            or sha(Path(receipt['executable'])) != receipt['sha256']):
        raise ValueError('Corrected candidate identity differs')
    case = out/'future-case'
    cid = 'tank-mission04-'+hashlib.sha256((str(case)+'|'+receipt['sha256']).encode()).hexdigest()[:12]
    slot = fresh_slot(read(package/'Inputs/Seed-Slot-Data.fixture.json'), cid)
    session, player = initial_session(read(package/'Proposal/source.proposed.json'), slot)
    roots = {u['runtimeKey']: {'locationId': u['apLocationId'], 'template': u['defenderTemplate'],
             'rootId': u['rootId'], 'tier': c['tier'], 'upgrades': u['upgrades']}
             for c in slot['maps']['tank']['clusters'] for u in c['units']}
    easy = [key for key, value in roots.items() if value['tier'] == 'easy']
    if len(roots) != 22 or len(easy) != 8 or len({r['locationId'] for r in roots.values()}) != 22:
        raise ValueError('Expected unchanged 22 roots, including eight Easy roots')
    pins = {str(p.resolve()): sha(p) for p in (package/'package.json', candidate/'candidate.json',
            candidate/'source-lock.json', package/'Inputs/Seed-Slot-Data.fixture.json',
            package/'Proposal/source.proposed.json', rendering, review_path, Path(__file__))}
    out.mkdir(parents=True, exist_ok=False)
    write_new(out/'proposed-seed.fixture.json', slot)
    write_new(out/'proposed-player.fixture.json', session)
    packet = {'schemaVersion': 1, 'kind': 'generalsap_tank_remaining_check', 'caseId': cid,
        'futureCase': str(case), 'futureUserData': str(case/'player-case/Profile/UserData'),
        'package': str(package), 'candidate': str(candidate), 'candidateSha256': receipt['sha256'],
        'slotSha256': sha(out/'proposed-seed.fixture.json'), 'seedId': slot['seedId'],
        'slotName': slot['slotName'], 'sessionNonce': slot['sessionNonce'], 'roots': roots,
        'easyRoots': easy, 'sessionOptions': session['sessionOptions'], 'receivedItems': session['receivedItems'],
        'playerSetup': player, 'phases': list(PHASES), 'launchAuthorized': False,
        'runtimePrepared': False, 'profilePrepared': False, 'serverConnected': False,
        'fullSourceAndRetailPreflightDeferred': True,
        'scope': 'One natural Easy camp kill, camp assistance/return and actual game save/reload; no victory or balance proof.'}
    write_new(out/'packet.json', packet)
    write_new(out/'input-pins.json', pins)
    if any(sha(Path(p)) != digest for p, digest in pins.items()):
        raise ValueError('Preparation input changed')
    return packet


def unique(values, label, kind=str):
    if not isinstance(values, list) or any(type(x) is not kind for x in values) or len(values) != len(set(values)):
        raise ValueError('Malformed or duplicated '+label)
    return set(values)


def inspect_state(packet, documents, slot_hash):
    save, outbound, session, slot = (documents[k] for k in ('save', 'outbound', 'session', 'slot'))
    if slot_hash != packet['slotSha256'] or slot['seedId'] != packet['seedId']:
        raise ValueError('Wrong slot bytes or seed')
    if save.get('version') != 5 or outbound.get('stateVersion') != 5 or outbound.get('bridgeVersion') != 1:
        raise ValueError('Unsupported native record version')
    for doc in (save, outbound, session):
        if doc.get('seedId') != packet['seedId'] or doc.get('slotName') != packet['slotName']:
            raise ValueError('Wrong seed or player')
        if doc.get('sessionOptions') != packet['sessionOptions']:
            raise ValueError('Money, production or starter settings changed')
    if (save.get('lastImportedSessionNonce') != packet['sessionNonce']
            or outbound.get('sessionNonce') != packet['sessionNonce'] or session.get('sessionNonce') != packet['sessionNonce']):
        raise ValueError('Wrong session nonce')
    if outbound.get('runtimeSpawnSource') != 'Seed-Slot-Data.json sha256:'+slot_hash:
        raise ValueError('Native spawn source differs from the pinned slot')
    if save.get('lastAppliedReceivedItemSequence') != 0 or outbound.get('lastAppliedReceivedItemSequence') != 0:
        raise ValueError('Initial receipt was not applied exactly once')
    if session.get('receivedItems') != packet['receivedItems']:
        raise ValueError('Unexpected received items')
    cursor = session.get('lastAppliedReceivedItemSequence')
    if type(cursor) is not int or cursor not in (-1, 0):
        raise ValueError('Unexpected bridge receipt cursor')
    completed = unique(save.get('completedChecks'), 'saved checks')
    if completed != unique(outbound.get('completedChecks'), 'outbound checks'):
        raise ValueError('Save/outbound not settled; preserve this snapshot and capture later')
    if not completed.issubset(set(packet['easyRoots'])):
        raise ValueError('Unexpected camp, child, unknown or mission check')
    location_ids = {packet['roots'][key]['locationId'] for key in completed}
    for doc in (save, outbound):
        if not unique(doc.get('completedLocations'), 'native locations', int).issubset(location_ids):
            raise ValueError('Unexpected native location')
    bridge_checks = unique(session.get('completedChecks'), 'bridge checks')
    bridge_locations = unique(session.get('completedLocations'), 'bridge locations', int)
    if not bridge_checks.issubset(completed) or not bridge_locations.issubset(location_ids):
        raise ValueError('Bridge contains unexpected checks or locations')
    for key in ('receivedVictoryMedals', 'receivedPromotions', 'receivedUpgrades'):
        if save.get(key) != [] or session.get(key, []) != []:
            raise ValueError('Unexpected medal, promotion or upgrade')
    for doc in (save, session):
        if doc.get('promotionMode') != 'shuffled_optional' or doc.get('upgradeMode') != 'free-v3':
            raise ValueError('Promotion or upgrade policy changed')
    if save.get('localFallbackConsumedCount') != 0:
        raise ValueError('Local fallback reward consumed')
    permissions = {key: save.get(key) for key in ('unlockedUnits', 'unlockedBuildings', 'unlockedGroupIds',
                   'unlockedGenerals', 'startingGenerals', 'promotionMode', 'upgradeMode')}
    return {'completedChecks': sorted(completed), 'expectedLocationIds': sorted(location_ids),
        'sessionChecks': sorted(bridge_checks), 'sessionLocations': sorted(bridge_locations),
        'bridgeReceiptCursor': cursor,
        'permissions': permissions}


def capture(packet_path, phase, out):
    packet = read(packet_path)
    if phase not in PHASES:
        raise ValueError('Unknown checkpoint phase')
    out = new_output(out)
    profile = Path(packet['futureUserData']).resolve()
    expected_profile = Path(packet['futureCase']).resolve()/'player-case/Profile/UserData'
    if profile != expected_profile or not profile.is_relative_to((REPO/'build/archipelago').resolve()):
        raise ValueError('Unexpected private profile path')
    if out.is_relative_to(profile) or profile.is_relative_to(out):
        raise ValueError('Evidence output cannot contain or be inside the player profile')
    if any((profile/'Archipelago').glob('*.flag')):
        raise ValueError('Debug/smoke flags are forbidden for a natural kill check')
    raw = {}
    for key, name in FILES.items():
        with (profile/name).open('rb') as stream:
            raw[key] = stream.read(LIMIT+1)
        if len(raw[key]) > LIMIT:
            raise ValueError('Record exceeds bounded capture size: '+name)
    # New evidence only: never open the profile for writing or repair a live record.
    out.mkdir(parents=True, exist_ok=False)
    for key, value in raw.items():
        (out/(key+'.json')).write_bytes(value)
    documents = {key: read(out/(key+'.json')) for key in raw}
    summary = inspect_state(packet, documents, hashlib.sha256(raw['slot']).hexdigest())
    log = Path(packet['futureCase'])/'runtime/Game/DebugLogFile.txt'
    with log.open('rb') as stream:
        trace = stream.read(LIMIT+1)
    if len(trace) > LIMIT:
        raise ValueError('Native log exceeds bounded capture size')
    (out/'native-log.txt').write_bytes(trace)
    log_text = trace.decode('utf-8', errors='replace')
    kill_keys = [key for key in summary['completedChecks']
                 if f'Runtime check complete: {key} source=spawned-kill' in log_text]
    if kill_keys != summary['completedChecks']:
        raise ValueError('Completed check lacks the native registered-root kill trace')
    write_new(out/'snapshot.json', {'schemaVersion': 1, 'phase': phase, 'caseId': packet['caseId'],
        'packetSha256': sha(packet_path), 'files': {key: sha(out/(key+'.json')) for key in raw},
        'traceSha256': sha(out/'native-log.txt'), 'killLogRootKeys': kill_keys,
        'summary': summary, 'gameplayAccepted': False, 'serverAcknowledged': False})
    return summary


def compare(packet_path, directories):
    packet = read(packet_path)
    if len(directories) != len(PHASES):
        raise ValueError('All four checkpoint directories are required')
    values = []
    for phase, folder in zip(PHASES, directories):
        stamp = read(folder/'snapshot.json')
        if (stamp.get('phase') != phase or stamp.get('caseId') != packet['caseId']
                or stamp.get('packetSha256') != sha(packet_path)):
            raise ValueError('Checkpoint identity/order differs')
        for key, digest in stamp['files'].items():
            if key not in FILES or sha(folder/(key+'.json')) != digest:
                raise ValueError('Checkpoint bytes changed')
        if set(stamp['files']) != set(FILES):
            raise ValueError('Incomplete checkpoint files')
        documents = {key: read(folder/(key+'.json')) for key in FILES}
        summary = inspect_state(packet, documents, sha(folder/'slot.json'))
        if sha(folder/'native-log.txt') != stamp.get('traceSha256'):
            raise ValueError('Native kill trace bytes changed')
        trace = (folder/'native-log.txt').read_text(errors='replace')
        if any(f'Runtime check complete: {key} source=spawned-kill' not in trace
               for key in summary['completedChecks']):
            raise ValueError('Native kill trace is missing')
        values.append(summary)
    before, killed, reloaded, replayed = values
    if before['completedChecks'] or before['sessionChecks'] or before['sessionLocations']:
        raise ValueError('Baseline is not empty')
    if not killed['completedChecks']:
        raise ValueError('No natural kill candidate was recorded')
    if any(v['completedChecks'] != killed['completedChecks'] for v in (reloaded, replayed)):
        raise ValueError('Progress changed or disappeared across reload/replay')
    if any(v['permissions'] != before['permissions'] for v in values):
        raise ValueError('Reload/replay changed permissions')
    if replayed['sessionChecks'] != killed['completedChecks'] or replayed['sessionLocations'] != killed['expectedLocationIds']:
        raise ValueError('File bridge did not map exactly the completed root IDs')
    # Program.cs preserves this session placeholder rather than importing the
    # native cursor. The save/outbound cursor above is the receipt authority.
    if replayed['bridgeReceiptCursor'] != before['bridgeReceiptCursor']:
        raise ValueError('File bridge receipt metadata changed across replay')
    return {'schemaVersion': 1, 'fileProgressConsistent': True, 'completedRootKeys': killed['completedChecks'],
        'mappedLocationIds': replayed['sessionLocations'], 'gameplayAccepted': False,
        'serverAcknowledged': False, 'needsObservation': ['natural local-player kills, not injected completions',
            'camp assistance and return', 'actual game save loaded; dead roots absent and surviving stats unchanged'],
        'note': 'File equality alone does not prove a natural kill, a game reload or server receipt.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action')
    prep = sub.add_parser('prepare')
    for name in ('package', 'candidate', 'rendering', 'out'):
        prep.add_argument('--'+name, required=True, type=Path)
    cap = sub.add_parser('capture')
    cap.add_argument('--packet', required=True, type=Path)
    cap.add_argument('--phase', required=True, choices=PHASES)
    cap.add_argument('--out', required=True, type=Path)
    cmp = sub.add_parser('compare')
    cmp.add_argument('--packet', required=True, type=Path)
    cmp.add_argument('--snapshots', nargs=4, required=True, type=Path)
    args = parser.parse_args()
    if args.action == 'prepare':
        result = prepare(args.package.resolve(), args.candidate.resolve(), args.rendering.resolve(), args.out)
    elif args.action == 'capture':
        result = capture(args.packet, args.phase, args.out)
    elif args.action == 'compare':
        result = compare(args.packet, args.snapshots)
    else:
        result = {'readOnlyDefault': True, 'launchCapability': False, 'message': 'Explicit prepare/capture/compare required.'}
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError) as error:
        raise SystemExit(str(error))
