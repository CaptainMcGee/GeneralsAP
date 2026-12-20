"""Explicit economic access floors; no camp budget becomes an opening requirement."""
from dataclasses import dataclass
from .native_mission_routes import native_route_can_enter
from .constants import MAP_SLOTS
from .production import GENERAL_KEYS, validate_starter_generals
from .foundry_source import GENERAL_ROUTES, general_key
from .permanent_rewards import REWARD_ITEMS, opening_access
from .economy_openings import minimum_cash, money_status


@dataclass(frozen=True)
class Opening:
    map_key: str
    general: str
    evidence_ref: str
    source_hash: str
    native_initial_cash: int
    cash_before_income: int
    production_bonus: int = 0
    required_items: tuple[str, ...] = ()


# Populating these needs separately verified mission-opening evidence. Neither
# authored JSON nor a counter test can self-certify a reference.
PROVEN_OPENINGS: tuple[Opening, ...] = ()
QUALIFIED_OPENING_REFS: frozenset[str] = frozenset()


def validate_openings(bundle):
    seen = set()
    for row in PROVEN_OPENINGS:
        if (not isinstance(row, Opening) or row.map_key not in MAP_SLOTS or row.general not in GENERAL_KEYS
                or row.evidence_ref not in QUALIFIED_OPENING_REFS or not row.evidence_ref
                or row.source_hash != bundle['sourceHash']
                or any(type(v) is not int or not 0 <= v <= 1000000 for v in (row.native_initial_cash, row.cash_before_income))
                or row.cash_before_income < minimum_cash(row.general)
                or type(row.production_bonus) is not int or not 0 <= row.production_bonus <= 150
                or not isinstance(row.required_items, tuple) or len(set(row.required_items)) != len(row.required_items)
                or any(not isinstance(n, str) or not n for n in row.required_items)
                or (row.map_key, row.general) in seen):
            raise ValueError('Unqualified, inconsistent or duplicate economic opening')
        seen.add((row.map_key, row.general))


def progression_families(bundle, policy, starters):
    validate_openings(bundle)
    selected = {GENERAL_KEYS[n] for n in starters}
    rows = [r for r in PROVEN_OPENINGS if r.general in selected]
    result = set()
    if any(r.cash_before_income > (r.native_initial_cash if policy.initial_cash == -1 else policy.initial_cash) for r in rows):
        result.add('starting_money')
    if any(r.production_bonus for r in rows):
        result.add('production')
    if 'missionRules' in bundle:
        from .mission_readiness import used_effects, validate_rules
        validate_rules(bundle['missionRules'], bundle['sourceHash'])
        result.update(used_effects(bundle['missionRules']))
    for family in ('supply_yield', 'supply_reserve'):
        if policy.copy_count(family) == 0:
            result.discard(family)
    return result


def access(bundle, policy, map_key, route, has, count, player):
    validate_openings(bundle)
    if not native_route_can_enter(map_key, route): return False
    matches = [r for r in PROVEN_OPENINGS if r.map_key == map_key
        and GENERAL_ROUTES[r.general][0] == route.faction
        and general_key(GENERAL_ROUTES[r.general][1]) == general_key(route.general)]
    if not matches:
        # Preserve the native-money contract, not a new claim that an opening was
        # measured. Custom opening safety still requires independent evidence.
        return policy.initial_cash == -1
    row = matches[0]
    opening = {'qualification': 'qualified', 'evidenceRef': row.evidence_ref,
        'mapKey': row.map_key, 'general': row.general, 'sourceHash': row.source_hash,
        'nativeInitialCash': row.native_initial_cash, 'cashBeforeIncome': row.cash_before_income,
        'requiredItems': list(row.required_items)}
    return (all(has(key, player) for key in row.required_items)
        and opening_access(policy, {**opening, 'requiredItems': []}, count, player,
            qualified_refs=QUALIFIED_OPENING_REFS, map_key=map_key, general=row.general, source_hash=bundle['sourceHash'])
        and policy.benefit('production', count(REWARD_ITEMS['production'][0], player)) >= row.production_bonus)


def money_requirements(bundle, policy, starters):
    """Read-only affordability and evidence gaps for the actual selected routes."""
    validate_openings(bundle)
    selected = validate_starter_generals(starters)
    result = []
    for map_key in MAP_SLOTS:
        for index in selected:
            general = GENERAL_KEYS[index]
            row = next((r for r in PROVEN_OPENINGS if (r.map_key, r.general) == (map_key, general)), None)
            status = money_status(policy, general,
                native_initial_cash=row.native_initial_cash if row else None,
                required_cash=row.cash_before_income if row else None)
            result.append({**status, 'mapKey': map_key, 'missionOpeningProved': row is not None,
                'evidenceRef': row.evidence_ref if row else None,
                'productionBonusRequired': row.production_bonus if row else None,
                'requiredItems': list(row.required_items) if row else [],
                'reason': ('Qualified opening; actual AP ownership is still required' if row else
                    'Economy cost only; supply access and mission opening are not yet proved')})
    return result
