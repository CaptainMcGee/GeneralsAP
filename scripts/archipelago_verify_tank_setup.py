"""Verify an inert Tank setup with the real file bridge. Never run the game."""
import argparse
from copy import deepcopy
from pathlib import Path
import shutil
import subprocess

from archipelago_build_foundry import read, REPO
from archipelago_integration_snapshot import sha
from archipelago_prepare_easy_check import read_receipt
from archipelago_verify_offline_path import write_new


def inspect_packet(package):
    manifest = read(package / 'package.json')
    if (manifest.get('kind') != 'generalsap_inert_tank_camp_check' or manifest.get('runtimeReady') is not False
            or manifest.get('launchAuthorized') is not False or manifest.get('launched') is not False):
        raise ValueError('Expected an inert unlaunched Tank packet')
    for name, expected in manifest['files'].items():
        path = (package / name).resolve()
        if not path.is_relative_to(package.resolve()) or sha(path) != expected:
            raise ValueError('Packet file changed or escaped: ' + name)
    actual_files = {str(p.relative_to(package)).replace('\\', '/') for p in package.rglob('*') if p.is_file()}
    if actual_files != set(manifest['files']) | {'package.json'}:
        raise ValueError('Packet has unlisted or missing files')
    forbidden = {'runtime-smoke-complete.json', 'combatlab.ini', 'unlockablechecksdemo.ini', 'options.ini'}
    if (package / 'Game/UserData').exists() or any(p.suffix.lower() == '.flag' or p.name.lower() in forbidden for p in package.rglob('*') if p.is_file()):
        raise ValueError('Packet contains active userdata, smoke flags, lab/demo config or mutable player settings')
    if sha(package / 'Game/Data/INI/ChallengeMode/ChallengeMode.ini') != read(package / 'Inspection/mission-source.json')['challengeModeSha256']:
        raise ValueError('Challenge setup differs from retail source')
    return manifest


def candidate_flag_review(package):
    protected = read(package / 'Inspection/protected-inputs.json')
    paths = [Path(p) for p in protected if Path(p).name == 'candidate-1.json']
    if len(paths) != 1 or sha(paths[0]) != protected[str(paths[0])]:
        raise ValueError('Candidate receipt missing or changed')
    receipt = read_receipt(paths[0])
    if sha(package / 'Game/generalszh.exe') != receipt['sha256']:
        raise ValueError('Packet does not contain this candidate')
    commands = read(paths[0].parent / 'compile_commands.json')
    entries = [e for e in commands if str(e['file']).replace('\\', '/').endswith('/Common/CommandLine.cpp')
               and r'CMAKE_INTDIR=\"Release\"' in e['command']]
    if len(entries) != 1 or not any(flag in entries[0]['command'] for flag in ('-DRTS_DEBUG', '/DRTS_DEBUG', '-D_ALLOW_DEBUG_CHEATS_IN_RELEASE', '/D_ALLOW_DEBUG_CHEATS_IN_RELEASE')):
        raise ValueError('Candidate does not establish the guarded Challenge flag in Release')
    return {'releaseCommandLineGuardEnabled': True, 'candidateSha256': receipt['sha256'],
            'compileCommandsSha256': sha(paths[0].parent / 'compile_commands.json'),
            'launchAuthorized': False, 'gameExecuted': False}


def verify(package, out):
    if (out.exists() or not out.resolve().is_relative_to((REPO / 'build/archipelago').resolve())
            or not package.resolve().is_relative_to((REPO / 'build/archipelago').resolve())):
        raise ValueError('Use an existing integration packet and a NEW isolated verification directory')
    manifest = inspect_packet(package)
    flag_review = candidate_flag_review(package)
    inputs = {str((package / name).resolve()): digest for name, digest in manifest['files'].items()}
    slot_file = package / 'Inputs/Seed-Slot-Data.fixture.json'
    slot = read(slot_file)
    fixture = read(package / 'Inputs/LocalBridgeSession.fixture.json')
    expected_items = [{'sequence': 0, 'kind': 'unlock_group', 'groupId': 'Shared_RocketInfantry'}]
    if fixture['receivedItems'] != expected_items or fixture['completedChecks'] or fixture['completedLocations']:
        raise ValueError('Test fixture grants extra progress or items')
    if fixture['sessionOptions'] != {'startingCashBonus': 0, 'productionMultiplier': 1.0, 'disableZoomLimit': False, 'starterGenerals': [0, 3, 6]}:
        raise ValueError('Test fixture changes money, production, zoom or starter settings')
    out.mkdir(parents=True, exist_ok=False)
    profile = out / 'PositiveProfile'
    profile.mkdir()
    shutil.copyfile(package / 'Inputs/LocalBridgeSession.fixture.json', profile / 'LocalBridgeSession.json')
    exe = (package / 'Bridge/GeneralsAPBridge.exe').resolve()

    def bridge(folder, data, expected_ok):
        command = [str(exe), '--once', '--archipelago-dir', str(folder.resolve()), '--slot-data', str(data.resolve())]
        result = subprocess.run(command, capture_output=True, text=True, timeout=20,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if (result.returncode == 0) != expected_ok:
            raise ValueError('Bridge setup expectation failed: ' + (result.stdout + result.stderr)[-3000:])
        return {'arguments': command[1:], 'exitCode': result.returncode,
                'stdout': result.stdout[-3000:], 'stderr': result.stderr[-3000:]}

    receipts = [bridge(profile, slot_file, True)]
    session = read(profile / 'LocalBridgeSession.json')
    inbound = read(profile / 'Bridge-Inbound.json')
    if (session['receivedItems'] != expected_items or inbound['receivedItems'] != expected_items
            or session['completedChecks'] or session['completedLocations']
            or inbound['startingGenerals'] != [0, 3, 6]
            or inbound['sessionOptions'] != fixture['sessionOptions']):
        raise ValueError('Bridge altered test grants, progress or settings')
    if any(inbound[key] != slot[key] for key in ('seedId', 'slotName', 'sessionNonce')):
        raise ValueError('Bridge session binding differs')
    receipts.append(bridge(profile, slot_file, True))
    if read(profile / 'LocalBridgeSession.json') != session:
        raise ValueError('Prepared item receipt changed on replay')
    negative = out / 'WrongSessionProfile'
    shutil.copytree(profile, negative)
    outbound = {'stateVersion': 1, 'seedId': 'WRONG-SEED', 'slotName': slot['slotName'],
                'completedChecks': [slot['maps']['tank']['clusters'][0]['units'][0]['runtimeKey']], 'completedLocations': []}
    write_new(negative / 'Bridge-Outbound.json', outbound)
    saved = (negative / 'LocalBridgeSession.json').read_bytes()
    receipts.append(bridge(negative, slot_file, False))
    if (negative / 'LocalBridgeSession.json').read_bytes() != saved:
        raise ValueError('Rejected progress changed the saved test session')
    invalid = deepcopy(slot)
    invalid['combatProfileHash'] = 'UNSUPPORTED'
    bad_slot = out / 'unsupported-profile.json'
    write_new(bad_slot, invalid)
    receipts.append(bridge(out / 'RejectedProfile', bad_slot, False))
    if any(sha(Path(p)) != digest for p, digest in inputs.items()):
        raise ValueError('Verification changed packet inputs')
    report = {'schemaVersion': 1, 'kind': 'generalsap_tank_setup_file_verification',
        'packetFilesChecked': len(inputs), 'minimalGrantPreserved': True, 'settingsPreserved': True,
        'initialProgressEmpty': True, 'itemReceiptReplayStable': True, 'wrongSessionRejected': True,
        'unsupportedProfileRejected': True, 'bridgeRuns': receipts, 'packetUnchanged': True,
        'gameLaunched': False, 'browserLaunched': False, 'serverConnected': False,
        'nativeGameplayVerified': False, 'positiveProfileForActivation': False}
    report['candidateFlagReview'] = flag_review
    write_new(out / 'verification.json', report)
    print('Tank session: one Rocket Infantry receipt, unchanged settings, zero progress; replay and negative cases passed. No game/server.')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--package', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    verify(args.package, args.out)
