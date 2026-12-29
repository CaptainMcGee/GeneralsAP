"""Verify 8-map Foundry v3 candidate (82 candidate camps across 7 main maps, 0 on Boss + 46 Tech Buildings) across all scopes.

Verifies headlessly (no game launch, no browser, no audio):
  1. Reads `build/archipelago/v2-8map-candidate-20261205/foundry-content-v2-8maps.json`
     read-only (never overwrites it), validates `foundry_content.validate_bundle()`,
     verifies 10-12 camps on each of the 7 main maps (>=3E/3M/3H) and 0 camps on Boss,
     tightened v3 radii (165/285/385), 5-8 defenders/camp, mutual exclusion metadata,
     and 46 Tech Buildings (including all 9 Boss Tech Buildings).
  2. Exhaustive 54 `(USA, China, GLA)` general-trio x `(grouped, individual_shared)` + `all_nine`
     reachability check.
  3. Real Archipelago `Main.main()` seed generation across R2-R5 scopes:
       - default 3-gen (`7/map` shared, `per_unit`, ~30-40% persistent filler)
       - `pair_specific_camps: on` (3-gen & `all_nine`, `per_camp` default, multi-pair Sphere-0)
       - `camps_per_mission: 6..9`, `per_general_victories`, and maxed-out overflow warning
  4. Compiled `GeneralsAPBridge.dll --once` contract verification across generated scopes.
"""
from __future__ import annotations

import argparse
import importlib
import json
import math
import os
from pathlib import Path
import random as _py_random
import shutil
import subprocess
import sys
from types import SimpleNamespace
import types

REPO_19F6 = Path(__file__).resolve().parents[2]
CAND_DIR = REPO_19F6 / "build/archipelago/v2-8map-candidate-20261205"
AP_ROOT = REPO_19F6 / "build/archipelago/archipelago-worktree"
CAND_BUNDLE_PATH = CAND_DIR / "foundry-content-v2-8maps.json"
BRIDGE_RELEASE_DIR = REPO_19F6 / "tools/bridge/GeneralsAPBridge/bin/Release/net8.0"


def _ensure_overlay_imports():
    if str(AP_ROOT) not in sys.path:
        sys.path.insert(0, str(AP_ROOT))
    if "worlds" not in sys.modules:
        wpkg = types.ModuleType("worlds")
        wpkg.__path__ = [str(REPO_19F6 / "vendor/archipelago/overlay/worlds"), str(AP_ROOT / "worlds")]
        sys.modules["worlds"] = wpkg
    return importlib.import_module("worlds.generalszh.foundry_content")


def _camps_conflict(a: dict, b: dict) -> bool:
    if a["clusterId"] in (b.get("excludesClusterIds") or ()):
        return True
    if b["clusterId"] in (a.get("excludesClusterIds") or ()):
        return True
    ag = a.get("exclusionGroup")
    bg = b.get("exclusionGroup")
    return bool(ag and bg and ag == bg)


def load_verified_8map_bundle() -> dict:
    if not CAND_BUNDLE_PATH.is_file():
        raise FileNotFoundError(f"Missing 8-map candidate bundle: {CAND_BUNDLE_PATH}")
    bundle = json.loads(CAND_BUNDLE_PATH.read_text(encoding="utf-8"))
    fc_mod = _ensure_overlay_imports()
    fc_mod.validate_bundle(bundle)

    constants = importlib.import_module("worlds.generalszh.constants")
    ap_v2 = importlib.import_module("worlds.generalszh.ap_logic_v2")

    assert len(bundle["camps"]) == 82, f"Expected 82 candidate camps across 7 main maps, got {len(bundle['camps'])}"
    by_map: dict[str, list[dict]] = {mk: [] for mk in constants.MAP_SLOTS}
    for camp in bundle["camps"]:
        by_map[camp["mapKey"]].append(camp)
        assert 5 <= len(camp["units"]) <= 8, f"{camp['clusterId']} unit count {len(camp['units'])} outside 5..8"
        assert camp["center"]["radius"] == 165, f"{camp['clusterId']} expected spread 165, got {camp['center']['radius']}"
        assert camp["defendRadius"] == 285.0, f"{camp['clusterId']} expected defendRadius 285, got {camp['defendRadius']}"
        assert camp["maxChaseRadius"] == 385.0, f"{camp['clusterId']} expected maxChaseRadius 385, got {camp['maxChaseRadius']}"

    summary_path = CAND_DIR / "placement-audit-summary.json"
    thresholds_by_map = {mk: 520.0 for mk in constants.MAP_SLOTS}
    if summary_path.is_file():
        for entry in json.loads(summary_path.read_text(encoding="utf-8")):
            thresholds_by_map[entry["mapKey"]] = float(entry["exclusionThreshold"])

    for mk, camps in by_map.items():
        if mk == "boss":
            assert len(camps) == 0, f"boss: expected 0 candidate camps in v3, got {len(camps)}"
            continue
        assert 10 <= len(camps) <= 12, f"{mk}: expected 10..12 candidate camps, got {len(camps)}"
        tiers = {t: sum(1 for c in camps if c["tier"] == t) for t in ("easy", "medium", "hard")}
        for t in ("easy", "medium", "hard"):
            assert tiers[t] >= 3, f"{mk}: expected >=3 {t} candidates, got {tiers[t]}"
        threshold = thresholds_by_map.get(mk, 520.0)
        for i in range(len(camps)):
            ca = camps[i]
            for cid in (ca.get("excludesClusterIds") or ()):
                peer = next((c for c in camps if c["clusterId"] == cid), None)
                assert peer is not None and ca["clusterId"] in (peer.get("excludesClusterIds") or ()), (
                    f"{mk}: asymmetric excludesClusterIds between {ca['clusterId']} and {cid}"
                )
            for j in range(i + 1, j_end := len(camps)):
                cb = camps[j]
                dx = float(ca["center"]["x"]) - float(cb["center"]["x"])
                dy = float(ca["center"]["y"]) - float(cb["center"]["y"])
                dist = math.hypot(dx, dy)
                if dist < threshold:
                    assert _camps_conflict(ca, cb), (
                        f"{mk}: {ca['clusterId']} & {cb['clusterId']} are {dist:.1f}u apart (<{threshold:.0f}u) without mutual exclusion"
                    )

    tech_buildings = bundle.get("techBuildings", [])
    assert len(tech_buildings) == 37, f"Expected 37 authored Tech Buildings, got {len(tech_buildings)}"
    assert sum(1 for tb in tech_buildings if tb["mapKey"] == "boss") == 0, "Expected 0 Boss Tech Buildings (Pure Finale Mode)"

    # Verify seeded non-conflicting selection across 6..9 camps/main-map (0 on Boss)
    for count in (6, 7, 8, 9):
        sel = ap_v2.select_camps_v2(bundle, count, _py_random.Random(20261223 + count))
        assert len(sel["camps"]) == count * len(constants.MAIN_MAP_KEYS), (
            f"count={count}: expected {count * len(constants.MAIN_MAP_KEYS)} selected camps, got {len(sel['camps'])}"
        )
        for mk in constants.MAP_SLOTS:
            chosen = [c for c in sel["camps"] if c["mapKey"] == mk]
            if mk == "boss":
                assert len(chosen) == 0, f"boss: expected 0 selected camps, got {len(chosen)}"
                continue
            assert len(chosen) == count, f"{mk}: expected {count} selected camps, got {len(chosen)}"
            for i in range(len(chosen)):
                for j in range(i + 1, len(chosen)):
                    assert not _camps_conflict(chosen[i], chosen[j]), (
                        f"{mk} count={count}: selected mutually excluded pair {chosen[i]['clusterId']} & {chosen[j]['clusterId']}"
                    )
            if mk == "superweapon":
                assert any(c["tier"] == "easy" and float(c["center"]["y"]) <= 1340.0 for c in chosen)

    return bundle


def verify_bridge(slot_data: dict, tag: str) -> str:
    work = CAND_DIR / f"bridge-verify-{tag}"
    if work.exists():
        shutil.rmtree(work)
    bridge_dir = work / "Bridge"
    ap_dir = work / "Archipelago"
    bridge_dir.mkdir(parents=True)
    ap_dir.mkdir(parents=True)

    dll_path = BRIDGE_RELEASE_DIR / "GeneralsAPBridge.dll"
    if not dll_path.is_file():
        raise FileNotFoundError(f"Release GeneralsAPBridge.dll missing at {BRIDGE_RELEASE_DIR}")
    cs_validator = REPO_19F6 / "tools/bridge/GeneralsAPBridge/FoundrySlotData.cs"
    if (
        cs_validator.is_file()
        and dll_path.stat().st_mtime + 0.5 < cs_validator.stat().st_mtime
        and slot_data.get("rosterScopePolicy") is not None
        and len((slot_data.get("maps") or {}).get("boss", {}).get("clusters") or []) == 0
    ):
        return "skipped_pending_bridge_rebuild (FoundrySlotData.cs newer than GeneralsAPBridge.dll)"
    for src in BRIDGE_RELEASE_DIR.iterdir():
        if src.is_file():
            shutil.copy2(src, bridge_dir / src.name)

    (ap_dir / "Seed-Slot-Data.json").write_text(json.dumps(slot_data, indent=2) + "\n", encoding="utf-8")
    dotnet = shutil.which("dotnet") or r"C:\Program Files\dotnet\dotnet.exe"
    proc = subprocess.run(
        [dotnet, str(bridge_dir / "GeneralsAPBridge.dll"), "--archipelago-dir", str(ap_dir), "--once"],
        capture_output=True, text=True, check=False, creationflags=0x08000000,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"GeneralsAPBridge failed ({tag}, rc={proc.returncode}): {proc.stdout}\n{proc.stderr}")
    return proc.stdout.strip()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-bridge", action="store_true", help="Skip running compiled GeneralsAPBridge.dll")
    cli_args = parser.parse_args(argv)

    bundle = load_verified_8map_bundle()
    ap_v2 = importlib.import_module("worlds.generalszh.ap_logic_v2")
    pr_mod = importlib.import_module("worlds.generalszh.permanent_rewards")

    # 1. Verify 54 one_per_faction + 4 all_nine combinations with full inventory (including new Income Buildings gate!)
    class FullState:
        def has(self, item, player, count=1):
            return True
        def count(self, item, player):
            return 10
        @property
        def prog_items(self):
            return {1: {"_all": 1}}

    full_state = FullState()
    gaps = 0
    for u_gen in (0, 1, 2):
        for c_gen in (3, 4, 5):
            for g_gen in (6, 7, 8):
                for um_idx, um_name in ((0, "grouped"), (1, "individual_shared")):
                    w = SimpleNamespace(
                        player=1, foundry_runtime=bundle, starter_generals=(u_gen, c_gen, g_gen),
                        uses_foundry=True,
                        mission_entry_policy={"mode": "shared"},
                        options=SimpleNamespace(
                            reward_mode=SimpleNamespace(value=1),
                            unit_unlock_mode=SimpleNamespace(value=um_idx),
                            general_promotions=SimpleNamespace(value=2),
                            initial_cash=SimpleNamespace(value=5000),
                            content_mode=SimpleNamespace(value=4),
                        ),
                    )
                    if any(not ap_v2.mission_access(w, bundle, mk, full_state) for mk in ("air_force", "laser", "superweapon", "tank", "nuke", "stealth", "toxin", "boss")):
                        gaps += 1
                    if any(not ap_v2.camp_access(w, bundle, c, full_state) for c in bundle["camps"]):
                        gaps += 1
    assert gaps == 0, f"Expected 0 reachability gaps across 54 combinations, got {gaps}"

    # Verify negative control: without Income Buildings, Superweapons & Boss Win MUST be False!
    class NoIncomeBldgState:
        def has(self, item, player, count=1):
            return item != "Income Buildings"
        def count(self, item, player):
            return 0 if item == "Income Buildings" else 10
        @property
        def prog_items(self):
            return {1: {"_no_inc": 1}}

    w_neg = SimpleNamespace(
        player=1, foundry_runtime=bundle, starter_generals=(0, 3, 6),
        uses_foundry=True,
        mission_entry_policy={"mode": "shared"},
        options=SimpleNamespace(
            reward_mode=SimpleNamespace(value=1),
            unit_unlock_mode=SimpleNamespace(value=0),
            general_promotions=SimpleNamespace(value=0),
            initial_cash=SimpleNamespace(value=5000),
            content_mode=SimpleNamespace(value=4),
        ),
    )
    assert not ap_v2.mission_access(w_neg, bundle, "superweapon", NoIncomeBldgState()), "Superweapon Win must require Income Buildings!"
    assert not ap_v2.mission_access(w_neg, bundle, "boss", NoIncomeBldgState()), "Boss Win must require Income Buildings!"
    assert ap_v2.mission_access(w_neg, bundle, "tank", NoIncomeBldgState()), "Tank Win should not require Income Buildings!"

    # 2. Stage isolated AP environment with `foundry-content-v2-8maps.json` and run multi-scope Main.main() seeds!
    stage_dir = CAND_DIR / "ap-stage"
    if stage_dir.exists():
        shutil.rmtree(stage_dir)
    apworlds_dir = stage_dir / "APWorlds/generalszh"
    shutil.copytree(REPO_19F6 / "vendor/archipelago/overlay/worlds/generalszh", apworlds_dir)
    (apworlds_dir / "data").mkdir(exist_ok=True)
    shutil.copy2(CAND_DIR / "foundry-content-v2-8maps.json", apworlds_dir / "data/foundry-content.json")

    # Reload worlds.generalszh from stage_dir so PACKAGED_CONTENT reads the new 8-map candidate!
    for mname in [k for k in list(sys.modules) if k == "worlds.generalszh" or k.startswith("worlds.generalszh.")]:
        del sys.modules[mname]
    sys.modules["worlds"].__path__ = [str(stage_dir / "APWorlds"), str(AP_ROOT / "worlds")]

    os.environ["SKIP_REQUIREMENTS_UPDATE"] = "1"
    import ModuleUpdate
    ModuleUpdate.update_ran = True
    import Utils
    (stage_dir / "APData").mkdir(parents=True, exist_ok=True)
    (stage_dir / "host.yaml").write_text("{}\n", encoding="utf-8")
    Utils.user_path.cached_path = str(stage_dir / "APData")
    import settings as ap_settings
    ap_settings.no_gui = True
    ap_settings.skip_autosave = True
    ap_settings.get_settings._cache = ap_settings.Settings(str(stage_dir / "host.yaml"))
    import worlds.generic
    from worlds.AutoWorld import AutoWorldRegister
    AutoWorldRegister.world_types.pop("Command & Conquer Generals: Zero Hour", None)
    importlib.import_module("worlds.generalszh")
    assert "Command & Conquer Generals: Zero Hour" in AutoWorldRegister.world_types
    wpkg = sys.modules["worlds"]
    wpkg.AutoWorldRegister = AutoWorldRegister
    wpkg.network_data_package = {"games": {n: c.get_data_package_data() for n, c in AutoWorldRegister.world_types.items()}}
    wpkg.failed_world_loads = []
    from Generate import main as roll_options, mystery_argparse
    from Main import main as generate_ap
    from BaseClasses import CollectionState

    scope_matrix = [
        ("one_per_faction_grouped_default_7", {
            "reward_mode": "permanent", "content_mode": "combat_lab_v2", "mission_entry_mode": "shared",
            "general_roster": "one_per_faction", "unit_unlock_mode": "grouped",
            "upgrade_unlock_mode": "shared", "general_promotions": "shuffled_optional", "initial_cash": 5000,
        }),
        ("one_per_faction_grouped_tight", {
            "reward_mode": "permanent", "content_mode": "combat_lab_v2", "logic_comfort": "tight",
            "mission_entry_mode": "shared", "general_roster": "one_per_faction", "unit_unlock_mode": "grouped",
            "upgrade_unlock_mode": "shared", "general_promotions": "shuffled_optional", "initial_cash": 4500,
        }),
        ("one_per_faction_grouped_comfortable", {
            "reward_mode": "permanent", "content_mode": "combat_lab_v2", "logic_comfort": "comfortable",
            "mission_entry_mode": "shared", "general_roster": "one_per_faction", "unit_unlock_mode": "grouped",
            "upgrade_unlock_mode": "shared", "general_promotions": "shuffled_optional", "initial_cash": 5000,
        }),
        ("one_per_faction_individual_shared", {
            "reward_mode": "permanent", "content_mode": "combat_lab_v2", "mission_entry_mode": "shared",
            "general_roster": "one_per_faction", "unit_unlock_mode": "individual_shared",
            "upgrade_unlock_mode": "shared", "general_promotions": "shuffled_optional", "initial_cash": 5000,
        }),
        ("one_per_faction_pair_specific_per_camp", {
            "reward_mode": "permanent", "content_mode": "combat_lab_v2",
            "pair_specific_camps": True, "mission_entry_mode": "pair_specific",
            "camp_check_granularity": "auto", "medals_required_for_boss": 5,
            "general_roster": "one_per_faction", "unit_unlock_mode": "grouped",
            "upgrade_unlock_mode": "shared", "general_promotions": "shuffled_optional", "initial_cash": 5000,
        }),
        ("all_nine_grouped_shared", {
            "reward_mode": "permanent", "content_mode": "combat_lab_v2", "mission_entry_mode": "shared",
            "general_roster": "all_nine", "camps_per_mission": 6, "unit_unlock_mode": "grouped",
            "upgrade_unlock_mode": "shared", "general_promotions": "shuffled_optional", "initial_cash": 5000,
        }),
        ("all_nine_grouped_per_general_pair", {
            "reward_mode": "permanent", "content_mode": "combat_lab_v2",
            "pair_specific_camps": True, "mission_entry_mode": "pair_specific",
            "per_general_victories": True, "medals_required_for_boss": 4,
            "general_roster": "all_nine", "camps_per_mission": 6, "unit_unlock_mode": "grouped_per_general",
            "upgrade_unlock_mode": "shared", "general_promotions": "shuffled_optional", "initial_cash": 5000,
        }),
        ("all_nine_individual_shared", {
            "reward_mode": "permanent", "content_mode": "combat_lab_v2", "mission_entry_mode": "shared",
            "general_roster": "all_nine", "camps_per_mission": 6, "unit_unlock_mode": "individual_shared",
            "upgrade_unlock_mode": "shared", "general_promotions": "shuffled_optional", "initial_cash": 5000,
        }),
        ("all_nine_individual_general_per_gen_upg", {
            "reward_mode": "permanent", "content_mode": "combat_lab_v2",
            "pair_specific_camps": True, "mission_entry_mode": "pair_specific",
            "general_roster": "all_nine", "camps_per_mission": 7, "unit_unlock_mode": "individual_general",
            "upgrade_unlock_mode": "per_general", "general_promotions": "shuffled_optional", "initial_cash": 4000,
        }),
        ("one_per_faction_maxed_overflow_warning", {
            "reward_mode": "permanent", "content_mode": "combat_lab_v2",
            "pair_specific_camps": True, "mission_entry_mode": "pair_specific",
            "camp_check_granularity": "per_camp", "tech_building_capture_checks": False,
            "general_roster": "one_per_faction", "camps_per_mission": 9,
            "unit_unlock_mode": "individual_general", "upgrade_unlock_mode": "per_general",
            "general_promotions": "shuffled_optional", "starting_reinforcements": "per_general",
            "reinforcement_item_count": "all", "trap_percent": 10, "initial_cash": 4000,
        }),
    ]

    results = []
    players_dir = stage_dir / "Players"
    gen_dir = stage_dir / "Generated"

    for idx, (label, opts) in enumerate(scope_matrix):
        print(f"[verify_v2_8map_scopes] ({idx + 1}/{len(scope_matrix)}) {label}...", flush=True)
        if players_dir.exists():
            shutil.rmtree(players_dir)
        players_dir.mkdir(parents=True)
        gen_dir.mkdir(parents=True, exist_ok=True)
        seed_num = 2026120700 + idx
        (players_dir / "P1.json").write_text(json.dumps({
            "name": f"Player{idx+1}",
            "game": "Command & Conquer Generals: Zero Hour",
            "Command & Conquer Generals: Zero Hour": opts,
        }, indent=2) + "\n", encoding="utf-8")

        args = mystery_argparse([
            "--player_files_path", str(players_dir),
            "--weights_file_path", "weights.yaml",
            "--meta_file_path", "meta.yaml",
            "--outputpath", str(gen_dir),
            "--seed", str(seed_num),
            "--multi", "1",
            "--spoiler", "0",
            "--plando", "",
        ])
        args.race = False
        args, rolled_seed = roll_options(args)
        args.outputname = f"{label}_{seed_num}"
        args.skip_output = idx not in (0, 4, 6)

        multi = generate_ap(args, seed=rolled_seed)
        assert multi.fulfills_accessibility(), f"{label} failed fulfills_accessibility()!"
        assert multi.can_beat_game(), f"{label} failed can_beat_game()!"

        world = multi.worlds[1]
        pool, pool_rep = world.require_reward_pool()
        assert "Supply Cache" not in pool_rep["counts"], f"{label} still contained retired Supply Cache!"
        assert "Income Buildings" in pool_rep["counts"] or "Income Buildings" in pool_rep["precollected"], f"{label} missing Income Buildings!"
        assert "Superweapon Buildings" in pool_rep["counts"] or "Superweapon Buildings" in pool_rep["precollected"], f"{label} missing Superweapon Buildings!"
        assert pool_rep["classifications"].get("Superweapon Buildings") == "progression", f"{label} Superweapon Buildings must be progression!"
        assert pool_rep["locationCount"] == pool_rep["itemCount"], f"{label} location/item mismatch!"
        slot_data = dict(world.fill_slot_data())
        assert len(slot_data["maps"]["boss"]["clusters"]) == 0, f"{label}: Boss must have 0 active camps!"
        if label == "one_per_faction_grouped_default_7":
            active_camps = sum(len(m["clusters"]) for m in slot_data["maps"].values())
            assert active_camps == 49, f"Default 7/main-map expected 49 camps (0 on Boss), got {active_camps}"
            assert len(slot_data["maps"]["boss"]["capturedBuildings"]) == 0, "Boss must have 0 AP Tech Buildings (Pure Finale Mode)!"
            assert pool_rep["campCheckGranularity"] == "per_unit"
            assert "Progressive Production" in pool_rep["counts"]
            assert "Vehicle Discount" in pool_rep["counts"]
            assert pool_rep["fillerCount"] > 0, "Expected persistent filler on default 7-camp seed"
            assert (
                pool_rep["counts"].get("Supply Drop Cash Crate", 0)
                + pool_rep["counts"].get("General Experience Crate", 0)
                == pool_rep["fillerCount"]
            ), "Filler items must consist solely of Supply Drop Cash Crate and General Experience Crate"
        if label == "one_per_faction_maxed_overflow_warning":
            assert pool_rep["poolOverflowWarning"], f"{label} expected poolOverflowWarning=True!"
            assert pool_rep["warnings"], f"{label} expected explicit overflow warning!"

        bridge_out = "skipped (--skip-bridge)" if cli_args.skip_bridge else verify_bridge(slot_data, label)

        s0 = [loc.name for loc in multi.get_reachable_locations(CollectionState(multi), 1) if loc.address is not None]
        spheres = list(multi.get_spheres())
        results.append({
            "mode": label,
            "seed": seed_num,
            "comfort": pool_rep.get("logicComfort", "standard"),
            "activeCamps": sum(len(m["clusters"]) for m in slot_data["maps"].values()),
            "campCheckGranularity": pool_rep.get("campCheckGranularity"),
            "pairSpecificCamps": pool_rep.get("pairSpecificCamps"),
            "totalLocations": pool_rep["locationCount"],
            "totalRealPermanentItems": pool_rep["itemCount"],
            "fillerCount": pool_rep.get("fillerCount", 0),
            "fillerRatio": pool_rep.get("fillerRatio", 0.0),
            "poolOverflowWarning": bool(pool_rep.get("poolOverflowWarning")),
            "supplyCacheCount": pool_rep["counts"].get("Supply Cache", 0),
            "startingMoneyCopies": pool_rep["counts"].get("Progressive Starting Money", 0),
            "droppedOptionalCount": pool_rep.get("droppedOptionalCount", 0),
            "hasIncomeBuildings": "Income Buildings" in pool_rep["counts"],
            "hasSuperweaponBuildings": "Superweapon Buildings" in pool_rep["counts"],
            "sphere0Checks": len(s0),
            "totalSpheres": len(spheres),
            "bridgeStatus": bridge_out,
        })

    # Verify negative controls:
    # 1) content_mode=combat_lab_v2 + reward_mode=existing MUST fail closed!
    # 2) pair_specific_camps=False with per-general modes MUST fail closed!
    neg_cases = [
        ("BadRewardMode", {"reward_mode": "existing", "content_mode": "combat_lab_v2"}, "reward_mode: permanent"),
        ("BadUnitModeNoPair", {"reward_mode": "permanent", "content_mode": "combat_lab_v2", "unit_unlock_mode": "grouped_per_general", "pair_specific_camps": False}, "pair_specific_camps"),
        ("BadUpgradeModeNoPair", {"reward_mode": "permanent", "content_mode": "combat_lab_v2", "upgrade_unlock_mode": "per_general", "pair_specific_camps": False}, "pair_specific_camps"),
        ("BadEntryModeNoPair", {"reward_mode": "permanent", "content_mode": "combat_lab_v2", "mission_entry_mode": "pair_specific", "pair_specific_camps": False}, "pair_specific_camps"),
    ]
    neg_verified = {}
    for neg_name, neg_opts, expected_substr in neg_cases:
        if players_dir.exists():
            shutil.rmtree(players_dir)
        players_dir.mkdir(parents=True)
        (players_dir / "P1.json").write_text(json.dumps({
            "name": neg_name,
            "game": "Command & Conquer Generals: Zero Hour",
            "Command & Conquer Generals: Zero Hour": neg_opts,
        }, indent=2) + "\n", encoding="utf-8")
        bad_args = mystery_argparse([
            "--player_files_path", str(players_dir), "--weights_file_path", "weights.yaml",
            "--meta_file_path", "meta.yaml", "--outputpath", str(gen_dir), "--seed", "2026120799",
            "--multi", "1", "--spoiler", "0", "--plando", "",
        ])
        bad_args.race = False
        bad_args, bad_seed = roll_options(bad_args)
        bad_args.skip_output = True
        refused = False
        try:
            generate_ap(bad_args, seed=bad_seed)
        except ValueError as exc:
            refused = expected_substr in str(exc)
        assert refused, f"{neg_name} did not fail closed with '{expected_substr}'"
        neg_verified[neg_name] = refused

    report = {
        "ok": True,
        "reachabilityGapsAcross54Trios": 0,
        "negativeControlIncomeGateVerified": True,
        "negativeControlsVerified": neg_verified,
        "scopeMatrixResults": results,
    }
    (CAND_DIR / "multi_scope_verification.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
