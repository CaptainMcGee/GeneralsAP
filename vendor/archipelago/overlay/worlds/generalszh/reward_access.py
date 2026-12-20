"""One player/general's actual unit permission, then its native build requirements."""
from .permanent_rewards import require_runtime
from .foundry_source import unit_buildable


def state_has(state):
    from .items import ITEM_NAME_TO_ID
    from .item_groups import ITEM_BINDINGS
    def has(key, player):
        binding = ITEM_BINDINGS.get(key)
        name = binding[0] if binding else key
        return bool(name in ITEM_NAME_TO_ID and state.has(name, player))
    return has


def unit_access(bundle, policy=None,scope_policy=None):
    """Do not replace buildings, research, route or separate science requirements."""
    from .roster_scope import route_has
    if policy is None or policy.unit_unlock_mode == 'grouped':
        return unit_buildable if not scope_policy else lambda has,p,u,r:unit_buildable(route_has(has,scope_policy,r),p,u,r)
    require_runtime(policy)
    from .individual_units import can_field
    by_label = {}
    def build_signature(unit):
        facts=unit.get('sourceBuildFacts',{})
        return (unit.get('faction'),unit.get('general'),sorted(unit.get('sourceUnlockGroupIds',[])),
            sorted(unit.get('allRequiredItemIds',[])),
            {key:facts.get(key) for key in ('schemaVersion','status','engineLabel','alwaysUnlocked','startingItemIds','paths')})
    for unit in bundle['authoredSource']['unitBuildRules']:
        label = unit.get('sourceBuildFacts', {}).get('engineLabel')
        if label:
            if label in by_label and build_signature(by_label[label]) != build_signature(unit):
                raise ValueError('Ambiguous purchase build tree: ' + label)
            by_label[label] = unit
    return lambda has, player, unit, route: can_field(route_has(has,scope_policy,route), player, unit, route, purchase_rules=by_label, mode=policy.unit_unlock_mode)
