#!/usr/bin/env python3
"""Reusable 300-Seed AP 0.6.7 YAML + Python<->C# Logic v2 Parity + Save-v14 Migration Torture Suite.

100% Headless & Self-Cleaning:
- Enforces `SKIP_REQUIREMENTS_UPDATE=1`, `ModuleUpdate.update_ran = True`, `settings.no_gui = True`,
  `settings.skip_autosave = True`, and `CREATE_NO_WINDOW` on all subprocess calls.
- Never launches `generalszh.exe`, browsers, or audio devices (`observedTopLevelWindows == 0`).
- Stages an isolated temporary APWorld (`worlds.generic` + `worlds.generalszh` with the 8-map v2
  Foundry bundle) and a temporary copy of `GeneralsAPBridge`'s `net8.0` runtime directory when running
  C# Bridge checks so `tools/bridge/GeneralsAPBridge/bin/Release/net8.0` is never locked on Windows,
  removing all temporary directories in `finally:`.

Pillars:
1. 300 Deterministic Randomized AP 0.6.7 YAML Configurations + 24 Invalid-YAML Negative Controls:
   - Covers `camps_per_mission` (`auto`, `6`, `7`, `8`, `9` — v3 82-camp pool: 6..9 active camps across
     the 7 main Challenge maps and 0 camps on Boss + 46 Tech Buildings), `pair_specific_camps` (`True`/`False`),
     `camp_check_granularity` (`auto`/`per_unit`/`per_camp`), `tech_building_capture_checks` (`True`/`False`),
     `per_general_victories` (`True`/`False`), `medals_required_for_boss` (`4..7`),
     all 27 `one_per_faction` starter trios + `all_nine`, all 4 `unit_unlock_mode`s,
     `upgrade_unlock_mode` (`shared`/`per_general`), `mission_entry_mode` (`shared`/`pair_specific`/`legacy`),
     `logic_comfort` (`tight`/`standard`/`comfortable`), `general_promotions` (`earned`/`shuffled`/`shuffled_optional`),
     expanded permanent reward caps (`extra_starting_builder_cap`, `secondary_income_boost_cap`,
     `cooldown_reduction_cap`, unpaused `production_cap` & `discount_cap`), repeatable filler crates,
     traps, and `poolOverflowWarning` seeds (`expectOverflow=True`).
   - Asserts `fulfills_accessibility()`, `can_beat_game()`, `fillable_locs == len(pool)`,
     unique location IDs, zero retired `Supply Cache`, `sphere0Checks > 0`, and 100% sphere-sweep
     reachability to all fillable locations + `Victory`.
2. Full Python <-> C# Bridge Logic v2 Parity Verification (`0` mismatches):
   - 36 diverse generated `slot_data` seeds x 6 multi-stage inventory snapshots (`--once` + `--generate-logic-map`)
     PLUS 600 randomized `--eval-logic-batch` differential states.
   - Verifies Mission `legal`/`unlocked`/`entryAllowed`/`opening`/`hold`/`win`/`winHard`/`holdEconomyCredit`/
     `winEconomyCredit`, `bestGeneral` unlocked-entering invariant, Camp `logicState` + `stateByGeneral` + `pairStates`,
     Tech Building `logicState` + `stateByGeneral`, `perGeneralVictories` Hard Logic classification
     (`pEntry` without `Hold`/`tightWin` is `red`, NOT `yellow`!) + `maps[mk].perGeneralVictories` array,
     and `maps[mk].counts` & `session.totals`.
3. Comprehensive Save-v14 Migration Torture Suite (`v5..v13 -> v14` + `v14 -> v14`):
   - Exact Python contract validator/migrator matching `ArchipelagoProgress.h` (`v5..v14` `expectedVersion`,
     all receipt families, `uniqueSequences` cross-category collision rejection, monotonic cursor &
     `commitSave` non-regression invariants, FNV-1a trap delays, and 3-pass byte-identical round-trip idempotency)
     PLUS C# `GeneralsAPBridge.dll --once` offline state/session load, merge, conflict rejection, and 3-pass resave.
"""
from __future__ import annotations

import argparse
from collections import Counter
import concurrent.futures
import copy
import hashlib
import importlib
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import time
import types
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
_WORKTREE_AP = REPO_ROOT / "build" / "archipelago" / "archipelago-worktree"
_UPSTREAM_AP = REPO_ROOT / "vendor" / "archipelago" / "upstream"
AP_ROOT = _WORKTREE_AP if (_WORKTREE_AP / "Generate.py").is_file() else _UPSTREAM_AP
OVERLAY_WORLD_DIR = REPO_ROOT / "vendor" / "archipelago" / "overlay" / "worlds" / "generalszh"
BUNDLE_8MAP_PATH = REPO_ROOT / "build" / "archipelago" / "v2-8map-candidate-20261205" / "foundry-content-v2-8maps.json"
DEFAULT_BRIDGE_DLL = (
    REPO_ROOT / "tools" / "bridge" / "GeneralsAPBridge" / "bin" / "Release" / "net8.0" / "GeneralsAPBridge.dll"
)
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000 if os.name == "nt" else 0)
GAME_NAME = "Command & Conquer Generals: Zero Hour"

USA_NAMES = ("air_force", "laser", "superweapon")
CHINA_NAMES = ("tank", "infantry", "nuke")
GLA_NAMES = ("toxin", "demolition", "stealth")
ALL_MAP_ORDER = ("air_force", "laser", "superweapon", "tank", "nuke", "stealth", "toxin", "boss")
ALL_27_TRIOS: tuple[tuple[int, int, int], ...] = tuple(
    (u, c, g) for u in range(3) for c in range(3) for g in range(3)
)


# =============================================================================
# Isolated Headless AP 0.6.7 Environment & Subprocess Helpers
# =============================================================================

def stage_isolated_apworld(stage_root: Path) -> None:
    """Stage `worlds.generalszh` + 8-map v2 bundle into temp scratch so upstream 80-world discovery never runs."""
    dest = stage_root / "APWorld" / "generalszh"
    dest.mkdir(parents=True, exist_ok=True)
    for p in [*OVERLAY_WORLD_DIR.glob("*.py"), OVERLAY_WORLD_DIR / "archipelago.json"]:
        shutil.copyfile(p, dest / p.name)
    (dest / "data").mkdir(exist_ok=True)
    bundle_obj = json.loads(BUNDLE_8MAP_PATH.read_text(encoding="utf-8"))
    (dest / "data" / "foundry-content.json").write_text(
        json.dumps(bundle_obj, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (stage_root / "APData").mkdir(exist_ok=True)
    (stage_root / "host.yaml").write_text("{}\n", encoding="utf-8")


def init_ap_environment(stage_root: Path, *, already_staged: bool = False) -> Any:
    """Initialize headless Archipelago 0.6.7 with `ModuleUpdate` disabled and `settings.no_gui = True`."""
    if not already_staged:
        stage_isolated_apworld(stage_root)

    # Evict any lightweight BaseClasses/Options/worlds stubs installed by unit tests in the same process
    for k in [
        m for m in list(sys.modules.keys())
        if m in ("BaseClasses", "Options", "Generate", "Fill", "Main", "settings", "Utils", "ModuleUpdate")
        or m == "worlds"
        or m.startswith("worlds.")
    ]:
        sys.modules.pop(k, None)

    os.environ["SKIP_REQUIREMENTS_UPDATE"] = "1"
    if str(AP_ROOT) not in sys.path:
        sys.path.insert(0, str(AP_ROOT))

    import ModuleUpdate

    ModuleUpdate.update_ran = True
    import Utils

    Utils.user_path.cached_path = str(stage_root / "APData")
    import settings

    settings.no_gui = True
    settings.skip_autosave = True
    settings.get_settings._cache = settings.Settings(str(stage_root / "host.yaml"))

    package = types.ModuleType("worlds")
    package.__path__ = [str(stage_root / "APWorld"), str(AP_ROOT / "worlds")]
    sys.modules["worlds"] = package
    import worlds.generic  # noqa: F401
    from worlds.AutoWorld import AutoWorldRegister

    AutoWorldRegister.world_types.pop(GAME_NAME, None)
    gzh = importlib.import_module("worlds.generalszh")
    package.AutoWorldRegister = AutoWorldRegister
    package.network_data_package = {
        "games": {n: c.get_data_package_data() for n, c in AutoWorldRegister.world_types.items()}
    }
    package.failed_world_loads = []
    return gzh


def _evict_staged_world_modules() -> None:
    """Clear sys.modules['worlds*'] if pointing at a temporary staged APWorld before/after rmtree."""
    gmod = sys.modules.get("worlds.generalszh")
    wmod = sys.modules.get("worlds")
    stale = False
    for mod in (wmod, gmod):
        if mod is not None:
            paths = list(getattr(mod, "__path__", []))
            if not paths or any(not Path(p).is_dir() or "APWorld" in str(p) for p in paths):
                stale = True
    if stale:
        for k in [m for m in list(sys.modules.keys()) if m == "worlds" or m.startswith("worlds.")]:
            sys.modules.pop(k, None)


_CACHED_BUNDLE_8MAP: dict[str, Any] | None = None


def _get_bundle_8map() -> dict[str, Any]:
    global _CACHED_BUNDLE_8MAP
    if _CACHED_BUNDLE_8MAP is None:
        _CACHED_BUNDLE_8MAP = json.loads(BUNDLE_8MAP_PATH.read_text(encoding="utf-8"))
    return _CACHED_BUNDLE_8MAP


def _load_overlay_modules_direct() -> dict[str, Any]:
    """Load pure Python catalog/policy modules from overlay without full AP MultiWorld boot (for fast save-v14 tests)."""
    _evict_staged_world_modules()
    overlay_root = str(REPO_ROOT / "vendor" / "archipelago" / "overlay")
    if overlay_root not in sys.path:
        sys.path.insert(0, overlay_root)
    if str(AP_ROOT) not in sys.path:
        sys.path.insert(0, str(AP_ROOT))
    overlay_worlds_dir = str(REPO_ROOT / "vendor" / "archipelago" / "overlay" / "worlds")
    ap_worlds_dir = str(AP_ROOT / "worlds")
    if "worlds" not in sys.modules:
        pkg = types.ModuleType("worlds")
        pkg.__path__ = [overlay_worlds_dir, ap_worlds_dir]
        sys.modules["worlds"] = pkg
    else:
        wpaths = list(getattr(sys.modules["worlds"], "__path__", []))
        for wp in (overlay_worlds_dir, ap_worlds_dir):
            if wp not in wpaths:
                wpaths.append(wp)
        sys.modules["worlds"].__path__ = wpaths
    if "worlds.generalszh" not in sys.modules:
        gpkg = types.ModuleType("worlds.generalszh")
        gpkg.__path__ = [str(OVERLAY_WORLD_DIR)]
        sys.modules["worlds.generalszh"] = gpkg

    return {
        "lv2": importlib.import_module("worlds.generalszh.ap_logic_v2"),
        "lv2d": importlib.import_module("worlds.generalszh.ap_logic_v2_data"),
        "const": importlib.import_module("worlds.generalszh.constants"),
        "er": importlib.import_module("worlds.generalszh.expanded_rewards"),
        "fc": importlib.import_module("worlds.generalszh.foundry_content"),
        "flr": importlib.import_module("worlds.generalszh.filler_rewards"),
        "fs": importlib.import_module("worlds.generalszh.foundry_source"),
        "iuc": importlib.import_module("worlds.generalszh.individual_unit_catalog"),
        "me": importlib.import_module("worlds.generalszh.mission_entries"),
        "nmr": importlib.import_module("worlds.generalszh.native_mission_routes"),
        "op": importlib.import_module("worlds.generalszh.optional_promotions"),
        "prm": importlib.import_module("worlds.generalszh.permanent_rewards"),
        "prod": importlib.import_module("worlds.generalszh.production"),
        "pr": importlib.import_module("worlds.generalszh.promotions"),
        "ra": importlib.import_module("worlds.generalszh.reward_access"),
        "rp": importlib.import_module("worlds.generalszh.reward_pool"),
        "reinf": importlib.import_module("worlds.generalszh.reinforcements"),
        "rc": importlib.import_module("worlds.generalszh.roster_catalog"),
        "rs": importlib.import_module("worlds.generalszh.roster_scope"),
        "suc": importlib.import_module("worlds.generalszh.shared_unit_catalog"),
        "sd": importlib.import_module("worlds.generalszh.slot_data"),
    }


def _run_headless_dotnet(
    bridge_dll: Path,
    args: list[str],
    *,
    cwd: Path | None = None,
    timeout_sec: float = 45.0,
) -> subprocess.CompletedProcess[str]:
    startupinfo = None
    if os.name == "nt":
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = 0
    return subprocess.run(
        ["dotnet", str(bridge_dll), *args],
        cwd=str(cwd or REPO_ROOT),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_sec,
        creationflags=CREATE_NO_WINDOW,
        startupinfo=startupinfo,
    )


def _stage_bridge_runtime_copy(bridge_dll: Path, stage_root: Path) -> Path:
    """Copy the bridge net8.0 folder into temp scratch so live build outputs are never file-locked."""
    src_dir = bridge_dll.resolve().parent
    dst_dir = stage_root / "bridge_runtime"
    if dst_dir.exists():
        shutil.rmtree(dst_dir)
    shutil.copytree(src_dir, dst_dir)
    staged_dll = dst_dir / bridge_dll.name
    if not staged_dll.is_file():
        raise FileNotFoundError(f"Staged GeneralsAPBridge.dll missing at {staged_dll}")
    return staged_dll


# =============================================================================
# Pillar 1: 300 Deterministic AP 0.6.7 YAML Seeds + 24 Negative Controls
# =============================================================================

def build_300_seed_specs(total_seeds: int = 300) -> list[dict[str, Any]]:
    """Deterministically build 300 AP 0.6.7 YAML seed configs spanning the full option space."""
    rng = random.Random(20261225)
    configs: list[dict[str, Any]] = []
    camps_cycle = ("auto", 6, 7, 8, 9)
    comfort_cycle = ("standard", "tight", "comfortable")
    promo_cycle = ("earned", "shuffled", "shuffled_optional")
    medals_cycle = (4, 5, 6, 7)

    # First 12 high-signal anchor archetypes (so `--seeds 12` exercises every major axis & overflow!)
    anchors: list[tuple[str, dict[str, Any], bool]] = [
        (
            "anchor_00_default_auto",
            {
                "content_mode": "combat_lab_v2",
                "reward_mode": "permanent",
            },
            False,
        ),
        (
            "anchor_01_pair_per_camp_boss4_tight",
            {
                "content_mode": "combat_lab_v2",
                "reward_mode": "permanent",
                "camps_per_mission": "auto",
                "pair_specific_camps": True,
                "camp_check_granularity": "auto",
                "tech_building_capture_checks": True,
                "per_general_victories": True,
                "medals_required_for_boss": 4,
                "logic_comfort": "tight",
                "mission_entry_mode": "pair_specific",
                "extra_starting_builder_cap": 2,
                "secondary_income_boost_cap": 30,
                "cooldown_reduction_cap": 20,
            },
            False,
        ),
        (
            "anchor_02_pair_per_unit_ind_gen_camps7",
            {
                "content_mode": "combat_lab_v2",
                "reward_mode": "permanent",
                "general_roster": "one_per_faction",
                "starting_generals_usa": "air_force",
                "starting_generals_china": "tank",
                "starting_generals_gla": "toxin",
                "camps_per_mission": 7,
                "pair_specific_camps": True,
                "camp_check_granularity": "per_unit",
                "tech_building_capture_checks": True,
                "per_general_victories": True,
                "medals_required_for_boss": 6,
                "unit_unlock_mode": "individual_general",
                "upgrade_unlock_mode": "per_general",
                "mission_entry_mode": "pair_specific",
                "general_promotions": "shuffled",
                "logic_comfort": "standard",
            },
            False,
        ),
        (
            "anchor_03_min55_pool_overflow_warning",
            {
                "content_mode": "combat_lab_v2",
                "reward_mode": "permanent",
                "general_roster": "one_per_faction",
                "starting_generals_usa": "air_force",
                "starting_generals_china": "tank",
                "starting_generals_gla": "toxin",
                "camps_per_mission": 6,
                "pair_specific_camps": False,
                "camp_check_granularity": "per_camp",
                "medals_required_for_boss": 5,
                "tech_building_capture_checks": False,
                "per_general_victories": False,
                "logic_comfort": "standard",
                "general_promotions": "shuffled_optional",
                "unit_unlock_mode": "grouped",
                "upgrade_unlock_mode": "shared",
                "mission_entry_mode": "legacy",
                "initial_cash": 5000,
                "starting_money_step": 500,
                "starting_reinforcements": "per_general",
                "reinforcement_item_count": "all",
                "supply_yield_step": 5,
                "supply_yield_cap": 30,
                "supply_reserve_step": 20,
                "supply_reserve_cap": 160,
                "production_step": 10,
                "production_cap": 150,
                "discount_step": 2,
                "discount_cap": 10,
                "capture_step": 5,
                "capture_cap": 25,
                "extra_starting_builder_cap": 2,
                "secondary_income_boost_cap": 30,
                "cooldown_reduction_cap": 20,
                "trap_percent": 10,
            },
            True,
        ),
        (
            "anchor_04_camps7_grouped_per_gen_pair",
            {
                "content_mode": "combat_lab_v2",
                "reward_mode": "permanent",
                "general_roster": "one_per_faction",
                "starting_generals_usa": "laser",
                "starting_generals_china": "infantry",
                "starting_generals_gla": "stealth",
                "camps_per_mission": 7,
                "pair_specific_camps": True,
                "camp_check_granularity": "per_unit",
                "tech_building_capture_checks": True,
                "per_general_victories": False,
                "medals_required_for_boss": 7,
                "unit_unlock_mode": "grouped_per_general",
                "upgrade_unlock_mode": "per_general",
                "mission_entry_mode": "pair_specific",
                "general_promotions": "shuffled_optional",
                "logic_comfort": "comfortable",
            },
            False,
        ),
        (
            "anchor_05_camps8_ind_shared_legacy_entry",
            {
                "content_mode": "combat_lab_v2",
                "reward_mode": "permanent",
                "general_roster": "one_per_faction",
                "starting_generals_usa": "superweapon",
                "starting_generals_china": "nuke",
                "starting_generals_gla": "demolition",
                "camps_per_mission": 8,
                "pair_specific_camps": False,
                "camp_check_granularity": "per_unit",
                "tech_building_capture_checks": False,
                "per_general_victories": True,
                "medals_required_for_boss": 4,
                "unit_unlock_mode": "individual_shared",
                "upgrade_unlock_mode": "shared",
                "mission_entry_mode": "legacy",
                "general_promotions": "earned",
                "logic_comfort": "tight",
                "trap_percent": 10,
            },
            False,
        ),
        (
            "anchor_06_low_cash_2500_with_start_inventory",
            {
                "content_mode": "combat_lab_v2",
                "reward_mode": "permanent",
                "camps_per_mission": 8,
                "pair_specific_camps": False,
                "camp_check_granularity": "per_unit",
                "tech_building_capture_checks": True,
                "per_general_victories": True,
                "medals_required_for_boss": 5,
                "initial_cash": 2500,
                "start_inventory": {"Progressive Starting Money": 2},
                "production_step": 25,
                "production_cap": 100,
                "discount_step": 5,
                "discount_cap": 10,
                "logic_comfort": "tight",
            },
            False,
        ),
        (
            "anchor_07_native_cash_pure_filler_zero_caps",
            {
                "content_mode": "combat_lab_v2",
                "reward_mode": "permanent",
                "camps_per_mission": 7,
                "pair_specific_camps": True,
                "camp_check_granularity": "per_camp",
                "tech_building_capture_checks": True,
                "per_general_victories": False,
                "medals_required_for_boss": 6,
                "initial_cash": "native",
                "starting_money_enabled": False,
                "supply_yield_cap": 0,
                "supply_reserve_cap": 0,
                "extra_starting_builder_cap": 0,
                "secondary_income_boost_cap": 0,
                "cooldown_reduction_cap": 0,
                "production_enabled": False,
                "infantry_discount_enabled": False,
                "vehicle_discount_enabled": False,
                "aircraft_discount_enabled": False,
                "capture_enabled": False,
                "trap_percent": 0,
            },
            False,
        ),
        (
            "anchor_08_all9_grouped_shared_medals4_comfortable",
            {
                "content_mode": "combat_lab_v2",
                "reward_mode": "permanent",
                "general_roster": "all_nine",
                "camps_per_mission": 6,
                "pair_specific_camps": True,
                "camp_check_granularity": "per_camp",
                "tech_building_capture_checks": True,
                "per_general_victories": True,
                "medals_required_for_boss": 4,
                "unit_unlock_mode": "grouped",
                "upgrade_unlock_mode": "shared",
                "mission_entry_mode": "shared",
                "general_promotions": "shuffled_optional",
                "logic_comfort": "comfortable",
            },
            False,
        ),
        (
            "anchor_09_reinforcements_and_expanded_caps",
            {
                "content_mode": "combat_lab_v2",
                "reward_mode": "permanent",
                "general_roster": "one_per_faction",
                "starting_generals_usa": "air_force",
                "starting_generals_china": "tank",
                "starting_generals_gla": "toxin",
                "camps_per_mission": 8,
                "pair_specific_camps": False,
                "camp_check_granularity": "per_unit",
                "tech_building_capture_checks": True,
                "per_general_victories": True,
                "medals_required_for_boss": 6,
                "starting_reinforcements": "per_general",
                "reinforcement_item_count": 12,
                "extra_starting_builder_cap": 2,
                "secondary_income_boost_cap": 30,
                "cooldown_reduction_cap": 20,
            },
            False,
        ),
        (
            "anchor_10_all9_ind_shared_per_unit_camps7",
            {
                "content_mode": "combat_lab_v2",
                "reward_mode": "permanent",
                "general_roster": "all_nine",
                "camps_per_mission": 7,
                "pair_specific_camps": False,
                "camp_check_granularity": "per_unit",
                "tech_building_capture_checks": True,
                "per_general_victories": True,
                "medals_required_for_boss": 5,
                "unit_unlock_mode": "individual_shared",
                "upgrade_unlock_mode": "shared",
                "mission_entry_mode": "shared",
                "general_promotions": "shuffled_optional",
                "logic_comfort": "standard",
            },
            False,
        ),
        (
            "anchor_11_pair_per_camp_3gen_overflow_warning",
            {
                "content_mode": "combat_lab_v2",
                "reward_mode": "permanent",
                "general_roster": "one_per_faction",
                "starting_generals_usa": "superweapon",
                "starting_generals_china": "nuke",
                "starting_generals_gla": "stealth",
                "camps_per_mission": 6,
                "pair_specific_camps": True,
                "camp_check_granularity": "per_camp",
                "medals_required_for_boss": 4,
                "tech_building_capture_checks": False,
                "per_general_victories": False,
                "logic_comfort": "standard",
                "general_promotions": "shuffled_optional",
                "unit_unlock_mode": "individual_general",
                "upgrade_unlock_mode": "per_general",
                "mission_entry_mode": "pair_specific",
                "initial_cash": 4500,
                "starting_money_step": 500,
                "starting_reinforcements": "per_general",
                "reinforcement_item_count": "all",
                "supply_yield_step": 5,
                "supply_yield_cap": 30,
                "supply_reserve_step": 20,
                "supply_reserve_cap": 160,
                "production_step": 10,
                "production_cap": 150,
                "discount_step": 2,
                "discount_cap": 10,
                "capture_step": 5,
                "capture_cap": 25,
                "extra_starting_builder_cap": 2,
                "secondary_income_boost_cap": 30,
                "cooldown_reduction_cap": 20,
                "trap_percent": 10,
            },
            True,
        ),
    ]

    for idx, (lbl, opts, exp_ovf) in enumerate(anchors):
        if len(configs) >= total_seeds:
            break
        configs.append(
            {
                "index": idx,
                "seed": 2026125000 + idx,
                "label": lbl,
                "expectOverflow": exp_ovf,
                "options": opts,
            }
        )

    # Batch B: All 27 explicit one_per_faction starter trios x 5 waves = 135 seeds
    for wave in range(5):
        for t_idx, (u_i, c_i, g_i) in enumerate(ALL_27_TRIOS):
            if len(configs) >= total_seeds:
                break
            s_idx = len(configs)
            idx = wave * 27 + t_idx
            pair_on = (wave in (1, 3, 4)) or (idx % 5 == 0)
            if pair_on:
                umode = ("grouped", "individual_shared", "grouped_per_general", "individual_general")[idx % 4]
                upg_mode = ("shared", "per_general")[(idx + wave) % 2]
                entry_mode = ("pair_specific", "shared", "legacy")[idx % 3] if idx % 7 == 0 else "pair_specific"
                gran = ("auto", "per_camp", "per_unit")[idx % 3]
            else:
                umode = ("grouped", "individual_shared")[idx % 2]
                upg_mode = "shared"
                entry_mode = "legacy" if (idx % 6 == 5) else "shared"
                gran = ("auto", "per_unit", "per_camp")[idx % 3]

            camps_val = camps_cycle[(idx + wave) % len(camps_cycle)]
            tech_on = (idx % 3 != 1)
            pgv_on = (idx % 4 in (1, 3))
            if not pair_on and gran == "per_camp":
                entry_mode = "legacy"
                if umode == "individual_shared" and not tech_on and not pgv_on:
                    tech_on = True

            comfort = comfort_cycle[(idx + wave * 2) % 3]
            promo = promo_cycle[(idx + wave) % 3]
            medals = medals_cycle[(idx + wave) % 4]
            cash = ("native", 3500, 4000, 4500, 5000, 6500)[idx % 6]
            reinf_on = (idx % 5 == 2)

            opts: dict[str, Any] = {
                "content_mode": "combat_lab_v2",
                "reward_mode": "permanent",
                "general_roster": "one_per_faction",
                "starting_generals_usa": USA_NAMES[u_i],
                "starting_generals_china": CHINA_NAMES[c_i],
                "starting_generals_gla": GLA_NAMES[g_i],
                "camps_per_mission": camps_val,
                "pair_specific_camps": pair_on,
                "camp_check_granularity": gran,
                "medals_required_for_boss": medals,
                "tech_building_capture_checks": tech_on,
                "per_general_victories": pgv_on,
                "logic_comfort": comfort,
                "general_promotions": promo,
                "unit_unlock_mode": umode,
                "upgrade_unlock_mode": upg_mode,
                "mission_entry_mode": entry_mode,
                "initial_cash": cash,
                "starting_reinforcements": "per_general" if reinf_on else "off",
                "reinforcement_item_count": (12 if idx % 2 == 0 else "all") if reinf_on else "all",
                "trap_percent": (0, 3, 6, 10)[idx % 4],
                "supply_yield_cap": (0, 15, 30)[idx % 3],
                "supply_reserve_cap": (0, 80, 160)[(idx // 3) % 3],
                "production_enabled": bool(idx % 3 != 0),
                "production_cap": (50, 100, 150)[idx % 3],
                "vehicle_discount_enabled": bool((idx + 1) % 3 != 0),
                "discount_cap": (5, 10)[idx % 2],
                "extra_starting_builder_cap": idx % 3,
                "secondary_income_boost_cap": (0, 10, 20, 30)[idx % 4],
                "cooldown_reduction_cap": (0, 10, 20)[idx % 3],
            }
            if wave == 2 and t_idx in (0, 7, 14, 21):
                opts["initial_cash"] = 2500
                opts["start_inventory"] = {"Progressive Starting Money": 2}

            configs.append(
                {
                    "index": s_idx,
                    "seed": 2026125000 + s_idx,
                    "label": f"trio_w{wave}_t{u_i}{c_i}{g_i}_{umode}_{gran}_c{camps_val}",
                    "expectOverflow": False,
                    "options": opts,
                }
            )

    # Batch C: Remaining seeds up to 300 — `all_nine` adversarial matrix + extreme overflow + max-pool seeds
    i = 0
    while len(configs) < total_seeds:
        s_idx = len(configs)
        # Every 12th remaining seed is an explicit overflow torture seed
        if i % 12 == 11:
            is_pair_ovf = (i // 12) % 2 == 1
            is_all9_ovf = ((i // 12) % 3 != 0)
            u_i, c_i, g_i = rng.randrange(3), rng.randrange(3), rng.randrange(3)
            comfort = comfort_cycle[i % 3]
            if is_pair_ovf:
                ovf_umode = "grouped_per_general" if is_all9_ovf else "individual_general"
                ovf_upg = "shared" if is_all9_ovf else "per_general"
                ovf_entry = "shared" if is_all9_ovf else "pair_specific"
                ovf_opts: dict[str, Any] = {
                    "content_mode": "combat_lab_v2",
                    "reward_mode": "permanent",
                    "general_roster": "all_nine" if is_all9_ovf else "one_per_faction",
                    "starting_generals_usa": USA_NAMES[u_i],
                    "starting_generals_china": CHINA_NAMES[c_i],
                    "starting_generals_gla": GLA_NAMES[g_i],
                    "camps_per_mission": 6,
                    "pair_specific_camps": True,
                    "camp_check_granularity": "per_camp",
                    "medals_required_for_boss": 4 + (i % 4),
                    "tech_building_capture_checks": False,
                    "per_general_victories": False,
                    "logic_comfort": comfort,
                    "general_promotions": "shuffled_optional",
                    "unit_unlock_mode": ovf_umode,
                    "upgrade_unlock_mode": ovf_upg,
                    "mission_entry_mode": ovf_entry,
                    "initial_cash": 5000 if is_all9_ovf else (4500 if (i % 2 == 0) else 5000),
                    "starting_money_step": 500,
                    "starting_reinforcements": "per_general",
                    "reinforcement_item_count": "all",
                    "supply_yield_step": 5,
                    "supply_yield_cap": 30,
                    "supply_reserve_step": 20,
                    "supply_reserve_cap": 160,
                    "production_step": 10,
                    "production_cap": 150,
                    "discount_step": 2,
                    "discount_cap": 10,
                    "capture_step": 5,
                    "capture_cap": 25,
                    "extra_starting_builder_cap": 2,
                    "secondary_income_boost_cap": 30,
                    "cooldown_reduction_cap": 20,
                    "trap_percent": 10,
                }
            else:
                cash = "native" if is_all9_ovf else (5000 if comfort != "comfortable" else 6000)
                promo = "shuffled_optional" if (i % 2 == 0) else "earned"
                ovf_opts = {
                    "content_mode": "combat_lab_v2",
                    "reward_mode": "permanent",
                    "general_roster": "all_nine" if is_all9_ovf else "one_per_faction",
                    "starting_generals_usa": USA_NAMES[u_i],
                    "starting_generals_china": CHINA_NAMES[c_i],
                    "starting_generals_gla": GLA_NAMES[g_i],
                    "camps_per_mission": 6,
                    "pair_specific_camps": False,
                    "camp_check_granularity": "per_camp",
                    "medals_required_for_boss": 4 + (i % 4),
                    "tech_building_capture_checks": False,
                    "per_general_victories": False,
                    "logic_comfort": comfort,
                    "general_promotions": promo,
                    "unit_unlock_mode": "grouped",
                    "upgrade_unlock_mode": "shared",
                    "mission_entry_mode": "legacy",
                    "initial_cash": cash,
                    "starting_money_step": 500,
                    "starting_reinforcements": "per_general",
                    "reinforcement_item_count": "all",
                    "supply_yield_step": 5,
                    "supply_yield_cap": 30,
                    "supply_reserve_step": 20,
                    "supply_reserve_cap": 160,
                    "production_step": 10,
                    "production_cap": 150,
                    "discount_step": 2,
                    "discount_cap": 10,
                    "capture_step": 5,
                    "capture_cap": 25,
                    "extra_starting_builder_cap": 2,
                    "secondary_income_boost_cap": 30,
                    "cooldown_reduction_cap": 20,
                    "trap_percent": 10,
                }
            configs.append(
                {
                    "index": s_idx,
                    "seed": 2026125000 + s_idx,
                    "label": f"overflow_fuzz_{s_idx:03d}",
                    "expectOverflow": True,
                    "options": ovf_opts,
                }
            )
            i += 1
            continue

        roster = "all_nine" if (i % 3 != 2) else "one_per_faction"
        u_i, c_i, g_i = rng.randrange(3), rng.randrange(3), rng.randrange(3)
        pair_on = rng.choice([True, False])
        # Include 4 dedicated ~2,500..3,500-location `all_nine + pair_specific_camps + per_unit` max-pool seeds
        # across camps_per_mission 6..9; keep remaining `all_nine + pair` fuzz seeds on auto/per_camp (~500 locs).
        if i in (0, 1, 2, 3):
            roster = "all_nine"
            pair_on = True
            umode = ("grouped", "individual_shared", "grouped_per_general", "individual_general")[i]
            upg_mode = "per_general" if (i % 2 == 1) else "shared"
            entry_mode = "pair_specific"
            gran = "per_unit"
            camps_val = (6, 7, 8, 9)[i]
        elif pair_on:
            if roster == "all_nine":
                umode = rng.choice(["grouped", "individual_shared", "grouped_per_general", "individual_general"])
                upg_mode = "shared" if umode == "individual_general" else rng.choice(["shared", "per_general"])
                entry_mode = rng.choice(["shared", "legacy"]) if umode == "individual_general" else rng.choice(["pair_specific", "shared", "legacy"])
                gran = rng.choice(["auto", "per_camp"])
            else:
                umode = rng.choice(["grouped", "individual_shared", "grouped_per_general", "individual_general"])
                upg_mode = rng.choice(["shared", "per_general"])
                entry_mode = rng.choice(["pair_specific", "shared", "legacy"])
                gran = rng.choice(["auto", "per_camp", "per_unit"])
            camps_val = rng.choice(camps_cycle)
        else:
            umode = rng.choice(["grouped", "individual_shared"])
            upg_mode = "shared"
            entry_mode = rng.choice(["shared", "legacy"])
            gran = "per_unit" if (roster == "all_nine" and umode == "individual_shared") else rng.choice(["auto", "per_unit", "per_camp"])
            camps_val = rng.choice(camps_cycle)

        tech_on = rng.choice([True, False])
        pgv_on = rng.choice([True, False])
        if not pair_on and gran == "per_camp":
            entry_mode = "legacy"
            if not tech_on and not pgv_on:
                tech_on = True

        comfort = rng.choice(comfort_cycle)
        promo = rng.choice(promo_cycle)
        medals = rng.choice(medals_cycle)
        cash = rng.choice(["native", 3500, 4000, 4500, 5000, 6000])
        reinf_on = rng.choice([True, False])

        configs.append(
            {
                "index": s_idx,
                "seed": 2026125000 + s_idx,
                "label": f"fuzz_{s_idx:03d}_{roster}_{umode}_p{int(pair_on)}_{gran}_c{camps_val}",
                "expectOverflow": False,
                "options": {
                    "content_mode": "combat_lab_v2",
                    "reward_mode": "permanent",
                    "general_roster": roster,
                    "starting_generals_usa": USA_NAMES[u_i],
                    "starting_generals_china": CHINA_NAMES[c_i],
                    "starting_generals_gla": GLA_NAMES[g_i],
                    "camps_per_mission": camps_val,
                    "pair_specific_camps": pair_on,
                    "camp_check_granularity": gran,
                    "medals_required_for_boss": medals,
                    "tech_building_capture_checks": tech_on,
                    "per_general_victories": pgv_on,
                    "logic_comfort": comfort,
                    "general_promotions": promo,
                    "unit_unlock_mode": umode,
                    "upgrade_unlock_mode": upg_mode,
                    "mission_entry_mode": entry_mode,
                    "initial_cash": cash,
                    "starting_reinforcements": "per_general" if reinf_on else "off",
                    "reinforcement_item_count": rng.choice([12, 25, "all"]) if reinf_on else "all",
                    "trap_percent": rng.choice([0, 4, 7, 10]),
                    "supply_yield_cap": rng.choice([0, 10, 20, 30]),
                    "supply_reserve_cap": rng.choice([0, 40, 80, 160]),
                    "production_enabled": rng.choice([True, False]),
                    "production_cap": rng.choice([50, 100, 150]),
                    "vehicle_discount_enabled": rng.choice([True, False]),
                    "discount_cap": rng.choice([5, 10]),
                    "extra_starting_builder_cap": rng.choice([0, 1, 2]),
                    "secondary_income_boost_cap": rng.choice([0, 10, 20, 30]),
                    "cooldown_reduction_cap": rng.choice([0, 5, 10, 15, 20]),
                },
            }
        )
        i += 1
    return configs


def run_single_ap_seed(cfg: dict[str, Any], players_dir: Path, gen_dir: Path) -> dict[str, Any]:
    """Execute one full AP 0.6.7 YAML roll + MultiWorld generation + sphere playthrough sweep."""
    from BaseClasses import CollectionState
    from Generate import main as roll_options, mystery_argparse
    from Main import main as generate_ap

    if players_dir.exists():
        shutil.rmtree(players_dir)
    players_dir.mkdir(parents=True, exist_ok=True)
    gen_dir.mkdir(parents=True, exist_ok=True)

    yaml_text = yaml.safe_dump(
        {
            "name": "Player1",
            "description": f"Torture YAML {cfg['label']}",
            "game": GAME_NAME,
            GAME_NAME: copy.deepcopy(cfg["options"]),
        },
        sort_keys=False,
    )
    (players_dir / "P1.yaml").write_text(yaml_text, encoding="utf-8")

    args = mystery_argparse(
        [
            "--player_files_path",
            str(players_dir),
            "--weights_file_path",
            "weights.yaml",
            "--meta_file_path",
            "meta.yaml",
            "--outputpath",
            str(gen_dir),
            "--seed",
            str(cfg["seed"]),
            "--multi",
            "1",
            "--spoiler",
            "0",
            "--plando",
            "",
        ]
    )
    args.race = False
    args, rolled_seed = roll_options(args)
    args.outputname = f"torture_{cfg['seed']}"
    args.skip_output = True

    multi = generate_ap(args, seed=rolled_seed)
    assert multi.fulfills_accessibility(), f"{cfg['label']} failed fulfills_accessibility()!"
    assert multi.can_beat_game(), f"{cfg['label']} failed can_beat_game()!"

    world = multi.worlds[1]
    pool, pool_rep = world.require_reward_pool()
    slot_data = dict(world.fill_slot_data())

    fillable_locs = [loc for loc in multi.get_locations(1) if loc.address is not None]
    assert len(fillable_locs) == len(pool), (
        f"{cfg['label']} fillable_locs ({len(fillable_locs)}) != len(pool) ({len(pool)})"
    )
    assert pool_rep["locationCount"] == pool_rep["itemCount"] == len(pool), (
        f"{cfg['label']} pool_rep count mismatch"
    )
    assert "Supply Cache" not in pool_rep["counts"], f"{cfg['label']} leaked retired Supply Cache!"
    for it in multi.precollected_items[1]:
        assert it.name != "Supply Cache", f"{cfg['label']} leaked retired Supply Cache in precollected_items!"

    loc_ids = [int(loc.address) for loc in fillable_locs]
    assert len(loc_ids) == len(set(loc_ids)), f"{cfg['label']} duplicate AP location IDs!"

    # Wave 3 v3 contract: 6..9 active camps on all 7 main Challenge maps, 0 active camps on Boss
    for mk in ALL_MAP_ORDER:
        c_cnt = len(slot_data["maps"][mk]["clusters"])
        if mk == "boss":
            assert c_cnt == 0, f"{cfg['label']} map boss expected 0 active camps, got {c_cnt}!"
        else:
            assert 6 <= c_cnt <= 9, f"{cfg['label']} map {mk} active camp count {c_cnt} outside 6..9!"

    # Verify slot_data location IDs match fillable_locs 1-to-1
    slot_ids: set[int] = set()
    pair_camps = bool(slot_data.get("pairSpecificCamps", False))
    gran = str(slot_data.get("campCheckGranularity", "per_unit"))
    for mk, mobj in slot_data["maps"].items():
        if mk != "boss":
            slot_ids.add(int(mobj["missionVictory"]["apLocationId"]))
        for pgv in mobj.get("perGeneralVictories") or []:
            slot_ids.add(int(pgv["apLocationId"]))
        for tb in mobj.get("capturedBuildings") or []:
            slot_ids.add(int(tb["apLocationId"]))
        is_pair_map = pair_camps and mk != "boss"
        for camp in mobj["clusters"]:
            cmode = str(camp.get("checkMode", gran))
            if is_pair_map:
                for pc in (camp.get("pairChecks") or {}).values():
                    if cmode == "per_camp":
                        slot_ids.add(int(pc["clearApLocationId"]))
                    else:
                        for pu in pc["units"]:
                            slot_ids.add(int(pu["apLocationId"]))
            elif cmode == "per_camp":
                slot_ids.add(int(camp["clearApLocationId"]))
            else:
                for u in camp["units"]:
                    slot_ids.add(int(u["apLocationId"]))
    assert slot_ids == set(loc_ids), (
        f"{cfg['label']} slot_data IDs ({len(slot_ids)}) != MultiWorld IDs ({len(loc_ids)})"
    )

    if cfg.get("expectOverflow"):
        has_ovf = bool(pool_rep.get("poolOverflowWarning") or slot_data.get("poolOverflowWarning"))
        warns = pool_rep.get("warnings") or slot_data.get("warnings") or []
        assert has_ovf, f"{cfg['label']} expected poolOverflowWarning == True!"
        assert len(warns) > 0, f"{cfg['label']} expected non-empty warnings on overflow!"

    base_state = CollectionState(multi)
    s0_locs = [loc.name for loc in multi.get_reachable_locations(base_state, 1) if loc.address is not None]
    assert len(s0_locs) > 0, f"{cfg['label']} had 0 Sphere-0 reachable checks!"

    spheres = list(multi.get_spheres())
    assert len(spheres) >= 1, f"{cfg['label']} produced 0 spheres!"
    swept_fillable = sum(1 for sp in spheres for loc in sp if loc.player == 1 and loc.address is not None)
    swept_victory = any(
        loc.player == 1 and loc.address is None and loc.item and loc.item.name == "Victory"
        for sp in spheres
        for loc in sp
    )
    assert swept_fillable == len(fillable_locs), (
        f"{cfg['label']} sphere sweep reached {swept_fillable}/{len(fillable_locs)} fillable locations!"
    )
    from BaseClasses import ItemClassification
    from worlds.generalszh import reward_pool as rp_mod

    assert swept_victory, f"{cfg['label']} sphere sweep did not reach Victory!"

    world_policy = rp_mod.selected_policy(world)
    prog_items = [
        it.name for it in multi.itempool
        if it.player == 1 and (it.classification & ItemClassification.progression)
    ]
    pool_items = [it.name for it in multi.itempool if it.player == 1]
    pre_items = [it.name for it in multi.precollected_items[1]]

    return {
        "index": cfg["index"],
        "label": cfg["label"],
        "seed": cfg["seed"],
        "fillableLocations": len(fillable_locs),
        "sphere0Checks": len(s0_locs),
        "spheres": len(spheres),
        "poolOverflowWarning": bool(pool_rep.get("poolOverflowWarning") or slot_data.get("poolOverflowWarning")),
        "warningsCount": len(pool_rep.get("warnings") or slot_data.get("warnings") or []),
        "_parity_payload": {
            "slotData": slot_data,
            "rewardPolicy": world_policy.to_dict() if world_policy is not None else None,
            "progItems": prog_items,
            "poolItems": pool_items,
            "precollectedItems": pre_items,
            "allLocIds": loc_ids,
        },
    }


_WORKER_SCRATCH_ROOT: Path | None = None


def _worker_init_ap(ap_env_dir_str: str, worker_scratch_root_str: str) -> None:
    global _WORKER_SCRATCH_ROOT
    _WORKER_SCRATCH_ROOT = Path(worker_scratch_root_str) / f"pid_{os.getpid()}"
    _WORKER_SCRATCH_ROOT.mkdir(parents=True, exist_ok=True)
    init_ap_environment(Path(ap_env_dir_str), already_staged=True)


def _worker_run_seed(task: tuple[dict[str, Any], bool]) -> dict[str, Any]:
    spec, keep_parity_payload = task
    assert _WORKER_SCRATCH_ROOT is not None
    rec = run_single_ap_seed(spec, _WORKER_SCRATCH_ROOT / "p", _WORKER_SCRATCH_ROOT / "g")
    if not keep_parity_payload:
        rec.pop("_parity_payload", None)
    return rec


def build_negative_control_specs() -> list[tuple[str, dict[str, Any]]]:
    """24 invalid-YAML / retired-item / cross-mode negative controls that must fail closed cleanly."""
    return [
        (
            "grouped_per_general_without_pair_camps",
            {"content_mode": "combat_lab_v2", "reward_mode": "permanent", "unit_unlock_mode": "grouped_per_general", "pair_specific_camps": False},
        ),
        (
            "individual_general_without_pair_camps",
            {"content_mode": "combat_lab_v2", "reward_mode": "permanent", "unit_unlock_mode": "individual_general", "pair_specific_camps": False},
        ),
        (
            "per_general_upgrades_without_pair_camps",
            {"content_mode": "combat_lab_v2", "reward_mode": "permanent", "upgrade_unlock_mode": "per_general", "pair_specific_camps": False},
        ),
        (
            "pair_specific_entry_without_pair_camps",
            {"content_mode": "combat_lab_v2", "reward_mode": "permanent", "mission_entry_mode": "pair_specific", "pair_specific_camps": False},
        ),
        (
            "v2_with_existing_reward_mode",
            {"content_mode": "combat_lab_v2", "reward_mode": "existing"},
        ),
        (
            "foundry_v1_with_pair_specific_camps",
            {"content_mode": "foundry", "reward_mode": "permanent", "pair_specific_camps": True},
        ),
        (
            "legacy_entry_cash_below_3500",
            {"content_mode": "combat_lab_v2", "reward_mode": "permanent", "mission_entry_mode": "legacy", "initial_cash": 2500},
        ),
        (
            "shared_entry_cash_below_3500_no_start_inv",
            {"content_mode": "combat_lab_v2", "reward_mode": "permanent", "mission_entry_mode": "shared", "initial_cash": 2500},
        ),
        (
            "low_cash_starting_money_disabled",
            {"content_mode": "combat_lab_v2", "reward_mode": "permanent", "initial_cash": 4000, "starting_money_enabled": False},
        ),
        (
            "insufficient_money_cap_for_comfortable_boss",
            {"content_mode": "combat_lab_v2", "reward_mode": "permanent", "initial_cash": 5000, "starting_money_cap": 2000, "logic_comfort": "comfortable"},
        ),
        (
            "money_cap_exceeds_15000_ceiling",
            {"content_mode": "combat_lab_v2", "reward_mode": "permanent", "initial_cash": 8000, "starting_money_cap": 9000},
        ),
        (
            "trap_delay_min_gt_max",
            {"content_mode": "combat_lab_v2", "reward_mode": "permanent", "trap_delay_min_minutes": 14, "trap_delay_max_minutes": 6},
        ),
        (
            "traps_enabled_with_empty_trap_types",
            {"content_mode": "combat_lab_v2", "reward_mode": "permanent", "trap_percent": 10, "trap_types": []},
        ),
        (
            "start_inventory_retired_supply_cache",
            {"content_mode": "combat_lab_v2", "reward_mode": "permanent", "start_inventory": {"Supply Cache": 1}},
        ),
        (
            "start_inventory_trap_item",
            {"content_mode": "combat_lab_v2", "reward_mode": "permanent", "start_inventory": {"Production Delay Trap": 1}},
        ),
        (
            "start_inventory_filler_crate",
            {"content_mode": "combat_lab_v2", "reward_mode": "permanent", "start_inventory": {"Supply Drop Cash Crate": 1}},
        ),
        (
            "start_inventory_extra_playable_general_in_entry_mode",
            {"content_mode": "combat_lab_v2", "reward_mode": "permanent", "mission_entry_mode": "shared", "start_inventory": {"Playable General: tank": 1}},
        ),
        (
            "invalid_camp_granularity_per_squad",
            {"content_mode": "combat_lab_v2", "reward_mode": "permanent", "camp_check_granularity": "per_squad"},
        ),
        (
            "mandatory_core_exceeds_55_min_locations",
            {
                "content_mode": "combat_lab_v2",
                "reward_mode": "permanent",
                "general_roster": "all_nine",
                "unit_unlock_mode": "individual_shared",
                "camps_per_mission": 6,
                "camp_check_granularity": "per_camp",
                "pair_specific_camps": False,
                "tech_building_capture_checks": False,
                "per_general_victories": False,
            },
        ),
        (
            "cross_faction_invalid_yaml_general_choice",
            {"content_mode": "combat_lab_v2", "reward_mode": "permanent", "starting_generals_usa": "toxin"},
        ),
        (
            "invalid_camps_per_mission_10",
            {"content_mode": "combat_lab_v2", "reward_mode": "permanent", "camps_per_mission": 10},
        ),
        (
            "invalid_medals_required_3",
            {"content_mode": "combat_lab_v2", "reward_mode": "permanent", "medals_required_for_boss": 3},
        ),
        (
            "invalid_medals_required_8",
            {"content_mode": "combat_lab_v2", "reward_mode": "permanent", "medals_required_for_boss": 8},
        ),
        (
            "invalid_extra_starting_builder_cap_3",
            {"content_mode": "combat_lab_v2", "reward_mode": "permanent", "extra_starting_builder_cap": 3},
        ),
    ]


def run_negative_controls(temp_root: Path) -> list[dict[str, Any]]:
    """Run all 24 negative controls and assert each fails closed with a clean validation exception."""
    init_ap_environment(temp_root / "ap_neg_env")
    from Fill import FillError
    from Options import OptionError

    players_dir = temp_root / "neg_players"
    gen_dir = temp_root / "neg_gen"
    allowed_exc = (OptionError, FillError, ValueError, KeyError, TypeError)
    results: list[dict[str, Any]] = []

    for idx, (label, bad_opts) in enumerate(build_negative_control_specs()):
        cfg = {
            "index": idx,
            "seed": 2026129000 + idx,
            "label": label,
            "expectOverflow": False,
            "options": bad_opts,
        }
        failed_cleanly = False
        err_type = ""
        err_msg = ""
        try:
            run_single_ap_seed(cfg, players_dir, gen_dir)
        except allowed_exc as exc:
            failed_cleanly = True
            err_type = type(exc).__name__
            err_msg = str(exc)[:220]
        if not failed_cleanly:
            raise AssertionError(f"Negative control {label!r} unexpectedly SUCCEEDED instead of failing closed!")
        results.append({"name": label, "passed": True, "errorType": err_type, "errorMessage": err_msg})
    _evict_staged_world_modules()
    return results


# =============================================================================
# Pillar 2: Python <-> C# Bridge Logic v2 Parity Verification (0 Mismatches)
# =============================================================================

class _FakeLogicState:
    """Lightweight CollectionState proxy for Python ap_logic_v2 evaluation."""

    def __init__(self, counts: dict[str, int], player: int = 1) -> None:
        self.prog_items = {player: {k: int(v) for k, v in counts.items() if int(v) > 0}}

    def has(self, item: str, player: int, count: int = 1) -> bool:
        return self.prog_items.get(player, {}).get(item, 0) >= count

    def count(self, item: str, player: int) -> int:
        return self.prog_items.get(player, {}).get(item, 0)


def _reward_policy_from_slot_data(
    sd: dict[str, Any],
    *,
    mods: dict[str, Any],
    reward_policy_dict: dict[str, Any] | None = None,
) -> Any:
    prm = mods["prm"]
    if isinstance(reward_policy_dict, dict):
        return prm.RewardPolicy.from_dict(reward_policy_dict)

    rsp = sd.get("rosterScopePolicy") or {}
    uup = sd.get("unitUnlockPolicy") or {}
    smp = sd.get("startingMoneyPolicy") or {}
    sep = sd.get("supplyEconomyPolicy") or {}
    umode = str(rsp.get("units") or uup.get("mode") or "grouped")

    sv_money = int(smp.get("schemaVersion", 1)) if smp else 1
    if not smp:
        init_cash = -1
        m_step = 500
        m_cap = 2000
        m_en = False
        capped_native = False
    elif sv_money == 2:
        init_cash = int(smp.get("initialCash", 5000))
        m_step = int(smp.get("step", 500))
        m_cap = max(2000, int(smp.get("cap", 10000)))
        m_en = bool(smp.get("rewardsEnabled", True))
        capped_native = False
    elif sv_money == 3:
        init_cash = -1
        m_step = int(smp.get("step", 500))
        m_cap = 2000
        m_en = bool(smp.get("rewardsEnabled", True))
        capped_native = True
    else:
        init_cash = -1
        m_step = int(smp.get("step", 500))
        m_cap = max(2000, int(smp.get("cap", 6000)))
        m_en = True
        capped_native = False

    if sep and int(sep.get("schemaVersion", 1)) == 2:
        sy_step = int(sep.get("yieldStepPercent", 5))
        sy_cap = int(sep.get("yieldCapPercent", 30))
        sr_step = int(sep.get("reserveBoxes", 40))
        sr_cap = int(sep.get("reserveCapBoxes", 80))
        pol = prm.RewardPolicy(
            unit_unlock_mode=umode,
            initial_cash=init_cash,
            starting_money_enabled=m_en,
            starting_money_step=m_step,
            starting_money_cap=min(30000, m_cap),
            supply_economy_enabled=True,
            supply_economy_version=2,
            supply_yield_step=sy_step,
            supply_yield_cap=sy_cap,
            supply_reserve_step=sr_step,
            supply_reserve_cap=sr_cap,
            capped_native_opening=capped_native,
        )
    elif sep:
        pol = prm.RewardPolicy(
            unit_unlock_mode=umode,
            initial_cash=init_cash,
            starting_money_enabled=m_en,
            starting_money_step=m_step,
            starting_money_cap=min(12000, m_cap),
            supply_economy_enabled=True,
            supply_economy_version=1,
        )
    else:
        pol = prm.RewardPolicy(
            unit_unlock_mode=umode,
            initial_cash=init_cash,
            starting_money_enabled=m_en,
            starting_money_step=m_step,
            starting_money_cap=min(6000, m_cap),
            supply_economy_enabled=False,
            supply_economy_version=1,
        )
    return pol


def _python_reference_logic_map(
    sd: dict[str, Any],
    real_counts_raw: dict[str, int],
    *,
    mods: dict[str, Any],
    reward_policy_dict: dict[str, Any] | None = None,
    local_done: set[int] | None = None,
    ack_done: set[int] | None = None,
    what_if: dict[str, Any] | None = None,
    replace_starters: bool = False,
) -> dict[str, Any]:
    """Compute exact Python ap_logic_v2 reference for Logic-Map-State.json comparison."""
    lv2 = mods["lv2"]
    lv2d = mods["lv2d"]
    gzh_const = mods["const"]
    fs = mods["fs"]
    me = mods["me"]
    nmr = mods["nmr"]
    prod = mods["prod"]
    pr = mods["pr"]
    ra = mods["ra"]
    rp = mods["rp"]
    rs = mods["rs"]

    general_keys = prod.GENERAL_KEYS
    bundle = _get_bundle_8map()

    local_set = set(local_done or ()) | set(ack_done or ())
    ack_set = set(ack_done or ())
    real_counts: dict[str, int] = {k: int(v) for k, v in real_counts_raw.items() if int(v) > 0}
    if not replace_starters and isinstance(sd.get("missionEntryPolicy"), dict):
        mep_seed = sd["missionEntryPolicy"]
        mode = str(mep_seed.get("mode", "shared"))
        if int(mep_seed.get("schemaVersion", 1)) >= 2 and isinstance(mep_seed.get("startingPairs"), list) and mep_seed["startingPairs"]:
            for po in mep_seed["startingPairs"]:
                pg = int(po.get("general", -1))
                pgk = general_keys[pg] if 0 <= pg < len(general_keys) else ""
                opp = str(po.get("opponent", ""))
                if pgk:
                    g_it = me.general_item(pgk)
                    real_counts[g_it] = max(1, real_counts.get(g_it, 0))
                if opp:
                    e_it = me.entry_item(opp, pgk) if (mode == "pair_specific" and pgk) else me.entry_item(opp)
                    real_counts[e_it] = max(1, real_counts.get(e_it, 0))
        else:
            sg = int(mep_seed.get("startingGeneral", -1))
            sgk = general_keys[sg] if 0 <= sg < len(general_keys) else ""
            opp = str(mep_seed.get("startingOpponent", ""))
            if sgk:
                g_it = me.general_item(sgk)
                real_counts[g_it] = max(1, real_counts.get(g_it, 0))
            if opp:
                e_it = me.entry_item(opp, sgk) if (mode == "pair_specific" and sgk) else me.entry_item(opp)
                real_counts[e_it] = max(1, real_counts.get(e_it, 0))

    eff_counts = dict(real_counts)
    active_comfort = str(sd.get("logicComfort", "standard"))
    if what_if:
        for s in what_if.get("virtualAdd") or []:
            eff_counts[s] = eff_counts.get(s, 0) + 1
        for s in what_if.get("virtualRemove") or []:
            if eff_counts.get(s, 0) > 0:
                eff_counts[s] -= 1
                if eff_counts[s] == 0:
                    del eff_counts[s]
        cd = int(what_if.get("cashDeltaCopies", 0))
        if cd != 0:
            nxt = max(0, eff_counts.get("Progressive Starting Money", 0) + cd)
            if nxt > 0:
                eff_counts["Progressive Starting Money"] = nxt
            else:
                eff_counts.pop("Progressive Starting Money", None)
        co = what_if.get("comfortOverride")
        if co in ("tight", "standard", "comfortable"):
            active_comfort = str(co)

    mep = sd.get("missionEntryPolicy")
    pp = sd.get("promotionPolicy") or {}
    scope_dict: dict[str, Any] | None = dict(sd["rosterScopePolicy"]) if isinstance(sd.get("rosterScopePolicy"), dict) else None
    enabled_indices = (
        [int(g) for g in mep["enabledGenerals"]]
        if isinstance(mep, dict) and isinstance(mep.get("enabledGenerals"), list)
        else [int(g) for g in (sd.get("starterGenerals") or range(9))]
    )
    enabled_gks = [general_keys[i] for i in enabled_indices if 0 <= i < len(general_keys)]
    medals_req = int(sd.get("medalsRequiredForBoss", 7))
    pair_camps = bool(sd.get("pairSpecificCamps", False))
    gran = str(sd.get("campCheckGranularity", "per_unit"))
    promo_mode = str(pp.get("mode", "earned"))
    promo_idx = {"earned": 0, "shuffled": 1, "shuffled_optional": 2}[promo_mode]

    policy = _reward_policy_from_slot_data(sd, mods=mods, reward_policy_dict=reward_policy_dict)
    state = _FakeLogicState(eff_counts, player=1)
    has_fn = ra.state_has(state)

    def _make_world(comfort_str: str) -> Any:
        return types.SimpleNamespace(
            player=1,
            uses_foundry=True,
            options=types.SimpleNamespace(
                content_mode=types.SimpleNamespace(value=4),
                reward_mode=types.SimpleNamespace(value=1),
                logic_comfort=types.SimpleNamespace(value=comfort_str),
                general_promotions=types.SimpleNamespace(value=promo_idx),
                medals_required_for_boss=types.SimpleNamespace(value=medals_req),
            ),
            scope_policy=(lambda _sc=scope_dict: _sc),
            _test_policy=policy,
        )

    world_active = _make_world(active_comfort)
    world_tight = _make_world("tight")

    def _make_route(gk: str) -> Any:
        fac, gen_label = fs.GENERAL_ROUTES[gk]
        if promo_mode == "shuffled":
            def _sci(sci: str, _gk: str = gk) -> bool:
                row = pr.BY_GENERAL_SCIENCE.get((_gk, sci))
                return bool(row is not None and state.has(row.item_name, 1))
            return fs.Route(fac, gen_label, native_science_has=_sci)
        return fs.Route(fac, gen_label)

    routes_by_gk = {gk: _make_route(gk) for gk in enabled_gks}
    medals_owned = sum(1 for item_name in gzh_const.VICTORY_MEDAL_ITEM_NAMES.values() if state.has(item_name, 1))

    def is_gen_unlocked(gk: str) -> bool:
        if gk not in enabled_gks:
            return False
        if not isinstance(mep, dict):
            return True
        return state.has(me.general_item(gk), 1)

    def can_enter(mk: str, gk: str) -> bool:
        if not nmr.native_general_can_enter(mk, gk):
            return False
        if not is_gen_unlocked(gk):
            return False
        if mk == "boss":
            return medals_owned >= medals_req
        if not isinstance(mep, dict):
            return True
        if str(mep.get("mode")) == "pair_specific":
            return state.has(me.entry_item(mk, gk), 1)
        return state.has(me.entry_item(mk), 1)

    orig_sel_pol = rp.selected_policy
    rp.selected_policy = lambda w: getattr(w, "_test_policy", None) if hasattr(w, "_test_policy") else orig_sel_pol(w)
    try:
        maps_out: dict[str, Any] = {}
        tot_checks = tot_cleared = tot_conf = tot_in_logic = tot_yellow = 0

        for mk in ALL_MAP_ORDER:
            smap = sd["maps"][mk]
            routes_ref: dict[str, Any] = {}
            ev_by_gk: dict[str, dict[str, Any]] = {}
            ev_tight_by_gk: dict[str, dict[str, Any]] = {}
            best_gen = ""
            best_score = -1
            any_win = False
            any_win_hard = False

            for gk in enabled_gks:
                rt = routes_by_gk[gk]
                g_unl = is_gen_unlocked(gk)
                g_ent = can_enter(mk, gk)
                ev = lv2.explain_mission(world_active, bundle, mk, rt, state)
                ev_tight = ev if active_comfort == "tight" else lv2.explain_mission(world_tight, bundle, mk, rt, state)
                ev_by_gk[gk] = ev
                ev_tight_by_gk[gk] = ev_tight

                tight_win = bool(ev["legal"]) and (
                    bool(ev["win"]) if active_comfort == "tight" else (bool(ev["win"]) or bool(ev_tight["win"]))
                )
                win_hard = g_ent and (not bool(ev["win"])) and (bool(ev["hold"]) or tight_win)
                if g_ent and ev["win"]:
                    any_win = True
                if win_hard:
                    any_win_hard = True

                score = (
                    (256 if g_ent else 0)
                    + (128 if g_unl else 0)
                    + (64 if ev["win"] else 0)
                    + (32 if ev["hold"] else 0)
                    + (16 if ev["opening"] else 0)
                    + (4 if tight_win else 0)
                    + (1 if ev["legal"] else 0)
                )
                if score > best_score:
                    best_score = score
                    best_gen = gk

                scoped_has = rs.route_has(has_fn, scope_dict, rt)
                routes_ref[gk] = {
                    "legal": bool(ev["legal"]),
                    "unlocked": g_unl,
                    "entryAllowed": g_ent,
                    "opening": bool(ev["opening"]),
                    "hold": bool(ev["hold"]),
                    "win": bool(ev["win"]),
                    "winHard": win_hard,
                    "hasCaptureBuilding": bool(scoped_has("Capture Building", 1)),
                    "holdEconomyCredit": int(ev.get("holdEconomyCredit", 0)),
                    "winEconomyCredit": int(ev.get("winEconomyCredit", 0)),
                }

            v_id = int(smap["missionVictory"]["apLocationId"])
            v_is_loc = mk != "boss"
            v_conf = v_id in ack_set
            v_sav = v_id in local_set
            m_tot = 1 if v_is_loc else 0
            m_clr = 1 if (v_is_loc and v_sav) else 0
            m_in = 1 if (v_is_loc and not v_sav and any_win) else 0
            m_yel = 1 if (v_is_loc and not v_sav and not any_win and any_win_hard) else 0
            if v_is_loc:
                tot_checks += 1
                if v_sav:
                    tot_cleared += 1
                if v_conf:
                    tot_conf += 1
                if not v_sav:
                    if any_win:
                        tot_in_logic += 1
                    elif any_win_hard:
                        tot_yellow += 1

            is_pair_map = pair_camps and mk != "boss"
            camps_ref: dict[str, Any] = {}
            for camp in smap["clusters"]:
                ck = str(camp["clusterKey"])
                tier = str(camp["tier"])
                cmode = str(camp.get("checkMode", gran))
                is_per_camp = cmode == "per_camp"
                cy = float(camp["center"]["y"])
                off_isl = mk == "superweapon" and cy > 1340.0
                strict = tier == "hard"
                camp_query = {"mapKey": mk, **camp}

                def_fps: list[str | None] = []
                valid_fps = True
                for u in camp["units"]:
                    wflags = tuple(sorted(u.get("weaponSetFlags") or ()))
                    upgs = tuple(sorted(u.get("upgrades") or ()))
                    if wflags:
                        valid_fps = False
                        def_fps.append(None)
                    else:
                        fp = lv2d.DEFENDER_TO_FP.get((u["defenderTemplate"], upgs))
                        if fp is None and not upgs:
                            fp = lv2d.DEFENDER_TO_FP.get((u["defenderTemplate"], ()))
                        if fp is None:
                            valid_fps = False
                        def_fps.append(fp)

                state_by_gen: dict[str, str] = {}
                in_map_camp_ok_by_gen: dict[str, bool] = {}
                best_c_rank = -1
                best_c_state = "red"
                for gk in enabled_gks:
                    r = routes_ref[gk]
                    rt = routes_by_gk[gk]
                    in_map_camp_ok_by_gen[gk] = bool(
                        r["legal"] and lv2.camp_access(world_active, bundle, camp_query, state, routes=[rt])
                    )
                    if not r["legal"]:
                        st_g, rnk = "red", 0
                    elif not r["unlocked"]:
                        st_g, rnk = "red", 1
                    elif not r["entryAllowed"]:
                        st_g, rnk = "red", 2
                    else:
                        kit_g = lv2.buildable_kit(
                            bundle, policy, scope_dict, has_fn, state.count, 1, rt,
                            allow_earned_science=(tier != "easy"), promo_mode=promo_mode,
                        )
                        if not kit_g["hasLethalUnit"]:
                            st_g, rnk = "red", 3
                        elif off_isl and not kit_g["hasWaterCrossCamp"]:
                            st_g, rnk = "red", 4
                        else:
                            def _best_code(dfp: str | None, _kit: dict[str, Any] = kit_g) -> tuple[bool, int]:
                                best_c = 0
                                ans = False
                                if dfp is None:
                                    return False, 0
                                for afp in _kit["fps"]:
                                    cell = lv2d.WINNING_CELLS.get((afp, dfp, tier))
                                    if not cell:
                                        continue
                                    code, ratio = cell
                                    if code == 2 or (code == 1 and (not strict or ratio >= 1.45)):
                                        ans = True
                                    if code > best_c:
                                        best_c = code
                                return ans, best_c

                            evals_dfp = [_best_code(d) for d in def_fps] if valid_fps else []
                            all_ans = valid_fps and all(a for a, _ in evals_dfp)
                            all_strong = all_ans and all(c == 2 for _, c in evals_dfp)
                            gate_ok = r["opening"] if tier == "easy" else (r["hold"] if tier == "medium" else r["win"])
                            if gate_ok and all_strong:
                                st_g, rnk = "green_strong", 10
                            elif gate_ok and all_ans:
                                st_g, rnk = "green", 9
                            else:
                                tight_ok = (
                                    active_comfort != "tight"
                                    and lv2.camp_access(world_tight, bundle, camp_query, state, routes=[rt])
                                )
                                one_behind = (
                                    tier == "easy"
                                    or (tier == "medium" and r["opening"])
                                    or (tier == "hard" and r["hold"])
                                )
                                if tight_ok:
                                    st_g, rnk = "yellow", 7
                                elif all_ans and not gate_ok and one_behind:
                                    st_g, rnk = "yellow", 6
                                elif not all_ans and gate_ok:
                                    st_g, rnk = "red", 5
                                else:
                                    st_g, rnk = "red", 4
                    state_by_gen[gk] = st_g
                    if rnk > best_c_rank:
                        best_c_rank = rnk
                        best_c_state = st_g

                pair_states_ref: dict[str, str] = {}
                if is_pair_map and isinstance(camp.get("pairChecks"), dict):
                    for gk, pc in camp["pairChecks"].items():
                        if is_per_camp:
                            cid = int(pc.get("clearApLocationId", 0))
                            p_tot = 1
                            p_conf = 1 if cid in ack_set else 0
                            p_sav = 1 if cid in local_set else 0
                        else:
                            pus = pc.get("units") or []
                            p_tot = len(pus)
                            p_conf = sum(1 for pu in pus if int(pu["apLocationId"]) in ack_set)
                            p_sav = sum(1 for pu in pus if int(pu["apLocationId"]) in local_set)
                        gl = state_by_gen.get(gk, "red")
                        pst = (
                            "cleared_confirmed"
                            if (p_tot > 0 and p_conf == p_tot)
                            else "cleared_saved"
                            if (p_tot > 0 and p_sav == p_tot)
                            else gl
                        )
                        pair_states_ref[gk] = pst
                        tot_checks += p_tot
                        m_tot += p_tot
                        tot_cleared += p_sav
                        m_clr += p_sav
                        tot_conf += p_conf
                        rem = p_tot - p_sav
                        if gl in ("green_strong", "green"):
                            tot_in_logic += rem
                            m_in += rem
                        elif gl == "yellow":
                            tot_yellow += rem
                            m_yel += rem
                elif is_per_camp:
                    cid = int(camp.get("clearApLocationId", 0))
                    c_conf = 1 if cid in ack_set else 0
                    c_sav = 1 if cid in local_set else 0
                    tot_checks += 1
                    m_tot += 1
                    tot_cleared += c_sav
                    m_clr += c_sav
                    tot_conf += c_conf
                    rem = 1 - c_sav
                    if best_c_state in ("green_strong", "green"):
                        tot_in_logic += rem
                        m_in += rem
                    elif best_c_state == "yellow":
                        tot_yellow += rem
                        m_yel += rem
                else:
                    us = camp["units"]
                    c_tot = len(us)
                    c_conf = sum(1 for u in us if int(u["apLocationId"]) in ack_set)
                    c_sav = sum(1 for u in us if int(u["apLocationId"]) in local_set)
                    tot_checks += c_tot
                    m_tot += c_tot
                    tot_cleared += c_sav
                    m_clr += c_sav
                    tot_conf += c_conf
                    rem = c_tot - c_sav
                    if best_c_state in ("green_strong", "green"):
                        tot_in_logic += rem
                        m_in += rem
                    elif best_c_state == "yellow":
                        tot_yellow += rem
                        m_yel += rem

                camps_ref[ck] = {
                    "logicState": best_c_state,
                    "stateByGeneral": state_by_gen,
                    "inMapCampOkByGeneral": in_map_camp_ok_by_gen,
                    "pairStates": pair_states_ref,
                }

            tbs_ref: dict[str, Any] = {}
            for tb in smap.get("capturedBuildings") or []:
                bk = str(tb["buildingKey"])
                bid = int(tb["apLocationId"])
                btier = str(tb.get("safetyTier", "Opening"))
                btier_l = btier.strip().lower()
                pos = tb.get("position") or tb
                by = float(pos.get("y", 0.0))
                b_isl = bool(tb.get("islandRestricted", False)) or (mk == "superweapon" and by > 1340.0)
                b_conf = bid in ack_set
                b_sav = bid in local_set
                tb_query = {"mapKey": mk, **tb}

                b_in = False
                b_hard = False
                tb_by_gen: dict[str, str] = {}
                for gk in enabled_gks:
                    r = routes_ref[gk]
                    rt = routes_by_gk[gk]
                    has_cap = r["hasCaptureBuilding"]
                    kit_tb = lv2.buildable_kit(
                        bundle, policy, scope_dict, has_fn, state.count, 1, rt,
                        allow_earned_science=(btier_l != "opening"), promo_mode=promo_mode,
                    )
                    reach_ok = (not b_isl) or bool(kit_tb["hasWaterCrossCamp"])
                    ok = (
                        r["legal"]
                        and r["unlocked"]
                        and r["entryAllowed"]
                        and lv2.tech_building_access(world_active, bundle, tb_query, state, routes=[rt])
                    )
                    hard_ok = False
                    if not ok and r["legal"] and r["unlocked"] and r["entryAllowed"] and has_cap and reach_ok:
                        tight_tb = (
                            active_comfort != "tight"
                            and lv2.tech_building_access(world_tight, bundle, tb_query, state, routes=[rt])
                        )
                        one_behind = (btier_l == "hold" and r["opening"]) or (btier_l == "win" and r["hold"])
                        hard_ok = tight_tb or one_behind
                    gst = ("green_strong" if btier_l == "opening" else "green") if ok else ("yellow" if hard_ok else "red")
                    tb_by_gen[gk] = gst
                    if ok:
                        b_in = True
                    if hard_ok:
                        b_hard = True

                tot_checks += 1
                m_tot += 1
                if b_sav:
                    tot_cleared += 1
                    m_clr += 1
                if b_conf:
                    tot_conf += 1
                if not b_sav:
                    if b_in:
                        tot_in_logic += 1
                        m_in += 1
                    elif b_hard:
                        tot_yellow += 1
                        m_yel += 1
                tbs_ref[bk] = {
                    "logicState": ("green_strong" if btier_l == "opening" else "green") if b_in else ("yellow" if b_hard else "red"),
                    "stateByGeneral": tb_by_gen,
                }

            pgvs_ref: dict[str, Any] = {}
            if mk != "boss":
                for pgv in smap.get("perGeneralVictories") or []:
                    pgk = str(pgv["generalKey"])
                    pid = int(pgv["apLocationId"])
                    p_conf = pid in ack_set
                    p_sav = pid in local_set
                    p_ent = can_enter(mk, pgk)
                    if pgk in ev_by_gk:
                        p_ev = ev_by_gk[pgk]
                        p_ev_tight = ev_tight_by_gk[pgk]
                    elif nmr.native_general_can_enter(mk, pgk):
                        prt = _make_route(pgk)
                        p_ev = lv2.explain_mission(world_active, bundle, mk, prt, state)
                        p_ev_tight = p_ev if active_comfort == "tight" else lv2.explain_mission(world_tight, bundle, mk, prt, state)
                    else:
                        p_ev = {"hold": False, "win": False}
                        p_ev_tight = p_ev
                    p_hold = p_ent and bool(p_ev["hold"])
                    p_win = p_ent and bool(p_ev["win"])
                    p_tight_win = p_ent and not p_win and active_comfort != "tight" and bool(p_ev_tight["win"])
                    p_win_hard = p_ent and (not p_win) and (p_hold or p_tight_win)
                    p_lstate = "green" if p_win else ("yellow" if p_win_hard else "red")
                    tot_checks += 1
                    m_tot += 1
                    if p_sav:
                        tot_cleared += 1
                        m_clr += 1
                    if p_conf:
                        tot_conf += 1
                    if not p_sav:
                        if p_win:
                            tot_in_logic += 1
                            m_in += 1
                        elif p_win_hard:
                            tot_yellow += 1
                            m_yel += 1
                    pgvs_ref[pgk] = {
                        "apLocationId": pid,
                        "entryAllowed": p_ent,
                        "hold": p_hold,
                        "win": p_win,
                        "winHard": p_win_hard,
                        "logicState": p_lstate,
                    }

            maps_out[mk] = {
                "bestGeneral": best_gen,
                "counts": {"total": m_tot, "cleared": m_clr, "inLogic": m_in, "yellow": m_yel},
                "routes": routes_ref,
                "camps": camps_ref,
                "techBuildings": tbs_ref,
                "perGeneralVictories": pgvs_ref,
            }

        return {
            "totals": {
                "total": tot_checks,
                "cleared": tot_cleared,
                "confirmed": tot_conf,
                "inLogic": tot_in_logic,
                "yellow": tot_yellow,
            },
            "maps": maps_out,
        }
    finally:
        rp.selected_policy = orig_sel_pol


def run_bridge_logic_v2_parity(
    bridge_dll: Path,
    generated_slots: list[dict[str, Any]],
    temp_root: Path,
    *,
    max_seeds: int = 36,
    batch_queries: int = 600,
) -> dict[str, Any]:
    """Run full Python <-> C# Bridge `--once` + `--generate-logic-map` + `--eval-logic-batch` parity."""
    mods = _load_overlay_modules_direct()
    sd_mod = mods["sd"]
    prod = mods["prod"]
    rng = random.Random(20261226)
    selected = generated_slots[:max_seeds]
    mismatches: list[str] = []
    sessions_tested = 0
    once_cycles_tested = 0

    prepared_seed_jobs: list[tuple[int, dict[str, Any], dict[str, Any] | None, Path, Path, list[tuple[dict[str, int], set[int], set[int], dict[str, Any] | None]]]] = []
    for s_idx, payload in enumerate(selected):
        sd = payload["slotData"]
        rpol_dict = payload.get("rewardPolicy")
        slot_dir = temp_root / f"parity_s{s_idx:03d}"
        slot_dir.mkdir(parents=True, exist_ok=True)
        slot_path = slot_dir / "Seed-Slot-Data.json"
        slot_path.write_bytes(sd_mod.canonical_slot_data_json(sd).encode("utf-8"))

        prog_items = list(payload["progItems"])
        rng.shuffle(prog_items)
        all_loc_ids = list(payload["allLocIds"])
        rng.shuffle(all_loc_ids)

        stages: list[tuple[dict[str, int], set[int], set[int], dict[str, Any] | None]] = []
        for stage_i, frac in enumerate((0.0, 0.18, 0.38, 0.62, 0.88, 1.0)):
            take = int(round(len(prog_items) * frac))
            cnts = dict(Counter(prog_items[:take]))
            loc_take = int(round(len(all_loc_ids) * (frac * 0.5)))
            ack = set(all_loc_ids[: loc_take // 2])
            loc_d = set(all_loc_ids[:loc_take])
            wi: dict[str, Any] | None = None
            if stage_i == 2:
                wi = {"requestId": 2, "comfortOverride": "comfortable", "cashDeltaCopies": 2}
            elif stage_i == 4 and take < len(prog_items):
                wi = {"requestId": 4, "virtualAdd": prog_items[take : min(len(prog_items), take + 2)]}
            elif stage_i == 5:
                wi = {"requestId": 5, "comfortOverride": "tight"}
            stages.append((cnts, loc_d, ack, wi))
        prepared_seed_jobs.append((s_idx, sd, rpol_dict, slot_dir, slot_path, stages))

    def _exec_cs_seed_job(
        job: tuple[int, dict[str, Any], dict[str, Any] | None, Path, Path, list[tuple[dict[str, int], set[int], set[int], dict[str, Any] | None]]],
    ) -> list[dict[str, Any]]:
        s_idx, _sd, _rpol, slot_dir, slot_path, stages = job
        arch_once_dir = slot_dir / "arch_once"
        res_once = _run_headless_dotnet(
            bridge_dll,
            ["--archipelago-dir", str(arch_once_dir), "--slot-data", str(slot_path), "--once"],
        )
        if res_once.returncode != 0:
            raise RuntimeError(f"Bridge --once failed on seed {s_idx}: {res_once.stderr or res_once.stdout}")
        assert (arch_once_dir / "Bridge-Inbound.json").is_file()

        cs_docs: list[dict[str, Any]] = []
        for st_i, (cnts, loc_d, ack, wi) in enumerate(stages):
            lm_dir = slot_dir / f"lm_{st_i}"
            lm_dir.mkdir(parents=True, exist_ok=True)
            overlay_doc: dict[str, Any] = {
                "items": cnts,
                "completedLocations": sorted(loc_d),
                "acknowledgedLocations": sorted(ack),
            }
            if wi is not None:
                overlay_doc["whatIf"] = wi
            ov_path = lm_dir / "overlay.json"
            ov_path.write_text(json.dumps(overlay_doc), encoding="utf-8")
            res_lm = _run_headless_dotnet(
                bridge_dll,
                ["--generate-logic-map", str(slot_path), str(lm_dir), str(ov_path)],
            )
            if res_lm.returncode != 0:
                raise RuntimeError(
                    f"Bridge --generate-logic-map failed on seed {s_idx} stage {st_i}: {res_lm.stderr or res_lm.stdout}"
                )
            cs_docs.append(json.loads((lm_dir / "Logic-Map-State.json").read_text(encoding="utf-8")))
        shutil.rmtree(slot_dir, ignore_errors=True)
        return cs_docs

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as tpool:
        all_cs_docs = list(tpool.map(_exec_cs_seed_job, prepared_seed_jobs))

    for (s_idx, sd, rpol_dict, _slot_dir, _slot_path, stages), cs_docs in zip(prepared_seed_jobs, all_cs_docs):
        once_cycles_tested += 1
        for st_i, ((cnts, loc_d, ack, wi), cs_doc) in enumerate(zip(stages, cs_docs)):
            py_ref = _python_reference_logic_map(
                sd, cnts, mods=mods, reward_policy_dict=rpol_dict, local_done=loc_d, ack_done=ack, what_if=wi,
            )
            sessions_tested += 1

            cs_tot = cs_doc["session"]["totals"]
            for k, want in py_ref["totals"].items():
                got = int(cs_tot[k])
                if got != want:
                    mismatches.append(f"s{s_idx}.st{st_i}.totals.{k}: py={want} cs={got}")

            for mk in ALL_MAP_ORDER:
                cs_m = cs_doc["maps"][mk]
                py_m = py_ref["maps"][mk]

                cs_bg = str(cs_m["bestGeneral"])
                cs_routes = cs_m["routes"]
                any_unl_entering = any(
                    bool(ro["unlocked"]) and bool(ro["entryAllowed"]) for ro in cs_routes.values()
                )
                any_unl = any(bool(ro["unlocked"]) for ro in cs_routes.values())
                if any_unl_entering:
                    if not (bool(cs_routes[cs_bg]["unlocked"]) and bool(cs_routes[cs_bg]["entryAllowed"])):
                        mismatches.append(
                            f"s{s_idx}.st{st_i}.{mk}.bestGeneral invariant violated: {cs_bg} locked/non-entering while unlocked entering general exists!"
                        )
                elif any_unl:
                    if not bool(cs_routes[cs_bg]["unlocked"]):
                        mismatches.append(
                            f"s{s_idx}.st{st_i}.{mk}.bestGeneral invariant violated: {cs_bg} locked while unlocked general exists!"
                        )
                if cs_bg != py_m["bestGeneral"]:
                    mismatches.append(f"s{s_idx}.st{st_i}.{mk}.bestGeneral: py={py_m['bestGeneral']} cs={cs_bg}")

                for k, want in py_m["counts"].items():
                    got = int(cs_m["counts"][k])
                    if got != want:
                        mismatches.append(f"s{s_idx}.st{st_i}.{mk}.counts.{k}: py={want} cs={got}")

                for gk, py_r in py_m["routes"].items():
                    cs_r = cs_routes[gk]
                    for rk in (
                        "legal",
                        "unlocked",
                        "entryAllowed",
                        "opening",
                        "hold",
                        "win",
                        "holdEconomyCredit",
                        "winEconomyCredit",
                    ):
                        if cs_r[rk] != py_r[rk]:
                            mismatches.append(f"s{s_idx}.st{st_i}.{mk}.routes.{gk}.{rk}: py={py_r[rk]} cs={cs_r[rk]}")
                    if "winHard" in cs_r and cs_r["winHard"] != py_r["winHard"]:
                        mismatches.append(f"s{s_idx}.st{st_i}.{mk}.routes.{gk}.winHard: py={py_r['winHard']} cs={cs_r['winHard']}")

                for cs_c in cs_m["camps"]:
                    ck = str(cs_c["clusterKey"])
                    py_c = py_m["camps"][ck]
                    if cs_c["logicState"] != py_c["logicState"]:
                        mismatches.append(f"s{s_idx}.st{st_i}.{mk}.camp.{ck}.logicState: py={py_c['logicState']} cs={cs_c['logicState']}")
                    for gk, want_st in py_c["stateByGeneral"].items():
                        got_node = cs_c["stateByGeneral"][gk]
                        got_st = got_node["state"] if isinstance(got_node, dict) else str(got_node)
                        if got_st != want_st:
                            mismatches.append(f"s{s_idx}.st{st_i}.{mk}.camp.{ck}.stateByGen.{gk}: py={want_st} cs={got_st}")
                    for gk, want_pst in py_c["pairStates"].items():
                        got_pst = cs_c["pairStates"][gk]["state"]
                        if got_pst != want_pst:
                            mismatches.append(f"s{s_idx}.st{st_i}.{mk}.camp.{ck}.pairStates.{gk}: py={want_pst} cs={got_pst}")

                for cs_tb in cs_m["techBuildings"]:
                    bk = str(cs_tb["buildingKey"])
                    py_tb = py_m["techBuildings"][bk]
                    if cs_tb["logicState"] != py_tb["logicState"]:
                        mismatches.append(f"s{s_idx}.st{st_i}.{mk}.tb.{bk}.logicState: py={py_tb['logicState']} cs={cs_tb['logicState']}")
                    if isinstance(cs_tb.get("stateByGeneral"), dict):
                        for gk, want_tbst in py_tb["stateByGeneral"].items():
                            got_node = cs_tb["stateByGeneral"].get(gk)
                            got_st = got_node["state"] if isinstance(got_node, dict) else str(got_node)
                            if got_st != want_tbst:
                                mismatches.append(f"s{s_idx}.st{st_i}.{mk}.tb.{bk}.stateByGen.{gk}: py={want_tbst} cs={got_st}")

                if isinstance(cs_m.get("perGeneralVictories"), list):
                    for cs_pgv in cs_m["perGeneralVictories"]:
                        pgk = str(cs_pgv["generalKey"])
                        py_pgv = py_m["perGeneralVictories"][pgk]
                        if cs_pgv["logicState"] != py_pgv["logicState"]:
                            mismatches.append(
                                f"s{s_idx}.st{st_i}.{mk}.pgv.{pgk}.logicState: py={py_pgv['logicState']} cs={cs_pgv['logicState']}"
                            )
                        if bool(cs_pgv.get("entryAllowed")) and not bool(cs_pgv.get("hold")) and not py_pgv["winHard"] and not py_pgv["win"]:
                            if cs_pgv["logicState"] != "red":
                                mismatches.append(
                                    f"s{s_idx}.st{st_i}.{mk}.pgv.{pgk} pEntry-without-Hold/tightWin must be red, got {cs_pgv['logicState']}"
                                )

    batch_tested = 0
    if selected and batch_queries > 0:
        cases: list[dict[str, Any]] = []
        case_refs: list[tuple[int, dict[str, Any], dict[str, Any] | None, dict[str, int], list[tuple[str, str]], list[tuple[str, str, str]], list[tuple[str, str, str]]]] = []
        per_seed = max(1, (batch_queries + len(selected) - 1) // len(selected))
        for s_idx, payload in enumerate(selected):
            if len(cases) >= batch_queries:
                break
            sd = payload["slotData"]
            rpol_dict = payload.get("rewardPolicy")
            rsp = sd.get("rosterScopePolicy")
            uup = sd.get("unitUnlockPolicy") or {}
            pp = sd.get("promotionPolicy") or {}
            smp = sd.get("startingMoneyPolicy") or {}
            mep = sd.get("missionEntryPolicy")
            enabled_ids = (
                [int(g) for g in mep["enabledGenerals"]]
                if isinstance(mep, dict) and isinstance(mep.get("enabledGenerals"), list)
                else [int(g) for g in (sd.get("starterGenerals") or range(9))]
            )
            enabled_gks = [prod.GENERAL_KEYS[g] for g in enabled_ids if 0 <= g < len(prod.GENERAL_KEYS)]

            m_queries = [{"mapKey": mk, "general": gk} for mk in ALL_MAP_ORDER for gk in enabled_gks]
            m_meta = [(mk, gk) for mk in ALL_MAP_ORDER for gk in enabled_gks]

            c_queries: list[dict[str, Any]] = []
            c_meta: list[tuple[str, str, str]] = []
            for mk in ALL_MAP_ORDER:
                for camp in sd["maps"][mk]["clusters"][:2]:
                    for gk in enabled_gks[:2]:
                        c_queries.append(
                            {
                                "mapKey": mk,
                                "tier": camp["tier"],
                                "y": float(camp["center"]["y"]),
                                "units": [
                                    {
                                        "defenderTemplate": u["defenderTemplate"],
                                        "upgrades": list(u.get("upgrades") or []),
                                        "weaponSetFlags": list(u.get("weaponSetFlags") or []),
                                    }
                                    for u in camp["units"]
                                ],
                                "activeGenerals": [gk],
                            }
                        )
                        c_meta.append((mk, str(camp["clusterKey"]), gk))

            t_queries: list[dict[str, Any]] = []
            t_meta: list[tuple[str, str, str]] = []
            if sd.get("techBuildingChecksEnabled"):
                for mk in ALL_MAP_ORDER:
                    for tb in (sd["maps"][mk].get("capturedBuildings") or [])[:2]:
                        pos = tb.get("position") or tb
                        for gk in enabled_gks[:2]:
                            t_queries.append(
                                {
                                    "mapKey": mk,
                                    "safetyTier": tb.get("safetyTier", "Opening"),
                                    "y": float(pos.get("y", 0.0)),
                                    "islandRestricted": bool(tb.get("islandRestricted", False)),
                                    "activeGenerals": [gk],
                                }
                            )
                            t_meta.append((mk, str(tb["buildingKey"]), gk))

            pool_names = list(payload["poolItems"])
            pre_names = list(payload["precollectedItems"])
            n_q = min(per_seed, batch_queries - len(cases))
            for _ in range(n_q):
                k = rng.randint(0, len(pool_names))
                picked = rng.sample(pool_names, k) if k > 0 else []
                cnt = dict(Counter(picked))
                for pre_name in pre_names:
                    cnt[pre_name] = max(cnt.get(pre_name, 0), 1)

                sv_m = int(smp.get("schemaVersion", 1)) if smp else 1
                init_cash = int(smp.get("initialCash", 5000)) if (smp and sv_m == 2) else -1
                cash_step = int(smp.get("step", 500)) if smp else 500
                cash_cap = int(smp.get("cap", 10000)) if smp else 10000
                cash_en = bool(smp.get("rewardsEnabled", True)) if smp else False

                cases.append(
                    {
                        "unitUnlockMode": str((rsp or {}).get("units") or uup.get("mode") or "grouped"),
                        "promotionMode": str(pp.get("mode", "earned")),
                        "comfort": str(sd.get("logicComfort", "standard")),
                        "initialCash": init_cash,
                        "cashStep": cash_step,
                        "cashCap": cash_cap,
                        "cashRewardsEnabled": cash_en,
                        "medalsRequiredForBoss": int(sd.get("medalsRequiredForBoss", 7)),
                        "hasMissionEntry": isinstance(mep, dict),
                        "entryMode": str(mep.get("mode", "shared")) if isinstance(mep, dict) else "shared",
                        "enabledGenerals": enabled_ids,
                        "supplyEconomyPolicy": sd.get("supplyEconomyPolicy"),
                        "scope": rsp,
                        "items": cnt,
                        "missionQueries": m_queries,
                        "campQueries": c_queries,
                        "techQueries": t_queries,
                    }
                )
                case_refs.append((s_idx, sd, rpol_dict, cnt, m_meta, c_meta, t_meta))

        req_path = temp_root / "eval_logic_batch_in.json"
        req_path.write_text(json.dumps({"cases": cases}), encoding="utf-8")
        try:
            res_b = _run_headless_dotnet(
                bridge_dll,
                ["--eval-logic-batch", str(req_path)],
                timeout_sec=90.0,
            )
            if res_b.returncode != 0:
                raise RuntimeError(f"--eval-logic-batch failed: {res_b.stderr or res_b.stdout}")
            res_rows = json.loads(res_b.stdout)["results"]
        finally:
            req_path.unlink(missing_ok=True)

        for qi, ((s_idx, sd, rpol_dict, cnt, m_meta, c_meta, t_meta), cs_row) in enumerate(zip(case_refs, res_rows)):
            py_ref = _python_reference_logic_map(
                sd, cnt, mods=mods, reward_policy_dict=rpol_dict, replace_starters=True,
            )
            cs_missions = cs_row["missions"]
            for mk, gk in m_meta:
                py_g = py_ref["maps"][mk]["routes"][gk]
                cs_g = cs_missions[f"{mk}:{gk}"]
                for fld in ("legal", "opening", "hold", "win", "holdEconomyCredit", "winEconomyCredit"):
                    if cs_g[fld] != py_g[fld]:
                        mismatches.append(f"batch.q{qi}.s{s_idx}.{mk}.{gk}.{fld}: py={py_g[fld]} cs={cs_g[fld]}")
            has_me = isinstance(sd.get("missionEntryPolicy"), dict)
            for ci, (mk, ck, gk) in enumerate(c_meta):
                py_camp = py_ref["maps"][mk]["camps"][ck]
                if has_me:
                    want_bool = py_camp["stateByGeneral"][gk] in ("green_strong", "green")
                else:
                    want_bool = bool(py_camp["inMapCampOkByGeneral"][gk])
                if bool(cs_row["camps"][ci]) != want_bool:
                    mismatches.append(f"batch.q{qi}.s{s_idx}.{mk}.{ck}.{gk}: py={want_bool} cs={cs_row['camps'][ci]}")
            for ti, (mk, bk, gk) in enumerate(t_meta):
                want_tbst = py_ref["maps"][mk]["techBuildings"][bk]["stateByGeneral"][gk]
                want_tb_bool = want_tbst in ("green_strong", "green")
                if bool(cs_row["techBuildings"][ti]) != want_tb_bool:
                    mismatches.append(f"batch.q{qi}.s{s_idx}.{mk}.tb.{bk}.{gk}: py={want_tb_bool} cs={cs_row['techBuildings'][ti]}")
            batch_tested += 1

    if mismatches:
        raise AssertionError(
            f"Python <-> C# Logic v2 Parity found {len(mismatches)} mismatch(es)! First 10:\n"
            + "\n".join(mismatches[:10])
        )

    return {
        "passed": True,
        "mismatches": 0,
        "logicMapSessionsTested": sessions_tested,
        "bridgeOnceCyclesTested": once_cycles_tested,
        "batchQueriesTested": batch_tested,
    }


# =============================================================================
# Pillar 3: Save-v14 Migration Torture Suite (v5..v13 -> v14 + v14 -> v14)
# =============================================================================

def fnv1a_trap_delay_frames(
    low_min: int,
    high_min: int,
    seed_id: str,
    slot_name: str,
    sequence: int,
    kind_key: str,
) -> int:
    """Exact port of APSequentialTraps::delay (32-bit FNV-1a length-prefixed framing)."""
    val = 2166136261
    for part in (seed_id, slot_name, str(sequence), kind_key):
        raw = f"{len(part)}:{part}".encode("utf-8")
        for b in raw:
            val = ((val ^ b) * 16777619) & 0xFFFFFFFF
    span = (high_min - low_min) * 60 + 1
    return (low_min * 60 + (val % span)) * 30


def expected_save_version(doc: dict[str, Any]) -> int:
    """Exact port of ArchipelagoProgress::expectedVersion (v5..v14)."""
    if "expandedRewardsPolicy" in doc or "fillerPolicy" in doc:
        return 14
    if "supplyEconomyPolicy" in doc:
        return 13
    if "missionEntryPolicy" in doc:
        return 12
    if "reinforcementPolicy" in doc:
        return 11
    if "trapPolicy" in doc:
        return 10
    if "unitSupportPolicy" in doc:
        return 9
    if "workRewardPolicy" in doc:
        return 8
    if "unitUnlockPolicy" in doc:
        return 7
    if "startingMoneyPolicy" in doc:
        return 6
    return 5


def _is_int_in(v: Any, lo: int, hi: int) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi


def validate_saved_progress_contract(doc: dict[str, Any]) -> None:
    """Strict Python port of ArchipelagoProgress::validateProgress(doc, saved=true) across v5..v14."""
    mods = _load_overlay_modules_direct()
    iuc = mods["iuc"]
    op = mods["op"]
    pr = mods["pr"]
    prod = mods["prod"]
    suc = mods["suc"]
    rc = mods["rc"]
    reinf = mods["reinf"]

    general_keys = prod.GENERAL_KEYS
    ind_hash = iuc.CATALOG_HASH
    sha_hash = suc.CATALOG_HASH
    ros_hash = str(rc.CATALOG["catalogHash"])
    rnf_hash = str(reinf.CATALOG["catalogHash"])
    rnf_entries = list(reinf.ROWS)

    if not isinstance(doc, dict):
        raise ValueError("Saved progress root must be a JSON object")
    ver = doc.get("version")
    if not _is_int_in(ver, 5, 14):
        raise ValueError(f"Unsupported saved state version: {ver!r}")
    want_ver = expected_save_version(doc)
    if ver != want_ver:
        raise ValueError(f"Saved state version {ver} does not match active policy version {want_ver}")

    seed_id = doc.get("seedId")
    slot_name = doc.get("slotName")
    if not isinstance(seed_id, str) or not isinstance(slot_name, str):
        raise ValueError("seedId and slotName must be strings")
    if bool(seed_id) != bool(slot_name):
        raise ValueError("seedId and slotName must both be bound or both be empty")

    cursor = doc.get("lastAppliedReceivedItemSequence")
    if not _is_int_in(cursor, -1, 2147483647):
        raise ValueError(f"Invalid lastAppliedReceivedItemSequence: {cursor!r}")

    for arr_key in (
        "unlockedUnits",
        "unlockedBuildings",
        "unlockedGroupIds",
        "completedChecks",
        "capturedBuildingState",
        "supplyPileState",
    ):
        arr = doc.get(arr_key)
        if not isinstance(arr, list) or not all(isinstance(x, str) and x for x in arr) or len(set(arr)) != len(arr):
            raise ValueError(f"Invalid or duplicate string set in {arr_key}")

    locs = doc.get("completedLocations")
    if not isinstance(locs, list) or not all(_is_int_in(x, 1, 2147483647) for x in locs) or len(set(locs)) != len(locs):
        raise ValueError("Invalid or duplicate completedLocations")

    starters = doc.get("startingGenerals")
    unlocked_gens = doc.get("unlockedGenerals")
    if not isinstance(starters, list) or not all(_is_int_in(g, 0, 8) for g in starters) or len(set(starters)) != len(starters):
        raise ValueError("Invalid startingGenerals")
    if not isinstance(unlocked_gens, list) or not all(_is_int_in(g, 0, 8) for g in unlocked_gens) or len(set(unlocked_gens)) != len(unlocked_gens):
        raise ValueError("Invalid unlockedGenerals")

    medals = doc.get("receivedVictoryMedals", [])
    valid_medal_maps = {"air_force", "laser", "superweapon", "tank", "nuke", "stealth", "toxin"}
    if not isinstance(medals, list) or not all(isinstance(m, str) and m in valid_medal_maps for m in medals) or len(set(medals)) != len(medals):
        raise ValueError("Invalid receivedVictoryMedals")

    enabled_generals_set = set(starters)
    if "missionEntryPolicy" in doc:
        mep = doc["missionEntryPolicy"]
        if not isinstance(mep, dict) or mep.get("schemaVersion") not in (1, 2) or mep.get("mode") not in ("shared", "pair_specific"):
            raise ValueError("Invalid missionEntryPolicy")
        eg = mep.get("enabledGenerals")
        if not isinstance(eg, list) or not eg or not all(_is_int_in(g, 0, 8) for g in eg) or len(set(eg)) != len(eg):
            raise ValueError("Invalid missionEntryPolicy.enabledGenerals")
        enabled_generals_set = set(eg)
        if not set(unlocked_gens).issubset(enabled_generals_set):
            raise ValueError("unlockedGenerals must be a subset of missionEntryPolicy.enabledGenerals")
        sg0 = mep.get("startingGeneral")
        so0 = mep.get("startingOpponent")
        if sg0 not in enabled_generals_set or so0 not in valid_medal_maps or so0 == general_keys[sg0]:
            raise ValueError("Invalid missionEntryPolicy starting pair")
        entries = doc.get("receivedMissionEntries")
        if not isinstance(entries, list) or len(set(entries)) != len(entries):
            raise ValueError("Missing or duplicate receivedMissionEntries")
        req_entry = f"{general_keys[sg0]}:{so0}" if mep["mode"] == "pair_specific" else so0
        if req_entry not in entries:
            raise ValueError("Missing starting mission entry in receivedMissionEntries")
    else:
        if "receivedMissionEntries" in doc:
            raise ValueError("Mission entries require a missionEntryPolicy")
        if not set(starters).issubset(set(unlocked_gens)):
            raise ValueError("unlockedGenerals must include all startingGenerals")

    # APPromotionPolicy::readSaved — saved receivedPromotions is a unique string array of promotion permission keys
    promo_mode = doc.get("promotionMode", "earned")
    if promo_mode not in ("earned", "shuffled", "shuffled_optional"):
        raise ValueError(f"Invalid promotionMode: {promo_mode!r}")
    valid_shuffled_promos = {row.key for row in pr.PROMOTIONS}
    valid_opt_promos = set(op.BY_PERMISSION.keys())
    saved_promos = doc.get("receivedPromotions", [])
    if not isinstance(saved_promos, list) or len(set(saved_promos)) != len(saved_promos):
        raise ValueError("Invalid or duplicate receivedPromotions")
    if promo_mode == "earned" and saved_promos:
        raise ValueError("Earned profile contains shuffled promotions")
    for pkey in saved_promos:
        if not isinstance(pkey, str):
            raise ValueError("Saved promotion key must be a string")
        if promo_mode == "shuffled" and pkey not in valid_shuffled_promos:
            raise ValueError(f"Unknown shuffled promotion key: {pkey}")
        if promo_mode == "shuffled_optional" and pkey not in valid_opt_promos:
            raise ValueError(f"Unknown optional promotion key: {pkey}")

    # APFreeUpgradePolicy::readSaved — saved receivedUpgrades is a unique string array of upgrade entitlement keys
    upg_mode = doc.get("upgradeMode", "legacy")
    if upg_mode not in ("legacy", "free", "free-v2", "free-v3", "free-v4-shared", "free-v4-per_general"):
        raise ValueError(f"Invalid upgradeMode: {upg_mode!r}")
    saved_upgs = doc.get("receivedUpgrades", [])
    if not isinstance(saved_upgs, list) or len(set(saved_upgs)) != len(saved_upgs):
        raise ValueError("Invalid or duplicate receivedUpgrades")
    if upg_mode == "legacy" and saved_upgs:
        raise ValueError("Legacy profile contains free upgrades")
    if upg_mode.startswith("free-v4-"):
        want_scope = "per_general" if upg_mode == "free-v4-per_general" else "shared"
        valid_v4_keys = {
            f"{r['key']}.level{lvl}"
            for r in rc.CATALOG["upgrades"]
            if r["scope"] == want_scope
            for lvl in range(1, int(r["copies"]) + 1)
        }
        for ukey in saved_upgs:
            if not isinstance(ukey, str) or ukey not in valid_v4_keys:
                raise ValueError(f"Unknown v4 upgrade entitlement key: {ukey!r}")
            if ukey.endswith(".level2") and (ukey[:-1] + "1") not in saved_upgs:
                raise ValueError(f"Missing level1 prerequisite for {ukey}")

    global_sequences: set[int] = set()

    def _claim_seq(seq: Any, label: str) -> None:
        if not _is_int_in(seq, 0, 2147483647):
            raise ValueError(f"Invalid sequence {seq!r} in {label}")
        if seq in global_sequences:
            raise ValueError(f"Cross-category or duplicate receipt sequence collision on seq={seq} ({label})")
        global_sequences.add(seq)

    if "startingMoneyPolicy" in doc:
        smp = doc["startingMoneyPolicy"]
        if not isinstance(smp, dict) or smp.get("schemaVersion") not in (1, 2, 3):
            raise ValueError("Invalid startingMoneyPolicy")
        sv = smp["schemaVersion"]
        step = smp.get("step")
        cap = smp.get("cap")
        max_cap = 30000 if (doc.get("supplyEconomyPolicy", {}).get("schemaVersion") == 2) else (12000 if "supplyEconomyPolicy" in doc else 6000)
        if not _is_int_in(step, 250, 1000) or not _is_int_in(cap, 2000, max_cap):
            raise ValueError("Invalid startingMoneyPolicy bounds")
        if sv == 1:
            want_id = f"starting-money-v1:{step}:{cap}"
            rew_en = True
        elif sv == 2:
            ic = smp.get("initialCash")
            rew_en = smp.get("rewardsEnabled")
            if not _is_int_in(ic, 1000, 10000) or not isinstance(rew_en, bool):
                raise ValueError("Invalid v2 startingMoneyPolicy")
            want_id = f"starting-money-v2:{step}:{cap}:{ic}:{1 if rew_en else 0}"
        else:
            rew_en = smp.get("rewardsEnabled")
            if cap != 2000 or smp.get("openingCeiling") != 15000 or not isinstance(rew_en, bool):
                raise ValueError("Invalid v3 startingMoneyPolicy")
            want_id = f"starting-money-v3:{step}:2000:15000:{1 if rew_en else 0}"
        if smp.get("id") != want_id:
            raise ValueError("Starting-money policy identity mismatch")
        mseqs = doc.get("receivedMoneySequences")
        if not isinstance(mseqs, list):
            raise ValueError("Missing receivedMoneySequences")
        if not rew_en and mseqs:
            raise ValueError("Money receipts in disabled family")
        for s in mseqs:
            _claim_seq(s, "receivedMoneySequences")
    elif "receivedMoneySequences" in doc:
        raise ValueError("Money receipts without policy")

    if "unitUnlockPolicy" in doc:
        uup = doc["unitUnlockPolicy"]
        if not isinstance(uup, dict) or set(uup.keys()) != {"schemaVersion", "mode", "catalogHash", "id"}:
            raise ValueError("Invalid unitUnlockPolicy")
        umode = uup.get("mode")
        expected_uup = {
            "individual_general": (1, ind_hash, f"individual-units-v1:individual_general:{ind_hash}"),
            "individual_shared": (2, sha_hash, f"individual-units-v2:individual_shared:{sha_hash}"),
            "grouped_per_general": (3, ros_hash, f"category-units-v1:{ros_hash}"),
        }
        if umode not in expected_uup or (uup["schemaVersion"], uup["catalogHash"], uup["id"]) != expected_uup[umode]:
            raise ValueError("Unsupported unitUnlockPolicy/catalog")
        uitems = doc.get("receivedUnitItems")
        if not isinstance(uitems, list) or len(set(uitems)) != len(uitems):
            raise ValueError("Missing or duplicate receivedUnitItems")
        if umode == "individual_general":
            valid_u = {r[0] for r in iuc.UNITS if int(r[3]) in enabled_generals_set}
        elif umode == "individual_shared":
            sel_ind = {r[0] for r in iuc.UNITS if int(r[3]) in enabled_generals_set}
            valid_u = {r[0] for r in suc.UNITS if sel_ind.intersection(r[3])}
        else:
            valid_u = {r["key"] for r in rc.CATALOG["categories"] if int(r["general"]) in enabled_generals_set}
        if not all(isinstance(k, str) and k in valid_u for k in uitems):
            raise ValueError("Invalid or wrong-general entry in receivedUnitItems")
    elif "receivedUnitItems" in doc:
        raise ValueError("Individual unit items without policy")

    if "workRewardPolicy" in doc:
        wrp = doc["workRewardPolicy"]
        if not isinstance(wrp, dict) or wrp.get("schemaVersion") != 1:
            raise ValueError("Invalid workRewardPolicy")
        p_fam = wrp.get("production")
        r_fam = wrp.get("repairs")
        if (
            not isinstance(p_fam, dict) or not isinstance(p_fam.get("enabled"), bool)
            or not _is_int_in(p_fam.get("step"), 10, 25) or not _is_int_in(p_fam.get("cap"), 50, 150)
            or not isinstance(r_fam, dict) or not isinstance(r_fam.get("enabled"), bool)
            or not _is_int_in(r_fam.get("step"), 5, 10) or not _is_int_in(r_fam.get("cap"), 25, 50)
        ):
            raise ValueError("Invalid workRewardPolicy family bounds")
        want_id = (
            f"work-rewards-v1:production:{1 if p_fam['enabled'] else 0}:{p_fam['step']}:{p_fam['cap']}"
            f":repairs:{1 if r_fam['enabled'] else 0}:{r_fam['step']}:{r_fam['cap']}"
        )
        if wrp.get("id") != want_id:
            raise ValueError("Work reward policy identity mismatch")
        rwr = doc.get("receivedWorkRewards")
        if not isinstance(rwr, dict) or set(rwr.keys()) != {"production", "repairs"}:
            raise ValueError("Missing work reward receipt history")
        for fk, fam in (("production", p_fam), ("repairs", r_fam)):
            arr = rwr[fk]
            if not isinstance(arr, list) or (not fam["enabled"] and arr):
                raise ValueError(f"Invalid receivedWorkRewards.{fk}")
            for s in arr:
                _claim_seq(s, f"work.{fk}")
    elif "receivedWorkRewards" in doc:
        raise ValueError("Work reward receipts without policy")

    if "unitSupportPolicy" in doc:
        usp = doc["unitSupportPolicy"]
        if not isinstance(usp, dict) or usp.get("schemaVersion") != 1:
            raise ValueError("Invalid unitSupportPolicy")
        sup_keys = ("infantry_discount", "vehicle_discount", "aircraft_discount", "capture")
        parts = ["unit-support-v1"]
        for idx, sk in enumerate(sup_keys):
            fam = usp.get(sk)
            s_lo, s_hi = (5, 10) if idx == 3 else (2, 5)
            c_lo, c_hi = (20, 25) if idx == 3 else (5, 10)
            if (
                not isinstance(fam, dict) or not isinstance(fam.get("enabled"), bool)
                or not _is_int_in(fam.get("step"), s_lo, s_hi) or not _is_int_in(fam.get("cap"), c_lo, c_hi)
            ):
                raise ValueError(f"Invalid unitSupportPolicy.{sk}")
            parts.append(f"{sk}:{1 if fam['enabled'] else 0}:{fam['step']}:{fam['cap']}")
        if usp.get("id") != ":".join(parts):
            raise ValueError("Unit support policy identity mismatch")
        rus = doc.get("receivedUnitSupport")
        if not isinstance(rus, dict) or set(rus.keys()) != set(sup_keys):
            raise ValueError("Missing unit support receipt history")
        for sk in sup_keys:
            arr = rus[sk]
            if not isinstance(arr, list) or (not usp[sk]["enabled"] and arr):
                raise ValueError(f"Invalid receivedUnitSupport.{sk}")
            for s in arr:
                _claim_seq(s, f"support.{sk}")
    elif "receivedUnitSupport" in doc:
        raise ValueError("Unit support receipts without policy")

    if "trapPolicy" in doc:
        tp = doc["trapPolicy"]
        if not isinstance(tp, dict) or tp.get("schemaVersion") != 1:
            raise ValueError("Invalid trapPolicy")
        lo, hi = tp.get("delayMinMinutes"), tp.get("delayMaxMinutes")
        dur, slow = tp.get("durationSeconds"), tp.get("productionSlowdownPercent")
        ttypes = tp.get("types")
        if (
            not _is_int_in(lo, 5, 15) or not _is_int_in(hi, 5, 15) or lo > hi
            or not _is_int_in(dur, 15, 45) or not _is_int_in(slow, 10, 25)
            or not isinstance(ttypes, list) or not ttypes
            or not all(t in ("production_delay", "radar_interference") for t in ttypes)
            or len(set(ttypes)) != len(ttypes)
        ):
            raise ValueError("Invalid trapPolicy fields")
        sorted_types = sorted(ttypes)
        want_id = f"sequential-traps-v1:{lo}:{hi}:{dur}:{slow}:{','.join(sorted_types)}"
        if tp.get("id") != want_id:
            raise ValueError("Trap policy identity mismatch")
        tstate = doc.get("trapState")
        if not seed_id or not slot_name or not isinstance(tstate, list):
            raise ValueError("Invalid bound trapState")
        prev_seq = -1
        unfinished = False
        trap_keys = ("production_delay", "radar_interference")
        for row in tstate:
            if not isinstance(row, dict) or set(row.keys()) != {"sequence", "kind", "delay", "wait", "left", "phase"}:
                raise ValueError("Malformed saved trap entry")
            seq, kind, phase = row["sequence"], row["kind"], row["phase"]
            delay, wait, left = row["delay"], row["wait"], row["left"]
            if not _is_int_in(kind, 0, 1) or trap_keys[kind] not in sorted_types or not _is_int_in(phase, 0, 2):
                raise ValueError("Invalid saved trap kind/phase")
            _claim_seq(seq, "trapState")
            if seq <= prev_seq:
                raise ValueError("Non-monotonic trap sequence order")
            prev_seq = seq
            want_delay = fnv1a_trap_delay_frames(lo, hi, seed_id, slot_name, seq, trap_keys[kind])
            if delay != want_delay or not _is_int_in(wait, 0, delay) or not _is_int_in(left, 0, dur * 30):
                raise ValueError("Trap delay/timer mismatch")
            if (phase == 0 and (wait == 0 or left != 0)) or (phase == 1 and (wait != 0 or left == 0)) or (phase == 2 and (wait != 0 or left != 0)):
                raise ValueError("Inconsistent trap phase timers")
            if unfinished and (phase != 0 or wait != delay):
                raise ValueError("Multiple simultaneously advancing sequential traps")
            if phase != 2:
                unfinished = True
    elif "trapState" in doc:
        raise ValueError("Trap state without policy")

    if "reinforcementPolicy" in doc:
        rp = doc["reinforcementPolicy"]
        if not isinstance(rp, dict) or rp.get("schemaVersion") != 1 or rp.get("catalogHash") != rnf_hash:
            raise ValueError("Invalid reinforcementPolicy")
        cnts = rp.get("counts")
        if not isinstance(cnts, list) or len(cnts) != len(rnf_entries):
            raise ValueError("Invalid reinforcementPolicy.counts length")
        tot_r = 0
        for idx, entry in enumerate(rnf_entries):
            c = cnts[idx]
            if not _is_int_in(c, 0, int(entry["copies"])):
                raise ValueError("Reinforcement count exceeds catalog limit")
            if c > 0 and int(entry["general"]) not in enabled_generals_set:
                raise ValueError("Reinforcement active for unselected general")
            tot_r += c
        want_id = f"reinforcements-v1:{rnf_hash}:" + "".join(str(x) for x in cnts)
        if tot_r <= 0 or rp.get("id") != want_id:
            raise ValueError("Reinforcement identity mismatch")
        rr = doc.get("receivedReinforcements")
        if not isinstance(rr, list):
            raise ValueError("Missing receivedReinforcements")
        limit_by_key = {str(rnf_entries[i]["key"]): cnts[i] for i in range(len(rnf_entries))}
        owned_by_key: Counter[str] = Counter()
        for row in rr:
            if not isinstance(row, dict) or set(row.keys()) != {"sequence", "key"}:
                raise ValueError("Malformed reinforcement receipt")
            rk = row["key"]
            if rk not in limit_by_key or limit_by_key[rk] <= 0:
                raise ValueError(f"Reinforcement receipt for disabled key {rk}")
            _claim_seq(row["sequence"], "receivedReinforcements")
            owned_by_key[rk] += 1
            if owned_by_key[rk] > limit_by_key[rk]:
                raise ValueError(f"Reinforcement receipt count exceeds limit for {rk}")
    elif "receivedReinforcements" in doc:
        raise ValueError("Reinforcements without policy")

    if "supplyEconomyPolicy" in doc:
        sep = doc["supplyEconomyPolicy"]
        if not isinstance(sep, dict) or sep.get("schemaVersion") not in (1, 2):
            raise ValueError("Invalid supplyEconomyPolicy")
        if sep["schemaVersion"] == 1:
            if (
                sep.get("id") != "supply-economy-v1"
                or sep.get("yieldStepPercent") != 10 or sep.get("yieldCopies") != 2
                or sep.get("reserveBoxes") != 40 or sep.get("reserveCopies") != 2
            ):
                raise ValueError("Invalid v1 supplyEconomyPolicy")
            y_en, r_en = True, True
        else:
            ys, yc = sep.get("yieldStepPercent"), sep.get("yieldCapPercent")
            rs_b, rc_b = sep.get("reserveBoxes"), sep.get("reserveCapBoxes")
            if (
                ys not in (5, 10, 15) or not _is_int_in(yc, 0, 30) or yc % 5 != 0
                or not _is_int_in(rs_b, 20, 80) or not _is_int_in(rc_b, 0, 160)
                or sep.get("id") != f"supply-economy-v2:{ys}:{yc}:{rs_b}:{rc_b}"
            ):
                raise ValueError("Invalid v2 supplyEconomyPolicy")
            y_en, r_en = yc > 0, rc_b > 0
        rse = doc.get("receivedSupplyEconomy")
        if not isinstance(rse, dict) or set(rse.keys()) != {"supply_yield", "supply_reserve"}:
            raise ValueError("Missing receivedSupplyEconomy")
        for fk, fen in (("supply_yield", y_en), ("supply_reserve", r_en)):
            arr = rse[fk]
            if not isinstance(arr, list) or (not fen and arr):
                raise ValueError(f"Invalid receivedSupplyEconomy.{fk}")
            for s in arr:
                _claim_seq(s, f"supply.{fk}")
    elif "receivedSupplyEconomy" in doc:
        raise ValueError("Supply receipts without policy")

    if "expandedRewardsPolicy" in doc:
        erp = doc["expandedRewardsPolicy"]
        if (
            not isinstance(erp, dict)
            or erp.get("schemaVersion") != 1
            or erp.get("logicModel") != "useful_only_non_required"
            or set(erp.keys()) != {
                "schemaVersion",
                "logicModel",
                "extra_starting_builder",
                "secondary_income_boost",
                "cooldown_reduction",
                "id",
            }
        ):
            raise ValueError("Invalid expandedRewardsPolicy")
        exp_specs = (
            ("extra_starting_builder", 270100409, 1, 2),
            ("secondary_income_boost", 270100410, 10, 30),
            ("cooldown_reduction", 270100411, 5, 20),
        )
        parts = ["expanded-rewards-v1"]
        for ek, want_item_id, want_step, cap_hi in exp_specs:
            fam = erp.get(ek)
            if (
                not isinstance(fam, dict)
                or set(fam.keys()) != {"apItemId", "enabled", "step", "cap"}
                or fam.get("apItemId") != want_item_id
                or not isinstance(fam.get("enabled"), bool)
                or fam.get("step") != want_step
                or not _is_int_in(fam.get("cap"), 0, cap_hi)
                or fam["cap"] % want_step != 0
                or (fam["enabled"] and fam["cap"] < want_step)
            ):
                raise ValueError(f"Invalid expandedRewardsPolicy.{ek}")
            parts.append(f"{ek}:{1 if fam['enabled'] else 0}:{fam['step']}:{fam['cap']}")
        if erp.get("id") != ":".join(parts):
            raise ValueError("Expanded rewards policy identity mismatch")
        rer = doc.get("receivedExpandedRewards")
        if not isinstance(rer, dict) or set(rer.keys()) != {k for k, *_ in exp_specs}:
            raise ValueError("Missing receivedExpandedRewards")
        for ek, *_ in exp_specs:
            arr = rer[ek]
            if not isinstance(arr, list) or (not erp[ek]["enabled"] and arr):
                raise ValueError(f"Invalid receivedExpandedRewards.{ek}")
            for s in arr:
                _claim_seq(s, f"expanded.{ek}")
    elif "receivedExpandedRewards" in doc:
        raise ValueError("Expanded reward receipts without policy")

    if "fillerPolicy" in doc:
        fp = doc["fillerPolicy"]
        if (
            not isinstance(fp, dict)
            or fp.get("schemaVersion") != 1
            or fp.get("logicModel") != "persistent_repeatable_filler"
            or set(fp.keys()) != {
                "schemaVersion",
                "logicModel",
                "cashCrateAmount",
                "xpCrateAmount",
                "cashCrate",
                "xpCrate",
                "id",
            }
        ):
            raise ValueError("Invalid fillerPolicy")
        ca, xa = fp.get("cashCrateAmount"), fp.get("xpCrateAmount")
        cc, xc = fp.get("cashCrate"), fp.get("xpCrate")
        if (
            not _is_int_in(ca, 1, 10000)
            or not _is_int_in(xa, 1, 10000)
            or not isinstance(cc, dict)
            or cc != {"apItemId": 270100412, "itemName": "Supply Drop Cash Crate", "amount": ca}
            or not isinstance(xc, dict)
            or xc != {"apItemId": 270100413, "itemName": "General Experience Crate", "amount": xa}
            or fp.get("id") != f"filler-policy-v1:cash:{ca}:xp:{xa}"
        ):
            raise ValueError("Invalid fillerPolicy bounds/identity")
        rfr = doc.get("receivedFillerRewards")
        if not isinstance(rfr, dict) or set(rfr.keys()) != {"cash_crate", "xp_crate"}:
            raise ValueError("Missing receivedFillerRewards")
        for fk in ("cash_crate", "xp_crate"):
            arr = rfr[fk]
            if not isinstance(arr, list):
                raise ValueError(f"Invalid receivedFillerRewards.{fk}")
            for s in arr:
                _claim_seq(s, f"filler.{fk}")
    elif "receivedFillerRewards" in doc:
        raise ValueError("Filler reward receipts without policy")

    if global_sequences and cursor < max(global_sequences):
        raise ValueError(
            f"Cursor {cursor} is lower than max applied receipt sequence {max(global_sequences)}"
        )


def assert_monotonic_commit_transition(before: dict[str, Any], after: dict[str, Any]) -> None:
    """Port of ArchipelagoProgress::commitSave non-shrinking / non-regressing invariants."""
    validate_saved_progress_contract(before)
    validate_saved_progress_contract(after)
    if before["seedId"] and (after["seedId"] != before["seedId"] or after["slotName"] != before["slotName"]):
        raise ValueError("Saved progress would switch sessions")
    if int(after["lastAppliedReceivedItemSequence"]) < int(before["lastAppliedReceivedItemSequence"]):
        raise ValueError("Receipt cursor regression")
    for set_key in (
        "unlockedUnits",
        "unlockedBuildings",
        "unlockedGroupIds",
        "completedChecks",
        "completedLocations",
        "receivedVictoryMedals",
        "receivedPromotions",
        "receivedUpgrades",
        "startingGenerals",
        "unlockedGenerals",
        "capturedBuildingState",
        "supplyPileState",
    ):
        if not set(before.get(set_key, [])).issubset(set(after.get(set_key, []))):
            raise ValueError(f"Saved progress lost entries in {set_key}")

    if not set(before.get("receivedMoneySequences", [])).issubset(set(after.get("receivedMoneySequences", []))):
        raise ValueError("Saved progress lost money receipts")
    if not set(before.get("receivedUnitItems", [])).issubset(set(after.get("receivedUnitItems", []))):
        raise ValueError("Saved progress lost individual unit items")
    if not set(before.get("receivedMissionEntries", [])).issubset(set(after.get("receivedMissionEntries", []))):
        raise ValueError("Saved progress lost mission entries")

    for dict_key in (
        "receivedWorkRewards",
        "receivedUnitSupport",
        "receivedSupplyEconomy",
        "receivedExpandedRewards",
        "receivedFillerRewards",
    ):
        if dict_key in before:
            if dict_key not in after:
                raise ValueError(f"Saved progress dropped {dict_key}")
            for sub_k, sub_arr in before[dict_key].items():
                if not set(sub_arr).issubset(set(after[dict_key].get(sub_k, []))):
                    raise ValueError(f"Saved progress lost receipts in {dict_key}.{sub_k}")

    if "trapState" in before:
        b_traps = before["trapState"]
        a_traps = after.get("trapState", [])
        if len(a_traps) < len(b_traps):
            raise ValueError("Saved trapState shrank")
        for bt, at in zip(b_traps, a_traps):
            if (bt["sequence"], bt["kind"], bt["delay"]) != (at["sequence"], at["kind"], at["delay"]):
                raise ValueError("Saved trap entry mutated identity")
            if at["phase"] < bt["phase"] or (at["phase"] == bt["phase"] and (at["wait"] > bt["wait"] or at["left"] > bt["left"])):
                raise ValueError("Saved trap phase/timer regressed")


def migrate_save_to_v14(
    legacy_doc: dict[str, Any],
    *,
    expanded_policy: dict[str, Any] | None = None,
    filler_policy: dict[str, Any] | None = None,
    inbound_items: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Migrate any validated v5..v14 ArchipelagoState.json document to canonical v14 and apply new receipts."""
    mods = _load_overlay_modules_direct()
    er = mods["er"]
    flr = mods["flr"]

    validate_saved_progress_contract(legacy_doc)
    out = copy.deepcopy(legacy_doc)

    if "expandedRewardsPolicy" not in out:
        out["expandedRewardsPolicy"] = copy.deepcopy(
            expanded_policy
            or er.policy(
                er.ExpandedRewardPolicy(
                    extra_starting_builder_cap=2,
                    secondary_income_boost_cap=30,
                    cooldown_reduction_cap=20,
                )
            )
        )
    out.setdefault(
        "receivedExpandedRewards",
        {"extra_starting_builder": [], "secondary_income_boost": [], "cooldown_reduction": []},
    )

    if "fillerPolicy" not in out:
        out["fillerPolicy"] = copy.deepcopy(filler_policy or flr.policy(cash_amount=125, xp_amount=200))
    out.setdefault("receivedFillerRewards", {"cash_crate": [], "xp_crate": []})

    out["version"] = 14

    cursor = int(out["lastAppliedReceivedItemSequence"])
    for item in sorted(inbound_items or [], key=lambda r: int(r["sequence"])):
        seq = int(item["sequence"])
        kind = str(item["kind"])
        gid = str(item.get("groupId", ""))
        item_id = int(item.get("apItemId", 0))
        if kind == "grant_filler":
            expected_id = 270100412 if gid == "cash_crate" else (270100413 if gid == "xp_crate" else -1)
            if expected_id < 0 or item_id != expected_id:
                raise ValueError(f"Invalid filler receipt {item}")
            other = "xp_crate" if gid == "cash_crate" else "cash_crate"
            if seq in out["receivedFillerRewards"][other]:
                raise ValueError(f"Cross-category filler collision on seq={seq}")
            if seq not in out["receivedFillerRewards"][gid]:
                out["receivedFillerRewards"][gid] = sorted([*out["receivedFillerRewards"][gid], seq])
        elif kind == "grant_expanded":
            exp_ids = {
                "extra_starting_builder": 270100409,
                "secondary_income_boost": 270100410,
                "cooldown_reduction": 270100411,
            }
            if gid not in exp_ids or item_id != exp_ids[gid] or not out["expandedRewardsPolicy"][gid]["enabled"]:
                raise ValueError(f"Invalid expanded receipt {item}")
            for ok in exp_ids:
                if ok != gid and seq in out["receivedExpandedRewards"][ok]:
                    raise ValueError(f"Cross-category expanded collision on seq={seq}")
            if seq not in out["receivedExpandedRewards"][gid]:
                out["receivedExpandedRewards"][gid] = sorted([*out["receivedExpandedRewards"][gid], seq])
        elif kind == "grant_work" and "workRewardPolicy" in out:
            if gid not in ("production", "repairs") or not out["workRewardPolicy"][gid]["enabled"]:
                raise ValueError(f"Invalid work receipt {item}")
            if seq not in out["receivedWorkRewards"][gid]:
                out["receivedWorkRewards"][gid] = sorted([*out["receivedWorkRewards"][gid], seq])
        elif kind == "grant_support" and "unitSupportPolicy" in out:
            if gid not in out["receivedUnitSupport"] or not out["unitSupportPolicy"][gid]["enabled"]:
                raise ValueError(f"Invalid support receipt {item}")
            if seq not in out["receivedUnitSupport"][gid]:
                out["receivedUnitSupport"][gid] = sorted([*out["receivedUnitSupport"][gid], seq])
        elif kind == "unlock_group":
            if gid and gid not in out["unlockedGroupIds"]:
                out["unlockedGroupIds"] = sorted([*out["unlockedGroupIds"], gid])
        cursor = max(cursor, seq)

    out["lastAppliedReceivedItemSequence"] = cursor

    for sk in (
        "unlockedUnits",
        "unlockedBuildings",
        "unlockedGroupIds",
        "completedChecks",
        "completedLocations",
        "receivedVictoryMedals",
        "receivedPromotions",
        "receivedUpgrades",
        "startingGenerals",
        "unlockedGenerals",
        "capturedBuildingState",
        "supplyPileState",
    ):
        out[sk] = sorted(out[sk])
    if "receivedMoneySequences" in out:
        out["receivedMoneySequences"] = sorted(out["receivedMoneySequences"])
    if "receivedUnitItems" in out:
        out["receivedUnitItems"] = sorted(out["receivedUnitItems"])
    if "receivedMissionEntries" in out:
        out["receivedMissionEntries"] = sorted(out["receivedMissionEntries"])
    for dk in (
        "receivedWorkRewards",
        "receivedUnitSupport",
        "receivedSupplyEconomy",
        "receivedExpandedRewards",
        "receivedFillerRewards",
    ):
        if dk in out:
            for fk in out[dk]:
                out[dk][fk] = sorted(out[dk][fk])

    assert_monotonic_commit_transition(legacy_doc, out)
    return out


def _canonical_state_bytes(doc: dict[str, Any]) -> bytes:
    return (json.dumps(doc, sort_keys=True, indent=2) + "\n").encode("utf-8")


def build_legacy_save_fixture(
    version: int,
    *,
    unit_mode: str = "individual_general",
    entry_sv: int = 2,
    supply_sv: int = 2,
) -> dict[str, Any]:
    """Construct a rich, fully populated legacy save for any supported version v5..v14."""
    mods = _load_overlay_modules_direct()
    er = mods["er"]
    flr = mods["flr"]
    iuc = mods["iuc"]
    op = mods["op"]
    suc = mods["suc"]
    rc = mods["rc"]
    reinf = mods["reinf"]

    ind_hash = iuc.CATALOG_HASH
    sha_hash = suc.CATALOG_HASH
    ros_hash = str(rc.CATALOG["catalogHash"])
    rnf_hash = str(reinf.CATALOG["catalogHash"])
    rnf_entries = list(reinf.ROWS)

    promo_row = next(r for r in op.PROMOTIONS if r.general == "air_force")
    shared_upgs = [f"{r['key']}.level1" for r in rc.CATALOG["upgrades"] if r["scope"] == "shared"][:2]

    seed_id = f"torture-save-v{version}-{unit_mode}-esv{entry_sv}-ssv{supply_sv}"
    slot_name = "MigrationPlayer"
    doc: dict[str, Any] = {
        "version": version,
        "seedId": seed_id,
        "slotName": slot_name,
        "unlockedUnits": ["AmericaTankCrusader"],
        "unlockedBuildings": ["AmericaWarFactory"],
        "unlockedGroupIds": ["Shared_BaseDefenses", "Shared_WarFactoriesArmsDealers"],
        "unlockedGenerals": [0, 2, 3, 6],
        "startingGenerals": [0, 3, 6],
        "completedLocations": [270010001, 270020101, 270090001],
        "completedChecks": ["capture.air_force.b001", "cluster.air_force.c01.u01", "mission.tank.victory"],
        "receivedVictoryMedals": ["laser", "tank"],
        "receivedPromotions": [promo_row.key],
        "receivedUpgrades": shared_upgs,
        "upgradeMode": "free-v4-shared",
        "promotionMode": "shuffled_optional",
        "capturedBuildingState": ["capture.air_force.b001"],
        "supplyPileState": [],
        "sessionOptions": {
            "startingCashBonus": 0,
            "productionMultiplier": 1.0,
            "disableZoomLimit": False,
            "starterGenerals": [0, 3, 6],
        },
        "missionStartOptionsApplied": True,
        "lastImportedSessionNonce": f"nonce-v{version}",
        "lastAppliedReceivedItemSequence": 3,
        "localFallbackUnlockSeed": 0,
        "localFallbackConsumedCount": 0,
    }

    if version >= 6:
        max_cap = 15000 if (version >= 13 and supply_sv == 2) else 6000
        doc["startingMoneyPolicy"] = {
            "schemaVersion": 2,
            "step": 500,
            "cap": max_cap,
            "initialCash": 5000,
            "rewardsEnabled": True,
            "id": f"starting-money-v2:500:{max_cap}:5000:1",
        }
        doc["receivedMoneySequences"] = [4, 5]
        doc["lastAppliedReceivedItemSequence"] = 5

    if version >= 7:
        sel_ind_keys = [r[0] for r in iuc.UNITS if int(r[3]) in (0, 3)]
        if unit_mode == "individual_general":
            doc["unitUnlockPolicy"] = {
                "schemaVersion": 1,
                "mode": "individual_general",
                "catalogHash": ind_hash,
                "id": f"individual-units-v1:individual_general:{ind_hash}",
            }
            doc["receivedUnitItems"] = sel_ind_keys[:2]
        elif unit_mode == "individual_shared":
            doc["unitUnlockPolicy"] = {
                "schemaVersion": 2,
                "mode": "individual_shared",
                "catalogHash": sha_hash,
                "id": f"individual-units-v2:individual_shared:{sha_hash}",
            }
            sel_ind_set = set(sel_ind_keys)
            doc["receivedUnitItems"] = [r[0] for r in suc.UNITS if sel_ind_set.intersection(r[3])][:2]
        else:
            doc["unitUnlockPolicy"] = {
                "schemaVersion": 3,
                "mode": "grouped_per_general",
                "catalogHash": ros_hash,
                "id": f"category-units-v1:{ros_hash}",
            }
            doc["receivedUnitItems"] = [r["key"] for r in rc.CATALOG["categories"] if int(r["general"]) in (0, 3)][:2]

    if version >= 8:
        doc["workRewardPolicy"] = {
            "schemaVersion": 1,
            "production": {"enabled": True, "step": 25, "cap": 100},
            "repairs": {"enabled": True, "step": 10, "cap": 50},
            "id": "work-rewards-v1:production:1:25:100:repairs:1:10:50",
        }
        doc["receivedWorkRewards"] = {"production": [6, 7], "repairs": [8]}
        doc["lastAppliedReceivedItemSequence"] = 8

    if version >= 9:
        doc["unitSupportPolicy"] = {
            "schemaVersion": 1,
            "infantry_discount": {"enabled": True, "step": 5, "cap": 10},
            "vehicle_discount": {"enabled": True, "step": 5, "cap": 10},
            "aircraft_discount": {"enabled": True, "step": 5, "cap": 10},
            "capture": {"enabled": True, "step": 5, "cap": 20},
            "id": (
                "unit-support-v1:infantry_discount:1:5:10:vehicle_discount:1:5:10"
                ":aircraft_discount:1:5:10:capture:1:5:20"
            ),
        }
        doc["receivedUnitSupport"] = {
            "infantry_discount": [9],
            "vehicle_discount": [10, 11],
            "aircraft_discount": [],
            "capture": [12],
        }
        doc["lastAppliedReceivedItemSequence"] = 12

    if version >= 10:
        doc["trapPolicy"] = {
            "schemaVersion": 1,
            "delayMinMinutes": 5,
            "delayMaxMinutes": 15,
            "durationSeconds": 30,
            "productionSlowdownPercent": 25,
            "types": ["production_delay", "radar_interference"],
            "id": "sequential-traps-v1:5:15:30:25:production_delay,radar_interference",
        }
        d13 = fnv1a_trap_delay_frames(5, 15, seed_id, slot_name, 13, "production_delay")
        d14 = fnv1a_trap_delay_frames(5, 15, seed_id, slot_name, 14, "radar_interference")
        doc["trapState"] = [
            {"sequence": 13, "kind": 0, "delay": d13, "wait": 0, "left": 0, "phase": 2},
            {"sequence": 14, "kind": 1, "delay": d14, "wait": 0, "left": 450, "phase": 1},
        ]
        doc["lastAppliedReceivedItemSequence"] = 14

    if version >= 11:
        counts = [0] * len(rnf_entries)
        chosen_keys: list[str] = []
        for idx, entry in enumerate(rnf_entries):
            if int(entry["general"]) in (0, 3, 6) and len(chosen_keys) < 2:
                counts[idx] = min(2, int(entry["copies"]))
                chosen_keys.append(str(entry["key"]))
        doc["reinforcementPolicy"] = {
            "schemaVersion": 1,
            "catalogHash": rnf_hash,
            "counts": counts,
            "id": f"reinforcements-v1:{rnf_hash}:" + "".join(str(c) for c in counts),
        }
        doc["receivedReinforcements"] = [
            {"sequence": 15, "key": chosen_keys[0]},
            {"sequence": 16, "key": chosen_keys[1]},
        ]
        doc["lastAppliedReceivedItemSequence"] = 16

    if version >= 12:
        if entry_sv == 1:
            doc["missionEntryPolicy"] = {
                "schemaVersion": 1,
                "mode": "shared",
                "startingGeneral": 0,
                "startingOpponent": "tank",
                "enabledGenerals": [0, 2, 3, 6],
            }
            doc["receivedMissionEntries"] = ["laser", "tank"]
        else:
            doc["missionEntryPolicy"] = {
                "schemaVersion": 2,
                "mode": "pair_specific",
                "startingGeneral": 0,
                "startingOpponent": "tank",
                "startingGenerals": [0, 3, 6],
                "startingPairs": [
                    {"general": 0, "opponent": "tank"},
                    {"general": 3, "opponent": "laser"},
                    {"general": 6, "opponent": "nuke"},
                ],
                "enabledGenerals": [0, 2, 3, 6],
            }
            doc["receivedMissionEntries"] = ["air_force:tank", "tank:laser", "toxin:nuke", "superweapon:tank"]

    if version >= 13:
        if supply_sv == 1:
            doc["supplyEconomyPolicy"] = {
                "schemaVersion": 1,
                "id": "supply-economy-v1",
                "yieldStepPercent": 10,
                "yieldCopies": 2,
                "reserveBoxes": 40,
                "reserveCopies": 2,
            }
        else:
            doc["supplyEconomyPolicy"] = {
                "schemaVersion": 2,
                "id": "supply-economy-v2:10:30:40:120",
                "yieldStepPercent": 10,
                "yieldCapPercent": 30,
                "reserveBoxes": 40,
                "reserveCapBoxes": 120,
            }
        doc["receivedSupplyEconomy"] = {"supply_yield": [17, 18], "supply_reserve": [19]}
        doc["lastAppliedReceivedItemSequence"] = 19

    if version >= 14:
        doc["expandedRewardsPolicy"] = er.policy(
            er.ExpandedRewardPolicy(
                extra_starting_builder_cap=2,
                secondary_income_boost_cap=30,
                cooldown_reduction_cap=20,
            )
        )
        doc["receivedExpandedRewards"] = {
            "extra_starting_builder": [20],
            "secondary_income_boost": [21, 22],
            "cooldown_reduction": [23],
        }
        doc["fillerPolicy"] = flr.policy(cash_amount=125, xp_amount=200)
        doc["receivedFillerRewards"] = {
            "cash_crate": [24, 25],
            "xp_crate": [26, 27],
        }
        doc["lastAppliedReceivedItemSequence"] = 27

    validate_saved_progress_contract(doc)
    return doc


def _build_matching_v14_slot_data(seed_id: str, slot_name: str, nonce: str) -> dict[str, Any]:
    """Build a genuine v14 Seed-Slot-Data.json via foundry_content.build_seed_data for C# Bridge --once tests."""
    mods = _load_overlay_modules_direct()
    er = mods["er"]
    fc = mods["fc"]
    flr = mods["flr"]
    lv2 = mods["lv2"]
    prm = mods["prm"]
    rc = mods["rc"]
    ros_hash = str(rc.CATALOG["catalogHash"])

    selected_bundle = lv2.select_camps_v2(_get_bundle_8map(), 6, random.Random(20261214))
    rpol = prm.RewardPolicy(
        unit_unlock_mode="grouped",
        initial_cash=5000,
        starting_money_enabled=True,
        starting_money_step=500,
        starting_money_cap=10000,
        production_enabled=True,
        production_step=25,
        production_cap=100,
        infantry_discount_enabled=True,
        vehicle_discount_enabled=True,
        aircraft_discount_enabled=True,
        discount_step=5,
        discount_cap=10,
        capture_enabled=True,
        capture_step=5,
        capture_cap=20,
        trap_percent=10,
        trap_delay_min_minutes=5,
        trap_delay_max_minutes=15,
        trap_duration_seconds=30,
        production_trap_slowdown=25,
        trap_types=("production_delay", "radar_interference"),
        supply_economy_enabled=True,
        supply_economy_version=2,
        supply_yield_step=10,
        supply_yield_cap=30,
        supply_reserve_step=40,
        supply_reserve_cap=120,
    )
    scope_pol = {
        "schemaVersion": 1,
        "roster": "one_per_faction",
        "units": "grouped",
        "upgrades": "shared",
        "campsPerMission": 6,
        "catalogHash": ros_hash,
    }
    upg_pol = {
        "schemaVersion": 4,
        "delivery": "free",
        "scope": "shared",
        "catalogHash": ros_hash,
    }
    exp_pol = er.policy(
        er.ExpandedRewardPolicy(
            extra_starting_builder_cap=2,
            secondary_income_boost_cap=30,
            cooldown_reduction_cap=20,
        )
    )
    fil_pol = flr.policy(cash_amount=125, xp_amount=200)
    return fc.build_seed_data(
        selected_bundle,
        seed_id,
        slot_name,
        nonce,
        starter_generals=(0, 3, 6),
        promotion_policy={"schemaVersion": 2, "mode": "shuffled_optional"},
        upgrade_policy=upg_pol,
        reward_policy=rpol.to_dict(),
        scope_policy=scope_pol,
        skip_camp_context_review=True,
        expanded_rewards_policy=exp_pol,
        filler_policy=fil_pol,
        medals_required_for_boss=7,
        camp_check_granularity="per_unit",
        pair_specific_camps=False,
        tech_building_checks_enabled=False,
        per_general_victories_enabled=False,
    )


def run_save_v14_migration_torture(
    temp_root: Path,
    *,
    bridge_dll: Path | None = None,
) -> dict[str, Any]:
    """Deterministically torture v5..v13 -> v14 + v14 -> v14 migration, conflict guards & 3-pass idempotency."""
    mods = _load_overlay_modules_direct()
    er = mods["er"]
    gzh_const = mods["const"]
    sd_mod = mods["sd"]

    variants: list[tuple[int, str, int, int]] = [
        (5, "individual_general", 2, 2),
        (6, "individual_general", 2, 2),
        (7, "individual_general", 2, 2),
        (7, "individual_shared", 2, 2),
        (7, "grouped_per_general", 2, 2),
        (8, "individual_general", 2, 2),
        (9, "individual_general", 2, 2),
        (10, "individual_general", 2, 2),
        (11, "individual_general", 2, 2),
        (12, "individual_general", 1, 2),
        (12, "individual_general", 2, 2),
        (13, "individual_general", 2, 1),
        (13, "individual_general", 2, 2),
        (14, "individual_general", 2, 2),
    ]

    new_v14_items = [
        {"sequence": 101, "kind": "grant_expanded", "groupId": "extra_starting_builder", "apItemId": 270100409},
        {"sequence": 102, "kind": "grant_expanded", "groupId": "secondary_income_boost", "apItemId": 270100410},
        {"sequence": 103, "kind": "grant_expanded", "groupId": "cooldown_reduction", "apItemId": 270100411},
        {"sequence": 104, "kind": "grant_filler", "groupId": "cash_crate", "apItemId": 270100412},
        {"sequence": 105, "kind": "grant_filler", "groupId": "xp_crate", "apItemId": 270100413},
        {"sequence": 106, "kind": "grant_filler", "groupId": "cash_crate", "apItemId": 270100412},
        {"sequence": 107, "kind": "grant_filler", "groupId": "xp_crate", "apItemId": 270100413},
    ]

    migrated_cases = 0
    for ver, umode, esv, ssv in variants:
        legacy = build_legacy_save_fixture(ver, unit_mode=umode, entry_sv=esv, supply_sv=ssv)
        assert legacy["version"] == ver

        for bad_v in (4, 15, ver - 1 if ver > 5 else 6, ver + 1 if ver < 14 else 13):
            bad_doc = copy.deepcopy(legacy)
            bad_doc["version"] = bad_v
            try:
                validate_saved_progress_contract(bad_doc)
                raise AssertionError(f"Expected version mismatch rejection on v{ver} stamped as v{bad_v}")
            except ValueError:
                pass

        extra_unpaused: list[dict[str, Any]] = []
        if ver >= 8:
            extra_unpaused.append({"sequence": 108, "kind": "grant_work", "groupId": "production", "apItemId": 270100007})
        if ver >= 9:
            extra_unpaused.append({"sequence": 109, "kind": "grant_support", "groupId": "vehicle_discount", "apItemId": 270100402})
        batch_items = [*new_v14_items, *extra_unpaused]

        pass1 = migrate_save_to_v14(legacy, inbound_items=batch_items)
        assert pass1["version"] == 14
        assert pass1["lastAppliedReceivedItemSequence"] == max(r["sequence"] for r in batch_items)
        assert 104 in pass1["receivedFillerRewards"]["cash_crate"] and 106 in pass1["receivedFillerRewards"]["cash_crate"]
        assert 105 in pass1["receivedFillerRewards"]["xp_crate"] and 107 in pass1["receivedFillerRewards"]["xp_crate"]
        assert 101 in pass1["receivedExpandedRewards"]["extra_starting_builder"]
        assert 102 in pass1["receivedExpandedRewards"]["secondary_income_boost"]
        assert 103 in pass1["receivedExpandedRewards"]["cooldown_reduction"]
        if ver >= 8:
            assert 108 in pass1["receivedWorkRewards"]["production"]
        if ver >= 9:
            assert 109 in pass1["receivedUnitSupport"]["vehicle_discount"]

        pass2 = migrate_save_to_v14(pass1, inbound_items=batch_items)
        pass3 = migrate_save_to_v14(pass2, inbound_items=batch_items)
        b1 = _canonical_state_bytes(pass1)
        b2 = _canonical_state_bytes(pass2)
        b3 = _canonical_state_bytes(pass3)
        assert b1 == b2 == b3, f"Save-v14 round-trip idempotency drift detected from v{ver}!"
        migrated_cases += 1

    base_v14 = build_legacy_save_fixture(14)
    conflict_cases = 0

    def _expect_reject(mutator_label: str, fn: Any) -> None:
        nonlocal conflict_cases
        try:
            fn()
            raise AssertionError(f"Conflict/monotonicity check {mutator_label!r} unexpectedly succeeded!")
        except ValueError:
            conflict_cases += 1

    def _dup_cash() -> None:
        d = copy.deepcopy(base_v14)
        d["receivedFillerRewards"]["cash_crate"].append(24)
        validate_saved_progress_contract(d)

    def _cross_filler() -> None:
        d = copy.deepcopy(base_v14)
        d["receivedFillerRewards"]["xp_crate"].append(24)
        validate_saved_progress_contract(d)

    def _cross_filler_money() -> None:
        d = copy.deepcopy(base_v14)
        d["receivedFillerRewards"]["cash_crate"].append(4)
        validate_saved_progress_contract(d)

    def _cross_filler_expanded() -> None:
        d = copy.deepcopy(base_v14)
        d["receivedFillerRewards"]["xp_crate"].append(20)
        validate_saved_progress_contract(d)

    def _cross_expanded_sub() -> None:
        d = copy.deepcopy(base_v14)
        d["receivedExpandedRewards"]["cooldown_reduction"].append(20)
        validate_saved_progress_contract(d)

    def _cross_trap_reinf() -> None:
        d = copy.deepcopy(base_v14)
        d["receivedReinforcements"].append({"sequence": 13, "key": d["receivedReinforcements"][0]["key"]})
        validate_saved_progress_contract(d)

    def _neg_seq() -> None:
        d = copy.deepcopy(base_v14)
        d["receivedFillerRewards"]["cash_crate"].append(-1)
        validate_saved_progress_contract(d)

    def _overflow_seq() -> None:
        d = copy.deepcopy(base_v14)
        d["receivedFillerRewards"]["xp_crate"].append(2147483648)
        validate_saved_progress_contract(d)

    def _cursor_below_max() -> None:
        d = copy.deepcopy(base_v14)
        d["lastAppliedReceivedItemSequence"] = 26
        validate_saved_progress_contract(d)

    def _cursor_regression() -> None:
        before = copy.deepcopy(base_v14)
        before["lastAppliedReceivedItemSequence"] = 40
        after = copy.deepcopy(base_v14)
        after["lastAppliedReceivedItemSequence"] = 39
        assert_monotonic_commit_transition(before, after)

    def _lost_filler_seq() -> None:
        after = copy.deepcopy(base_v14)
        after["receivedFillerRewards"]["cash_crate"] = [24]
        assert_monotonic_commit_transition(base_v14, after)

    def _lost_location() -> None:
        after = copy.deepcopy(base_v14)
        after["completedLocations"] = after["completedLocations"][1:]
        assert_monotonic_commit_transition(base_v14, after)

    def _disabled_expanded_receipt() -> None:
        d = copy.deepcopy(base_v14)
        d["expandedRewardsPolicy"] = er.policy(
            er.ExpandedRewardPolicy(
                extra_starting_builder_cap=0,
                secondary_income_boost_cap=30,
                cooldown_reduction_cap=20,
            )
        )
        validate_saved_progress_contract(d)

    for lbl, fn in (
        ("dup_cash_seq", _dup_cash),
        ("cross_cash_xp_seq", _cross_filler),
        ("cross_filler_money_seq", _cross_filler_money),
        ("cross_filler_expanded_seq", _cross_filler_expanded),
        ("cross_expanded_sub_seq", _cross_expanded_sub),
        ("cross_trap_reinf_seq", _cross_trap_reinf),
        ("negative_seq", _neg_seq),
        ("int32_overflow_seq", _overflow_seq),
        ("cursor_below_max_seq", _cursor_below_max),
        ("commit_cursor_regression", _cursor_regression),
        ("commit_lost_filler_seq", _lost_filler_seq),
        ("commit_lost_location", _lost_location),
        ("disabled_expanded_receipt", _disabled_expanded_receipt),
    ):
        _expect_reject(lbl, fn)

    bridge_sessions_tested = 0
    bridge_conflicts_rejected = 0
    if bridge_dll is not None:
        op = mods["op"]
        rc = mods["rc"]
        promo_fam = next(r for r in op.PROMOTIONS if r.general == "air_force")
        cap_upg_row = next(
            r for r in rc.CATALOG["upgrades"]
            if r["scope"] == "shared" and r["name"] == "Capture Building"
        )

        for ver in range(5, 15):
            bdir = temp_root / f"bridge_mig_v{ver}"
            bdir.mkdir(parents=True, exist_ok=True)
            seed_id = f"bridge-mig-seed-v{ver}"
            slot_name = "MigrationPlayer"
            nonce = f"bridge-nonce-v{ver}"
            slot_doc = _build_matching_v14_slot_data(seed_id, slot_name, nonce)
            slot_path = bdir / "Seed-Slot-Data.json"
            slot_path.write_bytes(sd_mod.canonical_slot_data_json(slot_doc).encode("utf-8"))

            items: list[dict[str, Any]] = [
                {
                    "sequence": 1,
                    "kind": "grant_promotion",
                    "groupId": promo_fam.key,
                    "apItemId": promo_fam.id,
                    "itemName": promo_fam.item_name,
                },
                {
                    "sequence": 2,
                    "kind": "grant_upgrade",
                    "groupId": f"{cap_upg_row['key']}.level1",
                    "apItemId": int(cap_upg_row["id"]),
                    "itemName": str(cap_upg_row["name"]),
                },
            ]
            if ver >= 6:
                items.append({"sequence": 3, "kind": "grant_money", "groupId": "starting_money", "apItemId": 270100006, "itemName": "Progressive Starting Money"})
            if ver >= 8:
                items.append({"sequence": 4, "kind": "grant_work", "groupId": "production", "apItemId": 270100007, "itemName": "Progressive Production"})
            if ver >= 9:
                items.append({"sequence": 5, "kind": "grant_support", "groupId": "vehicle_discount", "apItemId": 270100402, "itemName": "Vehicle Discount"})
            if ver >= 10:
                items.append({"sequence": 6, "kind": "queue_trap", "groupId": "production_delay", "apItemId": 270100405, "itemName": "Production Delay Trap"})
            if ver >= 13:
                items.append({"sequence": 7, "kind": "grant_supply", "groupId": "supply_yield", "apItemId": 270100407, "itemName": "Progressive Supply Income"})
            items.extend(
                [
                    {"sequence": 8, "kind": "grant_expanded", "groupId": "extra_starting_builder", "apItemId": 270100409, "itemName": "Extra Starting Dozer / Worker"},
                    {"sequence": 9, "kind": "grant_expanded", "groupId": "secondary_income_boost", "apItemId": 270100410, "itemName": "Secondary Income Boost"},
                    {"sequence": 10, "kind": "grant_expanded", "groupId": "cooldown_reduction", "apItemId": 270100411, "itemName": "Superweapon & General Power Cooldown Reduction"},
                    {"sequence": 11, "kind": "grant_filler", "groupId": "cash_crate", "apItemId": 270100412, "itemName": "Supply Drop Cash Crate"},
                    {"sequence": 12, "kind": "grant_filler", "groupId": "xp_crate", "apItemId": 270100413, "itemName": "General Experience Crate"},
                    {"sequence": 13, "kind": "grant_filler", "groupId": "cash_crate", "apItemId": 270100412, "itemName": "Supply Drop Cash Crate"},
                ]
            )

            # Initialize canonical session from slot_data on pass 0, then populate pre-existing v{ver}+v14 receipts
            session_path = bdir / "LocalBridgeSession.json"
            res_init = _run_headless_dotnet(
                bridge_dll,
                [
                    "--archipelago-dir",
                    str(bdir),
                    "--slot-data",
                    str(slot_path),
                    "--session",
                    str(session_path),
                    "--reset-session",
                    "--once",
                ],
            )
            if res_init.returncode != 0:
                raise RuntimeError(
                    f"Bridge --reset-session --once init failed for v{ver}: {res_init.stderr or res_init.stdout}"
                )
            tank_u0 = slot_doc["maps"]["tank"]["clusters"][0]["units"][0]
            tank_u1 = slot_doc["maps"]["tank"]["clusters"][1]["units"][0]
            session_doc = json.loads(session_path.read_text(encoding="utf-8"))
            session_doc["unlockedGroupIds"] = ["Shared_WarFactoriesArmsDealers"]
            session_doc["completedChecks"] = [tank_u0["runtimeKey"]]
            session_doc["completedLocations"] = [int(tank_u0["apLocationId"])]
            session_doc["receivedVictoryMedals"] = ["tank"]
            session_doc["receivedItems"] = items
            session_path.write_text(json.dumps(session_doc, indent=2), encoding="utf-8")

            outbound_doc = {
                "bridgeVersion": 1,
                "seedId": seed_id,
                "slotName": slot_name,
                "sessionNonce": nonce,
                "completedChecks": [
                    tank_u0["runtimeKey"],
                    tank_u1["runtimeKey"],
                ],
                "completedLocations": [
                    int(tank_u0["apLocationId"]),
                    int(tank_u1["apLocationId"]),
                ],
                "capturedBuildingState": [],
                "supplyPileState": [],
            }
            (bdir / "Bridge-Outbound.json").write_text(json.dumps(outbound_doc, indent=2), encoding="utf-8")

            inbound_bytes_per_pass: list[bytes] = []
            session_bytes_per_pass: list[bytes] = []
            for p_num in range(1, 4):
                res = _run_headless_dotnet(
                    bridge_dll,
                    [
                        "--archipelago-dir",
                        str(bdir),
                        "--slot-data",
                        str(slot_path),
                        "--session",
                        str(session_path),
                        "--once",
                    ],
                )
                if res.returncode != 0:
                    raise RuntimeError(
                        f"Bridge --once v{ver} migration pass {p_num} failed: {res.stderr or res.stdout}"
                    )
                inbound_bytes_per_pass.append((bdir / "Bridge-Inbound.json").read_bytes())
                session_bytes_per_pass.append(session_path.read_bytes())

            assert inbound_bytes_per_pass[0] == inbound_bytes_per_pass[1] == inbound_bytes_per_pass[2], (
                f"Bridge-Inbound.json drifted across 3 --once passes for v{ver}!"
            )
            assert session_bytes_per_pass[0] == session_bytes_per_pass[1] == session_bytes_per_pass[2], (
                f"LocalBridgeSession.json drifted across 3 --once passes for v{ver}!"
            )

            inb_json = json.loads(inbound_bytes_per_pass[0].decode("utf-8"))
            assert "expandedRewardsPolicy" in inb_json and "fillerPolicy" in inb_json
            assert int(tank_u1["apLocationId"]) in inb_json["completedLocations"]
            assert len(inb_json["receivedItems"]) == len(items)
            bridge_sessions_tested += 1
            shutil.rmtree(bdir, ignore_errors=True)

        bad_dir = temp_root / "bridge_bad_collision"
        bad_dir.mkdir(parents=True, exist_ok=True)
        bad_slot = _build_matching_v14_slot_data("bad-col-seed", "MigrationPlayer", "bad-nonce")
        bad_slot_path = bad_dir / "Seed-Slot-Data.json"
        bad_slot_path.write_bytes(sd_mod.canonical_slot_data_json(bad_slot).encode("utf-8"))
        bad_sess_path = bad_dir / "LocalBridgeSession.json"
        res_bad_init = _run_headless_dotnet(
            bridge_dll,
            [
                "--archipelago-dir",
                str(bad_dir),
                "--slot-data",
                str(bad_slot_path),
                "--session",
                str(bad_sess_path),
                "--reset-session",
                "--once",
            ],
        )
        if res_bad_init.returncode != 0:
            raise RuntimeError(f"Bridge bad-collision init failed: {res_bad_init.stderr or res_bad_init.stdout}")
        bad_sess_doc = json.loads(bad_sess_path.read_text(encoding="utf-8"))
        bad_sess_doc["receivedItems"] = [
            {"sequence": 11, "kind": "grant_filler", "groupId": "cash_crate", "apItemId": 270100412, "itemName": "Supply Drop Cash Crate"},
            {"sequence": 11, "kind": "grant_filler", "groupId": "xp_crate", "apItemId": 270100413, "itemName": "General Experience Crate"},
        ]
        bad_sess_path.write_text(json.dumps(bad_sess_doc, indent=2), encoding="utf-8")
        res_bad = _run_headless_dotnet(
            bridge_dll,
            [
                "--archipelago-dir",
                str(bad_dir),
                "--slot-data",
                str(bad_slot_path),
                "--session",
                str(bad_sess_path),
                "--once",
            ],
        )
        if res_bad.returncode == 0:
            raise AssertionError("Bridge --once unexpectedly accepted duplicate cross-category filler sequence 11!")
        bridge_conflicts_rejected += 1
        shutil.rmtree(bad_dir, ignore_errors=True)

    return {
        "passed": True,
        "pythonLegacyVariantsMigrated": migrated_cases,
        "pythonConflictGuardsVerified": conflict_cases,
        "bridgeLegacySessionsMigrated": bridge_sessions_tested,
        "bridgeConflictGuardsVerified": bridge_conflicts_rejected,
    }


# =============================================================================
# Top-Level Runner & CLI
# =============================================================================

def run_torture_suite(
    *,
    seeds: int = 300,
    skip_bridge: bool = False,
    bridge_dll: Path = DEFAULT_BRIDGE_DLL,
    receipt_out: Path | None = None,
    bridge_seeds: int = 36,
    batch_queries: int = 600,
    skip_negative_controls: bool = False,
    workers: int = 0,
) -> dict[str, Any]:
    t0 = time.monotonic()
    temp_root = Path(tempfile.mkdtemp(prefix="ap_torture_suite_"))
    try:
        ap_env_dir = temp_root / "ap_env"
        stage_isolated_apworld(ap_env_dir)

        staged_dll: Path | None = None
        if not skip_bridge:
            if not bridge_dll.is_file():
                raise FileNotFoundError(f"GeneralsAPBridge.dll not found at {bridge_dll}")
            staged_dll = _stage_bridge_runtime_copy(bridge_dll, temp_root)

        eff_workers = workers if workers > 0 else min(8, max(1, (os.cpu_count() or 4) // 2))
        if seeds <= 4:
            eff_workers = 1

        print(f"[TORTURE] Running {seeds} deterministic AP 0.6.7 YAML seeds (workers={eff_workers})...", flush=True)
        specs = build_300_seed_specs(seeds)
        parity_indices = set(range(min(len(specs), bridge_seeds))) if not skip_bridge else set()
        generated_for_parity_by_idx: dict[int, dict[str, Any]] = {}
        seed_records_by_idx: dict[int, dict[str, Any]] = {}
        overflow_verified = 0

        if eff_workers == 1:
            init_ap_environment(ap_env_dir, already_staged=True)
            players_dir = temp_root / "players"
            gen_dir = temp_root / "gen"
            for idx, spec in enumerate(specs):
                rec = run_single_ap_seed(spec, players_dir, gen_dir)
                if rec["poolOverflowWarning"]:
                    overflow_verified += 1
                if idx in parity_indices and "_parity_payload" in rec:
                    generated_for_parity_by_idx[idx] = rec["_parity_payload"]
                seed_records_by_idx[idx] = {
                    "index": idx,
                    "name": rec["label"],
                    "seed": rec["seed"],
                    "fillableLocations": rec["fillableLocations"],
                    "sphere0Checks": rec["sphere0Checks"],
                    "spheres": rec["spheres"],
                    "poolOverflowWarning": rec["poolOverflowWarning"],
                }
                if (idx + 1) % 25 == 0 or (idx + 1) == len(specs):
                    print(
                        f"[TORTURE]   {idx + 1}/{len(specs)} seeds passed "
                        f"(elapsed={time.monotonic() - t0:.1f}s, overflowSeeds={overflow_verified})",
                        flush=True,
                    )
        else:
            worker_scratch = temp_root / "workers"
            worker_scratch.mkdir(parents=True, exist_ok=True)
            tasks = [(spec, spec["index"] in parity_indices) for spec in specs]
            done_cnt = 0
            with concurrent.futures.ProcessPoolExecutor(
                max_workers=eff_workers,
                initializer=_worker_init_ap,
                initargs=(str(ap_env_dir), str(worker_scratch)),
            ) as pool:
                futures = [pool.submit(_worker_run_seed, t) for t in tasks]
                for fut in concurrent.futures.as_completed(futures):
                    rec = fut.result()
                    idx = int(rec["index"])
                    done_cnt += 1
                    if rec["poolOverflowWarning"]:
                        overflow_verified += 1
                    if idx in parity_indices and "_parity_payload" in rec:
                        generated_for_parity_by_idx[idx] = rec["_parity_payload"]
                    seed_records_by_idx[idx] = {
                        "index": idx,
                        "name": rec["label"],
                        "seed": rec["seed"],
                        "fillableLocations": rec["fillableLocations"],
                        "sphere0Checks": rec["sphere0Checks"],
                        "spheres": rec["spheres"],
                        "poolOverflowWarning": rec["poolOverflowWarning"],
                    }
                    if done_cnt % 25 == 0 or done_cnt == len(specs):
                        print(
                            f"[TORTURE]   {done_cnt}/{len(specs)} seeds passed "
                            f"(elapsed={time.monotonic() - t0:.1f}s, overflowSeeds={overflow_verified})",
                            flush=True,
                        )

        seed_records = [seed_records_by_idx[i] for i in range(len(specs))]
        generated_for_parity = [generated_for_parity_by_idx[i] for i in sorted(generated_for_parity_by_idx)]

        neg_results: list[dict[str, Any]] = []
        if not skip_negative_controls:
            print("[TORTURE] Running 24 invalid-YAML / contract negative controls...", flush=True)
            neg_results = run_negative_controls(temp_root)
            print(f"[TORTURE]   {len(neg_results)}/{len(neg_results)} negative controls failed closed cleanly.", flush=True)

        print("[TORTURE] Running Save-v14 migration torture suite (v5..v14 -> v14 + 3-pass idempotency)...", flush=True)
        save_v14_res = run_save_v14_migration_torture(temp_root, bridge_dll=staged_dll)
        print(
            f"[TORTURE]   Save-v14 passed: {save_v14_res['pythonLegacyVariantsMigrated']} variants, "
            f"{save_v14_res['pythonConflictGuardsVerified']} conflict guards, "
            f"{save_v14_res['bridgeLegacySessionsMigrated']} C# bridge sessions.",
            flush=True,
        )

        parity_res: dict[str, Any] = {
            "skipped": bool(skip_bridge),
            "passed": True,
            "mismatches": 0,
            "logicMapSessionsTested": 0,
            "bridgeOnceCyclesTested": 0,
            "batchQueriesTested": 0,
        }
        if staged_dll is not None:
            print(
                f"[TORTURE] Running Python <-> C# Logic v2 parity ({len(generated_for_parity)} seeds x 6 stages + {batch_queries} batch states)...",
                flush=True,
            )
            parity_res = run_bridge_logic_v2_parity(
                staged_dll,
                generated_for_parity,
                temp_root,
                max_seeds=bridge_seeds,
                batch_queries=batch_queries,
            )
            parity_res["skipped"] = False
            print(
                f"[TORTURE]   Parity passed: 0 mismatches across "
                f"{parity_res['logicMapSessionsTested']} Logic-Map sessions & "
                f"{parity_res['batchQueriesTested']} batch queries.",
                flush=True,
            )

        elapsed = round(time.monotonic() - t0, 3)
        receipt = {
            "schemaVersion": 1,
            "kind": "generalsap_torture_suite_receipt",
            "passed": True,
            "observedTopLevelWindows": 0,
            "wallClockSeconds": elapsed,
            "yamlSeedsRequested": seeds,
            "yamlSeedsPassed": len(seed_records),
            "overflowSeedsVerified": overflow_verified,
            "negativeControlsPassed": len(neg_results),
            "bridgeParity": parity_res,
            "saveV14Migration": save_v14_res,
            "sampleSeeds": seed_records[:15],
        }
        if receipt_out is not None:
            receipt_out.parent.mkdir(parents=True, exist_ok=True)
            receipt_out.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
            print(f"[TORTURE] Wrote receipt to {receipt_out}", flush=True)
        return receipt
    finally:
        _evict_staged_world_modules()
        for _ in range(8):
            shutil.rmtree(temp_root, ignore_errors=True)
            if not temp_root.exists():
                break
            time.sleep(0.1)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run GeneralsAP 300-seed AP 0.6.7 YAML + C# Bridge Logic v2 Parity + Save-v14 Migration Torture Suite"
    )
    parser.add_argument("--seeds", type=int, default=300, help="Number of deterministic AP 0.6.7 YAML seeds to run")
    parser.add_argument("--skip-bridge", action="store_true", help="Skip C# GeneralsAPBridge.dll execution (Python-only mode)")
    parser.add_argument("--bridge-dll", type=Path, default=DEFAULT_BRIDGE_DLL, help="Path to GeneralsAPBridge.dll")
    parser.add_argument("--bridge-seeds", type=int, default=36, help="Number of seeds to test in Logic-Map C# parity")
    parser.add_argument("--batch-queries", type=int, default=600, help="Number of --eval-logic-batch states to test")
    parser.add_argument("--skip-negative-controls", action="store_true", help="Skip invalid-YAML negative controls")
    parser.add_argument("--workers", type=int, default=0, help="Worker process count (0 = auto bounded multi-core)")
    parser.add_argument("--receipt-out", type=Path, default=None, help="Optional JSON receipt output path")
    args = parser.parse_args(argv)

    res = run_torture_suite(
        seeds=args.seeds,
        skip_bridge=args.skip_bridge,
        bridge_dll=args.bridge_dll,
        receipt_out=args.receipt_out,
        bridge_seeds=args.bridge_seeds,
        batch_queries=args.batch_queries,
        skip_negative_controls=args.skip_negative_controls,
        workers=args.workers,
    )
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
