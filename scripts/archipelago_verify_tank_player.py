"""Verify a prepared private player case without activating any native launch."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys

from archipelago_build_foundry import read, REPO
from archipelago_integration_snapshot import sha
from archipelago_tank_once import preflight, profile_check
from archipelago_verify_offline_path import write_new


def verify(run_dir, out):
    if out.exists() or not out.resolve().is_relative_to((REPO / 'build/archipelago').resolve()):
        raise ValueError('Use a NEW offline player verification report')
    case = run_dir / 'player-case'
    plan = preflight(case / 'launch-plan.json')
    manifest = read(case / 'case-manifest.json')
    runtime = Path(plan['runtime'])
    original = case / 'Profile/UserData/Archipelago'
    replay = run_dir / (out.stem + '-replay-profile')
    shutil.copytree(original, replay)
    stable = {name: (replay / name).read_bytes() for name in (
        'LocalBridgeSession.json', 'Bridge-Inbound.json', 'Seed-Slot-Data.json')}
    command = [str(runtime / 'Bridge/GeneralsAPBridge.exe'), '--once', '--archipelago-dir', str(replay.resolve()),
               '--slot-data', str((runtime / 'Inputs/Seed-Slot-Data.fixture.json').resolve())]
    result = subprocess.run(command, capture_output=True, text=True, timeout=20,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    write_new(run_dir / (out.stem + '-replay-receipt.json'), {'command': command, 'exitCode': result.returncode,
        'stdout': result.stdout[-8192:], 'stderr': result.stderr[-8192:]})
    if result.returncode or any((replay / name).read_bytes() != value for name, value in stable.items()):
        raise ValueError('Replay changed a prepared receipt, inbound, slot or failed')
    profile_check(replay, read(runtime / 'Inputs/LocalBridgeSession.fixture.json'),
                  read(runtime / 'Inputs/Seed-Slot-Data.fixture.json'))
    preflight(case / 'launch-plan.json')  # Original profile must remain byte-identical and unused.
    before = read(run_dir / 'snapshot-worker/before.json')['files']
    allowed = {str((REPO / 'Docs/Archipelago/Planning' / name).resolve()) for name in (
        'Easy-Camp-Integration-Check.md', 'Foundry-Offline-Integration.md')}
    if plan.get('audioMode') == 'disabled-v1':
        allowed.update(str((REPO / 'scripts' / name).resolve()) for name in (
            'archipelago_stage_tank_runtime.py', 'archipelago_tank_once.py',
            'archipelago_prepare_tank_player.py', 'archipelago_verify_tank_player.py'))
    changed = [p for p, digest in before.items()
               if (sha(Path(p)) if Path(p).is_file() else None) != digest]
    unexpected = sorted(set(changed) - allowed)
    workers = {}
    names = ('snapshot-worker', 'player-unit-tests-b', 'profile-prepare-worker', 'default-check-worker',
                 'blocked-launch-worker', 'wrapper-parse-worker', 'native-profile-worker',
                 'runtime-regression', 'tank-regression')
    if plan.get('audioMode') == 'disabled-v1':
        names = ('snapshot-worker', 'focused-tests', 'profile-prepare-worker', 'default-check-worker',
                 'blocked-launch-worker', 'wrapper-parse-worker', 'native-profile-worker')
    for name in names:
        job = read(run_dir / name / 'result.json')
        expected = 2 if name == 'blocked-launch-worker' else 0
        if (job['status'] != 'completed' or job['native_exit_code'] != expected or job['gui_launches']
                or job['timed_out'] or job['forced_termination'] or not job['owners_closed'] or not job['job_active_zero']):
            raise ValueError('Unclean verification worker: ' + name)
        workers[name] = job
    if 'Background-only policy' not in (run_dir / 'blocked-launch-worker/stderr.log').read_text():
        raise ValueError('Launch refusal did not come from the current native policy')
    old_case_changes = []
    if plan.get('audioMode') == 'disabled-v1':
        old_case = REPO / 'build/archipelago/tank-player-prep-20261024-a/player-case'
        for name, digest in read(old_case / 'case-manifest.json')['files'].items():
            if sha(old_case / name) != digest:
                old_case_changes.append(name)
    report = {'schemaVersion': 1, 'kind': 'generalsap_tank_player_offline_verification',
        'privateCase': str(case.resolve()), 'privateProfile': str(original.resolve()),
        'preparedFilesChecked': len(manifest['files']), 'sourceLocksChecked': len(manifest['sourceLocks']),
        'protectedPathsChecked': len(before), 'intendedChanges': sorted(set(changed) & allowed),
        'unexpectedChanges': unexpected, 'profileReplayStable': True, 'originalProfileUnchanged': True,
        'runtimeOriginalFilesUnchanged': True, 'previousPlayerCaseChanges': old_case_changes,
        'privateAudioMode': plan.get('audioMode'), 'launchRefusalVerified': True,
        'defaultCheckReadOnly': True, 'powerShellWrapperParsedNotExecuted': True,
        'oneShotBehaviorTestedWithMocks': True, 'nativeForegroundAPIsExecuted': False,
        'launchAuthorizationCreated': False, 'launchReservationCreated': False,
        'gameLaunched': False, 'browserLaunched': False, 'serverConnected': False,
        'smokeFlagsCreated': False, 'oldOptionsCopied': False, 'playtestInstallationChanged': False,
        'existingSettingsChanged': False, 'combatSettingsChanged': False, 'authoredDataChanged': False, 'resultsChanged': False,
        'liveAcceptance': False, 'productionReady': False, 'workers': workers,
        'verifierSha256': sha(Path(__file__)), 'passed': not unexpected and not old_case_changes}
    write_new(out, report)
    print({key: report[key] for key in ('passed', 'preparedFilesChecked', 'sourceLocksChecked',
                                     'protectedPathsChecked', 'unexpectedChanges')})
    return report['passed']


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    sys.exit(0 if verify(args.run_dir, args.out) else 1)
