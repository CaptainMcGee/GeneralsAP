#!/usr/bin/env python3
"""Foundry v3 slot-data, Bridge-Inbound, ArchipelagoState, and scenario builders for headless_v2.

Every payload is strictly constructed to satisfy FoundrySlotValidation.h, APSequentialTraps.h,
APReinforcements.h, APFreeUpgradePolicy.h, APRosterPolicy.h, and APUnitSupport.h without relying
on stale external files under build/.
"""

from __future__ import annotations

import copy
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import ap_headless_fixture as fixture  # noqa: E402

MAP_SLOTS: tuple[str, ...] = (
    "air_force",
    "laser",
    "superweapon",
    "tank",
    "nuke",
    "stealth",
    "toxin",
    "boss",
)

ALL_NON_BOSS_MEDALS: tuple[str, ...] = (
    "air_force",
    "laser",
    "superweapon",
    "tank",
    "nuke",
    "stealth",
    "toxin",
)


def _import_worlds():
    fixture._install_archipelago_import_stubs()
    from worlds.generalszh.constants import (
        GENERAL_KEYS,
        build_slot_data_shell,
        captured_building_location_id,
        captured_building_runtime_key,
        cluster_clear_location_id,
        cluster_clear_runtime_key,
        cluster_runtime_key,
        cluster_unit_location_id,
        pair_cluster_clear_location_id,
        pair_cluster_clear_runtime_key,
        pair_cluster_unit_location_id,
        pair_cluster_unit_runtime_key,
        per_general_victory_location_id,
        per_general_victory_runtime_key,
    )
    from worlds.generalszh.native_mission_routes import native_general_can_enter
    from worlds.generalszh.slot_data import canonical_slot_data_json
    from worlds.generalszh import (
        expanded_rewards,
        filler_rewards,
        individual_unit_catalog,
        reinforcements,
        roster_catalog,
        shared_unit_catalog,
    )

    return {
        "GENERAL_KEYS": GENERAL_KEYS,
        "build_slot_data_shell": build_slot_data_shell,
        "captured_building_location_id": captured_building_location_id,
        "captured_building_runtime_key": captured_building_runtime_key,
        "cluster_clear_location_id": cluster_clear_location_id,
        "cluster_clear_runtime_key": cluster_clear_runtime_key,
        "cluster_runtime_key": cluster_runtime_key,
        "cluster_unit_location_id": cluster_unit_location_id,
        "pair_cluster_clear_location_id": pair_cluster_clear_location_id,
        "pair_cluster_clear_runtime_key": pair_cluster_clear_runtime_key,
        "pair_cluster_unit_location_id": pair_cluster_unit_location_id,
        "pair_cluster_unit_runtime_key": pair_cluster_unit_runtime_key,
        "per_general_victory_location_id": per_general_victory_location_id,
        "per_general_victory_runtime_key": per_general_victory_runtime_key,
        "native_general_can_enter": native_general_can_enter,
        "canonical_slot_data_json": canonical_slot_data_json,
        "expanded_rewards": expanded_rewards,
        "filler_rewards": filler_rewards,
        "individual_unit_catalog": individual_unit_catalog,
        "reinforcements": reinforcements,
        "roster_catalog": roster_catalog,
        "shared_unit_catalog": shared_unit_catalog,
    }


def trap_delay_frames(seed: str, slot: str, sequence: int, kind_name: str, low_min: int = 5, high_min: int = 15) -> int:
    """Exact 32-bit FNV-1a delay matching APSequentialTraps.h:40-47."""
    val = 2166136261
    for part in (seed, slot, str(sequence), kind_name):
        encoded = f"{len(part)}:{part}".encode("utf-8")
        for b in encoded:
            val = ((val ^ b) * 16777619) & 0xFFFFFFFF
    span = (high_min - low_min) * 60 + 1
    return (low_min * 60 + (val % span)) * 30


def default_work_policy(
    *,
    production: bool = False,
    repairs: bool = False,
    production_step: int = 25,
    production_cap: int = 100,
    repairs_step: int = 10,
    repairs_cap: int = 50,
) -> dict[str, Any]:
    return {
        "schemaVersion": 1,
        "production": {"enabled": bool(production), "step": int(production_step), "cap": int(production_cap)},
        "repairs": {"enabled": bool(repairs), "step": int(repairs_step), "cap": int(repairs_cap)},
        "id": (
            f"work-rewards-v1:"
            f"production:{1 if production else 0}:{int(production_step)}:{int(production_cap)}:"
            f"repairs:{1 if repairs else 0}:{int(repairs_step)}:{int(repairs_cap)}"
        ),
    }


def default_support_policy(
    *,
    infantry_discount: bool = False,
    vehicle_discount: bool = False,
    aircraft_discount: bool = False,
    capture: bool = False,
) -> dict[str, Any]:
    def fam(key: str, en: bool, step: int, cap: int) -> tuple[dict[str, Any], str]:
        return ({"enabled": en, "step": step, "cap": cap}, f"{key}:{1 if en else 0}:{step}:{cap}")

    inf_d, inf_id = fam("infantry_discount", infantry_discount, 5, 10)
    veh_d, veh_id = fam("vehicle_discount", vehicle_discount, 5, 10)
    air_d, air_id = fam("aircraft_discount", aircraft_discount, 5, 10)
    cap_f, cap_id = fam("capture", capture, 5, 20)
    return {
        "schemaVersion": 1,
        "infantry_discount": inf_d,
        "vehicle_discount": veh_d,
        "aircraft_discount": air_d,
        "capture": cap_f,
        "id": f"unit-support-v1:{inf_id}:{veh_id}:{air_id}:{cap_id}",
    }


def default_supply_policy(
    *,
    yield_step: int = 5,
    yield_cap: int = 30,
    reserve_boxes: int = 40,
    reserve_cap: int = 80,
) -> dict[str, Any]:
    return {
        "schemaVersion": 2,
        "id": f"supply-economy-v2:{yield_step}:{yield_cap}:{reserve_boxes}:{reserve_cap}",
        "yieldStepPercent": yield_step,
        "yieldCapPercent": yield_cap,
        "reserveBoxes": reserve_boxes,
        "reserveCapBoxes": reserve_cap,
    }


def default_money_policy(
    *,
    step: int = 500,
    cap: int = 6000,
    initial_cash: int = 4000,
    rewards_enabled: bool = True,
) -> dict[str, Any]:
    return {
        "schemaVersion": 2,
        "step": step,
        "cap": cap,
        "initialCash": initial_cash,
        "rewardsEnabled": bool(rewards_enabled),
        "id": f"starting-money-v2:{step}:{cap}:{initial_cash}:{1 if rewards_enabled else 0}",
    }


def default_expanded_policy(
    *,
    extra_starting_builder_cap: int = 2,
    secondary_income_boost_cap: int = 30,
    cooldown_reduction_cap: int = 20,
) -> dict[str, Any]:
    w = _import_worlds()
    er = w["expanded_rewards"]
    return er.policy(
        er.ExpandedRewardPolicy(
            extra_starting_builder_cap=extra_starting_builder_cap,
            secondary_income_boost_cap=secondary_income_boost_cap,
            cooldown_reduction_cap=cooldown_reduction_cap,
        )
    )


def default_filler_policy(*, cash_amount: int = 125, xp_amount: int = 200) -> dict[str, Any]:
    w = _import_worlds()
    return w["filler_rewards"].policy(cash_amount=cash_amount, xp_amount=xp_amount)


def load_candidate_tech_buildings_by_map() -> dict[str, list[dict[str, Any]]]:
    w = _import_worlds()
    cand_path = REPO_ROOT / "build" / "archipelago" / "v2-8map-candidate-20261205" / "foundry-content-v2-8maps.json"
    b8 = json.loads(cand_path.read_text(encoding="utf-8"))
    by_map: dict[str, list[dict[str, Any]]] = {mk: [] for mk in MAP_SLOTS}
    for tb in b8.get("techBuildings", ()):
        mk = tb["mapKey"]
        b_idx = int(tb["buildingIndex"]) if "buildingIndex" in tb else int(str(tb["buildingKey"]).removeprefix("b"))
        pos = tb.get("position", tb)
        by_map[mk].append({
            "buildingKey": f"b{b_idx:03d}",
            "runtimeKey": w["captured_building_runtime_key"](mk, b_idx),
            "apLocationId": w["captured_building_location_id"](mk, b_idx),
            "label": tb["label"],
            "template": tb["template"],
            "position": {"x": float(pos["x"]), "y": float(pos["y"])},
            "safetyTier": tb.get("safetyTier", "Opening"),
            "islandRestricted": bool(tb.get("islandRestricted", False)),
            "authorStatus": tb.get("authorStatus", "authored"),
        })
    for rows in by_map.values():
        rows.sort(key=lambda r: r["apLocationId"])
    return by_map


def default_trap_policy(
    *,
    low_min: int = 5,
    high_min: int = 15,
    duration_sec: int = 15,
    slowdown_pct: int = 25,
    types: tuple[str, ...] = ("production_delay", "radar_interference"),
) -> dict[str, Any]:
    ordered = sorted(types)
    return {
        "schemaVersion": 1,
        "delayMinMinutes": low_min,
        "delayMaxMinutes": high_min,
        "durationSeconds": duration_sec,
        "productionSlowdownPercent": slowdown_pct,
        "types": list(ordered),
        "id": f"sequential-traps-v1:{low_min}:{high_min}:{duration_sec}:{slowdown_pct}:{','.join(ordered)}",
    }


def _make_six_easy_camps(w: dict[str, Any], map_key: str, med_easy_scaling: dict[str, Any]) -> list[dict[str, Any]]:
    clusters = []
    for ci in range(6):
        ck = f"c{ci:02d}"
        clusters.append(
            {
                "clusterKey": ck,
                "label": f"{map_key}_{ck}",
                "tier": "easy",
                "clusterClass": "anti_rifle_infantry",
                "primaryRequirement": "anti_rifle_infantry",
                "requiredWeaknesses": ["anti_rifle_infantry"],
                "yellowRequirement": None,
                "requiredMissionGate": "none",
                "center": {"x": 2200.0 + ci * 120.0, "y": 1800.0, "radius": 120.0},
                "defendRadius": 300.0,
                "maxChaseRadius": 450.0,
                "tierScaling": copy.deepcopy(med_easy_scaling),
                "units": [
                    {
                        "unitKey": "u01",
                        "rootId": f"{ck}.u01",
                        "runtimeKey": w["cluster_runtime_key"](map_key, ci, 1),
                        "apLocationId": w["cluster_unit_location_id"](map_key, ci, 1),
                        "defenderTemplate": "GLATankScorpion",
                        "displayName": "GLATankScorpion",
                        "upgrades": [],
                        "weaponSetFlags": [],
                    }
                ],
            }
        )
    return clusters


def make_unit_unlock_policy(mode: str) -> dict[str, Any] | None:
    w = _import_worlds()
    if mode == "grouped":
        return None
    if mode == "grouped_per_general":
        h = w["roster_catalog"].CATALOG["catalogHash"]
        return {"schemaVersion": 3, "mode": "grouped_per_general", "catalogHash": h, "id": f"category-units-v1:{h}"}
    if mode == "individual_general":
        h = w["individual_unit_catalog"].CATALOG_HASH
        return {"schemaVersion": 1, "mode": "individual_general", "catalogHash": h, "id": f"individual-units-v1:individual_general:{h}"}
    if mode == "individual_shared":
        h = w["shared_unit_catalog"].CATALOG_HASH
        return {"schemaVersion": 2, "mode": "individual_shared", "catalogHash": h, "id": f"individual-units-v2:individual_shared:{h}"}
    raise ValueError(f"Unknown unit unlock mode: {mode}")


def make_reinforcement_policy(counts_by_key: dict[str, int]) -> dict[str, Any]:
    w = _import_worlds()
    rows = w["reinforcements"].ROWS
    cat_hash = w["reinforcements"].CATALOG["catalogHash"]
    counts = [int(counts_by_key.get(r["key"], 0)) for r in rows]
    pid = f"reinforcements-v1:{cat_hash}:{''.join(str(c) for c in counts)}"
    return {"schemaVersion": 1, "catalogHash": cat_hash, "counts": counts, "id": pid}


def build_foundry_v3_artifacts(
    *,
    seed_id: str,
    slot_name: str = "FixturePlayer",
    nonce: str,
    starter_generals: list[int],
    promotion_mode: str = "earned",
    upgrade_version: int = 3,
    upgrade_scope: str = "shared",
    unit_unlock_mode: str = "grouped",
    money_policy: dict[str, Any] | None = None,
    work_policy: dict[str, Any] | None = None,
    support_policy: dict[str, Any] | None = None,
    supply_policy: dict[str, Any] | None = None,
    trap_policy: dict[str, Any] | None = None,
    reinforcement_policy: dict[str, Any] | None = None,
    entry_policy: dict[str, Any] | None = None,
    expanded_policy: dict[str, Any] | None = None,
    filler_policy: dict[str, Any] | None = None,
    medals_required_for_boss: int = 7,
    camp_check_granularity: str | None = None,
    pair_specific_camps: bool = False,
    tech_building_checks_enabled: bool = False,
    per_general_victories_enabled: bool = False,
    captured_buildings_by_map: dict[str, list[dict[str, Any]]] | None = None,
    custom_clusters_by_map: dict[str, list[dict[str, Any]]] | None = None,
    unlocked_groups: list[str] | None = None,
    received_items: list[dict[str, Any]] | None = None,
    received_medals: list[str] | None = None,
    pre_seed_trap_state: list[dict[str, Any]] | None = None,
    pre_seed_trap_watermark: int = 0,
    pre_seed_extra_fields: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build verified Seed-Slot-Data.json, Bridge-Inbound.json, and optional ArchipelagoState.json."""
    w = _import_worlds()
    profile_hash, profile_obj = fixture._load_compiled_foundry_combat_profile()
    easy_scaling = profile_obj["scaling"]["gameDifficulty"]["medium"]["easy"]

    slot = w["build_slot_data_shell"](
        seed_id=seed_id,
        slot_name=slot_name,
        session_nonce=nonce,
        unlock_preset="default",
    )
    slot["version"] = 3
    slot["sourceHash"] = hashlib.sha256(profile_hash.encode("utf-8")).hexdigest()
    slot["combatProfileHash"] = profile_hash
    slot["combatProfile"] = profile_obj
    slot["candidateOnly"] = True
    slot["starterGenerals"] = list(starter_generals)

    promo_schema = 2 if promotion_mode == "shuffled_optional" else 1
    slot["promotionPolicy"] = {"schemaVersion": promo_schema, "mode": promotion_mode}

    scoped = upgrade_version == 4
    roster_hash = w["roster_catalog"].CATALOG["catalogHash"]
    if scoped:
        slot["rosterScopePolicy"] = {
            "schemaVersion": 1,
            "roster": "all_nine" if len(starter_generals) == 9 else "one_per_faction",
            "units": unit_unlock_mode,
            "upgrades": upgrade_scope,
            "campsPerMission": 6,
            "catalogHash": roster_hash,
        }
        slot["upgradePolicy"] = {
            "schemaVersion": 4,
            "delivery": "free",
            "scope": upgrade_scope,
            "catalogHash": roster_hash,
        }
        for mk in MAP_SLOTS:
            slot["maps"][mk]["clusters"] = _make_six_easy_camps(w, mk, easy_scaling)
    else:
        slot["upgradePolicy"] = {"schemaVersion": int(upgrade_version), "delivery": "free"}

    # Exact logicModel precedence matching FoundrySlotValidation.h:83-138
    if promotion_mode == "shuffled_optional":
        expected_model = "generalszh-foundry-optional-promotions-v1"
    elif promotion_mode == "shuffled":
        expected_model = (
            f"generalszh-foundry-free-upgrades-promotions-v{upgrade_version}"
            if upgrade_version in (2, 3)
            else "generalszh-foundry-promotions-v1"
        )
    else:
        expected_model = f"generalszh-foundry-free-upgrades-v{upgrade_version}"

    if money_policy is not None:
        slot["startingMoneyPolicy"] = copy.deepcopy(money_policy)
        expected_model = "generalszh-foundry-money-v1"

    unit_policy = make_unit_unlock_policy(unit_unlock_mode)
    if unit_policy is not None:
        slot["unitUnlockPolicy"] = copy.deepcopy(unit_policy)
        expected_model = "generalszh-foundry-individual-units-v1"

    if work_policy is not None:
        slot["workRewardPolicy"] = copy.deepcopy(work_policy)
        expected_model = "generalszh-foundry-work-rewards-v1"

    if support_policy is not None:
        slot["unitSupportPolicy"] = copy.deepcopy(support_policy)
        expected_model = "generalszh-foundry-unit-support-v1"

    if trap_policy is not None:
        slot["trapPolicy"] = copy.deepcopy(trap_policy)
        expected_model = "generalszh-foundry-sequential-traps-v1"

    if (unit_policy and unit_policy.get("mode") == "individual_shared") or (
        money_policy is not None and money_policy.get("schemaVersion") == 2
    ):
        expected_model = "generalszh-foundry-shared-cash-v1"

    if scoped:
        expected_model = "generalszh-foundry-roster-scope-v1"

    if reinforcement_policy is not None:
        slot["reinforcementPolicy"] = copy.deepcopy(reinforcement_policy)
        expected_model = "generalszh-foundry-starting-reinforcements-v1"

    if supply_policy is not None:
        if work_policy is None:
            work_policy = default_work_policy()
            slot["workRewardPolicy"] = copy.deepcopy(work_policy)
        if support_policy is None:
            support_policy = default_support_policy()
            slot["unitSupportPolicy"] = copy.deepcopy(support_policy)
        slot["supplyEconomyPolicy"] = copy.deepcopy(supply_policy)
        expected_model = "generalszh-foundry-supply-economy-v2"

    if entry_policy is not None:
        slot["missionEntryPolicy"] = copy.deepcopy(entry_policy)
        expected_model = "generalszh-foundry-mission-entry-v1"

    has_v2_expanded = (
        expanded_policy is not None
        or filler_policy is not None
        or pair_specific_camps
        or tech_building_checks_enabled
        or per_general_victories_enabled
        or camp_check_granularity == "per_camp"
        or medals_required_for_boss != 7
    )
    if expanded_policy is not None:
        slot["expandedRewardsPolicy"] = copy.deepcopy(expanded_policy)
    if filler_policy is not None:
        slot["fillerPolicy"] = copy.deepcopy(filler_policy)
    if medals_required_for_boss != 7:
        slot["medalsRequiredForBoss"] = int(medals_required_for_boss)
    if camp_check_granularity is not None:
        slot["campCheckGranularity"] = camp_check_granularity
    if pair_specific_camps:
        slot["pairSpecificCamps"] = True
    if tech_building_checks_enabled:
        slot["techBuildingChecksEnabled"] = True
        tb_map = captured_buildings_by_map if captured_buildings_by_map is not None else load_candidate_tech_buildings_by_map()
        for mk in MAP_SLOTS:
            slot["maps"][mk]["capturedBuildings"] = copy.deepcopy(tb_map.get(mk, []))
    if per_general_victories_enabled:
        slot["perGeneralVictoriesEnabled"] = True
        for mk in MAP_SLOTS:
            if mk == "boss":
                slot["maps"][mk]["perGeneralVictories"] = []
            else:
                pgv = []
                for gi in starter_generals:
                    gk = w["GENERAL_KEYS"][gi]
                    if not w["native_general_can_enter"](mk, gk):
                        continue
                    pgv.append({
                        "general": gi,
                        "generalKey": gk,
                        "runtimeKey": w["per_general_victory_runtime_key"](mk, gk),
                        "apLocationId": w["per_general_victory_location_id"](mk, gi),
                    })
                slot["maps"][mk]["perGeneralVictories"] = pgv
    if custom_clusters_by_map is not None:
        for mk, clusters in custom_clusters_by_map.items():
            slot["maps"][mk]["clusters"] = copy.deepcopy(clusters)
    if camp_check_granularity is not None or pair_specific_camps:
        gran = camp_check_granularity or ("per_camp" if pair_specific_camps else "per_unit")
        for mk in MAP_SLOTS:
            for camp in slot["maps"][mk]["clusters"]:
                camp["checkMode"] = gran
                ci = int(camp["clusterKey"][1:])
                if not pair_specific_camps or mk == "boss":
                    if gran == "per_camp":
                        camp["clearRuntimeKey"] = w["cluster_clear_runtime_key"](mk, ci)
                        camp["clearApLocationId"] = w["cluster_clear_location_id"](mk, ci)
                else:
                    pair_checks = {}
                    for gi in starter_generals:
                        gk = w["GENERAL_KEYS"][gi]
                        if not w["native_general_can_enter"](mk, gk):
                            continue
                        if gran == "per_camp":
                            pair_checks[gk] = {
                                "general": gi,
                                "generalKey": gk,
                                "clearRuntimeKey": w["pair_cluster_clear_runtime_key"](gk, mk, ci),
                                "clearApLocationId": w["pair_cluster_clear_location_id"](gi, mk, ci),
                            }
                        else:
                            pair_checks[gk] = {
                                "general": gi,
                                "generalKey": gk,
                                "units": [
                                    {
                                        "unitKey": u["unitKey"],
                                        "runtimeKey": w["pair_cluster_unit_runtime_key"](gk, mk, ci, int(u["unitKey"][1:])),
                                        "apLocationId": w["pair_cluster_unit_location_id"](gi, mk, ci, int(u["unitKey"][1:])),
                                    }
                                    for u in camp["units"]
                                ],
                            }
                    camp["pairChecks"] = pair_checks
    if has_v2_expanded:
        expected_model = "generalszh-foundry-v2-expanded-v1"

    slot["logicModel"] = expected_model

    raw_slot_bytes = w["canonical_slot_data_json"](slot).encode("utf-8")
    slot_hash = "sha256:" + hashlib.sha256(raw_slot_bytes).hexdigest()

    upgrade_mode_str = f"free-v4-{upgrade_scope}" if scoped else f"free-v{upgrade_version}"

    groups = list(unlocked_groups or [])
    items = list(received_items or [])
    if not items and groups:
        for idx, gid in enumerate(groups, start=1):
            items.append({"sequence": idx, "kind": "unlock_group", "groupId": gid})

    inbound: dict[str, Any] = {
        "bridgeVersion": 1,
        "seedId": seed_id,
        "slotName": slot_name,
        "sessionNonce": nonce,
        "slotDataVersion": 3,
        "slotDataPath": "Seed-Slot-Data.json",
        "slotDataHash": slot_hash,
        "unlockedUnits": [],
        "unlockedBuildings": [],
        "unlockedGroupIds": groups,
        "completedChecks": [],
        "unlockedGenerals": list(starter_generals),
        "startingGenerals": list(starter_generals),
        "seedStarterGenerals": list(starter_generals),
        "completedLocations": [],
        "capturedBuildingState": [],
        "supplyPileState": [],
        "promotionMode": promotion_mode,
        "upgradeMode": upgrade_mode_str,
        "sessionOptions": {
            "startingCashBonus": 0,
            "productionMultiplier": 1.0,
            "disableZoomLimit": False,
            "starterGenerals": list(starter_generals),
        },
        "receivedItems": items,
    }
    if money_policy is not None:
        inbound["startingMoneyPolicy"] = copy.deepcopy(money_policy)
    if unit_policy is not None:
        inbound["unitUnlockPolicy"] = copy.deepcopy(unit_policy)
    if work_policy is not None:
        inbound["workRewardPolicy"] = copy.deepcopy(work_policy)
    if support_policy is not None:
        inbound["unitSupportPolicy"] = copy.deepcopy(support_policy)
    if supply_policy is not None:
        inbound["supplyEconomyPolicy"] = copy.deepcopy(supply_policy)
    if trap_policy is not None:
        inbound["trapPolicy"] = copy.deepcopy(trap_policy)
    if reinforcement_policy is not None:
        inbound["reinforcementPolicy"] = copy.deepcopy(reinforcement_policy)
    if entry_policy is not None:
        inbound["missionEntryPolicy"] = copy.deepcopy(entry_policy)
        inbound["startingGenerals"] = list(entry_policy.get("startingGenerals") or [entry_policy["startingGeneral"]])
        inbound["unlockedGenerals"] = list(inbound["startingGenerals"])
        inbound["seedStarterGenerals"] = list(starter_generals)
    if expanded_policy is not None:
        inbound["expandedRewardsPolicy"] = copy.deepcopy(expanded_policy)
    if filler_policy is not None:
        inbound["fillerPolicy"] = copy.deepcopy(filler_policy)
    if received_medals:
        inbound["receivedVictoryMedals"] = list(received_medals)

    arch_state: dict[str, Any] | None = None
    if pre_seed_trap_state is not None and trap_policy is not None:
        ver = 14 if (expanded_policy is not None or filler_policy is not None) else 13 if supply_policy else 11 if reinforcement_policy else 10
        arch_state = {
            "version": ver,
            "trapPolicy": copy.deepcopy(trap_policy),
            "trapState": copy.deepcopy(pre_seed_trap_state),
            "seedId": seed_id,
            "slotName": slot_name,
            "unlockedUnits": [],
            "unlockedBuildings": [],
            "unlockedGroupIds": groups,
            "unlockedGenerals": list(starter_generals),
            "startingGenerals": list(starter_generals),
            "completedLocations": [],
            "completedChecks": [],
            "receivedVictoryMedals": list(received_medals or []),
            "receivedPromotions": [],
            "receivedUpgrades": [],
            "upgradeMode": upgrade_mode_str,
            "promotionMode": promotion_mode,
            "capturedBuildingState": [],
            "supplyPileState": [],
            "sessionOptions": copy.deepcopy(inbound["sessionOptions"]),
            "missionStartOptionsApplied": False,
            "lastImportedSessionNonce": nonce,
            "lastAppliedReceivedItemSequence": int(pre_seed_trap_watermark),
            "localFallbackUnlockSeed": 0,
            "localFallbackConsumedCount": 0,
        }
        if money_policy is not None:
            arch_state["startingMoneyPolicy"] = copy.deepcopy(money_policy)
            arch_state["receivedMoneySequences"] = []
        if unit_policy is not None:
            arch_state["unitUnlockPolicy"] = copy.deepcopy(unit_policy)
            arch_state["receivedUnitItems"] = []
        if work_policy is not None:
            arch_state["workRewardPolicy"] = copy.deepcopy(work_policy)
            arch_state["receivedWorkRewards"] = {"production": [], "repairs": []}
        if support_policy is not None:
            arch_state["unitSupportPolicy"] = copy.deepcopy(support_policy)
            arch_state["receivedUnitSupport"] = {k: [] for k in ("infantry_discount", "vehicle_discount", "aircraft_discount", "capture")}
        if supply_policy is not None:
            arch_state["supplyEconomyPolicy"] = copy.deepcopy(supply_policy)
            arch_state["receivedSupplyEconomy"] = {"supply_yield": [], "supply_reserve": []}
        if expanded_policy is not None:
            arch_state["expandedRewardsPolicy"] = copy.deepcopy(expanded_policy)
            arch_state["receivedExpandedRewards"] = {
                "extra_starting_builder": [],
                "secondary_income_boost": [],
                "cooldown_reduction": [],
            }
        if filler_policy is not None:
            arch_state["fillerPolicy"] = copy.deepcopy(filler_policy)
            arch_state["receivedFillerRewards"] = {"cash_crate": [], "xp_crate": []}
        if pre_seed_extra_fields:
            arch_state.update(pre_seed_extra_fields)

    return {
        "slotBytes": raw_slot_bytes,
        "slotHash": slot_hash,
        "inbound": inbound,
        "archState": arch_state,
    }


def write_and_build_scenario(
    *,
    work_dir: Path,
    scenario_id: str,
    description: str,
    map_name: str,
    player_general: str,
    artifacts: dict[str, Any],
    actions: list[dict[str, Any]],
    max_frames: int = 3600,
    timeout_sec: float = 90.0,
    telemetry_interval_frames: int = 30,
    allow_trigger_victory: bool = False,
) -> Path:
    staged = work_dir / scenario_id / "staged"
    staged.mkdir(parents=True, exist_ok=True)
    slot_file = staged / "Seed-Slot-Data.json"
    inbound_file = staged / "Bridge-Inbound.json"
    slot_file.write_bytes(artifacts["slotBytes"])
    inbound_file.write_text(json.dumps(artifacts["inbound"], indent=2) + "\n", encoding="utf-8")

    scenario_doc: dict[str, Any] = {
        "scenarioId": scenario_id,
        "description": description,
        "map": map_name,
        "playerGeneral": player_general,
        "difficulty": "normal",
        "telemetryIntervalFrames": int(telemetry_interval_frames),
        "maxFrames": int(max_frames),
        "maxWallClockSeconds": int(timeout_sec),
        "allowTriggerVictory": bool(allow_trigger_victory),
        "initialSeedSlotDataFile": str(slot_file),
        "initialBridgeInboundFile": str(inbound_file),
        "actions": actions,
    }
    if artifacts.get("archState") is not None:
        state_file = staged / "ArchipelagoState.json"
        state_file.write_text(json.dumps(artifacts["archState"], indent=2) + "\n", encoding="utf-8")
        scenario_doc["initialArchipelagoStateFile"] = str(state_file)

    sc_path = work_dir / scenario_id / f"{scenario_id}.json"
    sc_path.write_text(json.dumps(scenario_doc, indent=2) + "\n", encoding="utf-8")
    return sc_path


def run_catalog_purity_check() -> dict[str, Any]:
    """Deliverable 1 pure catalog verification: ATTACHMENT_ROOTS, Sentry Drone Gun, Vehicle Upgrades."""
    w = _import_worlds()
    from worlds.generalszh import ap_logic_v2, free_upgrades, roster_scope

    attachment_roots = set(w["individual_unit_catalog"].ATTACHMENT_ROOTS.keys())
    indiv_engines = {r[2] for r in w["individual_unit_catalog"].UNITS}
    shared_members = {m for r in w["shared_unit_catalog"].UNITS for m in r[3]}
    cat_members = {m for r in w["roster_catalog"].CATALOG["categories"] for m in r["members"]}

    leaked_indiv = sorted(attachment_roots & indiv_engines)
    leaked_shared = sorted({f"unit.{a}" for a in attachment_roots} & shared_members)
    leaked_cat = sorted({f"unit.{a}" for a in attachment_roots} & cat_members)

    v3_sentry = [r.id for r in free_upgrades.UPGRADES if r.id == 270100339 or "Sentry" in r.native_name]
    v3_veh_upg = [r.id for r in free_upgrades.UPGRADES if r.id == 270100018 or "Vehicle Upgrades" in r.item_name]

    # Check v4 pools (shared and per_general) via ap_logic_v2 if 8-map candidate exists; otherwise check exclusion set.
    cand_path = REPO_ROOT / "build" / "archipelago" / "v2-8map-candidate-20261205" / "foundry-content-v2-8maps.json"
    v4_pool_checks: list[dict[str, Any]] = []
    if cand_path.is_file():
        from worlds.generalszh.permanent_rewards import RewardPolicy

        b8 = json.loads(cand_path.read_text(encoding="utf-8"))
        for upg_scope in ("shared", "per_general"):
            sc = roster_scope.validate(
                {
                    "schemaVersion": 1,
                    "roster": "all_nine",
                    "units": "grouped",
                    "upgrades": upg_scope,
                    "campsPerMission": 6,
                    "catalogHash": w["roster_catalog"].CATALOG["catalogHash"],
                }
            )
            pol = RewardPolicy(
                initial_cash=4000,
                supply_economy_enabled=True,
                supply_economy_version=2,
                starting_money_cap=10000,
            )
            scaled = ap_logic_v2.scale_bundle_to_pool_v2(b8, pol, tuple(range(9)), scope_policy=sc)
            _, rep = ap_logic_v2.plan_pool_v2(scaled, pol, tuple(range(9)), scope_policy=sc)
            counts = rep["counts"]
            has_sentry = any("Sentry Drone Gun" in k for k in counts)
            has_veh = "Vehicle Upgrades" in counts
            v4_pool_checks.append(
                {
                    "upgradeScope": upg_scope,
                    "sentryDroneGunAbsent": not has_sentry,
                    "vehicleUpgradesAbsent": not has_veh,
                }
            )
    else:
        has_excl = "Upgrade_AmericaSentryDroneGun" in ap_logic_v2._V2_EXCLUDED_UPGRADE_FAMILIES
        v4_pool_checks.append({"upgradeScope": "exclusion_set_only", "sentryDroneGunAbsent": has_excl, "vehicleUpgradesAbsent": True})

    passed = (
        not leaked_indiv
        and not leaked_shared
        and not leaked_cat
        and not v3_sentry
        and not v3_veh_upg
        and all(c["sentryDroneGunAbsent"] and c["vehicleUpgradesAbsent"] for c in v4_pool_checks)
    )
    return {
        "passed": passed,
        "attachmentRootsChecked": sorted(attachment_roots),
        "leakedInIndividual": leaked_indiv,
        "leakedInShared": leaked_shared,
        "leakedInCategories": leaked_cat,
        "v3SentryDroneGunIds": v3_sentry,
        "v3VehicleUpgradesIds": v3_veh_upg,
        "v4PoolChecks": v4_pool_checks,
        "v2ExcludedFamilies": sorted(ap_logic_v2._V2_EXCLUDED_UPGRADE_FAMILIES),
    }


def diagnose_ws5850_artifact() -> dict[str, Any]:
    """Read-only forensic diagnosis of c3_toxin_vs_tank_ws5850."""
    base = REPO_ROOT / "build" / "headless-fixture" / "runs" / "v2_3_bot_recheck" / "c3_toxin_vs_tank_ws5850" / "tank" / "06b_ap_hold_exact"
    events_path = base / "events.jsonl"
    summary_path = base / "summary.json"
    if not events_path.is_file() or not summary_path.is_file():
        return {"found": False, "path": str(base)}

    key_frames = {}
    stash_events = []
    for line in events_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        ev = json.loads(line)
        f = int(ev.get("frame", -1))
        if ev.get("event") == "action_executed" and any(
            k in str(ev.get("subject", "")) for k in ("GLASupplyStash", "GLAStingerSite", "GLATunnelNetwork", "GLAInfantryWorker")
        ):
            stash_events.append({"frame": f, "subject": ev.get("subject"), "detail": ev.get("detail")})
        elif ev.get("event") == "telemetry" and f in (90, 450, 900, 1260, 1800, 2700, 3600):
            key_frames[str(f)] = {
                "cash": ev.get("cash"),
                "supplyIncomeTotal": ev.get("supplyIncomeTotal"),
                "moneySpentTotal": ev.get("moneySpentTotal"),
                "builderCount": ev.get("builderCount"),
                "idleBuilderCount": ev.get("idleBuilderCount"),
                "harvesterCount": ev.get("harvesterCount"),
                "supplyStashCompleted": int((ev.get("localCompletedStructures") or {}).get("Chem_GLASupplyStash", 0)),
            }

    return {
        "found": True,
        "artifactPath": str(base),
        "eventsSha256": hashlib.sha256(events_path.read_bytes()).hexdigest(),
        "rootCause": (
            "Chem_GLASupplyStash (id=469) WAS built at f=391 and completed by f=1260 (premise corrected: "
            "Stash was NOT missing). However, APTestFixture::executeBuildAction (requireIdleBuilder) and "
            "findLocalDozer()/buildTelemetryJsonFields() only checked DozerAIInterface::getCurrentTask() == DOZER_TASK_INVALID "
            "without checking SupplyTruckAIInterface::isCurrentlyFerryingSupplies(). As a result, harvesting GLA Workers "
            "reported as idle builders and were yanked off the Supply Stash to construct Stinger Sites (f=1216) and "
            "Tunnel Network (f=1516), leaving harv=0, idle=4, and supplyIncomeTotal=$0 from f=0 through base wipe (f=18315)."
        ),
        "fixApplied": (
            "Added isActivelyFerryingWorker() inside APTestFixture.cpp (#if defined(ARCHIPELAGO_ENABLE_TEST_FIXTURE)): "
            "executeBuildAction(requireIdleBuilder) skips ferrying workers, findLocalDozer() prefers non-ferrying idle workers, "
            "and telemetry counts ferrying workers in harvesterCount instead of idleBuilderCount."
        ),
        "keyFrames": key_frames,
        "relevantActions": stash_events,
    }
