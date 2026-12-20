from __future__ import annotations

from typing import TYPE_CHECKING

from worlds.generic.Rules import set_rule

from .constants import MAP_SLOTS, VICTORY_MEDAL_ITEM_NAMES, cluster_location_name, mission_location_name
# Temporary alpha fixture logic. The final Weakness App / Logic Foundry import
# should replace this import without changing the runtime-key bridge contract.
from .testing_catalog import WEAKNESS_TO_ITEMS, selected_testing_clusters
from .regions import MAIN_TO_BOSS_ENTRANCE
from .production import BASE_FACTIONS, GENERAL_KEYS, GENERAL_FACTIONS, can_use_unit_item, has_unit_route, validate_starter_generals

if TYPE_CHECKING:
    from .world import GeneralsZHWorld


def set_rules(world: GeneralsZHWorld) -> None:
    world.require_supported_starters()
    if world.uses_foundry:
        from .foundry_missions import PROVEN_MISSION_ALTERNATIVES, validate_alternatives
        validate_alternatives(PROVEN_MISSION_ALTERNATIVES, world.require_foundry_content())
    boss_entrance = world.get_entrance(MAIN_TO_BOSS_ENTRANCE)
    required_medals = tuple(VICTORY_MEDAL_ITEM_NAMES.values())
    set_rule(boss_entrance, lambda state: state.has_all(required_medals, world.player))
    from .mission_entries import selected as entry_policy
    if entry_policy(world):
        for map_key in MAP_SLOTS:
            entrance = world.get_entrance(MAIN_TO_BOSS_ENTRANCE if map_key == 'boss' else f'GeneralsZH Menu to {map_key}')
            set_rule(entrance, lambda state, current_map=map_key: bool(foundry_routes(world, state, map_key=current_map)))
    if world.uses_foundry:
        bundle = world.require_foundry_content()
        install_foundry_camp_rules(world, bundle)
        # Seven medals admit Boss; they do not establish any mission's win.
        for map_key in MAP_SLOTS:
            def mission_rule(state, current_map=map_key):
                return foundry_mission_access(world, bundle, current_map, state)
            set_rule(world.get_location(mission_location_name(map_key)), mission_rule)
    else:
        set_cluster_rules(world)

    # Future Boss Win logic should gate the Victory event; medals only unlock boss-map access.
    world.multiworld.completion_condition[world.player] = lambda state: state.has("Victory", world.player)


def set_cluster_rules(world: GeneralsZHWorld) -> None:
    from .options import unlock_preset_name

    preset = unlock_preset_name(world.options.unlock_preset)
    starters = world.require_supported_starters()
    for map_key, clusters in selected_testing_clusters(preset).items():
        for cluster in clusters:
            required_weaknesses = tuple(cluster["requiredWeaknesses"])
            access_rule = _selected_general_access_rule(required_weaknesses, world.player, starters)
            for unit in cluster["units"]:
                name = cluster_location_name(map_key, int(cluster["clusterIndex"]), int(unit["unitIndex"]))
                location = world.get_location(name)
                set_rule(location, access_rule)


def foundry_state_has(state):
    from .reward_access import state_has
    return state_has(state)


def foundry_routes(world, state, native_science=None, *, map_key=None):
    from .foundry_source import GENERAL_ROUTES, Route
    from .promotions import can_use_science, promotion_mode
    if world.starter_generals is None:
        raise ValueError('Foundry rules require the resolved seed starter selection')
    mode = promotion_mode(world)
    if native_science is None:
        native_science = lambda state, general, science: can_use_science(state, world.player, general, science, mode)
    from .mission_entries import selected, can_enter, general_item
    policy = selected(world)
    return [Route(*GENERAL_ROUTES[key], native_science_has=(
        lambda science, g=key: native_science(state, g, science)))
        for key in (GENERAL_KEYS[i] for i in validate_starter_generals(world.starter_generals))
        if policy is None or (state.has(general_item(key), world.player)
            and (map_key is None or can_enter(policy, state, world.player, key, map_key)))]


def foundry_camp_access(world, bundle, camp, state, *, routes=None, mission_gate=None, native_science=None):
    """Shared production evaluation for installed rules and bounded start selection."""
    if getattr(world, 'uses_ap_logic_v2', False):
        from . import ap_logic_v2
        return ap_logic_v2.camp_access(world, bundle, camp, state, routes=routes, native_science=native_science)
    from .foundry_content import camp_access
    from .foundry_missions import mission_access
    from .reward_pool import selected_policy
    from .reward_access import unit_access
    from .reward_openings import access as opening_access
    from .roster_scope import route_has
    from .authoring_playtest import selected as review_selected, camp_access as review_camp
    policy = selected_policy(world)
    scope = world.scope_policy() if hasattr(world, 'scope_policy') else None
    has = foundry_state_has(state)
    routes = foundry_routes(world, state, native_science, map_key=camp['mapKey']) if routes is None else routes
    if review_selected(world) or getattr(world, 'uses_entry_estimates', False):
        reinforcements = world.reinforcement_policy() if hasattr(world, 'reinforcement_policy') else None
        return review_camp(bundle, camp, policy, has, world.player, routes, count=state.count,
                           reinforcement_policy=reinforcements, scope_policy=scope)
    can_field = unit_access(bundle, policy, scope)
    opening = (lambda key, route: opening_access(bundle, policy, key, route, has, state.count, world.player)) if policy else None
    gate = ((lambda map_key, kind, route: mission_gate(state, map_key, kind, route)) if mission_gate else
            (lambda map_key, kind, route: mission_access(bundle, map_key, kind, route,
                route_has(has, scope, route), world.player, unit_access=can_field, opening_gate=opening)))
    return camp_access(bundle, camp, has, world.player, routes, gate, unit_access=can_field, opening_gate=opening)


def foundry_mission_access(world, bundle, map_key, state, *, routes=None):
    if getattr(world, 'uses_ap_logic_v2', False):
        from . import ap_logic_v2
        return ap_logic_v2.mission_access(world, bundle, map_key, state, routes=routes)
    from .foundry_missions import mission_access
    from .reward_pool import selected_policy
    from .reward_access import unit_access
    from .reward_openings import access as opening_access
    from .roster_scope import route_has
    from .authoring_playtest import selected as review_selected, mission_access as review_mission
    scope = world.scope_policy() if hasattr(world, 'scope_policy') else None
    policy = selected_policy(world)
    has = foundry_state_has(state)
    routes = foundry_routes(world, state, map_key=map_key) if routes is None else routes
    if review_selected(world) or getattr(world, 'uses_entry_estimates', False):
        reinforcements = world.reinforcement_policy() if hasattr(world, 'reinforcement_policy') else None
        return any(review_mission(bundle, policy, map_key, 'win', route, has, world.player,
            count=state.count, reinforcement_policy=reinforcements, scope_policy=scope) for route in routes)
    gate = (lambda key, route: opening_access(bundle, policy, key, route, has, state.count, world.player)) if policy else None
    return any(mission_access(bundle, map_key, 'win', route, route_has(has, scope, route), world.player,
        unit_access=unit_access(bundle, policy, scope), opening_gate=gate) for route in routes)


def install_foundry_camp_rules(world, bundle, *, mission_gate=None, native_science=None):
    """Install exact evidence rules on explicitly created Foundry locations.

    Missing mission/promotion callbacks fail closed, including in offline tests.
    """
    from .foundry_content import camp_access, validate_bundle
    from .foundry_missions import PROVEN_MISSION_ALTERNATIVES, mission_access, validate_alternatives
    from .constants import cluster_location_name

    validate_bundle(bundle)
    validate_alternatives(PROVEN_MISSION_ALTERNATIVES, bundle)
    if bundle['validation']['errors']:
        raise ValueError('Cannot install blocked Foundry content')
    # Validate the seed's actual selection without consulting testing_catalog's
    # unrelated weakness witnesses through require_supported_starters().
    if world.starter_generals is None:
        raise ValueError('Foundry rules require the resolved seed starter selection')
    validate_starter_generals(world.starter_generals)
    from .reward_pool import selected_policy
    from .reward_access import unit_access
    from .reward_openings import access as opening_access
    policy = selected_policy(world)
    scope=world.scope_policy() if hasattr(world,'scope_policy') else None
    from .roster_scope import route_has
    if scope is not None:
        from .roster_scope import validate_active_camps
        if getattr(world, 'uses_ap_logic_v2', False):
            from .constants import MAP_SLOTS
            from .roster_scope import validate as validate_scope
            validate_scope(scope, world.starter_generals)
            for mk in MAP_SLOTS:
                if sum(r['mapKey'] == mk for r in bundle['camps']) != scope['campsPerMission']:
                    raise ValueError(f"{mk}: active camp count differs from requested {scope['campsPerMission']}")
        else:
            validate_active_camps(bundle, scope)
    can_field = unit_access(bundle, policy,scope)
    pending = []
    for camp in bundle['camps']:
        cluster_index = int(camp['clusterKey'][1:])
        for root in camp['units']:
            name = cluster_location_name(camp['mapKey'], cluster_index, int(root['unitKey'][1:]))
            location = world.get_location(name)
            if location.address != root['apLocationId']:
                raise ValueError('Foundry location identity differs from registered AP location: ' + name)
            def rule(state, current=camp):
                return foundry_camp_access(world, bundle, current, state, mission_gate=mission_gate,
                                           native_science=native_science)
            pending.append((location, rule))
    # Validate the complete set before changing any existing location rule.
    for location, rule in pending:
        set_rule(location, rule)


def validate_selected_clusters(preset: str, starters: tuple[int, ...]) -> None:
    for map_key, clusters in selected_testing_clusters(preset).items():
        for cluster in clusters:
            requirements = tuple(cluster["requiredWeaknesses"])
            _selected_general_access_rule(requirements, 1, starters)
            _validate_selected_cluster_route(requirements, starters,
                                             f"{map_key} cluster {cluster['clusterIndex']}")


def _cluster_access_rule(required_weaknesses: tuple[str, ...], player: int,
                         factions: tuple[str, ...] = BASE_FACTIONS, general: str | None = None):
    if not required_weaknesses or any(weakness not in WEAKNESS_TO_ITEMS for weakness in required_weaknesses):
        raise ValueError("Cluster rules require known, non-empty weaknesses")
    if len(set(required_weaknesses)) != len(required_weaknesses):
        raise ValueError("Cluster rules require distinct weaknesses; duplicates cannot count as coverage")
    if not factions or any(faction not in BASE_FACTIONS for faction in factions):
        raise ValueError("Cluster production routes require known base factions")

    def rule(state) -> bool:
        # A single route must cover the whole cluster. Never combine China-only
        # tech with a USA/GLA answer to another weakness. Legacy fixtures use base
        # routes; explicit seeds pass verified general scope and never inherit it.
        return any(all(any(
            (general is None and state.has(item, player)) if item == "Upgrade Radar"
            else can_use_unit_item(state, player, item, faction, general)
            for item in WEAKNESS_TO_ITEMS[weakness]
        ) for weakness in required_weaknesses) for faction in factions)

    return rule


def _selected_general_access_rule(required_weaknesses: tuple[str, ...], player: int, starters):
    selected = validate_starter_generals(starters)
    routes = tuple(_cluster_access_rule(required_weaknesses, player,
                                       (GENERAL_FACTIONS[index],), GENERAL_KEYS[index]) for index in selected)
    return lambda state: any(route(state) for route in routes)


def _validate_selected_cluster_route(requirements: tuple[str, ...], starters, context: str) -> None:
    missing_by_general = []
    for index in validate_starter_generals(starters):
        faction, general = GENERAL_FACTIONS[index], GENERAL_KEYS[index]
        missing = [requirement for requirement in requirements if not any(
            has_unit_route(item, faction, general) for item in WEAKNESS_TO_ITEMS.get(requirement, ())
        )]
        if not missing:
            return
        missing_by_general.append(f"{general} lacks {', '.join(missing)}")
    raise ValueError(f"Selected generals cannot satisfy {context} on one route: " + "; ".join(missing_by_general))
