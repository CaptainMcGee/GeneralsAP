"""Exact unit permissions; combat-test equivalence is not an item alias."""
from .production import validate_starter_generals
from .foundry_source import unit_buildable

MODEL = 'generalszh-foundry-individual-units-v1'


def policy(mode='individual_general'):
    if mode=='grouped_per_general':
        from .roster_catalog import CATALOG
        return dict(schemaVersion=3,mode=mode,catalogHash=CATALOG['catalogHash'],id='category-units-v1:'+CATALOG['catalogHash'])
    from .individual_unit_catalog import CATALOG_HASH
    if mode == 'individual_shared':
        from .shared_unit_catalog import CATALOG_HASH
    elif mode != 'individual_general':
        raise ValueError('Unknown individual-unit mode')
    version = 2 if mode == 'individual_shared' else 1
    return {'schemaVersion': version, 'mode': mode, 'catalogHash': CATALOG_HASH,
            'id': f'individual-units-v{version}:{mode}:{CATALOG_HASH}'}


def selected_items(generals, mode='individual_general'):
    if mode=='grouped_per_general':
        from .roster_scope import category_items
        return tuple((r['key'],r['id'],'',r['general'],r['name'],r['members']) for r in category_items(generals))
    from .individual_unit_catalog import UNITS
    selected = set(validate_starter_generals(generals))
    rows = tuple(row for row in UNITS if row[3] in selected)
    if mode == 'individual_general': return rows
    if mode != 'individual_shared': raise ValueError('Unknown individual-unit mode')
    from .shared_unit_catalog import UNITS as shared
    keys = {r[0] for r in rows}
    # Same tuple positions consumed by the pool; exact members remain in catalog.
    return tuple((r[0], r[1], '', -1, r[2], r[3]) for r in shared if keys.intersection(r[3]))


def can_field(state_has, player, unit, route, *, purchase_rules=None, mode='individual_general'):
    """Replace only this unit's category permission; retain its full build tree."""
    from .individual_unit_catalog import UNITS, ATTACHMENT_ROOTS
    facts = unit.get('sourceBuildFacts', {})
    label = facts.get('engineLabel')
    parent = None
    if label in ATTACHMENT_ROOTS:
        parent = (purchase_rules or {}).get(ATTACHMENT_ROOTS[label])
        if not parent or parent.get('sourceBuildFacts', {}).get('engineLabel') != ATTACHMENT_ROOTS[label]:
            return False  # A tank permission alone does not prove its technology tree.
    row = next((r for r in UNITS if r[2] == ATTACHMENT_ROOTS.get(label, label)), None)
    if row is None:
        return bool(facts.get('alwaysUnlocked') and unit_buildable(state_has, player, unit, route))
    name = row[4]
    if mode=='grouped_per_general':
        from .roster_catalog import CATALOG
        categories=[r for r in CATALOG['categories'] if row[0] in r['members']]
        if not categories:
            # Units owned solely by Upgrade_Radar (e.g. GLA Radar Van) are gated by Upgrade Radar, not a combat category.
            if set(unit.get('sourceUnlockGroupIds', [])) == {'Upgrade_Radar'}:
                return bool(unit_buildable(state_has, player, unit, route))
            return False
        if not all(state_has(r['name'],player) for r in categories):return False
        name=categories[0]['name']
    elif mode == 'individual_shared':
        from .shared_unit_catalog import UNITS as shared
        name = next(r[2] for r in shared if row[0] in r[3])
    elif mode != 'individual_general': raise ValueError('Unknown individual-unit mode')
    if not state_has(name, player):
        return False
    own_groups = set(unit.get('sourceUnlockGroupIds', []))
    if parent:
        own_groups.update(parent.get('sourceUnlockGroupIds', []))
    # One category may also be a real prerequisite of another entity. Only the
    # reviewed unit-unlock atoms are replaced, not buildings/sciences/upgrades.
    def owned(key, p):
        return key in own_groups or state_has(key, p)
    return (not parent or unit_buildable(owned, player, parent, route)) and unit_buildable(owned, player, unit, route)


def require_runtime(mode='individual_general'):
    return policy(mode)
