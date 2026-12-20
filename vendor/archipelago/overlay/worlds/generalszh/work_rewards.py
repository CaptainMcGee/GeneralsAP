"""Bounded production/normal building repair delivery; not a playable reward mode."""
from .permanent_rewards import RewardPolicy, REWARD_ITEMS

MODEL = 'generalszh-foundry-work-rewards-v1'


def policy(rewards: RewardPolicy):
    if not isinstance(rewards, RewardPolicy):
        raise ValueError('A validated reward policy is required')
    result = {'schemaVersion': 1}
    parts = []
    for key in ('production', 'repairs'):
        enabled, step, cap = rewards.family(key)
        result[key] = {'enabled': enabled, 'step': step, 'cap': cap}
        parts.append(f'{key}:{int(enabled)}:{step}:{cap}')
    result['id'] = 'work-rewards-v1:' + ':'.join(parts)
    return result


def multiplier(rewards, family, received_sequences):
    if family not in ('production', 'repairs') or not isinstance(received_sequences, (list, tuple, set)):
        raise ValueError('Explicit work reward family and sequence collection required')
    if any(type(n) is not int or n < 0 or n > 2147483647 for n in received_sequences):
        raise ValueError('Invalid AP receipt sequence')
    return 1 + rewards.benefit(family, len(set(received_sequences))) / 100


def receipt_identity(family):
    if family not in ('production', 'repairs'):
        raise ValueError('Unknown work reward')
    return REWARD_ITEMS[family]
