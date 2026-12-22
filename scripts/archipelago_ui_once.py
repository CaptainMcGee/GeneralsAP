"""Inspect/prepare the exact synthetic menu case; launch only through current admission."""
import argparse
import json
from pathlib import Path
import sys
import uuid

from archipelago_tank_once import NATIVE_POLICY, load_module, foreground_game, perform_once
from archipelago_integration_snapshot import sha
from archipelago_prepare_connection_acceptance import plain
from archipelago_verify_offline_path import write_new

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / 'build/archipelago/ap-synthetic-activation-20261030-a/acceptance-runtime/acceptance-manifest.json'


def read(path):
    def unique(pairs):
        out = {}
        for key, value in pairs:
            if key in out:
                raise ValueError('Duplicate JSON field: ' + key)
            out[key] = value
        return out
    return json.loads(Path(path).read_text(encoding='utf-8'), object_pairs_hook=unique)


def policy_module():
    return load_module(NATIVE_POLICY, '_tank_once_native_policy')


def make_plan(output):
    output = plain(output, ROOT / 'build/archipelago')
    if output.exists() or output.parent != ROOT / 'build/archipelago' or not output.name.startswith('ap-synthetic-ui-case-'):
        raise ValueError('Use a NEW direct build/archipelago/ap-synthetic-ui-case-* directory')
    p = policy_module()
    runtime = MANIFEST.parent
    game = runtime / 'Game'
    helpers = (NATIVE_POLICY, Path(__file__), ROOT / 'scripts/archipelago_tank_once.py',
               NATIVE_POLICY.with_name('combat_lab_console_worker.py'))
    plan = dict(schemaVersion=1, kind='generalsap_synthetic_ui_one_shot_plan',
        caseId='synthetic-menu-' + uuid.uuid4().hex, launchAuthorized=False,
        syntheticOnly=True, missionAllowed=False, networkAllowed=False,
        hiddenLaunchAllowed=False, audioMode='disabled-v1', maxLaunches=1, timeoutSeconds=300,
        executable=str(game / 'generalszh.exe'), workingDirectory=str(game),
        arguments=['-win','-quickstart','-noaudio','-xres','1280','-yres','720',
                   '-userDataDir',str(game / 'UserData') + '\\'],
        runtimeManifest=str(MANIFEST), runtimeManifestSha256=p.UI_MANIFEST_HASH,
        runnerPath=str(Path(__file__).resolve()), consoleHelperModule=str(helpers[-1].resolve()),
        helperHashes={str(h.resolve()):sha(h) for h in helpers})
    verify_package(plan, include_archives=False)
    output.mkdir(exist_ok=False)
    write_new(output / 'launch-plan.json', plan)
    return output / 'launch-plan.json'


def verify_package(plan, include_archives=False):
    p = policy_module()
    if not isinstance(plan, dict) or Path(plan['runtimeManifest']).resolve() != MANIFEST.resolve():
        raise ValueError('Only the reviewed synthetic package is supported')
    if sha(MANIFEST) != p.UI_MANIFEST_HASH:
        raise ValueError('Synthetic manifest changed')
    manifest = read(MANIFEST)
    # Use the actual admission scope checks without creating or admitting a permit.
    # No authority file is read or written by offline inspection.
    if manifest['bridgeHashes'] != p.UI_BRIDGE_HASHES:
        raise ValueError('Unexpected bridge entry package')
    runtime = MANIFEST.parent
    listed = manifest['files']
    actual = set()
    deferred = []
    for path in runtime.rglob('*'):
        plain(path, ROOT)
        if path.is_file():
            if path.stat().st_nlink != 1:
                raise ValueError('Hardlinked runtime file: ' + str(path))
            actual.add(path.relative_to(runtime).as_posix())
    if actual != set(listed) | {'acceptance-manifest.json'}:
        raise ValueError('Unexpected or missing runtime files; do not reuse an attempted profile')
    for name, expected in listed.items():
        path = plain(runtime / name, runtime)
        if path.suffix.lower() == '.big' and not include_archives:
            deferred.append(name)
        elif sha(path) != expected:
            raise ValueError('Runtime bytes changed: ' + name)
    lock = runtime.parent / 'source-lock.json'
    if sha(lock) != manifest['sourceLockSha256']:
        raise ValueError('Source-lock receipt changed')
    for name, expected in read(lock).items():
        if sha(plain(Path(name), ROOT)) != expected:
            raise ValueError('Packaged source changed: ' + name)
    if sha(Path(plan['executable'])) != p.UI_NATIVE_HASH:
        raise ValueError('Wrong synthetic native build')
    helpers = {str(h.resolve()) for h in (NATIVE_POLICY, Path(__file__),
        ROOT/'scripts/archipelago_tank_once.py', NATIVE_POLICY.with_name('combat_lab_console_worker.py'))}
    if set(plan['helperHashes']) != helpers or any(sha(Path(h)) != v for h,v in plan['helperHashes'].items()):
        raise ValueError('Reviewed launcher/helper bytes changed')
    return deferred


def preflight(path, include_archives=False):
    path = plain(path, ROOT / 'build/archipelago')
    if (path.name != 'launch-plan.json' or path.parent.parent != ROOT / 'build/archipelago'
            or not path.parent.name.startswith('ap-synthetic-ui-case-')):
        raise ValueError('Unexpected one-shot case location')
    if {f.name for f in path.parent.iterdir()} != {'launch-plan.json'}:
        raise ValueError('Case attempted or contains unexpected files; no automatic retry')
    plan = read(path)
    if (type(plan.get('schemaVersion')) is not int or plan['schemaVersion'] != 1
            or plan.get('launchAuthorized') is not False):
        raise ValueError('Expected unapproved version-1 offline plan')
    # Validate the same scope independently from the external grant with a local
    # transient record. It is never persisted, reserved, consumed or returned.
    p = policy_module()
    now = p.time.time()
    scope = dict(purpose=p.UI_PURPOSE, launcher=p.UI_LAUNCHER, foreground=True, muted=True,
        state='authorized', maxLaunches=1, project=p.PROJECT, case=plan.get('caseId'),
        authorizationRef='Matthew: offline scope fixture only; NOT authorization',
        notBefore=now-1, expiresAt=now+1, inputs=str(path), inputsSha256=sha(path),
        executable=plan.get('executable'), executableSha256=p.UI_NATIVE_HASH)
    if not p.ui_scope_matches(scope, plan, path.resolve()):
        raise ValueError('Synthetic case scope differs from reviewed package')
    deferred = verify_package(plan, include_archives)
    return plan, deferred


def execute(path):
    path = path.resolve()
    p = policy_module()
    # Admission precedes any reservation, Win32 helper initialization or process.
    p.enforce_background_only_policy(path)
    plan, deferred = preflight(path, include_archives=True)
    if deferred:
        raise ValueError('Incomplete archive verification')
    permit = p.NativeCasePermit(plan['caseId'], plan['executable'], path)
    permit.require_args(['--plan', str(path), '--launch'])
    return perform_once(path, plan, permit, foreground_game)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--prepare', type=Path)
    modes.add_argument('--plan', type=Path)
    parser.add_argument('--launch', action='store_true')
    parser.add_argument('--verify-archives', action='store_true')
    args = parser.parse_args(argv)
    if args.prepare:
        if args.launch or args.verify_archives:
            parser.error('Preparation never launches or reads retail archives')
        print(make_plan(args.prepare))
    elif args.launch:
        if args.verify_archives:
            parser.error('Launch always verifies all package bytes')
        result = execute(args.plan)
        print(json.dumps(result, sort_keys=True))
        return 0 if result['status']=='exited' and result['exitCode']==0 else 1
    else:
        plan, deferred = preflight(args.plan, args.verify_archives)
        print(json.dumps(dict(caseId=plan['caseId'], launchAuthorized=False,
            deferredArchiveHashes=deferred, admissionQualified=policy_module().UI_ADMISSION_QUALIFIED)))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, RuntimeError, OSError, KeyError, TypeError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(2)
