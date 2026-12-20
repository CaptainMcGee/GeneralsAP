"""Versioned delayed traps; no wall-clock timers or production seed bypass."""
from .permanent_rewards import RewardPolicy, TRAP_ITEMS

MODEL = 'generalszh-foundry-sequential-traps-v1'
KEYS = tuple(TRAP_ITEMS)


def policy(rewards):
    if not isinstance(rewards, RewardPolicy):
        raise ValueError('A validated reward policy is required')
    if not rewards.trap_percent:
        return None
    types = sorted(rewards.trap_types)
    lo, hi = rewards.trap_delay_min_minutes, rewards.trap_delay_max_minutes
    duration, slowdown = rewards.trap_duration_seconds, rewards.production_trap_slowdown
    return {'schemaVersion': 1, 'types': types, 'delayMinMinutes': lo,
            'delayMaxMinutes': hi, 'durationSeconds': duration,
            'productionSlowdownPercent': slowdown,
            'id': f'sequential-traps-v1:{lo}:{hi}:{duration}:{slowdown}:' + ','.join(types)}


def chosen_delay_frames(seed, slot, sequence, kind, trap_policy):
    if (not isinstance(seed, str) or not seed or not isinstance(slot, str) or not slot
            or type(sequence) is not int or not 0 <= sequence <= 2147483647
            or kind not in KEYS or kind not in trap_policy['types']):
        raise ValueError('A bound original trap receipt is required')
    # Match the native unsigned FNV-1a exactly, with unambiguous UTF-8 fields.
    value = 2166136261
    for part in (seed, slot, str(sequence), kind):
        raw = part.encode('utf-8')
        for byte in str(len(raw)).encode('ascii') + b':' + raw:
            value = ((value ^ byte) * 16777619) & 0xffffffff
    low = trap_policy['delayMinMinutes'] * 60
    high = trap_policy['delayMaxMinutes'] * 60
    return (low + value % (high - low + 1)) * 30
