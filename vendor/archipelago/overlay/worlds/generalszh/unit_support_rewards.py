"""Per-category purchase savings and ordinary Capture Training, not combat stats."""
from .permanent_rewards import RewardPolicy

MODEL = 'generalszh-foundry-unit-support-v1'
FAMILIES = ('infantry_discount', 'vehicle_discount', 'aircraft_discount', 'capture')


def policy(rewards):
    if not isinstance(rewards, RewardPolicy):
        raise ValueError('A validated reward policy is required')
    result = {'schemaVersion': 1}
    parts = []
    for key in FAMILIES:
        enabled, step, cap = rewards.family(key)
        result[key] = {'enabled': enabled, 'step': step, 'cap': cap}
        parts.append(f'{key}:{int(enabled)}:{step}:{cap}')
    result['id'] = 'unit-support-v1:' + ':'.join(parts)
    return result


def value(rewards, family, sequences):
    if family not in FAMILIES or not isinstance(sequences, (list, tuple, set)):
        raise ValueError('Explicit unit support family and receipt sequences required')
    if any(type(n) is not int or not 0 <= n <= 2147483647 for n in sequences):
        raise ValueError('Invalid original AP receipt sequence')
    return rewards.benefit(family, len(set(sequences)))


def discounted_cost(native_cost, percent):
    if type(native_cost) is not int or native_cost < 0 or type(percent) is not int or not 0 <= percent <= 10:
        raise ValueError('Invalid native price or unit discount')
    return (native_cost * (100-percent) + 99) // 100


def capture_frames(native_frames, percent):
    if type(native_frames) is not int or native_frames < 0 or type(percent) is not int or not 0 <= percent <= 25:
        raise ValueError('Invalid ordinary capture duration or reduction')
    return (native_frames * (100-percent) + 99) // 100
