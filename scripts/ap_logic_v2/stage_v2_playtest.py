"""Stage an isolated GeneralsAP combat_lab_v2 playtest case, verify authenticated loopback AP+Bridge preflight, and emit spoiler-free briefing data.

100% background/headless — NEVER launches generalszh.exe, NEVER steals focus, NEVER touches calibration-d or canonical foundry-content.json.
"""
from __future__ import annotations

import argparse
import asyncio
import functools
import hashlib
import importlib
import json
import os
from pathlib import Path
import pickle
import shutil
import subprocess
import sys
import time
import types
import uuid
from zipfile import ZIP_DEFLATED, ZipFile
import zlib

REPO_19F6 = Path(__file__).resolve().parents[2]
AP_ROOT = REPO_19F6 / "build/archipelago/archipelago-worktree"
CAND_DIR = REPO_19F6 / "build/archipelago/v2-8map-candidate-20261205"
PACKAGE_ZIP = REPO_19F6 / "build/archipelago/release-implementation-20261204-a/player-inspection/package/GeneralsAP-0.1.2-local-player-inspection.zip"
RETAIL_DIR = Path(r"C:\Program Files (x86)\Steam\steamapps\common\Command & Conquer Generals - Zero Hour")
OVERLAY_WORLD = REPO_19F6 / "vendor/archipelago/overlay/worlds/generalszh"
SAVE_PIN = "generalsap_v2_playtest_seed_sha256"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.tmp.{uuid.uuid4().hex}")
    with tmp.open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def write_json(path: Path, obj: dict) -> None:
    atomic_write_bytes(path, (json.dumps(obj, indent=2, sort_keys=True) + "\n").encode("utf-8"))


def build_isolated_apworld(case_dir: Path, bundle_path: Path) -> Path:
    apworld_dir = case_dir / "APWorld"
    unpacked = apworld_dir / "generalszh"
    if unpacked.exists():
        shutil.rmtree(unpacked)
    unpacked.mkdir(parents=True, exist_ok=True)
    apworld_path = apworld_dir / "generalszh.apworld"
    with ZipFile(apworld_path, "w", compression=ZIP_DEFLATED) as zf:
        for src in sorted(OVERLAY_WORLD.rglob("*")):
            if src.is_dir() or "__pycache__" in src.parts or src.suffix == ".pyc":
                continue
            rel = src.relative_to(OVERLAY_WORLD)
            arc = Path("generalszh") / rel
            if rel.as_posix() == "data/foundry-content.json":
                continue
            dst = unpacked / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            zf.write(src, arc.as_posix())
        # Inject our audited 8-map v2 bundle into the isolated apworld only!
        (unpacked / "data").mkdir(parents=True, exist_ok=True)
        shutil.copy2(bundle_path, unpacked / "data/foundry-content.json")
        zf.write(bundle_path, "generalszh/data/foundry-content.json")
    return apworld_path


def stage_isolated_runtime(case_dir: Path) -> tuple[Path, Path]:
    runtime_dir = case_dir / "Runtime"
    game_dir = runtime_dir / "Game"
    bridge_dir = runtime_dir / "Bridge"
    game_dir.mkdir(parents=True, exist_ok=True)
    bridge_dir.mkdir(parents=True, exist_ok=True)

    # 1. Mirror the FULL Steam Zero Hour directory via NTFS hardlinks (zero 1.5 GB bloat,
    #    never misses cursors, MSS/*, Data/Scripts/*, Data/WaterPlane/*, Movies/*, gensecZH.big, langdata.dat!)
    for root_str, dirs, files in os.walk(RETAIL_DIR):
        root_p = Path(root_str)
        rel_dir = root_p.relative_to(RETAIL_DIR)
        dst_dir = game_dir / rel_dir
        dst_dir.mkdir(parents=True, exist_ok=True)
        for fname in files:
            src = root_p / fname
            dst = dst_dir / fname
            if dst.exists():
                continue
            try:
                os.link(src, dst)
            except OSError:
                shutil.copy2(src, dst)

    # 2. Extract GeneralsAP package Game & Bridge payloads on top (replacing hardlinks cleanly)
    with ZipFile(PACKAGE_ZIP) as zf:
        for entry in zf.infolist():
            if entry.is_dir():
                continue
            if entry.filename.startswith("payload/Game/"):
                rel = entry.filename.removeprefix("payload/Game/")
                dst = game_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                if dst.exists():
                    dst.unlink()
                dst.write_bytes(zf.read(entry))
            elif entry.filename.startswith("payload/Bridge/"):
                rel = entry.filename.removeprefix("payload/Bridge/")
                dst = bridge_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                if dst.exists():
                    dst.unlink()
                dst.write_bytes(zf.read(entry))

    # 2b. Overlay freshly built unified Release game binary, Bridge binaries & current repo data/UI assets when present
    built_game = REPO_19F6 / "build/v2-unified-20261210/GeneralsMD/Release"
    for fname in ("generalszh.exe", "zlib1.dll"):
        src = built_game / fname
        if src.is_file():
            dst = game_dir / fname
            if dst.exists():
                dst.unlink()
            shutil.copy2(src, dst)
    built_bridge = REPO_19F6 / "tools/bridge/GeneralsAPBridge/bin/Release/net8.0"
    if (built_bridge / "GeneralsAPBridge.dll").is_file():
        for src in built_bridge.iterdir():
            if src.is_file():
                dst = bridge_dir / src.name
                if dst.exists():
                    dst.unlink()
                shutil.copy2(src, dst)
    def _copy_fresh(src: Path, dst: Path) -> None:
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists():
            dst.unlink()
        shutil.copy2(src, dst)

    for rel_asset in (
        "Data/INI/Archipelago.ini",
        "Data/INI/ArchipelagoChallengeUnitProtection.ini",
        "Data/INI/UnlockableChecksDemo.ini",
        "Data/INI/WindowTransitions.ini",
        "Data/INI/MappedImages/HandCreated/zz_ArchipelagoLock.ini",
        "Data/Archipelago/groups.json",
        "Data/Archipelago/contracts/foundry_combat_profile.json",
        "Data/Archipelago/UI/ap_logic_map_theme.json",
    ):
        src = REPO_19F6 / rel_asset
        if src.is_file():
            _copy_fresh(src, game_dir / rel_asset)

    # Overlay all 5 repo WND files into Window/Menus/ (newer than 20261204-a PACKAGE_ZIP)
    wnd_dir = REPO_19F6 / "Data/Archipelago/UI/Wnd"
    if wnd_dir.is_dir():
        for src in sorted(wnd_dir.glob("*.wnd")):
            _copy_fresh(src, game_dir / "Window/Menus" / src.name)
            _copy_fresh(src, game_dir / "Data/Archipelago/UI/Wnd" / src.name)

    # Overlay Setup JSONs before PlayerCloneSetup.Prepare patches MainMenu.wnd & Generals.csf
    for setup_name in ("main_menu_patch_recipe.json", "ap_shell_strings.json"):
        src = REPO_19F6 / "Data/Archipelago/UI" / setup_name
        if src.is_file():
            _copy_fresh(src, game_dir / "Data/Archipelago/Setup" / setup_name)

    # Map Logic Map geometry, SAGE MappedImages INI, and TGA textures to exact engine paths
    lm_maps = REPO_19F6 / "Data/Archipelago/UI/Maps"
    if lm_maps.is_dir():
        for src in sorted(lm_maps.rglob("*")):
            if not src.is_file():
                continue
            rel = src.relative_to(REPO_19F6)
            _copy_fresh(src, game_dir / rel)
            if src.name == "zz_ArchipelagoMaps.ini":
                _copy_fresh(src, game_dir / "Data/INI/MappedImages/HandCreated" / src.name)
            elif src.suffix.lower() == ".tga":
                _copy_fresh(src, game_dir / "Art/Textures" / src.name)

    # 3. Run PlayerCloneSetup.Prepare so MainMenu.wnd & Data/<locale>/Generals.csf are patched cleanly
    dotnet = shutil.which("dotnet")
    assert dotnet, "dotnet not found on PATH"
    prep = subprocess.run(
        [dotnet, str(bridge_dir / "GeneralsAPBridge.dll"), "--prepare-player-clone", str(game_dir)],
        capture_output=True, text=True, check=False,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    if prep.returncode != 0:
        raise RuntimeError(f"PlayerCloneSetup.Prepare failed (rc={prep.returncode}): {prep.stdout}\n{prep.stderr}")

    return game_dir, bridge_dir


def load_ap_runtime(case_dir: Path, bundle_path: Path):
    os.environ["SKIP_REQUIREMENTS_UPDATE"] = "1"
    os.environ["GENERALSAP_FOUNDRY_BUNDLE"] = str(bundle_path)
    if str(AP_ROOT) not in sys.path:
        sys.path.insert(0, str(AP_ROOT))
    import Utils
    (case_dir / "APData").mkdir(parents=True, exist_ok=True)
    host_yaml = case_dir / "host.yaml"
    if not host_yaml.exists():
        host_yaml.write_text("{}\n", encoding="utf-8")
    Utils.user_path.cached_path = str(case_dir / "APData")
    import settings as ap_settings
    ap_settings.no_gui = True
    ap_settings.skip_autosave = True
    ap_settings.get_settings._cache = ap_settings.Settings(str(host_yaml))

    wpkg = types.ModuleType("worlds")
    wpkg.__path__ = [str(case_dir / "APWorld"), str(AP_ROOT / "worlds")]
    sys.modules["worlds"] = wpkg
    import worlds.generic
    from worlds.AutoWorld import AutoWorldRegister
    AutoWorldRegister.world_types.pop("Command & Conquer Generals: Zero Hour", None)
    importlib.import_module("worlds.generalszh")
    wpkg.AutoWorldRegister = AutoWorldRegister
    wpkg.network_data_package = {
        "games": {n: c.get_data_package_data() for n, c in AutoWorldRegister.world_types.items()}
    }
    wpkg.failed_world_loads = []
    return wpkg


async def run_loopback_room(
    seed_zip: Path,
    slot_name: str,
    ap_dir: Path,
    bridge_dll: Path,
    save_path: Path,
    run_dir: Path,
    port: int,
    max_seconds: int,
    preflight_only: bool,
    seed_sha: str,
) -> dict:
    import MultiServer as core

    class DurableContext(core.Context):
        def _save(self, exit_save: bool = False):
            state = self.get_save()
            state[SAVE_PIN] = seed_sha
            atomic_write_bytes(Path(self.save_filename), zlib.compress(pickle.dumps(state)))
            return True

    ctx = DurableContext(
        "127.0.0.1", port, None, None, 1, 10, False,
        "disabled", "disabled", "disabled", "disabled", 0, 2, False,
    )
    ctx.load(str(seed_zip), False)
    if save_path.is_file():
        data = core.restricted_loads(zlib.decompress(save_path.read_bytes()))
        if data.get(SAVE_PIN) != seed_sha:
            raise RuntimeError("Existing AP save does not match this seed!")
        ctx.set_save(data)
    ctx.save_filename = str(save_path)
    run_dir.mkdir(parents=True, exist_ok=True)
    dotnet = shutil.which("dotnet")
    assert dotnet, "dotnet not found on PATH"

    listener = None
    child = None
    log_f = None
    stop_file = run_dir / "bridge.stop"
    req_stop = run_dir / "stop.request"
    reason = "deadline"
    started = time.monotonic()
    connected_ok = False
    bridge_status_doc = None
    received_doc = None

    try:
        ctx.server = core.websockets.serve(
            functools.partial(core.server, ctx=ctx),
            host="127.0.0.1",
            port=port,
            extensions=[core.server_per_message_deflate_factory],
        )
        listener = await ctx.server
        ctx.saving = True
        ctx.save(True)

        log_f = (run_dir / "bridge.log").open("wb")
        bridge_cmd = [
            dotnet, str(bridge_dll),
            "--connect", f"ws://127.0.0.1:{port}",
            "--slot-name", slot_name,
            "--archipelago-dir", str(ap_dir),
            "--poll-interval", "1",
            "--stop-file", str(stop_file),
        ]
        if max_seconds > 0:
            bridge_cmd.extend(["--run-seconds", str(min(3600, max_seconds + 10))])
        child = subprocess.Popen(
            bridge_cmd,
            cwd=run_dir,
            stdin=subprocess.DEVNULL,
            stdout=log_f,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )

        status_path = ap_dir / "Bridge-Status.json"
        recv_path = ap_dir / "Received-Items.json"
        while max_seconds <= 0 or (time.monotonic() - started < max_seconds):
            if ctx.save_dirty:
                ctx.save(True)
            if child.poll() is not None:
                reason = f"bridge_exited_{child.returncode}"
                break
            if req_stop.exists():
                reason = "requested_stop"
                break
            if preflight_only and status_path.is_file() and recv_path.is_file():
                try:
                    bs = json.loads(status_path.read_text(encoding="utf-8"))
                    rv = json.loads(recv_path.read_text(encoding="utf-8"))
                    if bs.get("connected") is True or bs.get("state") in ("connected", "ready"):
                        if isinstance(rv.get("items"), list) and len(rv["items"]) >= 1:
                            connected_ok = True
                            bridge_status_doc = bs
                            received_doc = rv
                            reason = "preflight_verified"
                            break
                except Exception:
                    pass
            await asyncio.sleep(0.5)
    finally:
        if child is not None:
            stop_file.write_text("Clean room stop\n", encoding="utf-8")
            try:
                await asyncio.to_thread(child.wait, 10)
            except subprocess.TimeoutExpired:
                child.terminate()
                await asyncio.to_thread(child.wait, 5)
        ctx.exit_event.set()
        if listener is not None:
            listener.close()
            await listener.wait_closed()
        if log_f is not None:
            log_f.close()
        ctx.save(True)

    checked_total = sum(len(v) for v in ctx.location_checks.values())
    return {
        "loopbackReady": connected_ok if preflight_only else True,
        "reason": reason,
        "seedId": ctx.seed_name,
        "port": port,
        "checkedLocations": checked_total,
        "bridgeExitCode": None if child is None else child.returncode,
        "bridgeStatus": bridge_status_doc,
        "receivedItems": received_doc.get("items", []) if received_doc else [],
        "savePath": str(save_path),
        "saveSha256": sha256_file(save_path),
        "runDirectory": str(run_dir),
    }


def stage_case(args: argparse.Namespace) -> dict:
    case_dir = Path(args.case_dir).resolve()
    live_save = case_dir / "Live/Room.apsave"
    if live_save.is_file() and not getattr(args, "force", False):
        raise RuntimeError(
            f"Refusing to overwrite existing playtest progress at {live_save}; pass --force to wipe and restage."
        )
    if case_dir.exists():
        shutil.rmtree(case_dir)
    case_dir.mkdir(parents=True, exist_ok=True)

    bundle_path = CAND_DIR / "foundry-content-v2-8maps.json"
    assert bundle_path.is_file(), f"Missing audited 8-map bundle: {bundle_path}"

    apworld_path = build_isolated_apworld(case_dir, bundle_path)
    game_dir, bridge_dir = stage_isolated_runtime(case_dir)

    load_ap_runtime(case_dir, bundle_path)
    from Generate import main as roll_options, mystery_argparse
    from Main import main as generate_ap
    from BaseClasses import CollectionState
    ap_v2 = importlib.import_module("worlds.generalszh.ap_logic_v2")
    prod = importlib.import_module("worlds.generalszh.production")

    players_dir = case_dir / "Players"
    gen_dir = case_dir / "Generated"
    players_dir.mkdir(parents=True, exist_ok=True)
    gen_dir.mkdir(parents=True, exist_ok=True)

    opts = {
        "reward_mode": "permanent",
        "content_mode": "combat_lab_v2",
        "logic_comfort": args.comfort,
        "mission_entry_mode": "shared",
        "general_roster": args.roster,
        "unit_unlock_mode": args.unit_mode,
        "upgrade_unlock_mode": "shared",
        "general_promotions": args.promotions,
        "initial_cash": args.initial_cash,
    }
    if args.roster == "all_nine":
        opts["camps_per_mission"] = 6

    (players_dir / "P1.json").write_text(
        json.dumps({
            "name": args.slot_name,
            "game": "Command & Conquer Generals: Zero Hour",
            "Command & Conquer Generals: Zero Hour": opts,
        }, indent=2) + "\n",
        encoding="utf-8",
    )

    seed_tag = f"V2-Playtest-{args.seed}"
    ap_args = mystery_argparse([
        "--player_files_path", str(players_dir),
        "--weights_file_path", "weights.yaml",
        "--meta_file_path", "meta.yaml",
        "--outputpath", str(gen_dir),
        "--seed", str(args.seed),
        "--multi", "1",
        "--spoiler", "0",
        "--plando", "",
    ])
    ap_args.race = False
    ap_args, rolled_seed = roll_options(ap_args)
    ap_args.outputname = seed_tag
    ap_args.skip_output = False

    multi = generate_ap(ap_args, seed=rolled_seed)
    assert multi.fulfills_accessibility(), "Seed failed fulfills_accessibility()!"
    assert multi.can_beat_game(), "Seed failed can_beat_game()!"

    world = multi.worlds[1]
    pool, pool_rep = world.require_reward_pool()
    assert "Supply Cache" not in pool_rep["counts"], "Supply Cache leaked into pool!"

    seed_zip = gen_dir / f"AP_{seed_tag}.zip"
    assert seed_zip.is_file(), f"Missing generated archive: {seed_zip}"

    slot_data = dict(world.fill_slot_data())
    slot_gen_path = case_dir / "Seed-Slot-Data.generated.json"
    write_json(slot_gen_path, slot_data)

    # Prepare isolated Profile/UserData (preserve existing Options.ini on re-stage, else seed ideal defaults)
    profile_dir = case_dir / "Profile/UserData"
    ap_dir = profile_dir / "Archipelago"
    ap_dir.mkdir(parents=True, exist_ok=True)
    write_json(ap_dir / "Seed-Slot-Data.json", slot_data)
    options_ini = profile_dir / "Options.ini"
    if not options_ini.exists():
        options_ini.write_text(
            "\n".join([
                "AntiAliasing = 6",
                "ArchiveReplays = no",
                "BuildingOcclusion = yes",
                "CampaignDifficulty = 1",
                "CursorCaptureEnabledInFullscreenGame = yes",
                "CursorCaptureEnabledInFullscreenMenu = yes",
                "CursorCaptureEnabledInWindowedGame = yes",
                "CursorCaptureEnabledInWindowedMenu = no",
                "DrawScrollAnchor = no",
                "DynamicLOD = no",
                "ExtraAnimations = yes",
                "FPSLimit = yes",
                "FirewallBehavior = 0",
                "GameSpyIPAddress = 0.0.0.0",
                "GameTimeFontSize = 8",
                "Gamma = 50",
                "HeatEffects = no",
                "IPAddress = 0.0.0.0",
                "IdealStaticGameLOD = High",
                "LanguageFilter = false",
                "MaxParticleCount = 5000",
                "MoneyTransactionVolume = 0",
                "MoveScrollAnchor = yes",
                "MusicVolume = 42",
                "NetworkLatencyFontSize = 8",
                "PlayerInfoListFontSize = 8",
                "PlayerObserverEnabled = yes",
                "RenderFpsFontSize = 8",
                "Resolution = 1920 1080",
                "ResolutionFontAdjustment = -100",
                "Retaliation = yes",
                "SFX3DVolume = 39",
                "SFXVolume = 35",
                "ScreenEdgeScrollEnabledInFullscreenApp = yes",
                "ScreenEdgeScrollEnabledInWindowedApp = no",
                "ScrollFactor = 64",
                "SendDelay = no",
                "ShowMoneyPerMinute = no",
                "ShowSoftWaterEdge = yes",
                "ShowTrees = yes",
                "StaticGameLOD = Custom",
                "SystemTimeFontSize = 8",
                "TextureReduction = 0",
                "UseAlternateMouse = yes",
                "UseCloudMap = yes",
                "UseDoubleClickAttackMove = no",
                "UseLightMap = yes",
                "UseShadowDecals = yes",
                "UseShadowVolumes = yes",
                "VoiceVolume = 39",
            ]) + "\n",
            encoding="utf-8",
        )

    # Collect spoiler-free playtest briefing data!
    s0_state = CollectionState(multi)
    s0_locs = sorted(loc.name for loc in multi.get_reachable_locations(s0_state, 1) if loc.address is not None)
    spheres = list(multi.get_spheres())
    starters = list(world.starter_generals)
    starter_keys = [prod.GENERAL_KEYS[g] for g in starters]
    precollected = sorted(it.name for it in multi.precollected_items[1])

    # Per-map Hold/Win requirements and active camp roster (spoiler-free — zero item placement locations!)
    map_briefing = {}
    bundle_active = world.require_foundry_content()
    for mkey in ("air_force", "laser", "superweapon", "tank", "nuke", "stealth", "toxin", "boss"):
        camps_m = [
            {
                "clusterKey": c["clusterKey"],
                "clusterId": c["clusterId"],
                "tier": c["tier"],
                "x": round(c["center"]["x"]),
                "y": round(c["center"]["y"]),
                "units": sorted(set(u["defenderTemplate"] for u in c["units"])),
                "count": len(c["units"]),
            }
            for c in bundle_active["camps"]
            if c["mapKey"] == mkey
        ]
        routes_info = {}
        for gk in starter_keys:
            r_obj = ap_v2.Route(*ap_v2.GENERAL_ROUTES[gk])
            ex = ap_v2.explain_mission(world, bundle_active, mkey, r_obj, s0_state)
            routes_info[gk] = {
                "legal": ex["legal"],
                "openingNow": ex.get("opening", False),
                "holdNow": ex.get("hold", False),
                "winNow": ex.get("win", False),
                "missingAtStart": ex.get("missing", {}),
            }
        map_briefing[mkey] = {
            "cashStandard": {
                "opening": ap_v2.cash_floor(mkey, "opening", args.comfort),
                "hold": ap_v2.cash_floor(mkey, "hold", args.comfort),
                "win": ap_v2.cash_floor(mkey, "win", args.comfort),
            },
            "activeCamps": camps_m,
            "starterRoutes": routes_info,
        }

    seed_sha = sha256_file(seed_zip)
    generation_receipt = {
        "kind": "generalsap_combat_lab_v2_playtest",
        "seed": args.seed,
        "seedId": slot_data["seedId"],
        "slotName": args.slot_name,
        "options": opts,
        "starterGenerals": starters,
        "starterKeys": starter_keys,
        "precollectedItems": precollected,
        "locationCount": pool_rep["locationCount"],
        "itemCount": pool_rep["itemCount"],
        "supplyCacheCount": pool_rep["counts"].get("Supply Cache", 0),
        "startingMoneyCopies": pool_rep["counts"].get("Progressive Starting Money", 0),
        "sphere0Checks": s0_locs,
        "totalSpheres": len(spheres),
        "seedArchive": str(seed_zip),
        "seedSha256": seed_sha,
        "apWorldPath": str(apworld_path),
        "apWorldSha256": sha256_file(apworld_path),
        "sourceHash": slot_data["sourceHash"],
        "combatProfileHash": slot_data["combatProfileHash"],
        "gameExe": str(game_dir / "generalszh.exe"),
        "bridgeDll": str(bridge_dir / "GeneralsAPBridge.dll"),
        "profileDir": str(profile_dir),
        "port": args.port,
    }
    write_json(case_dir / "generation.json", generation_receipt)
    write_json(case_dir / "briefing-data.json", {
        "generation": generation_receipt,
        "maps": map_briefing,
    })

    # Authenticated loopback room preflight (starts MultiServer + Bridge, verifies connection & starter items, stops cleanly!)
    save_path = case_dir / "Live/Room.apsave"
    run_dir = case_dir / "RoomRuns" / (time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-preflight")
    preflight = asyncio.run(run_loopback_room(
        seed_zip=seed_zip,
        slot_name=args.slot_name,
        ap_dir=ap_dir,
        bridge_dll=bridge_dir / "GeneralsAPBridge.dll",
        save_path=save_path,
        run_dir=run_dir,
        port=args.port,
        max_seconds=25,
        preflight_only=True,
        seed_sha=seed_sha,
    ))
    assert preflight["loopbackReady"], f"Loopback preflight failed: {preflight}"
    assert preflight["checkedLocations"] == 0, f"Expected 0 checks at opening, got {preflight['checkedLocations']}"
    assert preflight["bridgeExitCode"] == 0, f"Bridge non-zero exit: {preflight['bridgeExitCode']}"
    write_json(case_dir / "connection-preflight.json", preflight)

    summary = {
        "ok": True,
        "caseDir": str(case_dir),
        "seed": args.seed,
        "seedId": slot_data["seedId"],
        "starterKeys": starter_keys,
        "precollectedItems": precollected,
        "locationCount": pool_rep["locationCount"],
        "sphere0CheckCount": len(s0_locs),
        "totalSpheres": len(spheres),
        "loopbackReady": preflight["loopbackReady"],
        "checkedLocations": preflight["checkedLocations"],
        "receivedStarterCount": len(preflight["receivedItems"]),
        "bridgeExitCode": preflight["bridgeExitCode"],
        "saveSha256": preflight["saveSha256"],
    }
    print(json.dumps(summary, indent=2))
    return summary


def serve_case(args: argparse.Namespace) -> None:
    case_dir = Path(args.case_dir).resolve()
    gen = json.loads((case_dir / "generation.json").read_text(encoding="utf-8"))
    pinned_bundle = case_dir / "APWorld/generalszh/data/foundry-content.json"
    bundle_path = pinned_bundle if pinned_bundle.is_file() else (CAND_DIR / "foundry-content-v2-8maps.json")
    load_ap_runtime(case_dir, bundle_path)
    run_dir = case_dir / "RoomRuns" / (time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-session")
    try:
        res = asyncio.run(run_loopback_room(
            seed_zip=Path(gen["seedArchive"]),
            slot_name=gen["slotName"],
            ap_dir=Path(gen["profileDir"]) / "Archipelago",
            bridge_dll=Path(gen["bridgeDll"]),
            save_path=case_dir / "Live/Room.apsave",
            run_dir=run_dir,
            port=gen["port"],
            max_seconds=args.seconds,
            preflight_only=False,
            seed_sha=gen["seedSha256"],
        ))
        print(json.dumps(res, indent=2))
    except KeyboardInterrupt:
        print(json.dumps({"ok": True, "reason": "keyboard_interrupt"}, indent=2))


def main() -> None:
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    ps = sub.add_parser("stage")
    ps.add_argument("--case-dir", default=str(REPO_19F6 / "build/archipelago/v2-playtest-20261206-a"))
    ps.add_argument("--seed", type=int, default=2026120601)
    ps.add_argument("--roster", default="one_per_faction", choices=("one_per_faction", "all_nine"))
    ps.add_argument("--unit-mode", default="grouped", choices=("grouped", "grouped_per_general", "individual_shared", "individual_general"))
    ps.add_argument("--comfort", default="standard", choices=("standard", "tight", "comfortable"))
    ps.add_argument("--promotions", default="shuffled_optional", choices=("earned", "shuffled", "shuffled_optional"))
    ps.add_argument("--initial-cash", type=int, default=5000)
    ps.add_argument("--slot-name", default="V2Playtest")
    ps.add_argument("--port", type=int, default=38751)
    ps.add_argument("--force", action="store_true", help="Allow wiping an existing Live/Room.apsave")

    pr = sub.add_parser("serve")
    pr.add_argument("case_dir")
    pr.add_argument("--seconds", type=int, default=0, help="Session timeout in seconds (0 = run until Ctrl+C)")

    args = p.parse_args()
    if args.cmd == "stage":
        stage_case(args)
    else:
        serve_case(args)


if __name__ == "__main__":
    main()
