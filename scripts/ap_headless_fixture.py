#!/usr/bin/env python3
"""Stage and run the headless in-game Archipelago regression fixture (v1).

Safety guarantees:
- Zero-bloat retail asset staging via symlinks/hardlinks/junctions (never copies GBs of .big files
  and never writes to the retail Steam Zero Hour directory).
- Strictly allowlists canonical retail Zero Hour .big archives so third-party GeneralsOnline .big
  files in the Steam folder cannot alter retail 1.04 INIs or Challenge maps.
- Launches generalszh.exe exclusively with -headless -noFPSLimit, isolated per-run -userDataDir,
  CREATE_NO_WINDOW, bounded wall-clock timeout, owned-PID-only cleanup, and live Win32 EnumWindows
  verification that zero OS windows are created.
"""

from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import types
from enum import IntFlag
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BUILD_DIR = REPO_ROOT / "build" / "headless-fixture"
DEFAULT_RUNTIME_DIR = DEFAULT_BUILD_DIR / "runtime"
DEFAULT_RUNS_DIR = DEFAULT_BUILD_DIR / "runs"
DEFAULT_FIXTURES_DIR = REPO_ROOT / "scripts" / "fixtures" / "headless_v1"
DEFAULT_RETAIL_DIR = Path(
    os.environ.get(
        "GENERALS_ZH_RETAIL_DIR",
        r"C:\Program Files (x86)\Steam\steamapps\common\Command & Conquer Generals - Zero Hour",
    )
)

# Canonical retail Zero Hour 1.04 .big archives only (excludes third-party mod .big files).
CANONICAL_RETAIL_BIG_FILES: tuple[str, ...] = (
    "AudioEnglishZH.big",
    "AudioZH.big",
    "EnglishZH.big",
    "gensecZH.big",
    "INIZH.big",
    "MapsZH.big",
    "Music.big",
    "MusicZH.big",
    "PatchZH.big",
    "ShadersZH.big",
    "SpeechEnglishZH.big",
    "SpeechZH.big",
    "TerrainZH.big",
    "TexturesZH.big",
    "W3DEnglishZH.big",
    "W3DZH.big",
    "WindowZH.big",
)

RETAIL_RUNTIME_DLLS: tuple[str, ...] = (
    "BINKW32.DLL",
    "mss32.dll",
)

RETAIL_DATA_SUBDIRS: tuple[str, ...] = (
    "Cursors",
    "English",
    "Scripts",
    "WaterPlane",
)

REPO_ARCHIPELAGO_INIS: tuple[str, ...] = (
    "Archipelago.ini",
    "ArchipelagoChallengeUnitProtection.ini",
    "UnlockableChecksDemo.ini",
)


def _install_archipelago_import_stubs() -> None:
    overlay_worlds = REPO_ROOT / "vendor" / "archipelago" / "overlay"
    if str(overlay_worlds) not in sys.path:
        sys.path.insert(0, str(overlay_worlds))

    if "BaseClasses" not in sys.modules:
        baseclasses = types.ModuleType("BaseClasses")

        class ItemClassification(IntFlag):
            filler = 0
            progression = 1
            useful = 2
            trap = 4

        class Item:
            game = ""

            def __init__(self, name: str, classification: Any, code: int | None, player: int):
                self.name = name
                self.classification = classification
                self.code = code
                self.player = player

        class Location:
            game = ""

            def __init__(self, player: int, name: str = "", address: int | None = None, parent: Any = None):
                self.player = player
                self.name = name
                self.address = address
                self.parent = parent
                self.access_rule = lambda state: True
                self.item = None

        class Region:
            def __init__(self, name: str, player: int, multiworld: Any, hint: str | None = None):
                self.name = name
                self.player = player
                self.multiworld = multiworld
                self.hint = hint
                self.locations: list[Any] = []
                self.exits: list[Any] = []

            def connect(self, connecting_region: Any, name: str | None = None, rule: Any = None) -> None:
                self.exits.append((connecting_region, name, rule))

        class CollectionState:
            pass

        baseclasses.ItemClassification = ItemClassification
        baseclasses.Item = Item
        baseclasses.Location = Location
        baseclasses.Region = Region
        baseclasses.CollectionState = CollectionState
        sys.modules["BaseClasses"] = baseclasses

    if "Options" not in sys.modules:
        options_mod = types.ModuleType("Options")

        class _OptionBase:
            default: Any = 0

            def __init__(self, value: Any = None):
                self.value = self.default if value is None else value

        class Choice(_OptionBase):
            pass

        class Toggle(_OptionBase):
            default = 0

        class DefaultOnToggle(Toggle):
            default = 1

        class Range(_OptionBase):
            range_start = 0
            range_end = 100

        class NamedRange(Range):
            special_range_names: dict[str, int] = {}

        class OptionSet(_OptionBase):
            default: Any = frozenset()

        class PerGameCommonOptions:
            pass

        class OptionError(ValueError):
            pass

        options_mod.Choice = Choice
        options_mod.Toggle = Toggle
        options_mod.DefaultOnToggle = DefaultOnToggle
        options_mod.Range = Range
        options_mod.NamedRange = NamedRange
        options_mod.OptionSet = OptionSet
        options_mod.PerGameCommonOptions = PerGameCommonOptions
        options_mod.OptionError = OptionError
        sys.modules["Options"] = options_mod

    if "worlds.AutoWorld" not in sys.modules:
        worlds_pkg = sys.modules.get("worlds")
        if worlds_pkg is None:
            worlds_pkg = types.ModuleType("worlds")
            worlds_pkg.__path__ = [str(overlay_worlds / "worlds")]
            sys.modules["worlds"] = worlds_pkg

        autoworld = types.ModuleType("worlds.AutoWorld")

        class WebWorld:
            pass

        class World:
            def __init__(self, multiworld: Any, player: int):
                self.multiworld = multiworld
                self.player = player

        autoworld.WebWorld = WebWorld
        autoworld.World = World
        sys.modules["worlds.AutoWorld"] = autoworld

    if "worlds.generic.Rules" not in sys.modules:
        generic_pkg = types.ModuleType("worlds.generic")
        generic_pkg.__path__ = []
        rules_mod = types.ModuleType("worlds.generic.Rules")
        rules_mod.set_rule = lambda spot, rule: setattr(spot, "access_rule", rule)
        sys.modules["worlds.generic"] = generic_pkg
        sys.modules["worlds.generic.Rules"] = rules_mod


from contextlib import contextmanager


@contextmanager
def _runtime_stage_lock(runtime_dir: Path):
    """Serialize concurrent stage_runtime() calls across parallel worker processes."""
    runtime_dir.mkdir(parents=True, exist_ok=True)
    lock_path = runtime_dir / ".stage.lock"
    with lock_path.open("a+b") as lock_file:
        if lock_file.tell() == 0:
            lock_file.write(b"0")
            lock_file.flush()
        if os.name == "nt":
            import msvcrt

            deadline = time.monotonic() + 60.0
            while True:
                try:
                    lock_file.seek(0)
                    msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError(f"Timed out waiting for stage lock {lock_path}")
                    time.sleep(0.05)
            try:
                yield
            finally:
                try:
                    lock_file.seek(0)
                    msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
        else:
            import fcntl

            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _copy_if_changed(src: Path, dst: Path) -> None:
    """Copy src to dst only when missing or content differs (safe while parallel workers execute dst)."""
    if dst.is_file() and not dst.is_symlink():
        try:
            if dst.stat().st_size == src.stat().st_size and _sha256_file(dst) == _sha256_file(src):
                return
        except OSError:
            pass
    tmp_dst = dst.with_name(f".{dst.name}.tmp.{os.getpid()}")
    shutil.copy2(src, tmp_dst)
    try:
        os.replace(tmp_dst, dst)
    except PermissionError:
        tmp_dst.unlink(missing_ok=True)
        if dst.is_file() and _sha256_file(dst) == _sha256_file(src):
            return
        raise


def _write_bytes_if_changed(data: bytes, dst: Path) -> str:
    """Write bytes to dst atomically only when missing or SHA-256 differs."""
    digest = hashlib.sha256(data).hexdigest()
    if dst.is_file() and not dst.is_symlink():
        try:
            if dst.stat().st_size == len(data) and _sha256_file(dst) == digest:
                return digest
        except OSError:
            pass
    tmp_dst = dst.with_name(f".{dst.name}.tmp.{os.getpid()}")
    tmp_dst.write_bytes(data)
    try:
        os.replace(tmp_dst, dst)
    except PermissionError:
        tmp_dst.unlink(missing_ok=True)
        if dst.is_file() and _sha256_file(dst) == digest:
            return digest
        raise
    return digest


def _link_read_only_file(src: Path, dst: Path) -> str:
    """Create an idempotent zero-copy symlink or NTFS hardlink to src without touching src."""
    if dst.exists():
        try:
            if os.path.samefile(src, dst):
                return "symlink" if dst.is_symlink() else "hardlink"
        except OSError:
            pass
    if dst.exists() or dst.is_symlink():
        if dst.is_dir() and not dst.is_symlink():
            shutil.rmtree(dst)
        else:
            dst.unlink(missing_ok=True)
    try:
        os.symlink(src, dst)
        return "symlink"
    except OSError:
        os.link(src, dst)
        return "hardlink"


def _create_directory_junction(src_dir: Path, dst_dir: Path) -> str:
    """Create an idempotent directory symlink or Windows NTFS junction without duplicating contents."""
    if dst_dir.exists():
        try:
            if dst_dir.is_dir() and os.path.samefile(src_dir, dst_dir):
                return "dir_symlink" if dst_dir.is_symlink() else "junction"
        except OSError:
            pass
    if dst_dir.exists() or dst_dir.is_symlink():
        # Remove junction/symlink entry ONLY (never recurse into target!).
        if os.name == "nt":
            subprocess.run(
                ["cmd.exe", "/c", "rmdir", str(dst_dir)],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        if dst_dir.exists() or dst_dir.is_symlink():
            dst_dir.unlink()
    try:
        os.symlink(src_dir, dst_dir, target_is_directory=True)
        return "dir_symlink"
    except OSError:
        res = subprocess.run(
            ["cmd.exe", "/c", "mklink", "/J", str(dst_dir), str(src_dir)],
            capture_output=True,
            text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if res.returncode != 0:
            raise RuntimeError(f"mklink /J failed for {dst_dir} -> {src_dir}: {res.stderr.strip()}")
        return "junction"


def stage_runtime(
    build_dir: Path = DEFAULT_BUILD_DIR,
    runtime_dir: Path = DEFAULT_RUNTIME_DIR,
    retail_dir: Path = DEFAULT_RETAIL_DIR,
) -> dict[str, Any]:
    if not retail_dir.is_dir():
        raise FileNotFoundError(f"Retail Zero Hour directory not found: {retail_dir}")

    exe_src = build_dir / "GeneralsMD" / "Release" / "generalszh.exe"
    if not exe_src.is_file():
        raise FileNotFoundError(f"Built fixture executable not found: {exe_src}")

    z_dll_candidates = [
        build_dir / "GeneralsMD" / "Release" / "z.dll",
        build_dir / "vcpkg_installed" / "x86-windows" / "bin" / "z.dll",
        DEFAULT_BUILD_DIR / "vcpkg_installed" / "x86-windows" / "bin" / "z.dll",
    ]
    z_dll_src = next((p for p in z_dll_candidates if p.is_file()), None)

    zlib_candidates = [
        build_dir / "GeneralsMD" / "Release" / "zlib1.dll",
        build_dir / "vcpkg_installed" / "x86-windows" / "bin" / "zlib1.dll",
        REPO_ROOT / "build" / "win32-vcpkg-playtest" / "vcpkg_installed" / "x86-windows" / "bin" / "zlib1.dll",
        retail_dir / "zlib1.dll",
    ]
    zlib_src = next((p for p in zlib_candidates if p.is_file()), None) or z_dll_src
    if zlib_src is None:
        raise FileNotFoundError("Unable to locate zlib1.dll or z.dll in build or retail directory")

    with _runtime_stage_lock(runtime_dir):
        runtime_dir.mkdir(parents=True, exist_ok=True)
        (runtime_dir / "Data" / "INI").mkdir(parents=True, exist_ok=True)

        linked_bigs: dict[str, str] = {}
        for big_name in CANONICAL_RETAIL_BIG_FILES:
            src = retail_dir / big_name
            if not src.is_file():
                if big_name in ("INIZH.big", "MapsZH.big", "EnglishZH.big", "WindowZH.big", "W3DZH.big"):
                    raise FileNotFoundError(f"Required retail .big archive missing: {src}")
                continue
            linked_bigs[big_name] = _link_read_only_file(src, runtime_dir / big_name)

        # Remove any non-allowlisted .big files if previously present in runtime_dir.
        allow_lower = {name.lower() for name in CANONICAL_RETAIL_BIG_FILES}
        for existing_big in runtime_dir.glob("*.big"):
            if existing_big.name.lower() not in allow_lower:
                existing_big.unlink(missing_ok=True)

        linked_dlls: dict[str, str] = {}
        for dll_name in RETAIL_RUNTIME_DLLS:
            matches = [p for p in retail_dir.iterdir() if p.is_file() and p.name.lower() == dll_name.lower()]
            if not matches:
                raise FileNotFoundError(f"Required runtime DLL missing from retail directory: {dll_name}")
            linked_dlls[dll_name] = _link_read_only_file(matches[0], runtime_dir / matches[0].name)

        _copy_if_changed(exe_src, runtime_dir / "generalszh.exe")
        _copy_if_changed(zlib_src, runtime_dir / "zlib1.dll")
        if z_dll_src is not None:
            _copy_if_changed(z_dll_src, runtime_dir / "z.dll")

        linked_subdirs: dict[str, str] = {}
        for subdir in RETAIL_DATA_SUBDIRS:
            src_sub = retail_dir / "Data" / subdir
            if src_sub.is_dir():
                linked_subdirs[subdir] = _create_directory_junction(src_sub, runtime_dir / "Data" / subdir)

        copied_inis: list[str] = []
        for ini_name in REPO_ARCHIPELAGO_INIS:
            src_ini = REPO_ROOT / "Data" / "INI" / ini_name
            if not src_ini.is_file():
                raise FileNotFoundError(f"Missing repository Archipelago INI: {src_ini}")
            _copy_if_changed(src_ini, runtime_dir / "Data" / "INI" / ini_name)
            copied_inis.append(ini_name)

        trans_ini = REPO_ROOT / "Data" / "INI" / "WindowTransitions" / "zz_ArchipelagoTransitions.ini"
        if trans_ini.is_file():
            trans_dst = runtime_dir / "Data" / "INI" / "WindowTransitions" / trans_ini.name
            trans_dst.parent.mkdir(parents=True, exist_ok=True)
            _copy_if_changed(trans_ini, trans_dst)
            copied_inis.append(f"WindowTransitions/{trans_ini.name}")

        coal_ini_root = REPO_ROOT / "Data" / "Archipelago" / "runtime_profiles" / "archipelago-current" / "Data" / "INI"
        for coal_rel in (
            "PlayerTemplate/zz_APCoalitionPlayerTemplate.ini",
            "ControlBarScheme/zz_APCoalitionControlBarScheme.ini",
            "CommandButton/zz_APCoalitionCommandButtons.ini",
            "CommandSet/zz_APCoalitionCommandSets.ini",
            "Object/zz_APCoalitionObjects.ini",
        ):
            c_src = coal_ini_root / coal_rel
            if c_src.is_file():
                c_dst = runtime_dir / "Data" / "INI" / coal_rel
                c_dst.parent.mkdir(parents=True, exist_ok=True)
                _copy_if_changed(c_src, c_dst)
                copied_inis.append(coal_rel)

        _install_archipelago_import_stubs()
        from worlds.generalszh.foundry_loadouts import materialize_correction

        _, profile_obj = _load_compiled_foundry_combat_profile()
        marauder_bytes = materialize_correction(profile_obj)
        marauder_dst = runtime_dir / "Data" / "APCampMarauder.ini"
        marauder_sha256 = _write_bytes_if_changed(marauder_bytes, marauder_dst)

        receipt = {
            "runtimeDir": str(runtime_dir),
            "retailDir": str(retail_dir),
            "executable": str(runtime_dir / "generalszh.exe"),
            "linkedBigCount": len(linked_bigs),
            "linkedBigs": linked_bigs,
            "linkedDlls": linked_dlls,
            "linkedDataSubdirs": linked_subdirs,
            "copiedInis": copied_inis,
            "apCampMarauderIni": {
                "path": str(marauder_dst),
                "sha256": marauder_sha256,
            },
        }
        receipt_tmp = runtime_dir / f".staging-receipt.json.tmp.{os.getpid()}"
        receipt_tmp.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        os.replace(receipt_tmp, runtime_dir / "staging-receipt.json")
        return receipt


def loads_strict_unique_keys(raw: str) -> Any:
    """Parse JSON while strictly rejecting any duplicate object keys at any nesting depth."""

    def _reject_duplicate_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        obj: dict[str, Any] = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"Duplicate JSON key detected: {key!r}")
            obj[key] = value
        return obj

    return json.loads(raw, object_pairs_hook=_reject_duplicate_pairs)


def _load_compiled_foundry_combat_profile() -> tuple[str, dict[str, Any]]:
    header_path = REPO_ROOT / "GeneralsMD" / "Code" / "GameEngine" / "Include" / "GameLogic" / "FoundryCombatProfile.h"
    header_text = header_path.read_text(encoding="utf-8")
    hash_match = re.search(r'Hash\s*=\s*"([0-9a-f]{64})"', header_text)
    if not hash_match:
        raise RuntimeError(f"Unable to extract FoundryCombatProfile::Hash from {header_path}")
    chunks = re.findall(r'R"foundry\((.*?)\)foundry"', header_text, flags=re.DOTALL)
    if not chunks:
        raise RuntimeError(f"Unable to extract FoundryCombatProfile::Json from {header_path}")
    raw_json = "".join(chunks)
    return hash_match.group(1), loads_strict_unique_keys(raw_json)


def _stage_seeded_bridge_files(user_data_dir: Path, runner_setup: dict[str, Any], default_general: int) -> dict[str, Any]:
    """Generate canonical v2/v3 Seed-Slot-Data.json + SHA-256 verified Bridge-Inbound.json."""
    _install_archipelago_import_stubs()
    from worlds.generalszh.constants import build_slot_data_shell
    from worlds.generalszh.slot_data import build_testing_slot_data, canonical_slot_data_json

    seed_id = str(runner_setup.get("seedId", "headless-fixture-seed-v1"))
    slot_name = str(runner_setup.get("slotName", "FixturePlayer"))
    session_nonce = str(runner_setup.get("sessionNonce", "headless-nonce-1"))
    unlock_preset = str(runner_setup.get("unlockPreset", "default"))
    promotion_mode = str(runner_setup.get("promotionMode", "earned")).strip().lower()
    if "starterGenerals" in runner_setup:
        starters_raw = runner_setup["starterGenerals"]
    elif promotion_mode in ("shuffled", "shuffled_optional"):
        starters_raw = [
            default_general if 0 <= default_general <= 2 else 2,
            default_general if 3 <= default_general <= 5 else 3,
            default_general if 6 <= default_general <= 8 else 6,
        ]
    else:
        starters_raw = [default_general]
    starters = tuple(sorted({int(g) for g in starters_raw}))

    if promotion_mode in ("shuffled", "shuffled_optional"):
        profile_hash, profile_obj = _load_compiled_foundry_combat_profile()
        slot_payload = build_slot_data_shell(
            seed_id=seed_id,
            slot_name=slot_name,
            session_nonce=session_nonce,
            unlock_preset=unlock_preset,
        )
        slot_payload["version"] = 3
        slot_payload["logicModel"] = (
            "generalszh-foundry-optional-promotions-v1"
            if promotion_mode == "shuffled_optional"
            else "generalszh-foundry-promotions-v1"
        )
        slot_payload["sourceHash"] = hashlib.sha256(profile_hash.encode("utf-8")).hexdigest()
        slot_payload["combatProfileHash"] = profile_hash
        slot_payload["combatProfile"] = profile_obj
        slot_payload["candidateOnly"] = True
        slot_payload["starterGenerals"] = list(starters)
        slot_payload["promotionPolicy"] = {
            "schemaVersion": 2 if promotion_mode == "shuffled_optional" else 1,
            "mode": promotion_mode,
        }
        if promotion_mode == "shuffled_optional":
            slot_payload["upgradePolicy"] = {"schemaVersion": 3, "delivery": "free"}
    else:
        slot_payload = build_testing_slot_data(
            seed_id=seed_id,
            slot_name=slot_name,
            session_nonce=session_nonce,
            unlock_preset=unlock_preset,
            starter_generals=starters,
        )
    raw_slot_bytes = canonical_slot_data_json(slot_payload).encode("utf-8")
    slot_hash = "sha256:" + hashlib.sha256(raw_slot_bytes).hexdigest()

    arch_dir = user_data_dir / "Archipelago"
    arch_dir.mkdir(parents=True, exist_ok=True)
    slot_file_path = arch_dir / "Seed-Slot-Data.json"
    slot_file_path.write_bytes(raw_slot_bytes)

    unlocked_groups = [str(g) for g in runner_setup.get("unlockedGroupIds", [])]
    received_items = list(runner_setup.get("receivedItems", []))
    if not received_items and unlocked_groups:
        for idx, gid in enumerate(unlocked_groups, start=1):
            received_items.append(
                {
                    "sequence": idx,
                    "kind": "unlock_group",
                    "groupId": gid,
                }
            )

    inbound_payload: dict[str, Any] = {
        "bridgeVersion": 1,
        "seedId": seed_id,
        "slotName": slot_name,
        "sessionNonce": session_nonce,
        "slotDataVersion": int(slot_payload.get("version", 2)),
        "slotDataPath": "Seed-Slot-Data.json",
        "slotDataHash": slot_hash,
        "unlockedUnits": [str(u) for u in runner_setup.get("unlockedUnits", [])],
        "unlockedBuildings": [str(b) for b in runner_setup.get("unlockedBuildings", [])],
        "unlockedGroupIds": unlocked_groups,
        "completedChecks": [str(c) for c in runner_setup.get("completedChecks", [])],
        "unlockedGenerals": [int(g) for g in runner_setup.get("unlockedGenerals", list(starters))],
        "startingGenerals": list(starters),
        "seedStarterGenerals": list(starters),
        "completedLocations": [int(loc) for loc in runner_setup.get("completedLocations", [])],
        "capturedBuildingState": [],
        "supplyPileState": [],
        "sessionOptions": {
            "startingCashBonus": int(runner_setup.get("startingCashBonus", 0)),
            "productionMultiplier": float(runner_setup.get("productionMultiplier", 1.0)),
            "disableZoomLimit": bool(runner_setup.get("disableZoomLimit", False)),
            "starterGenerals": list(starters),
        },
        "receivedItems": received_items,
    }
    if promotion_mode in ("shuffled", "shuffled_optional"):
        inbound_payload["promotionMode"] = promotion_mode
        if promotion_mode == "shuffled_optional":
            inbound_payload["upgradeMode"] = "free-v3"
    if "receivedVictoryMedals" in runner_setup:
        inbound_payload["receivedVictoryMedals"] = [str(m) for m in runner_setup["receivedVictoryMedals"]]

    inbound_path = arch_dir / "Bridge-Inbound.json"
    inbound_path.write_text(json.dumps(inbound_payload, indent=2) + "\n", encoding="utf-8")
    return {
        "seedSlotDataPath": str(slot_file_path),
        "slotDataHash": slot_hash,
        "bridgeInboundPath": str(inbound_path),
    }


def count_top_level_windows_for_pid(pid: int) -> list[dict[str, Any]]:
    """Inspect all Win32 top-level windows owned by pid (must remain empty in -headless mode)."""
    if os.name != "nt":
        return []

    user32 = ctypes.windll.user32
    found: list[dict[str, Any]] = []

    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _callback(hwnd: int, _lparam: int) -> bool:
        owner_pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner_pid))
        if owner_pid.value == pid:
            visible = bool(user32.IsWindowVisible(hwnd))
            cls_buf = ctypes.create_unicode_buffer(256)
            title_buf = ctypes.create_unicode_buffer(256)
            user32.GetClassNameW(hwnd, cls_buf, 256)
            user32.GetWindowTextW(hwnd, title_buf, 256)
            found.append(
                {
                    "hwnd": int(hwnd),
                    "visible": visible,
                    "className": cls_buf.value,
                    "title": title_buf.value,
                }
            )
        return True

    cb = WNDENUMPROC(_callback)
    user32.EnumWindows(cb, 0)
    return found


def _parse_general_index(spec: Any) -> int:
    if spec is None:
        return 2
    if isinstance(spec, int) and not isinstance(spec, bool):
        if 0 <= spec <= 8:
            return spec
        raise ValueError(f"Invalid playerGeneral index {spec!r} (expected 0..8)")
    if isinstance(spec, str):
        mapping = {
            "0": 0,
            "air": 0,
            "air_force": 0,
            "airforce": 0,
            "factionamericaairforcegeneral": 0,
            "1": 1,
            "laser": 1,
            "factionamericalasergeneral": 1,
            "2": 2,
            "superweapon": 2,
            "superweapons": 2,
            "supw": 2,
            "factionamericasuperweapongeneral": 2,
            "3": 3,
            "tank": 3,
            "factionchinatankgeneral": 3,
            "4": 4,
            "infantry": 4,
            "infa": 4,
            "factionchinainfantrygeneral": 4,
            "5": 5,
            "nuke": 5,
            "factionchinanukegeneral": 5,
            "6": 6,
            "toxin": 6,
            "chem": 6,
            "factionglatoxingeneral": 6,
            "7": 7,
            "demo": 7,
            "demolition": 7,
            "factionglademolitiongeneral": 7,
            "8": 8,
            "stealth": 8,
            "slth": 8,
            "factionglastealthgeneral": 8,
        }
        key = spec.strip().lower()
        if key in mapping:
            return mapping[key]
        raise ValueError(f"Unknown playerGeneral spec {spec!r}")
    raise ValueError(f"Unsupported playerGeneral spec type {type(spec).__name__}: {spec!r}")


def run_scenario(
    scenario_path: Path,
    runtime_dir: Path = DEFAULT_RUNTIME_DIR,
    out_dir: Path | None = None,
    timeout_sec: float = 150.0,
    user_data_dir: Path | None = None,
    extra_args: list[str] | None = None,
    options_ini_text: str | None = None,
) -> dict[str, Any]:
    scenario_path = scenario_path.resolve()
    if not scenario_path.is_file():
        raise FileNotFoundError(f"Scenario JSON not found: {scenario_path}")

    scenario_doc = loads_strict_unique_keys(scenario_path.read_text(encoding="utf-8"))
    scenario_id = str(scenario_doc.get("scenarioId", scenario_path.stem))

    if out_dir is None:
        stamp = time.strftime("%Y%m%d-%H%M%S")
        out_dir = DEFAULT_RUNS_DIR / f"{scenario_id}-{stamp}-{os.getpid()}"
    out_dir = out_dir.resolve()
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if user_data_dir is None:
        user_data_dir = out_dir / "UserData"
    else:
        user_data_dir = user_data_dir.resolve()
    (user_data_dir / "Save").mkdir(parents=True, exist_ok=True)
    (user_data_dir / "Archipelago").mkdir(parents=True, exist_ok=True)
    if options_ini_text is not None:
        (user_data_dir / "Options.ini").write_text(options_ini_text, encoding="utf-8")

    staged_bridge_info: dict[str, Any] = {}
    runner_setup = scenario_doc.get("runnerSetup")
    if isinstance(runner_setup, dict) and runner_setup.get("mode") == "seeded":
        default_gen = _parse_general_index(scenario_doc.get("playerGeneral", 2))
        staged_bridge_info = _stage_seeded_bridge_files(user_data_dir, runner_setup, default_gen)
    elif isinstance(runner_setup, dict) and runner_setup.get("mode") == "live_external":
        staged_bridge_info = {
            "mode": "live_external",
            "userDataDir": str(user_data_dir),
        }

    init_state_spec = scenario_doc.get("initialArchipelagoStateFile")
    if isinstance(init_state_spec, str) and init_state_spec.strip():
        init_state_path = Path(init_state_spec)
        if not init_state_path.is_absolute():
            init_state_path = (scenario_path.parent / init_state_path).resolve()
        if not init_state_path.is_file():
            raise FileNotFoundError(f"initialArchipelagoStateFile not found: {init_state_path}")
        shutil.copy2(init_state_path, user_data_dir / "Save" / "ArchipelagoState.json")
        staged_bridge_info["initialArchipelagoStateFile"] = str(init_state_path)

    exe_path = runtime_dir / "generalszh.exe"
    if not exe_path.is_file():
        raise FileNotFoundError(f"Staged generalszh.exe missing at {exe_path}; run 'stage' first")

    cmd = [
        str(exe_path),
        "-headless",
        "-noFPSLimit",
        *(extra_args or []),
        "-userDataDir",
        str(user_data_dir),
        "-apTestFixture",
        str(scenario_path),
        "-apTestOutputDir",
        str(out_dir),
    ]

    stdout_path = out_dir / "process-stdout.log"
    stderr_path = out_dir / "process-stderr.log"

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    startupinfo = None
    if os.name == "nt":
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = 0  # SW_HIDE

    observed_windows: list[dict[str, Any]] = []
    seen_hwnds: set[int] = set()
    timed_out = False
    t0 = time.monotonic()

    with stdout_path.open("wb") as out_f, stderr_path.open("wb") as err_f:
        proc = subprocess.Popen(
            cmd,
            cwd=str(runtime_dir),
            stdin=subprocess.DEVNULL,
            stdout=out_f,
            stderr=err_f,
            creationflags=creationflags,
            startupinfo=startupinfo,
        )
        try:
            while True:
                for win in count_top_level_windows_for_pid(proc.pid):
                    if win["hwnd"] not in seen_hwnds:
                        seen_hwnds.add(win["hwnd"])
                        observed_windows.append(win)
                rc = proc.poll()
                if rc is not None:
                    break
                if (time.monotonic() - t0) > timeout_sec:
                    timed_out = True
                    proc.kill()
                    proc.wait(timeout=10)
                    break
                time.sleep(0.05)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)

    elapsed_sec = round(time.monotonic() - t0, 3)
    exit_code = proc.returncode if proc.returncode is not None else -1

    summary_path = out_dir / "summary.json"
    events_path = out_dir / "events.jsonl"
    step_status_path = out_dir / "step-status.json"
    summary_data: dict[str, Any] = {}
    unique_keys_ok = True
    json_key_error = ""
    if summary_path.is_file():
        summary_raw = summary_path.read_text(encoding="utf-8")
        try:
            summary_data = loads_strict_unique_keys(summary_raw)
        except ValueError as exc:
            unique_keys_ok = False
            json_key_error = f"summary.json: {exc}"
            summary_data = json.loads(summary_raw)

    if step_status_path.is_file():
        try:
            loads_strict_unique_keys(step_status_path.read_text(encoding="utf-8"))
        except ValueError as exc:
            unique_keys_ok = False
            if not json_key_error:
                json_key_error = f"step-status.json: {exc}"

    events_count = 0
    event_types: list[str] = []
    if events_path.is_file():
        for line_idx, raw_line in enumerate(events_path.read_text(encoding="utf-8").splitlines(), start=1):
            line = raw_line.strip()
            if not line:
                continue
            try:
                parsed_line = loads_strict_unique_keys(line)
            except ValueError as exc:
                unique_keys_ok = False
                if not json_key_error:
                    json_key_error = f"events.jsonl:{line_idx}: {exc}"
                parsed_line = json.loads(line)
            events_count += 1
            if "event" in parsed_line:
                event_types.append(str(parsed_line["event"]))

    zero_windows_ok = len(observed_windows) == 0
    schema_ok = (
        bool(summary_data)
        and unique_keys_ok
        and events_count >= 2
        and event_types[:1] == ["scenario_start"]
        and ("scenario_end" in event_types or "scenario_complete" in event_types)
    )
    passed = (
        not timed_out
        and exit_code == 0
        and bool(summary_data.get("passed") is True)
        and zero_windows_ok
        and schema_ok
    )

    receipt = {
        "scenarioId": scenario_id,
        "scenarioPath": str(scenario_path),
        "outputDir": str(out_dir),
        "userDataDir": str(user_data_dir),
        "passed": passed,
        "exitCode": exit_code,
        "timedOut": timed_out,
        "wallClockSeconds": elapsed_sec,
        "observedTopLevelWindows": len(observed_windows),
        "observedWindowsDetail": observed_windows,
        "eventsLineCount": events_count,
        "uniqueJsonKeysVerified": unique_keys_ok,
        "jsonKeyError": json_key_error,
        "stagedBridge": staged_bridge_info,
        "summary": summary_data,
    }
    (out_dir / "runner-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


def run_suite(
    fixtures_dir: Path = DEFAULT_FIXTURES_DIR,
    runtime_dir: Path = DEFAULT_RUNTIME_DIR,
    out_root: Path | None = None,
    timeout_sec: float = 150.0,
) -> dict[str, Any]:
    scenario_files = sorted(fixtures_dir.glob("*.json"))
    if not scenario_files:
        raise FileNotFoundError(f"No scenario JSON files found in {fixtures_dir}")

    if out_root is None:
        stamp = time.strftime("%Y%m%d-%H%M%S")
        out_root = DEFAULT_RUNS_DIR / f"suite-{stamp}"
    out_root = out_root.resolve()
    out_root.mkdir(parents=True, exist_ok=True)

    results: list[dict[str, Any]] = []
    all_passed = True
    max_windows = 0

    for sc_file in scenario_files:
        sc_out = out_root / sc_file.stem
        print(f"[HEADLESS-FIXTURE] Running {sc_file.name} ...", flush=True)
        receipt = run_scenario(
            scenario_path=sc_file,
            runtime_dir=runtime_dir,
            out_dir=sc_out,
            timeout_sec=timeout_sec,
        )
        results.append(receipt)
        max_windows = max(max_windows, int(receipt["observedTopLevelWindows"]))
        summary = receipt.get("summary") or {}
        counters = ((summary.get("telemetry") or {}).get("counters") or {})
        status = "PASS" if receipt["passed"] else "FAIL"
        reason = summary.get("failureReason") or summary.get("completionReason") or ""
        print(
            f"  -> {status} | exit={receipt['exitCode']} | frames={summary.get('finalFrame', '?')} "
            f"| time={receipt['wallClockSeconds']}s | asserts={counters.get('assertionsPassed', 0)} "
            f"| windows={receipt['observedTopLevelWindows']} | {reason}",
            flush=True,
        )
        if not receipt["passed"]:
            all_passed = False

    suite_summary = {
        "passed": all_passed,
        "scenarioCount": len(results),
        "passedCount": sum(1 for r in results if r["passed"]),
        "failedCount": sum(1 for r in results if not r["passed"]),
        "maxObservedTopLevelWindows": max_windows,
        "outputRoot": str(out_root),
        "results": results,
    }
    suite_summary_path = out_root / "suite-summary.json"
    suite_summary_path.write_text(json.dumps(suite_summary, indent=2) + "\n", encoding="utf-8")
    print(f"[HEADLESS-FIXTURE] Suite summary written to {suite_summary_path}", flush=True)
    return suite_summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="GeneralsAP Headless In-Game Regression Fixture Runner")
    sub = parser.add_subparsers(dest="subcommand", required=True)

    p_stage = sub.add_parser("stage", help="Stage zero-bloat headless runtime directory")
    p_stage.add_argument("--build-dir", type=Path, default=DEFAULT_BUILD_DIR)
    p_stage.add_argument("--runtime-dir", type=Path, default=DEFAULT_RUNTIME_DIR)
    p_stage.add_argument("--retail-dir", type=Path, default=DEFAULT_RETAIL_DIR)

    p_run = sub.add_parser("run", help="Run a single headless fixture scenario JSON")
    p_run.add_argument("--scenario", type=Path, required=True)
    p_run.add_argument("--build-dir", type=Path, default=DEFAULT_BUILD_DIR)
    p_run.add_argument("--runtime-dir", type=Path, default=DEFAULT_RUNTIME_DIR)
    p_run.add_argument("--retail-dir", type=Path, default=DEFAULT_RETAIL_DIR)
    p_run.add_argument("--out-dir", type=Path, default=None)
    p_run.add_argument("--timeout", type=float, default=150.0)
    p_run.add_argument("--skip-stage", action="store_true")

    p_suite = sub.add_parser("suite", help="Run all v1 headless acceptance scenarios")
    p_suite.add_argument("--fixtures-dir", type=Path, default=DEFAULT_FIXTURES_DIR)
    p_suite.add_argument("--build-dir", type=Path, default=DEFAULT_BUILD_DIR)
    p_suite.add_argument("--runtime-dir", type=Path, default=DEFAULT_RUNTIME_DIR)
    p_suite.add_argument("--retail-dir", type=Path, default=DEFAULT_RETAIL_DIR)
    p_suite.add_argument("--out-root", type=Path, default=None)
    p_suite.add_argument("--timeout", type=float, default=150.0)
    p_suite.add_argument("--skip-stage", action="store_true")

    p_suite_v2 = sub.add_parser("suite-v2", help="Run full Phase 1 headless_v2 feature matrix")
    p_suite_v2.add_argument("--build-dir", type=Path, default=DEFAULT_BUILD_DIR)
    p_suite_v2.add_argument("--runtime-dir", type=Path, default=DEFAULT_RUNTIME_DIR)
    p_suite_v2.add_argument("--retail-dir", type=Path, default=DEFAULT_RETAIL_DIR)
    p_suite_v2.add_argument("--out-root", type=Path, default=DEFAULT_RUNS_DIR / "headless_v2_feature_matrix")
    p_suite_v2.add_argument("--timeout", type=float, default=150.0)
    p_suite_v2.add_argument("--skip-stage", action="store_true")

    args = parser.parse_args(argv)

    if args.subcommand == "stage":
        receipt = stage_runtime(args.build_dir, args.runtime_dir, args.retail_dir)
        print(
            f"[HEADLESS-FIXTURE] Staged runtime at {receipt['runtimeDir']} "
            f"({receipt['linkedBigCount']} retail .big links)",
            flush=True,
        )
        return 0

    if not args.skip_stage:
        stage_runtime(args.build_dir, args.runtime_dir, args.retail_dir)

    if args.subcommand == "run":
        receipt = run_scenario(
            scenario_path=args.scenario,
            runtime_dir=args.runtime_dir,
            out_dir=args.out_dir,
            timeout_sec=args.timeout,
        )
        summary = receipt.get("summary") or {}
        print(json.dumps(
            {
                "scenarioId": receipt["scenarioId"],
                "passed": receipt["passed"],
                "exitCode": receipt["exitCode"],
                "observedTopLevelWindows": receipt["observedTopLevelWindows"],
                "finalFrame": summary.get("finalFrame"),
                "failureReason": summary.get("failureReason"),
                "outputDir": receipt["outputDir"],
            },
            indent=2,
        ))
        return 0 if receipt["passed"] else 1

    if args.subcommand == "suite":
        suite_summary = run_suite(
            fixtures_dir=args.fixtures_dir,
            runtime_dir=args.runtime_dir,
            out_root=args.out_root,
            timeout_sec=args.timeout,
        )
        return 0 if suite_summary["passed"] else 1

    if args.subcommand == "suite-v2":
        scripts_dir = Path(__file__).resolve().parent
        if str(scripts_dir) not in sys.path:
            sys.path.insert(0, str(scripts_dir))
        import ap_feature_matrix

        matrix_result = ap_feature_matrix.run_feature_matrix(
            out_root=args.out_root,
            runtime_dir=args.runtime_dir,
            timeout_sec=args.timeout,
            skip_stage=True,  # already staged above unless --skip-stage was passed
        )
        return 0 if matrix_result.get("passed") else 1

    return 2


if __name__ == "__main__":
    sys.exit(main())
