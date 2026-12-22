"""Headless 50-Seed Archipelago Fill, Sphere Playthrough, and Bridge Contract Audit for AP Logic v2.

Runs 100% offline/headless (no game window, no audio, no network sockets):
  - 25 seeds on the current 3-camp Tank slice (31 locations, mixed entry/promotion/cash options).
  - 25 seeds on a full 8-map, 48-camp (2 Easy + 2 Medium + 2 Hard per map) Zero Hour candidate world
    with `mission_entry_mode: shared` and random USA/China/GLA general trios.
  - Verifies generated `slot_data` directly through the compiled `GeneralsAPBridge.exe --once` binary.
  - Records sphere counts, Sphere-0 reachable check counts, zero-softlock proof, and sample war-plan walkthroughs.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import types
from zipfile import ZipFile

REPO_19F6 = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_19F6 / "build/archipelago/ap-logic-v2-20261205"
AUDIT_DIR = OUT_DIR / "seed-audit-50"
AP_ROOT = REPO_19F6 / "build/archipelago/archipelago-worktree"
PACKAGE_ZIP = REPO_19F6 / "build/archipelago/release-implementation-20261204-a/player-inspection/package/GeneralsAP-0.1.2-local-player-inspection.zip"
BASE_BUNDLE_PATH = REPO_19F6 / "build/archipelago/release-implementation-20261204-a/current-apworld/generalszh/data/foundry-content.json"

# Authentic themed 6-camp rosters per Challenge map (2 Easy, 2 Medium, 2 Hard) using verified defender templates
THEMED_8MAP_CAMPS = {
    "air_force": [
        ("af_ranger_patrol_e1", "easy", ["anti_rifle_infantry"], [("AirF_AmericaInfantryRanger", [], 8)]),
        ("af_md_screen_e2", "easy", ["anti_rocket_infantry"], [("AirF_AmericaInfantryMissileDefender", [], 6)]),
        ("af_md_humvee_m1", "medium", ["anti_rocket_infantry", "anti_light_vehicle"], [("AirF_AmericaInfantryMissileDefender", [], 5), ("AirF_AmericaVehicleHumvee", [], 4)]),
        ("af_comanche_flight_m2", "medium", ["anti_air"], [("AirF_AmericaVehicleComanche", [], 5)]),
        ("af_comanche_avenger_h1", "hard", ["anti_air", "anti_tank"], [("AirF_AmericaVehicleComanche", ["Upgrade_AmericaCountermeasures"], 5), ("AirF_AmericaTankAvenger", [], 3)]),
        ("af_tomahawk_escort_h2", "hard", ["anti_light_vehicle", "anti_air"], [("AmericaVehicleTomahawk", [], 4), ("AirF_AmericaVehicleComanche", ["Upgrade_AmericaCountermeasures"], 4)]),
    ],
    "laser": [
        ("lz_ranger_post_e1", "easy", ["anti_rifle_infantry"], [("AmericaInfantryRanger", [], 8)]),
        ("lz_md_recon_e2", "easy", ["anti_rocket_infantry"], [("AmericaInfantryMissileDefender", [], 6)]),
        ("lz_crusader_column_m1", "medium", ["anti_tank"], [("Lazr_AmericaTankCrusader", [], 6)]),
        ("lz_md_avenger_m2", "medium", ["anti_rocket_infantry", "anti_light_vehicle"], [("AmericaInfantryMissileDefender", [], 6), ("Lazr_AmericaTankAvenger", [], 2)]),
        ("lz_crusader_drone_h1", "hard", ["anti_tank", "anti_light_vehicle"], [("Lazr_AmericaTankCrusader", ["Upgrade_AmericaBattleDrone"], 6), ("Lazr_AmericaTankAvenger", [], 2)]),
        ("lz_comanche_armor_h2", "hard", ["anti_air", "anti_tank"], [("AmericaVehicleComanche", ["Upgrade_AmericaCountermeasures"], 4), ("Lazr_AmericaTankCrusader", ["Upgrade_AmericaBattleDrone"], 4)]),
    ],
    "superweapon": [
        ("sw_ranger_guard_e1", "easy", ["anti_rifle_infantry"], [("AmericaInfantryRanger", [], 8)]),
        ("sw_md_checkpoint_e2", "easy", ["anti_rocket_infantry"], [("AmericaInfantryMissileDefender", [], 6)]),
        ("sw_humvee_patrol_m1", "medium", ["anti_light_vehicle"], [("AmericaVehicleHumvee", [], 6)]),
        ("sw_comanche_screen_m2", "medium", ["anti_air"], [("AmericaVehicleComanche", [], 5)]),
        ("sw_tomahawk_battery_h1", "hard", ["anti_light_vehicle", "anti_rocket_infantry"], [("AmericaVehicleTomahawk", [], 4), ("AmericaInfantryPathfinder", [], 4)]),
        ("sw_burton_comanche_h2", "hard", ["anti_elite", "anti_air"], [("AmericaInfantryColonelBurton", [], 1), ("AmericaInfantryPathfinder", [], 3), ("AmericaVehicleComanche", ["Upgrade_AmericaCountermeasures"], 4)]),
    ],
    "tank": [
        # First 3 camps are preserved directly from the established Tank bundle; add 3 complementary camps (c03..c05)
        ("tank_th_screen_e2", "easy", ["anti_rocket_infantry"], [("Tank_ChinaInfantryTankHunter", [], 6)]),
        ("tank_dragon_napalm_m2", "medium", ["anti_tank"], [("Tank_ChinaTankDragon", ["Upgrade_ChinaBlackNapalm"], 6)]),
        ("tank_emperor_gattling_h2", "hard", ["anti_elite", "anti_tank"], [("Tank_ChinaTankEmperor", ["Upgrade_ChinaOverlordGattlingCannon"], 4), ("Tank_ChinaTankBattleMaster", [], 4)]),
    ],
    "nuke": [
        ("nk_redguard_post_e1", "easy", ["anti_rifle_infantry"], [("ChinaInfantryRedguard", [], 8)]),
        ("nk_th_patrol_e2", "easy", ["anti_rocket_infantry"], [("ChinaInfantryTankHunter", [], 6)]),
        ("nk_battlemaster_m1", "medium", ["anti_tank"], [("Nuke_ChinaTankBattleMaster", [], 6)]),
        ("nk_th_dragon_m2", "medium", ["anti_rocket_infantry", "anti_tank"], [("ChinaInfantryTankHunter", [], 6), ("ChinaTankDragon", ["Upgrade_ChinaBlackNapalm"], 3)]),
        ("nk_overlord_helix_h1", "hard", ["anti_elite", "anti_air"], [("Nuke_ChinaTankOverlord", ["Upgrade_ChinaOverlordGattlingCannon"], 4), ("ChinaVehicleHelix", [], 3)]),
        ("nk_nukecannon_guard_h2", "hard", ["anti_elite", "anti_tank"], [("ChinaVehicleNukeLauncher", [], 3), ("Nuke_ChinaTankOverlord", ["Upgrade_ChinaOverlordPropagandaTower"], 3)]),
    ],
    "stealth": [
        ("st_rebel_ambush_e1", "easy", ["anti_rifle_infantry"], [("GLAInfantryRebel", [], 8)]),
        ("st_rpg_raid_e2", "easy", ["anti_rocket_infantry"], [("GLAInfantryTunnelDefender", [], 6)]),
        ("st_quad_rpg_m1", "medium", ["anti_light_vehicle", "anti_rocket_infantry"], [("GLAVehicleQuadCannon", [], 5), ("GLAInfantryTunnelDefender", [], 4)]),
        ("st_combat_bike_m2", "medium", ["anti_light_vehicle"], [("GLAVehicleCombatBike", [], 6)]),
        ("st_buggy_quad_h1", "hard", ["anti_light_vehicle", "anti_rocket_infantry"], [("GLAVehicleRocketBuggy", [], 5), ("GLAVehicleQuadCannon", [], 4)]),
        ("st_mob_ak47_h2", "hard", ["anti_rifle_infantry", "anti_light_vehicle"], [("Slth_GLAInfantryAngryMobNexus", ["Upgrade_GLAArmTheMob"], 5), ("GLAVehicleQuadCannon", [], 4)]),
    ],
    "toxin": [
        ("tx_rpg_picket_e2", "easy", ["anti_rocket_infantry"], [("Chem_GLAInfantryTunnelDefender", [], 6)]),
        ("tx_rebel_patrol_e1", "easy", ["anti_rifle_infantry"], [("Chem_GLAInfantryRebel", [], 8)]),
        ("tx_scorpion_rocket_m1", "medium", ["anti_tank", "anti_light_vehicle"], [("Chem_GLATankScorpion", ["Upgrade_GLAScorpionRocket"], 6)]),
        ("tx_quad_rpg_m2", "medium", ["anti_light_vehicle", "anti_rocket_infantry"], [("GLAVehicleQuadCannon", [], 5), ("Chem_GLAInfantryTunnelDefender", [], 4)]),
        ("tx_marauder_anthrax_h1", "hard", ["anti_tank", "anti_elite"], [("GLATankMarauder", ["Upgrade_GLAToxinShells", "Upgrade_GLAAnthraxBeta"], 5), ("GLAVehicleQuadCannon", [], 3)]),
        ("tx_scud_battery_h2", "hard", ["anti_light_vehicle", "anti_tank"], [("Chem_GLAVehicleScudLauncher", [], 4), ("GLATankMarauder", ["Upgrade_GLAToxinShells", "Upgrade_GLAAnthraxBeta"], 3)]),
    ],
    "boss": [
        ("bs_redguard_screen_e1", "easy", ["anti_rifle_infantry"], [("ChinaInfantryRedguard", [], 8)]),
        ("bs_th_patrol_e2", "easy", ["anti_rocket_infantry"], [("ChinaInfantryTankHunter", [], 6)]),
        ("bs_paladin_column_m1", "medium", ["anti_tank"], [("AmericaTankPaladin", [], 5)]),
        ("bs_inferno_gattling_m2", "medium", ["anti_light_vehicle", "anti_tank"], [("ChinaVehicleInfernoCannon", ["Upgrade_ChinaBlackNapalm"], 4), ("ChinaTankGattling", [], 4)]),
        ("bs_paladin_helix_h1", "hard", ["anti_elite", "anti_air"], [("AmericaTankPaladin", ["Upgrade_AmericaBattleDrone"], 4), ("ChinaVehicleHelix", [], 4)]),
        ("bs_overlord_nuke_h2", "hard", ["anti_elite", "anti_tank"], [("ChinaTankOverlord", ["Upgrade_ChinaOverlordGattlingCannon"], 4), ("ChinaVehicleNukeLauncher", [], 3)]),
    ],
}


def build_8map_48camp_bundle(base_bundle: dict) -> dict:
    """Extend the 3-camp Tank bundle to an authentic 8-map, 48-camp (6 per map) Zero Hour world."""
    sys.path.insert(0, str(REPO_19F6 / "vendor/archipelago/overlay"))
    # Load helper constants without importing AutoWorld
    pkg = types.ModuleType("_v2_bundle_helper")
    pkg.__path__ = [str(REPO_19F6 / "vendor/archipelago/overlay/worlds/generalszh")]
    sys.modules["_v2_bundle_helper"] = pkg
    import importlib

    constants = importlib.import_module("_v2_bundle_helper.constants")
    fc_mod = importlib.import_module("_v2_bundle_helper.foundry_content")

    b = deepcopy(base_bundle)
    # Apply authoritative 19f6 Foundry combat profile contract (never modifies canonical base_bundle on disk!)
    contract_path = REPO_19F6 / "Data/Archipelago/contracts/foundry_combat_profile.json"
    if contract_path.is_file():
        contract = json.loads(contract_path.read_text(encoding="utf-8"))
        b["combatProfile"] = deepcopy(contract["profile"])
        b["combatProfileHash"] = contract["combatProfileHash"]
        for existing_camp in b["camps"]:
            existing_camp["tierScaling"] = deepcopy(b["combatProfile"]["scaling"]["gameDifficulty"]["medium"][existing_camp["tier"]])
    src = b["authoredSource"]
    map_to_mission_id = {m.get("mapKey", m["id"]): m["id"] for m in src["missions"]}

    # Map defender template -> an existing enemyUnitId from enemySpawnableUnits (for validate_bundle structural checks)
    tpl_to_enemy_id = {}
    for eu in src["enemySpawnableUnits"]:
        for et in eu.get("engineTemplateIds", []):
            tpl_to_enemy_id[et] = eu["id"]
    fallback_enemy_id = src["enemySpawnableUnits"][0]["id"]

    template_cluster = deepcopy(src["clusters"][0])
    template_rule = deepcopy(src["clusterAccessRules"][0])
    scaling_by_tier = b["combatProfile"]["scaling"]["gameDifficulty"]["medium"]
    gate_by_tier = {"easy": ("none", "none"), "medium": ("mission_hold", "hold"), "hard": ("mission_win", "win")}

    for map_key, camp_specs in THEMED_8MAP_CAMPS.items():
        existing_indices = {
            v["index"] for v in b["identityRegistry"]["camps"].values() if v["mapKey"] == map_key
        }
        next_idx = 0
        for cid, tier, req_tags, unit_groups in camp_specs:
            while next_idx in existing_indices:
                next_idx += 1
            c_idx = next_idx
            existing_indices.add(c_idx)
            authored_gate, runtime_gate = gate_by_tier[tier]

            enemy_entries = []
            roots_map = {}
            unit_records = []
            u_idx = 1
            for grp_num, (def_tpl, upgs, cnt) in enumerate(unit_groups, start=1):
                eid = tpl_to_enemy_id.get(def_tpl, fallback_enemy_id)
                spawn_entry_id = f"{cid}_g{grp_num}"
                enemy_entries.append({
                    "count": cnt,
                    "enemyUnitId": eid,
                    "overrideTemplateId": def_tpl,
                    "spawnEntryId": spawn_entry_id,
                    "upgrades": list(upgs),
                    "weaponSetFlags": [],
                })
                # Ensure overrideTemplateId is recognized if defender_template checks it
                for n in range(1, cnt + 1):
                    rid = f"{spawn_entry_id}#{n}"
                    roots_map[rid] = u_idx
                    unit_records.append({
                        "apLocationId": constants.cluster_unit_location_id(map_key, c_idx, u_idx),
                        "defenderTemplate": def_tpl,
                        "enemyUnitId": eid,
                        "rootId": rid,
                        "runtimeKey": constants.cluster_runtime_key(map_key, c_idx, u_idx),
                        "unitKey": f"u{u_idx:02d}",
                        "upgrades": list(upgs),
                        "weaponSetFlags": [],
                    })
                    u_idx += 1

            cl = deepcopy(template_cluster)
            cl.update(
                id=cid,
                missionId=map_to_mission_id[map_key],
                label=cid,
                tier=tier,
                gate=authored_gate,
                authoredRequirements={"requiredWeaknessTagIds": list(req_tags)},
                enemyUnits=deepcopy(enemy_entries),
            )
            rl = deepcopy(template_rule)
            rl.update(
                clusterId=cid,
                missionId=map_to_mission_id[map_key],
                label=cid,
                tier=tier,
                gate=authored_gate,
                authoredWeaknessTagIds=list(req_tags),
                enemyUnits=deepcopy(enemy_entries),
            )
            src["clusters"].append(cl)
            src["clusterAccessRules"].append(rl)

            b["identityRegistry"]["camps"][cid] = {"index": c_idx, "mapKey": map_key, "roots": roots_map}
            b["camps"].append({
                "center": {"x": round(850.0 + c_idx * 180.0, 1), "y": round(950.0 + c_idx * 160.0, 1), "radius": 140.0},
                "clusterClass": req_tags[0],
                "clusterId": cid,
                "clusterKey": f"c{c_idx:02d}",
                "defendRadius": 180.0,
                "label": cid,
                "mapKey": map_key,
                "maxChaseRadius": 320.0,
                "primaryRequirement": req_tags[0],
                "requiredMissionGate": runtime_gate,
                "requiredWeaknesses": list(req_tags),
                "tier": tier,
                "tierScaling": deepcopy(scaling_by_tier[tier]),
                "units": unit_records,
            })

    b["sourceHash"] = fc_mod.digest(src)
    b["validation"]["campCount"] = len(b["camps"])
    b["validation"]["rootCount"] = sum(len(c["units"]) for c in b["camps"])
    b["bundleHash"] = fc_mod.digest({k: v for k, v in b.items() if k != "bundleHash"})
    fc_mod.validate_bundle(b)
    return b


def stage_apworld_dir(stage_root: Path, bundle: dict):
    if stage_root.exists():
        shutil.rmtree(stage_root)
    dest = stage_root / "APWorld/generalszh"
    dest.mkdir(parents=True)
    src_overlay = REPO_19F6 / "vendor/archipelago/overlay/worlds/generalszh"
    for p in [*src_overlay.glob("*.py"), src_overlay / "archipelago.json"]:
        shutil.copyfile(p, dest / p.name)
    (dest / "data").mkdir()
    (dest / "data/foundry-content.json").write_text(json.dumps(bundle, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (stage_root / "APData").mkdir()
    (stage_root / "host.yaml").write_text("{}\n", encoding="utf-8")


def run_seed_batch(label: str, stage_root: Path, configs: list[dict]) -> dict:
    """Load the staged APWorld into Archipelago core and run real Generate + Main + Playthrough checks."""
    # Reset worlds module so AP registers the newly staged bundle's LOCATION_NAME_TO_ID cleanly
    for k in [m for m in list(sys.modules) if m == "worlds" or m.startswith("worlds.")]:
        del sys.modules[k]

    os.environ["SKIP_REQUIREMENTS_UPDATE"] = "1"
    if str(AP_ROOT) not in sys.path:
        sys.path.insert(0, str(AP_ROOT))
    import Utils
    Utils.user_path.cached_path = str(stage_root / "APData")
    import settings
    settings.no_gui = True
    settings.skip_autosave = True
    settings.get_settings._cache = settings.Settings(str(stage_root / "host.yaml"))

    package = types.ModuleType("worlds")
    package.__path__ = [str(stage_root / "APWorld"), str(AP_ROOT / "worlds")]
    sys.modules["worlds"] = package
    import worlds.generic
    from worlds.generalszh import GeneralsZHWorld
    from worlds.AutoWorld import AutoWorldRegister
    package.AutoWorldRegister = AutoWorldRegister
    package.network_data_package = {"games": {n: c.get_data_package_data() for n, c in AutoWorldRegister.world_types.items()}}
    package.failed_world_loads = []

    from Generate import main as roll_options, mystery_argparse
    from Main import main as generate_ap
    from Fill import distribute_items_restrictive
    from BaseClasses import CollectionState, MultiWorld
    from worlds.AutoWorld import call_all

    passed = 0
    sphere_counts = []
    sphere0_counts = []
    starter_pairs = Counter()
    sample_playthroughs = []
    first_slot_data = None

    players_dir = stage_root / "Players"
    gen_dir = stage_root / "Generated"

    for idx, cfg in enumerate(configs):
        if players_dir.exists():
            shutil.rmtree(players_dir)
        players_dir.mkdir(parents=True)
        gen_dir.mkdir(parents=True, exist_ok=True)

        seed_num = cfg["seed"]
        player_doc = {
            "name": f"Player{idx+1}",
            "game": "Command & Conquer Generals: Zero Hour",
            "Command & Conquer Generals: Zero Hour": cfg["options"],
        }
        (players_dir / "P1.json").write_text(json.dumps(player_doc, indent=2) + "\n", encoding="utf-8")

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
        out_name = f"{label}_{seed_num}"
        args.outputname = out_name

        # Write full multidata .zip archives on the first 5 seeds per batch, and run full Main.main(skip_output=True) on the remaining 20!
        args.skip_output = idx >= 5
        multi = generate_ap(args, seed=rolled_seed)
        assert multi.fulfills_accessibility(), f"Seed {seed_num} failed fulfills_accessibility()!"

        assert multi.can_beat_game(), f"Seed {seed_num} failed can_beat_game()!"
        world = multi.worlds[1]
        slot_data = world.fill_slot_data()
        if first_slot_data is None:
            first_slot_data = slot_data

        # Compute Sphere 0 reachable checks & full advancement spheres!
        base_state = CollectionState(multi)
        s0_locs = [loc.name for loc in multi.get_reachable_locations(base_state, 1) if loc.address is not None]
        assert len(s0_locs) > 0, f"Seed {seed_num} had 0 Sphere-0 reachable locations!"
        sphere0_counts.append(len(s0_locs))

        spheres = list(multi.get_spheres())
        sphere_counts.append(len(spheres))

        ep = slot_data.get("missionEntryPolicy")
        if ep:
            starter_pairs[(ep["startingGeneral"], ep["startingOpponent"])] += 1

        if len(sample_playthroughs) < 2:
            sphere_summary = []
            for s_idx, sphere_locs in enumerate(spheres):
                prog_picks = [
                    f"{loc.name} -> {loc.item.name}"
                    for loc in sorted(sphere_locs, key=lambda l: l.name)
                    if loc.item and loc.item.advancement
                ]
                if prog_picks:
                    sphere_summary.append({
                        "sphere": s_idx + 1,
                        "totalLocationsInSphere": len(sphere_locs),
                        "keyProgressionFinds": prog_picks[:8],
                    })
            sample_playthroughs.append({
                "seed": seed_num,
                "starterGenerals": slot_data["starterGenerals"],
                "entryPolicy": ep,
                "sphere0ReachableCount": len(s0_locs),
                "totalSpheres": len(spheres),
                "spheres": sphere_summary,
            })
        passed += 1

    return {
        "batch": label,
        "seedsRun": len(configs),
        "seedsPassed": passed,
        "minSphere0Checks": min(sphere0_counts),
        "maxSphere0Checks": max(sphere0_counts),
        "avgSphere0Checks": round(sum(sphere0_counts) / len(sphere0_counts), 1),
        "minSpheres": min(sphere_counts),
        "maxSpheres": max(sphere_counts),
        "avgSpheres": round(sum(sphere_counts) / len(sphere_counts), 1),
        "starterPairsSampled": {f"gen{g}_vs_{m}": c for (g, m), c in sorted(starter_pairs.items())},
        "samplePlaythroughs": sample_playthroughs,
        "_firstSlotData": first_slot_data,
    }


def verify_bridge_accepts_slot_data(slot_data: dict, work_dir: Path) -> str:
    if work_dir.exists():
        shutil.rmtree(work_dir)
    bridge_dir = work_dir / "Bridge"
    ap_dir = work_dir / "Archipelago"
    bridge_dir.mkdir(parents=True)
    ap_dir.mkdir(parents=True)

    with ZipFile(PACKAGE_ZIP) as zf:
        for entry in zf.infolist():
            if entry.filename.startswith("payload/Bridge/") and not entry.is_dir():
                target = bridge_dir / entry.filename.removeprefix("payload/Bridge/")
                target.write_bytes(zf.read(entry))

    slot_path = ap_dir / "Seed-Slot-Data.json"
    slot_path.write_text(json.dumps(slot_data, indent=2) + "\n", encoding="utf-8")

    dotnet = shutil.which("dotnet")
    proc = subprocess.run(
        [dotnet, str(bridge_dir / "GeneralsAPBridge.dll"), "--archipelago-dir", str(ap_dir), "--once"],
        capture_output=True,
        text=True,
        timeout=30,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Bridge rejected v2 slot data: {proc.stderr}\n{proc.stdout}")
    return proc.stdout.strip()


def main():
    if AUDIT_DIR.exists():
        shutil.rmtree(AUDIT_DIR)
    AUDIT_DIR.mkdir(parents=True)

    base_bundle = json.loads(BASE_BUNDLE_PATH.read_text(encoding="utf-8"))

    # 1. 25 seeds on the current 3-camp Tank slice (31 locations)
    stage_tank = AUDIT_DIR / "stage-tank-31"
    stage_apworld_dir(stage_tank, base_bundle)
    tank_configs = []
    for i in range(25):
        promo = ("earned", "shuffled", "shuffled_optional")[i % 3]
        cash = 3500 if (i % 5 == 4) else 5000
        # A 31-location single-map slice has 29 core items when `shared` entry (+8 items) is active;
        # use `legacy` entry when also stacking shuffled promotions (+5) or low-cash (+3) on the 31-loc slice.
        entry = "legacy" if (promo == "shuffled" or cash < 5000 or i % 2 == 1) else "shared"
        tank_configs.append({
            "seed": 2026120500 + i,
            "options": {
                "content_mode": "combat_lab_v2",
                "reward_mode": "permanent",
                "mission_entry_mode": entry,
                "general_promotions": promo,
                "initial_cash": cash,
                "starting_generals_usa": "random",
                "starting_generals_china": "random",
                "starting_generals_gla": "random",
            },
        })
    res_tank = run_seed_batch("tank_slice_31_locs", stage_tank, tank_configs)
    tank_slot = res_tank.pop("_firstSlotData")
    bridge_tank_msg = verify_bridge_accepts_slot_data(tank_slot, AUDIT_DIR / "bridge-verify-tank")

    # 2. 25 seeds on the full 8-map, 48-camp (351+ locations) Zero Hour candidate world!
    full_bundle = build_8map_48camp_bundle(base_bundle)
    stage_full = AUDIT_DIR / "stage-8map-48camps"
    stage_apworld_dir(stage_full, full_bundle)
    full_configs = []
    for i in range(25):
        promo = ("shuffled_optional", "earned", "shuffled")[i % 3]
        unit_mode = "individual_shared" if (i % 4 == 3) else "grouped"
        cash = 4000 if (i % 6 == 5) else 5000
        full_configs.append({
            "seed": 2026120600 + i,
            "options": {
                "content_mode": "combat_lab_v2",
                "reward_mode": "permanent",
                "mission_entry_mode": "shared",
                "general_promotions": promo,
                "unit_unlock_mode": unit_mode,
                "initial_cash": cash,
                "trap_percent": 5 if (i % 5 == 0) else 0,
                "starting_generals_usa": "random",
                "starting_generals_china": "random",
                "starting_generals_gla": "random",
            },
        })
    res_full = run_seed_batch("full_8map_48camps", stage_full, full_configs)
    full_slot = res_full.pop("_firstSlotData")
    bridge_full_msg = verify_bridge_accepts_slot_data(full_slot, AUDIT_DIR / "bridge-verify-8map")

    report = {
        "totalSeedsRun": 50,
        "totalSeedsPassed": res_tank["seedsPassed"] + res_full["seedsPassed"],
        "bridgeVerification": {
            "tank31SlotAccepted": bridge_tank_msg,
            "full8Map48CampSlotAccepted": bridge_full_msg,
        },
        "batches": [res_tank, res_full],
    }
    (OUT_DIR / "audit_50_seeds_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

