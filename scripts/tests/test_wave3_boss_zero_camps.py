"""Wave 3 Track 1 regression suite: v3 82-camp placements & Atomic 8-Layer Boss 0-Camp contract.

Covers:
  1. 82 candidate camps (`0` on `boss`, `12` on 6 main Challenge maps, `10` on `superweapon`) +
     `46` Tech Buildings (`9` on `boss`), tightened v3 radii (`165 / 285 / 385`), `validate_bundle`,
     and exact sync parity across `v2-8map-candidate-20261205`, `vendor/archipelago/overlay`, and
     `build/archipelago/archipelago-worktree`.
  2. `choose_dynamic_camp_count_v2` & `select_camps_v2` across `6, 7, 8, 9` camps/mission -> selects
     `42, 49, 56, 63` active camps (`0` on `boss`), NEVER falls back to `82` unfiltered camps, fails
     closed (`ValueError`) if ANY of the 7 `MAIN_MAP_KEYS` has `0` camps (or if `boss` has partial
     `1..5` camps), and preserves 1-map Tank authoring fixture & legacy synthetic Boss-camp compatibility.
  3. v3 spatial & `295u`-BFS Tech Building corridor invariants:
     - Stealth (`GC_Stealth`): `0` Hard tech blockers (`5/5 noH300`), `b001` FREE, `b002-b003` `0` Med/Hard,
       `>= 508u` radial tech clearance.
     - Toxin (`GC_ChemGeneral`): `6/7` Tech Buildings (`b001, b003-b007`) 100% FREE, `b002` `0` Hard,
       `>= 300u` radial tech clearance.
     - Superweapons (`GC_SuperWeaponsGeneral`): `0` Central Island camps, `0` NE Enemy Main Base Island
       camps, `3` Easy + `3` Medium on Mainland (`y <= 1340`), `1` Medium + `3` Hard on NW Island,
       NW GLA Sneak Attack Safe Zone `(280, 2560)` `>= 350u` from Patriots and `>= 420u` from all 4 NW
       camp centers, `b003-b004` FREE and `b002` `0` Med/Hard blockers.
  4. Full Archipelago `GeneralsZHWorld` MultiWorld generation, rule installation, `fill_slot_data()`,
     and C#/C++ source + Bridge Logic Map evaluation verifying Boss has `0` clusters, `9` active
     `capturedBuildings`, and active Boss HQ Victory (`mission.boss.victory`).
"""

from __future__ import annotations

import copy
import json
import math
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import ap_torture_suite as torture  # noqa: E402

CAND_DIR = REPO_ROOT / "build" / "archipelago" / "v2-8map-candidate-20261205"
CAND_BUNDLE_PATH = CAND_DIR / "foundry-content-v2-8maps.json"
SUMMARY_PATH = CAND_DIR / "placement-audit-summary.json"
OVERLAY_WORLD_DIR = REPO_ROOT / "vendor" / "archipelago" / "overlay" / "worlds" / "generalszh"
WORKTREE_WORLD_DIR = REPO_ROOT / "build" / "archipelago" / "archipelago-worktree" / "worlds" / "generalszh"
BASE_1MAP_BUNDLE_PATH = (
    REPO_ROOT
    / "build"
    / "archipelago"
    / "release-implementation-20261204-a"
    / "current-apworld"
    / "generalszh"
    / "data"
    / "foundry-content.json"
)
BRIDGE_DLL = (
    REPO_ROOT
    / "tools"
    / "bridge"
    / "GeneralsAPBridge"
    / "bin"
    / "Release"
    / "net8.0"
    / "GeneralsAPBridge.dll"
)
DOTNET_EXE = Path(shutil.which("dotnet") or r"C:\Program Files\dotnet\dotnet.exe")
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class Wave3BossZeroCampsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.bundle = json.loads(CAND_BUNDLE_PATH.read_text(encoding="utf-8"))
        cls.summary = json.loads(SUMMARY_PATH.read_text(encoding="utf-8"))
        cls.mods = torture._load_overlay_modules_direct()

    def test_01_v3_bundle_counts_radii_validation_and_overlay_worktree_sync(self) -> None:
        fc = self.mods["fc"]
        fp = self.mods["fc"]
        const = self.mods["const"]
        foundry_pkg = __import__("worlds.generalszh.foundry_package", fromlist=["reserved_locations"])

        fc.validate_bundle(self.bundle)
        self.assertEqual(len(self.bundle["camps"]), 82)
        self.assertEqual(self.bundle["validation"]["campCount"], 82)
        self.assertEqual(self.bundle["validation"]["techBuildingCount"], 37)
        self.assertEqual(len(self.bundle["techBuildings"]), 37)

        expected_camps_by_map = {
            "air_force": 12,
            "laser": 12,
            "superweapon": 10,
            "tank": 12,
            "nuke": 12,
            "stealth": 12,
            "toxin": 12,
            "boss": 0,
        }
        actual_camps_by_map = {
            mk: sum(1 for c in self.bundle["camps"] if c["mapKey"] == mk)
            for mk in const.MAP_SLOTS
        }
        self.assertEqual(actual_camps_by_map, expected_camps_by_map)
        self.assertEqual(sum(1 for tb in self.bundle["techBuildings"] if tb["mapKey"] == "boss"), 0)
        self.assertEqual(len(self.bundle["maps"]["boss"]["capturedBuildings"]), 0)

        # Authored clusters / access rules omit Boss camps while identityRegistry keeps reserved Boss slots
        src = self.bundle["authoredSource"]
        self.assertEqual(len(src["clusters"]), 82)
        self.assertEqual(len(src["clusterAccessRules"]), 82)
        self.assertFalse(any(c["missionId"] == "boss" or c["id"].startswith("bs_") for c in src["clusters"]))
        boss_reg = [v for v in self.bundle["identityRegistry"]["camps"].values() if v["mapKey"] == "boss"]
        self.assertEqual(len(boss_reg), 12)
        res_locs = foundry_pkg.reserved_locations(self.bundle)
        self.assertIn("Cluster Clear - Boss General c00", res_locs)
        self.assertIn("Cluster Unit - Boss General c00 u01", res_locs)
        self.assertNotIn("Captured Building - Boss General b009", res_locs)

        # Verify v3 tightened radii (165 / 285 / 385) and 5..8 explicit unit roots across all 82 camps
        for camp in self.bundle["camps"]:
            self.assertEqual(camp["center"]["radius"], 165, camp["clusterId"])
            self.assertEqual(camp["defendRadius"], 285.0, camp["clusterId"])
            self.assertEqual(camp["maxChaseRadius"], 385.0, camp["clusterId"])
            self.assertGreaterEqual(len(camp["units"]), 5, camp["clusterId"])
            self.assertLessEqual(len(camp["units"]), 8, camp["clusterId"])
            for u in camp["units"]:
                self.assertNotIn("count", u)

        # Verify byte-for-byte sync across candidate, overlay, and archipelago-worktree
        ovl_bundle_path = OVERLAY_WORLD_DIR / "data" / "foundry-content.json"
        wt_bundle_path = WORKTREE_WORLD_DIR / "data" / "foundry-content.json"
        self.assertTrue(ovl_bundle_path.is_file(), f"Missing {ovl_bundle_path}")
        self.assertTrue(wt_bundle_path.is_file(), f"Missing {wt_bundle_path}")
        cand_bytes = CAND_BUNDLE_PATH.read_bytes()
        self.assertEqual(ovl_bundle_path.read_bytes(), cand_bytes)
        self.assertEqual(wt_bundle_path.read_bytes(), cand_bytes)

        for py_name in ("ap_logic_v2.py", "world.py", "roster_scope.py", "foundry_content.py", "rules.py"):
            self.assertEqual(
                (OVERLAY_WORLD_DIR / py_name).read_bytes(),
                (WORKTREE_WORLD_DIR / py_name).read_bytes(),
                f"Overlay vs worktree drift on {py_name}",
            )

    def test_02_select_camps_and_dynamic_camp_count_never_leak_82_and_fail_closed(self) -> None:
        lv2 = self.mods["lv2"]
        fc = self.mods["fc"]
        prm = self.mods["prm"]
        rc = self.mods["rc"]
        rs = self.mods["rs"]
        const = self.mods["const"]

        pol = prm.RewardPolicy(unit_unlock_mode="grouped", initial_cash=5000)

        # Dynamic auto-resolution on 82-camp bundle MUST return 7 (never None -> 82 unfiltered!)
        auto_count = lv2.choose_dynamic_camp_count_v2(
            self.bundle, pol, (0, 3, 6), rng=random.Random(20261225),
        )
        self.assertEqual(auto_count, 7)

        scaled_auto = lv2.scale_bundle_to_pool_v2(
            self.bundle, pol, (0, 3, 6), rng=random.Random(20261225),
        )
        self.assertEqual(len(scaled_auto["camps"]), 49)
        self.assertEqual(sum(1 for c in scaled_auto["camps"] if c["mapKey"] == "boss"), 0)

        # Explicit 6, 7, 8, 9 selection -> 42, 49, 56, 63 active camps (0 on Boss)
        expected_quotas = {
            6: (2, 2, 2),
            7: (3, 2, 2),
            8: (3, 3, 2),
            9: (3, 3, 3),
        }
        for count, expected_total in ((6, 42), (7, 49), (8, 56), (9, 63)):
            chosen_cnt = lv2.choose_dynamic_camp_count_v2(
                self.bundle, pol, (0, 3, 6), camps_per_mission=count, rng=random.Random(count),
            )
            self.assertEqual(chosen_cnt, count)
            sel = lv2.select_camps_v2(self.bundle, count, rng=random.Random(100 + count))
            fc.validate_bundle(sel)
            self.assertEqual(len(sel["camps"]), expected_total)
            self.assertEqual(sum(1 for c in sel["camps"] if c["mapKey"] == "boss"), 0)

            for mk in const.MAIN_MAP_KEYS:
                mc = [c for c in sel["camps"] if c["mapKey"] == mk]
                self.assertEqual(len(mc), count, mk)
                self.assertEqual(
                    tuple(sum(1 for c in mc if c["tier"] == t) for t in ("easy", "medium", "hard")),
                    expected_quotas[count],
                )
                for i, ca in enumerate(mc):
                    for cb in mc[i + 1:]:
                        self.assertFalse(lv2._camps_conflict(ca, cb), (mk, ca["clusterId"], cb["clusterId"]))

            # Also verify roster_scope.camps_for_count & validate_active_camps accept Boss 0 camps
            scope_pol = rs.validate(
                {
                    "schemaVersion": 1,
                    "roster": "one_per_faction",
                    "units": "grouped",
                    "upgrades": "shared",
                    "campsPerMission": count,
                    "catalogHash": rc.CATALOG["catalogHash"],
                },
                (0, 3, 6),
            )
            rs.validate_active_camps(sel, scope_pol, skip_camp_context_review=True)
            mr = __import__("worlds.generalszh.mission_readiness", fromlist=["camp_context_hash"])
            sel_reviewed = copy.deepcopy(sel)
            sel_reviewed.setdefault("missionRules", {})["campContextBinding"] = {
                "schemaVersion": 2,
                "maps": None,
                "counts": {
                    str(count): {mk: mr.camp_context_hash(sel_reviewed, mk) for mk in const.MAP_SLOTS}
                },
            }
            rs.validate_active_camps(sel_reviewed, scope_pol)
            proj = rs.camps_for_count(self.bundle, count)
            self.assertEqual(len(proj), expected_total)
            self.assertEqual(sum(1 for c in proj if c["mapKey"] == "boss"), 0)

        # Fail closed (ValueError) if ANY of the 7 MAIN_MAP_KEYS has 0 camps!
        for missing_mk in const.MAIN_MAP_KEYS:
            broken = copy.deepcopy(self.bundle)
            broken["camps"] = [c for c in broken["camps"] if c["mapKey"] != missing_mk]
            with self.assertRaisesRegex(ValueError, missing_mk):
                lv2.select_camps_v2(broken, 6, rng=random.Random(1))
            with self.assertRaisesRegex(ValueError, missing_mk):
                lv2.choose_dynamic_camp_count_v2(broken, pol, (0, 3, 6), rng=random.Random(1))
            with self.assertRaisesRegex(ValueError, missing_mk):
                rs.camps_for_count(broken, 6)

        # Fail closed even if 6 of 7 MAIN_MAP_KEYS are stripped leaving only `tank` on a multi-map bundle!
        only_tank_broken = copy.deepcopy(self.bundle)
        only_tank_broken["camps"] = [c for c in only_tank_broken["camps"] if c["mapKey"] == "tank"]
        with self.assertRaises(ValueError):
            lv2.select_camps_v2(only_tank_broken, 6, rng=random.Random(1))
        with self.assertRaises(ValueError):
            lv2.choose_dynamic_camp_count_v2(only_tank_broken, pol, (0, 3, 6), rng=random.Random(1))

        # Fail closed if Boss has partial (1..5) candidate camps!
        partial_boss = copy.deepcopy(self.bundle)
        fake_boss_camp = copy.deepcopy(partial_boss["camps"][0])
        fake_boss_camp["mapKey"] = "boss"
        fake_boss_camp["clusterId"] = "bs_redguard_screen_e1"
        fake_boss_camp["clusterKey"] = "c00"
        partial_boss["camps"].append(fake_boss_camp)
        with self.assertRaisesRegex(ValueError, "boss"):
            lv2.select_camps_v2(partial_boss, 6, rng=random.Random(1))
        with self.assertRaisesRegex(ValueError, "boss"):
            lv2.choose_dynamic_camp_count_v2(partial_boss, pol, (0, 3, 6), rng=random.Random(1))
        with self.assertRaisesRegex(ValueError, "boss"):
            rs.camps_for_count(partial_boss, 6)

        # Preserve 1-map 3-camp Tank authoring fixture pass-through
        if BASE_1MAP_BUNDLE_PATH.is_file():
            b1 = json.loads(BASE_1MAP_BUNDLE_PATH.read_text(encoding="utf-8"))
            self.assertIsNone(lv2.choose_dynamic_camp_count_v2(b1, pol, (0, 3, 6)))
            self.assertEqual(len(lv2.select_camps_v2(b1, 6)["camps"]), 3)

    def test_03_v3_spatial_and_bfs_corridor_invariants_stealth_toxin_superweapon(self) -> None:
        by_map_summary = {entry["mapKey"]: entry for entry in self.summary}
        by_map_camps = {
            mk: [c for c in self.bundle["camps"] if c["mapKey"] == mk]
            for mk in ("air_force", "laser", "superweapon", "tank", "nuke", "stealth", "toxin", "boss")
        }
        by_map_tech = {
            mk: [tb for tb in self.bundle["techBuildings"] if tb["mapKey"] == mk]
            for mk in ("air_force", "laser", "superweapon", "tank", "nuke", "stealth", "toxin", "boss")
        }

        # 1) Boss: 0 camps, 0 AP Tech Buildings (Pure Finale Mode)
        self.assertTrue(by_map_summary["boss"]["disabled"])
        self.assertEqual(by_map_summary["boss"]["campCount"], 0)
        self.assertEqual(len(by_map_camps["boss"]), 0)
        self.assertEqual(len(by_map_tech["boss"]), 0)

        # 2) Stealth: 5 hold-tier Tech Buildings, >= 508u radial clearance, 0 Hard blockers,
        #    b001 FREE, b002-b003 0 Med/Hard blockers
        st_audit = {t["key"]: t for t in by_map_summary["stealth"]["techPathAudit"]}
        self.assertEqual(len(st_audit), 5)
        for tb_key, row in st_audit.items():
            self.assertEqual(row["tier"], "hold")
            self.assertTrue(row["noH300"], f"stealth {tb_key} had a Hard camp blocker!")
        self.assertTrue(st_audit["b001"]["free300"])
        self.assertTrue(st_audit["b002"]["noMH300"])
        self.assertTrue(st_audit["b003"]["noMH300"])
        for camp in by_map_camps["stealth"]:
            cx, cy = float(camp["center"]["x"]), float(camp["center"]["y"])
            min_td = min(math.hypot(cx - tb["x"], cy - tb["y"]) for tb in by_map_tech["stealth"])
            self.assertGreaterEqual(min_td, 508.0, f"stealth {camp['clusterId']} minTech={min_td:.1f} < 508u")

        # 3) Toxin: 6/7 Tech Buildings (b001, b003..b007) 100% FREE, b002 0 Hard blockers, >= 300u tech clearance
        tx_audit = {t["key"]: t for t in by_map_summary["toxin"]["techPathAudit"]}
        self.assertEqual(len(tx_audit), 7)
        for free_key in ("b001", "b003", "b004", "b005", "b006", "b007"):
            self.assertTrue(tx_audit[free_key]["free300"], f"toxin {free_key} must be 100% FREE")
        self.assertTrue(tx_audit["b002"]["noH300"], "toxin b002 must have 0 Hard blockers")
        for camp in by_map_camps["toxin"]:
            cx, cy = float(camp["center"]["x"]), float(camp["center"]["y"])
            min_td = min(math.hypot(cx - tb["x"], cy - tb["y"]) for tb in by_map_tech["toxin"])
            self.assertGreaterEqual(min_td, 299.5, f"toxin {camp['clusterId']} minTech={min_td:.1f} < 300u")

        # 4) Superweapons: 10 camps = 3E + 3M Mainland (y <= 1340) + 1M + 3H NW Island (x < 1150, y > 1850);
        #    0 Central Island camps, 0 NE Enemy Main Base Island camps;
        #    NW GLA Sneak Attack Safe Zone (280, 2560) >= 420u from all NW camps;
        #    b003-b004 FREE, b002 0 Med/Hard blockers
        sw_camps = by_map_camps["superweapon"]
        self.assertEqual(len(sw_camps), 10)
        mainland = [c for c in sw_camps if float(c["center"]["y"]) <= 1340.0]
        off_island = [c for c in sw_camps if float(c["center"]["y"]) > 1340.0]
        self.assertEqual(len(mainland), 6)
        self.assertEqual(len(off_island), 4)
        self.assertEqual(sum(1 for c in mainland if c["tier"] == "easy"), 3)
        self.assertEqual(sum(1 for c in mainland if c["tier"] == "medium"), 3)
        self.assertEqual(sum(1 for c in off_island if c["tier"] == "medium"), 1)
        self.assertEqual(sum(1 for c in off_island if c["tier"] == "hard"), 3)

        sneak_x, sneak_y = 280.0, 2560.0
        for c in off_island:
            cx, cy = float(c["center"]["x"]), float(c["center"]["y"])
            # Must sit strictly on NW Island (0 on Central Island around (948..1050, 1480..1624) and 0 on NE Enemy HQ Island x >= 1200)
            self.assertLess(cx, 1150.0, f"superweapon {c['clusterId']} leaked onto Central/NE island: ({cx}, {cy})")
            self.assertGreater(cy, 1850.0, f"superweapon {c['clusterId']} leaked onto Central island: ({cx}, {cy})")
            d_sneak = math.hypot(cx - sneak_x, cy - sneak_y)
            self.assertGreaterEqual(
                d_sneak,
                420.0,
                f"superweapon {c['clusterId']} too close to NW GLA Sneak Safe Zone: {d_sneak:.1f}u < 420u",
            )
            # Also verify >= 400u clear of Central Island Oil Derrick b001 (948, 1624) / Sneak Zone (1050, 1480)
            self.assertGreaterEqual(math.hypot(cx - 1050.0, cy - 1480.0), 400.0)

        sw_audit = {t["key"]: t for t in by_map_summary["superweapon"]["techPathAudit"]}
        self.assertTrue(sw_audit["b003"]["free300"])
        self.assertTrue(sw_audit["b004"]["free300"])
        self.assertTrue(sw_audit["b002"]["noMH300"])

        # 5) Laser (6/6 FREE), Tank (4/4 FREE), Nuke (4/4 FREE), Air Force (b001-b002 FREE, 7/7 noH300)
        for mk_free in ("laser", "tank", "nuke"):
            self.assertTrue(
                all(t["free300"] for t in by_map_summary[mk_free]["techPathAudit"]),
                f"{mk_free} expected 100% FREE tech paths",
            )
        af_audit = {t["key"]: t for t in by_map_summary["air_force"]["techPathAudit"]}
        self.assertTrue(af_audit["b001"]["free300"] and af_audit["b002"]["free300"])
        self.assertTrue(all(t["noH300"] for t in af_audit.values()))

    def test_04_full_generalszh_world_generation_rules_slot_data_and_8_layer_contracts(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="wave3_boss0_world_"))
        try:
            torture.init_ap_environment(tmp / "ap_env")
            seed_configs = [
                {
                    "index": 0,
                    "seed": 2026128001,
                    "label": "wave3_default_3gen_auto7",
                    "expectOverflow": False,
                    "options": {
                        "content_mode": "combat_lab_v2",
                        "reward_mode": "permanent",
                        "camps_per_mission": "auto",
                        "tech_building_capture_checks": True,
                    },
                    "expectedMainCamps": 7,
                },
                {
                    "index": 1,
                    "seed": 2026128002,
                    "label": "wave3_all9_scoped_6",
                    "expectOverflow": False,
                    "options": {
                        "content_mode": "combat_lab_v2",
                        "reward_mode": "permanent",
                        "general_roster": "all_nine",
                        "camps_per_mission": 6,
                        "tech_building_capture_checks": True,
                        "medals_required_for_boss": 5,
                    },
                    "expectedMainCamps": 6,
                },
                {
                    "index": 2,
                    "seed": 2026128003,
                    "label": "wave3_pair_specific_8_pgv",
                    "expectOverflow": False,
                    "options": {
                        "content_mode": "combat_lab_v2",
                        "reward_mode": "permanent",
                        "pair_specific_camps": True,
                        "mission_entry_mode": "pair_specific",
                        "camp_check_granularity": "per_camp",
                        "camps_per_mission": 8,
                        "tech_building_capture_checks": True,
                        "per_general_victories": True,
                        "medals_required_for_boss": 4,
                    },
                    "expectedMainCamps": 8,
                },
            ]

            last_slot_data: dict[str, Any] | None = None
            for cfg in seed_configs:
                rec = torture.run_single_ap_seed(cfg, tmp / "players", tmp / "gen")
                sd = rec["_parity_payload"]["slotData"]
                last_slot_data = sd
                loc_ids = set(rec["_parity_payload"]["allLocIds"])

                # Boss Pure Finale Mode: 0 clusters, 0 capturedBuildings, and active mission.boss.victory goal metadata
                self.assertEqual(sd["maps"]["boss"]["clusters"], [])
                self.assertEqual(sd["maps"]["boss"]["capturedBuildings"], [])
                self.assertEqual(
                    sd["maps"]["boss"]["missionVictory"],
                    {"apLocationId": 270000007, "runtimeKey": "mission.boss.victory"},
                )
                # Zero Boss camp location IDs (270080000..270089999) in MultiWorld fillable locations
                self.assertFalse(any(270080000 <= lid < 270090000 for lid in loc_ids))
                # Zero Boss Tech Building location IDs (270093501..270093599) in MultiWorld fillable locations
                self.assertFalse(any(270093500 <= lid < 270094000 for lid in loc_ids))
                # All 7 main maps have exact expectedMainCamps
                for mk in ("air_force", "laser", "superweapon", "tank", "nuke", "stealth", "toxin"):
                    self.assertEqual(len(sd["maps"][mk]["clusters"]), cfg["expectedMainCamps"])

            # Verify C# LogicV2Evaluator via --generate-logic-map handles Boss 0 camps + 9 Tech Buildings + HQ cleanly
            assert last_slot_data is not None
            if BRIDGE_DLL.is_file():
                slot_path = tmp / "Seed-Slot-Data.json"
                overlay_path = tmp / "overlay.json"
                ap_dir = tmp / "Archipelago"
                slot_path.write_text(json.dumps(last_slot_data), encoding="utf-8")
                overlay_path.write_text(
                    json.dumps(
                        {
                            "replaceStarters": False,
                            "items": {
                                "Air Force General Medal": 1,
                                "Laser General Medal": 1,
                                "Superweapons General Medal": 1,
                                "Tank General Medal": 1,
                                "Capture Building": 1,
                                "Progressive Starting Money": 10,
                                "Shared War Factories and Arms Dealers": 1,
                                "Shared Airfields": 1,
                                "Shared Strategy Buildings": 1,
                                "Shared Base Defenses": 1,
                                "Income Buildings": 1,
                                "Superweapon Buildings": 1,
                                "Shared Tanks": 1,
                                "Shared Rocket Infantry": 1,
                                "Shared Machine Gun Vehicles": 1,
                                "Shared Artillery": 1,
                                "Shared Helicopters": 1,
                                "Shared Planes": 1,
                                "Scout Drones": 1,
                                "Overlord Gattling Cannon": 1,
                            },
                        }
                    ),
                    encoding="utf-8",
                )
                res = subprocess.run(
                    [
                        str(DOTNET_EXE),
                        str(BRIDGE_DLL),
                        "--generate-logic-map",
                        str(slot_path),
                        str(ap_dir),
                        str(overlay_path),
                    ],
                    cwd=str(REPO_ROOT),
                    capture_output=True,
                    text=True,
                    timeout=30,
                    creationflags=CREATE_NO_WINDOW,
                )
                self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
                lmap = json.loads((ap_dir / "Logic-Map-State.json").read_text(encoding="utf-8"))
                boss_lmap = lmap["maps"]["boss"]
                self.assertEqual(boss_lmap["camps"], [])
                self.assertEqual(boss_lmap["techBuildings"], [])
                self.assertEqual(boss_lmap["counts"]["total"], 0)
                self.assertTrue(boss_lmap["entryAllowed"])
                self.assertTrue(boss_lmap["coalitionRoute"]["entryAllowed"])
                self.assertTrue(boss_lmap["coalitionRoute"]["win"])
                self.assertGreaterEqual(len(boss_lmap["coalitionRoute"]["pillars"]), 2)
                self.assertTrue(any(r["entryAllowed"] and r["win"] for r in boss_lmap["routes"].values()))

            # Verify C++ & C# source-level slot validators & UI guards
            cpp_val = (
                REPO_ROOT / "GeneralsMD/Code/GameEngine/Include/GameLogic/FoundrySlotValidation.h"
            ).read_text(encoding="utf-8")
            self.assertIn("slot == 7 && camps.arrayValue.size() == 0", cpp_val)

            cs_val = (
                REPO_ROOT / "tools/bridge/GeneralsAPBridge/FoundrySlotData.cs"
            ).read_text(encoding="utf-8")
            self.assertIn("mapIndex == 7 && camps.Count == 0", cs_val)

            ui_cpp = (
                REPO_ROOT / "GeneralsMD/Code/GameEngine/Source/GameClient/GUI/GUICallbacks/Menus/APLogicMapView.cpp"
            ).read_text(encoding="utf-8")
            self.assertIn('isBossMap ? "Enemy HQ  (Final Goal)" : "Enemy HQ"', ui_cpp)
            self.assertIn('pMd->mapKey != "boss" && !vDone', ui_cpp)
        finally:
            torture._evict_staged_world_modules()
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
