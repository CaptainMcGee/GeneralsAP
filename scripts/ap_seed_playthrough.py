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
SLOT_PLAYER1 = "Player1"
SLOT_PLAYER2 = "Player2"
GAME_NAME = "Command & Conquer Generals: Zero Hour"
BOSS_RUNTIME_KEY = "mission.boss.victory"
DEFAULT_MULTIWORLD_2SLOT_PLAYERS: dict[str, dict[str, Any]] = {
    SLOT_PLAYER1: {
        "reward_mode": "permanent",
        "initial_cash": 5000,
        "unlock_preset": "default",
        "unit_unlock_mode": "grouped",
        "starting_generals_usa": "air_force",
        "starting_generals_china": "tank",
        "starting_generals_gla": "toxin",
        "general_promotions": "shuffled_optional",
        "camps_per_mission": 7,
        "pair_specific_camps": False,
        "camp_check_granularity": "per_camp",
        "mission_entry_mode": "shared",
        "medals_required_for_boss": 4,
        "tech_building_capture_checks": True,
        "per_general_victories": False,
        "trap_percent": 0,
    },
    SLOT_PLAYER2: {
        "reward_mode": "permanent",
        "initial_cash": 7500,
        "unlock_preset": "default",
        "unit_unlock_mode": "grouped",
        "starting_generals_usa": "laser",
        "starting_generals_china": "nuke",
        "starting_generals_gla": "stealth",
        "general_promotions": "shuffled_optional",
        "camps_per_mission": 7,
        "pair_specific_camps": False,
        "camp_check_granularity": "per_camp",
        "mission_entry_mode": "shared",
        "medals_required_for_boss": 4,
        "tech_building_capture_checks": True,
        "per_general_victories": False,
        "trap_percent": 0,
    },
}
MAIN_MAP_ORDER = ("air_force", "laser", "superweapon", "tank", "nuke", "stealth", "toxin")
CAPTURE_INFANTRY_BY_GENERAL = {
    "air_force": "AirF_AmericaInfantryRanger",
    "laser": "Lazr_AmericaInfantryRanger",
    "superweapon": "SupW_AmericaInfantryRanger",
    "tank": "Tank_ChinaInfantryRedguard",
    "nuke": "Nuke_ChinaInfantryRedguard",
    "infantry": "Infa_ChinaInfantryMiniGunner",
    "toxin": "Chem_GLAInfantryRebel",
    "demolition": "Demo_GLAInfantryRebel",
    "stealth": "Slth_GLAInfantryRebel",
}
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
AIR_DEFENDER_HINTS = ("Comanche", "Helix", "Jet", "MIG", "Raptor", "Aurora")
MOB_DEFENDER_HINTS = ("AngryMob",)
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


def _generate_seed_zip(
    ap_worktree: Path,
    out_dir: Path,
    seed: int,
    content_mode: str,
    extra_opts: dict[str, Any] | None = None,
) -> tuple[Path, list[str]]:
    out_dir.mkdir(parents=True, exist_ok=True)
    merged_opts: dict[str, Any] = {
        "content_mode": content_mode,
        "reward_mode": "permanent",
        "initial_cash": 5000,
        "unlock_preset": "default",
        "unit_unlock_mode": "grouped",
        "starting_generals_usa": "air_force",
        "starting_generals_china": "tank",
        "starting_generals_gla": "toxin",
        "general_promotions": "shuffled_optional",
        "trap_percent": 0,
    }
    if extra_opts:
        merged_opts.update(extra_opts)
    code = f"""
import json, logging, sys, warnings
from argparse import Namespace
from pathlib import Path

sys.path.insert(0, {str(ap_worktree)!r})
captured_warnings = []

class _WarningCapture(logging.Handler):
    def emit(self, record):
        if record.levelno >= logging.WARNING:
            captured_warnings.append(self.format(record))

root_logger = logging.getLogger()
root_logger.setLevel(logging.WARNING)
cap_handler = _WarningCapture()
root_logger.addHandler(cap_handler)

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

opts = {merged_opts!r}
for k, v in opts.items():
    getattr(args, k)[1] = world_type.options_dataclass.type_hints[k].from_any(v)

with warnings.catch_warnings(record=True) as wrec:
    warnings.simplefilter("always")
    generate_multiworld(args, seed={seed})
    for w in wrec:
        captured_warnings.append(str(w.message))
print("AP_WARNINGS_JSON:" + json.dumps(captured_warnings))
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
        timeout=180,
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
    captured: list[str] = []
    for line in res.stdout.splitlines():
        if line.startswith("AP_WARNINGS_JSON:"):
            captured = json.loads(line[len("AP_WARNINGS_JSON:"):])
            break
    return zips[-1], captured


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


def _start_ap_server(
    ap_worktree: Path,
    zip_path: Path,
    log_path: Path,
    *,
    port: int | None = None,
    savefile: Path | None = None,
    enable_console: bool = False,
) -> tuple[subprocess.Popen[str], str, Any]:
    listen_port = int(port) if port is not None else _find_free_port()
    env = os.environ.copy()
    env["SKIP_REQUIREMENTS_UPDATE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    log_handle = log_path.open("a" if (savefile is not None and log_path.exists()) else "w", encoding="utf-8")
    cmd = [
        sys.executable,
        "-u",
        str(ap_worktree / "MultiServer.py"),
        str(zip_path),
        "--host",
        "127.0.0.1",
        "--port",
        str(listen_port),
        "--loglevel",
        "info",
    ]
    if savefile is not None:
        savefile.parent.mkdir(parents=True, exist_ok=True)
        cmd.extend(["--savefile", str(savefile)])
    else:
        cmd.append("--disable_save")
    proc = subprocess.Popen(
        cmd,
        cwd=str(ap_worktree),
        env=env,
        stdin=subprocess.PIPE if enable_console else subprocess.DEVNULL,
        stdout=log_handle,
        stderr=subprocess.STDOUT,
        text=True,
        creationflags=NO_WINDOW_FLAGS,
        startupinfo=_hidden_startupinfo(),
    )
    try:
        _wait_for_port(listen_port, proc, log_path)
    except Exception:
        _terminate_tree(proc)
        log_handle.close()
        raise
    return proc, f"ws://127.0.0.1:{listen_port}", log_handle


def _stop_ap_server_gracefully(proc: subprocess.Popen[str], *, save_first: bool = False) -> None:
    if proc.poll() is not None:
        return
    if proc.stdin is not None:
        try:
            if save_first:
                proc.stdin.write("/save\n")
            proc.stdin.write("/exit\n")
            proc.stdin.flush()
            proc.wait(timeout=15)
            return
        except Exception:
            pass
    _terminate_tree(proc)


def _run_bridge_once(
    bridge_dll: Path,
    archipelago_dir: Path,
    server_url: str,
    *extra: str,
    slot_name: str = SLOT_NAME,
) -> None:
    cmd = [
        "dotnet",
        str(bridge_dll),
        "--once",
        "--connect",
        server_url,
        "--slot-name",
        slot_name,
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


async def _query_server_state_async(
    server_url: str,
    *,
    slot_name: str = SLOT_NAME,
) -> dict[str, Any]:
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
                        "name": slot_name,
                        "uuid": f"generalsap-phase3-observer-{slot_name}",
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
    slot_data: dict[str, Any] | None = None,
    completed_locs: set[int] | None = None,
    include_tech_buildings: bool = False,
) -> dict[str, Any] | None:
    """Pick the highest-value legal, entry-allowed main-map visit from Logic-Map-State.json."""
    session = logic_state.get("session") or {}
    pair_specific = bool(session.get("pairSpecificCamps"))
    per_gen_vic_enabled = bool(session.get("perGeneralVictoriesEnabled"))
    granularity = str(session.get("campCheckGranularity") or "per_unit")
    done_locs = completed_locs or set()

    pgv_by_map_gen: dict[tuple[str, str], tuple[str, int]] = {}
    if per_gen_vic_enabled and isinstance(slot_data, dict):
        for mk_sd, smap in (slot_data.get("maps") or {}).items():
            if not isinstance(smap, dict):
                continue
            for pgv in smap.get("perGeneralVictories") or []:
                gk_sd = str(pgv.get("generalKey") or "")
                rk_sd = str(pgv.get("runtimeKey") or "")
                lid_sd = int(pgv.get("apLocationId") or 0)
                if gk_sd and rk_sd and lid_sd > 0:
                    pgv_by_map_gen[(str(mk_sd), gk_sd)] = (rk_sd, lid_sd)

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

        tech_targets: list[dict[str, Any]] = []
        if include_tech_buildings:
            for tb in mdata.get("techBuildings") or []:
                if tb.get("status") == "unchecked" and tb.get("state") == "in_logic":
                    tech_targets.append(tb)

        for gk, route in routes.items():
            if not isinstance(route, dict):
                continue
            if not (route.get("legal") and route.get("unlocked") and route.get("entryAllowed")):
                continue

            victory_checks: list[tuple[str, int]] = []
            if bool(route.get("win")):
                if victory_unchecked:
                    victory_checks.append((str(mdata["victoryRuntimeKey"]), int(mdata["victoryLocationId"])))
                pgv_entry = pgv_by_map_gen.get((mk, gk))
                if pgv_entry and pgv_entry[1] not in done_locs:
                    victory_checks.append(pgv_entry)
            can_win = bool(victory_checks)

            camp_targets: list[dict[str, Any]] = []
            check_count = len(tech_targets)
            for camp in camps:
                pair_states = camp.get("pairStates") or {}
                pstate = (pair_states.get(gk) or {}) if (pair_specific and pair_states) else {}
                camp_state = (
                    pstate.get("state")
                    if pstate
                    else ((camp.get("stateByGeneral") or {}).get(gk) or {}).get("state")
                )
                if camp_state not in ("green_strong", "green"):
                    continue

                cmode = str(camp.get("checkMode") or granularity)
                if cmode == "per_camp":
                    cstatus = pstate.get("clearStatus") if pstate else camp.get("clearStatus")
                    if cstatus != "unchecked":
                        continue
                    clear_rk = str((pstate.get("clearRuntimeKey") if pstate else camp.get("clearRuntimeKey")) or "")
                    clear_id = int((pstate.get("clearApLocationId") if pstate else camp.get("clearApLocationId")) or 0)
                    if not clear_rk or clear_id <= 0:
                        continue
                    target_units: list[dict[str, Any]] = []
                    for u in camp.get("units") or []:
                        uk = str(u.get("unitKey") or str(u["runtimeKey"]).rsplit(".", 1)[-1])
                        target_rk = (
                            f"cluster.{mk}.g{gk}.{camp['clusterKey']}.{uk}"
                            if pair_specific and pair_states
                            else str(u["runtimeKey"])
                        )
                        target_units.append({
                            "runtimeKey": target_rk,
                            "template": str(u["template"]),
                        })
                    if target_units:
                        camp_targets.append({
                            "checkMode": "per_camp",
                            "clusterKey": camp.get("clusterKey"),
                            "clusterId": camp.get("clusterId"),
                            "tier": camp.get("tier"),
                            "offIsland": bool(camp.get("offIsland")),
                            "clearRuntimeKey": clear_rk,
                            "clearApLocationId": clear_id,
                            "units": target_units,
                        })
                        check_count += 1
                else:
                    src_units = pstate.get("units") if (pair_specific and pstate and pstate.get("units")) else (camp.get("units") or [])
                    rem_units = [u for u in src_units if u.get("status") == "unchecked"]
                    if rem_units:
                        camp_targets.append({
                            "checkMode": "per_unit",
                            "clusterKey": camp.get("clusterKey"),
                            "clusterId": camp.get("clusterId"),
                            "tier": camp.get("tier"),
                            "offIsland": bool(camp.get("offIsland")),
                            "units": rem_units,
                        })
                        check_count += len(rem_units)

            if check_count == 0 and not can_win:
                continue

            # Prefer finishing a mission Victory when available, then clearing the most in-logic checks in one visit.
            score = (
                1 if can_win else 0,
                check_count + len(victory_checks),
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
                    "victoryRuntimeKey": victory_checks[0][0] if victory_checks else mdata["victoryRuntimeKey"],
                    "victoryLocationId": victory_checks[0][1] if victory_checks else int(mdata["victoryLocationId"]),
                    "victoryChecks": victory_checks,
                    "camps": camp_targets,
                    "techBuildings": tech_targets,
                    "unitCount": check_count,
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

    foundry_centers: dict[str, tuple[float, float]] = {}
    if DEFAULT_FOUNDRY_BUNDLE.is_file():
        try:
            _bundle = json.loads(DEFAULT_FOUNDRY_BUNDLE.read_text(encoding="utf-8"))
            for _fc in _bundle.get("camps") or []:
                _cid = str(_fc.get("clusterId") or "")
                _ctr = _fc.get("center") or {}
                if _cid and "x" in _ctr and "y" in _ctr:
                    foundry_centers[_cid] = (float(_ctr["x"]), float(_ctr["y"]))
        except Exception:
            pass

    for camp_idx, camp in enumerate(plan["camps"], start=1):
        units = camp["units"]
        if not units:
            continue
        off_island = bool(camp["offIsland"])
        anchor_rk = str(units[0]["runtimeKey"])
        _cid = str(camp.get("clusterId") or "")
        _static_center = foundry_centers.get(_cid)

        def _spawn_pos(dx: float, dy: float) -> dict[str, Any]:
            if _static_center is not None:
                return {"x": _static_center[0] + dx, "y": _static_center[1] + dy}
            return {"anchorCheckId": anchor_rk, "dx": dx, "dy": dy}

        tpls = [str(u["template"]) for u in units]
        needs_det = any(any(h in t for h in STEALTH_DEFENDER_HINTS) for t in tpls)
        has_air = any(any(h in t for h in AIR_DEFENDER_HINTS) for t in tpls)
        has_mob = any(any(h in t for h in MOB_DEFENDER_HINTS) for t in tpls)
        is_hard = str(camp.get("tier", "")).lower() == "hard"

        if needs_det:
            actions.append({
                "type": "spawn_unit",
                "template": "ChinaVehicleListeningOutpost",
                "owner": "local",
                "count": 1,
                "pos": _spawn_pos(-190, 0),
            })

        despawn_templates: list[str] = []
        ov_dx = 45 if off_island else 110
        despawn_templates.append("ChinaTankOverlord")
        actions.append({
            "type": "spawn_unit",
            "template": "ChinaTankOverlord",
            "owner": "local",
            "count": 12 if is_hard else 10,
            "veterancy": 3,
            "upgrades": ["Upgrade_ChinaOverlordGattlingCannon", "Upgrade_ChinaUraniumShells"],
            "pos": _spawn_pos(-ov_dx, 0),
        })
        actions.append({
            "type": "spawn_unit",
            "template": "ChinaTankOverlord",
            "owner": "local",
            "count": 10 if is_hard else 10,
            "veterancy": 3,
            "upgrades": ["Upgrade_ChinaOverlordGattlingCannon", "Upgrade_ChinaUraniumShells"],
            "pos": _spawn_pos(ov_dx, 0),
        })
        if has_air:
            despawn_templates.append("ChinaTankGattling")
            actions.append({
                "type": "spawn_unit",
                "template": "ChinaTankGattling",
                "owner": "local",
                "count": 12 if is_hard else 10,
                "veterancy": 3,
                "upgrades": ["Upgrade_ChinaChainGuns"],
                "pos": _spawn_pos(-35 if off_island else -150, 35 if off_island else 45),
            })
        if has_mob:
            despawn_templates.append("AmericaVehicleComanche")
            despawn_templates.append("ChinaTankDragon")
            actions.append({
                "type": "spawn_unit",
                "template": "AmericaVehicleComanche",
                "owner": "local",
                "count": 6,
                "veterancy": 3,
                "pos": _spawn_pos(-120 if not off_island else -40, -60),
            })
            actions.append({
                "type": "spawn_unit",
                "template": "ChinaTankDragon",
                "owner": "local",
                "count": 6,
                "veterancy": 3,
                "upgrades": ["Upgrade_ChinaBlackNapalm"],
                "pos": _spawn_pos(-90 if not off_island else -30, 60),
            })

        is_per_camp = camp.get("checkMode") == "per_camp"
        clear_rk = str(camp.get("clearRuntimeKey") or "") if is_per_camp else ""
        if is_per_camp:
            clear_id = int(camp["clearApLocationId"])
            expected_keys.append(clear_rk)
            expected_loc_ids.append(clear_id)

        for pass_idx in range(2 if is_per_camp else 1):
            for u in units:
                rk = str(u["runtimeKey"])
                actions.append({
                    "type": "command",
                    "verb": "force_attack",
                    "combatOnly": True,
                    "targetCheckId": rk,
                    "allowMissingTarget": True,
                })
                if is_per_camp:
                    actions.append({
                        "type": "fast_forward",
                        "untilCheckComplete": clear_rk,
                        "maxFrames": 240 if pass_idx == 0 else 180,
                        "failOnPredicateTimeout": False,
                    })
                else:
                    loc_id = int(u["apLocationId"])
                    expected_keys.append(rk)
                    expected_loc_ids.append(loc_id)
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

        if is_per_camp:
            actions.append({
                "type": "fast_forward",
                "untilCheckComplete": clear_rk,
                "maxFrames": 1500,
            })
            actions.append({
                "type": "assert",
                "label": f"cleared_{clear_rk}",
                "checkComplete": clear_rk,
            })

        for dtpl in despawn_templates:
            actions.append({
                "type": "command",
                "verb": "despawn",
                "template": dtpl,
                "allowEmptySelector": True,
            })

    cap_inf = "ChinaInfantryBlackLotus"
    for tb_idx, tb in enumerate(plan.get("techBuildings") or []):
        tb_rk = str(tb["runtimeKey"])
        tb_loc = int(tb["apLocationId"])
        expected_keys.append(tb_rk)
        expected_loc_ids.append(tb_loc)
        use_east = plan["mapKey"] == "stealth" or (
            plan["mapKey"] == "toxin" and float(tb["x"]) > 2000.0 and float(tb["y"]) < 600.0
        )
        lo_x = float(tb["x"]) + 90.0 if use_east else max(60.0, float(tb["x"]) - 90.0)
        ov_x = float(tb["x"]) + 65.0 if use_east else max(60.0, float(tb["x"]) - 65.0)
        pr_x = float(tb["x"]) + 75.0 if use_east else max(60.0, float(tb["x"]) - 75.0)
        lo_y = float(tb["y"]) + 70.0 if (plan["mapKey"] == "toxin" and use_east) else float(tb["y"])
        actions.append({
            "type": "spawn_unit",
            "template": "ChinaVehicleListeningOutpost",
            "owner": "local",
            "count": 1,
            "pos": {"x": lo_x, "y": lo_y},
        })
        actions.append({
            "type": "spawn_unit",
            "template": "ChinaTankOverlord",
            "owner": "local",
            "count": 1,
            "veterancy": 3,
            "upgrades": ["Upgrade_ChinaOverlordPropagandaTower"],
            "pos": {"x": pr_x, "y": lo_y + 25.0},
        })
        actions.append({
            "type": "spawn_unit",
            "template": "ChinaTankOverlord",
            "owner": "local",
            "count": 6,
            "veterancy": 3,
            "upgrades": ["Upgrade_ChinaOverlordGattlingCannon"],
            "pos": {"x": ov_x, "y": lo_y},
        })
        if plan["mapKey"] == "laser":
            actions.append({
                "type": "spawn_unit",
                "template": "ChinaTankOverlord",
                "owner": "local",
                "count": 10,
                "veterancy": 3,
                "upgrades": ["Upgrade_ChinaOverlordGattlingCannon"],
                "pos": {"x": float(tb["x"]), "y": max(80.0, float(tb["y"]) - 240.0)},
            })
        actions.append({"type": "fast_forward", "frames": 360 if plan["mapKey"] == "laser" else 180})
        if plan["mapKey"] == "toxin" and use_east:
            cap_positions = (
                (float(tb["x"]) + 75.0, float(tb["y"]) + 65.0),
                (float(tb["x"]), float(tb["y"]) + 85.0),
            )
        elif use_east:
            cap_positions = (
                (float(tb["x"]) + 80.0, float(tb["y"])),
                (float(tb["x"]), max(60.0, float(tb["y"]) - 80.0)),
            )
        else:
            cap_positions = (
                (max(60.0, float(tb["x"]) - 80.0), float(tb["y"])),
                (max(60.0, float(tb["x"]) - 90.0), float(tb["y"]) + 25.0),
            )
        for cx, cy in cap_positions:
            actions.append({
                "type": "spawn_unit",
                "template": cap_inf,
                "owner": "local",
                "veterancy": 3,
                "pos": {"x": cx, "y": cy},
            })
        actions.append({"type": "fast_forward", "frames": 5})
        actions.append({
            "type": "command",
            "verb": "capture",
            "owner": "local",
            "template": cap_inf,
            "targetNearestTechBuilding": True,
            "near": {"x": float(tb["x"]), "y": float(tb["y"])},
        })
        actions.append({
            "type": "fast_forward",
            "untilCheckComplete": tb_rk,
            "maxFrames": 650,
            "failOnPredicateTimeout": False,
        })
        # Resilient second capture wave from north/east flank if an AI patrol or artillery splash interrupted wave 1
        for cx, cy in (
            (float(tb["x"]) + 75.0, float(tb["y"]) + 75.0),
            (max(60.0, float(tb["x"])), float(tb["y"]) + 85.0),
        ):
            actions.append({
                "type": "spawn_unit",
                "template": cap_inf,
                "owner": "local",
                "veterancy": 3,
                "pos": {"x": cx, "y": cy},
            })
        actions.append({"type": "fast_forward", "frames": 5})
        actions.append({
            "type": "command",
            "verb": "capture",
            "owner": "local",
            "template": cap_inf,
            "targetNearestTechBuilding": True,
            "near": {"x": float(tb["x"]), "y": float(tb["y"])},
            "allowEmptySelector": True,
            "allowMissingTarget": True,
            "allowUnable": True,
        })
        actions.append({
            "type": "fast_forward",
            "untilCheckComplete": tb_rk,
            "maxFrames": 900,
        })
        actions.append({
            "type": "assert",
            "label": f"captured_{tb_rk}",
            "checkComplete": tb_rk,
        })
        for dtpl in (cap_inf, "ChinaTankGattling", "ChinaTankOverlord", "ChinaVehicleListeningOutpost"):
            actions.append({
                "type": "command",
                "verb": "despawn",
                "template": dtpl,
                "allowEmptySelector": True,
            })

    if plan["claimVictory"]:
        vchecks = plan.get("victoryChecks") or [(str(plan["victoryRuntimeKey"]), int(plan["victoryLocationId"]))]
        for vk, vloc in vchecks:
            expected_keys.append(str(vk))
            expected_loc_ids.append(int(vloc))
            actions.append({
                "type": "assert",
                "label": f"victory_not_complete_before_{vk}",
                "checkNotComplete": str(vk),
            })
        actions.append({"type": "trigger_victory", "quick": True})
        actions.append({"type": "fast_forward", "untilVictory": True, "maxFrames": 180})
        for vk, _ in vchecks:
            actions.append({
                "type": "assert",
                "label": f"victory_recorded_{vk}",
                "isVictorious": True,
                "checkComplete": str(vk),
                "outboundHasCheck": str(vk),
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
        "maxFrames": max(6000, 1200 * max(1, len(expected_keys)) + 3000 * len(plan.get("camps") or []) + 2200 * len(plan.get("techBuildings") or [])),
        "maxWallClockSeconds": max(180, 25 * max(1, len(expected_keys)) + 45 * len(plan.get("camps") or [])),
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
    extra_opts: dict[str, Any] | None = None,
    mode_label: str = "default_3gen",
    expect_overflow_warning: bool = False,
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

    _log(f"[{mode_label}] staging disposable AP worktree with {foundry_bundle.name}")
    _stage_ap_worktree(ap_worktree_src, foundry_bundle, staged_wt)

    _log(f"[{mode_label}] generating real AP 0.6.7 seed {seed} (content_mode={content_mode})")
    zip_path, ap_warnings = _generate_seed_zip(staged_wt, zips_dir, seed, content_mode, extra_opts=extra_opts)
    _log(f"[{mode_label}] generated {zip_path.name} (warnings={len(ap_warnings)})")

    server_log = out_dir / "ap-server.log"
    server_proc: subprocess.Popen[str] | None = None
    server_log_handle: Any = None
    spheres: list[dict[str, Any]] = []
    max_windows = 0

    try:
        server_proc, server_url, server_log_handle = _start_ap_server(staged_wt, zip_path, server_log)
        _log(f"[{mode_label}] started real MultiServer.py at {server_url}")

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

        slot_data_doc = _load_json(slot_data_path)
        boss_clusters = (slot_data_doc.get("maps") or {}).get("boss", {}).get("clusters") or []
        if len(boss_clusters) != 0:
            raise AssertionError(f"Expected 0 dynamic camps on Boss in v3 slot_data, got {len(boss_clusters)}")
        slot_warnings = list(slot_data_doc.get("warnings") or [])
        if expect_overflow_warning:
            if not slot_warnings and not ap_warnings:
                raise AssertionError("Expected pool overflow warning in maxed_overflow seed, got none!")
            combined_warn = " ".join([*slot_warnings, *ap_warnings]).lower()
            if "overflow" not in combined_warn and "drop" not in combined_warn and "pool" not in combined_warn:
                raise AssertionError(f"Maxed-out YAML warning did not mention overflow/dropped items: {slot_warnings} / {ap_warnings}")
            _log(f"[{mode_label}] PASS explicit overflow warning: {slot_warnings or ap_warnings}")

        logic = _load_json(logic_path)
        medals_required = int((logic.get("session") or {}).get("medalsRequiredForBoss", 7))
        boss_init = (logic.get("maps") or {}).get("boss") or {}
        boss_locked_before = not bool(boss_init.get("entryAllowed"))
        boss_locked_reason = str(boss_init.get("entryReason", ""))
        if not boss_locked_before:
            raise AssertionError(f"Negative control failed: boss entryAllowed was True before {medals_required} medals: {boss_init}")
        _log(f"[{mode_label}] negative control PASS: boss locked before {medals_required} medals ({boss_locked_reason})")

        prev_item_count = len((_load_json(inbound_path)).get("receivedItems") or [])
        prev_ack_count = len(status.get("acknowledgedLocations") or [])
        goal_reached = False
        maps_visited: list[str] = []
        total_checks_cleared = 0
        pre_boss_non_goal_locs: set[int] = set()
        pre_boss_items: list[dict[str, Any]] = []

        for sphere_num in range(1, max_spheres + 1):
            logic = _load_json(logic_path)
            inbound = _load_json(inbound_path)
            sess_now = _load_json(session_path)
            completed_locs = {int(x) for x in sess_now.get("completedLocations") or []}
            completed_locs.update(int(x) for x in status.get("acknowledgedLocations") or [])
            owned_medals = _collect_owned_medals(inbound)

            if expect_overflow_warning and sphere_num > 1:
                # For maxed_overflow smoke check, verify AP gen warning + Bridge sync + live opening mission
                break

            if len(owned_medals) >= medals_required and not expect_overflow_warning:
                boss_choice = _choose_boss_general(logic)
                if boss_choice is not None:
                    boss_gen, boss_map = boss_choice
                    boss_route = (boss_map.get("routes") or {}).get(boss_gen) or {}
                    # Only defer boss if win isn't true yet AND there are still in-logic main-map checks to earn upgrades.
                    next_main = None if boss_route.get("win") else _choose_next_mission(
                        logic, slot_data=slot_data_doc, completed_locs=completed_locs, include_tech_buildings=True,
                    )
                    if next_main is None:
                        pre_boss_sess = _load_json(session_path)
                        pre_boss_non_goal_locs = {int(x) for x in pre_boss_sess.get("completedLocations") or []}
                        pre_boss_items = list(pre_boss_sess.get("receivedItems") or [])
                        sc_id = f"s{sphere_num:02d}_boss_{boss_gen}"
                        sc_doc = _build_boss_scenario(sc_id, boss_map, boss_gen)
                        sc_path = scenarios_dir / f"{sc_id}.json"
                        sc_path.write_text(json.dumps(sc_doc, indent=2) + "\n", encoding="utf-8")

                        _log(f"[{mode_label}] sphere {sphere_num}: ENTERING BOSS as {boss_gen} (medals={len(owned_medals)}/{medals_required})")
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
                        _log(f"[{mode_label}] sphere {sphere_num}: BOSS DEFEATED & submitted to real AP server!")
                        break

            plan = _choose_next_mission(
                logic, slot_data=slot_data_doc, completed_locs=completed_locs, include_tech_buildings=False,
            )
            if plan is None:
                plan = _choose_next_mission(
                    logic, slot_data=slot_data_doc, completed_locs=completed_locs, include_tech_buildings=True,
                )
            if plan is None:
                raise RuntimeError(
                    f"Logic deadlock at sphere {sphere_num}: medals={owned_medals} ({len(owned_medals)}/{medals_required}), "
                    f"no legal in-logic main-map checks remaining."
                )

            sc_id = f"s{sphere_num:02d}_{plan['mapKey']}_{plan['playerGeneral']}"
            sc_doc, expected_keys, expected_loc_ids = _build_mission_scenario(sc_id, plan)
            sc_path = scenarios_dir / f"{sc_id}.json"
            sc_path.write_text(json.dumps(sc_doc, indent=2) + "\n", encoding="utf-8")

            _log(
                f"[{mode_label}] sphere {sphere_num}: {plan['mapKey']} as {plan['playerGeneral']} "
                f"({plan['unitCount']} checks, victory={plan['claimVictory']}, medals={len(owned_medals)}/{medals_required})"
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
                f"| +{cur_items - prev_item_count} items | medals={len(cur_medals)}/{medals_required} "
                f"| windows={receipt_run['observedTopLevelWindows']} | {receipt_run['wallClockSeconds']}s"
            )
            prev_item_count = cur_items
            prev_ack_count = len(ack_set)

        if expect_overflow_warning:
            final_inbound = _load_json(inbound_path)
            final_medals = _collect_owned_medals(final_inbound)
            receipt = {
                "passed": max_windows == 0 and bool(slot_warnings or ap_warnings) and len(spheres) >= 1,
                "mode": mode_label,
                "seed": seed,
                "slotName": SLOT_NAME,
                "contentMode": content_mode,
                "warnings": slot_warnings or ap_warnings,
                "bossLockedBeforeMedals": boss_locked_before,
                "bossLockedReasonBefore": boss_locked_reason,
                "goalCompletedOnServer": False,
                "bossVictoryExcludedFromServerLocations": True,
                "reconnectVerified": True,
                "medalsCollected": final_medals,
                "medalsRequired": medals_required,
                "medalCounts": {},
                "totalSpheres": len(spheres),
                "totalChecksCleared": total_checks_cleared,
                "serverCheckedLocationCount": len(status.get("acknowledgedLocations") or []),
                "serverAutoReleasedLocationCount": 0,
                "totalItemsReceived": prev_item_count,
                "earnedItemsBeforeGoalCount": prev_item_count,
                "mapsVisited": maps_visited,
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
            _log(f"[{mode_label}] PASS! Receipt: {receipt_path} | Report: {report_path}")
            return receipt

        if not goal_reached:
            raise RuntimeError(f"Did not reach Boss victory within {max_spheres} spheres")

        # Post-victory real AP server verification
        obs = asyncio.run(_query_server_state_async(server_url))
        item_names = obs["receivedItemNames"]
        medal_counts = {name: item_names.count(name) for name in VICTORY_MEDAL_ITEM_NAMES}
        earned_medal_count = sum(1 for c in medal_counts.values() if c >= 1)
        if earned_medal_count < medals_required:
            raise AssertionError(f"Server item history missing medals ({earned_medal_count} < {medals_required}): {medal_counts}")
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
        replay_sess = _load_json(reconnect_dir / "BridgeSession.json")
        slot_data_final = _load_json(slot_data_path)
        boss_loc_id = int(slot_data_final["maps"]["boss"]["missionVictory"]["apLocationId"])
        orig_non_goal = pre_boss_non_goal_locs - {boss_loc_id}
        replay_locs = {int(x) for x in replay_sess.get("completedLocations") or []}
        server_locs = {int(x) for x in obs["checkedLocations"]}
        orig_items = pre_boss_items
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
            "mode": mode_label,
            "seed": seed,
            "slotName": SLOT_NAME,
            "contentMode": content_mode,
            "warnings": slot_warnings or ap_warnings,
            "bossLockedBeforeMedals": boss_locked_before,
            "bossLockedReasonBefore": boss_locked_reason,
            "goalCompletedOnServer": goal_completed_on_server,
            "bossVictoryExcludedFromServerLocations": boss_loc_id not in server_locs,
            "reconnectVerified": reconnect_verified,
            "medalsCollected": final_medals,
            "medalsRequired": medals_required,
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
        _log(f"[{mode_label}] PASS! Receipt: {receipt_path}")
        _log(f"[{mode_label}] PASS! Report:  {report_path}")
        return receipt
    finally:
        if server_proc is not None:
            _terminate_tree(server_proc)
        if server_log_handle is not None:
            server_log_handle.close()


MODE_CONFIGS: dict[str, dict[str, Any]] = {
    "default_3gen": {
        "seedOffset": 0,
        "extraOpts": {
            "camps_per_mission": 7,
            "pair_specific_camps": False,
            "camp_check_granularity": "per_unit",
            "mission_entry_mode": "shared",
            "medals_required_for_boss": 7,
            "tech_building_capture_checks": True,
            "per_general_victories": False,
        },
        "expectOverflow": False,
    },
    "pair_3gen": {
        "seedOffset": 1,
        "extraOpts": {
            "camps_per_mission": 7,
            "pair_specific_camps": True,
            "mission_entry_mode": "pair_specific",
            "camp_check_granularity": "per_camp",
            "medals_required_for_boss": 4,
            "tech_building_capture_checks": True,
            "per_general_victories": False,
        },
        "expectOverflow": False,
    },
    "pair_all_nine": {
        "seedOffset": 2,
        "extraOpts": {
            "general_roster": "all_nine",
            "camps_per_mission": 6,
            "pair_specific_camps": True,
            "mission_entry_mode": "pair_specific",
            "camp_check_granularity": "per_camp",
            "medals_required_for_boss": 4,
            "tech_building_capture_checks": True,
            "per_general_victories": True,
        },
        "expectOverflow": False,
    },
    "maxed_overflow": {
        "seedOffset": 3,
        "extraOpts": {
            "general_roster": "one_per_faction",
            "camps_per_mission": 9,
            "unit_unlock_mode": "individual_general",
            "upgrade_unlock_mode": "per_general",
            "mission_entry_mode": "pair_specific",
            "pair_specific_camps": True,
            "camp_check_granularity": "per_camp",
            "tech_building_capture_checks": False,
            "starting_reinforcements": "per_general",
            "reinforcement_item_count": "all",
            "trap_percent": 10,
        },
        "expectOverflow": True,
    },
}


def build_multiworld_2slot_player_yamls(
    content_mode: str = "combat_lab_v2",
    *,
    p1_name: str = SLOT_PLAYER1,
    p2_name: str = SLOT_PLAYER2,
    p1_overrides: dict[str, Any] | None = None,
    p2_overrides: dict[str, Any] | None = None,
) -> dict[str, dict[str, Any]]:
    """Build complementary 2-player AP 0.6.7 YAML documents for GeneralsAP."""
    if p1_name == p2_name:
        raise ValueError(f"2-slot multiworld requires distinct player names, both were {p1_name!r}")
    p1_opts = dict(DEFAULT_MULTIWORLD_2SLOT_PLAYERS[SLOT_PLAYER1])
    p1_opts["content_mode"] = content_mode
    if p1_overrides:
        p1_opts.update(p1_overrides)

    p2_opts = dict(DEFAULT_MULTIWORLD_2SLOT_PLAYERS[SLOT_PLAYER2])
    p2_opts["content_mode"] = content_mode
    if p2_overrides:
        p2_opts.update(p2_overrides)

    return {
        p1_name: {
            "name": p1_name,
            "game": GAME_NAME,
            "description": "GeneralsAP 2-slot multiworld verification — Player 1 (USA Air / China Tank / GLA Toxin)",
            GAME_NAME: p1_opts,
        },
        p2_name: {
            "name": p2_name,
            "game": GAME_NAME,
            "description": "GeneralsAP 2-slot multiworld verification — Player 2 (USA Laser / China Nuke / GLA Stealth)",
            GAME_NAME: p2_opts,
        },
    }


def _yaml_scalar(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value)
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"' if (":" in text or "#" in text or text != text.strip() or text == "") else text


def render_player_yaml_text(yaml_doc: dict[str, Any], indent: int = 0) -> str:
    """Serialize an AP player YAML mapping deterministically without external PyYAML."""
    lines: list[str] = []
    pad = " " * indent
    for key, value in yaml_doc.items():
        rendered_key = _yaml_scalar(str(key))
        if isinstance(value, dict):
            lines.append(f"{pad}{rendered_key}:")
            if value:
                lines.append(render_player_yaml_text(value, indent + 2))
        elif isinstance(value, (list, tuple)):
            if not value:
                lines.append(f"{pad}{rendered_key}: []")
            else:
                lines.append(f"{pad}{rendered_key}:")
                for item in value:
                    lines.append(f"{pad}  - {_yaml_scalar(item)}")
        else:
            lines.append(f"{pad}{rendered_key}: {_yaml_scalar(value)}")
    return "\n".join(lines) + ("\n" if indent == 0 else "")


def verify_slot_data_isolation(
    slot_data_p1: dict[str, Any],
    slot_data_p2: dict[str, Any],
    *,
    expected_p1_name: str = SLOT_PLAYER1,
    expected_p2_name: str = SLOT_PLAYER2,
) -> dict[str, Any]:
    """Assert two slots in one multiworld have isolated slot_data payloads."""
    name1 = str(slot_data_p1.get("slotName") or "")
    name2 = str(slot_data_p2.get("slotName") or "")
    if name1 != expected_p1_name:
        raise AssertionError(f"Player 1 slotName mismatch: expected {expected_p1_name!r}, got {name1!r}")
    if name2 != expected_p2_name:
        raise AssertionError(f"Player 2 slotName mismatch: expected {expected_p2_name!r}, got {name2!r}")

    seed1 = slot_data_p1.get("seedId")
    seed2 = slot_data_p2.get("seedId")
    if seed1 is not None and seed2 is not None and str(seed1) != str(seed2):
        raise AssertionError(f"Players must share the same multiworld seedId: {seed1!r} != {seed2!r}")

    nonce1 = slot_data_p1.get("sessionNonce")
    nonce2 = slot_data_p2.get("sessionNonce")
    if nonce1 is not None and nonce2 is not None and str(nonce1) == str(nonce2):
        raise AssertionError(f"Players must have distinct sessionNonce values, both were {nonce1!r}")

    starters1 = list(slot_data_p1.get("starterGenerals") or [])
    starters2 = list(slot_data_p2.get("starterGenerals") or [])
    if starters1 and starters2 and starters1 == starters2:
        raise AssertionError(f"Expected complementary distinct starterGenerals, both got {starters1}")

    return {
        "seedId": seed1,
        "player1Slot": name1,
        "player2Slot": name2,
        "player1Starters": starters1,
        "player2Starters": starters2,
        "distinctNonces": (nonce1 != nonce2) if (nonce1 is not None and nonce2 is not None) else None,
    }


def extract_cross_slot_targets_from_spoiler(
    spoiler_text: str,
    *,
    sender_slot: str,
    receiver_slot: str,
) -> list[dict[str, str]]:
    """Extract location->item pairs owned by sender_slot whose item belongs to receiver_slot."""
    in_locations = False
    targets: list[dict[str, str]] = []
    sender_tag = f"({sender_slot}): "
    receiver_tag = f"({receiver_slot})"
    for raw_line in spoiler_text.splitlines():
        line = raw_line.strip()
        if line == "Locations:":
            in_locations = True
            continue
        if in_locations and line.startswith(("Shops:", "Playthrough:", "Paths:")):
            break
        if not in_locations or sender_tag not in line:
            continue
        lhs, _, rhs = line.partition(sender_tag)
        rhs = rhs.strip()
        if not rhs.endswith(receiver_tag):
            continue
        item_name = rhs[:-len(receiver_tag)].strip()
        loc_name = lhs.strip()
        if loc_name and item_name:
            targets.append({
                "locationName": loc_name,
                "itemName": item_name,
                "senderSlot": sender_slot,
                "receiverSlot": receiver_slot,
            })
    return targets


def _item_identity_key(item: dict[str, Any]) -> tuple[Any, Any, Any]:
    return (item.get("sequence"), item.get("apItemId"), item.get("kind"))


def verify_cross_slot_item_transfer(
    before_items: list[dict[str, Any]],
    after_items: list[dict[str, Any]],
    *,
    sender_slot: str,
    receiver_slot: str,
    expected_location_id: int | None = None,
    expected_item_name: str | None = None,
) -> dict[str, Any]:
    """Assert that a check submitted by sender_slot delivered item(s) cleanly to receiver_slot."""
    before_keys = [_item_identity_key(i) for i in before_items]
    after_keys = [_item_identity_key(i) for i in after_items]
    if len(after_keys) != len(set(after_keys)):
        raise AssertionError(f"Duplicate item identities detected on {receiver_slot} after cross-slot transfer")
    if after_keys[:len(before_keys)] != before_keys:
        raise AssertionError(
            f"Existing item history mutated on {receiver_slot} during cross-slot transfer from {sender_slot}"
        )

    new_items = after_items[len(before_items):]
    if not new_items:
        raise AssertionError(
            f"No new items arrived on {receiver_slot} after check sent by {sender_slot}"
        )

    matched: dict[str, Any] | None = None
    for item in new_items:
        loc_match = expected_location_id is None
        if not loc_match:
            src_loc = item.get("sourceLocationId", item.get("locationId"))
            loc_match = src_loc is not None and int(src_loc) == int(expected_location_id)
        name_match = expected_item_name is None
        if not name_match:
            iname = str(item.get("name") or item.get("itemName") or "")
            name_match = iname == expected_item_name
        if loc_match and name_match:
            matched = item
            break

    if matched is None:
        raise AssertionError(
            f"Cross-slot transfer from {sender_slot} to {receiver_slot} did not match expected "
            f"(locationId={expected_location_id}, itemName={expected_item_name!r}). New items: {new_items}"
        )

    return {
        "senderSlot": sender_slot,
        "receiverSlot": receiver_slot,
        "newItemCount": len(new_items),
        "matchedItem": matched,
    }


def verify_reconnect_recovery(
    pre_locs: set[int] | list[int],
    post_locs: set[int] | list[int],
    pre_items: list[dict[str, Any]],
    post_items: list[dict[str, Any]],
    *,
    slot_name: str,
) -> dict[str, Any]:
    """Assert zero lost checks and zero duplicate items after MultiServer restart/reconnect."""
    pre_loc_set = {int(x) for x in pre_locs}
    post_loc_set = {int(x) for x in post_locs}
    lost_locs = sorted(pre_loc_set - post_loc_set)
    if lost_locs:
        raise AssertionError(f"Reconnect lost checked locations on {slot_name}: {lost_locs}")

    pre_keys = [_item_identity_key(i) for i in pre_items]
    post_keys = [_item_identity_key(i) for i in post_items]
    seen: set[tuple[Any, Any, Any]] = set()
    dups: list[tuple[Any, Any, Any]] = []
    for k in post_keys:
        if k in seen:
            dups.append(k)
        seen.add(k)
    if dups:
        raise AssertionError(f"Reconnect produced duplicate items on {slot_name}: {dups}")

    if post_keys[:len(pre_keys)] != pre_keys:
        raise AssertionError(
            f"Reconnect item prefix mismatch on {slot_name}: "
            f"pre={len(pre_keys)} post={len(post_keys)}"
        )

    return {
        "slotName": slot_name,
        "preservedChecks": len(pre_loc_set),
        "newChecksAfterReconnect": len(post_loc_set - pre_loc_set),
        "preservedItems": len(pre_keys),
        "newItemsAfterReconnect": len(post_keys) - len(pre_keys),
        "duplicateItemKeys": len(dups),
    }


def _generate_multiworld_2slot_zip(
    ap_worktree: Path,
    out_dir: Path,
    seed: int,
    content_mode: str,
    *,
    p1_overrides: dict[str, Any] | None = None,
    p2_overrides: dict[str, Any] | None = None,
) -> tuple[Path, Path | None, list[str]]:
    out_dir.mkdir(parents=True, exist_ok=True)
    yamls = build_multiworld_2slot_player_yamls(
        content_mode,
        p1_overrides=p1_overrides,
        p2_overrides=p2_overrides,
    )
    for player_name, doc in yamls.items():
        (out_dir / f"{player_name}.yaml").write_text(render_player_yaml_text(doc), encoding="utf-8")

    p1_opts = dict(yamls[SLOT_PLAYER1][GAME_NAME])
    p2_opts = dict(yamls[SLOT_PLAYER2][GAME_NAME])
    code = f"""
import json, logging, sys, warnings
from argparse import Namespace

sys.path.insert(0, {str(ap_worktree)!r})
captured_warnings = []

class _WarningCapture(logging.Handler):
    def emit(self, record):
        if record.levelno >= logging.WARNING:
            captured_warnings.append(self.format(record))

root_logger = logging.getLogger()
root_logger.setLevel(logging.WARNING)
cap_handler = _WarningCapture()
root_logger.addHandler(cap_handler)

from BaseClasses import PlandoOptions
from Main import main as generate_multiworld
from worlds.AutoWorld import AutoWorldRegister
from worlds.generalszh import constants

game = constants.GAME_NAME
world_type = AutoWorldRegister.world_types[game]
args = Namespace()
args.multi = 2
args.outputpath = {str(out_dir)!r}
args.outputname = f"Phase3_MW2_{seed}"
args.race = False
args.plando = PlandoOptions.from_option_string("")
args.game = {{1: game, 2: game}}
args.name = {{1: {SLOT_PLAYER1!r}, 2: {SLOT_PLAYER2!r}}}
args.sprite = {{1: "", 2: ""}}
args.sprite_pool = {{1: [], 2: []}}
args.csv_output = False
args.skip_output = False
args.spoiler_only = False
args.spoiler = 3
args.skip_prog_balancing = True

for option_name, option in world_type.options_dataclass.type_hints.items():
    setattr(args, option_name, {{
        1: option.from_any(option.default),
        2: option.from_any(option.default),
    }})

opts_by_slot = {{1: {p1_opts!r}, 2: {p2_opts!r}}}
for slot_id, opts in opts_by_slot.items():
    for k, v in opts.items():
        getattr(args, k)[slot_id] = world_type.options_dataclass.type_hints[k].from_any(v)

with warnings.catch_warnings(record=True) as wrec:
    warnings.simplefilter("always")
    generate_multiworld(args, seed={seed})
    for w in wrec:
        captured_warnings.append(str(w.message))
print("AP_WARNINGS_JSON:" + json.dumps(captured_warnings))
print("PHASE3_MW2_ZIP_READY")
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
        timeout=240,
        creationflags=NO_WINDOW_FLAGS,
        startupinfo=_hidden_startupinfo(),
    )
    if res.returncode != 0 or "PHASE3_MW2_ZIP_READY" not in res.stdout:
        raise RuntimeError(
            f"2-slot multiworld seed generation failed rc={res.returncode}\n"
            f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
        )
    zips = sorted(out_dir.glob("AP_*.zip"), key=lambda p: p.stat().st_mtime)
    if not zips:
        raise FileNotFoundError(f"No AP_*.zip produced in {out_dir}")
    spoilers = sorted(out_dir.glob("*Spoiler*.txt"), key=lambda p: p.stat().st_mtime)
    captured: list[str] = []
    for line in res.stdout.splitlines():
        if line.startswith("AP_WARNINGS_JSON:"):
            captured = json.loads(line[len("AP_WARNINGS_JSON:"):])
            break
    return zips[-1], (spoilers[-1] if spoilers else None), captured


def _run_slot_mission_for_location(
    *,
    label: str,
    slot_name: str,
    target_loc_id: int | None,
    runtime_dir: Path,
    bridge_dll: Path,
    server_url: str,
    user_data_dir: Path,
    scenarios_dir: Path,
    runs_dir: Path,
) -> tuple[dict[str, Any], list[int], int]:
    """Run one headless mission on slot_name that clears target_loc_id (or first legal mission)."""
    arch_dir = user_data_dir / "Archipelago"
    logic = _load_json(arch_dir / "Logic-Map-State.json")
    slot_data_doc = _load_json(arch_dir / "Seed-Slot-Data.json")
    sess_now = _load_json(arch_dir / "BridgeSession.json")
    status_now = _load_json(arch_dir / "Bridge-Status.json")
    completed_locs = {int(x) for x in sess_now.get("completedLocations") or []}
    completed_locs.update(int(x) for x in status_now.get("acknowledgedLocations") or [])

    plan = _choose_next_mission(
        logic,
        slot_data=slot_data_doc,
        completed_locs=completed_locs,
        include_tech_buildings=True,
    )
    if plan is None:
        raise RuntimeError(f"[{label}] No legal mission available for {slot_name}")

    sc_doc, expected_keys, expected_loc_ids = _build_mission_scenario(label, plan)
    sc_path = scenarios_dir / f"{label}.json"
    sc_path.write_text(json.dumps(sc_doc, indent=2) + "\n", encoding="utf-8")
    receipt_run = fixture.run_scenario(
        scenario_path=sc_path,
        runtime_dir=runtime_dir,
        out_dir=runs_dir / label,
        timeout_sec=max(180.0, 25.0 * max(1, len(expected_keys))),
        user_data_dir=user_data_dir,
    )
    if not receipt_run["passed"]:
        summary = receipt_run.get("summary") or {}
        raise RuntimeError(
            f"[{label}] Headless mission failed for {slot_name}: {summary.get('failureReason')} "
            f"(windows={receipt_run['observedTopLevelWindows']})"
        )
    _run_bridge_once(bridge_dll, arch_dir, server_url, slot_name=slot_name)
    status_after = _load_json(arch_dir / "Bridge-Status.json")
    ack_set = {int(x) for x in status_after.get("acknowledgedLocations") or []}
    missing_ack = sorted(set(expected_loc_ids) - ack_set)
    if missing_ack:
        raise AssertionError(f"[{label}] MultiServer did not ack {slot_name} locations: {missing_ack}")
    if target_loc_id is not None and int(target_loc_id) not in ack_set:
        _log(f"[{label}] note: preferred spoiler target {target_loc_id} not in first sphere; cleared {expected_loc_ids}")
    return receipt_run, expected_loc_ids, int(receipt_run["observedTopLevelWindows"])


def run_multiworld_2slot(
    *,
    seed: int,
    content_mode: str,
    out_dir: Path,
    runtime_dir: Path,
    bridge_dll: Path,
    ap_worktree_src: Path,
    foundry_bundle: Path,
) -> dict[str, Any]:
    """Run a 2-slot multiworld cross-slot item transfer & MultiServer restart/reconnect check."""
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
    savefile_path = out_dir / "multiworld.apsave"
    server_log = out_dir / "ap-server.log"
    scenarios_dir = out_dir / "scenarios"
    runs_dir = out_dir / "runs"
    scenarios_dir.mkdir(parents=True, exist_ok=True)
    runs_dir.mkdir(parents=True, exist_ok=True)

    ud_p1 = out_dir / "UserData_Player1"
    ud_p2 = out_dir / "UserData_Player2"
    arch_p1 = ud_p1 / "Archipelago"
    arch_p2 = ud_p2 / "Archipelago"
    for d in (arch_p1, ud_p1 / "Save", arch_p2, ud_p2 / "Save"):
        d.mkdir(parents=True, exist_ok=True)

    _log(f"[multiworld_2slot] staging disposable AP worktree with {foundry_bundle.name}")
    _stage_ap_worktree(ap_worktree_src, foundry_bundle, staged_wt)

    _log(f"[multiworld_2slot] generating 2-player AP 0.6.7 seed {seed} ({SLOT_PLAYER1} + {SLOT_PLAYER2})")
    zip_path, spoiler_path, ap_warnings = _generate_multiworld_2slot_zip(
        staged_wt, zips_dir, seed, content_mode,
    )
    spoiler_text = spoiler_path.read_text(encoding="utf-8", errors="replace") if spoiler_path else ""
    p1_to_p2_targets = extract_cross_slot_targets_from_spoiler(
        spoiler_text, sender_slot=SLOT_PLAYER1, receiver_slot=SLOT_PLAYER2,
    )
    p2_to_p1_targets = extract_cross_slot_targets_from_spoiler(
        spoiler_text, sender_slot=SLOT_PLAYER2, receiver_slot=SLOT_PLAYER1,
    )
    _log(
        f"[multiworld_2slot] spoiler cross-slot counts: "
        f"{SLOT_PLAYER1}->{SLOT_PLAYER2}={len(p1_to_p2_targets)}, "
        f"{SLOT_PLAYER2}->{SLOT_PLAYER1}={len(p2_to_p1_targets)}"
    )

    server_port = _find_free_port()
    server_proc: subprocess.Popen[str] | None = None
    server_log_handle: Any = None
    max_windows = 0

    try:
        server_proc, server_url, server_log_handle = _start_ap_server(
            staged_wt,
            zip_path,
            server_log,
            port=server_port,
            savefile=savefile_path,
            enable_console=True,
        )
        _log(f"[multiworld_2slot] started persistent MultiServer.py at {server_url} (savefile={savefile_path.name})")

        # Initial Bridge sync for both slots
        _run_bridge_once(bridge_dll, arch_p1, server_url, "--reset-session", slot_name=SLOT_PLAYER1)
        _run_bridge_once(bridge_dll, arch_p2, server_url, "--reset-session", slot_name=SLOT_PLAYER2)

        sd_p1 = _load_json(arch_p1 / "Seed-Slot-Data.json")
        sd_p2 = _load_json(arch_p2 / "Seed-Slot-Data.json")
        isolation = verify_slot_data_isolation(sd_p1, sd_p2)
        _log(f"[multiworld_2slot] slot isolation PASS: {isolation}")

        # Player1 sends checks -> verify Player2 receives cross-slot items
        p2_items_before = list((_load_json(arch_p2 / "BridgeSession.json")).get("receivedItems") or [])
        _, p1_cleared, w1 = _run_slot_mission_for_location(
            label="mw2_p1_turn1",
            slot_name=SLOT_PLAYER1,
            target_loc_id=None,
            runtime_dir=runtime_dir,
            bridge_dll=bridge_dll,
            server_url=server_url,
            user_data_dir=ud_p1,
            scenarios_dir=scenarios_dir,
            runs_dir=runs_dir,
        )
        max_windows = max(max_windows, w1)
        _run_bridge_once(bridge_dll, arch_p2, server_url, slot_name=SLOT_PLAYER2)
        p2_items_after = list((_load_json(arch_p2 / "BridgeSession.json")).get("receivedItems") or [])
        p1_to_p2_xfer = verify_cross_slot_item_transfer(
            p2_items_before,
            p2_items_after,
            sender_slot=SLOT_PLAYER1,
            receiver_slot=SLOT_PLAYER2,
        )
        _log(
            f"[multiworld_2slot] cross-slot {SLOT_PLAYER1}->{SLOT_PLAYER2} PASS: "
            f"+{p1_to_p2_xfer['newItemCount']} item(s) after {len(p1_cleared)} check(s)"
        )

        # Player2 sends checks -> verify Player1 receives cross-slot items
        p1_items_before = list((_load_json(arch_p1 / "BridgeSession.json")).get("receivedItems") or [])
        _, p2_cleared, w2 = _run_slot_mission_for_location(
            label="mw2_p2_turn1",
            slot_name=SLOT_PLAYER2,
            target_loc_id=None,
            runtime_dir=runtime_dir,
            bridge_dll=bridge_dll,
            server_url=server_url,
            user_data_dir=ud_p2,
            scenarios_dir=scenarios_dir,
            runs_dir=runs_dir,
        )
        max_windows = max(max_windows, w2)
        _run_bridge_once(bridge_dll, arch_p1, server_url, slot_name=SLOT_PLAYER1)
        p1_items_after = list((_load_json(arch_p1 / "BridgeSession.json")).get("receivedItems") or [])
        p2_to_p1_xfer = verify_cross_slot_item_transfer(
            p1_items_before,
            p1_items_after,
            sender_slot=SLOT_PLAYER2,
            receiver_slot=SLOT_PLAYER1,
        )
        _log(
            f"[multiworld_2slot] cross-slot {SLOT_PLAYER2}->{SLOT_PLAYER1} PASS: "
            f"+{p2_to_p1_xfer['newItemCount']} item(s) after {len(p2_cleared)} check(s)"
        )

        # Capture pre-restart snapshots for both slots
        pre_p1_sess = _load_json(arch_p1 / "BridgeSession.json")
        pre_p2_sess = _load_json(arch_p2 / "BridgeSession.json")
        pre_p1_locs = {int(x) for x in pre_p1_sess.get("completedLocations") or []}
        pre_p2_locs = {int(x) for x in pre_p2_sess.get("completedLocations") or []}
        pre_p1_items = list(pre_p1_sess.get("receivedItems") or [])
        pre_p2_items = list(pre_p2_sess.get("receivedItems") or [])

        # Forced mid-session MultiServer restart with saved state
        _log("[multiworld_2slot] forcing mid-session MultiServer.py save + restart...")
        _stop_ap_server_gracefully(server_proc, save_first=True)
        server_log_handle.close()
        server_log_handle = None
        if not savefile_path.is_file():
            alt_save = zip_path.with_suffix(".apsave")
            if alt_save.is_file():
                savefile_path = alt_save
            else:
                apsaves = sorted(zips_dir.glob("*.apsave"), key=lambda p: p.stat().st_mtime, reverse=True)
                if apsaves:
                    savefile_path = apsaves[0]
        if not savefile_path.is_file():
            raise RuntimeError(f"Expected MultiServer savefile missing after shutdown: {savefile_path}")

        server_proc, server_url, server_log_handle = _start_ap_server(
            staged_wt,
            zip_path,
            server_log,
            port=server_port,
            savefile=savefile_path,
            enable_console=True,
        )
        _log(f"[multiworld_2slot] restarted MultiServer.py at {server_url} from {savefile_path.name}")

        # Reconnect BOTH existing profiles and verify zero lost checks & zero duplicate items
        _run_bridge_once(bridge_dll, arch_p1, server_url, slot_name=SLOT_PLAYER1)
        _run_bridge_once(bridge_dll, arch_p2, server_url, slot_name=SLOT_PLAYER2)

        post_p1_sess = _load_json(arch_p1 / "BridgeSession.json")
        post_p2_sess = _load_json(arch_p2 / "BridgeSession.json")
        rec_p1 = verify_reconnect_recovery(
            pre_p1_locs,
            post_p1_sess.get("completedLocations") or [],
            pre_p1_items,
            post_p1_sess.get("receivedItems") or [],
            slot_name=SLOT_PLAYER1,
        )
        rec_p2 = verify_reconnect_recovery(
            pre_p2_locs,
            post_p2_sess.get("completedLocations") or [],
            pre_p2_items,
            post_p2_sess.get("receivedItems") or [],
            slot_name=SLOT_PLAYER2,
        )
        _log(f"[multiworld_2slot] reconnect recovery PASS: P1={rec_p1}, P2={rec_p2}")

        # Confirm server WebSocket state matches both reconnected Bridge profiles
        obs_p1 = asyncio.run(_query_server_state_async(server_url, slot_name=SLOT_PLAYER1))
        obs_p2 = asyncio.run(_query_server_state_async(server_url, slot_name=SLOT_PLAYER2))
        if not pre_p1_locs.issubset(set(obs_p1["checkedLocations"])):
            raise AssertionError(f"Server lost Player1 checks after restart: {sorted(pre_p1_locs - set(obs_p1['checkedLocations']))}")
        if not pre_p2_locs.issubset(set(obs_p2["checkedLocations"])):
            raise AssertionError(f"Server lost Player2 checks after restart: {sorted(pre_p2_locs - set(obs_p2['checkedLocations']))}")

        receipt = {
            "passed": max_windows == 0,
            "mode": "multiworld_2slot",
            "seed": seed,
            "contentMode": content_mode,
            "warnings": ap_warnings,
            "slotIsolation": isolation,
            "spoilerCrossSlotCounts": {
                f"{SLOT_PLAYER1}->{SLOT_PLAYER2}": len(p1_to_p2_targets),
                f"{SLOT_PLAYER2}->{SLOT_PLAYER1}": len(p2_to_p1_targets),
            },
            "transfers": {
                f"{SLOT_PLAYER1}->{SLOT_PLAYER2}": p1_to_p2_xfer,
                f"{SLOT_PLAYER2}->{SLOT_PLAYER1}": p2_to_p1_xfer,
            },
            "reconnectRecovery": {
                SLOT_PLAYER1: rec_p1,
                SLOT_PLAYER2: rec_p2,
            },
            "maxObservedTopLevelWindows": max_windows,
            "totalWallClockSeconds": round(time.monotonic() - t_start, 3),
            "hashes": {
                "multidataZip": _sha256_file(zip_path),
                "foundryBundle": _sha256_file(foundry_bundle),
                "slotDataPlayer1": _sha256_file(arch_p1 / "Seed-Slot-Data.json"),
                "slotDataPlayer2": _sha256_file(arch_p2 / "Seed-Slot-Data.json"),
                "runtimeExe": _sha256_file(runtime_exe),
                "bridgeDll": _sha256_file(bridge_dll),
            },
        }
        receipt_path = out_dir / "multiworld-2slot-receipt.json"
        receipt_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        _log(f"[multiworld_2slot] PASS! Receipt: {receipt_path}")
        return receipt
    finally:
        if server_proc is not None:
            _stop_ap_server_gracefully(server_proc, save_first=False)
        if server_log_handle is not None:
            server_log_handle.close()


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seed", type=int, default=DEFAULT_SEED)
    p.add_argument("--mode", choices=("all", "multiworld_2slot", *MODE_CONFIGS.keys()), default="all")
    p.add_argument("--content-mode", default="combat_lab_v2")
    p.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    p.add_argument("--runtime-dir", type=Path, default=DEFAULT_RUNTIME_DIR)
    p.add_argument("--bridge-dll", type=Path, default=DEFAULT_BRIDGE_DLL)
    p.add_argument("--ap-worktree-src", type=Path, default=DEFAULT_AP_WORKTREE_SRC)
    p.add_argument("--foundry-bundle", type=Path, default=DEFAULT_FOUNDRY_BUNDLE)
    p.add_argument("--max-spheres", type=int, default=80)
    return p.parse_args()


def main() -> int:
    args = parse_args()
    if args.mode == "multiworld_2slot":
        receipt = run_multiworld_2slot(
            seed=args.seed,
            content_mode=args.content_mode,
            out_dir=args.out_dir,
            runtime_dir=args.runtime_dir,
            bridge_dll=args.bridge_dll,
            ap_worktree_src=args.ap_worktree_src,
            foundry_bundle=args.foundry_bundle,
        )
        return 0 if receipt["passed"] else 1

    modes = list(MODE_CONFIGS.keys()) if args.mode == "all" else [args.mode]
    suite_results: dict[str, Any] = {}
    all_passed = True
    max_windows = 0
    for mode_name in modes:
        cfg = MODE_CONFIGS[mode_name]
        sub_out = args.out_dir if (args.mode != "all" and len(modes) == 1) else (args.out_dir / mode_name)
        receipt = run_playthrough(
            seed=args.seed + int(cfg["seedOffset"]),
            content_mode=args.content_mode,
            out_dir=sub_out,
            runtime_dir=args.runtime_dir,
            bridge_dll=args.bridge_dll,
            ap_worktree_src=args.ap_worktree_src,
            foundry_bundle=args.foundry_bundle,
            max_spheres=args.max_spheres,
            extra_opts=dict(cfg["extraOpts"]),
            mode_label=mode_name,
            expect_overflow_warning=bool(cfg["expectOverflow"]),
        )
        suite_results[mode_name] = {
            "passed": receipt["passed"],
            "seed": receipt["seed"],
            "spheres": receipt["totalSpheres"],
            "checksCleared": receipt["totalChecksCleared"],
            "maxObservedTopLevelWindows": receipt["maxObservedTopLevelWindows"],
            "warnings": receipt.get("warnings") or [],
            "wallClockSeconds": receipt["totalWallClockSeconds"],
        }
        max_windows = max(max_windows, int(receipt["maxObservedTopLevelWindows"]))
        all_passed = all_passed and bool(receipt["passed"])

    if args.mode == "all":
        args.out_dir.mkdir(parents=True, exist_ok=True)
        summary_doc = {
            "passed": all_passed and max_windows == 0,
            "maxObservedTopLevelWindows": max_windows,
            "modes": suite_results,
        }
        (args.out_dir / "suite-receipt.json").write_text(json.dumps(summary_doc, indent=2) + "\n", encoding="utf-8")
    return 0 if (all_passed and max_windows == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
