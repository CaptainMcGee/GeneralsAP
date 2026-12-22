#!/usr/bin/env python3
"""Phase 3 — Full 8-Map Headless AP Seed Playthrough (Sphere 1 -> Victory).

End-to-end headless verification using:
  1. Real Archipelago 0.6.7 seed generation (Main.py -> AP_*.zip) with the
     canonical 8-map Foundry bundle (foundry-content-v2-8maps.json) staged into
     a disposable AP worktree copy (leaving vendor/ and build/archipelago/ untouched).
  2. Real local MultiServer.py on loopback (CREATE_NO_WINDOW, --disable_save).
  3. Real Release GeneralsAPBridge.dll (--once --connect ws://127.0.0.1:<port>).
  4. Real headless generalszh.exe (observedTopLevelWindows == 0 strictly enforced
     on every mission run; Bridge-Outbound.json written ONLY by the real C++ engine).

Usage:
    python scripts/ap_seed_playthrough.py
    python scripts/ap_seed_playthrough.py --seed 20261222 --out-dir build/headless-fixture/runs/phase3_seed_playthrough
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import ap_headless_fixture as fixture  # noqa: E402

DEFAULT_RUNTIME_DIR = REPO_ROOT / "build" / "headless-fixture" / "runtime"
DEFAULT_BRIDGE_DLL = (
    REPO_ROOT
    / "tools"
    / "bridge"
    / "GeneralsAPBridge"
    / "bin"
    / "Release"
    / "net8.0"
    / "GeneralsAPBridge.dll"
)
DEFAULT_AP_WORKTREE_SRC = REPO_ROOT / "build" / "archipelago" / "archipelago-worktree"
DEFAULT_FOUNDRY_BUNDLE = (
    REPO_ROOT
    / "build"
    / "archipelago"
    / "v2-8map-candidate-20261205"
    / "foundry-content-v2-8maps.json"
)
DEFAULT_OUT_DIR = REPO_ROOT / "build" / "headless-fixture" / "runs" / "phase3_seed_playthrough"
DEFAULT_SEED = 20261222
SLOT_NAME = "GeneralsPlaytest"
GAME_NAME = "Command & Conquer Generals: Zero Hour"
BOSS_RUNTIME_KEY = "mission.boss.victory"
MAIN_MAP_ORDER = ("air_force", "laser", "superweapon", "tank", "nuke", "stealth", "toxin")
VICTORY_MEDAL_ITEM_NAMES = (
    "Air Force General Medal",
    "Laser General Medal",
    "Superweapons General Medal",
    "Tank General Medal",
    "Nuke General Medal",
    "Stealth General Medal",
    "Toxin General Medal",
)
STEALTH_DEFENDER_HINTS = ("Burton", "Pathfinder", "Rebel", "Stealth", "Slth_")
AIR_DEFENDER_HINTS = ("Comanche", "Helix")
HEAVY_DEFENDER_HINTS = ("Overlord", "Emperor", "Paladin", "BattleMaster")

NO_WINDOW_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _hidden_startupinfo() -> Any:
    if os.name != "nt":
        return None
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = 0  # SW_HIDE
    return si


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _log(msg: str) -> None:
    print(f"[phase3-playthrough] {msg}", flush=True)


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _terminate_tree(proc: subprocess.Popen[str]) -> None:
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            creationflags=NO_WINDOW_FLAGS,
            startupinfo=_hidden_startupinfo(),
        )
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
        return
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)


def _stage_ap_worktree(src_worktree: Path, foundry_bundle: Path, dst_worktree: Path) -> None:
    if not src_worktree.is_dir():
        raise FileNotFoundError(f"AP worktree source missing: {src_worktree}")
    if not foundry_bundle.is_file():
        raise FileNotFoundError(f"Foundry bundle missing: {foundry_bundle}")
    if dst_worktree.exists():
        shutil.rmtree(dst_worktree)

    def copy_or_link(s: str, d: str) -> None:
        try:
            os.link(s, d)
        except OSError:
            shutil.copy2(s, d)

    shutil.copytree(
        src_worktree,
        dst_worktree,
        copy_function=copy_or_link,
        ignore=shutil.ignore_patterns("__pycache__", ".git"),
    )
    data_dir = dst_worktree / "worlds" / "generalszh" / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(foundry_bundle, data_dir / "foundry-content.json")


def _generate_seed_zip(ap_worktree: Path, out_dir: Path, seed: int, content_mode: str) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    code = f"""
import logging, sys, warnings
from argparse import Namespace
from pathlib import Path

sys.path.insert(0, {str(ap_worktree)!r})
logging.basicConfig(level=logging.CRITICAL)
warnings.filterwarnings("ignore")

from BaseClasses import PlandoOptions
from Main import main as generate_multiworld
from worlds.AutoWorld import AutoWorldRegister
from worlds.generalszh import constants

game = constants.GAME_NAME
world_type = AutoWorldRegister.world_types[game]
args = Namespace()
args.multi = 1
args.outputpath = {str(out_dir)!r}
args.outputname = f"Phase3_{seed}"
args.race = False
args.plando = PlandoOptions.from_option_string("")
args.game = {{1: game}}
args.name = {{1: {SLOT_NAME!r}}}
args.sprite = {{1: ""}}
args.sprite_pool = {{1: []}}
args.csv_output = False
args.skip_output = False
args.spoiler_only = False
args.spoiler = 1
args.skip_prog_balancing = True

for option_name, option in world_type.options_dataclass.type_hints.items():
    setattr(args, option_name, {{1: option.from_any(option.default)}})

opts = {{
    "content_mode": {content_mode!r},
    "reward_mode": "permanent",
    "initial_cash": 5000,
    "unlock_preset": "default",
    "unit_unlock_mode": "grouped",
    "starting_generals_usa": "air_force",
    "starting_generals_china": "tank",
    "starting_generals_gla": "toxin",
    "general_promotions": "shuffled_optional",
    "trap_percent": 0,
}}
for k, v in opts.items():
    getattr(args, k)[1] = world_type.options_dataclass.type_hints[k].from_any(v)

generate_multiworld(args, seed={seed})
print("PHASE3_AP_ZIP_READY")
"""
    env = os.environ.copy()
    env["SKIP_REQUIREMENTS_UPDATE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    res = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(ap_worktree),
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=120,
        creationflags=NO_WINDOW_FLAGS,
        startupinfo=_hidden_startupinfo(),
    )
    if res.returncode != 0 or "PHASE3_AP_ZIP_READY" not in res.stdout:
        raise RuntimeError(
            f"Seed generation failed rc={res.returncode}\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
        )
    zips = sorted(out_dir.glob("AP_*.zip"), key=lambda p: p.stat().st_mtime)
    if not zips:
        raise FileNotFoundError(f"No AP_*.zip produced in {out_dir}")
    return zips[-1]


def _wait_for_port(port: int, proc: subprocess.Popen[str], log_path: Path, timeout: float = 30.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            txt = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
            raise RuntimeError(f"MultiServer exited early before listening on {port}:\n{txt}")
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return
        except OSError:
            time.sleep(0.15)
    txt = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
    raise TimeoutError(f"MultiServer did not listen on {port} within {timeout}s:\n{txt}")


def _start_ap_server(ap_worktree: Path, zip_path: Path, log_path: Path) -> tuple[subprocess.Popen[str], str, Any]:
    port = _find_free_port()
    env = os.environ.copy()
    env["SKIP_REQUIREMENTS_UPDATE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    log_handle = log_path.open("w", encoding="utf-8")
    proc = subprocess.Popen(
        [
            sys.executable,
            "-u",
            str(ap_worktree / "MultiServer.py"),
            str(zip_path),
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--disable_save",
            "--loglevel",
            "info",
        ],
        cwd=str(ap_worktree),
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=log_handle,
        stderr=subprocess.STDOUT,
        text=True,
        creationflags=NO_WINDOW_FLAGS,
        startupinfo=_hidden_startupinfo(),
    )
    try:
        _wait_for_port(port, proc, log_path)
    except Exception:
        _terminate_tree(proc)
        log_handle.close()
        raise
    return proc, f"ws://127.0.0.1:{port}", log_handle


def _run_bridge_once(bridge_dll: Path, archipelago_dir: Path, server_url: str, *extra: str) -> None:
    cmd = [
        "dotnet",
        str(bridge_dll),
        "--once",
        "--connect",
        server_url,
        "--slot-name",
        SLOT_NAME,
        "--archipelago-dir",
        str(archipelago_dir),
        "--poll-interval",
        "0.1",
        *extra,
    ]
    res = subprocess.run(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=45,
        creationflags=NO_WINDOW_FLAGS,
        startupinfo=_hidden_startupinfo(),
    )
    if res.returncode != 0:
        raise RuntimeError(
            f"GeneralsAPBridge failed rc={res.returncode}\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
        )


def _network_item_id(network_item: Any) -> int | None:
    if isinstance(network_item, dict) and "item" in network_item:
        return int(network_item["item"])
    if isinstance(network_item, list) and network_item:
        return int(network_item[0])
    return None


async def _query_server_state_async(server_url: str) -> dict[str, Any]:
    import websockets

    async with websockets.connect(server_url) as ws:
        item_name_by_id: dict[int, str] = {}
        received_item_names: list[str] = []
        checked_locations: list[int] = []
        connected = False
        saw_items = False
        deadline = time.monotonic() + 20.0
        while time.monotonic() < deadline:
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=1.0)
            except TimeoutError:
                if connected and saw_items:
                    break
                continue
            for pkt in json.loads(raw):
                cmd = pkt.get("cmd")
                if cmd == "RoomInfo":
                    await ws.send(json.dumps([{"cmd": "GetDataPackage", "games": [GAME_NAME]}]))
                elif cmd == "DataPackage":
                    gp = pkt.get("data", {}).get("games", {}).get(GAME_NAME, {})
                    for name, iid in gp.get("item_name_to_id", {}).items():
                        item_name_by_id[int(iid)] = str(name)
                    await ws.send(json.dumps([{
                        "cmd": "Connect",
                        "password": None,
                        "game": GAME_NAME,
                        "name": SLOT_NAME,
                        "uuid": "generalsap-phase3-observer",
                        "version": {"major": 0, "minor": 6, "build": 7, "class": "Version"},
                        "items_handling": 0b111,
                        "tags": ["GeneralsAPPhase3Observer"],
                        "slot_data": False,
                    }]))
                elif cmd == "Connected":
                    connected = True
                    checked_locations = [int(x) for x in pkt.get("checked_locations", [])]
                elif cmd == "ReceivedItems":
                    saw_items = True
                    for ni in pkt.get("items", []):
                        iid = _network_item_id(ni)
                        if iid is not None and iid in item_name_by_id:
                            received_item_names.append(item_name_by_id[iid])
            if connected and saw_items:
                try:
                    raw2 = await asyncio.wait_for(ws.recv(), timeout=0.5)
                except TimeoutError:
                    break
                for pkt in json.loads(raw2):
                    if pkt.get("cmd") == "ReceivedItems":
                        for ni in pkt.get("items", []):
                            iid = _network_item_id(ni)
                            if iid is not None and iid in item_name_by_id:
                                received_item_names.append(item_name_by_id[iid])
                break
        return {
            "receivedItemNames": received_item_names,
            "checkedLocations": sorted(set(checked_locations)),
        }


def _collect_owned_medals(inbound: dict[str, Any]) -> list[str]:
    medals = inbound.get("receivedVictoryMedals") or []
    return sorted({str(m) for m in medals})


def _choose_next_mission(
    logic_state: dict[str, Any],
    preferred_map_order: tuple[str, ...] = MAIN_MAP_ORDER,
) -> dict[str, Any] | None:
    """Pick the highest-value legal, entry-allowed main-map visit from Logic-Map-State.json."""
    maps = logic_state.get("maps") or {}
    candidates: list[tuple[tuple[int, int, int, int], dict[str, Any]]] = []

    for map_idx, mk in enumerate(preferred_map_order):
        mdata = maps.get(mk)
        if not isinstance(mdata, dict):
            continue
        if not mdata.get("entryAllowed"):
            continue
        routes = mdata.get("routes") or {}
        camps = mdata.get("camps") or []
        victory_unchecked = mdata.get("victoryStatus") == "unchecked"

        for gk, route in routes.items():
            if not isinstance(route, dict):
                continue
            if not (route.get("legal") and route.get("unlocked") and route.get("entryAllowed")):
                continue
            can_win = bool(route.get("win")) and victory_unchecked
            camp_targets: list[dict[str, Any]] = []
            unit_count = 0
            for camp in camps:
                sbg = (camp.get("stateByGeneral") or {}).get(gk) or {}
                if sbg.get("state") not in ("green_strong", "green"):
                    continue
                rem_units = [
                    u for u in (camp.get("units") or [])
                    if u.get("status") == "unchecked"
                ]
                if rem_units:
                    camp_targets.append({
                        "clusterKey": camp.get("clusterKey"),
                        "clusterId": camp.get("clusterId"),
                        "tier": camp.get("tier"),
                        "offIsland": bool(camp.get("offIsland")),
                        "units": rem_units,
                    })
                    unit_count += len(rem_units)

            if unit_count == 0 and not can_win:
                continue

            # Prefer finishing a mission Victory when available, then clearing the most in-logic checks in one visit.
            score = (
                1 if can_win else 0,
                unit_count + (1 if can_win else 0),
                1 if gk == mdata.get("bestGeneral") else 0,
                -map_idx,
            )
            candidates.append((
                score,
                {
                    "mapKey": mk,
                    "mapLeaf": mdata["mapLeaf"],
                    "playerGeneral": gk,
                    "claimVictory": can_win,
                    "victoryRuntimeKey": mdata["victoryRuntimeKey"],
                    "victoryLocationId": int(mdata["victoryLocationId"]),
                    "camps": camp_targets,
                    "unitCount": unit_count,
                },
            ))

    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates[0][1]


def _choose_boss_general(logic_state: dict[str, Any]) -> tuple[str, dict[str, Any]] | None:
    boss = (logic_state.get("maps") or {}).get("boss") or {}
    if not boss.get("entryAllowed"):
        return None
    routes = boss.get("routes") or {}
    legal_routes: list[tuple[tuple[int, int, int], str]] = []
    for gk, route in routes.items():
        if not isinstance(route, dict):
            continue
        if not (route.get("legal") and route.get("unlocked") and route.get("entryAllowed")):
            continue
        score = (
            1 if route.get("win") else 0,
            1 if route.get("hold") else 0,
            1 if route.get("opening") else 0,
        )
        legal_routes.append((score, gk))
    if not legal_routes:
        return None
    legal_routes.sort(reverse=True)
    return legal_routes[0][1], boss


def _build_mission_scenario(
    scenario_id: str,
    plan: dict[str, Any],
) -> tuple[dict[str, Any], list[str], list[int]]:
    actions: list[dict[str, Any]] = [
        {"type": "fast_forward", "frames": 45},
    ]
    expected_keys: list[str] = []
    expected_loc_ids: list[int] = []

    for camp_idx, camp in enumerate(plan["camps"], start=1):
        units = camp["units"]
        if not units:
            continue
        off_island = bool(camp["offIsland"])
        anchor_rk = str(units[0]["runtimeKey"])
        tpls = [str(u["template"]) for u in units]
        needs_det = any(any(h in t for h in STEALTH_DEFENDER_HINTS) for t in tpls)
        has_air = any(any(h in t for h in AIR_DEFENDER_HINTS) for t in tpls)
        is_hard = str(camp.get("tier", "")).lower() == "hard"

        if needs_det:
            actions.append({
                "type": "spawn_unit",
                "template": "ChinaVehicleListeningOutpost",
                "owner": "local",
                "count": 1,
                "pos": {"anchorCheckId": anchor_rk, "dx": -190, "dy": 0},
            })

        despawn_templates: list[str] = []
        if off_island:
            despawn_templates.append("ChinaVehicleHelix")
            actions.append({
                "type": "spawn_unit",
                "template": "ChinaVehicleHelix",
                "owner": "local",
                "count": 10 if is_hard else 6,
                "veterancy": 3,
                "upgrades": ["Upgrade_ChinaHelixGattlingCannon"],
                "pos": {"anchorCheckId": anchor_rk, "dx": -110, "dy": 0},
            })
        else:
            despawn_templates.append("ChinaTankOverlord")
            actions.append({
                "type": "spawn_unit",
                "template": "ChinaTankOverlord",
                "owner": "local",
                "count": 12 if is_hard else 6,
                "veterancy": 3,
                "upgrades": ["Upgrade_ChinaOverlordGattlingCannon", "Upgrade_ChinaUraniumShells"],
                "pos": {"anchorCheckId": anchor_rk, "dx": -110, "dy": 0},
            })
            if has_air:
                despawn_templates.append("ChinaTankGattling")
                actions.append({
                    "type": "spawn_unit",
                    "template": "ChinaTankGattling",
                    "owner": "local",
                    "count": 10 if is_hard else 6,
                    "veterancy": 3,
                    "upgrades": ["Upgrade_ChinaChainGuns"],
                    "pos": {"anchorCheckId": anchor_rk, "dx": -150, "dy": 45},
                })

        for u in units:
            rk = str(u["runtimeKey"])
            loc_id = int(u["apLocationId"])
            expected_keys.append(rk)
            expected_loc_ids.append(loc_id)
            actions.append({
                "type": "command",
                "verb": "force_attack",
                "combatOnly": True,
                "targetCheckId": rk,
                "allowMissingTarget": True,
            })
            actions.append({
                "type": "fast_forward",
                "untilCheckComplete": rk,
                "maxFrames": 1200,
            })
            actions.append({
                "type": "assert",
                "label": f"cleared_{rk}",
                "checkComplete": rk,
            })

        for dtpl in despawn_templates:
            actions.append({
                "type": "command",
                "verb": "despawn",
                "template": dtpl,
                "allowEmptySelector": True,
            })

    if plan["claimVictory"]:
        vk = str(plan["victoryRuntimeKey"])
        expected_keys.append(vk)
        expected_loc_ids.append(int(plan["victoryLocationId"]))
        actions.append({
            "type": "assert",
            "label": f"victory_not_complete_before_{plan['mapKey']}",
            "checkNotComplete": vk,
        })
        actions.append({"type": "trigger_victory", "quick": True})
        actions.append({"type": "fast_forward", "untilVictory": True, "maxFrames": 180})
        actions.append({
            "type": "assert",
            "label": f"victory_recorded_{plan['mapKey']}",
            "isVictorious": True,
            "checkComplete": vk,
            "outboundHasCheck": vk,
        })

    if expected_keys:
        actions.append({
            "type": "assert",
            "label": f"outbound_exported_{plan['mapKey']}",
            "outboundHasCheck": expected_keys,
        })

    doc: dict[str, Any] = {
        "scenarioId": scenario_id,
        "description": (
            f"Phase 3 live AP playthrough sphere visit on {plan['mapKey']} "
            f"({plan['mapLeaf']}) as {plan['playerGeneral']} "
            f"({plan['unitCount']} camp checks, claimVictory={plan['claimVictory']})."
        ),
        "map": plan["mapLeaf"],
        "playerGeneral": plan["playerGeneral"],
        "difficulty": "normal",
        "allowTriggerVictory": bool(plan["claimVictory"]),
        "telemetryIntervalFrames": 30,
        "maxFrames": max(3000, 1200 * max(1, len(expected_keys))),
        "maxWallClockSeconds": max(120, 20 * max(1, len(expected_keys))),
        "runnerSetup": {"mode": "live_external"},
        "actions": actions,
    }
    return doc, expected_keys, expected_loc_ids


def _build_boss_scenario(
    scenario_id: str,
    boss_map: dict[str, Any],
    player_general: str,
) -> dict[str, Any]:
    return {
        "scenarioId": scenario_id,
        "description": f"Phase 3 Boss mission victory on {boss_map['mapLeaf']} as {player_general} after 7/7 medals.",
        "map": boss_map["mapLeaf"],
        "playerGeneral": player_general,
        "difficulty": "normal",
        "allowTriggerVictory": True,
        "telemetryIntervalFrames": 15,
        "maxFrames": 1800,
        "maxWallClockSeconds": 90,
        "runnerSetup": {"mode": "live_external"},
        "actions": [
            {"type": "fast_forward", "frames": 45},
            {
                "type": "assert",
                "label": "boss_not_complete_before_victory",
                "checkNotComplete": BOSS_RUNTIME_KEY,
            },
            {"type": "trigger_victory", "quick": True},
            {"type": "fast_forward", "untilVictory": True, "maxFrames": 180},
            {
                "type": "assert",
                "label": "boss_victory_exported_to_bridge",
                "isVictorious": True,
                "checkComplete": BOSS_RUNTIME_KEY,
                "outboundHasCheck": BOSS_RUNTIME_KEY,
            },
        ],
    }


def _write_markdown_report(out_dir: Path, receipt: dict[str, Any]) -> Path:
    lines = [
        "# Phase 3 — Full 8-Map Headless AP Seed Playthrough Report",
        "",
        f"- **Status:** {'PASS' if receipt['passed'] else 'FAIL'}",
        f"- **Seed:** `{receipt['seed']}` (`{receipt['contentMode']}`, slot `{receipt['slotName']}`)",
        f"- **Boss Locked Before 7 Medals (negative control):** `{receipt['bossLockedBeforeMedals']}` (`{receipt['bossLockedReasonBefore']}`)",
        f"- **Medals Collected:** `{len(receipt['medalsCollected'])}/7` — `{', '.join(receipt['medalsCollected'])}`",
        f"- **Goal Completed On Real AP Server (`CLIENT_GOAL = 30`):** `{receipt['goalCompletedOnServer']}`",
        f"- **Total Spheres / Mission Runs:** `{receipt['totalSpheres']}`",
        f"- **Total Checks Cleared:** `{receipt['totalChecksCleared']}` (Server checked after goal auto-release: `{receipt['serverCheckedLocationCount']}`, auto-released: `{receipt['serverAutoReleasedLocationCount']}`)",
        f"- **Total Items Received From Real Server:** `{receipt['totalItemsReceived']}` (pre-goal earned: `{receipt['earnedItemsBeforeGoalCount']}`)",
        f"- **Boss Victory Is Goal Event Only (not in server checkedLocations):** `{receipt['bossVictoryExcludedFromServerLocations']}`",
        f"- **Maps Visited:** `{', '.join(receipt['mapsVisited'])}` ({len(receipt['mapsVisited'])}/8)",
        f"- **Max Observed Top-Level Windows:** `{receipt['maxObservedTopLevelWindows']}` (strictly headless)",
        f"- **Fresh Reconnect Replay Verified:** `{receipt['reconnectVerified']}`",
        f"- **Total Wall Clock:** `{receipt['totalWallClockSeconds']}s`",
        "",
        "## Binary & Data SHA-256 Hashes",
        "",
        f"- `multidataZip`: `{receipt['hashes']['multidataZip']}`",
        f"- `foundryBundle`: `{receipt['hashes']['foundryBundle']}`",
        f"- `slotData`: `{receipt['hashes']['slotData']}`",
        f"- `runtimeExe`: `{receipt['hashes']['runtimeExe']}`",
        f"- `bridgeDll`: `{receipt['hashes']['bridgeDll']}`",
        "",
        "## Sphere-by-Sphere Log",
        "",
        "| Sphere | Map | General | Cleared | Victory | New Items | Medals | Frames | Wall (s) | Windows |",
        "|---:|---|---|---:|:---:|---:|---:|---:|---:|---:|",
    ]
    for s in receipt["spheres"]:
        lines.append(
            f"| {s['sphere']} | `{s['mapKey']}` | `{s['playerGeneral']}` "
            f"| {s['checksClearedCount']} | {'YES' if s['claimedVictory'] else 'no'} "
            f"| {s['newItemsCount']} | {s['medalsCount']}/7 | {s['finalFrame']} "
            f"| {s['wallClockSeconds']} | {s['observedTopLevelWindows']} |"
        )
    lines.append("")
    report_path = out_dir / "REPORT.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return report_path


def run_playthrough(
    *,
    seed: int,
    content_mode: str,
    out_dir: Path,
    runtime_dir: Path,
    bridge_dll: Path,
    ap_worktree_src: Path,
    foundry_bundle: Path,
    max_spheres: int,
) -> dict[str, Any]:
    t_start = time.monotonic()
    out_dir = out_dir.resolve()
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    runtime_exe = runtime_dir / "generalszh.exe"
    if not runtime_exe.is_file():
        raise FileNotFoundError(f"Headless runtime exe missing: {runtime_exe}")
    if not bridge_dll.is_file():
        raise FileNotFoundError(f"Release Bridge DLL missing: {bridge_dll}")

    staged_wt = out_dir / "ap-worktree"
    zips_dir = out_dir / "multidata"
    user_data_dir = out_dir / "UserData"
    arch_dir = user_data_dir / "Archipelago"
    scenarios_dir = out_dir / "scenarios"
    runs_dir = out_dir / "runs"
    for d in (arch_dir, user_data_dir / "Save", scenarios_dir, runs_dir):
        d.mkdir(parents=True, exist_ok=True)

    _log(f"staging disposable AP worktree with {foundry_bundle.name}")
    _stage_ap_worktree(ap_worktree_src, foundry_bundle, staged_wt)

    _log(f"generating real AP 0.6.7 seed {seed} (content_mode={content_mode})")
    zip_path = _generate_seed_zip(staged_wt, zips_dir, seed, content_mode)
    _log(f"generated {zip_path.name}")

    server_log = out_dir / "ap-server.log"
    server_proc: subprocess.Popen[str] | None = None
    server_log_handle: Any = None
    spheres: list[dict[str, Any]] = []
    max_windows = 0

    try:
        server_proc, server_url, server_log_handle = _start_ap_server(staged_wt, zip_path, server_log)
        _log(f"started real MultiServer.py at {server_url}")

        _run_bridge_once(bridge_dll, arch_dir, server_url, "--reset-session")
        slot_data_path = arch_dir / "Seed-Slot-Data.json"
        inbound_path = arch_dir / "Bridge-Inbound.json"
        status_path = arch_dir / "Bridge-Status.json"
        logic_path = arch_dir / "Logic-Map-State.json"
        session_path = arch_dir / "BridgeSession.json"

        for req in (slot_data_path, inbound_path, status_path, logic_path, session_path):
            if not req.is_file():
                raise RuntimeError(f"Initial Bridge sync did not create {req.name}")

        status = _load_json(status_path)
        if not (status.get("authenticated") and status.get("itemHistorySynced")):
            raise RuntimeError(f"Initial Bridge status not synced: {status}")

        logic = _load_json(logic_path)
        boss_init = (logic.get("maps") or {}).get("boss") or {}
        boss_locked_before = not bool(boss_init.get("entryAllowed"))
        boss_locked_reason = str(boss_init.get("entryReason", ""))
        if not boss_locked_before:
            raise AssertionError(f"Negative control failed: boss entryAllowed was True before 7 medals: {boss_init}")
        _log(f"negative control PASS: boss locked before medals ({boss_locked_reason})")

        prev_item_count = len((_load_json(inbound_path)).get("receivedItems") or [])
        prev_ack_count = len(status.get("acknowledgedLocations") or [])
        goal_reached = False
        maps_visited: list[str] = []
        total_checks_cleared = 0

        for sphere_num in range(1, max_spheres + 1):
            logic = _load_json(logic_path)
            inbound = _load_json(inbound_path)
            owned_medals = _collect_owned_medals(inbound)

            if len(owned_medals) >= 7:
                boss_choice = _choose_boss_general(logic)
                if boss_choice is not None:
                    boss_gen, boss_map = boss_choice
                    boss_route = (boss_map.get("routes") or {}).get(boss_gen) or {}
                    # Only defer boss if win isn't true yet AND there are still in-logic main-map checks to earn upgrades.
                    next_main = None if boss_route.get("win") else _choose_next_mission(logic)
                    if next_main is None:
                        sc_id = f"s{sphere_num:02d}_boss_{boss_gen}"
                        sc_doc = _build_boss_scenario(sc_id, boss_map, boss_gen)
                        sc_path = scenarios_dir / f"{sc_id}.json"
                        sc_path.write_text(json.dumps(sc_doc, indent=2) + "\n", encoding="utf-8")

                        _log(f"sphere {sphere_num}: ENTERING BOSS as {boss_gen} (medals={len(owned_medals)}/7)")
                        receipt_run = fixture.run_scenario(
                            scenario_path=sc_path,
                            runtime_dir=runtime_dir,
                            out_dir=runs_dir / sc_id,
                            timeout_sec=120.0,
                            user_data_dir=user_data_dir,
                        )
                        max_windows = max(max_windows, int(receipt_run["observedTopLevelWindows"]))
                        if not receipt_run["passed"]:
                            summary = receipt_run.get("summary") or {}
                            raise RuntimeError(
                                f"Boss mission run failed: {summary.get('failureReason')} "
                                f"(windows={receipt_run['observedTopLevelWindows']})"
                            )
                        _run_bridge_once(bridge_dll, arch_dir, server_url)
                        status = _load_json(status_path)
                        inbound_after = _load_json(inbound_path)
                        cur_items = len(inbound_after.get("receivedItems") or [])
                        maps_visited.append("boss")
                        spheres.append({
                            "sphere": sphere_num,
                            "mapKey": "boss",
                            "playerGeneral": boss_gen,
                            "checksClearedCount": 0,
                            "claimedVictory": True,
                            "newItemsCount": cur_items - prev_item_count,
                            "medalsCount": len(owned_medals),
                            "finalFrame": (receipt_run.get("summary") or {}).get("finalFrame", 0),
                            "wallClockSeconds": receipt_run["wallClockSeconds"],
                            "observedTopLevelWindows": receipt_run["observedTopLevelWindows"],
                            "scenarioReceiptPath": str(runs_dir / sc_id / "runner-receipt.json"),
                        })
                        prev_item_count = cur_items
                        goal_reached = True
                        _log(f"sphere {sphere_num}: BOSS DEFEATED & submitted to real AP server!")
                        break

            plan = _choose_next_mission(logic)
            if plan is None:
                raise RuntimeError(
                    f"Logic deadlock at sphere {sphere_num}: medals={owned_medals} ({len(owned_medals)}/7), "
                    f"no legal in-logic main-map checks remaining."
                )

            sc_id = f"s{sphere_num:02d}_{plan['mapKey']}_{plan['playerGeneral']}"
            sc_doc, expected_keys, expected_loc_ids = _build_mission_scenario(sc_id, plan)
            sc_path = scenarios_dir / f"{sc_id}.json"
            sc_path.write_text(json.dumps(sc_doc, indent=2) + "\n", encoding="utf-8")

            _log(
                f"sphere {sphere_num}: {plan['mapKey']} as {plan['playerGeneral']} "
                f"({plan['unitCount']} camp checks, victory={plan['claimVictory']}, medals={len(owned_medals)}/7)"
            )
            receipt_run = fixture.run_scenario(
                scenario_path=sc_path,
                runtime_dir=runtime_dir,
                out_dir=runs_dir / sc_id,
                timeout_sec=max(180.0, 25.0 * max(1, len(expected_keys))),
                user_data_dir=user_data_dir,
            )
            max_windows = max(max_windows, int(receipt_run["observedTopLevelWindows"]))
            if not receipt_run["passed"]:
                summary = receipt_run.get("summary") or {}
                raise RuntimeError(
                    f"Sphere {sphere_num} ({sc_id}) failed: {summary.get('failureReason')} "
                    f"| failedAction={summary.get('failedAction')} "
                    f"| windows={receipt_run['observedTopLevelWindows']}"
                )

            outbound_path = arch_dir / "Bridge-Outbound.json"
            if not outbound_path.is_file():
                raise RuntimeError(f"Engine did not write Bridge-Outbound.json after {sc_id}")

            _run_bridge_once(bridge_dll, arch_dir, server_url)
            # In --once mode ApNetworkBridge waits 250ms after sending LocationChecks
            # without draining the reply RoomUpdate/ReceivedItems packets; run a clean
            # follow-up pull so Bridge-Status.json, Bridge-Inbound.json, and Logic-Map-State.json
            # reflect the real AP server's acknowledged locations and newly sent items.
            _run_bridge_once(bridge_dll, arch_dir, server_url)
            status = _load_json(status_path)
            inbound_after = _load_json(inbound_path)
            ack_set = {int(x) for x in status.get("acknowledgedLocations") or []}
            missing_ack = sorted(set(expected_loc_ids) - ack_set)
            if missing_ack:
                raise AssertionError(
                    f"Sphere {sphere_num} ({sc_id}): real AP server did not acknowledge locations {missing_ack}"
                )

            cur_items = len(inbound_after.get("receivedItems") or [])
            cur_medals = _collect_owned_medals(inbound_after)
            total_checks_cleared += len(expected_keys)
            if plan["mapKey"] not in maps_visited:
                maps_visited.append(plan["mapKey"])

            spheres.append({
                "sphere": sphere_num,
                "mapKey": plan["mapKey"],
                "playerGeneral": plan["playerGeneral"],
                "checksClearedCount": len(expected_keys),
                "claimedVictory": bool(plan["claimVictory"]),
                "newItemsCount": cur_items - prev_item_count,
                "medalsCount": len(cur_medals),
                "finalFrame": (receipt_run.get("summary") or {}).get("finalFrame", 0),
                "wallClockSeconds": receipt_run["wallClockSeconds"],
                "observedTopLevelWindows": receipt_run["observedTopLevelWindows"],
                "scenarioReceiptPath": str(runs_dir / sc_id / "runner-receipt.json"),
            })
            _log(
                f"  -> OK | ack={len(ack_set)} (+{len(ack_set) - prev_ack_count}) "
                f"| +{cur_items - prev_item_count} items | medals={len(cur_medals)}/7 "
                f"| windows={receipt_run['observedTopLevelWindows']} | {receipt_run['wallClockSeconds']}s"
            )
            prev_item_count = cur_items
            prev_ack_count = len(ack_set)

        if not goal_reached:
            raise RuntimeError(f"Did not reach Boss victory within {max_spheres} spheres")

        # Post-victory real AP server verification
        obs = asyncio.run(_query_server_state_async(server_url))
        item_names = obs["receivedItemNames"]
        medal_counts = {name: item_names.count(name) for name in VICTORY_MEDAL_ITEM_NAMES}
        missing_medals = [name for name, c in medal_counts.items() if c != 1]
        if missing_medals:
            raise AssertionError(f"Server item history missing medals: {medal_counts}")
        if "Boss General Medal" in item_names:
            raise AssertionError("Boss General Medal must never exist in received AP items")
        if "Victory" in item_names:
            raise AssertionError("Victory must remain locked to Boss goal event, not arrive as normal item")

        # Verify MultiServer.py recorded goal completion (CLIENT_GOAL = 30)
        server_log_text = server_log.read_text(encoding="utf-8", errors="replace") if server_log.exists() else ""
        goal_completed_on_server = (
            f"{SLOT_NAME}" in server_log_text and "completed their goal" in server_log_text.lower()
        )
        if not goal_completed_on_server:
            raise AssertionError(
                f"MultiServer.py log did not confirm goal completion for {SLOT_NAME}.\n"
                f"Tail:\n{server_log_text[-2000:]}"
            )

        # Fresh reconnect replay check (note: MultiServer auto-release on CLIENT_GOAL=30
        # marks remaining unchecked locations as checked after victory, and boss victory
        # is a goal event rather than a normal AP location).
        reconnect_dir = out_dir / "ReconnectProfile"
        reconnect_dir.mkdir(parents=True, exist_ok=True)
        _run_bridge_once(bridge_dll, reconnect_dir, server_url, "--reset-session")
        orig_sess = _load_json(session_path)
        replay_sess = _load_json(reconnect_dir / "BridgeSession.json")
        slot_data_final = _load_json(slot_data_path)
        boss_loc_id = int(slot_data_final["maps"]["boss"]["missionVictory"]["apLocationId"])
        orig_non_goal = {int(x) for x in orig_sess.get("completedLocations") or []} - {boss_loc_id}
        replay_locs = {int(x) for x in replay_sess.get("completedLocations") or []}
        server_locs = {int(x) for x in obs["checkedLocations"]}
        orig_items = orig_sess.get("receivedItems") or []
        replay_items = replay_sess.get("receivedItems") or []
        orig_item_keys = [(i.get("sequence"), i.get("apItemId"), i.get("kind")) for i in orig_items]
        replay_item_keys = [(i.get("sequence"), i.get("apItemId"), i.get("kind")) for i in replay_items]
        reconnect_verified = (
            orig_non_goal.issubset(replay_locs)
            and replay_locs == server_locs
            and boss_loc_id not in server_locs
            and replay_item_keys[:len(orig_item_keys)] == orig_item_keys
        )
        if not reconnect_verified:
            raise AssertionError(
                f"Fresh reconnect verification failed: "
                f"missing_earned={sorted(orig_non_goal - replay_locs)}, "
                f"replay_vs_server_diff={sorted(replay_locs ^ server_locs)}, "
                f"boss_in_server={boss_loc_id in server_locs}, "
                f"orig_items={len(orig_items)}, replay_items={len(replay_items)}"
            )

        final_inbound = _load_json(inbound_path)
        final_medals = _collect_owned_medals(final_inbound)
        ordered_maps = [m for m in (*MAIN_MAP_ORDER, "boss") if m in maps_visited]

        receipt = {
            "passed": max_windows == 0 and goal_completed_on_server and boss_locked_before and reconnect_verified,
            "seed": seed,
            "slotName": SLOT_NAME,
            "contentMode": content_mode,
            "bossLockedBeforeMedals": boss_locked_before,
            "bossLockedReasonBefore": boss_locked_reason,
            "goalCompletedOnServer": goal_completed_on_server,
            "bossVictoryExcludedFromServerLocations": boss_loc_id not in server_locs,
            "reconnectVerified": reconnect_verified,
            "medalsCollected": final_medals,
            "medalCounts": medal_counts,
            "totalSpheres": len(spheres),
            "totalChecksCleared": total_checks_cleared,
            "serverCheckedLocationCount": len(obs["checkedLocations"]),
            "serverAutoReleasedLocationCount": max(0, len(obs["checkedLocations"]) - total_checks_cleared),
            "totalItemsReceived": len(item_names),
            "earnedItemsBeforeGoalCount": len(orig_items),
            "mapsVisited": ordered_maps,
            "maxObservedTopLevelWindows": max_windows,
            "totalWallClockSeconds": round(time.monotonic() - t_start, 3),
            "hashes": {
                "multidataZip": _sha256_file(zip_path),
                "foundryBundle": _sha256_file(foundry_bundle),
                "slotData": _sha256_file(slot_data_path),
                "runtimeExe": _sha256_file(runtime_exe),
                "bridgeDll": _sha256_file(bridge_dll),
            },
            "spheres": spheres,
        }
        receipt_path = out_dir / "playthrough-receipt.json"
        receipt_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        report_path = _write_markdown_report(out_dir, receipt)
        _log(f"PASS! Receipt: {receipt_path}")
        _log(f"PASS! Report:  {report_path}")
        return receipt
    finally:
        if server_proc is not None:
            _terminate_tree(server_proc)
        if server_log_handle is not None:
            server_log_handle.close()


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seed", type=int, default=DEFAULT_SEED)
    p.add_argument("--content-mode", default="combat_lab_v2")
    p.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    p.add_argument("--runtime-dir", type=Path, default=DEFAULT_RUNTIME_DIR)
    p.add_argument("--bridge-dll", type=Path, default=DEFAULT_BRIDGE_DLL)
    p.add_argument("--ap-worktree-src", type=Path, default=DEFAULT_AP_WORKTREE_SRC)
    p.add_argument("--foundry-bundle", type=Path, default=DEFAULT_FOUNDRY_BUNDLE)
    p.add_argument("--max-spheres", type=int, default=40)
    return p.parse_args()


def main() -> int:
    args = parse_args()
    receipt = run_playthrough(
        seed=args.seed,
        content_mode=args.content_mode,
        out_dir=args.out_dir,
        runtime_dir=args.runtime_dir,
        bridge_dll=args.bridge_dll,
        ap_worktree_src=args.ap_worktree_src,
        foundry_bundle=args.foundry_bundle,
        max_spheres=args.max_spheres,
    )
    return 0 if receipt["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
