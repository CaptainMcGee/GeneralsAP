#!/usr/bin/env python3
"""Compile compact hash-pinned LogicV2Catalog.g.cs directly from Python ap_logic_v2.

Single source of truth: pulls exact combat matrix cells, verified unitBuildRules,
upgrade/roster/individual/promotion catalogs, keyword sets, cash floors, friendly
camp display names, and cluster-editor map geometry without duplicating data by hand.
"""
from __future__ import annotations

import base64
import gzip
import hashlib
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
OVERLAY_WORLDS = REPO_ROOT / "vendor/archipelago/overlay"
BUNDLE_PATH = REPO_ROOT / "build/archipelago/v2-8map-candidate-20261205/foundry-content-v2-8maps.json"
FALLBACK_BUNDLE_PATH = REPO_ROOT / "vendor/archipelago/overlay/worlds/generalszh/data/foundry-content.json"
GEOM_PATH = REPO_ROOT / "Data/Archipelago/UI/Maps/map_geometry.json"
PLACEMENTS_JS = REPO_ROOT / "scripts/ap_logic_v2/generate_8map_placements.mjs"
DISPLAY_NAMES_PATH = REPO_ROOT / "Data/Archipelago/template_ingame_names.json"
OUT_CS = REPO_ROOT / "tools/bridge/GeneralsAPBridge/LogicV2Catalog.g.cs"

import types

def _register_pkg_stubs() -> None:
    worlds_pkg = types.ModuleType("worlds")
    worlds_pkg.__path__ = [str(OVERLAY_WORLDS / "worlds")]
    sys.modules.setdefault("worlds", worlds_pkg)
    gzh_pkg = types.ModuleType("worlds.generalszh")
    gzh_pkg.__path__ = [str(OVERLAY_WORLDS / "worlds/generalszh")]
    sys.modules["worlds.generalszh"] = gzh_pkg

_register_pkg_stubs()

from worlds.generalszh import ap_logic_v2 as lv2
from worlds.generalszh import ap_logic_v2_data as lv2d
from worlds.generalszh import expanded_rewards as er
from worlds.generalszh import filler_rewards as flr
from worlds.generalszh import free_upgrades as fu
from worlds.generalszh import individual_unit_catalog as iuc
from worlds.generalszh import permanent_rewards as prm
from worlds.generalszh import shared_unit_catalog as suc
from worlds.generalszh import item_groups as ig
from worlds.generalszh import promotions as pr
from worlds.generalszh import roster_catalog as rc
from worlds.generalszh import roster_scope as rs
from worlds.generalszh.constants import (
    CAPTURED_BUILDING_BASE,
    CAPTURED_BUILDING_STRIDE,
    CLUSTER_UNIT_BASE,
    GENERAL_DISPLAY_NAMES,
    GENERAL_KEYS,
    ITEM_NAMESPACE_BASE,
    MAIN_MAP_KEYS,
    MAP_SLOTS,
    MISSION_VICTORY_BASE,
    PAIR_CLUSTER_BASE,
    PER_GENERAL_VICTORY_BASE,
    SUPPLY_PILE_BASE,
    SUPPLY_PILE_STRIDE,
    VICTORY_MEDAL_ITEM_NAMES,
)
from worlds.generalszh.foundry_source import GENERAL_ROUTES, general_key


def parse_friendly_camp_names() -> dict[str, str]:
    names: dict[str, str] = {}
    if not PLACEMENTS_JS.exists():
        return names
    txt = PLACEMENTS_JS.read_text(encoding="utf-8")
    for m in re.finditer(r"id:\s*'([^']+)'\s*,\s*name:\s*'([^']+)'", txt):
        names[m.group(1)] = m.group(2)
    return names


def load_display_names() -> dict[str, str]:
    if not DISPLAY_NAMES_PATH.exists():
        return {}
    raw = json.loads(DISPLAY_NAMES_PATH.read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        return {k: str(v) for k, v in raw.items() if isinstance(v, str)}
    return {}


def main() -> int:
    bundle_file = BUNDLE_PATH if BUNDLE_PATH.exists() else FALLBACK_BUNDLE_PATH
    bundle = json.loads(bundle_file.read_text(encoding="utf-8"))
    geom = json.loads(GEOM_PATH.read_text(encoding="utf-8"))
    friendly_camps = parse_friendly_camp_names()
    tpl_names = load_display_names()

    # Compact integer fingerprint indices
    afp_list = sorted(set(lv2d.CONFIG_TO_FP.values()) | set(lv2d.ATTACKER_META.keys()))
    dfp_list = sorted(set(lv2d.DEFENDER_TO_FP.values()))
    afp_idx = {fp: i for i, fp in enumerate(afp_list)}
    dfp_idx = {fp: i for i, fp in enumerate(dfp_list)}

    config_to_fp: list[list] = []
    for (tpl, upgs), fp in sorted(lv2d.CONFIG_TO_FP.items()):
        config_to_fp.append([tpl, list(upgs), afp_idx[fp]])

    defender_to_fp: list[list] = []
    for (tpl, upgs), fp in sorted(lv2d.DEFENDER_TO_FP.items()):
        defender_to_fp.append([tpl, list(upgs), dfp_idx[fp]])

    tier_to_idx = {"easy": 0, "medium": 1, "hard": 2}
    # Pack winning cells (non-wave) as flat delta/compact ints: [afp, dfp, tier, code, round(ratio*100)]
    winning_cells: list[int] = []
    for (afp, dfp, tier), (code, ratio) in sorted(lv2d.WINNING_CELLS.items()):
        if tier not in tier_to_idx:
            continue
        ai = afp_idx.get(afp)
        di = dfp_idx.get(dfp)
        if ai is None or di is None:
            continue
        winning_cells.extend((ai, di, tier_to_idx[tier], int(code), int(round(float(ratio) * 100))))

    # Individual/shared/category unit lookup matching individual_units.py exactly
    iuc_by_tpl = {row[2]: row for row in iuc.UNITS}
    shared_by_key = {}
    for srow in suc.UNITS:
        for member in srow[3]:
            shared_by_key[member] = srow[2]
    cats_by_key: dict[str, list[str]] = {}
    for crow in rc.CATALOG["categories"]:
        for member in crow["members"]:
            cats_by_key.setdefault(member, []).append(crow["name"])

    units_out = []
    for u in bundle["authoredSource"]["unitBuildRules"]:
        facts = u.get("sourceBuildFacts", {})
        if facts.get("status") != "verified":
            continue
        tpl = facts["engineLabel"]
        parent_tpl = iuc.ATTACHMENT_ROOTS.get(tpl)
        lookup_tpl = parent_tpl or tpl
        irow = iuc_by_tpl.get(lookup_tpl)
        units_out.append({
            "faction": u["faction"],
            "engineLabel": tpl,
            "displayName": tpl_names.get(tpl, u.get("displayName", tpl)),
            "alwaysUnlocked": bool(facts["alwaysUnlocked"]),
            "startingItemIds": list(facts["startingItemIds"]),
            "sourceUnlockGroupIds": list(u.get("sourceUnlockGroupIds", [])),
            "allRequiredItemIds": list(u.get("allRequiredItemIds", [])),
            "paths": [
                {"generalKey": general_key(p["general"]), "requirements": p["requirements"]}
                for p in facts["paths"]
            ],
            "attachmentParent": parent_tpl or "",
            "individualKey": irow[0] if irow else "",
            "individualGeneralItem": irow[4] if irow else "",
            "individualSharedItem": shared_by_key.get(irow[0], "") if irow else "",
            "groupedPerGeneralItems": cats_by_key.get(irow[0], []) if irow else [],
        })

    # Legacy free upgrades (v1-v3)
    free_upgrades_out = []
    for row in (*fu.UPGRADES, *fu.GROUP_EFFECTS):
        free_upgrades_out.append({
            "key": row.key,
            "itemName": row.item_name,
            "nativeName": row.native_name,
            "requiredGroup": getattr(row, "required_group", ""),
            "generals": list(row.generals),
            "targets": {g: list(t) for g, t in fu.COMBAT_TEMPLATES.get(row.key, {}).items()},
        })

    # Scoped roster upgrades (v4)
    roster_upgrades_out = [
        {
            "id": int(r["id"]),
            "key": r["key"],
            "family": r["family"],
            "scope": r["scope"],
            "general": int(r.get("general", -1)) if r.get("general") is not None else -1,
            "name": r["name"],
            "copies": int(r["copies"]),
        }
        for r in rc.CATALOG["upgrades"]
    ]
    roster_effects_out = [
        {
            "itemId": int(e["itemId"]),
            "scope": e["scope"],
            "general": int(e["general"]),
            "native": e["native"],
            "level": int(e["level"]),
            "object": bool(e["object"]),
            "targets": list(e.get("targets", [])),
        }
        for e in rc.CATALOG["effects"]
    ]
    roster_categories_out = [
        {
            "general": int(c["general"]),
            "category": c["category"],
            "name": c["name"],
        }
        for c in rc.CATALOG["categories"]
    ]

    promotions_out = [
        {"general": row.general, "science": row.science, "itemName": row.item_name}
        for row in pr.PROMOTIONS
    ]

    payload = {
        "schemaVersion": 2,
        "generalKeys": list(GENERAL_KEYS),
        "generalDisplayNames": dict(GENERAL_DISPLAY_NAMES),
        "generalRoutes": {
            gk: {
                "faction": GENERAL_ROUTES[gk][0],
                "general": GENERAL_ROUTES[gk][1],
                "generalKey": general_key(GENERAL_ROUTES[gk][1]),
            }
            for gk in GENERAL_KEYS
        },
        "locationBases": {
            "missionVictory": MISSION_VICTORY_BASE,
            "perGeneralVictory": PER_GENERAL_VICTORY_BASE,
            "clusterUnit": CLUSTER_UNIT_BASE,
            "capturedBuilding": CAPTURED_BUILDING_BASE,
            "capturedBuildingStride": CAPTURED_BUILDING_STRIDE,
            "supplyPile": SUPPLY_PILE_BASE,
            "supplyPileStride": SUPPLY_PILE_STRIDE,
            "itemNamespace": ITEM_NAMESPACE_BASE,
            "pairCluster": PAIR_CLUSTER_BASE,
        },
        "mapSlots": dict(MAP_SLOTS),
        "mainMapKeys": list(MAIN_MAP_KEYS),
        "victoryMedals": dict(VICTORY_MEDAL_ITEM_NAMES),
        "itemBindings": {k: v[0] for k, v in sorted(ig.ITEM_BINDINGS.items())},
        "permanentRewardItems": {
            k: {"name": name, "apItemId": ident}
            for k, (name, ident) in prm.REWARD_ITEMS.items()
        },
        "expandedRewardItems": {
            k: {
                "name": name,
                "apItemId": ident,
                "step": er.EXPANDED_STEPS[k],
                "maxCap": er.EXPANDED_MAX_CAPS[k],
            }
            for k, (name, ident) in er.EXPANDED_REWARD_ITEMS.items()
        },
        "fillerItems": {
            k: {
                "name": name,
                "apItemId": ident,
                "amount": flr.CASH_CRATE_AMOUNT if k == "cash_crate" else flr.XP_CRATE_AMOUNT,
            }
            for k, (name, ident) in flr.FILLER_ITEMS.items()
        },
        "trapItems": {
            k: {"name": name, "apItemId": ident}
            for k, (name, ident) in prm.TRAP_ITEMS.items()
        },
        "pausedRewardFamilies": list(prm.PAUSED_REWARD_FAMILIES),
        "retiredRewardFamilies": sorted(prm.RETIRED_REWARD_FAMILIES),
        "expandedRewardsPolicyDefaults": er.policy(),
        "fillerPolicyDefaults": flr.policy(),
        "techBuildingAllowlist": ["TechOilDerrick", "TechHospital", "TechRepairbay", "TechReinforcementPad"],
        "techBuildings": list(bundle.get("techBuildings", [])),
        "cashFloors": lv2.MAP_CASH_FLOORS,
        "comfortCashDelta": lv2.COMFORT_CASH_DELTA,
        "progressionUpgradeNames": sorted(lv2.PROGRESSION_UPGRADE_NAMES),
        "economyCreditUpgradeNames": sorted(lv2.ECONOMY_CREDIT_UPGRADE_NAMES),
        "playerSideOilCounts": dict(lv2.PLAYER_SIDE_OIL_COUNTS),
        "economyCredit": {
            "cap": lv2.HOLD_ECONOMY_CREDIT_CAP,
            "supplyYieldPerCopy": lv2.SUPPLY_YIELD_HOLD_CREDIT_PER_COPY,
            "supplyYieldMax": lv2.SUPPLY_YIELD_HOLD_CREDIT_MAX,
            "supplyReservePerCopy": lv2.SUPPLY_RESERVE_WIN_CREDIT_PER_COPY,
            "supplyReserveMax": lv2.SUPPLY_RESERVE_WIN_CREDIT_MAX,
            "captureBuilding": lv2.FREE_CAPTURE_OIL_HOLD_CREDIT,
            "supplyLines": lv2.SUPPLY_LINES_HOLD_CREDIT,
            "workerShoes": lv2.WORKER_SHOES_HOLD_CREDIT,
        },
        "glaSneakAttackItems": dict(lv2.GLA_SNEAK_ATTACK_ITEM),
        "attachmentRoots": sorted(iuc.ATTACHMENT_ROOTS.keys()),
        "v4PlayerTargets": rs.all_player_upgrade_targets(),
        "keywords": {
            "mobileDetector": list(lv2.MOBILE_DETECTOR_KEYWORDS),
            "scoutDroneCarrier": list(lv2.SCOUT_DRONE_CARRIER_KEYWORDS),
            "siege": list(lv2.SIEGE_KEYWORDS),
            "durableAntiArmor": list(lv2.DURABLE_ANTI_ARMOR_KEYWORDS),
            "heavyAntiArmor": list(lv2.HEAVY_ANTI_ARMOR_KEYWORDS),
            "antiInfLight": list(lv2.ANTI_INF_LIGHT_KEYWORDS),
            "lightAA": list(lv2.LIGHT_AA_KEYWORDS),
            "fastHitscanAA": list(lv2.FAST_HITSCAN_AA_KEYWORDS),
            "antiArtyMobile": list(lv2.ANTI_ARTY_MOBILE_KEYWORDS),
            "rocketInf": list(lv2.ROCKET_INF_KEYWORDS),
            "heli": list(lv2.HELI_KEYWORDS),
            "plane": list(lv2.PLANE_KEYWORDS),
            "nonLethal": list(lv2.NON_LETHAL_OR_SUICIDE_KEYWORDS),
        },
        "attackerCount": len(afp_list),
        "defenderCount": len(dfp_list),
        "configToFp": config_to_fp,
        "defenderToFp": defender_to_fp,
        "winningCells": winning_cells,
        "units": units_out,
        "freeUpgrades": free_upgrades_out,
        "rosterUpgrades": roster_upgrades_out,
        "rosterEffects": roster_effects_out,
        "rosterCategories": roster_categories_out,
        "promotions": promotions_out,
        "friendlyCampNames": friendly_camps,
        "templateDisplayNames": {k: tpl_names[k] for k in sorted(tpl_names) if any(k in pair[0] for pair in lv2d.CONFIG_TO_FP) or any(k in pair[0] for pair in lv2d.DEFENDER_TO_FP)},
        "mapGeometry": geom["maps"],
    }

    canonical_json = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    digest = hashlib.sha256(canonical_json).hexdigest()
    compressed = gzip.compress(canonical_json, compresslevel=9, mtime=0)
    b64 = base64.b64encode(compressed).decode("ascii")

    # Wrap base64 cleanly at 120 chars for readable git diffs
    chunks = [f'        "{b64[i:i+120]}"' for i in range(0, len(b64), 120)]
    cs_text = (
        "// Auto-generated by scripts/archipelago_generate_logic_v2_contract.py. Do not hand edit.\n"
        "// Single source of truth: vendor/archipelago/overlay/worlds/generalszh/ap_logic_v2.py\n"
        "using System.IO.Compression;\n"
        "using System.Text;\n\n"
        "namespace GeneralsAP.Bridge;\n\n"
        "internal static class LogicV2CatalogData\n"
        "{\n"
        f'    internal const string Hash = "sha256:{digest}";\n'
        f"    internal const int RawJsonBytes = {len(canonical_json)};\n"
        f"    internal const int WinningCellCount = {len(winning_cells) // 5};\n"
        "    private const string GzipBase64 =\n"
        + " +\n".join(chunks)
        + ";\n\n"
        "    internal static string LoadJson()\n"
        "    {\n"
        "        byte[] compressed = Convert.FromBase64String(GzipBase64);\n"
        "        using MemoryStream input = new(compressed);\n"
        "        using GZipStream gz = new(input, CompressionMode.Decompress);\n"
        "        using StreamReader reader = new(gz, Encoding.UTF8);\n"
        "        return reader.ReadToEnd();\n"
        "    }\n"
        "}\n"
    )
    OUT_CS.write_text(cs_text, encoding="utf-8")
    print(
        f"Wrote {OUT_CS.name}: hash=sha256:{digest[:16]}... "
        f"units={len(units_out)} cells={len(winning_cells)//5} "
        f"raw={len(canonical_json)/1024:.1f}KB gzip={len(compressed)/1024:.1f}KB"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
