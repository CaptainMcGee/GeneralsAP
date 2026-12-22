"""Issue one current Tank grant only after Matthew's fresh explicit foreground request.

Never called by the launcher, bridge or profile preparer. It does not launch anything.
"""
import argparse
from pathlib import Path
import time
import uuid

from archipelago_tank_once import preflight, load_module, NATIVE_POLICY
from archipelago_verify_offline_path import write_new


def authorize(path, reference):
    if not reference.startswith('Matthew: ') or len(reference) < 30:
        raise ValueError('Record the actual current human request; this helper cannot supply approval')
    plan = preflight(path)
    if plan.get('audioMode') != 'disabled-v1':
        raise ValueError('Only the source-verified muted case is eligible')
    policy = load_module(NATIVE_POLICY, '_tank_once_native_policy')
    if (policy.AUTHORITY / 'current.json').exists() or (policy.AUTHORITY / 'exclusive-native-owner.json').exists():
        raise ValueError('Existing coordinator state must not be replaced')
    now = time.time()
    owner = 'tank-visible-' + uuid.uuid4().hex
    record = {'schemaVersion': 1, 'project': policy.PROJECT, 'case': plan['caseId'],
        'launcher': policy.LAUNCHER, 'phase': 'native_launch', 'state': 'authorized',
        'purpose': 'tank-mission-visible-muted-one-shot', 'foreground': True, 'muted': True,
        'authorizationRef': reference, 'owner': owner, 'resourceOwner': owner, 'maxLaunches': 1,
        'harnessArgs': ['--plan', str(path.resolve()), '--launch'],
        'notBefore': now, 'expiresAt': now + 600, 'executable': plan['executable'],
        'executableSha256': policy.digest(plan['executable']), 'inputs': str(path.resolve()),
        'inputsSha256': policy.digest(path), 'permitId': uuid.uuid4().hex}
    write_new(policy.AUTHORITY / 'current.json', record)
    print('Fresh visible/muted Tank grant recorded: one attempt, exact candidate and case, ten-minute expiry. No game launched.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', required=True, type=Path)
    parser.add_argument('--human-request', required=True)
    args = parser.parse_args()
    authorize(args.plan, args.human_request)
