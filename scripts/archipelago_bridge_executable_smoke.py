#!/usr/bin/env python3
"""Smoke test the packaged GeneralsAPBridge executable file-bridge path."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.archipelago_bridge_local import DEFAULT_SLOT_DATA_FILENAME, atomic_write_json, load_generalszh_slot_helpers  # noqa: E402

DEFAULT_RUNTIME_CHECKS = ("mission.tank.victory", "cluster.tank.c02.u01")
FUTURE_LOCATION_RUNTIME_CHECKS = ("capture.tank.b001", "supply.tank.p02.t02")


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def native_outbound(slot_data: dict[str, Any], **progress: list) -> dict[str, Any]:
    return {"stateVersion": 5, "seedId": slot_data["seedId"], "slotName": slot_data["slotName"], **progress}


def run_bridge(bridge_exe: Path, archipelago_dir: Path, *extra_args: str, expect_success: bool = True) -> subprocess.CompletedProcess[str]:
    command = [
        str(bridge_exe),
        "--once",
        "--archipelago-dir",
        str(archipelago_dir),
        *extra_args,
    ]
    completed = subprocess.run(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15)
    if expect_success and completed.returncode != 0:
        raise AssertionError(
            f"bridge failed with exit {completed.returncode}\nSTDOUT:\n{completed.stdout}\nSTDERR:\n{completed.stderr}"
        )
    if not expect_success and completed.returncode == 0:
        raise AssertionError(f"bridge unexpectedly accepted invalid input\nSTDOUT:\n{completed.stdout}")
    return completed


def write_slot_data(
    path: Path,
    unlock_preset: str,
    seed_id: str = "bridge-executable-smoke",
    slot_name: str = "Bridge Smoke",
    session_nonce: str = "bridge-executable-smoke:1",
    include_future_locations: bool = False,
) -> dict[str, Any]:
    build_testing_slot_data, _, _, validate_slot_data = load_generalszh_slot_helpers()
    slot_data = build_testing_slot_data(
        seed_id=seed_id,
        slot_name=slot_name,
        session_nonce=session_nonce,
        unlock_preset=unlock_preset,
    )
    if include_future_locations:
        from generalszh.slot_data import add_catalog_location_records  # type: ignore[import-not-found]

        add_catalog_location_records(
            slot_data,
            [
                {
                    "family": "captured_building",
                    "mapKey": "tank",
                    "sourceIndex": 1,
                    "label": "Fixture Captured Building",
                    "template": "TechOilDerrick",
                    "position": {"x": 1200.0, "y": 900.0},
                    "sphere": 0,
                    "authorStatus": "approved_disabled",
                },
                {
                    "family": "supply_pile_threshold",
                    "mapKey": "tank",
                    "sourceIndex": 2,
                    "thresholdIndex": 2,
                    "label": "Fixture Supply Pile",
                    "template": "SupplyPile",
                    "position": {"x": 1500.0, "y": 1100.0},
                    "sphere": 0,
                    "authorStatus": "approved_disabled",
                    "startingAmount": 30000,
                    "amountCollected": 1000,
                },
            ],
        )
    validate_slot_data(slot_data)
    atomic_write_json(path, slot_data)
    return slot_data


def run_smoke(bridge_exe: Path, unlock_preset: str, runtime_checks: tuple[str, ...], keep_temp: bool) -> dict[str, Any]:
    if not bridge_exe.is_file():
        raise FileNotFoundError(f"Bridge executable missing: {bridge_exe}")

    temp_root = Path(tempfile.mkdtemp(prefix="generalsap-bridge-exe-"))
    try:
        archipelago_dir = temp_root / "Archipelago"
        archipelago_dir.mkdir(parents=True)
        source_slot_data_path = temp_root / "Input-Seed-Slot-Data.json"
        slot_data = write_slot_data(source_slot_data_path, unlock_preset)
        _, _, translate_runtime_checks, _ = load_generalszh_slot_helpers()
        translated = translate_runtime_checks(slot_data, list(runtime_checks))

        version = subprocess.run([str(bridge_exe), "--version"], text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if version.returncode != 0 or "GeneralsAPBridge" not in version.stdout:
            raise AssertionError(f"bridge --version did not report GeneralsAPBridge\nSTDOUT:\n{version.stdout}\nSTDERR:\n{version.stderr}")

        run_bridge(bridge_exe, archipelago_dir, "--slot-data", str(source_slot_data_path), "--reset-session")
        inbound_path = archipelago_dir / "Bridge-Inbound.json"
        slot_data_path = archipelago_dir / DEFAULT_SLOT_DATA_FILENAME
        if not inbound_path.is_file():
            raise AssertionError("bridge did not write Bridge-Inbound.json")
        if not slot_data_path.is_file():
            raise AssertionError("bridge did not materialize Seed-Slot-Data.json")

        inbound = load_json(inbound_path)
        expected_hash = f"sha256:{hashlib.sha256(slot_data_path.read_bytes()).hexdigest()}"
        expected_inbound = {
            "slotDataPath": DEFAULT_SLOT_DATA_FILENAME,
            "slotDataVersion": 2,
            "slotDataHash": expected_hash,
            "seedId": "bridge-executable-smoke",
            "slotName": "Bridge Smoke",
            "sessionNonce": "bridge-executable-smoke:1",
        }
        for key, expected in expected_inbound.items():
            if inbound.get(key) != expected:
                raise AssertionError(f"inbound {key} mismatch: expected={expected!r} actual={inbound.get(key)!r}")

        outbound_path = archipelago_dir / "Bridge-Outbound.json"
        atomic_write_json(outbound_path, native_outbound(slot_data, completedChecks=list(runtime_checks)))
        run_bridge(bridge_exe, archipelago_dir)
        session_path = archipelago_dir / "LocalBridgeSession.json"
        session = load_json(session_path)
        missing = sorted(set(translated) - set(session.get("completedLocations", [])))
        if missing:
            raise AssertionError(f"bridge did not translate runtime checks to AP IDs: {missing}")

        before_duplicate = session_path.read_text(encoding="utf-8")
        run_bridge(bridge_exe, archipelago_dir)
        after_duplicate = session_path.read_text(encoding="utf-8")
        if before_duplicate != after_duplicate:
            raise AssertionError("duplicate bridge cycle changed LocalBridgeSession.json")

        reconnect_slot_data_path = temp_root / "Reconnect-Slot-Data.json"
        write_slot_data(
            reconnect_slot_data_path, unlock_preset,
            seed_id="bridge-executable-smoke", slot_name="Bridge Smoke",
            session_nonce="bridge-executable-smoke:reconnect",
        )
        run_bridge(bridge_exe, archipelago_dir, "--slot-data", str(reconnect_slot_data_path))
        reconnected = load_json(session_path)
        expected_reconnected = dict(session, sessionNonce="bridge-executable-smoke:reconnect")
        if reconnected != expected_reconnected:
            raise AssertionError("same-seed nonce change reset or changed progress")

        published_paths = (slot_data_path, session_path, inbound_path)
        published_before = [path.read_bytes() for path in published_paths]
        other_seed_slot_data_path = temp_root / "Other-Seed-Slot-Data.json"
        write_slot_data(
            other_seed_slot_data_path,
            unlock_preset,
            seed_id="bridge-executable-smoke-other",
            slot_name="Bridge Smoke",
            session_nonce="bridge-executable-smoke-other:1",
        )
        mismatch = run_bridge(bridge_exe, archipelago_dir, "--slot-data", str(other_seed_slot_data_path), expect_success=False)
        if "bridge session belongs to a different seed/slot" not in mismatch.stderr:
            raise AssertionError(f"seed/session mismatch failure did not explain problem\nSTDERR:\n{mismatch.stderr}")
        if [path.read_bytes() for path in published_paths] != published_before:
            raise AssertionError("rejected slot replaced a published artifact")
        substituted_path = temp_root / "Substituted-Slot-Data.json"
        substituted = load_json(reconnect_slot_data_path)
        substituted["sourceHash"] = "0" * 64
        atomic_write_json(substituted_path, substituted)
        mismatch = run_bridge(bridge_exe, archipelago_dir, "--slot-data", str(substituted_path), expect_success=False)
        if "Existing bridge slot contract changed (sourceHash)" not in mismatch.stderr:
            raise AssertionError("same seed/slot was allowed to substitute authored source")
        if [path.read_bytes() for path in published_paths] != published_before:
            raise AssertionError("substituted source changed published files")
        atomic_write_json(outbound_path, {"completedLocations": list(translated)})
        mismatch = run_bridge(bridge_exe, archipelago_dir, expect_success=False)
        if "Native outbound seedId missing or mismatched" not in mismatch.stderr:
            raise AssertionError("identityless outbound did not fail before merging")
        if [path.read_bytes() for path in published_paths] != published_before:
            raise AssertionError("identityless outbound changed published files")

        bad_dir = temp_root / "BadArchipelago"
        bad_dir.mkdir(parents=True)
        run_bridge(bridge_exe, bad_dir, "--slot-data", str(source_slot_data_path), "--reset-session")
        atomic_write_json(bad_dir / "Bridge-Outbound.json", native_outbound(slot_data, completedChecks=["cluster.tank.c99.u99"]))
        bad = run_bridge(bridge_exe, bad_dir, expect_success=False)
        if "unknown runtime check key" not in bad.stderr:
            raise AssertionError(f"unknown key failure did not explain problem\nSTDERR:\n{bad.stderr}")

        bad_id_dir = temp_root / "BadIdArchipelago"
        bad_id_dir.mkdir(parents=True)
        run_bridge(bridge_exe, bad_id_dir, "--slot-data", str(source_slot_data_path), "--reset-session")
        atomic_write_json(bad_id_dir / "Bridge-Outbound.json", native_outbound(slot_data, completedLocations=[999999999]))
        bad_id = run_bridge(bridge_exe, bad_id_dir, expect_success=False)
        if "unknown AP location id" not in bad_id.stderr:
            raise AssertionError(f"unknown AP location id failure did not explain problem\nSTDERR:\n{bad_id.stderr}")

        completed_locations_dir = temp_root / "CompletedLocationsArchipelago"
        completed_locations_dir.mkdir(parents=True)
        run_bridge(bridge_exe, completed_locations_dir, "--slot-data", str(source_slot_data_path), "--reset-session")
        atomic_write_json(completed_locations_dir / "Bridge-Outbound.json", native_outbound(slot_data, completedLocations=[270040201]))
        run_bridge(bridge_exe, completed_locations_dir)
        completed_locations_session_path = completed_locations_dir / "LocalBridgeSession.json"
        completed_locations_session = load_json(completed_locations_session_path)
        if completed_locations_session.get("completedLocations") != [270040201]:
            raise AssertionError(f"valid completedLocations outbound did not persist expected ID: {completed_locations_session}")
        completed_locations_before = completed_locations_session_path.read_text(encoding="utf-8")
        run_bridge(bridge_exe, completed_locations_dir)
        completed_locations_after = completed_locations_session_path.read_text(encoding="utf-8")
        if completed_locations_before != completed_locations_after:
            raise AssertionError("duplicate completedLocations bridge cycle changed LocalBridgeSession.json")

        future_dir = temp_root / "FutureLocationArchipelago"
        future_dir.mkdir(parents=True)
        future_slot_data_path = temp_root / "Future-Seed-Slot-Data.json"
        future_slot_data = write_slot_data(future_slot_data_path, unlock_preset, include_future_locations=True)
        future_translated = translate_runtime_checks(future_slot_data, list(FUTURE_LOCATION_RUNTIME_CHECKS))
        run_bridge(bridge_exe, future_dir, "--slot-data", str(future_slot_data_path), "--reset-session")
        atomic_write_json(future_dir / "Bridge-Outbound.json",
                          native_outbound(future_slot_data, completedChecks=list(FUTURE_LOCATION_RUNTIME_CHECKS)))
        run_bridge(bridge_exe, future_dir)
        future_session = load_json(future_dir / "LocalBridgeSession.json")
        missing_future = sorted(set(future_translated) - set(future_session.get("completedLocations", [])))
        if missing_future:
            raise AssertionError(f"bridge did not translate selected future-family checks to AP IDs: {missing_future}")

        future_bad_dir = temp_root / "FutureBadArchipelago"
        future_bad_dir.mkdir(parents=True)
        run_bridge(bridge_exe, future_bad_dir, "--slot-data", str(future_slot_data_path), "--reset-session")
        atomic_write_json(future_bad_dir / "Bridge-Outbound.json",
                          native_outbound(future_slot_data, completedChecks=["capture.tank.b999"]))
        future_bad = run_bridge(bridge_exe, future_bad_dir, expect_success=False)
        if "unknown runtime check key" not in future_bad.stderr:
            raise AssertionError(f"unselected future-family key failure did not explain problem\nSTDERR:\n{future_bad.stderr}")

        future_state_dir = temp_root / "FutureStateArchipelago"
        future_state_dir.mkdir(parents=True)
        run_bridge(bridge_exe, future_state_dir, "--slot-data", str(future_slot_data_path), "--reset-session")
        future_state_session_path = future_state_dir / "LocalBridgeSession.json"
        captured_state = [{"runtimeKey": "capture.tank.b001", "captured": True, "source": "fixture"}]
        supply_state = [{"runtimeKey": "supply.tank.p02.t02", "collectedAmount": 1000, "depleted": False}]
        future_state_session = load_json(future_state_session_path)
        future_state_session["capturedBuildingState"] = captured_state
        future_state_session["supplyPileState"] = supply_state
        atomic_write_json(future_state_session_path, future_state_session)
        run_bridge(bridge_exe, future_state_dir)
        preserved_session = load_json(future_state_session_path)
        preserved_inbound = load_json(future_state_dir / "Bridge-Inbound.json")
        if preserved_session.get("capturedBuildingState") != captured_state:
            raise AssertionError("capturedBuildingState did not survive packaged bridge cycle")
        if preserved_session.get("supplyPileState") != supply_state:
            raise AssertionError("supplyPileState did not survive packaged bridge cycle")
        if preserved_inbound.get("capturedBuildingState") != captured_state:
            raise AssertionError("capturedBuildingState did not reach Bridge-Inbound.json")
        if preserved_inbound.get("supplyPileState") != supply_state:
            raise AssertionError("supplyPileState did not reach Bridge-Inbound.json")
        if preserved_session.get("completedLocations"):
            raise AssertionError("future state scaffold was incorrectly converted into completed locations")

        return {
            "bridge_exe": str(bridge_exe),
            "runtime_checks": list(runtime_checks),
            "translated_locations": translated,
            "future_runtime_checks": list(FUTURE_LOCATION_RUNTIME_CHECKS),
            "future_translated_locations": future_translated,
            "slot_data_hash": expected_hash,
            "inbound_path": str(inbound_path),
            "session_path": str(session_path),
            "unknown_key_rejected": True,
            "unknown_location_id_rejected": True,
            "session_binding_rejected": True,
            "completed_locations_outbound_accepted": True,
            "future_state_scaffold_preserved": True,
        }
    finally:
        if keep_temp:
            print(f"kept temp directory: {temp_root}", file=sys.stderr)
        else:
            shutil.rmtree(temp_root, ignore_errors=True)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Smoke test GeneralsAPBridge.exe file-bridge behavior.")
    parser.add_argument("--bridge-exe", type=Path, required=True)
    parser.add_argument("--unlock-preset", choices=("default", "minimal"), default="default")
    parser.add_argument("--runtime-check", action="append", dest="runtime_checks")
    parser.add_argument("--keep-temp", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    checks = tuple(args.runtime_checks) if args.runtime_checks else DEFAULT_RUNTIME_CHECKS
    summary = run_smoke(args.bridge_exe.resolve(), args.unlock_preset, checks, args.keep_temp)
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
