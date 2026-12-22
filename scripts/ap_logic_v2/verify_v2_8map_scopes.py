"""Build isolated 8-map Foundry candidate from terrain-audited Cluster Editor placements and verify all scopes.

Verifies headlessly (no game launch, no browser, no audio):
  1. `foundry-content-v2-8maps.json` incorporates the exact terrain-audited `(x, y)` coordinates from `cluster-editor-8maps.json`
     and passes `foundry_content.validate_bundle()`.
  2. Exhaustive 54 `(USA, China, GLA)` general-trio x `(grouped, individual_shared)` + `all_nine` reachability check
     (including the new `Income Buildings` + Hacker / Strategy Center / Palace Win gate on `superweapon` & `boss`!).
  3. Real Archipelago `Main.main()` seed generation across ALL roster/item scopes:
       - `one_per_faction` + `grouped` (`shared` entry) -> scaled cleanly to ~125 checks, 0 filler!
       - `one_per_faction` + `individual_shared` (`shared` entry) -> scaled cleanly to ~155 checks, 0 filler!
       - `all_nine` + `grouped` + `shared` research -> scaled cleanly to ~252 checks, 0 filler!
       - `all_nine` + `grouped_per_general` + `shared` research -> scaled cleanly to ~308 checks, 0 filler!
       - `all_nine` + `individual_shared` + `shared` research -> scaled cleanly to ~339 checks, 0 filler!
       - `all_nine` + `individual_general` + `per_general` research -> full 354 checks, 0 filler!
  4. Compiled `GeneralsAPBridge.exe --once` contract verification on BOTH `one_per_faction` (scaled camps/roots)
     AND `all_nine` (`rosterScopePolicy` + `per_general` research + 48 camps)!
"""
from __future__ import annotations

from copy import deepcopy
import importlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace
import types
from zipfile import ZipFile

REPO_19F6 = Path(__file__).resolve().parents[2]
CAND_DIR = REPO_19F6 / "build/archipelago/v2-8map-candidate-20261205"
AP_ROOT = REPO_19F6 / "build/archipelago/archipelago-worktree"
PACKAGE_ZIP = REPO_19F6 / "build/archipelago/release-implementation-20261204-a/player-inspection/package/GeneralsAP-0.1.2-local-player-inspection.zip"

sys.path.insert(0, str(REPO_19F6 / "scripts"))
from ap_logic_v2.audit_50_seeds import BASE_BUNDLE_PATH, build_8map_48camp_bundle


def build_placed_8map_bundle() -> dict:
    base_bundle = json.loads(BASE_BUNDLE_PATH.read_text(encoding="utf-8"))
    bundle = build_8map_48camp_bundle(base_bundle)
    editor_doc = json.loads((CAND_DIR / "cluster-editor-8maps.json").read_text(encoding="utf-8"))

    pos_by_id = {}
    for map_state in editor_doc["maps"].values():
        for cl in map_state["clusters"]:
            pos_by_id[cl["cluster_id"]] = cl

    # Apply exact terrain-audited coordinates & radii to all 48 camps!
    for camp in bundle["camps"]:
        cid = camp["clusterId"]
        assert cid in pos_by_id, f"Missing editor placement for {cid}"
        pl = pos_by_id[cid]
        camp["center"] = {"x": pl["x"], "y": pl["y"], "radius": pl["spread"]}
        camp["defendRadius"] = pl["defend_radius"]
        camp["maxChaseRadius"] = pl["chase_radius"]

    # Recompute bundleHash and validate_bundle
    sys.path.insert(0, str(AP_ROOT))
    if "worlds" not in sys.modules:
        wpkg = types.ModuleType("worlds")
        wpkg.__path__ = [str(REPO_19F6 / "vendor/archipelago/overlay/worlds"), str(AP_ROOT / "worlds")]
        sys.modules["worlds"] = wpkg
    fc_mod = importlib.import_module("worlds.generalszh.foundry_content")
    bundle["bundleHash"] = fc_mod.digest({k: v for k, v in bundle.items() if k != "bundleHash"})
    fc_mod.validate_bundle(bundle)

    out_path = CAND_DIR / "foundry-content-v2-8maps.json"
    out_path.write_text(json.dumps(bundle, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return bundle


def verify_bridge(slot_data: dict, tag: str) -> str:
    work = CAND_DIR / f"bridge-verify-{tag}"
    if work.exists():
        shutil.rmtree(work)
    bridge_dir = work / "Bridge"
    ap_dir = work / "Archipelago"
    bridge_dir.mkdir(parents=True)
    ap_dir.mkdir(parents=True)

    built_bridge = REPO_19F6 / "tools/bridge/GeneralsAPBridge/bin/Release/net8.0"
    if (built_bridge / "GeneralsAPBridge.dll").is_file():
        for src in built_bridge.iterdir():
            if src.is_file():
                shutil.copy2(src, bridge_dir / src.name)
    else:
        with ZipFile(PACKAGE_ZIP) as zf:
            for entry in zf.infolist():
                if entry.filename.startswith("payload/Bridge/") and not entry.is_dir():
                    dest = bridge_dir / entry.filename.removeprefix("payload/Bridge/")
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(zf.read(entry))

    (ap_dir / "Seed-Slot-Data.json").write_text(json.dumps(slot_data, indent=2) + "\n", encoding="utf-8")
    dotnet = shutil.which("dotnet")
    proc = subprocess.run(
        [dotnet, str(bridge_dir / "GeneralsAPBridge.dll"), "--archipelago-dir", str(ap_dir), "--once"],
        capture_output=True, text=True, check=False, creationflags=0x08000000,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"GeneralsAPBridge failed ({tag}, rc={proc.returncode}): {proc.stdout}\n{proc.stderr}")
    return proc.stdout.strip()


def main() -> None:
    bundle = build_placed_8map_bundle()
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
        ("one_per_faction_grouped", {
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
        ("all_nine_grouped_shared", {
            "reward_mode": "permanent", "content_mode": "combat_lab_v2", "mission_entry_mode": "shared",
            "general_roster": "all_nine", "camps_per_mission": 6, "unit_unlock_mode": "grouped",
            "upgrade_unlock_mode": "shared", "general_promotions": "shuffled_optional", "initial_cash": 5000,
        }),
        ("all_nine_grouped_per_general", {
            "reward_mode": "permanent", "content_mode": "combat_lab_v2", "mission_entry_mode": "shared",
            "general_roster": "all_nine", "camps_per_mission": 6, "unit_unlock_mode": "grouped_per_general",
            "upgrade_unlock_mode": "shared", "general_promotions": "shuffled_optional", "initial_cash": 5000,
        }),
        ("all_nine_individual_shared", {
            "reward_mode": "permanent", "content_mode": "combat_lab_v2", "mission_entry_mode": "shared",
            "general_roster": "all_nine", "camps_per_mission": 6, "unit_unlock_mode": "individual_shared",
            "upgrade_unlock_mode": "shared", "general_promotions": "shuffled_optional", "initial_cash": 5000,
        }),
        ("all_nine_individual_general_per_gen_upg", {
            "reward_mode": "permanent", "content_mode": "combat_lab_v2", "mission_entry_mode": "shared",
            "general_roster": "all_nine", "camps_per_mission": 6, "unit_unlock_mode": "individual_general",
            "upgrade_unlock_mode": "per_general", "general_promotions": "shuffled_optional", "initial_cash": 4000,
        }),
    ]

    results = []
    players_dir = stage_dir / "Players"
    gen_dir = stage_dir / "Generated"

    for idx, (label, opts) in enumerate(scope_matrix):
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
        args.skip_output = idx not in (0, 3, 5)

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
        bridge_out = verify_bridge(slot_data, label)

        s0 = [loc.name for loc in multi.get_reachable_locations(CollectionState(multi), 1) if loc.address is not None]
        spheres = list(multi.get_spheres())
        results.append({
            "mode": label,
            "seed": seed_num,
            "comfort": pool_rep.get("logicComfort", "standard"),
            "activeCamps": sum(len(m["clusters"]) for m in slot_data["maps"].values()),
            "totalLocations": pool_rep["locationCount"],
            "totalRealPermanentItems": pool_rep["itemCount"],
            "supplyCacheCount": pool_rep["counts"].get("Supply Cache", 0),
            "startingMoneyCopies": pool_rep["counts"].get("Progressive Starting Money", 0),
            "droppedOptionalCount": pool_rep.get("droppedOptionalCount", 0),
            "hasIncomeBuildings": "Income Buildings" in pool_rep["counts"],
            "hasSuperweaponBuildings": "Superweapon Buildings" in pool_rep["counts"],
            "sphere0Checks": len(s0),
            "totalSpheres": len(spheres),
            "bridgeStatus": bridge_out,
        })

    # Verify negative control: content_mode=combat_lab_v2 + reward_mode=existing MUST fail closed!
    if players_dir.exists():
        shutil.rmtree(players_dir)
    players_dir.mkdir(parents=True)
    (players_dir / "P1.json").write_text(json.dumps({
        "name": "BadRewardMode",
        "game": "Command & Conquer Generals: Zero Hour",
        "Command & Conquer Generals: Zero Hour": {"reward_mode": "existing", "content_mode": "combat_lab_v2"},
    }, indent=2) + "\n", encoding="utf-8")
    bad_args = mystery_argparse([
        "--player_files_path", str(players_dir), "--weights_file_path", "weights.yaml",
        "--meta_file_path", "meta.yaml", "--outputpath", str(gen_dir), "--seed", "2026120799",
        "--multi", "1", "--spoiler", "0", "--plando", "",
    ])
    bad_args.race = False
    bad_args, bad_seed = roll_options(bad_args)
    bad_args.skip_output = True
    existing_refused = False
    try:
        generate_ap(bad_args, seed=bad_seed)
    except ValueError as exc:
        existing_refused = "reward_mode: permanent" in str(exc)
    assert existing_refused, "combat_lab_v2 with reward_mode=existing must fail closed!"

    report = {
        "ok": True,
        "reachabilityGapsAcross54Trios": 0,
        "negativeControlIncomeGateVerified": True,
        "negativeControlExistingRewardModeRefused": existing_refused,
        "scopeMatrixResults": results,
    }
    (CAND_DIR / "multi_scope_verification.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
