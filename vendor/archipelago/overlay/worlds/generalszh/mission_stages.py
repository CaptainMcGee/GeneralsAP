"""Shared stage meanings; evidence admission stays with the calling policy."""


def stage_access(stage, stage_met):
    if stage == 'opening':
        return bool(stage_met('opening'))
    if stage not in ('hold', 'win'):
        return False
    return bool(stage_met('hold') and (stage == 'hold' or stage_met('win')))
