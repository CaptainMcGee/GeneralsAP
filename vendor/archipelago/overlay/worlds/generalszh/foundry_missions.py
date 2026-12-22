"""Independent mission routes; no draft or test route is production evidence."""
from dataclasses import dataclass
from .native_mission_routes import native_general_can_enter, native_route_can_enter

from .constants import MAP_SLOTS
from .foundry_source import GENERAL_ROUTES, Route, general_key, unit_buildable, unit_matches_route, unit_rules_by_id
from .production import GENERAL_KEYS
from .promotions import promotion_item
from .mission_evidence import validate_route_evidence
from .mission_stages import stage_access


@dataclass(frozen=True)
class MissionAlternative:
    map_key: str
    stage: str
    general: str
    evidence_ref: str
    unit_ids: tuple[str, ...] = ()
    sciences: tuple[str, ...] = ()


# No actual mission route has been qualified. Do not populate from combat-only
# camp evidence, the draft mission descriptions, or synthetic tests.
PROVEN_MISSION_ALTERNATIVES: tuple[MissionAlternative, ...] = ()
# A listed reference is necessary but not sufficient: exact evidence, current
# provenance and a qualified native observation verifier must also pass.
QUALIFIED_EVIDENCE_REFS: frozenset[str] = frozenset()
# A research lead only, not a requirement or an available AP power.
PENDING_SPECIAL_ROUTES = ({'mapKey': 'superweapon', 'faction': 'GLA',
                           'science': 'SCIENCE_RebelAmbush1', 'qualified': False},)


def validate_alternatives(alternatives, bundle=None):
    units = unit_rules_by_id(bundle['authoredSource']) if bundle is not None else None
    seen = set()
    for alt in alternatives:
        if (not isinstance(alt, MissionAlternative) or alt.map_key not in MAP_SLOTS
                or alt.stage not in ('hold', 'win') or alt.general not in GENERAL_KEYS
                or not native_general_can_enter(alt.map_key, alt.general)
                or not isinstance(alt.evidence_ref, str) or not alt.evidence_ref.strip()
                or alt.evidence_ref not in QUALIFIED_EVIDENCE_REFS
                or not all(isinstance(values, tuple) and all(isinstance(v, str) and v for v in values)
                           and len(set(values)) == len(values)
                           for values in (alt.unit_ids, alt.sciences))
                or not alt.unit_ids
                or any(promotion_item(alt.general, science) is None for science in alt.sciences)):
            raise ValueError('Unsupported mission alternative or missing evidence reference')
        if alt in seen:
            raise ValueError('Duplicate mission alternative')
        validate_route_evidence(alt, bundle)
        if units is not None:
            route = Route(*GENERAL_ROUTES[alt.general])
            if any(uid not in units or not unit_matches_route(units[uid], route) for uid in alt.unit_ids):
                raise ValueError('Mission alternative lacks a verified unit path for its general')
        seen.add(alt)


def selected_alternatives(generals, alternatives=None, *, bundle=None):
    alternatives = PROVEN_MISSION_ALTERNATIVES if alternatives is None else alternatives
    validate_alternatives(alternatives, bundle)
    return tuple(alt for alt in alternatives if alt.general in generals)


def mission_access(bundle, map_key, stage, route, state_has, player, alternatives=None, *, unit_access=None, opening_gate=None):
    """Evaluate each stage on one concrete general; Win also requires Hold."""
    if map_key not in MAP_SLOTS or stage not in ('hold', 'win') or not native_route_can_enter(map_key, route):
        return False
    if opening_gate is not None and not opening_gate(map_key, route):
        return False
    alternatives = PROVEN_MISSION_ALTERNATIVES if alternatives is None else alternatives
    validate_alternatives(alternatives, bundle)
    units = unit_rules_by_id(bundle['authoredSource'])
    matching_generals = [key for key in GENERAL_KEYS if GENERAL_ROUTES[key][0] == route.faction
                         and general_key(GENERAL_ROUTES[key][1]) == general_key(route.general)]
    if len(matching_generals) != 1:
        return False
    general = matching_generals[0]

    def stage_met(required_stage):
        return any(alt.map_key == map_key and alt.stage == required_stage and alt.general == general
            and all(uid in units and (unit_access or unit_buildable)(state_has, player, units[uid], route) for uid in alt.unit_ids)
            and all(route.native_science_has is not None and route.native_science_has(science)
                    for science in alt.sciences)
            for alt in alternatives)

    return stage_access(stage, stage_met)
