"""Native research availability diagnostics, not research grants or counter proof."""
from .foundry_source import build_expression_met, general_key, unit_buildable


def research_available(entry, unit, route, state_has, player):
    """Current free grants override historical purchase-only diagnostics."""
    from .free_upgrades import BY_NATIVE, can_field_upgrade
    free = BY_NATIVE.get(entry.get('upgrade'))
    if free:
        return bool(entry.get('type') == free.kind
                    and can_field_upgrade(state_has, player, unit, route, free.native_name))
    if entry.get('type') not in ('PLAYER', 'OBJECT') or not unit_buildable(state_has, player, unit, route):
        return False
    label = unit.get('sourceBuildFacts', {}).get('engineLabel')
    for path in entry.get('paths', []):
        if (path.get('deliverySupported') is not True
                or general_key(path.get('general')) != general_key(route.general)
                or path.get('faction') != route.faction
                or (entry.get('type') == 'OBJECT' and path.get('producer') != label)):
            continue
        if build_expression_met(path.get('requirements'), state_has, player, route,
                                set(path.get('startingItemIds', []))):
            return True
    return False
