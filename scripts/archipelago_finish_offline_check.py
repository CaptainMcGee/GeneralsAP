"""Rehash the offline check's protected inputs and collect exact console receipts."""
import argparse
import json
from pathlib import Path
import sys

from archipelago_integration_snapshot import sha
from archipelago_build_foundry import read, REPO
from archipelago_prepare_easy_check import read_receipt


def finish(run_dir, candidate_path, out):
    if out.exists() or not out.resolve().is_relative_to((REPO / 'build/archipelago').resolve()):
        raise ValueError('Use a new integration verification report')
    baseline = read(run_dir / 'snapshot-worker/before.json')['files']
    allowed = {str((REPO / p).resolve()) for p in (
        'GeneralsMD/Code/Main/CMakeLists.txt', 'scripts/build_foundry_candidate.ps1',
        'scripts/archipelago_check_easy_bridge.py',
        'Docs/Archipelago/Planning/Easy-Camp-Integration-Check.md',
        'Docs/Archipelago/Planning/Foundry-Offline-Integration.md')}
    changed = [p for p, expected in baseline.items() if (sha(Path(p)) if Path(p).is_file() else None) != expected]
    unexpected = sorted(set(changed) - allowed)
    old = REPO / 'build/archipelago/easy-runtime-check-20261023-a'
    old_manifest = read(old / 'package.json')
    old_changes = [p for p, expected in old_manifest['files'].items() if sha(old / p) != expected]
    staging = read(old / 'Inspection/protected-inputs.json')
    staging_changes = [p for p, expected in staging.items() if sha(Path(p)) != expected]
    candidate = read_receipt(candidate_path)
    if (sha(Path(candidate['executable'])) != candidate['sha256'] or candidate['installed'] or candidate['launched']):
        raise ValueError('Separate candidate identity changed')
    jobs = {}
    for name in ('candidate-build-worker', 'placement-survey-worker-c', 'ap-export-worker',
                 'bridge-all-roots-worker', 'native-compile-worker', 'native-path-worker-final',
                 'foundry-regressions', 'easy-regressions', 'map-regressions',
                 'placement-python-regressions-final', 'placement-node-tests-b', 'path-unit-tests',
                 'candidate-isolation-tests', 'geometry-regressions'):
        job = read(run_dir / name / 'result.json')
        jobs[name] = {'status': job['status'], 'exitCode': job['native_exit_code'],
                      'guiLaunches': job['gui_launches'], 'ownersClosed': job['owners_closed'],
                      'jobActiveZero': job['job_active_zero']}
        if job['status'] != 'completed' or job['native_exit_code'] != 0 or not job['owners_closed'] or not job['job_active_zero'] or job['gui_launches']:
            raise ValueError('Worker did not complete cleanly: ' + name)
    native_prefixes = tuple(str((REPO / p).resolve()) for p in ('Core', 'GeneralsMD'))
    native_changes = [p for p in changed if p.startswith(native_prefixes) and Path(p).suffix.lower() in ('.cpp', '.c', '.h', '.hpp')]
    result = {'schemaVersion': 1, 'kind': 'generalsap_offline_integration_verification',
        'protectedPathsChecked': len(baseline), 'intendedSourceChanges': sorted(set(changed) & allowed),
        'unexpectedChanges': unexpected, 'compiledRuntimeSourceChangesSinceBaseline': native_changes,
        'oldPackageFilesChecked': len(old_manifest['files']), 'oldPackageChanges': old_changes,
        'oldStagingInputsChecked': len(staging), 'oldStagingInputChanges': staging_changes,
        'candidate': candidate, 'workers': jobs,
        'bridge': read(run_dir / 'data-path/bridge-all-roots/verification.json'),
        'exporter': read(run_dir / 'data-path/export-verification.json'),
        'sourceLocks': {p: sha(REPO / p) for p in (
            'GeneralsMD/Code/GameEngine/Include/GameLogic/APMapNames.h',
            'GeneralsMD/Code/GameEngine/Source/GameLogic/ArchipelagoSlotData.cpp',
            'GeneralsMD/Code/GameEngine/Include/GameLogic/FoundryCombatProfile.h',
            'Data/Archipelago/contracts/foundry_combat_profile.json',
            'GeneralsMD/Code/Main/CMakeLists.txt')},
        'gameLaunched': False, 'browserLaunched': False, 'serverConnected': False,
        'playtestReplaced': False, 'liveAcceptance': False, 'productionReady': False}
    result['passed'] = not any((unexpected, native_changes, old_changes, staging_changes))
    with out.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2, sort_keys=True)
        stream.write('\n')
    print(json.dumps({k: result[k] for k in ('passed', 'protectedPathsChecked', 'unexpectedChanges', 'oldPackageChanges', 'oldStagingInputChanges')}))
    return result['passed']


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', required=True, type=Path)
    parser.add_argument('--candidate', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    sys.exit(0 if finish(args.run_dir, args.candidate, args.out) else 1)
