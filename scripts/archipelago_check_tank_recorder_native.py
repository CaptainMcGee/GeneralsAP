"""Prepare/run one source-only native recorder check; never link or launch a game."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKER = ROOT.parent.parent / '46e5/GeneralsAP/scripts/combat_lab_console_worker.py'
WORKER_HASH = 'cf6e627e35621ad1a778d6c46faab4b11b09fd3ef8550388504dbcd72ac5a74d'
ENGINE = ROOT / 'GeneralsMD/Code/GameEngine'
SOURCES = ('GameLogic/ArchipelagoState.cpp', 'Common/RTS/Player.cpp', 'Common/GameMain.cpp',
           'GameLogic/System/GameLogicDispatch.cpp', 'GameLogic/Object/Object.cpp',
           'GameLogic/ScriptEngine/ScriptActions.cpp',
           'GameClient/GUI/GUICallbacks/Menus/MainMenu.cpp',
           'GameClient/GUI/GUICallbacks/Menus/QuitMenu.cpp')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_new(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2, sort_keys=True)
        stream.write('\n')


def prepare(out):
    if out.exists() or not out.is_relative_to((ROOT / 'build/archipelago').resolve()):
        raise ValueError('Use a fresh isolated output directory inside build/archipelago')
    prior_path = ROOT / 'build/archipelago/ap-promotions-parser-20261026-a/plan.json'
    prior = json.loads(prior_path.read_text())
    compiler = Path(prior['compiler']['path'])
    if sha(compiler) != prior['compiler']['sha256'] or sha(WORKER) != WORKER_HASH:
        raise ValueError('Reviewed compiler or owned worker changed')
    sources = [ENGINE / 'Source' / p for p in SOURCES]
    arguments = [a for a in prior['command'][1:]
                 if a != prior['source'] and not a.startswith(('/Fo', '/Fd'))]
    command = [str(compiler), *arguments, '/Zs', *map(str, sources)]
    if any(a.lower() in ('/link', '-link') for a in command) or '/Zs' not in command:
        raise ValueError('Expected source-only check without linker')
    vc = compiler.parents[3]
    sdk = WORKER.parents[1] / 'build/toolchains/windows-sdk-10.0.22621.1/microsoft.windows.sdk.cpp/c/Include/10.0.22621.0'
    includes = [vc / 'include', vc / 'atlmfc/include', sdk / 'ucrt', sdk / 'shared', sdk / 'um']
    if any(not p.is_dir() for p in includes):
        raise ValueError('Missing compiler include directory')
    pins = {str(p): sha(p) for p in [compiler, WORKER, prior_path, Path(__file__), *sources,
        ENGINE / 'Include/GameLogic/ArchipelagoState.h', ENGINE / 'Include/GameLogic/TankPathfinderObservation.h']}
    for path, digest in prior['pins'].items():
        if ('/toolchains/' in path.replace('\\', '/') or path.lower().startswith('c:\\program files')):
            if sha(path) != digest:
                raise ValueError('Reviewed toolchain input changed: ' + path)
            pins[path] = digest
    out.mkdir(parents=True, exist_ok=False)
    write_new(out / 'plan.json', {'schemaVersion': 1, 'command': command, 'pins': pins,
        'include': ';'.join(map(str, includes)), 'cwd': str(ROOT), 'timeoutSeconds': 45,
        'logLimitBytes': 65536, 'sourceCount': len(sources), 'automaticRetry': False,
        'linked': False, 'gameLaunchAuthorized': False,
        'acceptance': 'Compiler exit zero, worker completed, no forced cleanup, owned job empty.'})
    print('Prepared one bounded /Zs command for eight changed native callers. No compiler invoked.')


def run(out):
    plan = json.loads((out / 'plan.json').read_text())
    if (out / 'attempt.json').exists() or (out / 'worker').exists():
        raise ValueError('This one-shot check has already been consumed')
    if os.environ.get('CL') or os.environ.get('_CL_'):
        raise ValueError('Injected compiler arguments are not permitted')
    if any(sha(p) != digest for p, digest in plan['pins'].items()):
        raise ValueError('Pinned native-check input changed')
    os.environ['INCLUDE'] = plan['include']
    write_new(out / 'attempt.json', {'planSha256': sha(out / 'plan.json'), 'automaticRetry': False})
    spec = importlib.util.spec_from_file_location('_owned_console_worker', WORKER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    result = module.run(plan['command'], cwd=plan['cwd'], output_dir=str(out / 'worker'),
                        timeout_seconds=plan['timeoutSeconds'], log_limit=plan['logLimitBytes'])
    changed = [p for p, digest in plan['pins'].items() if sha(p) != digest]
    passed = (result['status'] == 'completed' and result['native_exit_code'] == 0
              and result['job_active_zero'] and result['owners_closed'] and not changed)
    write_new(out / 'qualification.json', {'schemaVersion': 1, 'nativeCheckPassed': passed,
        'sourceCount': plan['sourceCount'], 'compilerExitCode': result['native_exit_code'],
        'workerStatus': result['status'], 'unexpectedChanges': changed, 'linked': False,
        'gameLaunched': False, 'runtimeAcceptance': False,
        'receipt': str(out / 'worker/result.json')})
    print(json.dumps({'nativeCheckPassed': passed, 'compilerExitCode': result['native_exit_code'],
                      'workerStatus': result['status'], 'unexpectedChanges': changed}))
    return 0 if passed else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('prepare', 'run'))
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    if args.action == 'prepare':
        prepare(out)
        return 0
    return run(out)


if __name__ == '__main__':
    raise SystemExit(main())
