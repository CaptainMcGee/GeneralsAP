"""Inspect private Tank runtime bytes, dependencies and preservation. No loading DLLs."""
import argparse
import os
from pathlib import Path
import re
import struct
import sys

from archipelago_build_foundry import read, REPO
from archipelago_integration_snapshot import sha
from archipelago_stage_tank_runtime import verify_layout, launch_review
from archipelago_verify_offline_path import write_new
from archipelago_verify_tank_setup import inspect_packet
from archipelago_stage_tank_runtime import plain_path, safe_member
from wnd_workbench import parse_big_index


def pe_machine(path):
    with path.open('rb') as stream:
        header = stream.read(64)
        if len(header) != 64 or header[:2] != b'MZ':
            raise ValueError('Not a PE image: ' + str(path))
        offset = struct.unpack_from('<I', header, 60)[0]
        if offset < 64 or offset + 6 > path.stat().st_size:
            raise ValueError('Invalid PE header offset')
        stream.seek(offset)
        header = stream.read(6)
        if header[:4] != b'PE\0\0':
            raise ValueError('Invalid PE signature')
        return struct.unpack_from('<H', header, 4)[0]


def dependency_names(text):
    names = re.findall(r'^\s+([A-Za-z0-9_.-]+\.dll)\s*$', text, re.M | re.I)
    if not names or len(names) != len(set(name.lower() for name in names)):
        raise ValueError('Missing or duplicate dumpbin dependency names')
    return names


def dependency_review(runtime, worker):
    receipt = read(worker / 'result.json')
    candidate = runtime / 'Game/generalszh.exe'
    if (receipt['status'] != 'completed' or receipt['native_exit_code'] != 0
            or receipt['command'][1].upper() != '/DEPENDENTS'
            or sha(Path(receipt['command'][2])) != sha(candidate)):
        raise ValueError('Dependency receipt does not describe the staged candidate')
    imports = dependency_names((worker / 'stdout.log').read_text())
    game = runtime / 'Game'
    local = {p.name.lower(): p for p in game.glob('*.dll')}
    system = Path(os.environ['WINDIR']) / 'SysWOW64'
    result = []
    for name in imports:
        if name.lower().startswith('api-ms-'):
            result.append({'name': name, 'kind': 'Windows API-set contract', 'loaderResolutionVerified': False})
            continue
        path = local.get(name.lower(), system / name)
        if not path.is_file() or pe_machine(path) != 0x14c:
            raise ValueError('Missing or non-x86 dependency: ' + str(path))
        result.append({'name': name, 'kind': 'local' if name.lower() in local else 'Windows x86',
                       'path': str(path), 'sha256': sha(path), 'machine': 'x86', 'loaded': False})
    d3d = system / 'd3d8.dll'
    return {'candidateMachine': pe_machine(candidate), 'imports': result,
            'dumpbinSha256': sha(Path(receipt['command'][0])),
            'dynamicDirect3D': {'path': str(d3d), 'exists': d3d.is_file(),
                'machine': pe_machine(d3d) if d3d.is_file() else None,
                'sha256': sha(d3d) if d3d.is_file() else None,
                'deviceCreationTested': False},
            'dllsLoaded': False, 'driverAudioOrGraphicsInitialized': False}


def registry_review():
    import winreg
    entries = []
    for label, hive in (('HKCU', winreg.HKEY_CURRENT_USER), ('HKLM', winreg.HKEY_LOCAL_MACHINE)):
        for game in ('Generals', 'Command and Conquer Generals Zero Hour'):
            key = 'SOFTWARE\\Electronic Arts\\EA Games\\' + game
            values = {}
            try:
                with winreg.OpenKey(hive, key, 0, winreg.KEY_READ | winreg.KEY_WOW64_32KEY) as handle:
                    for name in ('InstallPath', 'Language'):
                        try:
                            values[name] = winreg.QueryValueEx(handle, name)[0]
                        except FileNotFoundError:
                            pass
            except FileNotFoundError:
                pass
            entries.append({'hive': label, 'key': key, 'view': 32, 'values': values})
    return {'readOnly': True, 'entries': entries, 'registryChanged': False,
            'externalArchiveReadsNotSandboxed': True}


def external_archive_review(runtime, registry):
    candidates = [e['values'].get('InstallPath') for e in registry['entries']
                  if e['key'].endswith('\\Generals')]
    path = next((p for p in candidates if p), None)
    if not path:
        return {'installedBasePathFound': False, 'allFilesMatchStagedArchives': False,
                'allEffectiveMembersCovered': False, 'files': []}
    folder = Path(path)
    if not folder.is_absolute() or str(folder).startswith('\\\\') or not folder.is_dir():
        raise ValueError('Installed base-game fallback is not an available local directory')
    local_files = list((runtime / 'Game').rglob('*.big'))
    local = {sha(p): p.relative_to(runtime).as_posix() for p in local_files}
    local_members = None
    files = list(folder.rglob('*.big'))
    if not files or len(files) > 64:
        raise ValueError('Unexpected installed base archive count')
    rows = []
    for p in sorted(files):
        plain_path(p, folder)
        digest = sha(p)
        uncovered = []
        shadowed = []
        if digest not in local:
            if local_members is None:
                local_members = {safe_member(name) for archive in local_files for name, _, _ in parse_big_index(archive)}
            members = {safe_member(name) for name, _, _ in parse_big_index(p)}
            uncovered = sorted(members - local_members)
            shadowed = sorted(members & local_members)
        rows.append({'path': str(p), 'sha256': digest, 'matchingStagedArchive': local.get(digest),
                     'unshadowedMembers': uncovered, 'membersShadowedByLocalArchives': shadowed})
    return {'installedBasePathFound': True, 'path': str(folder), 'readOnly': True,
            'allFilesMatchStagedArchives': all(p['matchingStagedArchive'] is not None for p in rows),
            'allEffectiveMembersCovered': all(not p['unshadowedMembers'] for p in rows),
            'precedence': 'native loads local archives first, installed base second, overwrite=false',
            'files': rows, 'registryRedirected': False, 'nativeReadsObserved': False}


def verify_launch(runtime, packet):
    actual = read(runtime / 'launch-review.json')
    if actual != launch_review(runtime, packet):
        raise ValueError('Launch review differs from the bounded inactive setup')
    if sha(runtime / 'Game/generalszh.exe') != inspect_packet(packet)['candidateSha256']:
        raise ValueError('Runtime candidate changed')
    return actual


def audit(run_dir, packet, out):
    if out.exists() or not out.resolve().is_relative_to((REPO / 'build/archipelago').resolve()):
        raise ValueError('Use a new private audit report')
    runtime = run_dir / 'runtime'
    manifest = read(runtime / 'runtime-manifest.json')
    verify_layout(runtime, manifest)
    planned = verify_launch(runtime, packet)
    inputs = read(runtime / 'protected-inputs.json')
    changed_inputs = [p for p, digest in inputs.items() if sha(Path(p)) != digest]
    before = read(run_dir / 'snapshot-worker/before.json')['files']
    allowed = {str((REPO / 'Docs/Archipelago/Planning' / p).resolve()) for p in (
        'Easy-Camp-Integration-Check.md', 'Foundry-Offline-Integration.md')}
    changed = [p for p, digest in before.items()
               if (sha(Path(p)) if Path(p).is_file() else None) != digest]
    unexpected = sorted(set(changed) - allowed)
    dependencies = dependency_review(runtime, run_dir / 'dependencies-worker')
    if dependencies['candidateMachine'] != 0x14c:
        raise ValueError('Wrong native game architecture')
    workers = {}
    for name in ('snapshot-worker', 'dependencies-worker', 'stage-unit-tests-e', 'stage-worker-b',
                 'packet-regression', 'easy-regression', 'native-reader-worker'):
        receipt = read(run_dir / name / 'result.json')
        if (receipt['status'] != 'completed' or receipt['native_exit_code'] != 0
                or receipt['forced_termination'] or receipt['timed_out'] or receipt['gui_launches']
                or not receipt['owners_closed'] or not receipt['job_active_zero']):
            raise ValueError('Unclean console worker: ' + name)
        workers[name] = receipt
    registry = registry_review()
    external = external_archive_review(runtime, registry)
    report = {'schemaVersion': 1, 'kind': 'generalsap_tank_runtime_offline_audit',
        'runtime': str(runtime.resolve()), 'filesVerified': len(manifest['files']),
        'copiedBytes': manifest['copiedBytes'], 'archiveCount': manifest['archiveCount'],
        'sourceFilesVerified': len(inputs), 'changedInputs': changed_inputs,
        'protectedPathsChecked': len(before), 'documentationChanges': sorted(set(changed) & allowed),
        'unexpectedChanges': unexpected, 'dependencies': dependencies, 'registryReview': registry,
        'installedBaseArchiveReview': external,
        'launchReview': planned, 'workers': workers, 'gameLaunched': False, 'browserLaunched': False,
        'profileActivated': False, 'playtestInstallationChanged': False, 'settingsChanged': False,
        'authoredDataChanged': False, 'resultsChanged': False, 'runtimeReady': False,
        'launchAuthorized': False, 'liveAcceptance': False, 'redistributable': False,
        'auditHelperSha256': sha(Path(__file__)),
        'passed': not any((unexpected, changed_inputs)) and external['allEffectiveMembersCovered']}
    write_new(out, report)
    print({k: report[k] for k in ('passed', 'filesVerified', 'sourceFilesVerified', 'protectedPathsChecked', 'unexpectedChanges')})
    return report['passed']


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('run-dir', 'packet', 'out'):
        parser.add_argument('--' + name, required=True, type=Path)
    args = parser.parse_args()
    sys.exit(0 if audit(args.run_dir, args.packet, args.out) else 1)
