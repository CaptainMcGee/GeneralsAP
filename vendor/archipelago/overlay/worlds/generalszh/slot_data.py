from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from typing import Any

from .constants import (
    CAPTURED_BUILDING_BASE,
    CLUSTER_UNIT_BASE,
    LOGIC_MODEL,
    MAP_SLOTS,
    SLOT_DATA_VERSION,
    SUPPLY_PILE_BASE,
    build_slot_data_shell,
    captured_building_location_id,
    captured_building_runtime_key,
    cluster_runtime_key,
    cluster_unit_location_id,
    mission_runtime_key,
    mission_victory_location_id,
    supply_pile_location_id,
    supply_pile_runtime_key,
)
from .testing_catalog import (
    ALLOWED_CLUSTER_CLASSES,
    ALLOWED_MISSION_GATES,
    ALLOWED_TIERS,
    ALLOWED_WEAKNESSES,
    TIER_SCALING,
    selected_testing_clusters,
)
from .content_framework import economy_effects_slot_data
from .production import validate_starter_generals

FLOORS = ("none", "low", "medium", "high")
FUTURE_LOCATION_FAMILY_FIELDS = ("capturedBuildings", "supplyPileThresholds")


class SlotDataValidationError(ValueError):
    pass


def canonical_slot_data_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def slot_data_sha256(payload: dict[str, Any]) -> str:
    digest = hashlib.sha256(canonical_slot_data_json(payload).encode("utf-8")).hexdigest()
    return f"sha256:{digest}"


def build_testing_slot_data(
    seed_id: str,
    slot_name: str,
    session_nonce: str,
    unlock_preset: str = "default",
    starter_generals: tuple[int, ...] | None = None,
) -> dict[str, Any]:
    payload = build_slot_data_shell(
        seed_id=seed_id,
        slot_name=slot_name,
        session_nonce=session_nonce,
        unlock_preset=unlock_preset,
    )
    selected = selected_testing_clusters(unlock_preset)
    payload["economyItemEffects"] = economy_effects_slot_data()
    if starter_generals is not None:
        payload["starterGenerals"] = list(validate_starter_generals(starter_generals))

    for map_key, clusters in selected.items():
        map_payload = payload["maps"][map_key]
        map_payload["clusters"] = [
            _cluster_to_slot_data(map_key, cluster)
            for cluster in clusters
        ]

    validate_production_slot_data(payload)
    return payload


def add_catalog_location_records(payload: dict[str, Any], records: list[dict[str, Any]]) -> dict[str, Any]:
    """Add selected future location-family records to slot data without enabling default catalog content."""
    for record in records:
        family = record.get("family")
        map_key = str(record.get("mapKey", ""))
        _require(map_key in MAP_SLOTS, f"catalog record has invalid mapKey: {map_key}")
        map_payload = payload["maps"][map_key]
        if family == "captured_building":
            map_payload["capturedBuildings"].append(_captured_building_to_slot_data(map_key, record))
        elif family == "supply_pile_threshold":
            map_payload["supplyPileThresholds"].append(_supply_pile_threshold_to_slot_data(map_key, record))
        else:
            raise SlotDataValidationError(f"Unknown catalog location family: {family!r}")

    validate_slot_data(payload)
    return payload


def _captured_building_to_slot_data(map_key: str, record: dict[str, Any]) -> dict[str, Any]:
    building_index = int(record["sourceIndex"])
    return _without_none(
        {
            "buildingKey": f"b{building_index:03d}",
            "runtimeKey": captured_building_runtime_key(map_key, building_index),
            "apLocationId": captured_building_location_id(map_key, building_index),
            "label": record["label"],
            "template": record.get("template"),
            "position": deepcopy(record.get("position")),
            "sphere": record.get("sphere"),
            "authorStatus": record.get("authorStatus"),
        }
    )


def _supply_pile_threshold_to_slot_data(map_key: str, record: dict[str, Any]) -> dict[str, Any]:
    pile_index = int(record["sourceIndex"])
    threshold_index = int(record["thresholdIndex"])
    return _without_none(
        {
            "pileKey": f"p{pile_index:02d}",
            "thresholdKey": f"t{threshold_index:02d}",
            "runtimeKey": supply_pile_runtime_key(map_key, pile_index, threshold_index),
            "apLocationId": supply_pile_location_id(map_key, pile_index, threshold_index),
            "label": record["label"],
            "template": record.get("template"),
            "position": deepcopy(record.get("position")),
            "sphere": record.get("sphere"),
            "authorStatus": record.get("authorStatus"),
            "startingAmount": record.get("startingAmount"),
            "amountCollected": record.get("amountCollected"),
            "fractionCollected": record.get("fractionCollected"),
        }
    )


def _cluster_to_slot_data(map_key: str, cluster: dict[str, Any]) -> dict[str, Any]:
    cluster_index = int(cluster["clusterIndex"])
    cluster_key = f"c{cluster_index:02d}"
    requirements = list(cluster["requiredWeaknesses"])
    units = []
    for unit in cluster["units"]:
        unit_index = int(unit["unitIndex"])
        unit_key = f"u{unit_index:02d}"
        units.append(
            {
                "unitKey": unit_key,
                "runtimeKey": cluster_runtime_key(map_key, cluster_index, unit_index),
                "apLocationId": cluster_unit_location_id(map_key, cluster_index, unit_index),
                "defenderTemplate": unit["defenderTemplate"],
                "displayName": unit.get("displayName", unit["defenderTemplate"]),
            }
        )

    return {
        "clusterKey": cluster_key,
        "label": cluster["label"],
        "tier": cluster["tier"],
        "clusterClass": cluster["clusterClass"],
        "primaryRequirement": requirements[0],
        "requiredWeaknesses": requirements,
        "yellowRequirement": cluster.get("yellowRequirement"),
        "requiredMissionGate": cluster.get("requiredMissionGate", "none"),
        "center": deepcopy(cluster["center"]),
        "tierScaling": deepcopy(TIER_SCALING[cluster["tier"]]),
        "units": units,
    }


def runtime_key_to_location_id(payload: dict[str, Any]) -> dict[str, int]:
    validate_slot_data(payload)
    mapping: dict[str, int] = {}
    for map_payload in payload["maps"].values():
        mission = map_payload["missionVictory"]
        mapping[mission["runtimeKey"]] = int(mission["apLocationId"])
        for pgv in map_payload.get("perGeneralVictories", []):
            mapping[pgv["runtimeKey"]] = int(pgv["apLocationId"])
        for cluster in map_payload["clusters"]:
            if cluster.get("clearRuntimeKey") and cluster.get("clearApLocationId") is not None:
                mapping[cluster["clearRuntimeKey"]] = int(cluster["clearApLocationId"])
            for pentry in (cluster.get("pairChecks") or {}).values():
                if pentry.get("clearRuntimeKey") and pentry.get("clearApLocationId") is not None:
                    mapping[pentry["clearRuntimeKey"]] = int(pentry["clearApLocationId"])
                for punit in pentry.get("units", []):
                    mapping[punit["runtimeKey"]] = int(punit["apLocationId"])
            for unit in cluster["units"]:
                mapping[unit["runtimeKey"]] = int(unit["apLocationId"])
        for captured in map_payload.get("capturedBuildings", []):
            mapping[captured["runtimeKey"]] = int(captured["apLocationId"])
        for threshold in map_payload.get("supplyPileThresholds", []):
            mapping[threshold["runtimeKey"]] = int(threshold["apLocationId"])
    return mapping


def translate_runtime_checks(payload: dict[str, Any], runtime_keys: list[str]) -> list[int]:
    mapping = runtime_key_to_location_id(payload)
    translated: list[int] = []
    missing: list[str] = []
    for runtime_key in runtime_keys:
        if runtime_key not in mapping:
            missing.append(runtime_key)
        else:
            translated.append(mapping[runtime_key])
    if missing:
        raise SlotDataValidationError(f"Unknown runtime check key(s): {', '.join(sorted(missing))}")
    return sorted(set(translated))


def validate_slot_data(payload: dict[str, Any]) -> list[str]:
    warnings: list[str] = []
    _require(payload.get("version") == SLOT_DATA_VERSION, "invalid slot-data version")
    _require(payload.get("logicModel") == LOGIC_MODEL, "invalid logic model")
    if "starterGenerals" in payload:
        _require(isinstance(payload["starterGenerals"], list), "starterGenerals must be an array")
        try:
            validate_starter_generals(payload["starterGenerals"])
        except ValueError as exc:
            raise SlotDataValidationError(str(exc)) from exc
    _validate_economy_item_effects(payload.get("economyItemEffects"))
    _require(set(payload.get("maps", {})) == set(MAP_SLOTS), "maps must match canonical map keys")

    seen_ids: set[int] = set()
    seen_keys: set[str] = set()

    for map_key, expected_slot in MAP_SLOTS.items():
        map_payload = payload["maps"][map_key]
        _require(map_payload.get("mapSlot") == expected_slot, f"{map_key}: bad mapSlot")
        _validate_mission(map_key, map_payload, seen_ids, seen_keys, warnings)
        clusters = map_payload.get("clusters", [])
        captured_buildings = map_payload.get("capturedBuildings", [])
        supply_thresholds = map_payload.get("supplyPileThresholds", [])
        _require(isinstance(clusters, list), f"{map_key}: clusters must be a list")
        _require(isinstance(captured_buildings, list), f"{map_key}: capturedBuildings must be a list")
        _require(isinstance(supply_thresholds, list), f"{map_key}: supplyPileThresholds must be a list")
        for cluster in clusters:
            _validate_cluster(map_key, cluster, seen_ids, seen_keys)
        for captured in captured_buildings:
            _validate_captured_building(map_key, captured, seen_ids, seen_keys)
        for threshold in supply_thresholds:
            _validate_supply_pile_threshold(map_key, threshold, seen_ids, seen_keys)

    return warnings


def validate_production_slot_data(payload: dict[str, Any]) -> list[str]:
    """Validate slot data that may be emitted by fill_slot_data today.

    Future location families can be translated in tests, but production seeds must
    not select them until runtime completion and persistence support exists.
    """
    warnings = validate_slot_data(payload)
    assert_no_selected_future_locations(payload)
    return warnings


def _validate_economy_item_effects(value: Any) -> None:
    _require(isinstance(value, dict), "economyItemEffects must be an object")
    starting_money = value.get("Progressive Starting Money")
    production = value.get("Progressive Production")
    _require(isinstance(starting_money, dict), "missing Progressive Starting Money economy effect")
    _require(isinstance(production, dict), "missing Progressive Production economy effect")
    _require(starting_money.get("runtimeField") == "startingCashBonus", "bad starting money runtime field")
    _require(starting_money.get("classificationPolicy") == "useful_until_mission_logic_uses_it", "bad starting money classification policy")
    _require(int(starting_money.get("amountPerItem", 0)) > 0, "bad starting money amountPerItem")
    _require(production.get("runtimeField") == "productionMultiplier", "bad production runtime field")
    _require(production.get("classificationPolicy") == "useful_until_mission_logic_uses_it", "bad production classification policy")
    _require(0.0 < float(production.get("multiplierStep", 0.0)) <= 1.0, "bad production multiplierStep")
    _require(float(production.get("maxMultiplier", 0.0)) >= 1.0, "bad production maxMultiplier")


def selected_future_location_count(payload: dict[str, Any]) -> int:
    return sum(
        len(map_payload.get(field, []))
        for map_payload in payload.get("maps", {}).values()
        for field in FUTURE_LOCATION_FAMILY_FIELDS
    )


def assert_no_selected_future_locations(payload: dict[str, Any]) -> None:
    tech_enabled = bool(payload.get("techBuildingChecksEnabled"))
    disallowed_fields = ("supplyPileThresholds",) if tech_enabled else FUTURE_LOCATION_FAMILY_FIELDS
    selected: list[str] = []
    for map_key, map_payload in payload.get("maps", {}).items():
        for field in disallowed_fields:
            count = len(map_payload.get(field, []))
            if count:
                selected.append(f"{map_key}.{field}={count}")
    if selected:
        raise SlotDataValidationError(
            "future location families are production-disabled until runtime completion/persistence exists: "
            + ", ".join(sorted(selected))
        )


def _validate_mission(
    map_key: str,
    map_payload: dict[str, Any],
    seen_ids: set[int],
    seen_keys: set[str],
    warnings: list[str],
) -> None:
    mission = map_payload.get("missionVictory")
    _require(isinstance(mission, dict), f"{map_key}: missing missionVictory")
    _require(mission.get("runtimeKey") == mission_runtime_key(map_key), f"{map_key}: bad mission runtime key")
    _require(mission.get("apLocationId") == mission_victory_location_id(map_key), f"{map_key}: bad mission AP ID")
    _track_unique(mission["runtimeKey"], mission["apLocationId"], seen_keys, seen_ids)

    gate = map_payload.get("missionGate")
    _require(isinstance(gate, dict), f"{map_key}: missing missionGate")
    _require(gate.get("statusModel") == "hold_win_v1", f"{map_key}: missionGate statusModel drift")
    for stage in ("hold", "win"):
        stage_gate = gate.get(stage)
        _require(isinstance(stage_gate, dict), f"{map_key}: missing {stage} gate")
        requirements = stage_gate.get("requirements")
        _require(isinstance(requirements, list), f"{map_key}: {stage} requirements must be a list")
        _require(all(req in ALLOWED_WEAKNESSES for req in requirements), f"{map_key}: unknown {stage} requirement")
        _require(stage_gate.get("startingMoneyFloor") in FLOORS, f"{map_key}: bad {stage} money floor")
        _require(stage_gate.get("productionFloor") in FLOORS, f"{map_key}: bad {stage} production floor")
    if not gate["hold"]["requirements"] or not gate["win"]["requirements"]:
        warnings.append(f"{map_key}: missionGate requirements empty until mission pass")


def _validate_cluster(
    map_key: str,
    cluster: dict[str, Any],
    seen_ids: set[int],
    seen_keys: set[str],
) -> None:
    tier = cluster.get("tier")
    requirements = cluster.get("requiredWeaknesses")
    gate = cluster.get("requiredMissionGate", "none")
    cluster_key = cluster.get("clusterKey")
    _require(tier in ALLOWED_TIERS, f"{map_key}.{cluster_key}: invalid tier")
    _require(cluster.get("clusterClass") in ALLOWED_CLUSTER_CLASSES, f"{map_key}.{cluster_key}: invalid class")
    _require(gate in ALLOWED_MISSION_GATES, f"{map_key}.{cluster_key}: invalid mission gate")
    _require(isinstance(requirements, list) and requirements, f"{map_key}.{cluster_key}: missing weaknesses")
    _require(all(req in ALLOWED_WEAKNESSES for req in requirements), f"{map_key}.{cluster_key}: unknown weakness")
    _require(len(set(requirements)) == len(requirements), f"{map_key}.{cluster_key}: duplicate weaknesses")
    _require(cluster.get("primaryRequirement") == requirements[0], f"{map_key}.{cluster_key}: primary mismatch")
    _require(isinstance(cluster.get("units"), list) and cluster["units"], f"{map_key}.{cluster_key}: empty units")

    if tier == "easy":
        _require(len(requirements) == 1, f"{map_key}.{cluster_key}: easy must require one weakness")
        _require(gate == "none", f"{map_key}.{cluster_key}: easy must not require Hold/Win")
    elif tier == "medium":
        _require(1 <= len(requirements) <= 2, f"{map_key}.{cluster_key}: medium must require one/two weaknesses")
        _require(gate == "hold", f"{map_key}.{cluster_key}: medium must require Hold")
    elif tier == "hard":
        _require(len(requirements) == 2, f"{map_key}.{cluster_key}: hard must require two weaknesses")
        _require(gate == "win", f"{map_key}.{cluster_key}: hard must require Win")

    cluster_index = int(str(cluster_key).removeprefix("c"))
    for unit in cluster["units"]:
        _require(unit.get("defenderTemplate"), f"{map_key}.{cluster_key}: unit missing defenderTemplate")
        unit_index = int(str(unit["unitKey"]).removeprefix("u"))
        expected_key = cluster_runtime_key(map_key, cluster_index, unit_index)
        expected_id = cluster_unit_location_id(map_key, cluster_index, unit_index)
        _require(unit.get("runtimeKey") == expected_key, f"{map_key}.{cluster_key}: unit runtime key drift")
        _require(unit.get("apLocationId") == expected_id, f"{map_key}.{cluster_key}: unit AP ID drift")
        _require(expected_id >= CLUSTER_UNIT_BASE, f"{map_key}.{cluster_key}: unit AP ID below cluster base")
        _track_unique(expected_key, expected_id, seen_keys, seen_ids)


def _validate_captured_building(
    map_key: str,
    captured: dict[str, Any],
    seen_ids: set[int],
    seen_keys: set[str],
) -> None:
    building_key = captured.get("buildingKey")
    _require(isinstance(building_key, str) and building_key.startswith("b"), f"{map_key}: bad captured building key")
    building_index = _parse_int_suffix(building_key, "b", f"{map_key}: bad captured building key")
    expected_key = captured_building_runtime_key(map_key, building_index)
    expected_id = captured_building_location_id(map_key, building_index)
    _require(captured.get("runtimeKey") == expected_key, f"{map_key}.{building_key}: captured building runtime key drift")
    _require(captured.get("apLocationId") == expected_id, f"{map_key}.{building_key}: captured building AP ID drift")
    _require(expected_id >= CAPTURED_BUILDING_BASE, f"{map_key}.{building_key}: captured building AP ID below base")
    _require(isinstance(captured.get("label"), str) and bool(captured["label"].strip()), f"{map_key}.{building_key}: missing label")
    _track_unique(expected_key, expected_id, seen_keys, seen_ids)


def _validate_supply_pile_threshold(
    map_key: str,
    threshold: dict[str, Any],
    seen_ids: set[int],
    seen_keys: set[str],
) -> None:
    pile_key = threshold.get("pileKey")
    threshold_key = threshold.get("thresholdKey")
    _require(isinstance(pile_key, str) and pile_key.startswith("p"), f"{map_key}: bad supply pile key")
    _require(isinstance(threshold_key, str) and threshold_key.startswith("t"), f"{map_key}.{pile_key}: bad supply threshold key")
    pile_index = _parse_int_suffix(pile_key, "p", f"{map_key}: bad supply pile key")
    threshold_index = _parse_int_suffix(threshold_key, "t", f"{map_key}.{pile_key}: bad supply threshold key")
    expected_key = supply_pile_runtime_key(map_key, pile_index, threshold_index)
    expected_id = supply_pile_location_id(map_key, pile_index, threshold_index)
    _require(threshold.get("runtimeKey") == expected_key, f"{map_key}.{pile_key}.{threshold_key}: supply runtime key drift")
    _require(threshold.get("apLocationId") == expected_id, f"{map_key}.{pile_key}.{threshold_key}: supply AP ID drift")
    _require(expected_id >= SUPPLY_PILE_BASE, f"{map_key}.{pile_key}.{threshold_key}: supply AP ID below base")
    _require(isinstance(threshold.get("label"), str) and bool(threshold["label"].strip()), f"{map_key}.{pile_key}.{threshold_key}: missing label")
    amount = threshold.get("amountCollected")
    fraction = threshold.get("fractionCollected")
    _require(amount is not None or fraction is not None, f"{map_key}.{pile_key}.{threshold_key}: missing threshold amount/fraction")
    if amount is not None:
        _require(isinstance(amount, int) and amount > 0, f"{map_key}.{pile_key}.{threshold_key}: bad amountCollected")
    if fraction is not None:
        _require(isinstance(fraction, (int, float)) and 0 < float(fraction) <= 1, f"{map_key}.{pile_key}.{threshold_key}: bad fractionCollected")
    _track_unique(expected_key, expected_id, seen_keys, seen_ids)


def _track_unique(runtime_key: str, ap_location_id: int, seen_keys: set[str], seen_ids: set[int]) -> None:
    _require(runtime_key not in seen_keys, f"duplicate runtime key: {runtime_key}")
    _require(ap_location_id not in seen_ids, f"duplicate AP location ID: {ap_location_id}")
    seen_keys.add(runtime_key)
    seen_ids.add(ap_location_id)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise SlotDataValidationError(message)


def _without_none(data: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in data.items() if value is not None}


def _parse_int_suffix(value: str, prefix: str, message: str) -> int:
    suffix = value.removeprefix(prefix)
    _require(suffix.isdigit(), message)
    return int(suffix)
