#!/usr/bin/env python3
"""Headless Boss Battle Win-Requirements Test Fixture for GC_ChinaBoss / General Leang.

Runs FactionAPCoalition against General Leang across representative Archipelago
progression profiles (`minimal_trio_7500` .. `all9_full_coalition_13000`, plus an
optional `seal_0_baseline_13000` fixture comparison) using legal Coalition bot
commands, honest fog-of-war scouting, and Seal-first targeting (3 -> 2 -> 1 -> 0).

Strict guarantees:
- 100% headless (`-headless -noFPSLimit`, CREATE_NO_WINDOW, observedTopLevelWindows == 0).
- Never modifies runtime assets, C++/C#/APWorld production logic, or retail files.
- Bounded wall-clock timeouts and owned-PID-only cleanup.
- Emits per-profile JSON receipts + rollup `BOSS-WIN-REQUIREMENTS.md`.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import copy
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = Path(__file__).resolve().parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import ap_headless_fixture as fixture  # noqa: E402
from fixtures.headless_v2 import builders as v2b  # noqa: E402

DEFAULT_RUNTIME_DIR = fixture.DEFAULT_RUNTIME_DIR
DEFAULT_OUT_DIR = fixture.DEFAULT_RUNS_DIR / "boss_win_requirements"

BOSS_MAP_NAME = "GC_ChinaBoss"
BOSS_MAP_KEY = "boss"
BOSS_PSTART = (349.0, 316.0)
BOSS_PRIMARY_DOCK = (176.0, 551.0)
BOSS_SECONDARY_DOCK = (1089.0, 1413.0)
BOSS_ENEMY_CENTER = (940.0, 3416.0)
BOSS_ENEMY_PERIMETER: tuple[tuple[float, float], ...] = (
    (940.0, 3416.0),
    (740.0, 3480.0),
    (1140.0, 3480.0),
    (902.0, 3742.0),
    (650.0, 3250.0),
    (1250.0, 3250.0),
    (850.0, 2650.0),
    (650.0, 1650.0),
)

ALL_17_GROUPS: tuple[str, ...] = (
    "Shared_AirFields",
    "Shared_AltMoneyBuildings",
    "Shared_Artillery",
    "Shared_BaseDefenses",
    "Shared_ComanchesHelixes",
    "Shared_InfantryVehicles",
    "Shared_MachineGunVehicles",
    "Shared_MiscInfantry",
    "Shared_MiscVehicles",
    "Shared_PlaneTypeAircraft",
    "Shared_RocketInfantry",
    "Shared_StrategyBuildings",
    "Shared_Superweapons",
    "Shared_Tanks",
    "Shared_WarFactoriesArmsDealers",
    "Upgrade_Radar",
    "Upgrade_Vehicles",
)

MINIMAL_TRIO_GROUPS: tuple[str, ...] = (
    "Shared_InfantryVehicles",
    "Shared_MachineGunVehicles",
    "Shared_RocketInfantry",
    "Shared_Tanks",
    "Shared_WarFactoriesArmsDealers",
    "Upgrade_Radar",
)

STANDARD_ECO_DEF_GROUPS: tuple[str, ...] = (
    "Shared_AirFields",
    "Shared_AltMoneyBuildings",
    "Shared_Artillery",
    "Shared_BaseDefenses",
    "Shared_ComanchesHelixes",
    "Shared_InfantryVehicles",
    "Shared_MachineGunVehicles",
    "Shared_MiscInfantry",
    "Shared_RocketInfantry",
    "Shared_StrategyBuildings",
    "Shared_Tanks",
    "Shared_WarFactoriesArmsDealers",
    "Upgrade_Radar",
    "Upgrade_Vehicles",
)

STANDARD_SW_GROUPS: tuple[str, ...] = STANDARD_ECO_DEF_GROUPS + (
    "Shared_PlaneTypeAircraft",
    "Shared_Superweapons",
)

ALL9_NO_SW_GROUPS: tuple[str, ...] = tuple(g for g in ALL_17_GROUPS if g != "Shared_Superweapons")

# Verified AP item IDs from expanded_rewards.py and permanent_rewards.py
ITEM_ID_EXTRA_BUILDER = 270100409
ITEM_ID_SECONDARY_INCOME = 270100410
ITEM_ID_COOLDOWN_REDUCTION = 270100411
ITEM_ID_PRODUCTION = 270100007
ITEM_ID_VEHICLE_DISCOUNT = 270100402

SEAL_TEMPLATE_TOKENS: tuple[str, ...] = (
    "boss_particlecannonuplink",
    "boss_nuclearmissilelauncher",
    "boss_scudstorm",
    "boss_glascudstorm",
)

SW_POWER_NAMES: tuple[str, ...] = (
    "SupW_SuperweaponParticleUplinkCannon",
    "SuperweaponParticleUplinkCannon",
    "Nuke_SuperweaponNeutronMissile",
    "SuperweaponNeutronMissile",
    "SuperweaponScudStorm",
)

OFFENSIVE_ALLSTAR_POWERS: tuple[str, ...] = (
    "SuperweaponDaisyCutter",
    "SuperweaponA10ThunderboltMissileStrike",
    "SuperweaponArtilleryBarrage",
    "SuperweaponEMPPulse",
    "SuperweaponRebelAmbush",
    "SuperweaponSneakAttack",
)

SCOUT_POWERS: tuple[str, ...] = (
    "SpecialPowerSpySatellite",
    "SpecialPowerSpyDrone",
    "SpecialPowerRadarVanScan",
)

# Exact Coalition All-Stars promotion tree (zz_APCoalitionCommandSets.ini)
ALLSTAR_SCIENCES: tuple[tuple[int, str], ...] = (
    (1, "SCIENCE_SpyDrone"),
    (1, "SCIENCE_EmergencyRepair1"),
    (1, "SCIENCE_ArtilleryTraining"),
    (1, "SCIENCE_CashBounty1"),
    (3, "SCIENCE_A10ThunderboltMissileStrike1"),
    (3, "SCIENCE_ArtilleryBarrage1"),
    (3, "SCIENCE_RebelAmbush1"),
    (3, "SCIENCE_EmergencyRepair2"),
    (3, "SCIENCE_A10ThunderboltMissileStrike2"),
    (3, "SCIENCE_ArtilleryBarrage2"),
    (3, "SCIENCE_A10ThunderboltMissileStrike3"),
    (3, "SCIENCE_ArtilleryBarrage3"),
    (3, "SCIENCE_EmergencyRepair3"),
    (5, "SCIENCE_DaisyCutter"),
    (5, "SCIENCE_EMPPulse"),
    (5, "SCIENCE_SneakAttack"),
)

# Canonical loadout profiles mapped to real AP progression gates.
BOSS_PROFILES: dict[str, dict[str, Any]] = {
    "minimal_trio_7500": {
        "id": "minimal_trio_7500",
        "label": "Minimal Trio ($7,500, no SW/Eco/Def)",
        "tier": "under_equipped",
        "unlockedGenerals": [0, 3, 6],
        "initialCash": 7500,
        "groups": list(MINIMAL_TRIO_GROUPS),
        "extraBuilders": 0,
        "secondaryIncomeCopies": 0,
        "cooldownReductionCopies": 0,
        "productionCopies": 0,
        "vehicleDiscountCopies": 0,
        "breakSealsAtStart": False,
    },
    "standard_def_eco_7500": {
        "id": "standard_def_eco_7500",
        "label": "Standard Trio ($7,500, Def+Eco+Siege, no SW)",
        "tier": "hold_floor",
        "unlockedGenerals": [0, 3, 6],
        "initialCash": 7500,
        "groups": list(STANDARD_ECO_DEF_GROUPS),
        "extraBuilders": 0,
        "secondaryIncomeCopies": 0,
        "cooldownReductionCopies": 0,
        "productionCopies": 0,
        "vehicleDiscountCopies": 0,
        "breakSealsAtStart": False,
    },
    "standard_sw_8500": {
        "id": "standard_sw_8500",
        "label": "Standard Trio ($8,500, Def+Eco+Siege+SW 1/1/1+ExtraBuilder)",
        "tier": "win_floor",
        "unlockedGenerals": [0, 3, 6],
        "initialCash": 8500,
        "groups": list(STANDARD_SW_GROUPS),
        "extraBuilders": 1,
        "secondaryIncomeCopies": 2,
        "cooldownReductionCopies": 0,
        "productionCopies": 0,
        "vehicleDiscountCopies": 0,
        "breakSealsAtStart": False,
    },
    "all9_no_sw_8500": {
        "id": "all9_no_sw_8500",
        "label": "All-9 Coalition ($8,500, full non-SW arsenal+Eco+Def)",
        "tier": "all9_no_sw",
        "unlockedGenerals": [0, 1, 2, 3, 4, 5, 6, 7, 8],
        "initialCash": 8500,
        "groups": list(ALL9_NO_SW_GROUPS),
        "extraBuilders": 1,
        "secondaryIncomeCopies": 3,
        "cooldownReductionCopies": 0,
        "productionCopies": 0,
        "vehicleDiscountCopies": 0,
        "breakSealsAtStart": False,
    },
    "all9_full_coalition_13000": {
        "id": "all9_full_coalition_13000",
        "label": "All-9 Full Coalition ($13,000, SW 3/2/1+Max Perks)",
        "tier": "retail_benchmark",
        "unlockedGenerals": [0, 1, 2, 3, 4, 5, 6, 7, 8],
        "initialCash": 13000,
        "groups": list(ALL_17_GROUPS),
        "extraBuilders": 2,
        "secondaryIncomeCopies": 3,
        "cooldownReductionCopies": 4,
        "productionCopies": 4,
        "vehicleDiscountCopies": 2,
        "breakSealsAtStart": False,
    },
    "seal_0_baseline_13000": {
        "id": "seal_0_baseline_13000",
        "label": "Fixture Comparison: All-9 ($13,000, Seals 0/3 baseline)",
        "tier": "fixture_comparison",
        "unlockedGenerals": [0, 1, 2, 3, 4, 5, 6, 7, 8],
        "initialCash": 13000,
        "groups": list(ALL_17_GROUPS),
        "extraBuilders": 2,
        "secondaryIncomeCopies": 3,
        "cooldownReductionCopies": 4,
        "productionCopies": 4,
        "vehicleDiscountCopies": 2,
        "breakSealsAtStart": True,
    },
}

DEFAULT_CORE_PROFILES: tuple[str, ...] = (
    "minimal_trio_7500",
    "standard_def_eco_7500",
    "standard_sw_8500",
    "all9_no_sw_8500",
    "all9_full_coalition_13000",
)


def superweapon_caps_for_generals(unlocked_generals: list[int] | set[int]) -> dict[str, int]:
    """Mirror APBossEncounterLogic::superweaponCapForCoalition exactly."""
    gens = set(int(g) for g in unlocked_generals)
    return {
        "particle": 3 if 2 in gens else 1,  # SupW General (id=2)
        "nuke": 2 if 5 in gens else 1,      # Nuke General (id=5)
        "scud": 1,
    }


def _basis_vectors() -> tuple[tuple[float, float], tuple[float, float]]:
    dx = BOSS_ENEMY_CENTER[0] - BOSS_PSTART[0]
    dy = BOSS_ENEMY_CENTER[1] - BOSS_PSTART[1]
    dist = math.hypot(dx, dy)
    if dist < 1.0:
        return (0.0, 1.0), (1.0, 0.0)
    fx, fy = dx / dist, dy / dist
    rx, ry = -fy, fx
    return (fx, fy), (rx, ry)


def cc_offset(fwd: float, right: float, anchor_xy: tuple[float, float] | None = None, use_absolute: bool = False) -> dict[str, Any]:
    (fx, fy), (rx, ry) = _basis_vectors()
    dx = round(fx * fwd + rx * right, 1)
    dy = round(fy * fwd + ry * right, 1)
    if use_absolute and anchor_xy is not None:
        return {"x": round(anchor_xy[0] + dx, 1), "y": round(anchor_xy[1] + dy, 1)}
    return {"anchor": "local_cc", "dx": dx, "dy": dy}


def _distance(ax: float, ay: float, bx: float, by: float) -> float:
    return math.hypot(ax - bx, ay - by)


def _is_seal_structure(struct: dict[str, Any]) -> bool:
    tmpl = str(struct.get("template", "")).lower()
    if any(tok in tmpl for tok in SEAL_TEMPLATE_TOKENS):
        return True
    return bool(struct.get("isSuperweapon"))


def _is_command_center(struct: dict[str, Any]) -> bool:
    return "commandcenter" in str(struct.get("template", "")).lower()


def _is_eligible_enemy_structure(struct: dict[str, Any]) -> bool:
    if float(struct.get("hpPct", 0.0)) <= 0.5:
        return False
    return bool(
        struct.get("countsForVictory", True)
        or struct.get("isSuperweapon")
        or struct.get("isProducer")
        or struct.get("isDefense")
        or struct.get("isRebuildHole")
        or _is_seal_structure(struct)
    )


def pick_boss_target(
    visible_enemy: list[dict[str, Any]],
    base_anchor: tuple[float, float],
    *,
    prefer_seals: bool = True,
    ignored_ids: set[int] | None = None,
    sticky_target_id: int | None = None,
) -> dict[str, Any] | None:
    """Select highest-priority Boss target: Seals (3->2->1->0) first, then CC, then defenses/producers."""
    eligible = [s for s in visible_enemy if _is_eligible_enemy_structure(s)]
    if ignored_ids:
        eligible = [s for s in eligible if int(s.get("objectId", -1)) not in ignored_ids]
    if not eligible:
        return None

    if prefer_seals:
        seals = [s for s in eligible if _is_seal_structure(s)]
        if seals:
            if sticky_target_id is not None:
                for s in seals:
                    if int(s.get("objectId", -1)) == sticky_target_id:
                        return s

            def seal_key(s: dict[str, Any]) -> tuple[int, float, float]:
                shroud_rank = 0 if s.get("shroud") == "clear" else 1
                hp = float(s.get("hpPct", 100.0))
                d = _distance(base_anchor[0], base_anchor[1], float(s["x"]), float(s["y"]))
                return (shroud_rank, hp, d)

            return min(seals, key=seal_key)

    if sticky_target_id is not None:
        for s in eligible:
            if int(s.get("objectId", -1)) == sticky_target_id:
                return s

    def fallback_key(s: dict[str, Any]) -> tuple[int, int, float, float]:
        is_cc = 0 if _is_command_center(s) else 1
        role_rank = 0 if s.get("isDefense") else (1 if s.get("isProducer") else 2)
        shroud_rank = 0 if s.get("shroud") == "clear" else 1
        d = _distance(base_anchor[0], base_anchor[1], float(s["x"]), float(s["y"]))
        # Target CC strongly once Seals are gone, or clear damaged defenses/producers.
        hp = float(s.get("hpPct", 100.0))
        if hp < 85.0 and shroud_rank == 0:
            role_rank = -1
        return (is_cc, role_rank, shroud_rank, d)

    return min(eligible, key=fallback_key)


def _write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    payload = json.dumps(data, indent=2)
    for attempt in range(80):
        try:
            tmp.write_text(payload, encoding="utf-8")
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt >= 79:
                raise
            time.sleep(0.015)


def _read_status(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    for _ in range(10):
        try:
            raw = path.read_text(encoding="utf-8")
            if raw.strip():
                obj = json.loads(raw)
                return obj if isinstance(obj, dict) else None
        except (OSError, json.JSONDecodeError):
            time.sleep(0.01)
    return None


def _read_events(events_path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not events_path.is_file():
        return rows
    for line in events_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict):
                rows.append(obj)
        except json.JSONDecodeError:
            continue
    return rows


def build_boss_artifacts(profile: dict[str, Any], *, seed_suffix: str = "") -> dict[str, Any]:
    """Construct validated Foundry v3 slot data & Bridge-Inbound payloads for FactionAPCoalition on GC_ChinaBoss."""
    pid = str(profile["id"])
    unlocked_gens = sorted({int(g) for g in profile["unlockedGenerals"]})
    # Keep Seed-Slot-Data.json starterGenerals as the canonical 3-faction triplet [0, 3, 6]
    # so FoundrySlotValidation.h passes cleanly; insert all unlocked generals via Bridge-Inbound.
    starter_triplet = [0, 3, 6]
    tb_map = v2b.load_candidate_tech_buildings_by_map()
    # Enforce Pure Finale Mode: 0 camps and 0 AP tech checks on GC_ChinaBoss.
    tb_map[BOSS_MAP_KEY] = []
    _, prof_obj = fixture._load_compiled_foundry_combat_profile()
    easy_sc = prof_obj["scaling"]["gameDifficulty"]["medium"]["easy"]
    w_imp = v2b._import_worlds()
    clusters_by_map = {
        mk: ([] if mk == BOSS_MAP_KEY else v2b._make_six_easy_camps(w_imp, mk, easy_sc))
        for mk in v2b.MAP_SLOTS
    }

    groups = list(profile["groups"])
    items: list[dict[str, Any]] = []
    seq = 0
    for gid in groups:
        seq += 1
        items.append({"sequence": seq, "kind": "unlock_group", "groupId": gid})
    for _ in range(int(profile.get("extraBuilders", 0))):
        seq += 1
        items.append({"sequence": seq, "kind": "grant_expanded", "groupId": "extra_starting_builder", "apItemId": ITEM_ID_EXTRA_BUILDER})
    for _ in range(int(profile.get("secondaryIncomeCopies", 0))):
        seq += 1
        items.append({"sequence": seq, "kind": "grant_expanded", "groupId": "secondary_income_boost", "apItemId": ITEM_ID_SECONDARY_INCOME})
    for _ in range(int(profile.get("cooldownReductionCopies", 0))):
        seq += 1
        items.append({"sequence": seq, "kind": "grant_expanded", "groupId": "cooldown_reduction", "apItemId": ITEM_ID_COOLDOWN_REDUCTION})
    for _ in range(int(profile.get("productionCopies", 0))):
        seq += 1
        items.append({"sequence": seq, "kind": "grant_work", "groupId": "production", "apItemId": ITEM_ID_PRODUCTION})
    for _ in range(int(profile.get("vehicleDiscountCopies", 0))):
        seq += 1
        items.append({"sequence": seq, "kind": "grant_support", "groupId": "vehicle_discount", "apItemId": ITEM_ID_VEHICLE_DISCOUNT})

    has_work = int(profile.get("productionCopies", 0)) > 0
    has_support = int(profile.get("vehicleDiscountCopies", 0)) > 0
    seed_id = f"boss-req-{pid}{seed_suffix}"
    nonce = f"nonce-boss-req-{pid}{seed_suffix}"

    # When more than 3 generals are unlocked, ArchipelagoProgress.h requires missionEntryPolicy
    # so Bridge-Inbound validation cleanly admits all 9 generals without modifying C++.
    entry_policy: dict[str, Any] | None = None
    slot_starters = starter_triplet
    if len(unlocked_gens) > 3:
        entry_policy = {
            "schemaVersion": 2,
            "mode": "shared",
            "startingGeneral": 0,
            "startingOpponent": "tank",
            "startingGenerals": [0, 3, 6],
            "startingPairs": [
                {"general": 0, "opponent": "tank"},
                {"general": 3, "opponent": "air_force"},
                {"general": 6, "opponent": "laser"},
            ],
            "enabledGenerals": list(unlocked_gens),
        }
        slot_starters = list(unlocked_gens)
        gen_names = w_imp["GENERAL_KEYS"]
        for g in unlocked_gens:
            if g not in (0, 3, 6):
                seq += 1
                items.append({
                    "sequence": seq,
                    "kind": "unlock_general",
                    "groupId": gen_names[g],
                    "apItemId": 270190000 + g,
                })

    # APMoneyPolicy.h schemaVersion 2 caps initialCash at 10,000; omit money_policy
    # for retail benchmark runs ($13,000) so GC_ChinaBoss uses its native retail bank.
    init_cash = int(profile["initialCash"])
    money_policy = (
        v2b.default_money_policy(
            step=500,
            cap=6000,
            initial_cash=init_cash,
            rewards_enabled=False,
        )
        if init_cash <= 10000
        else None
    )

    artifacts = v2b.build_foundry_v3_artifacts(
        seed_id=seed_id,
        nonce=nonce,
        starter_generals=slot_starters,
        upgrade_version=3,
        promotion_mode="earned",
        unlocked_groups=groups,
        received_items=items,
        money_policy=money_policy,
        expanded_policy=v2b.default_expanded_policy(
            extra_starting_builder_cap=2,
            secondary_income_boost_cap=30,
            cooldown_reduction_cap=20,
        ),
        work_policy=v2b.default_work_policy(production=has_work, repairs=False) if has_work else None,
        support_policy=v2b.default_support_policy(vehicle_discount=has_support) if has_support else None,
        entry_policy=entry_policy,
        tech_building_checks_enabled=True,
        captured_buildings_by_map=tb_map,
        custom_clusters_by_map=clusters_by_map,
        received_medals=list(v2b.ALL_NON_BOSS_MEDALS),
    )
    if entry_policy is not None:
        artifacts["inbound"]["startingGenerals"] = [0, 3, 6]
        artifacts["inbound"]["seedStarterGenerals"] = [0, 3, 6]
        artifacts["inbound"]["unlockedGenerals"] = list(unlocked_gens)
        artifacts["inbound"]["sessionOptions"]["starterGenerals"] = [0, 3, 6]
        # Exact match to startingPairs (air_force, laser, tank) so ArchipelagoProgress.h passes!
        artifacts["inbound"]["receivedMissionEntries"] = ["air_force", "laser", "tank"]
    else:
        artifacts["inbound"]["unlockedGenerals"] = unlocked_gens
    return artifacts


class CoalitionBossBot:
    """Legal FactionAPCoalition controller tuned for GC_ChinaBoss Seal-breaking."""

    USA_BUILDER = "AP_CoalitionUSADozer"
    CHINA_BUILDER = "AP_CoalitionChinaDozer"
    GLA_BUILDER = "AP_CoalitionGLAWorker"

    USA_PREFIX_TOKENS = ("america", "airf_america", "lazr_america", "supw_america", "ap_coalitionusa")
    CHINA_PREFIX_TOKENS = ("china", "nuke_china", "infa_china", "tank_china", "ap_coalitionchina")
    GLA_PREFIX_TOKENS = ("gla", "demo_gla", "slth_gla", "chem_gla", "ap_coalitiongla", "ap_coalitiontunnel", "ap_coalitionstinger")

    def __init__(self, profile: dict[str, Any], horizon_frames: int):
        self.profile = profile
        self.horizon = int(horizon_frames)
        self.groups = set(profile["groups"])
        self.unlocked_gens = set(int(g) for g in profile["unlockedGenerals"])
        self.sw_caps = superweapon_caps_for_generals(self.unlocked_gens)
        self.break_seals_at_start = bool(profile.get("breakSealsAtStart", False))

        self.seq = 0
        self.did_fixture_seal_clear = False
        self.initial_cash_observed: int | None = None
        self.last_builder_build_frame: dict[str, int] = {
            self.USA_BUILDER: -9999,
            self.CHINA_BUILDER: -9999,
            self.GLA_BUILDER: -9999,
        }
        self.last_builder_train_frame = -9999
        self.last_harvester_frame = -9999
        self.last_unit_frame = -9999
        self.last_upgrade_frame = -9999
        self.last_science_frame = -9999
        self.last_scan_frame = -9999
        self.last_sw_frame = -9999
        self.last_power_frame = -9999
        self.last_repair_frame = -9999
        self.last_defend_frame = -9999
        self.last_push_frame = -9999
        self.last_reinforce_frame = -9999
        self.last_stage_frame = -9999

        self.scan_idx = 0
        self.sweep_idx = 0
        self.pushing = False
        self.current_target_id: int | None = None
        self.target_started_frame = -9999
        self.target_best_hp = 100.0
        self.ignored_targets: dict[int, int] = {}
        self.prereq_retry_after: dict[str, int] = {}
        self.blocked_prereq_templates: set[str] = set()
        self.gla_extra_workers_built = 0
        self.prev_builder_cnt = 0
        self.gla_workers_retrain_needed = 0
        self.gla_wait_builder_increase = False
        self.gla_cnt_at_drop = 0
        self.gla_block_until = -1
        self.dozer_retrain_queue: list[str] = []
        self.dozer_block_until: dict[str, int] = {
            self.USA_BUILDER: -1,
            self.CHINA_BUILDER: -1,
        }
        self.missing_builder_templates: set[str] = set()
        self.attempted_sciences: set[str] = set()
        self.attempted_upgrades: set[str] = set()
        self.log: list[dict[str, Any]] = []
        self.stats: dict[str, Any] = {
            "totalOrders": 0,
            "scoutScans": 0,
            "swFireOrders": 0,
            "powerFireOrders": 0,
            "pushOrders": 0,
            "sciencesPurchased": 0,
            "upgradesQueued": 0,
            "blockedPrereqTemplates": [],
        }

    def ingest_events(self, events: list[dict[str, Any]], current_frame: int) -> None:
        """Detect canMake=1 (CANMAKE_NO_PREREQ) soft-skips so builders pivot instead of looping."""
        for ev in events:
            if ev.get("event") != "action_executed":
                continue
            detail = str(ev.get("detail", ""))
            if "soft-skipped structure build (canMake=1) for " in detail:
                tmpl = detail.split(" for ", 1)[1].strip()
                if tmpl:
                    self.blocked_prereq_templates.add(tmpl)
                    self.prereq_retry_after[tmpl] = current_frame + 5400
                    self.stats["blockedPrereqTemplates"] = sorted(self.blocked_prereq_templates)
            elif "no local Dozer/constructor available to build " in detail:
                tmpl = detail.split("build ", 1)[1].strip()
                if "gla" in tmpl.lower():
                    self.missing_builder_templates.add(self.GLA_BUILDER)
                elif "china" in tmpl.lower() or "nuke_" in tmpl.lower():
                    self.missing_builder_templates.add(self.CHINA_BUILDER)
                else:
                    self.missing_builder_templates.add(self.USA_BUILDER)

    def _note(self, frame: int, msg: str) -> None:
        self.log.append({"frame": frame, "min": round(frame / 1800.0, 2), "action": msg})

    def _has_group(self, gid: str) -> bool:
        return gid in self.groups

    def _builder_has_unfinished(self, unfinished: list[dict[str, Any]], builder_tmpl: str) -> bool:
        if builder_tmpl == self.USA_BUILDER:
            toks = self.USA_PREFIX_TOKENS
        elif builder_tmpl == self.CHINA_BUILDER:
            toks = self.CHINA_PREFIX_TOKENS
        else:
            toks = self.GLA_PREFIX_TOKENS
        for row in unfinished:
            nm = str(row.get("template", "")).lower()
            if any(nm.startswith(t) for t in toks):
                return True
        return False

    def _can_order_builder(
        self,
        builder_tmpl: str,
        frame: int,
        unfinished: list[dict[str, Any]],
        cooldown: int = 240,
    ) -> bool:
        if (frame - self.last_builder_build_frame[builder_tmpl]) < cooldown:
            return False
        if self._builder_has_unfinished(unfinished, builder_tmpl) and (frame - self.last_builder_build_frame[builder_tmpl]) < 900:
            return False
        return True

    def _emit_struct(
        self,
        builder_tmpl: str,
        tmpl: str,
        pos: dict[str, Any],
        cost: int,
        frame: int,
        cash_box: list[int],
        label: str,
    ) -> dict[str, Any]:
        self.last_builder_build_frame[builder_tmpl] = frame
        cash_box[0] -= cost
        self._note(frame, f"build {label} ({tmpl}) via {builder_tmpl}")
        return {
            "type": "build",
            "template": tmpl,
            "producerTemplate": builder_tmpl,
            "pos": pos,
            "instantComplete": False,
            "autoFindLocation": True,
            "softFailOnPlacement": True,
        }

    def _count_matching(self, count_map: dict[str, int], *suffixes: str) -> int:
        total = 0
        low_sufs = tuple(s.lower() for s in suffixes)
        for k, v in count_map.items():
            kl = k.lower()
            if any(kl.endswith(s) or kl == s for s in low_sufs):
                total += int(v)
        return total

    def next_command(self, status: dict[str, Any] | None) -> dict[str, Any]:
        self.seq += 1
        if status is None:
            return {"sequence": self.seq, "command": "step", "frames": 15}

        frame = int(status.get("logicFrame", 0))
        cash_box = [int(status.get("cash", 0))]
        if self.initial_cash_observed is None and frame >= 1:
            self.initial_cash_observed = cash_box[0]

        counters = status.get("counters") or {}
        if counters.get("victory") or counters.get("defeat"):
            self._note(frame, f"mission_ended victory={counters.get('victory')} defeat={counters.get('defeat')}")
            return {"sequence": self.seq, "command": "quit"}
        if frame >= self.horizon:
            self._note(frame, "reached_horizon")
            return {"sequence": self.seq, "command": "quit"}

        cc_cnt = int(status.get("commandCenterCount", 0))
        prod_cnt = int(status.get("productionBuildingCount", 0))
        if frame > 150 and cc_cnt == 0 and prod_cnt == 0:
            self._note(frame, "base_wiped_defeat")
            return {"sequence": self.seq, "command": "quit"}

        actions: list[dict[str, Any]] = []

        # Optional fixture-comparison profile ONLY: strip Leang's 3 starting Seals at f>=30.
        if self.break_seals_at_start and not self.did_fixture_seal_clear and frame >= 30:
            self.did_fixture_seal_clear = True
            self._note(frame, "fixture_baseline_despawn_seals")
            for seal_tmpl in ("Boss_ParticleCannonUplink", "Boss_NuclearMissileLauncher", "Boss_ScudStorm"):
                actions.append({
                    "type": "command",
                    "verb": "despawn",
                    "owner": "enemy",
                    "template": seal_tmpl,
                    "all": True,
                    "allowEmptySelector": True,
                })
            return {"sequence": self.seq, "command": "step", "frames": 30, "appendActions": actions}

        all_s = status.get("localStructures") or {}
        done_s = status.get("localCompletedStructures") or {}
        unfinished = list(status.get("localUnfinishedStructures") or [])
        army_tmpls = status.get("localArmyTemplates") or {}
        vis_enemy = list(status.get("visibleEnemyStructures") or [])
        ready_powers = set(status.get("readySpecialPowers") or [])
        wave = status.get("enemyWavePressureNearBase") or {}
        wave_u = int(wave.get("unitCount", 0))
        wave_centroid = wave.get("centroid")
        anchor_raw = status.get("baseAnchor")
        base_anchor = (
            (float(anchor_raw["x"]), float(anchor_raw["y"]))
            if isinstance(anchor_raw, dict) and "x" in anchor_raw and "y" in anchor_raw
            else BOSS_PSTART
        )
        cc_hp_pct = float(status.get("commandCenterHpPct", 100.0))
        army_cnt = int(status.get("armyCount", 0))
        mobile_cnt = int(status.get("mobileCombatCount", army_cnt))
        harvester_cnt = int(status.get("harvesterCount", 0))
        builder_cnt = int(status.get("builderCount", 0))
        power_prod = int(status.get("powerProduction", 0))
        power_cons = int(status.get("powerConsumption", 0))
        power_ok = bool(status.get("hasSufficientPower", True))

        # Track builder losses conservatively: APTestFixture hard-fails if producerTemplate
        # has 0 alive matches, and we don't know which faction lost a builder from builderCount alone.
        if builder_cnt < self.prev_builder_cnt and frame > 30:
            lost = self.prev_builder_cnt - builder_cnt
            self.gla_workers_retrain_needed = min(3, self.gla_workers_retrain_needed + lost)
            self.gla_wait_builder_increase = True
            self.gla_cnt_at_drop = builder_cnt
            self.gla_block_until = max(self.gla_block_until, frame + 420)
            self.dozer_block_until[self.CHINA_BUILDER] = max(self.dozer_block_until[self.CHINA_BUILDER], frame + 420)
            self.dozer_block_until[self.USA_BUILDER] = max(self.dozer_block_until[self.USA_BUILDER], frame + 420)
            if self.CHINA_BUILDER not in self.dozer_retrain_queue:
                self.dozer_retrain_queue.append(self.CHINA_BUILDER)
            if self.USA_BUILDER not in self.dozer_retrain_queue:
                self.dozer_retrain_queue.append(self.USA_BUILDER)
            self._note(frame, f"builder_drop {self.prev_builder_cnt}->{builder_cnt}; pausing builder orders & queueing retrains")
        elif self.gla_wait_builder_increase and builder_cnt > self.gla_cnt_at_drop:
            self.gla_wait_builder_increase = False
        self.prev_builder_cnt = builder_cnt

        max_orders = 3
        # 1. Defend base if enemy wave near home
        if wave_u > 0 and wave_centroid is not None and army_cnt > 0 and (frame - self.last_defend_frame) >= 150:
            self.last_defend_frame = frame
            radius = 1100.0 if (self.pushing and wave_u <= 6 and cc_hp_pct >= 70.0) else 2400.0
            if self.pushing and (wave_u >= 8 or cc_hp_pct < 65.0):
                self.pushing = False
                self.current_target_id = None
            self._note(frame, f"defend_base ({wave_u}u, r={radius:.0f})")
            actions.append({
                "type": "command",
                "verb": "attack_move",
                "near": {"anchor": "local_cc"},
                "radius": radius,
                "combatOnly": True,
                "includeSupport": True,
                "excludeGarrisoned": True,
                "pos": {"x": float(wave_centroid["x"]), "y": float(wave_centroid["y"])},
                "allowEmptySelector": True,
            })

        # 2. Honest scouting powers aimed at Leang's base / Seal ring
        if len(actions) < max_orders and (frame - self.last_scan_frame) >= 600:
            for sp in SCOUT_POWERS:
                if sp in ready_powers:
                    sx, sy = BOSS_ENEMY_PERIMETER[self.scan_idx % len(BOSS_ENEMY_PERIMETER)]
                    self.scan_idx += 1
                    self.last_scan_frame = frame
                    self.stats["scoutScans"] += 1
                    self._note(frame, f"scout_scan {sp} -> ({sx:.0f},{sy:.0f})")
                    actions.append({
                        "type": "command",
                        "verb": "special_power",
                        "specialPower": sp,
                        "pos": {"x": sx, "y": sy},
                        "softFailIfUnavailable": True,
                    })
                    break

        # 3. Fire ready Coalition Superweapons & All-Stars straight at Seals first!
        if len(actions) < max_orders and ready_powers and vis_enemy:
            tgt = pick_boss_target(vis_enemy, base_anchor, prefer_seals=True)
            if tgt is not None:
                tx, ty = float(tgt["x"]), float(tgt["y"])
                fired_any = False
                if (frame - self.last_sw_frame) >= 60:
                    for sp in SW_POWER_NAMES:
                        if sp in ready_powers:
                            self.last_sw_frame = frame
                            self.stats["swFireOrders"] += 1
                            self._note(frame, f"fire_sw {sp} -> {tgt.get('template')} ({tx:.0f},{ty:.0f})")
                            actions.append({
                                "type": "command",
                                "verb": "special_power",
                                "specialPower": sp,
                                "pos": {"x": tx, "y": ty},
                                "softFailIfUnavailable": True,
                            })
                            fired_any = True
                            break
                if not fired_any and (frame - self.last_power_frame) >= 180:
                    for sp in OFFENSIVE_ALLSTAR_POWERS:
                        if sp in ready_powers:
                            self.last_power_frame = frame
                            self.stats["powerFireOrders"] += 1
                            self._note(frame, f"fire_power {sp} -> {tgt.get('template')} ({tx:.0f},{ty:.0f})")
                            actions.append({
                                "type": "command",
                                "verb": "special_power",
                                "specialPower": sp,
                                "pos": {"x": tx, "y": ty},
                                "softFailIfUnavailable": True,
                            })
                            break

        # 4. Purchase Coalition All-Stars sciences when promotion points available
        if len(actions) < max_orders and int(status.get("sciencePurchasePoints", 0)) >= 1 and (frame - self.last_science_frame) >= 180:
            rank = int(status.get("rankLevel", 1))
            for min_r, sci in ALLSTAR_SCIENCES:
                if sci in self.attempted_sciences or min_r > rank:
                    continue
                self.attempted_sciences.add(sci)
                self.last_science_frame = frame
                self.stats["sciencesPurchased"] += 1
                self._note(frame, f"purchase_science {sci}")
                actions.append({"type": "upgrade", "science": sci, "softFailIfUnavailable": True})
                break

        # 5. Train backup GLA Workers early ($200 each) and replace lost dozers/workers before reusing producerTemplate
        if len(actions) < max_orders and cc_cnt > 0 and (frame - self.last_builder_train_frame) >= 150:
            if (self.gla_workers_retrain_needed > 0 or self.gla_extra_workers_built < 2) and cash_box[0] >= 200 and frame >= 45:
                self.last_builder_train_frame = frame
                if self.gla_workers_retrain_needed > 0:
                    self.gla_workers_retrain_needed -= 1
                else:
                    self.gla_extra_workers_built += 1
                cash_box[0] -= 200
                self._note(frame, f"train backup AP_CoalitionGLAWorker (pending={self.gla_workers_retrain_needed}, extra={self.gla_extra_workers_built})")
                actions.append({"type": "build", "template": self.GLA_BUILDER, "softFailOnQueue": True})
            elif self.dozer_retrain_queue and cash_box[0] >= 1000:
                b_pick = self.dozer_retrain_queue.pop(0)
                self.last_builder_train_frame = frame
                cash_box[0] -= 1000
                self._note(frame, f"retrain_dozer {b_pick}")
                actions.append({"type": "build", "template": b_pick, "softFailOnQueue": True})
            elif builder_cnt < 3 and cash_box[0] >= 1000:
                self.last_builder_train_frame = frame
                b_pick = self.GLA_BUILDER if int(all_s.get("GLASupplyStash", 0)) == 0 else self.USA_BUILDER
                cash_box[0] -= (200 if b_pick == self.GLA_BUILDER else 1000)
                self._note(frame, f"rebuild_builder {b_pick}")
                actions.append({"type": "build", "template": b_pick, "softFailOnQueue": True})

        # 6. Parallel 3-Builder Base Infrastructure (USA / China / GLA)
        if len(actions) < max_orders:
            b_act = self._choose_infrastructure_build(frame, cash_box, all_s, done_s, unfinished, power_prod, power_cons, power_ok, wave_u)
            if b_act is not None:
                actions.append(b_act)

        # 7. Harvester saturation (USA Chinooks / China Supply Trucks) — cap until first War Factory is done
        wf_any_done = (
            self._count_matching(done_s, "AP_CoalitionUSAWarFactory")
            + self._count_matching(done_s, "AP_CoalitionChinaWarFactory")
            + self._count_matching(done_s, "AP_CoalitionGLAArmsDealer")
        ) > 0
        if len(actions) < max_orders and (frame - self.last_harvester_frame) >= 360:
            usa_sup_done = self._count_matching(done_s, "AmericaSupplyCenter")
            chn_sup_done = self._count_matching(done_s, "ChinaSupplyCenter")
            target_harv = 2 * usa_sup_done + 2 * chn_sup_done + (1 if self._count_matching(done_s, "GLASupplyStash") > 0 else 0)
            harv_cap = 5 if wf_any_done else 3
            if harvester_cnt < min(harv_cap, target_harv):
                if usa_sup_done > 0 and cash_box[0] >= 1200 and (wf_any_done or harvester_cnt < 2):
                    harv_t = "AirF_AmericaVehicleChinook"
                    self.last_harvester_frame = frame
                    cash_box[0] -= 1200
                    self._note(frame, f"train harvester {harv_t}")
                    actions.append({"type": "build", "template": harv_t, "softFailOnQueue": True})
                elif chn_sup_done > 0 and cash_box[0] >= 600:
                    self.last_harvester_frame = frame
                    cash_box[0] -= 600
                    self._note(frame, "train harvester ChinaVehicleSupplyTruck")
                    actions.append({"type": "build", "template": "ChinaVehicleSupplyTruck", "softFailOnQueue": True})

        # 8. Core Coalition upgrades
        if len(actions) < max_orders and (frame - self.last_upgrade_frame) >= 450 and cash_box[0] >= 1600:
            u_act = self._choose_upgrade(frame, cash_box, done_s)
            if u_act is not None:
                actions.append(u_act)

        # 9. Repair damaged base structures (matches ap_bot/defense.py selector contract)
        damaged = list(status.get("localDamagedStructures") or [])
        if len(actions) < max_orders and damaged and (frame - self.last_repair_frame) >= 420:
            worst = min(damaged, key=lambda d: float(d.get("hpPct", 100.0)))
            if float(worst.get("hpPct", 100.0)) < 75.0:
                self.last_repair_frame = frame
                self._note(frame, f"repair {worst.get('template')} ({worst.get('hpPct', 0):.0f}%)")
                actions.append({
                    "type": "command",
                    "verb": "repair",
                    "kindOf": "DOZER",
                    "idleOnly": True,
                    "maxCount": 1,
                    "targetObjectId": int(worst["objectId"]),
                    "allowEmptySelector": True,
                    "allowMissingTarget": True,
                    "allowUnable": True,
                })

        # 10. Combined-Arms Coalition Army Production
        if len(actions) < max_orders and (frame - self.last_unit_frame) >= 120:
            u_prod = self._choose_unit_production(frame, cash_box, all_s, done_s, army_tmpls, wave_u, army_cnt)
            if u_prod is not None:
                actions.append(u_prod)

        # 11. Seal-First Massed Push & Continuous Reinforcement
        if len(actions) < max_orders:
            t_act = self._choose_tactics(frame, base_anchor, vis_enemy, army_cnt, mobile_cnt, wave_u, cc_hp_pct)
            if t_act is not None:
                actions.append(t_act)

        self.stats["totalOrders"] += len(actions)
        step_frames = 60 if (wave_u > 0 or self.pushing) else 90
        cmd: dict[str, Any] = {"sequence": self.seq, "command": "step", "frames": step_frames}
        if actions:
            cmd["appendActions"] = actions
        return cmd

    def _choose_infrastructure_build(
        self,
        frame: int,
        cash_box: list[int],
        all_s: dict[str, int],
        done_s: dict[str, int],
        unfinished: list[dict[str, Any]],
        power_prod: int,
        power_cons: int,
        power_ok: bool,
        wave_u: int = 0,
    ) -> dict[str, Any] | None:
        cash = cash_box[0]
        usa_pp = self._count_matching(all_s, "AmericaPowerPlant")
        usa_pp_done = self._count_matching(done_s, "AmericaPowerPlant")
        chn_pp = self._count_matching(all_s, "ChinaPowerPlant")
        chn_pp_done = self._count_matching(done_s, "ChinaPowerPlant")
        any_pp_done = (usa_pp_done + chn_pp_done) >= 1
        usa_sup = self._count_matching(all_s, "AmericaSupplyCenter")
        usa_sup_done = self._count_matching(done_s, "AmericaSupplyCenter")
        chn_sup = self._count_matching(all_s, "ChinaSupplyCenter")
        gla_sup = self._count_matching(all_s, "GLASupplyStash")
        usa_rax = self._count_matching(all_s, "AP_CoalitionUSABarracks")
        chn_rax = self._count_matching(all_s, "AP_CoalitionChinaBarracks")
        gla_rax = self._count_matching(all_s, "AP_CoalitionGLABarracks")
        usa_wf = self._count_matching(all_s, "AP_CoalitionUSAWarFactory")
        chn_wf = self._count_matching(all_s, "AP_CoalitionChinaWarFactory")
        gla_ad = self._count_matching(all_s, "AP_CoalitionGLAArmsDealer")
        usa_wf_done = self._count_matching(done_s, "AP_CoalitionUSAWarFactory")
        chn_wf_done = self._count_matching(done_s, "AP_CoalitionChinaWarFactory")
        usa_air = self._count_matching(all_s, "AP_CoalitionUSAAirfield")
        chn_air = self._count_matching(all_s, "AP_CoalitionChinaAirfield")
        strat = self._count_matching(all_s, "AmericaStrategyCenter")
        prop = self._count_matching(all_s, "ChinaPropagandaCenter")
        palace = self._count_matching(all_s, "GLAPalace")
        strat_done = self._count_matching(done_s, "AmericaStrategyCenter") >= 1
        prop_done = self._count_matching(done_s, "ChinaPropagandaCenter") >= 1
        palace_done = self._count_matching(done_s, "GLAPalace") >= 1
        drops = self._count_matching(all_s, "AmericaSupplyDropZone")
        inet = self._count_matching(all_s, "ChinaInternetCenter")
        bmkt = self._count_matching(all_s, "GLABlackMarket")
        pats = self._count_matching(all_s, "AmericaPatriotBattery")
        gatts = self._count_matching(all_s, "ChinaGattlingCannon")
        tuns = self._count_matching(all_s, "AP_CoalitionTunnel")
        stings = self._count_matching(all_s, "AP_CoalitionStinger")
        sw_p = self._count_matching(all_s, "ParticleCannonUplink")
        sw_n = self._count_matching(all_s, "NuclearMissileLauncher")
        sw_s = self._count_matching(all_s, "ScudStorm")

        can_usa = (
            (frame >= self.dozer_block_until[self.USA_BUILDER])
            and (self.USA_BUILDER not in self.dozer_retrain_queue)
            and (self.USA_BUILDER not in self.missing_builder_templates)
            and self._can_order_builder(self.USA_BUILDER, frame, unfinished)
        )
        can_chn = (
            (frame >= self.dozer_block_until[self.CHINA_BUILDER])
            and (self.CHINA_BUILDER not in self.dozer_retrain_queue)
            and (self.CHINA_BUILDER not in self.missing_builder_templates)
            and self._can_order_builder(self.CHINA_BUILDER, frame, unfinished)
        )
        gla_safe = (
            (frame >= self.gla_block_until)
            and (self.gla_workers_retrain_needed == 0)
            and (not self.gla_wait_builder_increase)
            and (self.GLA_BUILDER not in self.missing_builder_templates)
            and (wave_u < 5)
        )
        can_gla = gla_safe and self._can_order_builder(self.GLA_BUILDER, frame, unfinished)
        gla_def_unfinished = any(
            any(tok in str(row.get("template", "")).lower() for tok in ("ap_coalitiontunnel", "ap_coalitionstinger"))
            for row in unfinished
        )

        def can_try(tmpl: str) -> bool:
            return frame >= self.prereq_retry_after.get(tmpl, -1)

        # Priority A: Power (USA/China shared grid!)
        power_low = (not power_ok) or (usa_pp + chn_pp == 0) or (power_prod <= power_cons + 4)
        if power_low and (usa_pp + chn_pp) < 16:
            if can_usa and cash >= 800 and can_try("SupW_AmericaPowerPlant"):
                cost = 800 if 2 in self.unlocked_gens else 1000
                return self._emit_struct(self.USA_BUILDER, "SupW_AmericaPowerPlant", cc_offset(-140 - usa_pp * 55, -180 - (usa_pp % 3) * 80), cost, frame, cash_box, f"usa_pp_{usa_pp+1}")
            if can_chn and cash >= 1000 and can_try("Nuke_ChinaPowerPlant"):
                return self._emit_struct(self.CHINA_BUILDER, "Nuke_ChinaPowerPlant", cc_offset(-180 - chn_pp * 55, 160 + (chn_pp % 3) * 80), 1000, frame, cash_box, f"chn_pp_{chn_pp+1}")

        # Priority B: Primary economy (GLA Stash + USA/China Supply Centers) — finish before barracks/tech!
        if can_gla and gla_sup == 0 and cash >= 1500 and can_try("GLASupplyStash"):
            return self._emit_struct(self.GLA_BUILDER, "GLASupplyStash", {"x": BOSS_PRIMARY_DOCK[0], "y": BOSS_PRIMARY_DOCK[1]}, 1500, frame, cash_box, "gla_supply_1")
        if can_usa and usa_sup == 0 and any_pp_done and cash >= 2000 and can_try("AmericaSupplyCenter"):
            return self._emit_struct(self.USA_BUILDER, "AmericaSupplyCenter", {"x": BOSS_PRIMARY_DOCK[0], "y": BOSS_PRIMARY_DOCK[1]}, 2000, frame, cash_box, "usa_supply_1")
        if can_chn and chn_sup == 0 and any_pp_done and cash >= 1500 and can_try("ChinaSupplyCenter"):
            return self._emit_struct(self.CHINA_BUILDER, "ChinaSupplyCenter", cc_offset(140, -180), 1500, frame, cash_box, "chn_supply_1")
        if (usa_sup == 0 or chn_sup == 0) and any_pp_done and cash < 2000:
            return None

        # Priority C: Always-unblocked Barracks (kept tucked safely behind/beside CC!)
        if can_usa and usa_rax == 0 and any_pp_done and cash >= 600 and can_try("AP_CoalitionUSABarracks"):
            return self._emit_struct(self.USA_BUILDER, "AP_CoalitionUSABarracks", cc_offset(-40, 170), 600, frame, cash_box, "usa_rax_1")
        if can_chn and chn_rax == 0 and any_pp_done and cash >= 500 and can_try("AP_CoalitionChinaBarracks"):
            return self._emit_struct(self.CHINA_BUILDER, "AP_CoalitionChinaBarracks", cc_offset(-60, -200), 500, frame, cash_box, "chn_rax_1")
        if can_gla and gla_rax == 0 and gla_sup >= 1 and cash >= 500 and can_try("AP_CoalitionGLABarracks"):
            return self._emit_struct(self.GLA_BUILDER, "AP_CoalitionGLABarracks", cc_offset(-20, -180), 500, frame, cash_box, "gla_rax_1")

        # Priority D: Opening War Factories / Arms Dealer (build USA/China WFs BEFORE spamming turrets!)
        gla_rax_done = self._count_matching(done_s, "AP_CoalitionGLABarracks") >= 1
        wf_needed = self._has_group("Shared_WarFactoriesArmsDealers") and ((usa_wf == 0 and usa_sup >= 1) or (chn_wf == 0 and chn_sup >= 1))
        if self._has_group("Shared_WarFactoriesArmsDealers"):
            if can_chn and chn_wf == 0 and chn_sup >= 1 and cash >= 2000 and can_try("AP_CoalitionChinaWarFactory"):
                return self._emit_struct(self.CHINA_BUILDER, "AP_CoalitionChinaWarFactory", cc_offset(80, 150), 2000, frame, cash_box, "chn_wf_1")
            if can_usa and usa_wf == 0 and usa_sup >= 1 and cash >= 2000 and can_try("AP_CoalitionUSAWarFactory"):
                return self._emit_struct(self.USA_BUILDER, "AP_CoalitionUSAWarFactory", cc_offset(60, -130), 2000, frame, cash_box, "usa_wf_1")
            if can_gla and gla_ad == 0 and gla_sup >= 1 and (not wf_needed) and cash >= 2500 and can_try("AP_CoalitionGLAArmsDealer"):
                return self._emit_struct(self.GLA_BUILDER, "AP_CoalitionGLAArmsDealer", cc_offset(-40, -260), 2500, frame, cash_box, "gla_ad_1")

        # Priority E: Base Defenses (only spend AFTER USA/China WFs are down, unless WF not unlocked!)
        if self._has_group("Shared_BaseDefenses") and (not wf_needed or wave_u >= 5):
            if can_usa and pats < 2 and usa_pp_done >= 1 and cash >= 1100 and can_try("SupW_AmericaPatriotBattery"):
                p_off = cc_offset(200 + pats * 40, -90 + pats * 140)
                return self._emit_struct(self.USA_BUILDER, "SupW_AmericaPatriotBattery", p_off, 1000, frame, cash_box, f"usa_patriot_{pats+1}")
            if can_chn and gatts < 2 and chn_pp_done >= 1 and cash >= 1300 and can_try("ChinaGattlingCannon"):
                g_off = cc_offset(220, -40 + gatts * 140)
                return self._emit_struct(self.CHINA_BUILDER, "ChinaGattlingCannon", g_off, 1200, frame, cash_box, f"chn_gatt_{gatts+1}")
            if can_gla and (not gla_def_unfinished) and tuns < 1 and gla_rax_done and cash >= 800 and can_try("AP_CoalitionTunnel"):
                t_off = cc_offset(160, -140 + tuns * 140)
                return self._emit_struct(self.GLA_BUILDER, "AP_CoalitionTunnel", t_off, 800, frame, cash_box, f"gla_tunnel_{tuns+1}")
            if can_gla and (not gla_def_unfinished) and stings < 1 and gla_rax_done and cash >= 900 and can_try("AP_CoalitionStinger"):
                s_off = cc_offset(190, -60 + stings * 150)
                return self._emit_struct(self.GLA_BUILDER, "AP_CoalitionStinger", s_off, 900, frame, cash_box, f"gla_stinger_{stings+1}")

        # Priority F: Tech Tier 3 (Palace / Strategy / Propaganda)
        if self._has_group("Shared_StrategyBuildings"):
            if can_gla and palace == 0 and self._count_matching(done_s, "AP_CoalitionGLAArmsDealer") >= 1 and cash >= 2500 and can_try("GLAPalace"):
                return self._emit_struct(self.GLA_BUILDER, "GLAPalace", cc_offset(-180, -300), 2500, frame, cash_box, "gla_palace")
            if can_usa and strat == 0 and usa_wf_done >= 1 and cash >= 2500 and can_try("AmericaStrategyCenter"):
                return self._emit_struct(self.USA_BUILDER, "AmericaStrategyCenter", cc_offset(-140, 60), 2500, frame, cash_box, "usa_strat")
            if can_chn and prop == 0 and chn_wf_done >= 1 and cash >= 2000 and can_try("ChinaPropagandaCenter"):
                return self._emit_struct(self.CHINA_BUILDER, "ChinaPropagandaCenter", cc_offset(-100, -40), 2000, frame, cash_box, "chn_prop")

        # Priority G: Secondary Income (Black Market / Drop Zone / Internet Center)
        if self._has_group("Shared_AltMoneyBuildings"):
            if can_gla and palace_done and bmkt < 3 and cash >= 2500 and can_try("GLABlackMarket"):
                return self._emit_struct(self.GLA_BUILDER, "GLABlackMarket", cc_offset(-260, -260 - bmkt * 90), 2500, frame, cash_box, f"gla_bmkt_{bmkt+1}")
            if can_usa and strat_done and drops < 3 and cash >= 2500 and can_try("AmericaSupplyDropZone"):
                return self._emit_struct(self.USA_BUILDER, "AmericaSupplyDropZone", cc_offset(-260 - drops * 70, 120), 2500, frame, cash_box, f"usa_drop_{drops+1}")
            if can_chn and prop_done and inet < 1 and cash >= 2500 and can_try("ChinaInternetCenter"):
                return self._emit_struct(self.CHINA_BUILDER, "ChinaInternetCenter", cc_offset(-280, -100), 2500, frame, cash_box, "chn_inet")

        # Priority H: Airfields
        if self._has_group("Shared_AirFields"):
            if can_usa and usa_air == 0 and usa_sup_done >= 1 and cash >= 1200 and can_try("AP_CoalitionUSAAirfield"):
                return self._emit_struct(self.USA_BUILDER, "AP_CoalitionUSAAirfield", cc_offset(-120, 260), 1000, frame, cash_box, "usa_air_1")
            if can_chn and chn_air == 0 and chn_wf_done >= 1 and cash >= 1200 and can_try("AP_CoalitionChinaAirfield"):
                return self._emit_struct(self.CHINA_BUILDER, "AP_CoalitionChinaAirfield", cc_offset(-220, 220), 1000, frame, cash_box, "chn_air_1")

        # Priority I: Superweapons up to legal Coalition caps (3 Particle / 2 Nuke / 1 SCUD)
        if self._has_group("Shared_Superweapons"):
            p_cost = 3500 if 2 in self.unlocked_gens else 5000
            if can_gla and palace_done and sw_s < self.sw_caps["scud"] and cash >= 5000 and can_try("GLAScudStorm"):
                return self._emit_struct(self.GLA_BUILDER, "GLAScudStorm", cc_offset(-380, -340), 5000, frame, cash_box, "sw_scud_1")
            if can_usa and strat_done and sw_p < self.sw_caps["particle"] and power_prod >= power_cons + 8 and cash >= p_cost and can_try("SupW_AmericaParticleCannonUplink"):
                return self._emit_struct(self.USA_BUILDER, "SupW_AmericaParticleCannonUplink", cc_offset(-340 - sw_p * 90, 260), p_cost, frame, cash_box, f"sw_particle_{sw_p+1}")
            if can_chn and prop_done and sw_n < self.sw_caps["nuke"] and power_prod >= power_cons + 8 and cash >= 5000 and can_try("Nuke_ChinaNuclearMissileLauncher"):
                return self._emit_struct(self.CHINA_BUILDER, "Nuke_ChinaNuclearMissileLauncher", cc_offset(-360 - sw_n * 90, -200), 5000, frame, cash_box, f"sw_nuke_{sw_n+1}")

        return None

    def _choose_upgrade(self, frame: int, cash_box: list[int], done_s: dict[str, int]) -> dict[str, Any] | None:
        # Foundry v3 runs with upgradeMode=free-v3 (upgrades unlock via AP free-upgrade items,
        # not manual purchase buttons; manual purchase actions are blocked by design).
        del frame, cash_box, done_s
        return None

    def _choose_unit_production(
        self,
        frame: int,
        cash_box: list[int],
        all_s: dict[str, int],
        done_s: dict[str, int],
        army_tmpls: dict[str, int],
        wave_u: int,
        army_cnt: int,
    ) -> dict[str, Any] | None:
        cash = cash_box[0]
        # Reserve cash for War Factories / Tech Tier 3 / SWs when base isn't actively swarmed
        reserve = 0
        if wave_u <= 4 and army_cnt >= 3:
            need_wf = self._has_group("Shared_WarFactoriesArmsDealers") and (
                (self._count_matching(done_s, "ChinaSupplyCenter") >= 1 and self._count_matching(all_s, "AP_CoalitionChinaWarFactory") == 0)
                or (self._count_matching(done_s, "AmericaSupplyCenter") >= 1 and self._count_matching(all_s, "AP_CoalitionUSAWarFactory") == 0)
            )
            need_t3 = self._has_group("Shared_StrategyBuildings") and (
                (self._count_matching(done_s, "AP_CoalitionUSAWarFactory") >= 1 and self._count_matching(all_s, "AmericaStrategyCenter") == 0)
                or (self._count_matching(done_s, "AP_CoalitionChinaWarFactory") >= 1 and self._count_matching(all_s, "ChinaPropagandaCenter") == 0)
            )
            need_sw = self._has_group("Shared_Superweapons") and frame >= 4500 and army_cnt >= 6 and (
                (self._count_matching(done_s, "AmericaStrategyCenter") >= 1 and self._count_matching(all_s, "ParticleCannonUplink") < self.sw_caps["particle"])
                or (self._count_matching(done_s, "ChinaPropagandaCenter") >= 1 and self._count_matching(all_s, "NuclearMissileLauncher") < self.sw_caps["nuke"])
            )
            if need_wf:
                reserve = 2000
            elif need_t3:
                reserve = 2200
            elif need_sw:
                reserve = 3500 if 2 in self.unlocked_gens else 4500

        spend = max(0, cash - reserve)
        usa_rax = self._count_matching(done_s, "AP_CoalitionUSABarracks") > 0
        usa_wf = self._count_matching(done_s, "AP_CoalitionUSAWarFactory") > 0
        usa_air = self._count_matching(done_s, "AP_CoalitionUSAAirfield") > 0
        chn_rax = self._count_matching(done_s, "AP_CoalitionChinaBarracks") > 0
        chn_wf = self._count_matching(done_s, "AP_CoalitionChinaWarFactory") > 0
        chn_air = self._count_matching(done_s, "AP_CoalitionChinaAirfield") > 0
        gla_rax = self._count_matching(done_s, "AP_CoalitionGLABarracks") > 0
        gla_ad = self._count_matching(done_s, "AP_CoalitionGLAArmsDealer") > 0
        strat_done = self._count_matching(done_s, "AmericaStrategyCenter") > 0
        prop_done = self._count_matching(done_s, "ChinaPropagandaCenter") > 0
        palace_done = self._count_matching(done_s, "GLAPalace") > 0

        def q(tmpl: str, cost: int, label: str) -> dict[str, Any]:
            self.last_unit_frame = frame
            cash_box[0] -= cost
            self._note(frame, f"train {label} ({tmpl})")
            return {"type": "build", "template": tmpl, "softFailOnQueue": True}

        # Hackers for sustained China eco (requires Propaganda Center on Coalition China Barracks)
        hacker_t = "Infa_ChinaInfantryHacker"
        if chn_rax and prop_done and self._has_group("Shared_AltMoneyBuildings") and int(army_tmpls.get(hacker_t, 0)) < 4 and spend >= 625:
            return q(hacker_t, 625, "hacker")

        # Heavy Siege & Boss Seal-crackers first
        if chn_wf and prop_done and self._has_group("Shared_Tanks") and int(army_tmpls.get("AP_CoalitionOverlord", 0)) < 6 and spend >= 2400:
            return q("AP_CoalitionOverlord", 2400, "overlord")
        if usa_wf and self._has_group("Shared_Artillery") and int(army_tmpls.get("AmericaVehicleTomahawk", 0)) < 4 and spend >= 1300:
            return q("AmericaVehicleTomahawk", 1300, "tomahawk")
        if gla_ad and palace_done and self._has_group("Shared_Artillery") and int(army_tmpls.get("AP_CoalitionSCUD", 0)) < 4 and spend >= 1350:
            return q("AP_CoalitionSCUD", 1350, "scud")
        if chn_air and self._has_group("Shared_ComanchesHelixes") and int(army_tmpls.get("AP_CoalitionHelix", 0)) < 3 and spend >= 1800:
            return q("AP_CoalitionHelix", 1800, "helix")
        if usa_air and self._has_group("Shared_PlaneTypeAircraft"):
            jet_t = "SupW_AmericaJetAurora" if (2 in self.unlocked_gens and strat_done and spend >= 2500 and int(army_tmpls.get("SupW_AmericaJetAurora", 0)) < 2) else "AirF_AmericaJetRaptor"
            j_cost = 2500 if "Aurora" in jet_t else 1400
            if int(army_tmpls.get(jet_t, 0)) < 4 and spend >= j_cost:
                return q(jet_t, j_cost, "jet")

        # Reliable main battle tanks & anti-air (incl. GLA Arms Dealer fallback)
        if gla_ad and self._has_group("Shared_Tanks") and int(army_tmpls.get("GLATankMarauder", 0)) < 6 and spend >= 800:
            return q("GLATankMarauder", 800, "marauder")
        if gla_ad and self._has_group("Shared_Tanks") and int(army_tmpls.get("GLATankScorpion", 0)) < 6 and spend >= 600:
            return q("GLATankScorpion", 600, "scorpion")
        if gla_ad and self._has_group("Shared_MachineGunVehicles") and int(army_tmpls.get("GLAVehicleQuadCannon", 0)) < 5 and spend >= 700:
            return q("GLAVehicleQuadCannon", 700, "quad")
        if gla_ad and self._has_group("Shared_Artillery") and palace_done and int(army_tmpls.get("GLAVehicleRocketBuggy", 0)) < 4 and spend >= 900:
            return q("GLAVehicleRocketBuggy", 900, "buggy")
        if chn_wf and self._has_group("Shared_Tanks") and int(army_tmpls.get("AP_CoalitionBattleMaster", 0)) < 8 and spend >= 1000:
            return q("AP_CoalitionBattleMaster", 1000, "battlemaster")
        if chn_wf and self._has_group("Shared_MachineGunVehicles") and int(army_tmpls.get("ChinaTankGattling", 0)) < 4 and spend >= 700:
            return q("ChinaTankGattling", 700, "gatt_tank")
        if usa_wf and self._has_group("Shared_Tanks"):
            tank_t = "Lazr_AmericaTankCrusader" if 1 in self.unlocked_gens else "AP_CoalitionCrusader"
            t_cost = 900 if "Lazr_" in tank_t else 750
            if int(army_tmpls.get(tank_t, 0)) < 6 and spend >= t_cost:
                return q(tank_t, t_cost, "usa_tank")
        if usa_wf and self._has_group("Shared_InfantryVehicles") and int(army_tmpls.get("AmericaVehicleHumvee", 0)) < 4 and spend >= 700:
            return q("AmericaVehicleHumvee", 700, "humvee")
        if usa_rax and self._has_group("Shared_RocketInfantry") and int(army_tmpls.get("AmericaInfantryMissileDefender", 0)) < 8 and spend >= 300:
            return q("AmericaInfantryMissileDefender", 300, "missile_def")
        if chn_rax and self._has_group("Shared_RocketInfantry") and int(army_tmpls.get("ChinaInfantryTankHunter", 0)) < 6 and spend >= 300:
            return q("ChinaInfantryTankHunter", 300, "tank_hunter")
        if gla_rax and self._has_group("Shared_RocketInfantry") and int(army_tmpls.get("GLAInfantryTunnelDefender", 0)) < 6 and spend >= 300:
            return q("GLAInfantryTunnelDefender", 300, "rpg_trooper")

        return None

    def _choose_tactics(
        self,
        frame: int,
        base_anchor: tuple[float, float],
        vis_enemy: list[dict[str, Any]],
        army_cnt: int,
        mobile_cnt: int,
        wave_u: int,
        cc_hp_pct: float,
    ) -> dict[str, Any] | None:
        # Expire stale blacklists
        self.ignored_targets = {tid: until for tid, until in self.ignored_targets.items() if frame < until}

        push_threshold = 10 if len(self.unlocked_gens) >= 9 else 12
        # Stage forward early between waves
        if not self.pushing and wave_u == 0 and army_cnt >= 3 and frame >= 1500 and (frame - self.last_stage_frame) >= 300:
            self.last_stage_frame = frame
            return {
                "type": "command",
                "verb": "attack_move",
                "near": {"anchor": "local_cc"},
                "radius": 800.0,
                "idleOnly": True,
                "groundOnly": True,
                "combatOnly": True,
                "excludeGarrisoned": True,
                "pos": cc_offset(320, 0, anchor_xy=base_anchor, use_absolute=True),
                "allowEmptySelector": True,
            }

        # Launch or continue Seal-first push
        if not self.pushing:
            if mobile_cnt >= push_threshold and frame >= 3600 and wave_u <= 4 and cc_hp_pct >= 75.0 and (frame - self.last_push_frame) >= 420:
                self.pushing = True
                self.last_push_frame = frame
            else:
                return None

        if self.pushing:
            if mobile_cnt <= 3:
                self.pushing = False
                self.current_target_id = None
                return None
            if (frame - self.last_reinforce_frame) < 270:
                return None
            self.last_reinforce_frame = frame

            tgt = pick_boss_target(
                vis_enemy,
                base_anchor,
                prefer_seals=True,
                ignored_ids=set(self.ignored_targets.keys()),
                sticky_target_id=self.current_target_id,
            )
            if tgt is not None:
                tid = int(tgt.get("objectId", -1))
                hp = float(tgt.get("hpPct", 100.0))
                if tid != self.current_target_id:
                    self.current_target_id = tid
                    self.target_started_frame = frame
                    self.target_best_hp = hp
                else:
                    if hp < self.target_best_hp - 1.5:
                        self.target_best_hp = hp
                        self.target_started_frame = frame
                    elif (frame - self.target_started_frame) > 2700:
                        self.ignored_targets[tid] = frame + 3600
                        self.current_target_id = None
                pos = {"x": float(tgt["x"]), "y": float(tgt["y"])}
                label = f"push_target {tgt.get('template')} ({pos['x']:.0f},{pos['y']:.0f})"
            else:
                sx, sy = BOSS_ENEMY_PERIMETER[self.sweep_idx % len(BOSS_ENEMY_PERIMETER)]
                self.sweep_idx += 1
                pos = {"x": sx, "y": sy}
                label = f"push_sweep ({sx:.0f},{sy:.0f})"
            self.stats["pushOrders"] += 1
            self._note(frame, label)
            return {
                "type": "command",
                "verb": "attack_move",
                "near": {"anchor": "local_cc"},
                "radius": 5200.0,
                "combatOnly": True,
                "includeSupport": True,
                "excludeGarrisoned": True,
                "pos": pos,
                "allowEmptySelector": True,
            }
        return None


def summarize_boss_run(
    profile: dict[str, Any],
    receipt: dict[str, Any],
    events: list[dict[str, Any]],
    horizon_frames: int,
) -> dict[str, Any]:
    """Extract empirical Boss win-requirements metrics from a finished headless run."""
    summary = receipt.get("summary") or {}
    final_frame = int(summary.get("finalFrame", 0) or 0)
    exit_code = int(receipt.get("exitCode", -1))
    windows = int(receipt.get("observedTopLevelWindows", -1))
    timed_out = bool(receipt.get("timedOut", False))

    boss_active_ever = False
    min_seals = 3
    saw_any_seal = False
    first_seal_break_frame: int | None = None
    last_cc_alive = True
    last_cc_hp_pct = 100.0
    last_prod_cnt = 0
    income_earned = 0
    army_peak = 0
    enemy_cc_hp_end: float | None = None
    saw_victory = False
    saw_defeat = False
    final_tier = ""
    sws_fired = 0
    powers_fired = 0
    sciences_purchased = 0
    coalition_cc_present = False
    peak_sw_count = 0
    blocked_prereqs: set[str] = set()

    for ev in events:
        etype = ev.get("event")
        if etype == "action_executed":
            detail = str(ev.get("detail", ""))
            if "soft-skipped structure build (canMake=1) for " in detail:
                blocked_prereqs.add(detail.split(" for ", 1)[1].strip())
                continue
        if etype == "action_executed" and ev.get("ok") is True:
            detail = str(ev.get("detail", ""))
            if detail.startswith("executed special_power "):
                sp = detail[len("executed special_power "):].strip()
                if any(tok in sp for tok in ("ParticleUplinkCannon", "NeutronMissile", "ScudStorm")):
                    sws_fired += 1
                elif any(tok in sp for tok in ("A10Thunderbolt", "ArtilleryBarrage", "DaisyCutter", "EMPPulse", "RebelAmbush", "SneakAttack")):
                    powers_fired += 1
            elif detail.startswith("purchased science "):
                sciences_purchased += 1
            continue

        if etype != "telemetry":
            continue

        frame = int(ev.get("frame", 0))
        ctrs = ev.get("counters") or {}
        if ctrs.get("victory"):
            saw_victory = True
        if ctrs.get("defeat"):
            saw_defeat = True

        structs = ev.get("localStructures") or {}
        if any("ap_coalitioncommandcenter" == k.lower() for k in structs):
            coalition_cc_present = True
        sw_now = sum(
            int(v)
            for k, v in structs.items()
            if any(t in k.lower() for t in ("particlecannonuplink", "nuclearmissilelauncher", "scudstorm"))
        )
        peak_sw_count = max(peak_sw_count, sw_now)

        last_cc_alive = int(ev.get("commandCenterCount", 0)) > 0
        last_cc_hp_pct = float(ev.get("commandCenterHpPct", 0.0))
        last_prod_cnt = int(ev.get("productionBuildingCount", 0))
        income_earned = max(income_earned, int(ev.get("supplyIncomeTotal", 0)))
        army_peak = max(army_peak, int(ev.get("mobileCombatCount", ev.get("armyCount", 0))))

        be = ev.get("bossEncounter")
        if isinstance(be, dict):
            if be.get("active"):
                boss_active_ever = True
            active_seals = int(be.get("activeSeals", 3))
            final_tier = str(be.get("tierName", ""))
            if be.get("active"):
                saw_any_seal = True
                if active_seals < min_seals:
                    if first_seal_break_frame is None and min_seals == 3 and active_seals <= 2:
                        first_seal_break_frame = frame
                    min_seals = active_seals

        for es in ev.get("visibleEnemyStructures") or []:
            if isinstance(es, dict) and _is_command_center(es):
                enemy_cc_hp_end = round(float(es.get("hpPct", 100.0)), 1)

    if saw_victory:
        outcome = "VICTORY"
        enemy_cc_hp_end = 0.0
    elif saw_defeat or (not last_cc_alive and last_prod_cnt == 0 and final_frame > 150):
        outcome = "BASE_WIPED"
    elif not last_cc_alive:
        outcome = "CC_LOST"
    else:
        outcome = "HELD_HORIZON"

    seals_broken = max(0, 3 - min_seals) if saw_any_seal else 0
    passed = (not timed_out and exit_code == 0 and windows == 0 and boss_active_ever and coalition_cc_present)

    return {
        "profileId": profile["id"],
        "label": profile["label"],
        "tier": profile["tier"],
        "initialCash": int(profile["initialCash"]),
        "unlockedGenerals": list(profile["unlockedGenerals"]),
        "superweaponCaps": superweapon_caps_for_generals(profile["unlockedGenerals"]),
        "passed": passed,
        "outcome": outcome,
        "finalFrame": final_frame,
        "finalMinute": round(final_frame / 1800.0, 2),
        "horizonMinutes": round(horizon_frames / 1800.0, 1),
        "wallClockSeconds": round(float(receipt.get("wallClockSeconds", 0.0)), 2),
        "exitCode": exit_code,
        "timedOut": timed_out,
        "observedTopLevelWindows": windows,
        "bossEncounterActive": boss_active_ever,
        "coalitionCCPresent": coalition_cc_present,
        "minSealCountReached": min_seals if saw_any_seal else None,
        "sealsBroken": seals_broken,
        "firstSealBreakMinute": round(first_seal_break_frame / 1800.0, 2) if first_seal_break_frame is not None else None,
        "finalTier": final_tier,
        "enemyCcHpPctEnd": enemy_cc_hp_end,
        "playerCcAlive": last_cc_alive,
        "playerCcHpPctEnd": round(last_cc_hp_pct, 1),
        "peakSwCount": peak_sw_count,
        "swsFired": sws_fired,
        "powersFired": powers_fired,
        "sciencesPurchased": sciences_purchased,
        "incomeEarned": income_earned,
        "armyPeak": army_peak,
        "blockedPrereqTemplates": sorted(blocked_prereqs),
        "outputDir": str(receipt.get("outputDir", "")),
        "failureReason": str(summary.get("failureReason", "")),
    }


def recommend_logic_floor(results: list[dict[str, Any]]) -> str:
    """Derive a plain, evidence-based Logic v2 floor conclusion from sweep rows."""
    real = [r for r in results if r.get("tier") != "fixture_comparison" and r.get("passed")]
    if not real:
        return "Insufficient valid runs (0 passed headless runs) to recommend a Boss win floor."

    victories = [r for r in real if r["outcome"] == "VICTORY"]
    breakers = [r for r in real if int(r.get("sealsBroken", 0)) >= 1]

    if victories:
        cheapest = min(victories, key=lambda r: (int(r["initialCash"]), len(r["unlockedGenerals"])))
        return (
            f"Lowest observed VICTORY profile: `{cheapest['profileId']}` "
            f"(${cheapest['initialCash']:,}, {len(cheapest['unlockedGenerals'])} gens, "
            f"finished at {cheapest['finalMinute']:.2f}m, {cheapest['sealsBroken']} seals broken)."
        )
    if breakers:
        best = max(breakers, key=lambda r: (int(r["sealsBroken"]), int(r["armyPeak"]), int(r["incomeEarned"])))
        return (
            f"No full VICTORY inside the bounded horizon; strongest Seal-breaker was `{best['profileId']}` "
            f"({best['sealsBroken']}/3 seals broken, min seals={best['minSealCountReached']}, "
            f"SWs fired={best['swsFired']}, army peak={best['armyPeak']}). "
            f"Re-run with `--horizon-minutes 30` to separate stall vs. true time-to-kill."
        )
    survivors = [r for r in real if r["outcome"] == "HELD_HORIZON"]
    if survivors:
        best = max(survivors, key=lambda r: (int(r["swsFired"]), int(r["armyPeak"]), int(r["incomeEarned"])))
        return (
            f"All profiles held without breaking a Seal within {best['horizonMinutes']}m. "
            f"Strongest eco/pressure: `{best['profileId']}` "
            f"(army peak={best['armyPeak']}, income=${best['incomeEarned']:,}, SWs fired={best['swsFired']}). "
            f"Extend horizon to 25-30m or tune bot Seal scouting/push timing."
        )
    return (
        "All completed non-comparison profiles were defeated before breaking a Seal — "
        "current Boss tier/opening pressure exceeds the tested loadouts."
    )


def render_markdown_report(results: list[dict[str, Any]], *, horizon_minutes: float, runtime_dir: Path) -> str:
    conclusion = recommend_logic_floor(results)
    lines = [
        "# Boss Battle Win-Requirements Sweep (`GC_ChinaBoss` / `FactionAPCoalition`)",
        "",
        f"- **Horizon:** `{horizon_minutes:.1f}` min (`{int(horizon_minutes * 1800)}` logic frames)",
        f"- **Runtime:** `{runtime_dir / 'generalszh.exe'}`",
        f"- **Windows Check:** `{'PASS (0 across all runs)' if all(r.get('observedTopLevelWindows') == 0 for r in results) else 'FAIL'}`",
        f"- **Recommended Logic Floor Conclusion:** {conclusion}",
        "",
        "| Profile | Cash | Gens | Outcome | Seals Broken | Min Seals | 1st Seal (m) | Enemy CC HP% | Player CC | SWs Fired | Income | Army Peak | Win(s) | Wall(s) | Passed |",
        "| :--- | ---: | ---: | :--- | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | ---: | ---: | :---: |",
    ]
    for r in results:
        min_s = "-" if r["minSealCountReached"] is None else str(r["minSealCountReached"])
        first_m = "-" if r["firstSealBreakMinute"] is None else f"{r['firstSealBreakMinute']:.2f}"
        ecc = "-" if r["enemyCcHpPctEnd"] is None else f"{r['enemyCcHpPctEnd']:.1f}%"
        pcc = f"ALIVE ({r['playerCcHpPctEnd']:.0f}%)" if r["playerCcAlive"] else "LOST"
        lines.append(
            f"| `{r['profileId']}` | ${r['initialCash']:,} | {len(r['unlockedGenerals'])} "
            f"| **{r['outcome']}** | {r['sealsBroken']}/3 | {min_s} | {first_m} | {ecc} "
            f"| {pcc} | {r['swsFired']} | ${r['incomeEarned']:,} | {r['armyPeak']} "
            f"| {r['observedTopLevelWindows']} | {r['wallClockSeconds']:.1f} | {'PASS' if r['passed'] else 'FAIL'} |"
        )
    lines += [
        "",
        "## Per-Profile Notes",
        "",
    ]
    for r in results:
        caps = r["superweaponCaps"]
        blocked = r.get("blockedPrereqTemplates") or []
        blocked_txt = f" | blockedPrereqs=`{','.join(blocked)}`" if blocked else ""
        lines.append(
            f"- **`{r['profileId']}`** — {r['label']} | SW caps `{caps['particle']}/{caps['nuke']}/{caps['scud']}` "
            f"| peak SWs built={r['peakSwCount']} | powers={r['powersFired']} | sci={r['sciencesPurchased']} "
            f"| finalTier=`{r['finalTier']}`{blocked_txt} | out=`{r['outputDir']}`"
            + (f" | fail=`{r['failureReason']}`" if r.get("failureReason") else "")
        )
    return "\n".join(lines) + "\n"


def run_single_profile(
    profile: dict[str, Any],
    *,
    out_dir: Path,
    runtime_dir: Path,
    horizon_minutes: float,
    timeout_sec: float,
    stall_timeout_sec: float = 45.0,
    telemetry_interval: int = 90,
) -> dict[str, Any]:
    """Execute one headless FactionAPCoalition run against General Leang on GC_ChinaBoss."""
    pid = str(profile["id"])
    prof_dir = out_dir / pid
    prof_dir.mkdir(parents=True, exist_ok=True)
    horizon_frames = int(round(horizon_minutes * 1800.0))

    artifacts = build_boss_artifacts(profile)
    staged_dir = prof_dir / "staged"
    staged_dir.mkdir(parents=True, exist_ok=True)
    slot_file = staged_dir / "Seed-Slot-Data.json"
    inbound_file = staged_dir / "Bridge-Inbound.json"
    slot_file.write_bytes(artifacts["slotBytes"])
    inbound_file.write_text(json.dumps(artifacts["inbound"], indent=2) + "\n", encoding="utf-8")

    scenario_doc: dict[str, Any] = {
        "scenarioId": pid,
        "description": profile["label"],
        "map": BOSS_MAP_NAME,
        "playerGeneral": "coalition",
        "difficulty": "normal",
        "executionMode": "step_pause",
        "startPaused": True,
        "telemetryIntervalFrames": int(telemetry_interval),
        "maxFrames": horizon_frames + 900,
        "maxWallClockSeconds": int(timeout_sec),
        "initialSeedSlotDataFile": str(slot_file),
        "initialBridgeInboundFile": str(inbound_file),
        "actions": [],
    }
    scenario_path = prof_dir / "scenario.json"
    scenario_path.write_text(json.dumps(scenario_doc, indent=2) + "\n", encoding="utf-8")

    user_data_dir = prof_dir / "UserData"
    (user_data_dir / "Save").mkdir(parents=True, exist_ok=True)
    (user_data_dir / "Archipelago").mkdir(parents=True, exist_ok=True)

    exe_path = runtime_dir / "generalszh.exe"
    cmd = [
        str(exe_path),
        "-headless",
        "-noFPSLimit",
        "-userDataDir",
        str(user_data_dir),
        "-apTestFixture",
        str(scenario_path),
        "-apTestOutputDir",
        str(prof_dir),
    ]

    ctrl = CoalitionBossBot(profile, horizon_frames=horizon_frames)
    ctrl_path = prof_dir / "step-control.json"
    status_path = prof_dir / "step-status.json"
    _write_json_atomic(ctrl_path, ctrl.next_command(None))

    stdout_path = prof_dir / "process-stdout.log"
    stderr_path = prof_dir / "process-stderr.log"
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startupinfo.wShowWindow = 0

    observed_windows: list[dict[str, Any]] = []
    seen_hwnds: set[int] = set()
    timed_out = False
    last_ack = 0
    last_status_time = time.monotonic()
    t0 = time.monotonic()

    events_seen_len = 0
    events_path = prof_dir / "events.jsonl"
    with stdout_path.open("wb") as out_f, stderr_path.open("wb") as err_f:
        proc = subprocess.Popen(
            cmd,
            cwd=str(runtime_dir),
            stdin=subprocess.DEVNULL,
            stdout=out_f,
            stderr=err_f,
            creationflags=creationflags,
            startupinfo=startupinfo,
        )
        try:
            while True:
                for win in fixture.count_top_level_windows_for_pid(proc.pid):
                    if win["hwnd"] not in seen_hwnds:
                        seen_hwnds.add(win["hwnd"])
                        observed_windows.append(win)

                if proc.poll() is not None:
                    break
                if (time.monotonic() - t0) > timeout_sec:
                    timed_out = True
                    proc.kill()
                    proc.wait(timeout=10)
                    break

                status = _read_status(status_path)
                if status is not None and bool(status.get("paused")):
                    ack = int(status.get("acknowledgedSequence", 0))
                    if ack == ctrl.seq and ack > last_ack:
                        last_ack = ack
                        last_status_time = time.monotonic()
                        cur_events = _read_events(events_path)
                        if len(cur_events) > events_seen_len:
                            ctrl.ingest_events(cur_events[events_seen_len:], int(status.get("logicFrame", 0)))
                            events_seen_len = len(cur_events)
                        _write_json_atomic(ctrl_path, ctrl.next_command(status))
                elif (time.monotonic() - last_status_time) > stall_timeout_sec:
                    timed_out = True
                    proc.kill()
                    proc.wait(timeout=5)
                    break
                time.sleep(0.02)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)

    elapsed = round(time.monotonic() - t0, 3)
    exit_code = proc.returncode if proc.returncode is not None else -1
    (prof_dir / "controller-log.json").write_text(json.dumps(ctrl.log, indent=2) + "\n", encoding="utf-8")
    (prof_dir / "controller-stats.json").write_text(json.dumps(ctrl.stats, indent=2) + "\n", encoding="utf-8")

    summary_path = prof_dir / "summary.json"
    summary_data: dict[str, Any] = {}
    if summary_path.is_file():
        try:
            parsed = json.loads(summary_path.read_text(encoding="utf-8", errors="replace"))
            if isinstance(parsed, dict):
                summary_data = parsed
        except json.JSONDecodeError:
            summary_data = {}

    receipt = {
        "profileId": pid,
        "outputDir": str(prof_dir),
        "exitCode": exit_code,
        "timedOut": timed_out,
        "wallClockSeconds": elapsed,
        "observedTopLevelWindows": len(observed_windows),
        "observedWindowsDetail": observed_windows,
        "summary": summary_data,
    }
    events = _read_events(prof_dir / "events.jsonl")
    result = summarize_boss_run(profile, receipt, events, horizon_frames=horizon_frames)
    result["recommendedLogicFloorConclusion"] = ""
    (prof_dir / "boss-result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Headless GC_ChinaBoss Win-Requirements Sweep (FactionAPCoalition)")
    p.add_argument(
        "--profiles",
        default=",".join(DEFAULT_CORE_PROFILES),
        help="Comma-separated profile IDs (or 'all' for all 6 incl. seal_0_baseline_13000).",
    )
    p.add_argument("--horizon-minutes", type=float, default=25.0, help="In-game horizon per run in minutes.")
    p.add_argument("--workers", type=int, default=2, help="Parallel headless engine workers.")
    p.add_argument("--timeout-sec", type=float, default=240.0, help="Wall-clock timeout per run in seconds.")
    p.add_argument("--runtime-dir", type=Path, default=DEFAULT_RUNTIME_DIR, help="Headless fixture runtime dir.")
    p.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR, help="Output directory for JSON + Markdown report.")
    p.add_argument("--list-profiles", action="store_true", help="Print available profiles and exit.")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.list_profiles:
        for pid, prof in BOSS_PROFILES.items():
            caps = superweapon_caps_for_generals(prof["unlockedGenerals"])
            print(f"{pid}: ${prof['initialCash']:,}, gens={len(prof['unlockedGenerals'])}, SW={caps['particle']}/{caps['nuke']}/{caps['scud']} — {prof['label']}")
        return 0

    if args.profiles.strip().lower() == "all":
        selected_ids = list(BOSS_PROFILES.keys())
    else:
        selected_ids = [s.strip() for s in args.profiles.split(",") if s.strip()]
    unknown = [pid for pid in selected_ids if pid not in BOSS_PROFILES]
    if unknown:
        print(f"ERROR: Unknown profiles: {unknown}. Valid: {list(BOSS_PROFILES)}", file=sys.stderr)
        return 2

    out_dir: Path = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    runtime_dir: Path = args.runtime_dir.resolve()
    exe_path = runtime_dir / "generalszh.exe"
    if not exe_path.is_file():
        print(f"ERROR: Missing headless runtime binary at {exe_path}", file=sys.stderr)
        return 2

    print(
        f"[BOSS-SWEEP] Running {len(selected_ids)} profiles | horizon={args.horizon_minutes:.1f}m "
        f"| workers={args.workers} | timeout={args.timeout_sec:.0f}s | out={out_dir}",
        flush=True,
    )
    results_by_id: dict[str, dict[str, Any]] = {}
    t0 = time.monotonic()

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, int(args.workers))) as ex:
        fut_map = {
            ex.submit(
                run_single_profile,
                BOSS_PROFILES[pid],
                out_dir=out_dir,
                runtime_dir=runtime_dir,
                horizon_minutes=float(args.horizon_minutes),
                timeout_sec=float(args.timeout_sec),
            ): pid
            for pid in selected_ids
        }
        for fut in concurrent.futures.as_completed(fut_map):
            pid = fut_map[fut]
            res = fut.result()
            results_by_id[pid] = res
            print(
                f"  [{pid}] {'PASS' if res['passed'] else 'FAIL'} | {res['outcome']} "
                f"| seals={res['sealsBroken']}/3 (min={res['minSealCountReached']}) "
                f"| sws={res['swsFired']} | inc=${res['incomeEarned']:,} | army={res['armyPeak']} "
                f"| win={res['observedTopLevelWindows']} | t={res['wallClockSeconds']:.1f}s",
                flush=True,
            )

    ordered = [results_by_id[pid] for pid in selected_ids]
    conclusion = recommend_logic_floor(ordered)
    for row in ordered:
        row["recommendedLogicFloorConclusion"] = conclusion

    summary_json = {
        "map": BOSS_MAP_NAME,
        "playerGeneral": "FactionAPCoalition",
        "horizonMinutes": float(args.horizon_minutes),
        "runtimeDir": str(runtime_dir),
        "wallClockTotalSeconds": round(time.monotonic() - t0, 2),
        "allZeroWindows": all(int(r["observedTopLevelWindows"]) == 0 for r in ordered),
        "recommendedLogicFloorConclusion": conclusion,
        "results": ordered,
    }
    (out_dir / "boss-sweep-summary.json").write_text(json.dumps(summary_json, indent=2) + "\n", encoding="utf-8")
    md_path = out_dir / "BOSS-WIN-REQUIREMENTS.md"
    md_path.write_text(render_markdown_report(ordered, horizon_minutes=float(args.horizon_minutes), runtime_dir=runtime_dir), encoding="utf-8")
    print(f"[BOSS-SWEEP] Done in {summary_json['wallClockTotalSeconds']:.1f}s -> {md_path}", flush=True)
    print(f"[BOSS-SWEEP] Conclusion: {conclusion}", flush=True)

    return 0 if all(r["passed"] and r["observedTopLevelWindows"] == 0 for r in ordered) else 1


if __name__ == "__main__":
    raise SystemExit(main())
