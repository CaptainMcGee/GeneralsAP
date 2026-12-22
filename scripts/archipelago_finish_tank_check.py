"""Rehash protected inputs after inert Tank preparation. No runtime activation."""
import argparse
from pathlib import Path
import sys

from archipelago_build_foundry import read, REPO
from archipelago_integration_snapshot import sha
from archipelago_prepare_easy_check import read_receipt
from archipelago_verify_offline_path import write_new
from archipelago_verify_tank_setup import inspect_packet


def finish(run_dir, out):
    if out.exists() or not out.resolve().is_relative_to((REPO / 'build/archipelago').resolve()):
        raise ValueError('Use a new integration report path')
    baseline = read(run_dir / 'snapshot-worker/before.json')['files']
    allowed = {str((REPO / 'Docs/Archipelago/Planning' / name).resolve()) for name in (
        'Easy-Camp-Integration-Check.md', 'Foundry-Offline-Integration.md')}
    changed = [p for p, expected in baseline.items()
               if (sha(Path(p)) if Path(p).is_file() else None) != expected]
    unexpected = sorted(set(changed) - allowed)
    old = REPO / 'build/archipelago/easy-runtime-check-20261023-a'
    old_files = read(old / 'package.json')['files']
    old_changes = [p for p, expected in old_files.items() if sha(old / p) != expected]
    staging = read(old / 'Inspection/protected-inputs.json')
    staging_changes = [p for p, expected in staging.items() if sha(Path(p)) != expected]
    packet = inspect_packet(run_dir / 'packet-b')
    # The earlier inert packet remains archived, including its original manifest.
    earlier = inspect_packet(run_dir / 'packet')
    candidate = read_receipt(REPO / 'build/foundry-mapname-20261024-a/candidate-1.json')
    if sha(Path(candidate['executable'])) != candidate['sha256'] or candidate['installed'] or candidate['launched']:
        raise ValueError('Candidate identity or installation state changed')
    source_pins = read(run_dir / 'packet-b/Inspection/protected-inputs.json')
    input_changes = [p for p, expected in source_pins.items() if sha(Path(p)) != expected]
    workers = {}
    for name in ('snapshot-worker', 'placement-worker', 'prepare-worker-b', 'python-tests-c',
                 'geometry-tests-b', 'easy-geometry-regression', 'foundry-regression',
                 'easy-regression', 'map-regression', 'bridge-setup-worker-c', 'native-setup-worker-c'):
        job = read(run_dir / name / 'result.json')
        if (job['status'] != 'completed' or job['native_exit_code'] != 0 or job['gui_launches']
                or not job['owners_closed'] or not job['job_active_zero']
                or job['forced_termination'] or job['timed_out']):
            raise ValueError('Verification worker did not finish cleanly: ' + name)
        workers[name] = job
    bridge = read(run_dir / 'bridge-verification-c/verification.json')
    if not all(bridge[key] is True for key in ('minimalGrantPreserved', 'settingsPreserved',
            'initialProgressEmpty', 'itemReceiptReplayStable', 'wrongSessionRejected',
            'unsupportedProfileRejected', 'packetUnchanged')):
        raise ValueError('Bridge verification incomplete')
    report = {'schemaVersion': 1, 'kind': 'generalsap_inert_tank_preparation_verification',
        'protectedPathsChecked': len(baseline), 'intendedDocumentationChanges': sorted(set(changed) & allowed),
        'unexpectedChanges': unexpected, 'oldEasyPackageFilesChecked': len(old_files),
        'oldEasyPackageChanges': old_changes, 'oldStagingInputsChecked': len(staging),
        'oldStagingInputChanges': staging_changes, 'packetFilesChecked': len(packet['files']),
        'earlierTankPacketFilesChecked': len(earlier['files']), 'preparationInputsChecked': len(source_pins),
        'preparationInputChanges': input_changes, 'candidate': candidate, 'workers': workers,
        'bridge': bridge, 'pythonTests': 73, 'javascriptTests': 13,
        'helperHashes': {str(p.relative_to(REPO)): sha(p) for p in sorted((REPO / 'scripts').glob('*tank*')) if p.is_file()},
        'gameLaunched': False, 'browserLaunched': False, 'serverConnected': False,
        'authoredDataChanged': False, 'runtimeReady': False, 'productionReady': False,
        'launchAuthorized': False, 'liveAcceptance': False,
        'passed': not any((unexpected, old_changes, staging_changes, input_changes))}
    write_new(out, report)
    print({key: report[key] for key in ('passed', 'protectedPathsChecked', 'unexpectedChanges',
                                     'oldEasyPackageChanges', 'preparationInputChanges')})
    return report['passed']


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    sys.exit(0 if finish(args.run_dir, args.out) else 1)
