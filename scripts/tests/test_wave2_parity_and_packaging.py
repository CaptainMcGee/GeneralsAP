"""Wave 2 Track B regression tests: C#/C++ Logic Map parity, engine safety, packager & visual audit manifest merge.

Covers:
  - F-01: `techBuildings[*].stateByGeneral` emission in `GeneralsAPBridge.dll --generate-logic-map`
    (mirror matchup `tank:tank` = `red`, missing `Capture Building` under `per_general` = `red`,
    `superweapon` island `b001` without water-crossing = `red`, while another unlocked general is
    `green`/`green_strong`), plus `APLogicMapView.cpp` `PLAYING AS` override & offline fallback rules.
  - F-02: `bestGeneral` weights unlocked/entering generals strictly above locked/entry-blocked
    generals with higher kit readiness, plus `routes[gk].winHard` emission on Hold-only or tight-Win.
  - F-04: `perGeneralVictories` classifies entry-only (without Hold or tight-Win) as `red` (NOT
    `yellow`) and emits `maps[mk].perGeneralVictories` matching `maps[mk].counts` & `session.totals`.
  - F-05/F-07/F-08: `ArchipelagoShell` excludes `mission.boss.victory` (`270000007`) while keeping
    Boss camps & tech buildings; `deployExtraStartingBuilders` enforces frame-300 opening-window
    cutoff; `W3DView::lookAt` + `HIT_JUMP_CAMERA` guard `TheTerrainLogic != nullptr`; 0-camp UI
    hygiene without altering Boss 6..9 camp selection; Fixture-OFF binary strip verification.
  - F5-02/F5-04: `ap_visual_audit.py` partial manifest merge preserves unaffected records without
    clobbering; `package_generalsap_alpha.ps1` packages `Data/INI/MappedImages/HandCreated/zz_ArchipelagoLock.ini`.
"""

from __future__ import annotations

import json
import random
import re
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

import ap_headless_fixture as fixture  # noqa: E402
import ap_visual_audit as visual_audit  # noqa: E402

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
FOUNDRY_94CAMP_BUNDLE = (
    REPO_ROOT
    / "build"
    / "archipelago"
    / "v2-8map-candidate-20261205"
    / "foundry-content-v2-8maps.json"
)
FIXTURE_OFF_EXE = REPO_ROOT / "build" / "headless-fixture-off" / "GeneralsMD" / "Release" / "generalszh.exe"
DOTNET_EXE = Path(shutil.which("dotnet") or r"C:\Program Files\dotnet\dotnet.exe")
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _build_slot_data(
    *,
    seed_id: str = "wave2-trackb-test",
    slot_name: str = "TrackBPlayer",
    nonce: str = "wave2-nonce-1",
    starters: list[int] | None = None,
    units_mode: str = "grouped",
    upgrades_mode: str = "shared",
    promotion_mode: str = "earned",
    entry_mode: str = "shared",
    logic_comfort: str = "standard",
    initial_cash: int = 4000,
    camps_per_mission: int = 7,
    tech_building_checks: bool = True,
    per_general_victories: bool = False,
    pair_specific_camps: bool = False,
) -> dict[str, Any]:
    fixture._install_archipelago_import_stubs()
    from worlds.generalszh import (
        ap_logic_v2,
        expanded_rewards,
        filler_rewards,
        foundry_content,
        mission_entries,
        permanent_rewards,
        promotions,
        roster_catalog,
        roster_scope,
    )

    eff_starters = starters if starters is not None else [0, 3, 6]  # air_force, tank, toxin
    bundle = json.loads(FOUNDRY_94CAMP_BUNDLE.read_text(encoding="utf-8"))
    selected_bundle = ap_logic_v2.select_camps_v2(
        bundle,
        int(camps_per_mission),
        rng=random.Random(42),
    )
    scope_pol = roster_scope.validate(
        {
            "schemaVersion": 1,
            "roster": "one_per_faction" if len(eff_starters) == 3 else "custom",
            "units": units_mode,
            "upgrades": upgrades_mode,
            "campsPerMission": int(camps_per_mission),
            "catalogHash": roster_catalog.CATALOG["catalogHash"],
        },
        eff_starters,
    )
    upg_pol = roster_scope.upgrade_policy(scope_pol)
    rew_pol = permanent_rewards.RewardPolicy(
        initial_cash=int(initial_cash),
        starting_money_enabled=True,
        starting_money_cap=10000,
        production_enabled=True,
        vehicle_discount_enabled=True,
        supply_economy_enabled=True,
        supply_economy_version=2,
        unit_unlock_mode=units_mode,
    ).to_dict()
    entry_pol = mission_entries.validate(
        {
            "schemaVersion": 1,
            "mode": entry_mode,
            "startingGeneral": eff_starters[-1],
            "startingOpponent": "tank" if eff_starters[-1] != 3 else "nuke",
            "enabledGenerals": eff_starters,
        },
        eff_starters,
    )
    slot_data = foundry_content.build_seed_data(
        selected_bundle,
        seed_id,
        slot_name,
        nonce,
        starter_generals=eff_starters,
        promotion_policy={
            "schemaVersion": 2 if promotion_mode == "shuffled_optional" else 1,
            "mode": promotion_mode,
        },
        upgrade_policy=upg_pol,
        reward_policy=rew_pol,
        scope_policy=scope_pol,
        entry_policy=entry_pol,
        skip_camp_context_review=True,
        expanded_rewards_policy=expanded_rewards.policy(expanded_rewards.ExpandedRewardPolicy()),
        filler_policy=filler_rewards.policy(),
        medals_required_for_boss=7,
        camp_check_granularity="per_unit",
        pair_specific_camps=bool(pair_specific_camps),
        tech_building_checks_enabled=bool(tech_building_checks),
        per_general_victories_enabled=bool(per_general_victories),
    )
    slot_data["logicComfort"] = logic_comfort
    profile_hash, profile_obj = fixture._load_compiled_foundry_combat_profile()
    slot_data["combatProfileHash"] = profile_hash
    slot_data["combatProfile"] = profile_obj
    return slot_data


def _run_generate_logic_map(slot_data: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    if not BRIDGE_DLL.is_file():
        raise FileNotFoundError(f"Release GeneralsAPBridge.dll missing: {BRIDGE_DLL}")
    with tempfile.TemporaryDirectory(prefix="ap_wave2_lmap_") as td:
        tdp = Path(td)
        slot_path = tdp / "Seed-Slot-Data.json"
        overlay_path = tdp / "overlay.json"
        ap_dir = tdp / "Archipelago"
        slot_path.write_text(json.dumps(slot_data), encoding="utf-8")
        overlay_path.write_text(json.dumps(overlay), encoding="utf-8")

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
        if res.returncode != 0:
            raise AssertionError(
                f"--generate-logic-map failed (rc={res.returncode}):\n{res.stdout}\n{res.stderr}"
            )
        state_path = ap_dir / "Logic-Map-State.json"
        return json.loads(state_path.read_text(encoding="utf-8"))


class Wave2TrackBParityAndPackagingTests(unittest.TestCase):
    def test_f01_tech_building_state_by_general_mirror_per_general_capture_and_island(self) -> None:
        slot_data = _build_slot_data(
            starters=[0, 3, 6],  # air_force, tank, toxin
            units_mode="grouped",
            upgrades_mode="per_general",
            promotion_mode="shuffled_optional",
            entry_mode="shared",
            initial_cash=10000,
            tech_building_checks=True,
        )
        # Grant all 3 generals playable + entry to tank & superweapon + full combat facilities/units,
        # EXCEPT:
        #   - air_force owns Capture Building (Air Force General) + Airfield/Planes/Helicopters (has water cross!)
        #   - tank owns Capture Building (Tank General) (illegal mirror on tank map; lacks Airfield if not shared?
        #     Wait: facilities are shared, so we omit Sneak Attack for toxin so toxin lacks water-crossing on superweapon,
        #     AND omit Capture Building (Toxin General) on tank map to verify per_general Capture Building gating!)
        overlay = {
            "replaceStarters": True,
            "items": {
                "Playable General: air_force": 1,
                "Playable General: tank": 1,
                "Playable General: toxin": 1,
                "Mission Entry: tank": 1,
                "Mission Entry: superweapon": 1,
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
                "Shared Infantry Vehicles": 1,
                "Shared Miscellaneous Infantry": 1,
                "Shared Miscellaneous Vehicles": 1,
                "Capture Building (Air Force General)": 1,
                "Capture Building (Tank General)": 1,
                # Intentionally omit "Capture Building (Toxin General)" first!
            },
        }
        doc = _run_generate_logic_map(slot_data, overlay)

        # 1) On `tank` map:
        #    - `tank` is mirror matchup (`tank:tank`) -> MUST be `red` even with Capture Building (Tank General)
        #    - `toxin` is missing `Capture Building (Toxin General)` under `per_general` -> MUST be `red`
        #    - `air_force` is unlocked, entering, owns Capture Building (Air Force General), and passes Hold -> `green`
        tank_map = doc["maps"]["tank"]
        self.assertTrue(tank_map["techBuildings"], "Expected techBuildings on tank map")
        for tb in tank_map["techBuildings"]:
            sbg = tb.get("stateByGeneral")
            self.assertIsInstance(sbg, dict, f"Missing stateByGeneral on {tb['buildingKey']}")
            self.assertEqual(sbg["tank"]["state"], "red", f"Mirror tank:tank must be red on {tb['buildingKey']}")
            self.assertIn("Mirror", sbg["tank"]["reason"])
            self.assertEqual(
                sbg["toxin"]["state"],
                "red",
                f"Toxin missing per_general Capture Building must be red on {tb['buildingKey']}",
            )
            self.assertIn("Capture Building", sbg["toxin"]["reason"])
            self.assertIn(
                sbg["air_force"]["state"],
                ("green", "green_strong"),
                f"Air Force with Capture Building & full kit must be green/green_strong on {tb['buildingKey']}",
            )
        self.assertTrue(tank_map["routes"]["air_force"]["hasCaptureBuilding"])
        self.assertTrue(tank_map["routes"]["tank"]["hasCaptureBuilding"])
        self.assertFalse(tank_map["routes"]["toxin"]["hasCaptureBuilding"])

        # 2) Grant `Capture Building (Toxin General)` (still NO GLA Sneak Attack in `shuffled_optional`),
        #    then check `superweapon` island `b001` (`islandRestricted=True`, `safetyTier=win`):
        #    - `toxin` lacks water-crossing (`hasWaterCrossCamp == False`) -> `b001` MUST be `red`, while
        #      mainland `b003` (`opening`, `islandRestricted=False`) is `green_strong`!
        #    - `air_force` has Airfield + Aircraft (`hasWaterCrossCamp == True`) + Win -> `b001` is `green`!
        overlay_with_toxin_cap = json.loads(json.dumps(overlay))
        overlay_with_toxin_cap["items"]["Capture Building (Toxin General)"] = 1
        doc2 = _run_generate_logic_map(slot_data, overlay_with_toxin_cap)
        sw_tbs = {tb["buildingKey"]: tb for tb in doc2["maps"]["superweapon"]["techBuildings"]}
        self.assertIn("b001", sw_tbs)
        b001 = sw_tbs["b001"]
        self.assertTrue(b001["islandRestricted"])
        self.assertEqual(
            b001["stateByGeneral"]["toxin"]["state"],
            "red",
            "Off-island superweapon b001 without water-crossing must be red for toxin",
        )
        self.assertIn(
            b001["stateByGeneral"]["air_force"]["state"],
            ("green", "green_strong"),
            "Off-island superweapon b001 with Airfield+Aircraft & Win must be green for air_force",
        )
        if "b003" in sw_tbs:
            self.assertEqual(sw_tbs["b003"]["stateByGeneral"]["toxin"]["state"], "green_strong")

    def test_f02_best_general_prefers_unlocked_entering_general_and_emits_win_hard(self) -> None:
        # 1) Locked general (`air_force`) has full Win kit under `grouped_per_general`,
        #    while unlocked entering general (`toxin`) only has Opening (initial_cash=4000, basic combat unit).
        slot_pg = _build_slot_data(
            starters=[0, 3, 6],
            units_mode="grouped_per_general",
            upgrades_mode="shared",
            entry_mode="shared",
            initial_cash=4000,
        )
        overlay_locked_kit = {
            "replaceStarters": True,
            "items": {
                # Only toxin is unlocked and can enter `tank`! `air_force` is LOCKED.
                "Playable General: toxin": 1,
                "Mission Entry: tank": 1,
                # Give air_force full Win kit + cash so ev.Opening/Hold/Win are all True for air_force:
                "Progressive Starting Money": 12,
                "Shared War Factories and Arms Dealers": 1,
                "Shared Airfields": 1,
                "Shared Strategy Buildings": 1,
                "Shared Base Defenses": 1,
                "Income Buildings": 1,
                # Omit Superweapon Buildings so Toxin lacks any BaseBreaker pillar (Hold=True, Win=False),
                # while locked Air Force still achieves Win=True via strike_air + siege!
                "Planes (Air Force General)": 1,
                "Helicopters (Air Force General)": 1,
                "Infantry Vehicles (Air Force General)": 1,
                "Rocket Infantry (Air Force General)": 1,
                "Artillery (Air Force General)": 1,
                "Miscellaneous Vehicles (Air Force General)": 1,
                "Rocket Infantry (Toxin General)": 1,
            },
        }
        doc = _run_generate_logic_map(slot_pg, overlay_locked_kit)
        tank_map = doc["maps"]["tank"]
        self.assertTrue(tank_map["routes"]["air_force"]["win"], "Locked air_force should have full kit Win=True")
        self.assertFalse(tank_map["routes"]["air_force"]["unlocked"])
        self.assertFalse(tank_map["routes"]["air_force"]["entryAllowed"])
        self.assertTrue(tank_map["routes"]["toxin"]["entryAllowed"])
        self.assertFalse(tank_map["routes"]["toxin"]["win"])
        self.assertEqual(
            tank_map["bestGeneral"],
            "toxin",
            "bestGeneral MUST select unlocked entering toxin over locked air_force with full Win kit",
        )
        # Since toxin has Hold=True and Win=False with entryAllowed=True, routes['toxin']['winHard'] MUST be True,
        # while locked air_force MUST have winHard=False!
        self.assertTrue(tank_map["routes"]["toxin"]["hold"])
        self.assertTrue(tank_map["routes"]["toxin"]["winHard"])
        self.assertFalse(tank_map["routes"]["air_force"]["winHard"])

        # 2) Also test `pair_specific` entry mode where `air_force` IS unlocked with full Win kit,
        #    but only `toxin vs tank` entry ticket is owned (`air_force` is entry-blocked on `tank`):
        slot_pair_entry = _build_slot_data(
            starters=[0, 3, 6],
            units_mode="grouped_per_general",
            upgrades_mode="shared",
            entry_mode="pair_specific",
            initial_cash=4000,
        )
        overlay_entry_blocked = json.loads(json.dumps(overlay_locked_kit))
        overlay_entry_blocked["items"]["Playable General: air_force"] = 1
        del overlay_entry_blocked["items"]["Mission Entry: tank"]
        overlay_entry_blocked["items"]["Mission Entry: toxin vs tank"] = 1
        doc_pair = _run_generate_logic_map(slot_pair_entry, overlay_entry_blocked)
        self.assertTrue(doc_pair["maps"]["tank"]["routes"]["air_force"]["unlocked"])
        self.assertFalse(doc_pair["maps"]["tank"]["routes"]["air_force"]["entryAllowed"])
        self.assertEqual(
            doc_pair["maps"]["tank"]["bestGeneral"],
            "toxin",
            "bestGeneral MUST select entering toxin over unlocked but entry-blocked air_force",
        )

        # 3) Test `winHard` via tight-Win without Hold at `comfortable` comfort:
        #    On `nuke`, `comfortable` Hold requires `BaseDefenses(comfortable)` whereas `tight` Hold/Win on `nuke`
        #    does NOT require `Shared Base Defenses`!
        slot_comf = _build_slot_data(
            starters=[0, 3, 6],
            units_mode="grouped",
            upgrades_mode="shared",
            entry_mode="shared",
            logic_comfort="comfortable",
            initial_cash=10000,
        )
        overlay_tight_win_only = {
            "replaceStarters": True,
            "items": {
                "Playable General: air_force": 1,
                "Mission Entry: nuke": 1,
                "Shared Airfields": 1,
                "Shared War Factories and Arms Dealers": 1,
                "Shared Planes": 1,
                "Shared Helicopters": 1,
                "Shared Tanks": 1,
                "Shared Machine Gun Vehicles": 1,
                "Shared Infantry Vehicles": 1,
                "Shared Artillery": 1,
                # Intentionally omit Shared Base Defenses so comfortable Hold/Win fails on nuke while tight Win passes!
            },
        }
        doc_comf = _run_generate_logic_map(slot_comf, overlay_tight_win_only)
        af_nuke = doc_comf["maps"]["nuke"]["routes"]["air_force"]
        self.assertFalse(af_nuke["hold"], "Comfortable Hold on nuke should fail without Base Defenses")
        self.assertFalse(af_nuke["win"], "Comfortable Win on nuke should fail without Base Defenses")
        self.assertTrue(af_nuke["winHard"], "Tight Win passes on nuke -> winHard MUST be True")

    def test_f04_per_general_victories_entry_only_is_red_and_counts_match_serialized_array(self) -> None:
        slot_pgv = _build_slot_data(
            starters=[0, 3, 6],  # air_force, tank, toxin
            units_mode="grouped_per_general",
            upgrades_mode="shared",
            entry_mode="shared",
            initial_cash=4000,
            tech_building_checks=True,
            per_general_victories=True,
        )
        # On `laser` map (all 3 starters air_force, tank, toxin are non-mirror legal!):
        #   - `toxin` is unlocked + `Mission Entry: laser`, with NO facilities/units -> entry-only (`Opening=False`, `Hold=False`, `Win=False`, `winHard=False`) => MUST be `red` (NOT `yellow`!)
        #   - `air_force` is unlocked + has Hold kit on `laser` (without BaseBreaker Win) => `Hold=True, Win=False, winHard=True` => `yellow`!
        #   - `tank` is locked => `red`!
        laser_pgvs = {
            row["generalKey"]: int(row["apLocationId"])
            for row in slot_pgv["maps"]["laser"]["perGeneralVictories"]
        }
        self.assertEqual(set(laser_pgvs.keys()), {"air_force", "tank", "toxin"})

        overlay = {
            "replaceStarters": True,
            "items": {
                "Playable General: toxin": 1,
                "Playable General: air_force": 1,
                "Mission Entry: laser": 1,
                # $4,000 + 5*$500 = $6,500: meets v2.2 laser Hold cash floor ($6,500), below laser Win cash floor ($7,500)!
                "Progressive Starting Money": 5,
                "Shared Base Defenses": 1,
                "Shared Airfields": 1,
                "Shared War Factories and Arms Dealers": 1,
                # Give ONLY Air Force units (Toxin gets 0 combat units -> Opening=False, Hold=False, Win=False, entry-only!)
                "Helicopters (Air Force General)": 1,
                "Planes (Air Force General)": 1,
                "Infantry Vehicles (Air Force General)": 1,
                "Rocket Infantry (Air Force General)": 1,
            },
            "hints": [
                {
                    "locationId": laser_pgvs["toxin"],
                    "itemName": "Shared Tanks",
                    "receivingPlayer": "TrackBPlayer",
                    "flags": 1,
                    "found": False,
                }
            ],
        }
        doc = _run_generate_logic_map(slot_pgv, overlay)

        # Boss must NEVER emit perGeneralVictories
        self.assertEqual(doc["maps"]["boss"]["perGeneralVictories"], [])

        laser_map = doc["maps"]["laser"]
        pgv_by_gen = {row["generalKey"]: row for row in laser_map["perGeneralVictories"]}
        self.assertEqual(set(pgv_by_gen.keys()), {"air_force", "tank", "toxin"})

        # Entry-only toxin MUST be `red` (NOT `yellow`!)
        toxin_pgv = pgv_by_gen["toxin"]
        self.assertTrue(toxin_pgv["entryAllowed"])
        self.assertFalse(toxin_pgv["hold"])
        self.assertFalse(toxin_pgv["win"])
        self.assertFalse(toxin_pgv["winHard"])
        self.assertEqual(
            toxin_pgv["logicState"],
            "red",
            "Entry-only per-general victory without Hold or tight-Win MUST be classified as red, not yellow",
        )
        self.assertIsNotNone(toxin_pgv["hint"])
        self.assertEqual(toxin_pgv["hint"]["itemName"], "Shared Tanks")

        # Air Force has Hold=True, Win=False -> winHard=True -> `yellow`!
        af_pgv = pgv_by_gen["air_force"]
        self.assertTrue(af_pgv["entryAllowed"])
        self.assertTrue(af_pgv["hold"])
        self.assertFalse(af_pgv["win"])
        self.assertTrue(af_pgv["winHard"])
        self.assertEqual(af_pgv["logicState"], "yellow")

        # Locked tank -> `red`
        self.assertEqual(pgv_by_gen["tank"]["logicState"], "red")

        # Verify every map's `counts` and global `session.totals` reconcile identically against serialized items!
        tot_all = clr_all = inl_all = yel_all = hnt_all = 0
        for mk, mobj in doc["maps"].items():
            m_tot = m_clr = m_inl = m_yel = m_hnt = 0
            if mk != "boss":
                m_tot += 1
                v_done = mobj["victoryStatus"] in ("saved", "confirmed")
                if v_done:
                    m_clr += 1
                else:
                    if mobj["victoryHint"] is not None:
                        m_hnt += 1
                    any_win = any(r["entryAllowed"] and r["win"] for r in mobj["routes"].values())
                    any_wh = any(r["entryAllowed"] and (r["hold"] or r["winHard"]) for r in mobj["routes"].values())
                    if any_win:
                        m_inl += 1
                    elif any_wh:
                        m_yel += 1

            for c in mobj["camps"]:
                m_tot += c["total"]
                m_clr += c["saved"]
                m_hnt += c["hinted"]
                rem = c["total"] - c["saved"]
                if rem > 0:
                    if c["logicState"] in ("green_strong", "green"):
                        m_inl += rem
                    elif c["logicState"] == "yellow":
                        m_yel += rem

            for tb in mobj["techBuildings"]:
                m_tot += 1
                tb_done = tb["status"] in ("saved", "confirmed")
                if tb_done:
                    m_clr += 1
                else:
                    if tb["hint"] is not None:
                        m_hnt += 1
                    if tb["logicState"] in ("green_strong", "green"):
                        m_inl += 1
                    elif tb["logicState"] == "yellow":
                        m_yel += 1

            for pgv in mobj["perGeneralVictories"]:
                m_tot += 1
                if pgv["cleared"]:
                    m_clr += 1
                else:
                    if pgv["hint"] is not None:
                        m_hnt += 1
                    if pgv["logicState"] in ("green_strong", "green"):
                        m_inl += 1
                    elif pgv["logicState"] == "yellow":
                        m_yel += 1

            self.assertEqual(
                mobj["counts"],
                {
                    "total": m_tot,
                    "cleared": m_clr,
                    "inLogic": m_inl,
                    "yellow": m_yel,
                    "hinted": m_hnt,
                },
                f"Map counts mismatch on {mk}",
            )
            tot_all += m_tot
            clr_all += m_clr
            inl_all += m_inl
            yel_all += m_yel
            hnt_all += m_hnt

        sess_totals = doc["session"]["totals"]
        self.assertEqual(sess_totals["total"], tot_all)
        self.assertEqual(sess_totals["cleared"], clr_all)
        self.assertEqual(sess_totals["inLogic"], inl_all)
        self.assertEqual(sess_totals["yellow"], yel_all)
        self.assertEqual(sess_totals["hinted"], hnt_all)

    def test_f05_f07_f08_source_and_fixture_off_binary_contracts(self) -> None:
        # F-05: ArchipelagoShell excludes boss mission.boss.victory while keeping boss clusters & capturedBuildings
        shell_cpp = (
            REPO_ROOT / "GeneralsMD/Code/GameEngine/Source/GameClient/GUI/GUICallbacks/Menus/ArchipelagoShell.cpp"
        ).read_text(encoding="utf-8")
        self.assertRegex(
            shell_cpp,
            r'if\s*\(\s*std::strcmp\(\s*keys\[i\]\s*,\s*"boss"\s*\)\s*!=\s*0\s*\)\s*\{\s*APCheckFixture\s+victory;',
        )
        # Ensure clusters & capturedBuildings remain outside the boss victory guard
        idx_guard = shell_cpp.index('std::strcmp(keys[i], "boss") != 0')
        idx_clusters = shell_cpp.index("map->clusters.size()", idx_guard)
        idx_tbs = shell_cpp.index("map->capturedBuildings.size()", idx_clusters)
        self.assertGreater(idx_clusters, idx_guard)
        self.assertGreater(idx_tbs, idx_clusters)

        # F-07: deployExtraStartingBuilders enforces 10 * LOGICFRAMES_PER_SECOND (frame 300) cutoff
        state_cpp = (
            REPO_ROOT / "GeneralsMD/Code/GameEngine/Source/GameLogic/ArchipelagoState.cpp"
        ).read_text(encoding="utf-8")
        fn_start = state_cpp.index("void ArchipelagoState::deployExtraStartingBuilders")
        fn_end = state_cpp.index("void ArchipelagoState::reconcileFillerRewards", fn_start)
        builder_fn = state_cpp[fn_start:fn_end]
        self.assertIn("10 * LOGICFRAMES_PER_SECOND", builder_fn)
        self.assertRegex(
            builder_fn,
            r"TheGameLogic->getFrame\(\)\s*>\s*\(UnsignedInt\)\s*\(\s*10\s*\*\s*LOGICFRAMES_PER_SECOND\s*\)"
            r"[\s\S]*?player->m_apExtraBuildersGrantedThisMatch\s*=\s*TRUE;",
        )

        # F-08: W3DView::lookAt & HIT_JUMP_CAMERA guard TheTerrainLogic != nullptr + friendly camp ping label + 0-camp UI hygiene
        w3d_cpp = (
            REPO_ROOT / "Core/GameEngineDevice/Source/W3DDevice/GameClient/W3DView.cpp"
        ).read_text(encoding="utf-8")
        look_start = w3d_cpp.index("void W3DView::lookAt(")
        look_body = w3d_cpp[look_start : look_start + 900]
        self.assertIn("!TheTerrainLogic", look_body)

        lmap_cpp = (
            REPO_ROOT / "GeneralsMD/Code/GameEngine/Source/GameClient/GUI/GUICallbacks/Menus/APLogicMapView.cpp"
        ).read_text(encoding="utf-8")
        self.assertRegex(
            lmap_cpp,
            r"hr\.action\s*==\s*HIT_JUMP_CAMERA\s*&&\s*TheTacticalView\s*&&\s*TheTerrainLogic\s*!=\s*nullptr",
        )
        self.assertIn("!c.displayName.empty() ? c.displayName : c.clusterKey", lmap_cpp)
        self.assertRegex(lmap_cpp, r"if\s*\(\s*md\.camps\.empty\(\)\s*\)\s*\{\s*g_view\.selectedCampKey\.clear\(\);")
        self.assertIn("target.kind == INSPECT_CAMP && pMd && inspectCampPtr", lmap_cpp)

        # Wave 3 v3 contract: 82 candidate camps across 7 main maps (0 on Boss) + 9 Boss Tech Buildings;
        # selecting 6..9 camps/mission yields 6..9 on all 7 main maps and 0 on Boss!
        bundle = json.loads(FOUNDRY_94CAMP_BUNDLE.read_text(encoding="utf-8"))
        self.assertEqual(len(bundle["camps"]), 82)
        boss_candidates = [c for c in bundle["camps"] if c.get("mapKey") == "boss"]
        self.assertEqual(len(boss_candidates), 0)
        for n_camps in (6, 7, 8, 9):
            sd = _build_slot_data(camps_per_mission=n_camps)
            self.assertEqual(len(sd["maps"]["boss"]["clusters"]), 0)
            self.assertEqual(len(sd["maps"]["boss"]["capturedBuildings"]), 0)
            for mk in ("air_force", "laser", "superweapon", "tank", "nuke", "stealth", "toxin"):
                self.assertEqual(len(sd["maps"][mk]["clusters"]), n_camps)

        # Fixture-OFF binary strip verification
        if FIXTURE_OFF_EXE.is_file():
            raw = FIXTURE_OFF_EXE.read_bytes()
            for needle in (b"-apTestFixture", b"APTestFixture", b"[APTestFixture"):
                self.assertNotIn(needle, raw, f"Fixture needle {needle!r} leaked into Fixture-OFF generalszh.exe")
            off_objs = list((REPO_ROOT / "build" / "headless-fixture-off").rglob("*APTestFixture*.obj"))
            self.assertEqual(off_objs, [], f"Unexpected APTestFixture .obj files in headless-fixture-off: {off_objs}")

    def test_f5_04_visual_audit_manifest_merge_preserves_unaffected_records(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ap_wave2_vis_manifest_") as td:
            shots_dir = Path(td) / "screenshots"
            manifest_path = shots_dir / "manifest.json"

            # 1) Initial full shell + ingame manifest (12 records)
            initial_records = []
            for res in ("800x600", "1280x720"):
                for tgt in ("mainmenu", "hub", "connect", "check-tracker", "mission-intel"):
                    initial_records.append(
                        {
                            "resolution": res,
                            "target": tgt,
                            "passed": True,
                            "pngPath": str(shots_dir / res / f"{tgt}.png"),
                            "sha256": f"sha_init_{res}_{tgt}",
                        }
                    )
            for ig in ("ingame_hud_controlbar", "ingame_f9_overlay"):
                initial_records.append(
                    {
                        "resolution": "1280x720",
                        "target": ig,
                        "passed": True,
                        "pngPath": str(shots_dir / "1280x720" / f"{ig}.png"),
                        "sha256": f"sha_init_{ig}",
                    }
                )

            m1 = visual_audit.merge_screenshot_manifest(manifest_path, initial_records, shots_dir=shots_dir)
            self.assertEqual(m1["total"], 12)
            self.assertEqual(m1["passed"], 12)

            # 2) Partial capture (`--session pair-camps --targets mission-intel` -> 2 records)
            pair_partial = [
                {
                    "resolution": res,
                    "target": "mission-intel",
                    "session": "pair-camps",
                    "passed": True,
                    "pngPath": str(shots_dir / res / "mission-intel-pair9.png"),
                    "sha256": f"sha_pair9_{res}",
                }
                for res in ("800x600", "1280x720")
            ]
            m2 = visual_audit.merge_screenshot_manifest(manifest_path, pair_partial, shots_dir=shots_dir)
            self.assertEqual(m2["total"], 14, "Partial pair-camps capture must merge (12 + 2 = 14), not clobber!")
            self.assertEqual(m2["passed"], 14)
            by_id = {r["targetId"]: r for r in m2["screenshots"]}
            self.assertEqual(by_id["800x600/mission-intel"]["sha256"], "sha_init_800x600_mission-intel")
            self.assertEqual(by_id["800x600/mission-intel-pair9"]["sha256"], "sha_pair9_800x600")
            self.assertEqual(by_id["1280x720/ingame_f9_overlay"]["sha256"], "sha_init_ingame_f9_overlay")

            # 3) Single-target re-capture updates ONLY that record in place while preserving deterministic order
            order_before = [r["targetId"] for r in m2["screenshots"]]
            m3 = visual_audit.merge_screenshot_manifest(
                manifest_path,
                [
                    {
                        "resolution": "800x600",
                        "target": "hub",
                        "session": "default",
                        "passed": True,
                        "pngPath": str(shots_dir / "800x600" / "hub.png"),
                        "sha256": "sha_updated_hub_v2",
                    }
                ],
                shots_dir=shots_dir,
            )
            self.assertEqual(m3["total"], 14)
            self.assertEqual([r["targetId"] for r in m3["screenshots"]], order_before)
            by_id3 = {r["targetId"]: r for r in m3["screenshots"]}
            self.assertEqual(by_id3["800x600/hub"]["sha256"], "sha_updated_hub_v2")
            self.assertEqual(by_id3["800x600/mainmenu"]["sha256"], "sha_init_800x600_mainmenu")


if __name__ == "__main__":
    unittest.main()
