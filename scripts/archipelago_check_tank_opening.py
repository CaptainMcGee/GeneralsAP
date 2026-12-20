"""One bounded offline check command. Never launches a game, GUI or server."""
import argparse
import json
from pathlib import Path
import sys

from archipelago_build_foundry import REPO
from archipelago_private_msvc import verify as verify_tools
from archipelago_tank_slice_build import source_lock
from archipelago_tank_slice_checks import check
from archipelago_verify_offline_path import write_new


PYTHON_TESTS = (
    'test_opening_observation_package', 'test_tank_slice_build',
    'test_tank_opening_checks', 'test_tank_opening_report', 'test_opening_observation_proposal',
    'test_tank_opening_case', 'test_tank_slice_fresh_case', 'test_tank_player_case',
    'test_private_audio', 'test_opening_money', 'test_shared_units_cash',
    'test_reward_pool_access', 'test_reward_registered_world', 'test_permanent_rewards',
    'test_foundry_ap_state', 'test_optional_promotions', 'test_ap_free_upgrades',
)


def commands(out, toolchain):
    # Fixed entry points only: there is no caller-supplied command or game mode.
    unit_code = ("import sys,unittest; sys.path.insert(0,'scripts/tests'); "
                 "unittest.main(module=None,argv=['unittest',*sys.argv[1:]])")
    return (
        ('python', [sys.executable, '-B', '-c', unit_code, *PYTHON_TESTS], 180),
        ('native-opening', [sys.executable, '-B', str(REPO/'scripts/tests/check_reward_native.py'),
                            '--opening-only', '--out', str(out/'native-opening'),
                            '--toolchain', str(toolchain)], 480),
        ('native-recorder', [sys.executable, '-B', str(REPO/'scripts/tests/check_opening_recorder_native.py'),
                             '--out', str(out/'native-recorder'),
                             '--toolchain', str(toolchain)], 600),
    )


def run(out, toolchain):
    out, toolchain = Path(out).resolve(), Path(toolchain).resolve()
    allowed = (REPO/'build/archipelago').resolve()
    if (out.exists() or out == allowed or not out.is_relative_to(allowed)
            or out.is_relative_to(toolchain)):
        raise ValueError('Use a NEW check directory inside build/archipelago, outside the compiler')
    verify_tools(toolchain)
    steps = commands(out, toolchain)
    for name in ('check_reward_native.py', 'check_opening_recorder_native.py'):
        if not (REPO/'scripts/tests'/name).is_file():
            raise ValueError('Required offline checker missing: '+name)
    pins = source_lock()
    out.mkdir(parents=True, exist_ok=False)
    write_new(out/'source-before.json', pins)
    write_new(out/'plan.json', {
        'schemaVersion': 1, 'kind': 'generalsap_offline_opening_checks',
        'steps': [{'name': name, 'command': command, 'timeoutSeconds': seconds,
                   'logLimitBytes': 2*1024*1024} for name, command, seconds in steps],
        'gameAllowed': False, 'guiAllowed': False, 'networkAllowed': False,
    })
    result = {'schemaVersion': 1, 'status': 'running', 'steps': [],
              'gameLaunched': False, 'guiLaunched': False, 'serverConnected': False,
              'gameplayVerified': False, 'sourceUnchanged': False,
              'scope': 'Python contracts, native opening/wallet and passive recorder; not a full game-save or income proof.'}
    try:
        for name, command, seconds in steps:
            if source_lock() != pins:
                raise ValueError('Source changed during this check; do not accept mixed-build evidence')
            result['activeStep'] = name
            receipt = check(command, out/(name+'-worker'), seconds, log_limit=2*1024*1024)
            result['steps'].append({'name': name, 'status': 'passed',
                                   'receipt': str(out/(name+'-worker/result.json')),
                                   'exitCode': receipt['native_exit_code']})
        if source_lock() != pins:
            raise ValueError('Source changed during this check; do not accept mixed-build evidence')
        result.update(status='passed', sourceUnchanged=True)
        result.pop('activeStep', None)
    except BaseException as error:
        result.update(status='failed', error=str(error))
        write_new(out/'result.json', result)
        raise
    write_new(out/'result.json', result)
    print('Offline checks passed. No game launched; live income and complete game-save checks remain separate.')
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('inspect', 'check'), nargs='?', default='inspect')
    parser.add_argument('--out', type=Path)
    parser.add_argument('--toolchain', type=Path)
    args = parser.parse_args(argv)
    if args.action == 'inspect':
        print('Read-only: checks Python contracts, actual native opening/wallet paths and passive recorder. '
              'Run check with explicit --out NEW_DIRECTORY and --toolchain PRIVATE_COMPILER. '
              'No game, GUI, server, automatic launch, or old-result replacement is available.')
        return 0
    if args.out is None or args.toolchain is None:
        parser.error('check requires --out and --toolchain')
    run(args.out, args.toolchain)
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError, RuntimeError, OSError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)
