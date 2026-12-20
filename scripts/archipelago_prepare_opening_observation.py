"""Propose a bound opening recorder config; never install it or authorize launch."""
import argparse
import json
from pathlib import Path

from archipelago_build_foundry import REPO, read
from archipelago_integration_snapshot import sha
from archipelago_tank_once import preflight
from archipelago_verify_offline_path import write_new
from archipelago_opening_observation import BINDINGS, KEYS, configuration, validate


def propose(plan_path, out):
    plan_path, out = Path(plan_path).resolve(), Path(out).resolve()
    base = (REPO/'build/archipelago').resolve()
    if out.exists() or out == base or not out.is_relative_to(base):
        raise ValueError('Recorder proposal requires a fresh integration output directory')
    for parent in out.parents:
        if parent == base:
            break
        if any((parent/name).exists() for name in ('case-manifest.json', 'runtime-manifest.json', 'package.json')):
            raise ValueError('Recorder proposal cannot add files inside an existing sealed package')
    if out.is_relative_to(plan_path.parent):
        raise ValueError('Recorder proposal must remain outside the sealed case')
    plan = preflight(plan_path)
    runtime = Path(plan['runtime']).resolve()
    if out.is_relative_to(runtime):
        raise ValueError('Recorder proposal must remain outside the runtime')
    slot_path = runtime/'Inputs/Seed-Slot-Data.fixture.json'
    slot = read(slot_path)
    config = configuration(plan['caseId'], slot)
    result = {'schemaVersion': 1, 'kind': 'generalsap_opening_recorder_proposal',
        'configuration': config, 'casePlanHash': sha(plan_path), 'slotDataHash': sha(slot_path),
        'candidateSha256': plan['candidateSha256'], 'notInstalled': True, 'notLaunchable': True,
        'candidateRecorderVerified': False, 'gameLaunched': False, 'guiLaunched': False,
        'requires': ['Matched recorder candidate', 'Reviewed private profile allowlist support',
                     'Fresh foreground authorization']}
    out.mkdir(parents=True, exist_ok=False)
    write_new(out/'opening-observation.proposal.json', result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('inspect', 'propose'), nargs='?', default='inspect')
    parser.add_argument('--plan', type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args(argv)
    if args.action == 'inspect':
        print('Recorder configuration proposals only. No profile installation or launch permission.')
        return 0
    if args.plan is None or args.out is None:
        parser.error('Explicit --plan and fresh --out required')
    print(json.dumps(propose(args.plan, args.out), indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
