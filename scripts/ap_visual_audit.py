#!/usr/bin/env python3
"""Phase 2 — Isolated Windowed Visual Audit & Screenshot Capture Runner.

Stages a clean Fixture-OFF Release runtime under `build/visual-audit/runtime/`
(never touching Matthew's real Documents folder, Steam install, or worktrees),
generates a genuine populated AP session via the real Release `GeneralsAPBridge.dll`
against a loopback mock AP server, and captures:
  - Shell / menu screens at 800x600 and 1280x720 via the engine's built-in
    `APShellReviewOpen.txt` + `TheDisplay->takeScreenShot()` hook.
  - In-game HUD (ControlBar padlock overlays) + F9 `APLogicMapOverlay` at 1280x720.
"""

from __future__ import annotations

import argparse
import copy
import ctypes
import ctypes.wintypes as wt
import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import ap_headless_fixture as fixture  # noqa: E402
import wnd_workbench as wnd_wb  # noqa: E402
from tests import test_live_bridge_multi_item_roundtrip as bridge_rt  # noqa: E402

VISUAL_ROOT = REPO_ROOT / "build" / "visual-audit"
VISUAL_RUNTIME_DIR = VISUAL_ROOT / "runtime"
VISUAL_WND_WORK = VISUAL_ROOT / "wnd_work"
VISUAL_SESSION_DIR = VISUAL_ROOT / "session_template"
VISUAL_SESSION_PAIR_DIR = VISUAL_ROOT / "session_template_pair_camps"
VISUAL_RUNS_DIR = VISUAL_ROOT / "runs"
VISUAL_SHOTS_DIR = VISUAL_ROOT / "screenshots"
FOUNDRY_94CAMP_BUNDLE = (
    REPO_ROOT / "build" / "archipelago" / "v2-8map-candidate-20261205" / "foundry-content-v2-8maps.json"
)

OFF_BUILD_DIR = REPO_ROOT / "build" / "headless-fixture-off"
SHELL_TARGETS: tuple[str, ...] = (
    "mainmenu",
    "hub",
    "connect",
    "check-tracker",
    "mission-intel",
)
LOGIC_TAB_TARGETS: tuple[str, ...] = (
    "logic-campaign",
    "logic-campaign-boss",
    "logic-items",
    "logic-hints",
)
SHELL_RESOLUTIONS: tuple[tuple[int, int], ...] = (
    (800, 600),
    (1280, 720),
    (2560, 1440),
)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _count_running_generals() -> list[dict[str, Any]]:
    res = subprocess.run(
        [
            "pwsh",
            "-NoProfile",
            "-Command",
            "Get-Process -Name generalszh,generals,game.dat -ErrorAction SilentlyContinue | Select-Object Id,ProcessName | ConvertTo-Json -Compress",
        ],
        capture_output=True,
        text=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    txt = res.stdout.strip()
    if not txt:
        return []
    parsed = json.loads(txt)
    return parsed if isinstance(parsed, list) else [parsed]


def _kill_proc_tree(proc: subprocess.Popen | None) -> None:
    if proc is None:
        return
    try:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5.0)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=3.0)
    except OSError:
        pass


def _copy_ui_assets(runtime_dir: Path) -> list[str]:
    copied: list[str] = []
    # MappedImages for lock overlay
    mapped_pairs = [
        (
            REPO_ROOT / "Data" / "INI" / "MappedImages" / "HandCreated" / "zz_ArchipelagoLock.ini",
            runtime_dir / "Data" / "INI" / "MappedImages" / "HandCreated" / "zz_ArchipelagoLock.ini",
        ),
        (
            REPO_ROOT / "Data" / "INI" / "MappedImages" / "HandCreated" / "HandCreatedMappedImages.INI",
            runtime_dir / "Data" / "INI" / "MappedImages" / "HandCreated" / "HandCreatedMappedImages.INI",
        ),
        (
            REPO_ROOT / "Data" / "INI" / "MappedImages" / "TextureSize_512" / "HandCreatedMappedImages.INI",
            runtime_dir / "Data" / "INI" / "MappedImages" / "TextureSize_512" / "HandCreatedMappedImages.INI",
        ),
    ]
    for src, dst in mapped_pairs:
        if src.is_file():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            copied.append(str(dst.relative_to(runtime_dir)))

    # Loose WindowTransitions.ini (adds the pause-menu "AP Logic Map (F9)" button to the QuitFull flash groups)
    wt_src = REPO_ROOT / "Data" / "INI" / "WindowTransitions.ini"
    if wt_src.is_file():
        wt_dst = runtime_dir / "Data" / "INI" / "WindowTransitions.ini"
        wt_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(wt_src, wt_dst)
        copied.append(str(wt_dst.relative_to(runtime_dir)))

    # APCampMarauder.ini if present from fixture runtime
    marauder_src = fixture.DEFAULT_RUNTIME_DIR / "Data" / "APCampMarauder.ini"
    if marauder_src.is_file():
        marauder_dst = runtime_dir / "Data" / "APCampMarauder.ini"
        if marauder_src.resolve() != marauder_dst.resolve():
            marauder_dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(marauder_src, marauder_dst)
            copied.append(str(marauder_dst.relative_to(runtime_dir)))

    ui_src = REPO_ROOT / "Data" / "Archipelago" / "UI"
    theme_src = ui_src / "ap_logic_map_theme.json"
    if theme_src.is_file():
        theme_dst = runtime_dir / "Data" / "Archipelago" / "UI" / "ap_logic_map_theme.json"
        theme_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(theme_src, theme_dst)
        copied.append(str(theme_dst.relative_to(runtime_dir)))

    maps_src = ui_src / "Maps"
    maps_ini = maps_src / "zz_ArchipelagoMaps.ini"
    if maps_ini.is_file():
        dst = runtime_dir / "Data" / "INI" / "MappedImages" / "HandCreated" / "zz_ArchipelagoMaps.ini"
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(maps_ini, dst)
        copied.append(str(dst.relative_to(runtime_dir)))

    art_dst = runtime_dir / "Art" / "Textures"
    art_dst.mkdir(parents=True, exist_ok=True)
    for tga in sorted(maps_src.glob("APMap_GC_*.tga")):
        shutil.copy2(tga, art_dst / tga.name)
        copied.append(f"Art/Textures/{tga.name}")

    geom_src = maps_src / "map_geometry.json"
    if geom_src.is_file():
        geom_dst = runtime_dir / "Data" / "Archipelago" / "UI" / "Maps" / "map_geometry.json"
        geom_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(geom_src, geom_dst)
        copied.append(str(geom_dst.relative_to(runtime_dir)))

    trans_src = REPO_ROOT / "Data" / "INI" / "WindowTransitions" / "zz_ArchipelagoTransitions.ini"
    if trans_src.is_file():
        trans_dst = runtime_dir / "Data" / "INI" / "WindowTransitions" / trans_src.name
        trans_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(trans_src, trans_dst)
        copied.append(str(trans_dst.relative_to(runtime_dir)))

    return copied


def _deploy_wnd_workbench(runtime_dir: Path) -> list[str]:
    window_big = runtime_dir / "WindowZH.big"
    if not window_big.is_file():
        raise FileNotFoundError(f"WindowZH.big missing in {runtime_dir}")

    src_root = VISUAL_WND_WORK / "source"
    ovr_root = VISUAL_WND_WORK / "override"
    data_root = VISUAL_WND_WORK / "runtime-data"
    if VISUAL_WND_WORK.exists():
        shutil.rmtree(VISUAL_WND_WORK)
    VISUAL_WND_WORK.mkdir(parents=True, exist_ok=True)

    working_set = wnd_wb.load_working_set(wnd_wb.DEFAULT_WORKING_SET)
    selected_paths = [entry["path"] for entry in working_set]
    wnd_wb.extract_selected_from_big(window_big, selected_paths, src_root, force=True)

    # Extract Zero Hour generals.csf from EnglishZH.big so ZH-only names (e.g. OBJECT:Avenger) resolve cleanly.
    zh_csf_root = VISUAL_WND_WORK / "zh_csf"
    zh_csf_path = wnd_wb.DEFAULT_CSF
    english_big = runtime_dir / "EnglishZH.big"
    if english_big.is_file():
        wnd_wb.extract_selected_from_big(english_big, ["Data/English/generals.csf"], zh_csf_root, force=True)
        extracted_csf = zh_csf_root / "Data" / "English" / "generals.csf"
        if extracted_csf.is_file():
            zh_csf_path = extracted_csf

    wnd_wb.compose_override_tree(
        source_root=src_root,
        override_root=ovr_root,
        runtime_data_root=data_root,
        recipe_path=wnd_wb.DEFAULT_PATCH_RECIPE,
        ap_wnd_root=wnd_wb.DEFAULT_AP_WND_ROOT,
        strings_path=wnd_wb.DEFAULT_AP_STRINGS,
        fixture_path=wnd_wb.DEFAULT_AP_FIXTURE,
        csf_path=zh_csf_path,
    )
    deployed = wnd_wb.deploy_override_tree(ovr_root, runtime_dir, data_root, force=True)
    return [str(p.relative_to(runtime_dir)) for p in deployed]


def _build_94camp_slot_data(
    *,
    seed_id: str,
    slot_name: str,
    nonce: str,
    camps_per_mission: int = 7,
    pair_specific_camps: bool = False,
    tech_building_checks: bool = True,
    foundry_seed: int = 0,
) -> dict[str, Any]:
    """Build a valid Foundry v3 slot-data payload from the 94-camp bundle (7-9 camps/map + Tech Buildings)."""
    if not FOUNDRY_94CAMP_BUNDLE.is_file():
        raise FileNotFoundError(f"94-camp Foundry bundle missing: {FOUNDRY_94CAMP_BUNDLE}")
    fixture._install_archipelago_import_stubs()
    from worlds.generalszh import (
        ap_logic_v2,
        expanded_rewards,
        filler_rewards,
        foundry_content,
        mission_entries,
        permanent_rewards,
        roster_catalog,
        roster_scope,
    )

    bundle = json.loads(FOUNDRY_94CAMP_BUNDLE.read_text(encoding="utf-8"))
    selected_bundle = ap_logic_v2.select_camps_v2(
        bundle,
        int(camps_per_mission),
        rng=random.Random(int(foundry_seed)),
    )
    starters = [0, 3, 6]  # Air Force, Tank, Toxin (one per faction)
    scope_pol = roster_scope.validate(
        {
            "schemaVersion": 1,
            "roster": "one_per_faction",
            "units": "grouped",
            "upgrades": "shared",
            "campsPerMission": int(camps_per_mission),
            "catalogHash": roster_catalog.CATALOG["catalogHash"],
        },
        starters,
    )
    upg_pol = roster_scope.upgrade_policy(scope_pol)
    rew_pol = permanent_rewards.RewardPolicy(
        initial_cash=4000,
        starting_money_enabled=True,
        starting_money_cap=6000,
        production_enabled=True,
        vehicle_discount_enabled=True,
        supply_economy_enabled=True,
        supply_economy_version=2,
        unit_unlock_mode="grouped",
    ).to_dict()
    if pair_specific_camps:
        entry_pol = mission_entries.validate(
            {
                "schemaVersion": 2,
                "mode": "shared",
                "startingGeneral": 0,
                "startingOpponent": "laser",
                "startingGenerals": [0, 3, 6],
                "startingPairs": [
                    {"general": 0, "opponent": "laser"},
                    {"general": 3, "opponent": "nuke"},
                    {"general": 6, "opponent": "tank"},
                ],
                "enabledGenerals": starters,
            },
            starters,
        )
    else:
        entry_pol = mission_entries.validate(
            {
                "schemaVersion": 1,
                "mode": "shared",
                "startingGeneral": 6,
                "startingOpponent": "tank",
                "enabledGenerals": starters,
            },
            starters,
        )
    exp_pol = expanded_rewards.policy(expanded_rewards.ExpandedRewardPolicy())
    fill_pol = filler_rewards.policy()
    granularity = "per_camp" if pair_specific_camps else "per_unit"

    slot_data = foundry_content.build_seed_data(
        selected_bundle,
        seed_id,
        slot_name,
        nonce,
        starter_generals=starters,
        promotion_policy={"schemaVersion": 1, "mode": "earned"},
        upgrade_policy=upg_pol,
        reward_policy=rew_pol,
        scope_policy=scope_pol,
        entry_policy=entry_pol,
        skip_camp_context_review=True,
        expanded_rewards_policy=exp_pol,
        filler_policy=fill_pol,
        medals_required_for_boss=7,
        camp_check_granularity=granularity,
        pair_specific_camps=bool(pair_specific_camps),
        tech_building_checks_enabled=bool(tech_building_checks),
        per_general_victories_enabled=False,
    )
    profile_hash, profile_obj = fixture._load_compiled_foundry_combat_profile()
    slot_data["combatProfileHash"] = profile_hash
    slot_data["combatProfile"] = profile_obj
    return slot_data


def _generate_populated_session(
    session_dir: Path,
    *,
    camps_per_mission: int = 7,
    pair_specific_camps: bool = False,
    tech_building_checks: bool = True,
    foundry_seed: int = 0,
    seed_suffix: str = "",
) -> dict[str, Any]:
    if not bridge_rt.BRIDGE_DLL.is_file():
        raise FileNotFoundError(f"Release Bridge DLL missing: {bridge_rt.BRIDGE_DLL}")

    slot_name = "FixturePlayer"
    seed_id = f"phase2-visual-audit-94camp{seed_suffix}"
    nonce = f"phase2-visual-audit-nonce{seed_suffix or '-1'}"
    slot_data = _build_94camp_slot_data(
        seed_id=seed_id,
        slot_name=slot_name,
        nonce=nonce,
        camps_per_mission=camps_per_mission,
        pair_specific_camps=pair_specific_camps,
        tech_building_checks=tech_building_checks,
        foundry_seed=foundry_seed,
    )

    tank_map = slot_data["maps"]["tank"]
    tank_camp0 = tank_map["clusters"][0]
    checked_locs: list[int] = []
    checked_keys: list[str] = []
    if pair_specific_camps:
        pc = (tank_camp0.get("pairChecks") or {}).get("toxin")
        if pc and "clearApLocationId" in pc:
            checked_locs.append(int(pc["clearApLocationId"]))
            checked_keys.append(str(pc["clearRuntimeKey"]))
    else:
        for u in tank_camp0["units"][:2]:
            checked_locs.append(int(u["apLocationId"]))
            checked_keys.append(str(u["runtimeKey"]))

    tank_tbs = tank_map.get("capturedBuildings") or []
    if tech_building_checks and tank_tbs:
        checked_locs.append(int(tank_tbs[0]["apLocationId"]))
        checked_keys.append(str(tank_tbs[0]["runtimeKey"]))

    # Mixed unlock state: War Factories + Tanks + unpaused Production/Vehicle Discount + 1 Victory Medal unlocked;
    # Airfields / Superweapons / Base Defenses remain locked for visual padlock inspection.
    received_batch = [
        [270190006, -2, 0, 1],  # Playable General: toxin
        [270190103, -2, 0, 1],  # Mission Entry: tank
        [270100009, 1001, 1, 1],  # Shared War Factories and Arms Dealers
        [270100002, 1002, 1, 1],  # Shared Tanks
        [270100006, 1003, 1, 1],  # Progressive Starting Money
        [270100007, 1004, 1, 1],  # Progressive Production (+25%)
        [270100402, 1005, 1, 1],  # Vehicle Discount (-5%)
        [270100407, 1006, 1, 1],  # Progressive Supply Income
        [270100408, 1007, 1, 1],  # Progressive Supply Reserve
        [270100321, 1008, 1, 1],  # Free Capture Building (for Tech Building checks)
        [270100100, 1009, 1, 1],  # Air Force General Medal (populates 1/7 medal socket + Boss Gate progress)
    ]

    # Build 3 real AP Hint entries on unchecked locations so MAP & HINTS tabs show genuine AP hints via Bridge.
    mock_hints: list[dict[str, Any]] = []
    if len(tank_map.get("clusters") or []) >= 2:
        c1 = tank_map["clusters"][1]
        c1_loc = None
        if pair_specific_camps:
            pc1 = (c1.get("pairChecks") or {}).get("toxin")
            if pc1 and pc1.get("clearApLocationId"):
                c1_loc = int(pc1["clearApLocationId"])
        elif c1.get("units"):
            c1_loc = int(c1["units"][0]["apLocationId"])
        if c1_loc:
            mock_hints.append(
                {
                    "finding_player": 1,
                    "receiving_player": 1,
                    "location": c1_loc,
                    "item": 270100016,  # Shared Airfields
                    "item_flags": 1,    # Progression
                    "found": False,
                }
            )
    if len(tank_tbs) >= 2 and tank_tbs[1].get("apLocationId"):
        mock_hints.append(
            {
                "finding_player": 1,
                "receiving_player": 1,
                "location": int(tank_tbs[1]["apLocationId"]),
                "item": 270100020,  # Superweapon Buildings
                "item_flags": 1,    # Progression
                "found": False,
            }
        )
    af_map = (slot_data.get("maps") or {}).get("air_force") or {}
    if af_map.get("clusters"):
        afc0 = af_map["clusters"][0]
        af_loc = None
        if pair_specific_camps:
            af_pc = (afc0.get("pairChecks") or {}).get("toxin")
            if af_pc and af_pc.get("clearApLocationId"):
                af_loc = int(af_pc["clearApLocationId"])
        elif afc0.get("units"):
            af_loc = int(afc0["units"][0]["apLocationId"])
        if af_loc:
            mock_hints.append(
                {
                    "finding_player": 1,
                    "receiving_player": 1,
                    "location": af_loc,
                    "item": 270100006,  # Progressive Starting Money
                    "item_flags": 2,    # Useful
                    "found": False,
                }
            )

    class _VisualMockAPServer(bridge_rt._MultiItemMockAPServer):
        def _dispatch(self, conn: Any, pkt: dict) -> None:
            if pkt.get("cmd") == "Get":
                keys = pkt.get("keys", [])
                self._send(
                    conn,
                    [
                        {
                            "cmd": "Retrieved",
                            "keys": {k: (mock_hints if k.startswith("_read_hints_") else None) for k in keys},
                        }
                    ],
                )
                return
            super()._dispatch(conn, pkt)

    server = _VisualMockAPServer(slot_data, received_batch)
    from worlds.generalszh import items as ap_items
    server.item_name_to_id.update({k: int(v) for k, v in ap_items.ITEM_NAME_TO_ID.items()})
    extra_locs = set(server.all_loc_ids)
    for md in (slot_data.get("maps") or {}).values():
        for tb in md.get("capturedBuildings") or []:
            if tb.get("apLocationId") is not None:
                extra_locs.add(int(tb["apLocationId"]))
        for pgv in md.get("perGeneralVictories") or []:
            if pgv.get("apLocationId") is not None:
                extra_locs.add(int(pgv["apLocationId"]))
        for cl in md.get("clusters") or []:
            if cl.get("clearApLocationId") is not None:
                extra_locs.add(int(cl["clearApLocationId"]))
            for pc in (cl.get("pairChecks") or {}).values():
                if pc.get("clearApLocationId") is not None:
                    extra_locs.add(int(pc["clearApLocationId"]))
                for pu in pc.get("units") or []:
                    if pu.get("apLocationId") is not None:
                        extra_locs.add(int(pu["apLocationId"]))
    server.all_loc_ids = sorted(extra_locs)
    server.start()
    try:
        with tempfile.TemporaryDirectory(prefix="ap_vis_session_") as td:
            tdp = Path(td)
            ap_dir = tdp / "Archipelago"
            ap_dir.mkdir(parents=True, exist_ok=True)
            stop_file = tdp / "stop.flag"
            proc = bridge_rt._start_bridge(server.port, ap_dir, slot_name, stop_file)
            try:
                status_path = ap_dir / "Bridge-Status.json"
                inbound_path = ap_dir / "Bridge-Inbound.json"
                slot_path = ap_dir / "Seed-Slot-Data.json"
                logic_path = ap_dir / "Logic-Map-State.json"
                outbound_path = ap_dir / "Bridge-Outbound.json"

                bridge_rt._wait_json(
                    status_path,
                    lambda d: d.get("state") == "connected"
                    and d.get("authenticated") is True
                    and d.get("itemHistorySynced") is True,
                    timeout_s=12.0,
                )
                bridge_rt._wait_json(
                    inbound_path,
                    lambda d: (len(d.get("receivedItems") or []) + len(d.get("receivedVictoryMedals") or []))
                    >= len(received_batch),
                    timeout_s=10.0,
                )
                bridge_rt._wait_json(
                    logic_path,
                    lambda d: isinstance(d.get("maps"), dict) and len(d.get("maps") or {}) == 8,
                    timeout_s=10.0,
                )
                # Send real completed checks (camp + Tech Building) through Bridge-Outbound -> mock AP -> acknowledgedLocations
                outbound_payload = {
                    "bridgeVersion": 1,
                    "stateVersion": 5,
                    "seedId": slot_data["seedId"],
                    "slotName": slot_name,
                    "completedLocations": checked_locs,
                    "completedChecks": checked_keys,
                }
                outbound_path.write_text(json.dumps(outbound_payload, indent=2), encoding="utf-8")
                bridge_rt._wait_json(
                    status_path,
                    lambda d: all(loc in (d.get("acknowledgedLocations") or []) for loc in checked_locs),
                    timeout_s=10.0,
                )
                # Wait briefly for Logic-Map-State to reflect acknowledged checks
                time.sleep(0.4)

                logic_doc = json.loads(logic_path.read_text(encoding="utf-8"))
                camps_per_map = {
                    mk: len((mobj.get("camps") or []))
                    for mk, mobj in (logic_doc.get("maps") or {}).items()
                }
                tech_buildings_total = sum(
                    len((mobj.get("techBuildings") or []))
                    for mobj in (logic_doc.get("maps") or {}).values()
                )
                bad_camp_counts = {
                    mk: cnt
                    for mk, cnt in camps_per_map.items()
                    if (cnt != 0 if mk == "boss" else cnt != int(camps_per_mission))
                }
                if bad_camp_counts:
                    raise RuntimeError(
                        f"Expected {camps_per_mission} camps on main maps and 0 on boss in Logic-Map-State, got {camps_per_map}"
                    )
                if tech_building_checks and tech_buildings_total != 37:
                    raise RuntimeError(f"Expected 37 Tech Buildings in Logic-Map-State, got {tech_buildings_total}")

                if session_dir.exists():
                    shutil.rmtree(session_dir)
                session_dir.mkdir(parents=True, exist_ok=True)
                for p in (slot_path, inbound_path, status_path, logic_path, outbound_path):
                    if p.is_file():
                        shutil.copy2(p, session_dir / p.name)
                return {
                    "seedId": slot_data["seedId"],
                    "slotName": slot_name,
                    "logicModel": slot_data["logicModel"],
                    "campsPerMission": int(camps_per_mission),
                    "campsPerMap": camps_per_map,
                    "pairSpecificCamps": bool(pair_specific_camps),
                    "techBuildingChecksEnabled": bool(tech_building_checks),
                    "techBuildingsTotal": tech_buildings_total,
                    "receivedItemCount": len(received_batch),
                    "checkedLocations": checked_locs,
                    "checkedRuntimeKeys": checked_keys,
                    "files": sorted(p.name for p in session_dir.iterdir() if p.is_file()),
                }
            finally:
                bridge_rt._stop_bridge(proc, stop_file)
    finally:
        server.stop()


def cmd_stage(args: argparse.Namespace) -> int:
    camps_per_mission = int(getattr(args, "camps_per_mission", 7))
    pair_specific = bool(getattr(args, "pair_specific_camps", False))
    print(f"[VISUAL-AUDIT] Staging Fixture-OFF runtime -> {VISUAL_RUNTIME_DIR}", flush=True)
    if not (OFF_BUILD_DIR / "GeneralsMD" / "Release" / "generalszh.exe").is_file():
        raise FileNotFoundError(f"Missing Fixture-OFF exe under {OFF_BUILD_DIR}")
    stage_info = fixture.stage_runtime(build_dir=OFF_BUILD_DIR, runtime_dir=VISUAL_RUNTIME_DIR)
    ui_copied = _copy_ui_assets(VISUAL_RUNTIME_DIR)
    wnd_deployed = _deploy_wnd_workbench(VISUAL_RUNTIME_DIR)
    # Stage Release Bridge files alongside runtime for reference/offline inspection
    bridge_dir = VISUAL_RUNTIME_DIR / "Bridge"
    bridge_dir.mkdir(parents=True, exist_ok=True)
    bridge_src_dir = bridge_rt.BRIDGE_DLL.parent
    bridge_staged: list[str] = []
    for bname in ("GeneralsAPBridge.exe", "GeneralsAPBridge.dll", "GeneralsAPBridge.deps.json", "GeneralsAPBridge.runtimeconfig.json"):
        bsrc = bridge_src_dir / bname
        if bsrc.is_file():
            shutil.copy2(bsrc, bridge_dir / bname)
            bridge_staged.append(f"Bridge/{bname}")

    # Remove any stray review flag
    review_flag = VISUAL_RUNTIME_DIR / "UserData" / "Archipelago" / "APShellReviewOpen.txt"
    review_flag.unlink(missing_ok=True)

    print(
        f"[VISUAL-AUDIT] Generating populated 94-camp AP session (camps={camps_per_mission}, pair_specific={pair_specific}, tech_buildings=True) via real Release Bridge ...",
        flush=True,
    )
    session_info = _generate_populated_session(
        VISUAL_SESSION_DIR,
        camps_per_mission=camps_per_mission,
        pair_specific_camps=pair_specific,
        tech_building_checks=True,
        foundry_seed=0,
    )
    print(
        "[VISUAL-AUDIT] Generating pair_specific_camps=on (9 camps/map + Tech Buildings) verification session via real Release Bridge ...",
        flush=True,
    )
    pair_session_info = _generate_populated_session(
        VISUAL_SESSION_PAIR_DIR,
        camps_per_mission=9,
        pair_specific_camps=True,
        tech_building_checks=True,
        foundry_seed=1,
        seed_suffix="-pair9",
    )

    str_path = VISUAL_RUNTIME_DIR / "Data" / "Generals.str"
    if not str_path.is_file():
        raise FileNotFoundError(f"Expected Generals.str missing at {str_path}")

    receipt = {
        "runtimeDir": str(VISUAL_RUNTIME_DIR),
        "exeSha256": _sha256_file(VISUAL_RUNTIME_DIR / "generalszh.exe"),
        "bridgeDllSha256": _sha256_file(bridge_dir / "GeneralsAPBridge.dll"),
        "bridgeExeSha256": _sha256_file(bridge_dir / "GeneralsAPBridge.exe"),
        "bridgeFilesStaged": bridge_staged,
        "stageInfo": stage_info,
        "uiAssetsCopied": ui_copied,
        "wndDeployed": wnd_deployed,
        "generalsStrBytes": str_path.stat().st_size,
        "session": session_info,
        "pairSpecificSession": pair_session_info,
    }
    (VISUAL_ROOT / "stage-receipt.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(
        f"[VISUAL-AUDIT] STAGED OK | exeSha256={receipt['exeSha256'][:12]} | "
        f"bridgeDll={receipt['bridgeDllSha256'][:12]} | uiAssets={len(ui_copied)} | "
        f"wndDeployed={len(wnd_deployed)} | camps={session_info['campsPerMission']} + pair9=9 | "
        f"techBuildings={session_info['techBuildingsTotal']}",
        flush=True,
    )
    return 0


def _seed_user_data_dir(user_data_dir: Path, session_dir: Path = VISUAL_SESSION_DIR) -> None:
    if user_data_dir.exists():
        shutil.rmtree(user_data_dir)
    ap_dir = user_data_dir / "Archipelago"
    save_dir = user_data_dir / "Save"
    ap_dir.mkdir(parents=True, exist_ok=True)
    save_dir.mkdir(parents=True, exist_ok=True)
    for src in session_dir.iterdir():
        if src.is_file():
            dst = ap_dir / src.name
            shutil.copy2(src, dst)
            if src.name == "Bridge-Status.json":
                try:
                    status_doc = json.loads(dst.read_text(encoding="utf-8"))
                    status_doc["updatedAtUnixSeconds"] = int(time.time())
                    dst.write_text(json.dumps(status_doc, indent=2), encoding="utf-8")
                except Exception:
                    pass


def _image_stats(png_path: Path) -> dict[str, Any]:
    with Image.open(png_path) as im:
        rgb = im.convert("RGB")
        w, h = rgb.size
        sample = rgb.resize((64, 36))
        pixels = list(sample.getdata())
        uniq = len(set(pixels))
        avg_lum = sum(0.299 * r + 0.587 * g + 0.114 * b for r, g, b in pixels) / max(1, len(pixels))
    return {
        "width": w,
        "height": h,
        "uniqueSampleColors": uniq,
        "meanLuminance": round(avg_lum, 2),
        "nonBlank": uniq >= 4 and avg_lum > 4.0,
        "bytes": png_path.stat().st_size,
        "sha256": _sha256_file(png_path),
    }


def _find_engine_screenshots(user_data_dir: Path) -> list[Path]:
    cands: list[Path] = []
    for base in (user_data_dir / "Screenshots", user_data_dir):
        if base.is_dir():
            for pat in ("sshot*.png", "sshot*.bmp", "sshot*.tga"):
                cands.extend(base.glob(pat))
    return sorted(cands, key=lambda p: p.stat().st_mtime if p.is_file() else 0.0)


def _convert_to_png(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        im.convert("RGB").save(dst, format="PNG")


def _normalize_manifest_record(record: dict[str, Any], shots_dir: Path = VISUAL_SHOTS_DIR) -> dict[str, Any]:
    rec = dict(record)
    rel_file = str(rec.get("file") or "").replace("\\", "/").strip("/")
    if not rel_file and rec.get("pngPath"):
        png_p = Path(str(rec["pngPath"]))
        try:
            rel_file = png_p.resolve().relative_to(shots_dir.resolve()).as_posix()
        except Exception:
            parts = png_p.parts
            rel_file = "/".join(parts[-2:]) if len(parts) >= 2 else png_p.name

    res = str(rec.get("resolution") or "").strip()
    tgt = str(rec.get("target") or "").strip()
    sess = str(rec.get("session") or "").strip()
    if not sess:
        if rel_file.endswith("-pair9.png") or str(rec.get("targetId") or "").endswith("-pair9"):
            sess = "pair-camps"
        else:
            sess = "default"

    if not rel_file and res and tgt:
        suffix = "-pair9" if (sess == "pair-camps" and not tgt.endswith("-pair9")) else ""
        rel_file = f"{res}/{tgt}{suffix}.png"

    target_id = str(rec.get("targetId") or "").replace("\\", "/").strip("/")
    if not target_id:
        if rel_file:
            target_id = rel_file[:-4] if rel_file.lower().endswith(".png") else rel_file
        elif res and tgt:
            suffix = "-pair9" if (sess == "pair-camps" and not tgt.endswith("-pair9")) else ""
            target_id = f"{res}/{tgt}{suffix}"
        else:
            target_id = tgt or "unknown"

    rec["targetId"] = target_id
    if rel_file:
        rec["file"] = rel_file
    rec["session"] = sess
    return rec


def _manifest_record_sort_key(record: dict[str, Any]) -> tuple[int, str, int, int, str]:
    res = str(record.get("resolution") or "")
    res_rank = {"800x600": 0, "1280x720": 1, "2560x1440": 2, "qol": 3}.get(res, 4)
    sess = str(record.get("session") or "default")
    sess_rank = 0 if sess == "default" else (1 if sess == "pair-camps" else 2)
    tgt = str(record.get("target") or "")
    all_order = (
        *SHELL_TARGETS,
        *LOGIC_TAB_TARGETS,
        "ingame_hud_controlbar",
        "ingame_f9_overlay",
        "ingame_pause_menu",
        "ingame_pause_menu_aplogicmap",
        "ingame_pause_menu_returned",
    )
    tgt_rank = all_order.index(tgt) if tgt in all_order else (len(all_order) + 10)
    return (res_rank, res, sess_rank, tgt_rank, str(record.get("targetId") or ""))


def merge_screenshot_manifest(
    manifest_path: Path,
    new_records: list[dict[str, Any]],
    *,
    shots_dir: Path | None = None,
    leftover_processes: list[dict[str, Any]] | None = None,
    captured_at: str | None = None,
) -> dict[str, Any]:
    eff_shots_dir = shots_dir if shots_dir is not None else manifest_path.parent
    merged_by_key: dict[str, dict[str, Any]] = {}

    if manifest_path.is_file():
        try:
            existing_doc = json.loads(manifest_path.read_text(encoding="utf-8"))
            existing_list = existing_doc.get("screenshots") if isinstance(existing_doc, dict) else None
            if isinstance(existing_list, list):
                for item in existing_list:
                    if not isinstance(item, dict):
                        continue
                    norm = _normalize_manifest_record(item, shots_dir=eff_shots_dir)
                    key = str(norm.get("file") or norm["targetId"])
                    merged_by_key[key] = norm
        except (OSError, json.JSONDecodeError):
            pass

    for item in new_records:
        norm = _normalize_manifest_record(item, shots_dir=eff_shots_dir)
        key = str(norm.get("file") or norm["targetId"])
        merged_by_key[key] = norm

    ordered = sorted(merged_by_key.values(), key=_manifest_record_sort_key)
    manifest = {
        "capturedAt": captured_at or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "total": len(ordered),
        "passed": sum(1 for r in ordered if r.get("passed")),
        "leftoverProcesses": list(leftover_processes or []),
        "screenshots": ordered,
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def reconcile_manifest_from_disk(
    shots_dir: Path = VISUAL_SHOTS_DIR,
    runs_dir: Path = VISUAL_RUNS_DIR,
    manifest_path: Path | None = None,
) -> dict[str, Any]:
    """Headlessly reconcile screenshot manifest.json from deterministic PNGs & receipts on disk (NEVER launches game)."""
    eff_manifest_path = manifest_path if manifest_path is not None else (shots_dir / "manifest.json")
    existing_by_file: dict[str, dict[str, Any]] = {}
    existing_captured_at: str | None = None
    if eff_manifest_path.is_file():
        try:
            doc = json.loads(eff_manifest_path.read_text(encoding="utf-8"))
            if isinstance(doc, dict):
                if isinstance(doc.get("capturedAt"), str):
                    existing_captured_at = doc["capturedAt"]
                for item in doc.get("screenshots") or []:
                    if isinstance(item, dict):
                        norm = _normalize_manifest_record(item, shots_dir=shots_dir)
                        if norm.get("file"):
                            existing_by_file[str(norm["file"])] = norm
        except (OSError, json.JSONDecodeError):
            pass

    discovered: list[dict[str, Any]] = []
    for w, h in SHELL_RESOLUTIONS:
        res_str = f"{w}x{h}"
        res_dir = shots_dir / res_str
        if not res_dir.is_dir():
            continue
        for png_path in sorted(res_dir.glob("*.png")):
            rel_file = f"{res_str}/{png_path.name}"
            stem = png_path.stem
            stats = _image_stats(png_path)
            ok = bool(stats["nonBlank"] and stats["width"] == w and stats["height"] == h)
            prior = existing_by_file.get(rel_file, {})

            if stem.endswith("-pair9"):
                target = stem[:-6]
                session = "pair-camps"
            else:
                target = stem
                session = "default"

            rec: dict[str, Any] = {
                "targetId": f"{res_str}/{stem}",
                "file": rel_file,
                "resolution": res_str,
                "target": target,
                "session": session,
                "passed": ok,
            }
            if "elapsedSeconds" in prior:
                rec["elapsedSeconds"] = prior["elapsedSeconds"]

            raw_shot = prior.get("rawScreenshot")
            if not raw_shot:
                run_dir = runs_dir / f"shell_{res_str}_{stem}"
                cands = _find_engine_screenshots(run_dir / "UserData")
                if cands:
                    raw_shot = str(cands[-1])
            if raw_shot:
                rec["rawScreenshot"] = raw_shot

            rec["pngPath"] = str(png_path)
            rec.update(stats)
            discovered.append(rec)

    return merge_screenshot_manifest(
        eff_manifest_path,
        discovered,
        shots_dir=shots_dir,
        leftover_processes=[],
        captured_at=existing_captured_at,
    )


def cmd_reconcile_manifest(args: argparse.Namespace) -> int:
    shots_dir = Path(args.shots_dir).resolve() if getattr(args, "shots_dir", "") else VISUAL_SHOTS_DIR
    runs_dir = Path(args.runs_dir).resolve() if getattr(args, "runs_dir", "") else VISUAL_RUNS_DIR
    manifest = reconcile_manifest_from_disk(shots_dir=shots_dir, runs_dir=runs_dir)
    print(
        f"[VISUAL-AUDIT] MANIFEST RECONCILED (HEADLESS) | {manifest['passed']}/{manifest['total']} passed | "
        f"manifest={shots_dir / 'manifest.json'}",
        flush=True,
    )
    return 0 if manifest["passed"] == manifest["total"] else 1


def cmd_capture_shell(args: argparse.Namespace) -> int:
    exe = VISUAL_RUNTIME_DIR / "generalszh.exe"
    if not exe.is_file():
        raise FileNotFoundError(f"Staged exe missing at {exe}; run 'stage' first")

    resolutions = SHELL_RESOLUTIONS
    targets = SHELL_TARGETS
    if args.targets:
        targets = tuple(t.strip() for t in args.targets.split(",") if t.strip())
    if args.resolutions:
        resolutions = tuple(
            (int(p.split("x")[0]), int(p.split("x")[1]))
            for p in args.resolutions.split(",")
            if p.strip()
        )

    review_flag = VISUAL_RUNTIME_DIR / "UserData" / "Archipelago" / "APShellReviewOpen.txt"
    review_flag.parent.mkdir(parents=True, exist_ok=True)

    session_mode = getattr(args, "session", "default")
    session_dir = VISUAL_SESSION_PAIR_DIR if session_mode == "pair-camps" else VISUAL_SESSION_DIR
    name_suffix = "-pair9" if session_mode == "pair-camps" else ""

    results: list[dict[str, Any]] = []
    for w, h in resolutions:
        for target in targets:
            run_dir = VISUAL_RUNS_DIR / f"shell_{w}x{h}_{target}{name_suffix}"
            user_data_dir = run_dir / "UserData"
            _seed_user_data_dir(user_data_dir, session_dir=session_dir)
            stdout_path = run_dir / "stdout.log"
            stderr_path = run_dir / "stderr.log"
            out_png = VISUAL_SHOTS_DIR / f"{w}x{h}" / f"{target}{name_suffix}.png"

            review_flag.write_text(f"{target}\n", encoding="ascii")
            cmd = [
                str(exe),
                *_window_cli_flags(w, h),
                "-noaudio",
                "-quickstart",
                "-noshellmap",
                "-xres",
                str(w),
                "-yres",
                str(h),
                "-userDataDir",
                str(user_data_dir),
            ]
            print(f"[VISUAL-AUDIT] Capturing {w}x{h} {target} ...", flush=True)
            t0 = time.monotonic()
            shot_file: Path | None = None
            proc: subprocess.Popen | None = None
            try:
                with stdout_path.open("wb") as out_f, stderr_path.open("wb") as err_f:
                    proc = subprocess.Popen(
                        cmd,
                        cwd=str(VISUAL_RUNTIME_DIR),
                        stdin=subprocess.DEVNULL,
                        stdout=out_f,
                        stderr=err_f,
                    )
                    deadline = t0 + float(args.timeout)
                    while time.monotonic() < deadline:
                        cands = _find_engine_screenshots(user_data_dir)
                        if cands:
                            cand = cands[-1]
                            s1 = cand.stat().st_size
                            if s1 > 1000:
                                time.sleep(0.5)
                                s2 = cand.stat().st_size
                                if s2 == s1:
                                    shot_file = cand
                                    break
                        if proc.poll() is not None:
                            break
                        time.sleep(0.25)
            finally:
                _kill_proc_tree(proc)
                review_flag.unlink(missing_ok=True)

            elapsed = round(time.monotonic() - t0, 2)
            if shot_file is None:
                print(f"  -> FAIL (no screenshot in {elapsed}s)", flush=True)
                results.append(
                    {
                        "targetId": f"{w}x{h}/{target}{name_suffix}",
                        "file": f"{w}x{h}/{target}{name_suffix}.png",
                        "resolution": f"{w}x{h}",
                        "target": target,
                        "session": session_mode,
                        "passed": False,
                        "elapsedSeconds": elapsed,
                        "error": "No sshot*.bmp/tga written before timeout/exit",
                        "exitCode": proc.returncode if proc else None,
                    }
                )
                continue

            _convert_to_png(shot_file, out_png)
            stats = _image_stats(out_png)
            ok = stats["nonBlank"] and stats["width"] == w and stats["height"] == h
            print(
                f"  -> {'PASS' if ok else 'FAIL'} | {stats['width']}x{stats['height']} | "
                f"colors={stats['uniqueSampleColors']} | lum={stats['meanLuminance']} | {elapsed}s | {out_png}",
                flush=True,
            )
            results.append(
                {
                    "targetId": f"{w}x{h}/{target}{name_suffix}",
                    "file": f"{w}x{h}/{target}{name_suffix}.png",
                    "resolution": f"{w}x{h}",
                    "target": target,
                    "session": session_mode,
                    "passed": ok,
                    "elapsedSeconds": elapsed,
                    "rawScreenshot": str(shot_file),
                    "pngPath": str(out_png),
                    **stats,
                }
            )

    leftover = _count_running_generals()
    VISUAL_SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    manifest_path = VISUAL_SHOTS_DIR / "manifest.json"
    manifest = merge_screenshot_manifest(
        manifest_path,
        results,
        shots_dir=VISUAL_SHOTS_DIR,
        leftover_processes=leftover,
    )
    batch_passed = sum(1 for r in results if r.get("passed"))
    print(
        f"[VISUAL-AUDIT] SHELL DONE | batch={batch_passed}/{len(results)} | "
        f"manifest={manifest['passed']}/{manifest['total']} passed | "
        f"leftoverProcs={len(leftover)} | manifest={manifest_path}",
        flush=True,
    )
    return 0 if (batch_passed == len(results) and not leftover) else 1


# --- Win32 helpers for capture-ingame (zero external deps beyond ctypes + PIL) ---
user32 = ctypes.windll.user32
try:
    user32.SetProcessDPIAware()
except Exception:
    pass


def _primary_monitor_size() -> tuple[int, int]:
    return int(user32.GetSystemMetrics(0)), int(user32.GetSystemMetrics(1))


def _window_cli_flags(w: int, h: int) -> list[str]:
    mon_w, mon_h = _primary_monitor_size()
    if w >= mon_w and h >= mon_h:
        return ["-win", "-borderless"]
    return ["-win"]


def _logic_ui_scale(w: int, h: int) -> float:
    eff_w = max(640, int(w))
    eff_h = max(480, int(h))
    sy = eff_h / 1080.0
    sx = eff_w / 1920.0
    s = min(sy, sx * 1.12) if sy < 1.0 else sy
    return max(0.48, s)


def _logic_sc(w: int, h: int, px1080: int, min_px: int = 1) -> int:
    import math
    return max(min_px, int(math.floor(px1080 * _logic_ui_scale(w, h) + 0.5)))


def _logic_map_boss_hex_xy(w: int, h: int) -> tuple[int, int]:
    margin = _logic_sc(w, h, 28, 8)
    outer_w = w - margin * 2
    hdr_h = max(_logic_sc(w, h, 78, 48), int(round(36 * _logic_ui_scale(w, h))) + _logic_sc(w, h, 16, 10))
    gap = _logic_sc(w, h, 12, 10)
    body_y = margin + hdr_h + gap
    insp_w = max(_logic_sc(w, h, 440, 310), int(outer_w * 0.42))
    left_w = outer_w - insp_w - gap
    rail_h = _logic_sc(w, h, 96, 72)
    boss_x = margin + left_w - _logic_sc(w, h, 58)
    rail_cy = body_y + rail_h // 2 - _logic_sc(w, h, 10)
    return boss_x, rail_cy


def _logic_map_launch_xy(w: int, h: int) -> tuple[int, int]:
    margin = _logic_sc(w, h, 28, 8)
    pad = _logic_sc(w, h, 12, 8)
    foot_h = _logic_sc(w, h, 48, 36)
    return int(w * 0.85), h - margin - pad - foot_h // 2


class _POINT(ctypes.Structure):
    _fields_ = [("x", wt.LONG), ("y", wt.LONG)]


class _RECT(ctypes.Structure):
    _fields_ = [("left", wt.LONG), ("top", wt.LONG), ("right", wt.LONG), ("bottom", wt.LONG)]


class _MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD),
        ("rcMonitor", _RECT),
        ("rcWork", _RECT),
        ("dwFlags", wt.DWORD),
    ]


def _find_window_for_pid(pid: int) -> int | None:
    hwnds: list[int] = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def cb(hwnd: int, _lp: int) -> bool:
        win_pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(win_pid))
        if win_pid.value == pid and user32.IsWindowVisible(hwnd):
            rect = _RECT()
            if user32.GetClientRect(hwnd, ctypes.byref(rect)):
                if (rect.right - rect.left) >= 320 and (rect.bottom - rect.top) >= 200:
                    hwnds.append(hwnd)
        return True

    user32.EnumWindows(cb, 0)
    return hwnds[0] if hwnds else None


def _client_screen_rect(hwnd: int) -> tuple[int, int, int, int]:
    rect = _RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rect))
    tl = _POINT(rect.left, rect.top)
    br = _POINT(rect.right, rect.bottom)
    user32.ClientToScreen(hwnd, ctypes.byref(tl))
    user32.ClientToScreen(hwnd, ctypes.byref(br))
    return tl.x, tl.y, br.x, br.y


def _focus_window(hwnd: int) -> None:
    user32.ShowWindow(hwnd, 5)  # SW_SHOW
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.25)


def _click_client_xy(hwnd: int, cx: int, cy: int) -> None:
    _focus_window(hwnd)
    l, t, _, _ = _client_screen_rect(hwnd)
    user32.SetCursorPos(l + cx, t + cy)
    time.sleep(0.08)
    user32.mouse_event(0x0002, 0, 0, 0, 0)  # LEFTDOWN
    time.sleep(0.06)
    user32.mouse_event(0x0004, 0, 0, 0, 0)  # LEFTUP
    time.sleep(0.25)


def _send_vk(hwnd: int, vk: int) -> None:
    _focus_window(hwnd)
    scan = user32.MapVirtualKeyW(vk, 0)
    user32.keybd_event(vk, scan, 0, 0)
    time.sleep(0.08)
    user32.keybd_event(vk, scan, 2, 0)  # KEYEVENTF_KEYUP
    time.sleep(0.25)


def _grab_client_png(hwnd: int, out_png: Path, pid: int | None = None) -> dict[str, Any]:
    from PIL import ImageGrab

    if pid is not None and (not hwnd or not user32.IsWindow(hwnd)):
        found = _find_window_for_pid(pid)
        if found:
            hwnd = found
    _focus_window(hwnd)
    l, t, r, b = _client_screen_rect(hwnd)
    if r - l < 100 or b - t < 100:
        if pid is not None:
            found = _find_window_for_pid(pid)
            if found:
                hwnd = found
                l, t, r, b = _client_screen_rect(hwnd)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    im = ImageGrab.grab(bbox=(l, t, r, b))
    im.save(out_png, format="PNG")
    return _image_stats(out_png)


def _move_client_xy(hwnd: int, cx: int, cy: int) -> None:
    _focus_window(hwnd)
    l, t, _, _ = _client_screen_rect(hwnd)
    user32.SetCursorPos(l + cx, t + cy)
    time.sleep(0.10)


def cmd_capture_logic_tabs(args: argparse.Namespace) -> int:
    exe = VISUAL_RUNTIME_DIR / "generalszh.exe"
    if not exe.is_file():
        raise FileNotFoundError(f"Staged exe missing at {exe}; run 'stage' first")

    resolutions = SHELL_RESOLUTIONS
    if args.resolutions:
        resolutions = tuple(
            (int(p.split("x")[0]), int(p.split("x")[1]))
            for p in args.resolutions.split(",")
            if p.strip()
        )
    session_mode = getattr(args, "session", "default")
    session_dir = VISUAL_SESSION_PAIR_DIR if session_mode == "pair-camps" else VISUAL_SESSION_DIR
    name_suffix = "-pair9" if session_mode == "pair-camps" else ""

    review_flag = VISUAL_RUNTIME_DIR / "UserData" / "Archipelago" / "APShellReviewOpen.txt"
    review_flag.parent.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []

    for w, h in resolutions:
        run_dir = VISUAL_RUNS_DIR / f"logic_tabs_{w}x{h}{name_suffix}"
        user_data_dir = run_dir / "UserData"
        _seed_user_data_dir(user_data_dir, session_dir=session_dir)
        review_flag.write_text("mission-intel\n", encoding="ascii")
        cmd = [
            str(exe),
            *_window_cli_flags(w, h),
            "-noaudio",
            "-quickstart",
            "-noshellmap",
            "-xres",
            str(w),
            "-yres",
            str(h),
            "-userDataDir",
            str(user_data_dir),
        ]
        print(f"[VISUAL-AUDIT] Capturing Logic Map tabs at {w}x{h} (session={session_mode}) ...", flush=True)
        t0 = time.monotonic()
        proc: subprocess.Popen | None = None
        try:
            with (run_dir / "stdout.log").open("wb") as out_f, (run_dir / "stderr.log").open("wb") as err_f:
                proc = subprocess.Popen(
                    cmd,
                    cwd=str(VISUAL_RUNTIME_DIR),
                    stdin=subprocess.DEVNULL,
                    stdout=out_f,
                    stderr=err_f,
                )
                deadline = time.monotonic() + float(args.timeout)
                hwnd: int | None = None
                while time.monotonic() < deadline:
                    if proc.poll() is not None:
                        raise RuntimeError(f"generalszh.exe exited early with code {proc.returncode}")
                    if hwnd is None:
                        hwnd = _find_window_for_pid(proc.pid)
                    if hwnd and _find_engine_screenshots(user_data_dir):
                        break
                    time.sleep(0.25)
                if not hwnd:
                    raise RuntimeError(f"Could not locate visible generalszh.exe window at {w}x{h}")
                review_flag.unlink(missing_ok=True)
                time.sleep(0.6)

                # 1) CAMPAIGN tab (KEY_2)
                _send_vk(hwnd, 0x32)
                _move_client_xy(hwnd, 4, 4)
                time.sleep(0.45)
                camp_png = VISUAL_SHOTS_DIR / f"{w}x{h}" / f"logic-campaign{name_suffix}.png"
                camp_st = _grab_client_png(hwnd, camp_png, pid=proc.pid)

                # 2) CAMPAIGN tab with China Boss Gate hex pinned (auto-locate actual purple Boss hex centroid from camp_png!)
                bx, by = _logic_map_boss_hex_xy(w, h)
                try:
                    with Image.open(camp_png) as cim:
                        crgb = cim.convert("RGB")
                        pts = [
                            (px, py)
                            for py in range(max(0, int(h * 0.08)), min(h, int(h * 0.28)))
                            for px in range(max(0, int(w * 0.42)), min(w, int(w * 0.62)))
                            for r, g, b in (crgb.getpixel((px, py)),)
                            if r > 140 and b > 190 and r > g + 30
                        ]
                        if pts:
                            bx = sum(p[0] for p in pts) // len(pts)
                            by = sum(p[1] for p in pts) // len(pts)
                except Exception:
                    pass
                _click_client_xy(hwnd, bx, by)
                _move_client_xy(hwnd, 4, 4)
                time.sleep(0.45)
                boss_png = VISUAL_SHOTS_DIR / f"{w}x{h}" / f"logic-campaign-boss{name_suffix}.png"
                boss_st = _grab_client_png(hwnd, boss_png, pid=proc.pid)

                # 3) ITEMS tab (KEY_3)
                _send_vk(hwnd, 0x33)
                _move_client_xy(hwnd, 4, 4)
                time.sleep(0.45)
                items_png = VISUAL_SHOTS_DIR / f"{w}x{h}" / f"logic-items{name_suffix}.png"
                items_st = _grab_client_png(hwnd, items_png, pid=proc.pid)

                # 4) HINTS tab (KEY_4)
                _send_vk(hwnd, 0x34)
                _move_client_xy(hwnd, 4, 4)
                time.sleep(0.45)
                hints_png = VISUAL_SHOTS_DIR / f"{w}x{h}" / f"logic-hints{name_suffix}.png"
                hints_st = _grab_client_png(hwnd, hints_png, pid=proc.pid)

                elapsed = round(time.monotonic() - t0, 2)
                for tgt_name, png_p, st in (
                    ("logic-campaign", camp_png, camp_st),
                    ("logic-campaign-boss", boss_png, boss_st),
                    ("logic-items", items_png, items_st),
                    ("logic-hints", hints_png, hints_st),
                ):
                    ok = bool(st["nonBlank"] and st["width"] == w and st["height"] == h)
                    print(
                        f"  -> {'PASS' if ok else 'FAIL'} | {w}x{h} {tgt_name}{name_suffix} | "
                        f"colors={st['uniqueSampleColors']} | lum={st['meanLuminance']} | {png_p}",
                        flush=True,
                    )
                    results.append(
                        {
                            "targetId": f"{w}x{h}/{tgt_name}{name_suffix}",
                            "file": f"{w}x{h}/{tgt_name}{name_suffix}.png",
                            "resolution": f"{w}x{h}",
                            "target": tgt_name,
                            "session": session_mode,
                            "passed": ok,
                            "elapsedSeconds": elapsed,
                            "pngPath": str(png_p),
                            **st,
                        }
                    )
        finally:
            _kill_proc_tree(proc)
            review_flag.unlink(missing_ok=True)

    leftover = _count_running_generals()
    manifest_path = VISUAL_SHOTS_DIR / "manifest.json"
    manifest = merge_screenshot_manifest(
        manifest_path,
        results,
        shots_dir=VISUAL_SHOTS_DIR,
        leftover_processes=leftover,
    )
    batch_passed = sum(1 for r in results if r.get("passed"))
    print(
        f"[VISUAL-AUDIT] LOGIC TABS DONE | batch={batch_passed}/{len(results)} | "
        f"manifest={manifest['passed']}/{manifest['total']} passed | leftoverProcs={len(leftover)}",
        flush=True,
    )
    return 0 if (batch_passed == len(results) and not leftover) else 1


def _capture_ingame_single_res(exe: Path, w: int, h: int, args: argparse.Namespace) -> tuple[bool, list[dict[str, Any]]]:
    res_str = f"{w}x{h}"
    run_dir = VISUAL_RUNS_DIR / f"ingame_{res_str}"
    user_data_dir = run_dir / "UserData"
    _seed_user_data_dir(user_data_dir)
    review_flag = VISUAL_RUNTIME_DIR / "UserData" / "Archipelago" / "APShellReviewOpen.txt"
    review_flag.parent.mkdir(parents=True, exist_ok=True)
    review_flag.write_text("mission-intel\n", encoding="ascii")

    shots_dir = VISUAL_SHOTS_DIR / res_str
    shots_dir.mkdir(parents=True, exist_ok=True)
    hud_png = shots_dir / "ingame_hud_controlbar.png"
    f9_png = shots_dir / "ingame_f9_overlay.png"
    pause_png = shots_dir / "ingame_pause_menu.png"
    pause_f9_png = shots_dir / "ingame_pause_menu_aplogicmap.png"
    pause_back_png = shots_dir / "ingame_pause_menu_returned.png"
    diag_launch_png = run_dir / "step1_mission_intel.png"
    diag_challenge_png = run_dir / "step2_after_launch_click.png"

    auto_lx, auto_ly = _logic_map_launch_xy(w, h)
    launch_x = args.launch_x if (args.launch_x >= 0 and (w, h) == (1280, 720)) else auto_lx
    launch_y = args.launch_y if (args.launch_y >= 0 and (w, h) == (1280, 720)) else auto_ly

    cmd = [
        str(exe),
        *_window_cli_flags(w, h),
        "-noaudio",
        "-quickstart",
        "-noshellmap",
        "-xres",
        str(w),
        "-yres",
        str(h),
        "-userDataDir",
        str(user_data_dir),
    ]
    print(f"[VISUAL-AUDIT] Launching {res_str} in-game capture (launch=({launch_x},{launch_y}), play=({args.play_x},{args.play_y})) ...", flush=True)
    proc: subprocess.Popen | None = None
    try:
        with (run_dir / "stdout.log").open("wb") as out_f, (run_dir / "stderr.log").open("wb") as err_f:
            proc = subprocess.Popen(
                cmd,
                cwd=str(VISUAL_RUNTIME_DIR),
                stdin=subprocess.DEVNULL,
                stdout=out_f,
                stderr=err_f,
            )
            deadline = time.monotonic() + 25.0
            hwnd: int | None = None
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError(f"generalszh.exe exited early with code {proc.returncode}")
                if hwnd is None:
                    hwnd = _find_window_for_pid(proc.pid)
                cands = _find_engine_screenshots(user_data_dir)
                if hwnd and cands:
                    break
                time.sleep(0.25)
            if not hwnd:
                raise RuntimeError("Could not locate visible generalszh.exe window")
            review_flag.unlink(missing_ok=True)
            time.sleep(1.0)
            _grab_client_png(hwnd, diag_launch_png, pid=proc.pid)

            if args.map_x >= 0 and args.map_y >= 0:
                _click_client_xy(hwnd, args.map_x, args.map_y)
                time.sleep(0.4)
            _focus_window(hwnd)
            _click_client_xy(hwnd, launch_x, launch_y)
            time.sleep(0.6)
            _grab_client_png(hwnd, diag_challenge_png, pid=proc.pid)
            try:
                with Image.open(diag_launch_png) as a, Image.open(diag_challenge_png) as b:
                    da = list(a.resize((32, 18)).convert("RGB").getdata())
                    db = list(b.resize((32, 18)).convert("RGB").getdata())
                    diff = sum(abs(x[0]-y[0])+abs(x[1]-y[1])+abs(x[2]-y[2]) for x, y in zip(da, db)) / (3 * len(da))
                if diff < 8.0:
                    _click_client_xy(hwnd, launch_x, launch_y)
            except Exception:
                pass
            time.sleep(2.0)

            if args.play_x >= 0 and args.play_y >= 0:
                _click_client_xy(hwnd, args.play_x, args.play_y)
                time.sleep(float(args.load_wait))
            else:
                remaining_wait = max(0.0, float(args.load_wait) - 2.5)
                if remaining_wait > 0.0:
                    time.sleep(remaining_wait)

            if args.select_key == "cc":
                _send_vk(hwnd, 0x48)  # H (Command Center)
                time.sleep(0.8)
            else:
                wrench_x = int(201 * w / 800)
                wrench_y = int(527 * h / 600)
                _click_client_xy(hwnd, wrench_x, wrench_y)  # Idle Worker wrench button (activates + selects)
                time.sleep(0.35)
                _click_client_xy(hwnd, wrench_x, wrench_y)  # Second click centers & guarantees selection even if click 1 activated DirectInput
                _move_client_xy(hwnd, int(w * 0.5), int(h * 0.25))  # clear tooltip before HUD/pause screenshots!
                time.sleep(0.6)
            hud_stats = _grab_client_png(hwnd, hud_png, pid=proc.pid)
            print(f"  -> HUD captured: {hud_png} | {hud_stats}", flush=True)

            _send_vk(hwnd, 0x78)  # VK_F9
            _move_client_xy(hwnd, 4, 4)
            time.sleep(1.5)
            f9_stats = _grab_client_png(hwnd, f9_png, pid=proc.pid)
            print(f"  -> F9 overlay captured: {f9_png} | {f9_stats}", flush=True)

            _send_vk(hwnd, 0x78)  # F9 again: close overlay
            time.sleep(0.8)
            _send_vk(hwnd, 0x1B)  # ESC: open pause menu
            _move_client_xy(hwnd, 4, 4)
            time.sleep(1.4)
            pause_stats = _grab_client_png(hwnd, pause_png, pid=proc.pid)
            print(f"  -> Pause menu captured: {pause_png} | {pause_stats}", flush=True)

            _click_client_xy(hwnd, int(400 * w / 800), int(int(args.pause_btn_y800) * h / 600))
            _move_client_xy(hwnd, 4, 4)
            time.sleep(1.4)
            pause_f9_stats = _grab_client_png(hwnd, pause_f9_png, pid=proc.pid)
            print(f"  -> Overlay opened from pause menu: {pause_f9_png} | {pause_f9_stats}", flush=True)

            _send_vk(hwnd, 0x1B)  # ESC: overlay closes back to still-paused pause menu
            _move_client_xy(hwnd, 4, 4)
            time.sleep(1.0)
            pause_back_stats = _grab_client_png(hwnd, pause_back_png, pid=proc.pid)
            print(f"  -> Back at pause menu: {pause_back_png} | {pause_back_stats}", flush=True)

            out = {
                "hud": {"pngPath": str(hud_png), **hud_stats},
                "f9Overlay": {"pngPath": str(f9_png), **f9_stats},
                "pauseMenu": {"pngPath": str(pause_png), **pause_stats},
                "pauseMenuAPLogicMap": {"pngPath": str(pause_f9_png), **pause_f9_stats},
                "pauseMenuReturned": {"pngPath": str(pause_back_png), **pause_back_stats},
                "diagLaunch": str(diag_launch_png),
                "diagChallenge": str(diag_challenge_png),
            }
            (run_dir / "ingame-receipt.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
            recs = [
                {
                    "targetId": f"{res_str}/{name}",
                    "file": f"{res_str}/{name}.png",
                    "resolution": res_str,
                    "target": name,
                    "session": "default",
                    "passed": bool(st["nonBlank"] and st["width"] == w and st["height"] == h),
                    "pngPath": str(path),
                    **st,
                }
                for name, path, st in (
                    ("ingame_hud_controlbar", hud_png, hud_stats),
                    ("ingame_f9_overlay", f9_png, f9_stats),
                    ("ingame_pause_menu", pause_png, pause_stats),
                    ("ingame_pause_menu_aplogicmap", pause_f9_png, pause_f9_stats),
                    ("ingame_pause_menu_returned", pause_back_png, pause_back_stats),
                )
            ]
            ok = all(r["passed"] for r in recs)
            return ok, recs
    finally:
        _kill_proc_tree(proc)
        review_flag.unlink(missing_ok=True)


def cmd_capture_ingame(args: argparse.Namespace) -> int:
    exe = VISUAL_RUNTIME_DIR / "generalszh.exe"
    if not exe.is_file():
        raise FileNotFoundError(f"Staged exe missing at {exe}; run 'stage' first")

    if args.resolutions:
        resolutions = tuple(
            (int(p.split("x")[0]), int(p.split("x")[1]))
            for p in args.resolutions.split(",")
            if p.strip()
        )
    elif args.launch_x >= 0 and args.launch_y >= 0:
        resolutions = ((1280, 720),)
    else:
        resolutions = ((1280, 720), (2560, 1440))

    all_recs: list[dict[str, Any]] = []
    all_ok = True
    for w, h in resolutions:
        ok, recs = _capture_ingame_single_res(exe, w, h, args)
        all_ok = all_ok and ok
        all_recs.extend(recs)

    leftover = _count_running_generals()
    if leftover:
        print(f"[VISUAL-AUDIT] WARNING leftover processes: {leftover}", file=sys.stderr)
    merge_screenshot_manifest(
        VISUAL_SHOTS_DIR / "manifest.json",
        all_recs,
        shots_dir=VISUAL_SHOTS_DIR,
        leftover_processes=leftover,
    )
    return 0 if (all_ok and not leftover) else 1


def _scroll_wheel_at_client_xy(hwnd: int, cx: int, cy: int, delta: int, notches: int = 1) -> None:
    _focus_window(hwnd)
    l, t, _, _ = _client_screen_rect(hwnd)
    user32.SetCursorPos(l + cx, t + cy)
    time.sleep(0.08)
    for _ in range(notches):
        user32.mouse_event(0x0800, 0, 0, delta, 0)  # MOUSEEVENTF_WHEEL
        time.sleep(0.04)
    time.sleep(0.6)


def _inspect_window_geometry(hwnd: int) -> dict[str, Any]:
    GWL_STYLE = -16
    WS_POPUP = 0x80000000
    WS_CAPTION = 0x00C00000
    WS_THICKFRAME = 0x00040000
    MONITOR_DEFAULTTOPRIMARY = 1

    style = ctypes.c_uint32(user32.GetWindowLongW(hwnd, GWL_STYLE)).value
    wrect = _RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(wrect))
    crect = _RECT()
    user32.GetClientRect(hwnd, ctypes.byref(crect))
    hmon = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTOPRIMARY)
    mi = _MONITORINFO()
    mi.cbSize = ctypes.sizeof(_MONITORINFO)
    user32.GetMonitorInfoW(hmon, ctypes.byref(mi))
    mrect = mi.rcMonitor
    return {
        "hwnd": int(hwnd),
        "styleHex": f"0x{style:08X}",
        "hasPopup": bool(style & WS_POPUP),
        "hasCaption": bool(style & WS_CAPTION),
        "hasThickFrame": bool(style & WS_THICKFRAME),
        "windowRect": [wrect.left, wrect.top, wrect.right, wrect.bottom],
        "windowSize": [wrect.right - wrect.left, wrect.bottom - wrect.top],
        "clientSize": [crect.right - crect.left, crect.bottom - crect.top],
        "monitorRect": [mrect.left, mrect.top, mrect.right, mrect.bottom],
        "monitorSize": [mrect.right - mrect.left, mrect.bottom - mrect.top],
        "coversFullMonitor": (
            wrect.left == mrect.left
            and wrect.top == mrect.top
            and wrect.right == mrect.right
            and wrect.bottom == mrect.bottom
        ),
    }


def cmd_capture_qol(args: argparse.Namespace) -> int:
    exe = VISUAL_RUNTIME_DIR / "generalszh.exe"
    if not exe.is_file():
        raise FileNotFoundError(f"Staged exe missing at {exe}; run 'stage' first")

    review_flag = VISUAL_RUNTIME_DIR / "UserData" / "Archipelago" / "APShellReviewOpen.txt"
    review_flag.parent.mkdir(parents=True, exist_ok=True)
    qol_dir = VISUAL_SHOTS_DIR / "qol"
    qol_dir.mkdir(parents=True, exist_ok=True)
    receipt: dict[str, Any] = {}

    # 1) Live Borderless Fullscreen Windowed (-win -borderless)
    print("[VISUAL-AUDIT] QoL 1/3: Live borderless fullscreen windowed check ...", flush=True)
    run_dir = VISUAL_RUNS_DIR / "qol_borderless"
    user_data_dir = run_dir / "UserData"
    _seed_user_data_dir(user_data_dir)
    review_flag.write_text("mainmenu\n", encoding="ascii")
    proc: subprocess.Popen | None = None
    try:
        with (run_dir / "stdout.log").open("wb") as out_f, (run_dir / "stderr.log").open("wb") as err_f:
            proc = subprocess.Popen(
                [
                    str(exe),
                    "-win",
                    "-borderless",
                    "-noaudio",
                    "-quickstart",
                    "-noshellmap",
                    "-userDataDir",
                    str(user_data_dir),
                ],
                cwd=str(VISUAL_RUNTIME_DIR),
                stdin=subprocess.DEVNULL,
                stdout=out_f,
                stderr=err_f,
            )
            deadline = time.monotonic() + 25.0
            hwnd = None
            shot_file = None
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError(f"borderless run exited early rc={proc.returncode}")
                if hwnd is None:
                    hwnd = _find_window_for_pid(proc.pid)
                cands = _find_engine_screenshots(user_data_dir)
                if hwnd and cands:
                    shot_file = cands[-1]
                    time.sleep(0.5)
                    break
                time.sleep(0.25)
            if not hwnd or not shot_file:
                raise RuntimeError("borderless run did not produce window/screenshot")
            geom = _inspect_window_geometry(hwnd)
            out_png = qol_dir / "qol_borderless_window.png"
            _convert_to_png(shot_file, out_png)
            stats = _image_stats(out_png)
            borderless_ok = (
                geom["hasPopup"]
                and not geom["hasCaption"]
                and not geom["hasThickFrame"]
                and geom["coversFullMonitor"]
                and stats["nonBlank"]
            )
            receipt["borderless"] = {
                "passed": borderless_ok,
                "geometry": geom,
                "pngPath": str(out_png),
                **stats,
            }
            print(
                f"  -> {'PASS' if borderless_ok else 'FAIL'} | style={geom['styleHex']} "
                f"win={geom['windowSize']} mon={geom['monitorSize']} fullMon={geom['coversFullMonitor']}",
                flush=True,
            )
    finally:
        _kill_proc_tree(proc)
        review_flag.unlink(missing_ok=True)

    # 2) Live Unlocked Zoom / MaxCameraHeight=1400 in Tank battlefield
    print("[VISUAL-AUDIT] QoL 2/3: Live unlocked zoom (-noZoomLimit -maxCameraHeight 1400) ...", flush=True)
    run_dir = VISUAL_RUNS_DIR / "qol_zoom_1400"
    user_data_dir = run_dir / "UserData"
    _seed_user_data_dir(user_data_dir)
    review_flag.write_text("mission-intel\n", encoding="ascii")
    proc = None
    try:
        with (run_dir / "stdout.log").open("wb") as out_f, (run_dir / "stderr.log").open("wb") as err_f:
            proc = subprocess.Popen(
                [
                    str(exe),
                    "-win",
                    "-noaudio",
                    "-quickstart",
                    "-noshellmap",
                    "-xres",
                    "1280",
                    "-yres",
                    "720",
                    "-noZoomLimit",
                    "-maxCameraHeight",
                    "1400",
                    "-userDataDir",
                    str(user_data_dir),
                ],
                cwd=str(VISUAL_RUNTIME_DIR),
                stdin=subprocess.DEVNULL,
                stdout=out_f,
                stderr=err_f,
            )
            deadline = time.monotonic() + 25.0
            hwnd = None
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError(f"zoom run exited early rc={proc.returncode}")
                if hwnd is None:
                    hwnd = _find_window_for_pid(proc.pid)
                if hwnd and _find_engine_screenshots(user_data_dir):
                    break
                time.sleep(0.25)
            if not hwnd:
                raise RuntimeError("zoom run could not find window")
            review_flag.unlink(missing_ok=True)
            time.sleep(0.8)
            _click_client_xy(hwnd, args.launch_x, args.launch_y)
            time.sleep(float(args.load_wait))

            before_png = qol_dir / "qol_zoom_before.png"
            after_png = qol_dir / "qol_zoom_unlocked_1400.png"
            before_stats = _grab_client_png(hwnd, before_png, pid=proc.pid)
            _scroll_wheel_at_client_xy(hwnd, 640, 320, -120, notches=35)
            time.sleep(1.0)
            after_stats = _grab_client_png(hwnd, after_png, pid=proc.pid)

            with Image.open(before_png) as a, Image.open(after_png) as b_im:
                da = list(a.resize((64, 36)).convert("RGB").getdata())
                db = list(b_im.resize((64, 36)).convert("RGB").getdata())
                mean_diff = round(
                    sum(abs(x[0] - y[0]) + abs(x[1] - y[1]) + abs(x[2] - y[2]) for x, y in zip(da, db))
                    / (3 * len(da)),
                    2,
                )
            zoom_ok = before_stats["nonBlank"] and after_stats["nonBlank"] and mean_diff > 5.0
            receipt["unlockedZoom"] = {
                "passed": zoom_ok,
                "meanPixelDiffBeforeVsAfterZoomOut": mean_diff,
                "before": {"pngPath": str(before_png), **before_stats},
                "after": {"pngPath": str(after_png), **after_stats},
            }
            print(
                f"  -> {'PASS' if zoom_ok else 'FAIL'} | pixelDiff={mean_diff} | after={after_png}",
                flush=True,
            )
    finally:
        _kill_proc_tree(proc)
        review_flag.unlink(missing_ok=True)

    # 3) Live PlayAudioInBackground startup stability (zero-volume muted so zero speaker output!)
    print("[VISUAL-AUDIT] QoL 3/3: Live PlayAudioInBackground startup smoke (muted zero-volume) ...", flush=True)
    run_dir = VISUAL_RUNS_DIR / "qol_audio_bg"
    user_data_dir = run_dir / "UserData"
    _seed_user_data_dir(user_data_dir)
    (user_data_dir / "Options.ini").write_text(
        "PlayAudioInBackground = yes\n"
        "MusicVolume = 0\n"
        "SFXVolume = 0\n"
        "SFX3DVolume = 0\n"
        "VoiceVolume = 0\n",
        encoding="utf-8",
    )
    review_flag.write_text("hub\n", encoding="ascii")
    proc = None
    audio_flags = [] if getattr(args, "enable_real_audio", False) else ["-noaudio"]
    try:
        with (run_dir / "stdout.log").open("wb") as out_f, (run_dir / "stderr.log").open("wb") as err_f:
            proc = subprocess.Popen(
                [
                    str(exe),
                    "-win",
                    *audio_flags,
                    "-quickstart",
                    "-noshellmap",
                    "-xres",
                    "800",
                    "-yres",
                    "600",
                    "-playAudioInBackground",
                    "-userDataDir",
                    str(user_data_dir),
                ],
                cwd=str(VISUAL_RUNTIME_DIR),
                stdin=subprocess.DEVNULL,
                stdout=out_f,
                stderr=err_f,
            )
            deadline = time.monotonic() + 25.0
            hwnd = None
            shot_file = None
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError(f"audio_bg run exited early rc={proc.returncode}")
                if hwnd is None:
                    hwnd = _find_window_for_pid(proc.pid)
                cands = _find_engine_screenshots(user_data_dir)
                if hwnd and cands:
                    shot_file = cands[-1]
                    # Briefly minimize/unfocus window for 1.5s to verify unfocused audio path stays stable
                    user32.ShowWindow(hwnd, 6)  # SW_MINIMIZE
                    time.sleep(1.5)
                    break
                time.sleep(0.25)
            still_alive = proc.poll() is None
            if not shot_file or not still_alive:
                raise RuntimeError("audio_bg run did not stay alive while unfocused")
            out_png = qol_dir / "qol_audio_bg_smoke.png"
            _convert_to_png(shot_file, out_png)
            stats = _image_stats(out_png)
            audio_ok = still_alive and stats["nonBlank"]
            receipt["playAudioInBackground"] = {
                "passed": audio_ok,
                "stayedAliveWhileUnfocused": still_alive,
                "pngPath": str(out_png),
                **stats,
            }
            print(
                f"  -> {'PASS' if audio_ok else 'FAIL'} | aliveWhileUnfocused={still_alive} | {out_png}",
                flush=True,
            )
    finally:
        _kill_proc_tree(proc)
        review_flag.unlink(missing_ok=True)

    leftover = _count_running_generals()
    all_ok = (
        receipt["borderless"]["passed"]
        and receipt["unlockedZoom"]["passed"]
        and receipt["playAudioInBackground"]["passed"]
        and not leftover
    )
    receipt["passed"] = all_ok
    receipt["leftoverProcesses"] = leftover
    receipt_path = qol_dir / "qol-visual-receipt.json"
    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(f"[VISUAL-AUDIT] QOL DONE | passed={all_ok} | leftoverProcs={len(leftover)} | receipt={receipt_path}", flush=True)
    return 0 if all_ok else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Phase 2 isolated visual audit runner")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("stage", help="Stage Fixture-OFF runtime + UI overlay + live 94-camp Bridge sessions")
    s.add_argument("--camps-per-mission", type=int, choices=(6, 7, 8, 9), default=7)
    s.add_argument("--pair-specific-camps", action="store_true", default=False)
    s.set_defaults(func=cmd_stage)

    cs = sub.add_parser("capture-shell", help="Capture all 5 shell/menu targets at 800x600, 1280x720, and 2560x1440")
    cs.add_argument("--targets", default="")
    cs.add_argument("--resolutions", default="")
    cs.add_argument("--session", choices=("default", "pair-camps"), default="default")
    cs.add_argument("--timeout", type=float, default=25.0)
    cs.set_defaults(func=cmd_capture_shell)

    clt = sub.add_parser("capture-logic-tabs", help="Capture CAMPAIGN, CAMPAIGN (Boss Gate), ITEMS, and HINTS tabs across resolutions")
    clt.add_argument("--resolutions", default="")
    clt.add_argument("--session", choices=("default", "pair-camps"), default="default")
    clt.add_argument("--timeout", type=float, default=25.0)
    clt.set_defaults(func=cmd_capture_logic_tabs)

    ci = sub.add_parser("capture-ingame", help="Capture in-game HUD/ControlBar, F9 overlay, and ESC Pause Menu at 1280x720 and 2560x1440")
    ci.add_argument("--resolutions", default="")
    ci.add_argument("--map-x", type=int, default=-1)
    ci.add_argument("--map-y", type=int, default=-1)
    ci.add_argument("--launch-x", type=int, default=-1)
    ci.add_argument("--launch-y", type=int, default=-1)
    ci.add_argument("--play-x", type=int, default=-1)
    ci.add_argument("--play-y", type=int, default=-1)
    ci.add_argument("--pause-btn-y800", type=int, default=202)
    ci.add_argument("--load-wait", type=float, default=16.0)
    ci.add_argument("--select-key", choices=("dozer", "cc"), default="dozer")
    ci.set_defaults(func=cmd_capture_ingame)

    cq = sub.add_parser("capture-qol", help="Verify live borderless window, unlocked zoom, and background audio flag (muted)")
    cq.add_argument("--launch-x", type=int, default=1060)
    cq.add_argument("--launch-y", type=int, default=676)
    cq.add_argument("--load-wait", type=float, default=18.0)
    cq.add_argument("--enable-real-audio", action="store_true", default=False)
    cq.set_defaults(func=cmd_capture_qol)

    rm = sub.add_parser(
        "reconcile-manifest",
        help="Headlessly reconcile screenshots/manifest.json from existing PNGs and receipts on disk (0 windows)",
    )
    rm.add_argument("--shots-dir", default="")
    rm.add_argument("--runs-dir", default="")
    rm.set_defaults(func=cmd_reconcile_manifest)
    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
