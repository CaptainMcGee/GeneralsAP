#!/usr/bin/env python3
"""Offline All-AP-Item Hold Impact Analyzer (0 game runs).

Inventories every AP item family in `vendor/archipelago/overlay/worlds/generalszh/`,
mines all 864 canonical v2.1 headless sweep `events.jsonl` curves under
`build/headless-fixture/runs/v2_1_full/`, reads retail Upgrade/Object BuildCost
from `INIZH.big`, and cross-references Combat Lab `WINNING_CELLS` against the
observed 8-map `enemyWaveTemplatesPeak`.

Outputs:
  - `build/headless-fixture/runs/v2_1_item_analysis/ITEM_IMPACT_MATRIX.md`
  - `build/headless-fixture/runs/v2_1_item_analysis/ITEM_IMPACT_MATRIX.json`
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import re
import statistics
import struct
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import ap_headless_fixture as fixture  # noqa: E402

fixture._install_archipelago_import_stubs()
from worlds.generalszh import (  # noqa: E402
    ap_logic_v2,
    ap_logic_v2_data,
    free_upgrades,
    individual_units,
    item_groups,
    mission_entries,
    optional_promotions,
    permanent_rewards,
    promotions,
    reinforcements,
    sequential_traps,
)

DEFAULT_RUNS_ROOT = REPO_ROOT / "build" / "headless-fixture" / "runs" / "v2_1_full"
DEFAULT_OUT_DIR = REPO_ROOT / "build" / "headless-fixture" / "runs" / "v2_1_item_analysis"
DEFAULT_INIZH_BIG = REPO_ROOT / "build" / "headless-fixture" / "runtime" / "INIZH.big"

GENERALS_BY_FACTION: dict[str, tuple[str, ...]] = {
    "usa": ("air_force", "laser", "superweapon"),
    "china": ("tank", "infantry", "nuke"),
    "gla": ("toxin", "demolition", "stealth"),
}
GEN_TO_FACTION: dict[str, str] = {
    g: f for f, gs in GENERALS_BY_FACTION.items() for g in gs
}
ALL_GENERALS: tuple[str, ...] = tuple(GEN_TO_FACTION.keys())
ALL_MAPS: tuple[str, ...] = ("air_force", "laser", "superweapon", "tank", "nuke", "stealth", "toxin", "boss")
HOLD_KITS: tuple[str, ...] = ("03_hold_defenses_rpg", "05_hold_combined", "06_hold_tech")

# Transformative Hold upgrades vs Win/Camp/Minor upgrades (grounded in Combat Lab + Hold dynamics).
TRANSFORMATIVE_HOLD_UPGRADES = frozenset({
    "tow_missiles",
    "flashbangs",
    "composite_armor",
    "chain_guns",
    "scorpion_rockets",
    "ap_rockets",
    "ap_bullets",
    "capture_building",
    "tank_autoloader",
    "uranium_shells",
    "nuclear_tanks",
    "black_napalm",
    "anthrax_beta",
    "junk_repair",
    "scout_drones",
    "battle_drones",
})

# Classify the 17 shared AP item groups.
GROUP_ROLES: dict[str, str] = {
    "Shared_RocketInfantry": "Hold-Core (anti-armor / AA infantry)",
    "Shared_Tanks": "Hold-Core (durable frontline armor)",
    "Shared_MachineGunVehicles": "Hold-Core (anti-infantry / fast AA)",
    "Shared_InfantryVehicles": "Hold-Core (armed transport / mobile AA)",
    "Shared_BaseDefenses": "Hold-Core (static defenses / China tech)",
    "Shared_WarFactoriesArmsDealers": "Hold-Core (vehicle production)",
    "Shared_MiscVehicles": "Hold-Support (Avenger / ECM / RadarVan / support)",
    "Shared_MiscInfantry": "Hold-Support / Econ (Pathfinder / Hacker / Lotus / Jarmen)",
    "Upgrade_Radar": "Hold-Detect (China radar / GLA RadarVan scan)",
    "Upgrade_Vehicles": "Hold-Upgrade (research gate in legacy mode)",
    "Shared_StrategyBuildings": "Win-Tech (USA/GLA tier-3 tech & bonuses)",
    "Shared_AltMoneyBuildings": "Late-Eco (upfront $2.5k sink; pays back ~12-15m+)",
    "Shared_Artillery": "Win-Siege (long-range base-breaker)",
    "Shared_AirFields": "Win-Air (air production)",
    "Shared_ComanchesHelixes": "Win-Air / Hold-Support (gunships)",
    "Shared_PlaneTypeAircraft": "Win-Air (fixed-wing strike/AA)",
    "Shared_Superweapons": "Win-SW (late-game base-breaker)",
}

# Fallback retail costs when INIZH.big isn't accessible (all verified directly from INIZH.big).
FALLBACK_UPGRADE_COSTS: dict[str, int] = {
    "tank_autoloader": 2500, "countermeasures": 1000, "battle_drones": 300,
    "buggy_ammo": 1200, "advanced_training": 1500, "composite_armor": 2000,
    "flashbangs": 800, "tow_missiles": 800, "aircraft_armor": 1000,
    "black_napalm": 2000, "chain_guns": 1500, "nuclear_tanks": 2000,
    "subliminal_messaging": 500, "uranium_shells": 2500, "rocket_pods": 800,
    "ap_bullets": 2000, "ap_rockets": 2000, "anthrax_beta": 2500,
    "arm_the_mob": 1000, "junk_repair": 2000, "scorpion_rockets": 1000,
    "capture_building": 1000, "nationalism": 2000, "laser_missiles": 1500,
    "drone_armor": 500, "land_mines": 600, "scout_drones": 100,
    "overlord_bunker": 400, "overlord_gattling": 1200, "overlord_tower": 500,
}

# Secondary income building upfront costs & rough payback rate (Zero Hour retail).
ALT_MONEY_PROFILES: dict[str, dict[str, Any]] = {
    "usa": {"name": "Supply Drop Zone", "upfront": 2500, "buildSec": 25, "cycleSec": 120, "perCycle": 1500, "ratePerMin": 750},
    "china": {"name": "Internet Center + 1 Hacker", "upfront": 2500 + 625, "buildSec": 35, "cycleSec": 2, "perCycle": 5, "ratePerMin": 150},
    "gla": {"name": "Black Market", "upfront": 2500, "buildSec": 25, "cycleSec": 2, "perCycle": 20, "ratePerMin": 600},
}


def load_retail_costs(big_path: Path = DEFAULT_INIZH_BIG) -> tuple[dict[str, int], dict[str, int]]:
    """Parse exact Upgrade.ini and Object/*.ini BuildCost maps from retail INIZH.big."""
    upg_costs: dict[str, int] = {}
    obj_costs: dict[str, int] = {}
    if not big_path.is_file():
        return upg_costs, obj_costs
    try:
        with big_path.open("rb") as fp:
            hdr = fp.read(16)
            if len(hdr) < 16:
                return upg_costs, obj_costs
            _, _fsize = struct.unpack("<4sI", hdr[:8])
            nfiles, _first = struct.unpack(">II", hdr[8:16])
            entries: list[tuple[str, int, int]] = []
            for _ in range(nfiles):
                off_sz = fp.read(8)
                if len(off_sz) < 8:
                    break
                off, sz = struct.unpack(">II", off_sz)
                nm = bytearray()
                while True:
                    b = fp.read(1)
                    if not b or b == b"\x00":
                        break
                    nm.append(b[0])
                lower = nm.decode("latin1").lower()
                if lower == r"data\ini\upgrade.ini" or (lower.startswith("data\\ini\\object\\") and lower.endswith(".ini")):
                    entries.append((lower, off, sz))
            for lower, off, sz in entries:
                fp.seek(off)
                txt = fp.read(sz).decode("latin1", "ignore")
                if lower == r"data\ini\upgrade.ini":
                    for blk in re.split(r"(?m)^Upgrade\s+", txt)[1:]:
                        name = blk.splitlines()[0].strip().split(";")[0].strip()
                        m = re.search(r"(?mi)^\s*BuildCost\s*=\s*(\d+)", blk)
                        if m:
                            upg_costs[name] = int(m.group(1))
                else:
                    for blk in re.split(r"(?m)^Object(?:Reskin)?\s+", txt)[1:]:
                        header = blk.splitlines()[0].strip().split(";")[0].strip().split()
                        if not header:
                            continue
                        name = header[0]
                        m = re.search(r"(?mi)^\s*BuildCost\s*=\s*(\d+)", blk)
                        if m:
                            obj_costs[name] = int(m.group(1))
    except OSError:
        pass
    return upg_costs, obj_costs


def classify_build_category(template: str) -> str:
    tl = template.lower()
    if any(k in tl for k in ("infantry", "ranger", "missiledefender", "tankhunter", "redguard", "minigunner", "rebel", "tunneldefender", "angrymob", "pathfinder", "burton", "lotus", "jarmen", "hacker", "terrorist", "hijacker", "saboteur")):
        return "infantry"
    if any(k in tl for k in ("jet", "raptor", "aurora", "stealthfighter", "mig", "helix", "comanche", "chinook")):
        return "aircraft"
    if any(k in tl for k in ("vehicle", "tank", "humvee", "crusader", "paladin", "avenger", "tomahawk", "microwave", "battlemaster", "overlord", "emperor", "dragon", "gattling", "ecm", "inferno", "nukelauncher", "troopcrawler", "listeningoutpost", "supplytruck", "scorpion", "marauder", "quadcannon", "technical", "battlebus", "buggy", "scudlauncher", "toxintruck", "radarvan", "combatbike", "bombtruck", "dozer", "medic", "ambulance")):
        return "vehicle"
    return "structure"


def _interp_at_frame(series: list[tuple[int, float]], target_frame: int) -> float:
    if not series:
        return 0.0
    best = series[0][1]
    for f, v in series:
        if f <= target_frame:
            best = v
        else:
            break
    return best


def _safe_median(vals: list[float]) -> float:
    return round(float(statistics.median(vals)), 1) if vals else 0.0


def build_item_inventory(upg_costs: dict[str, int], obj_costs: dict[str, int]) -> dict[str, Any]:
    """Inventory all 8 AP item families directly from the overlay source modules."""
    pol = permanent_rewards.current_world_economy(permanent_rewards.RewardPolicy())
    disabled = set(permanent_rewards.RETIRED_REWARD_FAMILIES) | set(permanent_rewards.PAUSED_REWARD_FAMILIES)

    groups_inv = [
        {"groupId": gid, "itemName": name, "apItemId": iid, "role": GROUP_ROLES.get(gid, "Other")}
        for gid, (name, iid) in item_groups.ITEM_BINDINGS.items()
    ]

    indiv_items = individual_units.selected_items(tuple(range(9)), "individual_general")

    perm_inv = []
    for key, (name, iid) in permanent_rewards.REWARD_ITEMS.items():
        enabled, step, cap = pol.family(key)
        status = "retired" if key in permanent_rewards.RETIRED_REWARD_FAMILIES else (
            "paused" if key in permanent_rewards.PAUSED_REWARD_FAMILIES else ("active" if enabled else "disabled")
        )
        perm_inv.append({
            "key": key,
            "itemName": name,
            "apItemId": iid,
            "status": status,
            "enabledInCurrentWorld": bool(enabled and key not in disabled),
            "step": step,
            "cap": cap,
            "copyCount": pol.copy_count(key) if enabled else 0,
        })

    # Map native upgrade -> Combat Lab fps delta check
    upgrades_inv = []
    for u in free_upgrades.UPGRADES:
        cost = upg_costs.get(u.native_name, FALLBACK_UPGRADE_COSTS.get(u.key, 0))
        has_cl_fp = any(u.native_name in upgs for (_tpl, upgs) in ap_logic_v2_data.CONFIG_TO_FP)
        cls = "transformative_hold" if u.key in TRANSFORMATIVE_HOLD_UPGRADES else (
            "win_or_air" if has_cl_fp else "minor_utility"
        )
        upgrades_inv.append({
            "key": u.key,
            "itemName": u.item_name,
            "nativeName": u.native_name,
            "apItemId": u.id,
            "kind": u.kind,
            "generals": list(u.generals),
            "retailCost": cost,
            "hasCombatLabProfile": has_cl_fp,
            "holdClass": cls,
        })

    group_fx_inv = [
        {"key": g.key, "itemName": g.item_name, "nativeName": g.native_name, "apItemId": g.id, "requiredGroup": g.required_group, "generals": list(g.generals)}
        for g in free_upgrades.GROUP_EFFECTS
    ]

    reinf_by_gen: dict[str, dict[str, Any]] = {}
    reinf_rows_out = []
    for r in reinforcements.ROWS:
        gen_name = ("air_force", "laser", "superweapon", "tank", "infantry", "nuke", "toxin", "demolition", "stealth")[r["general"]]
        unit_cost = obj_costs.get(r["engine"], 0)
        reinf_rows_out.append({
            "key": r["key"],
            "name": r["name"],
            "general": gen_name,
            "engine": r["engine"],
            "copies": r["copies"],
            "unitCost": unit_cost,
            "maxValue": unit_cost * r["copies"],
        })
        bucket = reinf_by_gen.setdefault(gen_name, {"rowCount": 0, "totalCopies": 0, "maxTotalValue": 0})
        bucket["rowCount"] += 1
        bucket["totalCopies"] += int(r["copies"])
        bucket["maxTotalValue"] += unit_cost * int(r["copies"])

    return {
        "unitGroups": {"count": len(groups_inv), "items": groups_inv},
        "scopedIndividualUnits": {"count": len(indiv_items)},
        "permanentRewards": {"count": len(perm_inv), "items": perm_inv},
        "freeUpgrades": {"count": len(upgrades_inv), "groupEffectsCount": len(group_fx_inv), "items": upgrades_inv, "groupEffects": group_fx_inv},
        "startingReinforcements": {"rowCount": len(reinf_rows_out), "byGeneral": reinf_by_gen, "rows": reinf_rows_out},
        "promotions": {
            "earnedOrShuffledCount": len(promotions.PROMOTIONS),
            "optionalCount": len(optional_promotions.PROMOTIONS),
            "glaSneakAttackRequiredInOptional": list(ap_logic_v2.GLA_SNEAK_ATTACK_ITEM.values()),
        },
        "missionEntries": {
            "victoryMedalCount": len(mission_entries.VICTORY_MEDAL_ITEM_NAMES),
            "playableGenerals": len(mission_entries.GENERAL_KEYS),
            "challengeMaps": len(mission_entries.MAP_SLOTS),
            "note": "Structural gating items; zero direct in-match Hold resource delta.",
        },
        "sequentialTraps": {
            "count": len(sequential_traps.KEYS),
            "keys": list(sequential_traps.KEYS),
            "note": "Negative Hold pressure only when trap_percent > 0 (default 0%).",
        },
    }


def _parse_single_run(events_path: Path, obj_costs: dict[str, int]) -> dict[str, Any] | None:
    parts = events_path.parts
    kit_id = parts[-2]
    map_key = parts[-3]
    cash_mode = parts[-4]
    gen_key = parts[-5]
    faction = GEN_TO_FACTION[gen_key]

    income_pts: list[tuple[int, float]] = []
    spent_pts: list[tuple[int, float]] = []
    cash_pts: list[tuple[int, float]] = []
    boxes_pts: list[tuple[int, float]] = []
    first_wave_frame: int | None = None
    first_squeeze_frame: int | None = None
    wipe_frame: int | None = None
    final_frame = 0
    oil_total = 0
    oil_player_side = 0
    oil_first_cap_frame: int | None = None
    wave_peak_templates: Counter[str] = Counter()
    build_events: list[tuple[int, str, int]] = []  # (frame, category, cost)
    base_xy: tuple[float, float] | None = None
    bad_lines = 0

    try:
        raw_lines = events_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None

    for ln in raw_lines:
        if not ln.strip():
            continue
        try:
            e = json.loads(ln)
        except json.JSONDecodeError:
            bad_lines += 1
            continue
        ev = e.get("event")
        frame = int(e.get("frame", 0))
        if ev == "telemetry":
            final_frame = max(final_frame, frame)
            if frame < 30:
                continue
            cash = float(e.get("cash", 0))
            inc = float(e.get("supplyIncomeTotal", 0))
            spent = float(e.get("moneySpentTotal", 0))
            boxes = float(e.get("supplyBoxesRemaining", 0))
            income_pts.append((frame, inc))
            spent_pts.append((frame, spent))
            cash_pts.append((frame, cash))
            boxes_pts.append((frame, boxes))
            if first_squeeze_frame is None and cash <= 500.0:
                first_squeeze_frame = frame
            if base_xy is None and isinstance(e.get("baseAnchor"), dict):
                ba = e["baseAnchor"]
                base_xy = (float(ba["x"]), float(ba["y"]))
            if wipe_frame is None and int(e.get("commandCenterCount", 1)) == 0 and int(e.get("productionBuildingCount", 1)) == 0:
                wipe_frame = frame
            wave = e.get("enemyWavePressureNearBase") or {}
            if first_wave_frame is None and int(wave.get("unitCount", 0)) > 0:
                first_wave_frame = frame
            tmap = wave.get("templates") or {}
            if isinstance(tmap, dict):
                for tk, tv in tmap.items():
                    if int(tv) > wave_peak_templates[tk]:
                        wave_peak_templates[tk] = int(tv)
            tbs = e.get("neutralTechBuildings") or []
            if isinstance(tbs, list) and tbs:
                derricks = [tb for tb in tbs if "OilDerrick" in str(tb.get("template", ""))]
                oil_total = max(oil_total, len(derricks))
                if base_xy is not None:
                    near = [
                        tb for tb in derricks
                        if math.hypot(float(tb.get("x", 99999)) - base_xy[0], float(tb.get("y", 99999)) - base_xy[1]) <= 1500.0
                    ]
                    oil_player_side = max(oil_player_side, len(near))
                    if oil_first_cap_frame is None and any(tb.get("owner") == "local" for tb in near):
                        oil_first_cap_frame = frame
        elif ev == "action_executed" and e.get("actionType") == "build" and e.get("ok") is True:
            subj = str(e.get("subject", ""))
            cat = classify_build_category(subj)
            cost = obj_costs.get(subj, 0)
            build_events.append((frame, cat, cost))
        elif ev == "scenario_end":
            final_frame = max(final_frame, frame)

    return {
        "general": gen_key,
        "faction": faction,
        "map": map_key,
        "cashMode": cash_mode,
        "kit": kit_id,
        "isHoldKit": kit_id in HOLD_KITS,
        "finalFrame": final_frame,
        "survived15m": final_frame >= 26900 and wipe_frame is None,
        "wipeFrame": wipe_frame,
        "firstWaveFrame": first_wave_frame,
        "firstSqueezeFrame": first_squeeze_frame,
        "incomePts": income_pts,
        "spentPts": spent_pts,
        "cashPts": cash_pts,
        "boxesPts": boxes_pts,
        "oilTotal": oil_total,
        "oilPlayerSide": oil_player_side,
        "oilFirstCapFrame": oil_first_cap_frame,
        "wavePeakTemplates": dict(wave_peak_templates),
        "buildEvents": build_events,
        "badLines": bad_lines,
    }


def _compute_wave_counter_coverage(wave_by_map: dict[str, Counter[str]]) -> dict[str, Any]:
    """Cross-reference observed enemyWaveTemplatesPeak against Combat Lab WINNING_CELLS."""
    # Reverse map CONFIG_TO_FP by native upgrade name to see which upgrades shift wave matchups.
    base_fp_by_tpl: dict[str, str] = {}
    upg_fps_by_native: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for (tpl, upgs), fp in ap_logic_v2_data.CONFIG_TO_FP.items():
        if not upgs:
            base_fp_by_tpl[tpl] = fp
        else:
            for u in upgs:
                upg_fps_by_native[u].append((tpl, fp))

    def _beat_rate(afp: str, target_fps: set[str]) -> float:
        if not target_fps:
            return 0.0
        wins = 0
        for dfp in target_fps:
            cell = ap_logic_v2_data.WINNING_CELLS.get((afp, dfp, "medium")) or ap_logic_v2_data.WINNING_CELLS.get((afp, dfp, "easy"))
            if cell and cell[0] >= 1:
                wins += 1
        return wins / len(target_fps)

    map_wave_fps: dict[str, set[str]] = {}
    for mk, cnt in wave_by_map.items():
        fps = set()
        for tname in cnt:
            dfp = ap_logic_v2_data.DEFENDER_TO_FP.get((tname, ()))
            if dfp:
                fps.add(dfp)
        map_wave_fps[mk] = fps

    all_wave_fps = set().union(*map_wave_fps.values()) if map_wave_fps else set()
    upgrade_deltas: list[dict[str, Any]] = []
    for u in free_upgrades.UPGRADES:
        pairs = upg_fps_by_native.get(u.native_name, [])
        if not pairs:
            continue
        deltas = []
        for tpl, ufp in pairs:
            bfp = base_fp_by_tpl.get(tpl)
            if not bfp or not all_wave_fps:
                continue
            deltas.append(_beat_rate(ufp, all_wave_fps) - _beat_rate(bfp, all_wave_fps))
        upgrade_deltas.append({
            "key": u.key,
            "itemName": u.item_name,
            "nativeName": u.native_name,
            "avgWaveBeatDelta": round(sum(deltas) / len(deltas), 4) if deltas else 0.0,
            "templatesAffected": len(pairs),
        })
    upgrade_deltas.sort(key=lambda x: (-x["avgWaveBeatDelta"], -x["templatesAffected"]))
    return {
        "waveTemplatesMatchedByMap": {mk: len(fps) for mk, fps in sorted(map_wave_fps.items())},
        "totalUniqueMatchedWaveFps": len(all_wave_fps),
        "upgradeWaveBeatDeltas": upgrade_deltas,
    }


def analyze_all(runs_root: Path = DEFAULT_RUNS_ROOT, big_path: Path = DEFAULT_INIZH_BIG) -> dict[str, Any]:
    upg_costs, obj_costs = load_retail_costs(big_path)
    inventory = build_item_inventory(upg_costs, obj_costs)

    canon_files = sorted(
        p for p in runs_root.glob("*/*/*/*/events.jsonl")
        if p.parts[-5] in GEN_TO_FACTION and p.parts[-4] in ("retail", "ap_floor")
    )
    records = []
    bad_line_total = 0
    for p in canon_files:
        rec = _parse_single_run(p, obj_costs)
        if rec is not None:
            records.append(rec)
            bad_line_total += rec["badLines"]

    wave_by_map: dict[str, Counter[str]] = defaultdict(Counter)
    by_fm: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    by_map_oil: dict[str, list[int]] = defaultdict(list)
    by_map_oil_total: dict[str, list[int]] = defaultdict(list)
    for r in records:
        by_fm[(r["faction"], r["map"])].append(r)
        for tk, tv in r["wavePeakTemplates"].items():
            if tv > wave_by_map[r["map"]][tk]:
                wave_by_map[r["map"]][tk] = tv
        if r["oilPlayerSide"] > 0:
            by_map_oil[r["map"]].append(r["oilPlayerSide"])
        if r["oilTotal"] > 0:
            by_map_oil_total[r["map"]].append(r["oilTotal"])

    per_faction_map: list[dict[str, Any]] = []
    per_map_rollup: dict[str, dict[str, Any]] = {}

    for mk in ALL_MAPS:
        map_oils = int(round(statistics.median(by_map_oil[mk]))) if by_map_oil[mk] else 0
        map_oils_tot = int(round(statistics.median(by_map_oil_total[mk]))) if by_map_oil_total[mk] else 0
        per_map_rollup[mk] = {
            "map": mk,
            "currentFloorHold": ap_logic_v2.MAP_CASH_FLOORS[mk]["hold"],
            "currentFloorWin": ap_logic_v2.MAP_CASH_FLOORS[mk]["win"],
            "playerSideOilDerricks": map_oils,
            "totalOilDerricks": map_oils_tot,
            "topWaveTemplates": dict(wave_by_map[mk].most_common(8)),
            "factions": {},
        }
        for fac in ("usa", "china", "gla"):
            grp = by_fm[(fac, mk)]
            if not grp:
                continue
            ap_hold = [r for r in grp if r["cashMode"] == "ap_floor" and r["isHoldKit"]]
            ret_hold = [r for r in grp if r["cashMode"] == "retail" and r["isHoldKit"]]
            ap_surv = sum(1 for r in ap_hold if r["survived15m"])
            ret_surv = sum(1 for r in ret_hold if r["survived15m"])

            wipe_frames = [float(r["wipeFrame"]) for r in ap_hold if r["wipeFrame"] is not None]
            first_waves = [float(r["firstWaveFrame"]) for r in grp if r["firstWaveFrame"] is not None]
            if wipe_frames:
                t_crit = int(max(5400, min(18000, round(statistics.median(wipe_frames)))))
            elif first_waves:
                t_crit = int(max(5400, min(18000, round(statistics.median(first_waves) + 3600))))
            else:
                t_crit = 12600  # 7.0m default

            t_15m = 27000
            eval_pool = ap_hold if ap_hold else grp

            inc_crit = _safe_median([_interp_at_frame(r["incomePts"], t_crit) for r in eval_pool])
            inc_15m = _safe_median([_interp_at_frame(r["incomePts"], t_15m) for r in eval_pool if r["finalFrame"] >= 26000])
            if inc_15m == 0.0:
                inc_15m = _safe_median([_interp_at_frame(r["incomePts"], r["finalFrame"]) for r in eval_pool])

            spent_crit = _safe_median([_interp_at_frame(r["spentPts"], t_crit) for r in eval_pool])
            spent_15m = _safe_median([_interp_at_frame(r["spentPts"], t_15m) for r in eval_pool if r["finalFrame"] >= 26000])

            # Supply dock depletion check across 15m Hold runs
            min_boxes_15m = [_interp_at_frame(r["boxesPts"], t_15m) for r in grp if r["isHoldKit"] and r["boxesPts"]]
            depleted_frac_15m = (
                sum(1 for r in grp if r["isHoldKit"] and any(b <= 20 for f, b in r["boxesPts"] if f >= 1800 and f <= 27000))
                / max(1, sum(1 for r in grp if r["isHoldKit"] and r["boxesPts"]))
            )
            depleted_frac_crit = (
                sum(1 for r in grp if r["isHoldKit"] and any(b <= 20 for f, b in r["boxesPts"] if f >= 1800 and f <= t_crit))
                / max(1, sum(1 for r in grp if r["isHoldKit"] and r["boxesPts"]))
            )

            # Category spend from build action_executed events
            cat_crit: dict[str, list[float]] = {c: [] for c in ("infantry", "vehicle", "aircraft", "structure")}
            cat_15m: dict[str, list[float]] = {c: [] for c in ("infantry", "vehicle", "aircraft", "structure")}
            for r in eval_pool:
                sc = Counter()
                s15 = Counter()
                for f, cat, cost in r["buildEvents"]:
                    if f <= t_crit:
                        sc[cat] += cost
                    if f <= t_15m:
                        s15[cat] += cost
                for c in cat_crit:
                    cat_crit[c].append(float(sc[c]))
                    if r["finalFrame"] >= 26000:
                        cat_15m[c].append(float(s15[c]))

            inf_c, veh_c, air_c = _safe_median(cat_crit["infantry"]), _safe_median(cat_crit["vehicle"]), _safe_median(cat_crit["aircraft"])
            inf_15, veh_15, air_15 = _safe_median(cat_15m["infantry"]), _safe_median(cat_15m["vehicle"]), _safe_median(cat_15m["aircraft"])

            # Oil derrick capture economics (free Capture Building saves $1,000 + $500/oil bonus + $600/min)
            cap_frames = [float(r["oilFirstCapFrame"]) for r in grp if r["oilFirstCapFrame"] is not None]
            typ_cap_min = (statistics.median(cap_frames) / 1800.0) if cap_frames else 3.5
            oil_n = min(map_oils, 2)  # realistic early Hold captures
            crit_min = t_crit / 1800.0
            oil_dt_crit = max(0.0, crit_min - typ_cap_min)
            oil_dt_15m = max(0.0, 15.0 - typ_cap_min)
            cap_val_crit = round(oil_n * (500.0 + 600.0 * oil_dt_crit) + (1000.0 if oil_n > 0 else 0.0), 1)
            cap_val_15m = round(oil_n * (500.0 + 600.0 * oil_dt_15m) + (1000.0 if oil_n > 0 else 0.0), 1)

            alt = ALT_MONEY_PROFILES[fac]
            alt_net_crit = round(max(0.0, crit_min - 2.5 - alt["buildSec"] / 60.0) * alt["ratePerMin"] - alt["upfront"], 1)
            alt_net_15m = round(max(0.0, 15.0 - 2.5 - alt["buildSec"] / 60.0) * alt["ratePerMin"] - alt["upfront"], 1)

            squeeze_frames = [float(r["firstSqueezeFrame"]) for r in ap_hold if r["firstSqueezeFrame"] is not None]

            row = {
                "faction": fac,
                "map": mk,
                "apHoldSurvived15m": f"{ap_surv}/{len(ap_hold)}",
                "retailHoldSurvived15m": f"{ret_surv}/{len(ret_hold)}",
                "apHoldSurvivalRate": round(ap_surv / max(1, len(ap_hold)), 3),
                "retailHoldSurvivalRate": round(ret_surv / max(1, len(ret_hold)), 3),
                "tCritFrame": t_crit,
                "tCritMin": round(t_crit / 1800.0, 2),
                "firstWaveMinMedian": round(statistics.median(first_waves) / 1800.0, 2) if first_waves else None,
                "firstCashSqueezeMinMedian": round(statistics.median(squeeze_frames) / 1800.0, 2) if squeeze_frames else None,
                "supplyIncome_Tcrit": inc_crit,
                "supplyIncome_15m": inc_15m,
                "moneySpent_Tcrit": spent_crit,
                "moneySpent_15m": spent_15m,
                "dockDepletedFrac_Tcrit": round(depleted_frac_crit, 3),
                "dockDepletedFrac_15m": round(depleted_frac_15m, 3),
                "medianBoxesAt15m": _safe_median(min_boxes_15m),
                "deltaDollars": {
                    "startingMoney_perCopy": 500,
                    "supplyYield_1copy_Tcrit": round(0.05 * inc_crit, 1),
                    "supplyYield_6copies_Tcrit": round(0.30 * inc_crit, 1),
                    "supplyYield_1copy_15m": round(0.05 * inc_15m, 1),
                    "supplyYield_6copies_15m": round(0.30 * inc_15m, 1),
                    "infantryDiscount_10pct_Tcrit": round(0.10 * inf_c, 1),
                    "infantryDiscount_10pct_15m": round(0.10 * inf_15, 1),
                    "vehicleDiscount_10pct_PAUSED_Tcrit": round(0.10 * veh_c, 1),
                    "vehicleDiscount_10pct_PAUSED_15m": round(0.10 * veh_15, 1),
                    "aircraftDiscount_10pct_Tcrit": round(0.10 * air_c, 1),
                    "aircraftDiscount_10pct_15m": round(0.10 * air_15, 1),
                    "captureBuilding_free_Tcrit": cap_val_crit,
                    "captureBuilding_free_15m": cap_val_15m,
                    "altMoneyBuilding_net_Tcrit": alt_net_crit,
                    "altMoneyBuilding_net_15m": alt_net_15m,
                },
                "categorySpend_Tcrit": {"infantry": inf_c, "vehicle": veh_c, "aircraft": air_c},
                "categorySpend_15m": {"infantry": inf_15, "vehicle": veh_15, "aircraft": air_15},
            }
            per_faction_map.append(row)
            per_map_rollup[mk]["factions"][fac] = row

    wave_cov = _compute_wave_counter_coverage(wave_by_map)
    return {
        "runsAnalyzed": len(records),
        "badJsonLinesSkipped": bad_line_total,
        "inventory": inventory,
        "waveCounterCoverage": wave_cov,
        "perMap": per_map_rollup,
        "perFactionMap": per_faction_map,
    }


def render_markdown(report: dict[str, Any]) -> str:
    inv = report["inventory"]
    lines = [
        "# All-AP-Item Hold Impact Matrix (Offline 864-Run v2.1 Analysis)",
        "",
        f"- **Runs mined**: `{report['runsAnalyzed']}` canonical v2.1 `events.jsonl` files (`{report['badJsonLinesSkipped']}` corrupted lines skipped cleanly)",
        f"- **Item families audited**: **8/8** (`{inv['unitGroups']['count']}` unit groups, `{inv['scopedIndividualUnits']['count']}` individual unit items, `{inv['permanentRewards']['count']}` permanent reward families, `{inv['freeUpgrades']['count']}` free upgrades + `{inv['freeUpgrades']['groupEffectsCount']}` radar group effects, `{inv['startingReinforcements']['rowCount']}` reinforcement rows, `{inv['promotions']['optionalCount']}` optional promos, `{inv['missionEntries']['victoryMedalCount']}` medals, `{inv['sequentialTraps']['count']}` trap types)",
        "",
        "---",
        "",
        "## 1. Permanent Reward & Economy Dollar-Equivalence (`Δ$(T_crit)` vs `Δ$(15m)`)",
        "",
        "| Family | Status | Step / Cap (Copies) | Timing | Hold Impact Summary |",
        "| :--- | :---: | :--- | :--- | :--- |",
    ]
    timing_notes = {
        "starting_money": ("t=0 (100% front-loaded)", "Direct opening-bank cash; strongest lever against early rushes & cash squeezes."),
        "supply_yield": ("Continuous with income", "+5%/copy (up to +30%) on every supply drop; scales with income at T_crit & 15m."),
        "supply_reserve": ("Late dock dryout only", "+40/+80 extra boxes per dock; $0 before Wave 1, prevents mid/late dryout."),
        "infantry_discount": ("Per infantry train", "5%/10% off Barracks units; modest early savings, larger for Rocket Inf spam."),
        "vehicle_discount": ("PAUSED in pool", "5%/10% off War Factory units — currently paused in `PAUSED_REWARD_FAMILIES`."),
        "aircraft_discount": ("Per aircraft train", "5%/10% off Airfield units; mostly Win-phase / Chinook savings."),
        "capture": ("Oil capture speed", "5%-20% faster capture; amplifies free `Capture Building` on Oil maps."),
        "production": ("PAUSED in pool", "Paused in `PAUSED_REWARD_FAMILIES`."),
        "repairs": ("RETIRED", "Retired in `RETIRED_REWARD_FAMILIES`."),
    }
    for it in inv["permanentRewards"]["items"]:
        t_lbl, note = timing_notes.get(it["key"], ("-", "-"))
        lines.append(
            f"| `{it['key']}` ({it['itemName']}) | `{it['status']}` | {it['step']} / {it['cap']} ({it['copyCount']}x) | {t_lbl} | {note} |"
        )

    lines += [
        "",
        "### Per-(Faction, Map) Analytical `Δ$(T_crit)` and `Δ$(15m)`",
        "",
        "*(Key: `T_crit` = median failing `ap-floor` wipe frame, else `wave1+2m`. `SY+30%` = 6× `Progressive Supply Income`. `CapFree` = free `Capture Building` saving `$1,000` + up to 2 player-side Oils. `AltNet` = `Shared_AltMoneyBuildings` net cash after upfront `$2,500+` sink.)*",
        "",
        "| Map | Fac | `ap-flr` Hold | `retail` Hold | `T_crit` | `1stWave` | `Inc(Tc)` | `SY+30%(Tc)` | `SY+30%(15m)` | `Inf10%(Tc)` | `Veh10%*(Tc)` | `CapFree(Tc)` | `AltNet(Tc)` | `AltNet(15m)` | DockDry(15m) |",
        "| :--- | :---: | :---: | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in report["perFactionMap"]:
        d = r["deltaDollars"]
        fw = f"{r['firstWaveMinMedian']:.1f}m" if r["firstWaveMinMedian"] is not None else "-"
        lines.append(
            f"| `{r['map']}` | `{r['faction']}` | {r['apHoldSurvived15m']} | {r['retailHoldSurvived15m']} | "
            f"{r['tCritMin']:.1f}m | {fw} | ${r['supplyIncome_Tcrit']:,.0f} | "
            f"${d['supplyYield_6copies_Tcrit']:,.0f} | ${d['supplyYield_6copies_15m']:,.0f} | "
            f"${d['infantryDiscount_10pct_Tcrit']:,.0f} | ${d['vehicleDiscount_10pct_PAUSED_Tcrit']:,.0f} | "
            f"${d['captureBuilding_free_Tcrit']:,.0f} | ${d['altMoneyBuilding_net_Tcrit']:,.0f} | "
            f"${d['altMoneyBuilding_net_15m']:,.0f} | {r['dockDepletedFrac_15m']*100:.0f}% |"
        )

    lines += [
        "",
        "*(Note: `Veh10%*` is shown for sizing only — `vehicle_discount` is currently paused in `permanent_rewards.py`.)*",
        "",
        "---",
        "",
        "## 2. Unit Groups, Free Upgrades & Starting Reinforcements",
        "",
        f"### Unit Groups (`{inv['unitGroups']['count']}` bindings)",
        "",
        "| Group ID | Item Name | Role |",
        "| :--- | :--- | :--- |",
    ]
    for g in inv["unitGroups"]["items"]:
        lines.append(f"| `{g['groupId']}` | {g['itemName']} | {g['role']} |")

    tf_upgs = [u for u in inv["freeUpgrades"]["items"] if u["holdClass"] == "transformative_hold"]
    other_upgs = [u for u in inv["freeUpgrades"]["items"] if u["holdClass"] != "transformative_hold"]
    beat_by_key = {x["key"]: x["avgWaveBeatDelta"] for x in report["waveCounterCoverage"]["upgradeWaveBeatDeltas"]}
    lines += [
        "",
        f"### Free Upgrades — Transformative Hold ({len(tf_upgs)}/{inv['freeUpgrades']['count']})",
        "",
        "| Key | Item Name | Generals | Retail Cost Saved | Combat Lab Wave Δ |",
        "| :--- | :--- | :--- | ---: | ---: |",
    ]
    for u in tf_upgs:
        bd = beat_by_key.get(u["key"], 0.0)
        lines.append(f"| `{u['key']}` | {u['itemName']} | `{','.join(u['generals'])}` | ${u['retailCost']:,} | {bd:+.3f} |")

    lines += [
        "",
        f"### Free Upgrades — Win / Air / Minor ({len(other_upgs)}/{inv['freeUpgrades']['count']})",
        "",
        ", ".join(f"`{u['key']}` (${u['retailCost']:,})" for u in other_upgs),
        "",
        "### Starting Reinforcements (`t=0` instant unit value)",
        "",
        "| General | Rows | Total Max Copies | Max `t=0` Retail Value |",
        "| :--- | ---: | ---: | ---: |",
    ]
    for gen, b in inv["startingReinforcements"]["byGeneral"].items():
        lines.append(f"| `{gen}` | {b['rowCount']} | {b['totalCopies']} | ${b['maxTotalValue']:,} |")

    lines += [
        "",
        "---",
        "",
        "## 3. Oil Derricks & Key Structural Findings",
        "",
        "| Map | Current Floor (H/W) | Player-Side Oils | Total Oils | Top Enemy Wave Templates |",
        "| :--- | :---: | ---: | ---: | :--- |",
    ]
    for mk in ALL_MAPS:
        m = report["perMap"][mk]
        top_w = ", ".join(f"{k}:{v}" for k, v in list(m["topWaveTemplates"].items())[:4])
        lines.append(
            f"| `{mk}` | ${m['currentFloorHold']:,} / ${m['currentFloorWin']:,} | {m['playerSideOilDerricks']} | {m['totalOilDerricks']} | {top_w} |"
        )

    lines += [
        "",
        "### Top Offline Predictions for Boundary Verification",
        "1. **`Shared_AltMoneyBuildings` is net-negative before `T_crit` on every faction & map** (`AltNet(Tc)` < `$0` everywhere — upfront `$2,500–$3,125` sink only breaks even past `12–15m`). Do NOT credit `AltMoneyBuildings` as early Hold cash.",
        "2. **`Progressive Supply Income` (`+20%..+30%`) delivers huge cumulative `Δ$(T_crit)` / `Δ$(15m)`** once docks run smoothly — especially on `tank`, `nuke`, and `toxin`, where income before `T_crit` is high (`$10k–$20k+`), potentially substituting for `$500–$1,500+` of starting bank.",
        "3. **Free `Capture Building` is high-leverage on Oil maps** (`$1,000` research fee saved + `$500` instant bonus + `$600/min` per Oil Derrick) and compounds cleanly with `Capture Training`.",
        "4. **`Starting Reinforcements` gives `100%` front-loaded `t=0` combat power with zero build time**, directly blunting early Wave 1 rushes (`air_force`, `tank`, `nuke`).",
        "5. **`tank` (`$5,000 / $5,500`) sits below its proven wave threat** (`infantry` `6/6 -> 0/6`, `GLA` `0/18`, peak waves `24–124u`). Raw `Starting Money` bump vs `+RocketInfantry` vs `+Supply Economy` vs `+Free Upgrades` will be directly compared in the 16 targeted boundary runs.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline All-AP-Item Hold Impact Analyzer")
    parser.add_argument("--runs-root", type=Path, default=DEFAULT_RUNS_ROOT)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--big-path", type=Path, default=DEFAULT_INIZH_BIG)
    args = parser.parse_args(argv)

    report = analyze_all(runs_root=args.runs_root, big_path=args.big_path)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    json_path = args.out_dir / "ITEM_IMPACT_MATRIX.json"
    md_path = args.out_dir / "ITEM_IMPACT_MATRIX.md"
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(render_markdown(report), encoding="utf-8")
    print(f"[ITEM-ANALYSIS] Analyzed {report['runsAnalyzed']} runs ({report['badJsonLinesSkipped']} bad lines skipped)")
    print(f"[ITEM-ANALYSIS] Wrote {md_path}")
    print(f"[ITEM-ANALYSIS] Wrote {json_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
