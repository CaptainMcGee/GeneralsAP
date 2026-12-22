"""Logic Foundry import helpers for the Generals: Zero Hour AP world.

This module is intentionally free of Archipelago imports so it can be tested from
the GeneralsAP repo before the overlay is materialized into an AP checkout.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping


REPO_ROOT = Path(__file__).resolve().parents[5]
DEFAULT_SOURCE_PATH = REPO_ROOT / "Data" / "Archipelago" / "logic_foundry_ap_world_import.json"
DEFAULT_TIER_SCALING_PATH = REPO_ROOT / "Data" / "Archipelago" / "cluster_tier_scaling.json"

YamlMode = str
StateHas = Callable[[str, int], bool]
MissionGateRule = Callable[[Any, str, "Route"], bool]
AbstractGroupRule = Callable[[Iterable[str]], bool]

# Shared route names for player rules and enemy mission variant selection.
GENERAL_ROUTES = {
    "usa": ("USA", None), "air_force": ("USA", "Air Force"),
    "laser": ("USA", "Laser"), "superweapon": ("USA", "Superweapon"),
    "china": ("China", None), "tank": ("China", "Tank"),
    "nuke": ("China", "Nuke"), "infantry": ("China", "Infantry"),
    "gla": ("GLA", None), "stealth": ("GLA", "Stealth"),
    "toxin": ("GLA", "Toxin"), "demolition": ("GLA", "Demolition"),
}

# Mirror the existing Combat Lab general-roster exclusions, not player purchase
# permissions. A focused parity test keeps this AP-only module independent of
# repository tooling while detecting roster-policy drift.
ENEMY_GENERAL_SIDES = {
    "usa": "America", "air_force": "AmericaAirForceGeneral",
    "laser": "AmericaLaserGeneral", "superweapon": "AmericaSuperWeaponGeneral",
    "china": "China", "tank": "ChinaTankGeneral", "nuke": "ChinaNukeGeneral",
    "infantry": "ChinaInfantryGeneral", "gla": "GLA", "stealth": "GLAStealthGeneral",
    "toxin": "GLAToxinGeneral", "demolition": "GLADemolitionGeneral",
}
ENEMY_DISALLOWED_CORES = {
    "air_force": {"AmericaTankCrusader", "AmericaTankPaladin"},
    "laser": {"AmericaTankPaladin", "AmericaVehicleTomahawk"},
    "superweapon": {"AmericaTankCrusader", "AmericaTankPaladin"},
    "infantry": {"ChinaTankBattleMaster", "ChinaTankOverlord", "ChinaTankOverlordBattleBunker",
                 "ChinaTankOverlordGattlingCannon", "ChinaTankOverlordPropagandaTower"},
    "tank": {"ChinaTankOverlord", "ChinaTankOverlordBattleBunker", "ChinaTankOverlordPropagandaTower",
             "ChinaVehicleInfernoCannon", "ChinaVehicleNukeLauncher"},
    "stealth": {"GLALightTank", "GLATankMarauder", "GLATankScorpion", "GLAVehicleScudLauncher"},
}
ENEMY_DISALLOWED_FAMILIES = {"toxin": {"spawn_GLAInfantryRebel"}}
_GENERAL_PREFIXES = ("AirF_", "Lazr_", "SupW_", "Tank_", "Nuke_", "Infa_",
                     "Demo_", "Slth_", "Chem_", "Toxin_")


@dataclass(frozen=True)
class Route:
    """One concrete army/general route being evaluated by AP logic."""

    faction: str
    general: str | None
    yaml_mode: YamlMode = "general_specific"
    abstract_group_can_field: AbstractGroupRule | None = None
    native_science_has: Callable[[str], bool] | None = None


def general_key(value: str | None) -> str:
    return ''.join(c for c in (value or 'Base').lower() if c.isalnum())


def build_expression_met(node: Mapping[str, Any], state_has: StateHas, player: int,
                         route: Route, starting: set[str]) -> bool:
    if not isinstance(node, Mapping):
        return False
    if 'all' in node:
        return isinstance(node['all'], list) and all(build_expression_met(n, state_has, player, route, starting) for n in node['all'])
    if 'any' in node:
        return isinstance(node['any'], list) and any(build_expression_met(n, state_has, player, route, starting) for n in node['any'])
    if 'item' in node:
        return node['item'] in starting or state_has(node['item'], player)
    if 'science' in node:
        return bool(route.native_science_has and route.native_science_has(node['science']))
    return False


def load_logic_foundry_source(path: Path | None = None) -> dict[str, Any]:
    """Load committed Logic Foundry source JSON."""

    source_path = path or DEFAULT_SOURCE_PATH
    with source_path.open(encoding="utf-8") as handle:
        return json.load(handle)


def load_cluster_tier_scaling(path: Path | None = None) -> dict[str, Any]:
    scaling_path = path or DEFAULT_TIER_SCALING_PATH
    with scaling_path.open(encoding="utf-8") as handle:
        return json.load(handle)


def validate_logic_foundry_source(source: Mapping[str, Any]) -> None:
    """Fail fast when AP world input is not the tested Foundry contract."""

    if source.get("kind") != "generalsap_logic_foundry_ap_world_import":
        raise ValueError("Logic Foundry source kind mismatch.")
    if source.get('schemaVersion') not in (2, 3):
        raise ValueError('Unsupported Logic Foundry source schema.')
    if (source.get('schemaVersion') == 3) != ('missionAlternatives' in source):
        raise ValueError('Mission alternatives require schema 3.')
    if source.get('schemaVersion') == 3 and source.get('apCompatibility', {}).get('slotDataVersion') != 3:
        raise ValueError('Mission alternatives require slot version 3.')
    if source.get("validationSummary", {}).get("blocker") != 0:
        raise ValueError("Logic Foundry source has blocker validation issues.")
    semantics = source.get("importSemantics", {})
    if semantics.get("sourceOfTruth") != "clusters[].authoredRequirements.requiredWeaknessTagIds":
        raise ValueError("Logic Foundry source must use authored cluster requirements.")
    if "CollectionState" not in semantics.get("routePolicy", ""):
        raise ValueError("Logic Foundry source routePolicy must mention CollectionState.")
    if "allRequiredItemIds" not in semantics.get("productionPolicy", ""):
        raise ValueError("Logic Foundry source productionPolicy must mention allRequiredItemIds.")
    if source.get('buildFactsVersion') != 1:
        raise ValueError('Regenerate native build facts before importing this source into AP.')
    def validate_requirement(node, depth=0):
        if not isinstance(node, Mapping) or depth > 32 or len(node) != 1:
            raise ValueError('Invalid native build requirement.')
        key = next(iter(node))
        if key in {'all', 'any'}:
            if not isinstance(node[key], list) or len(node[key]) > 1000:
                raise ValueError('Invalid native build options.')
            for child in node[key]:
                validate_requirement(child, depth + 1)
        elif key not in {'item', 'science', 'unresolved'} or not isinstance(node[key], str) or not node[key]:
            raise ValueError('Unknown native build requirement.')
    for unit in source.get('unitBuildRules', []):
        facts = unit.get('sourceBuildFacts')
        if not isinstance(facts, Mapping) or facts.get('schemaVersion') != 1 or facts.get('status') not in {'verified', 'unavailable'}:
            raise ValueError('Unit has no valid native build facts: ' + str(unit.get('unitId')))
        if type(facts.get('alwaysUnlocked')) is not bool:
            raise ValueError('Invalid native starting availability.')
        paths = facts.get('paths')
        if not isinstance(paths, list) or (facts['status'] == 'verified') != bool(paths):
            raise ValueError('Inconsistent native build availability.')
        for path in paths:
            if not isinstance(path, Mapping) or any(not isinstance(path.get(k), str) or not path[k] for k in ('general', 'producer')):
                raise ValueError('Missing native producer or general.')
            validate_requirement(path.get('requirements'))
        if not isinstance(facts.get('startingItemIds'), list) or any(not isinstance(item, str) or not item for item in facts['startingItemIds']):
            raise ValueError('Invalid native starting items.')
    if source.get('schemaVersion') == 3:
        validate_mission_alternatives(source, validate_requirement)
    item_name_to_id(source)  # Validate explicit IDs before constructing a world.


def validate_mission_alternatives(source, validate_requirement):
    alternatives = source.get('missionAlternatives')
    if not isinstance(alternatives, list) or len(alternatives) > 10000:
        raise ValueError('Invalid mission alternatives.')
    units = unit_rules_by_id(source)
    item_ids = set(all_required_item_names(source))
    sciences = set()
    for unit in units.values():
        item_ids.update(unit.get('sourceBuildFacts', {}).get('startingItemIds', []))
    for facility in source.get('productionFacilities', []):
        item_ids.update(facility.get('requiredItemIds', []))
    def collect(node):
        if 'science' in node:
            sciences.add(node['science'])
        for op in ('all', 'any'):
            for child in node.get(op, []):
                collect(child)
    for unit in units.values():
        for path in unit.get('sourceBuildFacts', {}).get('paths', []):
            collect(path['requirements'])
    def known_requirement(node):
        validate_requirement(node)
        if ('item' in node and node['item'] not in item_ids
                or 'science' in node and node['science'] not in sciences):
            raise ValueError('Unknown mission requirement item or science.')
        for op in ('all', 'any'):
            for child in node.get(op, []):
                known_requirement(child)
    maps = {mission.get('mapKey', mission['id']) for mission in source.get('missions', [])}
    seen = set()
    for row in alternatives:
        fields = {'id', 'label', 'mapKey', 'playerGeneral', 'stage', 'unitIds', 'requirements', 'evidence', 'reviewState'}
        if not isinstance(row, Mapping) or set(row) != fields:
            raise ValueError('Unsupported or missing mission alternative field.')
        if any(not isinstance(row.get(key), str) or not row[key].strip() for key in ('id', 'label', 'mapKey', 'playerGeneral')):
            raise ValueError('Mission alternative requires nonempty text.')
        if not isinstance(row, Mapping) or not isinstance(row.get('id'), str) or not row['id'] or row['id'] in seen:
            raise ValueError('Invalid or duplicate mission alternative identity.')
        seen.add(row['id'])
        if (row.get('mapKey') not in maps
                or general_key(row.get('playerGeneral')) not in {general_key(pair[1]) for pair in GENERAL_ROUTES.values()}
                or row.get('stage') not in ('opening', 'hold', 'win')
                or row.get('reviewState') not in ('proposed', 'reviewed')):
            raise ValueError('Invalid mission alternative route or stage.')
        ids = row.get('unitIds')
        if not isinstance(ids, list) or not ids or len(ids) != len(set(ids)) or any(uid not in units for uid in ids):
            raise ValueError('Mission alternative needs unique known units.')
        pair = next(pair for pair in GENERAL_ROUTES.values() if general_key(pair[1]) == general_key(row['playerGeneral']) and (row.get('faction') is None or pair[0] == row.get('faction')))
        route = Route(*pair)
        if any(not units[uid].get('sourceBuildFacts') or not unit_matches_route(units[uid], route) for uid in ids):
            raise ValueError('Mission alternative unit lacks legal same-general source path.')
        evidence = row.get('evidence')
        if (not isinstance(evidence, Mapping) or set(evidence) != {'basis', 'sourceRefs', 'assumptions', 'unresolved'}
                or evidence.get('basis') not in ('observed', 'source_backed', 'reviewed_estimate')):
            raise ValueError('Invalid mission alternative evidence.')
        for key in ('sourceRefs', 'assumptions', 'unresolved'):
            if (not isinstance(evidence.get(key), list) or len(evidence[key]) > 1000
                    or any(not isinstance(value, str) or not value.strip() for value in evidence[key])):
                raise ValueError('Invalid mission alternative evidence notes.')
        if not evidence['sourceRefs']:
            raise ValueError('Mission evidence needs a source reference.')
        known_requirement(row.get('requirements'))


def mission_alternative_access(source, map_key, stage, route, state_has, player):
    """Reviewed playtest estimates only; native build requirements fail closed."""
    if source.get('schemaVersion') != 3:
        return False
    units = unit_rules_by_id(source)
    for row in source.get('missionAlternatives', []):
        if (row.get('reviewState') != 'reviewed' or row.get('mapKey') != map_key
                or row.get('stage') != stage or general_key(row.get('playerGeneral')) != general_key(route.general)
                or (row.get('faction') is not None and row.get('faction') != route.faction)):
            continue
        if (row.get('unitIds') and all(uid in units and unit_buildable(state_has, player, units[uid], route)
                                     for uid in row['unitIds'])
                and build_expression_met(row.get('requirements', {}), state_has, player, route, set())):
            return True
    return False


def unit_rules_by_id(source: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    return {rule["unitId"]: rule for rule in source.get("unitBuildRules", [])}


def player_groups(source: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    return list(source.get("playerUnitGroups", []))


def cluster_rules(source: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    return list(source.get("clusterAccessRules", []))


def unit_matches_route(unit_rule: Mapping[str, Any], route: Route) -> bool:
    """Check route legality without checking AP item ownership."""

    facts = unit_rule.get('sourceBuildFacts')
    if facts is not None:
        if (facts.get('status') != 'verified' or unit_rule.get('faction') != route.faction
                or not any(general_key(p['general']) == general_key(route.general) for p in facts.get('paths', []))):
            return False
        if route.yaml_mode in {'general_specific', 'faction_shared'}:
            return True
        return bool(route.yaml_mode == 'abstract_shared' and route.abstract_group_can_field
                    and route.abstract_group_can_field(unit_rule.get('sourceUnlockGroupIds', [])))
    if route.yaml_mode in {"general_specific", "faction_shared"}:
        if unit_rule.get("faction") != route.faction:
            return False
        unit_general = unit_rule.get("general")
        return general_key(unit_general) == general_key(route.general)

    if route.yaml_mode == "abstract_shared":
        if route.abstract_group_can_field is None:
            return False
        return route.abstract_group_can_field(unit_rule.get("sourceUnlockGroupIds", []))

    return False


def unit_buildable(
    state_has: StateHas,
    player: int,
    unit_rule: Mapping[str, Any],
    route: Route,
) -> bool:
    """A unit counts only when route can field it and every AP item is owned."""

    facts = unit_rule.get('sourceBuildFacts')
    starting = set(facts.get('startingItemIds', [])) if facts else set()
    required = unit_rule.get('allRequiredItemIds', [])
    if facts and facts.get('alwaysUnlocked'):
        required = [name for name in required if name not in unit_rule.get('sourceUnlockGroupIds', [])]
    return (
        unit_matches_route(unit_rule, route)
        and all(item_id in starting or state_has(item_id, player) for item_id in required)
        and (facts is None or any(general_key(p['general']) == general_key(route.general)
             and build_expression_met(p['requirements'], state_has, player, route, starting)
             for p in facts.get('paths', [])))
    )


def weakness_covered(
    state_has: StateHas,
    player: int,
    source: Mapping[str, Any],
    weakness_id: str,
    route: Route,
    *,
    can_field=unit_buildable,
) -> bool:
    """Return True when a concrete player unit group covers one authored weakness."""

    units = unit_rules_by_id(source)
    groups = player_groups(source)
    tags = {tag["id"]: tag for tag in source.get("clusterWeaknessTags", [])}

    def covered(tag_id: str, seen: frozenset[str]) -> bool:
        # Authored direct answers still require an actually buildable route unit.
        for group in groups:
            if tag_id in group.get("coveredWeaknessTagIds", []):
                if any(unit_id in units and can_field(state_has, player, units[unit_id], route)
                       for unit_id in group.get("unitIds", [])):
                    return True
        if tag_id in seen:
            return False
        combo = tags.get(tag_id, {}).get("comboRule", {})
        required = combo.get("requiredWeaknessTagIds")
        # Only the explicit exported direct-or-all contract composes answers.
        return bool(combo.get("mode") == "direct_or_all"
                    and isinstance(required, list) and required
                    and all(isinstance(value, str) and value in tags
                            and covered(value, seen | {tag_id}) for value in required))

    return covered(weakness_id, frozenset())


def cluster_local_access(
    state_has: StateHas,
    player: int,
    source: Mapping[str, Any],
    cluster_rule: Mapping[str, Any],
    route: Route,
    *,
    can_field=unit_buildable,
) -> bool:
    """Cluster-local rule: every authored weakness must be covered."""

    return all(
        weakness_covered(state_has, player, source, weakness_id, route, can_field=can_field)
        for weakness_id in cluster_rule.get("authoredWeaknessTagIds", [])
    )


def cluster_access(
    state: Any,
    state_has: StateHas,
    player: int,
    source: Mapping[str, Any],
    cluster_rule: Mapping[str, Any],
    route: Route,
    mission_hold: MissionGateRule | None = None,
    mission_win: MissionGateRule | None = None,
    special_mission_rule: MissionGateRule | None = None,
) -> bool:
    """Final cluster access. Mission Hold/Win stays separate from weakness coverage."""

    if not cluster_local_access(state_has, player, source, cluster_rule, route):
        return False

    gate = cluster_rule.get("gate")
    mission_id = cluster_rule.get("missionId", "")
    if gate == "none":
        return True
    if gate == "mission_hold":
        return bool(mission_hold and mission_hold(state, mission_id, route))
    if gate in {"mission_win", "mission_defeat"}:
        return bool(mission_win and mission_win(state, mission_id, route))
    return bool(special_mission_rule and special_mission_rule(state, mission_id, route))


def all_required_item_names(source: Mapping[str, Any]) -> list[str]:
    """All AP item names needed by imported unit rules plus medals and Victory."""

    names: set[str] = {"Victory"}
    for mission in source.get("missions", []):
        medal = mission.get("victoryMedalItemName")
        if medal:
            names.add(medal)
    for rule in source.get("unitBuildRules", []):
        names.update(rule.get("allRequiredItemIds", []))
        def collect(node):
            if 'item' in node:
                names.add(node['item'])
            for key in ('all', 'any'):
                for child in node.get(key, []):
                    collect(child)
        for path in rule.get('sourceBuildFacts', {}).get('paths', []):
            collect(path['requirements'])
    return sorted(names)


def item_name_to_id(source: Mapping[str, Any]) -> dict[str, int | None]:
    """Stable item table for alpha grouped source.

    Medal item IDs come from the Foundry/AP contract. Other items are assigned a
    deterministic range above the reserved medal offset. Victory is an event item.
    """

    base = int(source.get("apCompatibility", {}).get("itemIdBase", 270100000))
    medal_names = source.get("apCompatibility", {}).get("victoryMedalItemNames", {})
    medal_id_by_name = {
        mission["victoryMedalItemName"]: mission["victoryMedalItemId"]
        for mission in source.get("missions", [])
        if mission.get("victoryMedalItemName") and mission.get("victoryMedalItemId")
    }

    table: dict[str, int | None] = {"Victory": None}
    for name in sorted(medal_names.values()):
        table[name] = medal_id_by_name[name]

    next_id = base + 1000
    declared = source.get('apImportItemIds', {})
    used = set(table.values())
    for name, code in declared.items():
        if name not in table:
            if type(code) is not int or code < base + 1000 or code in used:
                raise ValueError('Invalid or duplicate declared item ID: ' + name)
            table[name] = code
            used.add(code)
    for name in all_required_item_names(source):
        if name in table:
            continue
        while next_id in used:
            next_id += 1
        table[name] = next_id
        used.add(next_id)
        next_id += 1
    return table


def mission_location_name(mission: Mapping[str, Any]) -> str:
    return f"Mission: {mission['displayName']} Victory"


def cluster_unit_location_name(cluster_rule: Mapping[str, Any], unit_index: int) -> str:
    return f"Cluster: {cluster_rule['label']} Unit {unit_index + 1}"


def location_name_to_id(source: Mapping[str, Any]) -> dict[str, int]:
    """Stable mission and per-cluster-unit location table."""

    table: dict[str, int] = {}
    for mission in source.get("missions", []):
        table[mission_location_name(mission)] = int(mission["missionVictoryLocationId"])

    cluster_base = int(source.get("apCompatibility", {}).get("clusterUnitBase", 270010000))
    map_slots = source.get("apCompatibility", {}).get("mapSlots", {})
    per_mission_cluster_index: dict[str, int] = {}
    for cluster_rule in cluster_rules(source):
        mission_id = cluster_rule["missionId"]
        cluster_index = per_mission_cluster_index.get(mission_id, 0)
        per_mission_cluster_index[mission_id] = cluster_index + 1
        map_slot = int(map_slots[mission_id])
        for unit_index, _enemy_unit in enumerate(cluster_rule.get("enemyUnits", [])):
            location_id = cluster_base + (map_slot * 10000) + (cluster_index * 100) + (unit_index + 1)
            table[cluster_unit_location_name(cluster_rule, unit_index)] = location_id
    return table


def defender_template(source: Mapping[str, Any], mission: Mapping[str, Any],
                      cluster: Mapping[str, Any], enemy: Mapping[str, Any], *,
                      runtime_object_sides: Mapping[str, str] | None = None) -> str:
    """Resolve authored candidates using native identity and enemy roster policy.

    runtime_object_sides is an optional caller-supplied mapping read from loaded
    native Object definitions, never inferred from a name or build-button absence.
    Without it, an existing verified general build path is sufficient evidence;
    script-only identities remain unknown, not universally forbidden.
    """
    context = mission.get("mapKey", mission["id"])
    route = GENERAL_ROUTES.get(context)
    description = f"camp {cluster['clusterId']}, enemy {enemy.get('enemyUnitId', '')}, mission {context}"
    if route is None:
        raise ValueError(f"No verified enemy general context for {description}")
    if enemy.get("enemyUnitId") in ENEMY_DISALLOWED_FAMILIES.get(context, set()):
        raise ValueError(f"Excluded enemy family for {description}")
    faction, general = route
    candidates = set(enemy.get("engineTemplateIds", []))
    matches: set[str] = set()
    for unit in source.get("unitBuildRules", []):
        facts = unit.get("sourceBuildFacts") or {}
        if (unit.get("faction") != faction
                or general_key(unit.get("general")) != general_key(general)
                or not candidates.intersection(unit.get("gameCodeLabels", []))):
            continue
        label = facts.get("engineLabel")
        if not isinstance(label, str) or not label:
            continue
        core = next((label[len(p):] for p in _GENERAL_PREFIXES if label.startswith(p)), label)
        if core in ENEMY_DISALLOWED_CORES.get(context, set()):
            continue
        # Native Side evidence can prove scripted spawn identity without a build
        # button. If supplied, it takes precedence over inferred production proof.
        if runtime_object_sides is not None and label in runtime_object_sides:
            matching_native = runtime_object_sides[label] == ENEMY_GENERAL_SIDES[context]
        else:
            matching_native = facts.get("status") == "verified" and any(
                general_key(path.get("general")) == general_key(general)
                for path in facts.get("paths", []))
        if matching_native:
            matches.add(label)
    if len(matches) != 1:
        reason = "No verified matching variant" if not matches else "Ambiguous matching variants"
        raise ValueError(f"{reason} for {description}: {sorted(matches)}")
    return next(iter(matches))


def runtime_slot_maps(
    source: Mapping[str, Any],
    *,
    game_difficulty: str = "medium",
    scaling_source: Mapping[str, Any] | None = None,
    runtime_object_sides: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Build slot maps; optional native Side facts prove script-only identities.

    This does not load game files or establish runtime spawn success. Native
    evidence must be supplied by the caller; missing facts are not guessed.
    """

    scaling_source = scaling_source or load_cluster_tier_scaling()
    difficulty_table = scaling_source.get("gameDifficulty", {}).get(game_difficulty)
    if not difficulty_table:
        raise ValueError(f"Missing cluster tier scaling for game_difficulty={game_difficulty}")

    location_ids = location_name_to_id(source)
    clusters_by_mission: dict[str, list[Mapping[str, Any]]] = {}
    for cluster_rule in cluster_rules(source):
        clusters_by_mission.setdefault(cluster_rule["missionId"], []).append(cluster_rule)

    maps: dict[str, Any] = {}
    for mission in source.get("missions", []):
        mission_id = mission["id"]
        map_key = mission.get("mapKey", mission_id)
        map_clusters: list[dict[str, Any]] = []

        for cluster_index, cluster_rule in enumerate(clusters_by_mission.get(mission_id, [])):
            tier = cluster_rule.get("tier") or "medium"
            tier_scaling = difficulty_table.get(tier, difficulty_table["medium"])
            cluster_key = f"c{cluster_index:02d}"
            unit_entries: list[dict[str, Any]] = []

            for unit_index, enemy_unit in enumerate(cluster_rule.get("enemyUnits", [])):
                engine_templates = list(enemy_unit.get("engineTemplateIds", []))
                unit_key = f"u{unit_index + 1:02d}"
                unit_entries.append(
                    {
                        "unitKey": unit_key,
                        "runtimeKey": f"cluster.{map_key}.{cluster_key}.{unit_key}",
                        "apLocationId": location_ids[cluster_unit_location_name(cluster_rule, unit_index)],
                        "enemyUnitId": enemy_unit.get("enemyUnitId", ""),
                        "defenderTemplate": defender_template(source, mission, cluster_rule, enemy_unit,
                                                              runtime_object_sides=runtime_object_sides),
                        "defenderTemplates": engine_templates,
                        "count": int(enemy_unit.get("count", 1)),
                        "role": enemy_unit.get("role", "core"),
                    }
                )

            map_clusters.append(
                {
                    "clusterId": cluster_rule["clusterId"],
                    "clusterKey": cluster_key,
                    "label": cluster_rule.get("label", cluster_rule["clusterId"]),
                    "tier": tier,
                    "gate": cluster_rule.get("gate", "none"),
                    "clusterClass": cluster_rule.get("clusterClass", "authored"),
                    "primaryRequirement": (cluster_rule.get("authoredWeaknessTagIds") or [""])[0],
                    "authoredWeaknessTagIds": list(cluster_rule.get("authoredWeaknessTagIds", [])),
                    "missionConditionIds": list(cluster_rule.get("missionConditionIds", [])),
                    "tierScaling": {
                        "hpMult": float(tier_scaling["hpMult"]),
                        "dmgMult": float(tier_scaling["dmgMult"]),
                        "veterancyRank": int(tier_scaling["veterancyRank"]),
                    },
                    "units": unit_entries,
                }
            )

        maps[map_key] = {
            "mapSlot": int(mission["mapSlot"]),
            "engineMapName": mission.get("engineMapName", ""),
            "missionVictory": {
                "runtimeKey": mission["missionVictoryRuntimeKey"],
                "apLocationId": int(mission["missionVictoryLocationId"]),
            },
            "missionGate": {
                "statusModel": "hold_win_v1",
                "hold": {
                    "requirements": list(mission.get("holdConditionIds", [])),
                    "startingMoneyFloor": "none",
                    "productionFloor": "none",
                },
                "win": {
                    "requirements": list(mission.get("winConditionIds", [])),
                    "startingMoneyFloor": "none",
                    "productionFloor": "none",
                },
            },
            "clusters": map_clusters,
        }

    return maps


def boss_access(state_has: StateHas, player: int, source: Mapping[str, Any]) -> bool:
    """China Boss unlock: all seven shuffled General Medal items."""

    return all(state_has(item_name, player) for item_name in source.get("worldGoal", {}).get("requiredMedalItemNames", []))


def completion_condition(state_has: StateHas, player: int, source: Mapping[str, Any]) -> bool:
    return state_has(source.get("worldGoal", {}).get("finalVictoryEventName", "Victory"), player)
