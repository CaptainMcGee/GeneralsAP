"""Explain saved Foundry seed blockers offline. Do not repair or replace the input."""
import argparse
import importlib
import json
from pathlib import Path

from archipelago_build_foundry import load_compiler, read, REPO


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--starters', help='Three comma-separated runtime IDs; omitted shows all nine generals')
    parser.add_argument('--reward-policy', type=Path, help='Explicit permanent reward policy JSON; existing mode when omitted')
    parser.add_argument('--promotions', choices=('earned','shuffled','shuffled_optional'), default='earned')
    args = parser.parse_args()
    load_compiler()
    module = importlib.import_module('_foundry_offline.foundry_readiness')
    starters = tuple(int(n) for n in args.starters.split(',')) if args.starters else None
    bundle=read(args.bundle)
    policy=None;policy_error=None
    if args.reward_policy:
        if starters is None:raise ValueError('Permanent pool inspection requires three resolved starters')
        from _foundry_offline.permanent_rewards import RewardPolicy, require_runtime
        policy=RewardPolicy.from_dict(read(args.reward_policy))
        try:require_runtime(policy)
        except ValueError as error:policy_error=str(error)
    report = module.seed_readiness(bundle, starters, args.promotions, reward_policy=None if policy_error else policy)
    if bundle['combatProfileHash']!=read(REPO/'Data/Archipelago/contracts/foundry_combat_profile.json')['combatProfileHash']:
        report['blockers'].append({'kind':'combat_profile','message':'Saved bundle uses a different combat profile; historical evidence was not relabelled'})
    if policy_error:report['blockers'].append({'kind':'reward_policy','message':policy_error})
    if policy is not None and not policy_error:
        from _foundry_offline.reward_pool import plan_pool
        from _foundry_offline.permanent_rewards import PoolMismatch
        try:_,pool=plan_pool(bundle,policy,starters,args.promotions)
        except PoolMismatch as error:
            pool=error.report
            report['blockers'].append({'kind':'item_pool','message':str(error)})
        except ValueError as error:
            pool={'error':str(error)}
            report['blockers'].append({'kind':'item_pool','message':str(error)})
        report['permanentPool']=pool
    report['readyForGeneration']=not report['blockers'] and starters is not None
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / 'readiness.json').write_text(json.dumps(report, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    lines = module.readiness_lines(report)
    (args.out / 'readiness.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('\n'.join(lines))
    return 2 if report['blockers'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
