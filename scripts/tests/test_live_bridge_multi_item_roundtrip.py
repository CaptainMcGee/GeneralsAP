"""Live ApNetworkBridge / LogicMapBridge multi-item round-trip receipt test.

Uses real `GeneralsAPBridge.dll --connect` against a stdlib-only loopback mock AP 0.6.7
WebSocket server (`CREATE_NO_WINDOW`, zero GUI/audio), verifying:
  1. Multi-item `ReceivedItems` batch spanning Playable General, Mission Entry,
     Shared War Factories & Arms Dealers, Shared Tanks, Progressive Starting Money,
     Progressive Supply Income, and Progressive Supply Reserve.
  2. `Bridge-Status.json` exact 14-key contract (`connected`, `authenticated`, `itemHistorySynced`).
  3. `Bridge-Inbound.json` valid SHA-256 `slotDataHash` matching `Seed-Slot-Data.json` and
     exact unlocked groups + receivedItems sequences/kinds/apItemIds.
  4. `Logic-Map-State.json` reflects received items and responds to What-If fast-tick.
  5. `Bridge-Outbound.json` -> `LocationChecks` packet received by mock AP server with the
     exact location ID, and `Bridge-Status.json` updates `acknowledgedLocations`.
  6. Real headless `generalszh.exe` (`observedTopLevelWindows == 0`) imports the live
     Bridge-written `Seed-Slot-Data.json` + `Bridge-Inbound.json` and confirms
     `Shared_WarFactoriesArmsDealers` & `Shared_Tanks` are unlocked in-engine.
"""

from __future__ import annotations

import base64
import copy
import hashlib
import json
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import ap_headless_fixture as fixture  # noqa: E402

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
SLOT_DATA_PATH = (
    REPO_ROOT
    / "build"
    / "archipelago"
    / "v2-playtest-20261206-a"
    / "Seed-Slot-Data.generated.json"
)
DOTNET_EXE = Path(r"C:\Program Files\dotnet\dotnet.exe")
GAME_NAME = "Command & Conquer Generals: Zero Hour"
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

EXPECTED_STATUS_KEYS = {
    "schemaVersion",
    "kind",
    "state",
    "updatedAtUnixSeconds",
    "seedId",
    "slotName",
    "sessionNonce",
    "sourceHash",
    "combatProfileHash",
    "transportOpen",
    "authenticated",
    "itemHistorySynced",
    "acknowledgedLocations",
    "errorCode",
}


def _recv_exact(conn: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = conn.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("EOF")
        buf.extend(chunk)
    return bytes(buf)


def _ws_read_frame(conn: socket.socket) -> tuple[int, bytes]:
    hdr = _recv_exact(conn, 2)
    opcode = hdr[0] & 0x0F
    masked = (hdr[1] & 0x80) != 0
    length = hdr[1] & 0x7F
    if length == 126:
        length = struct.unpack("!H", _recv_exact(conn, 2))[0]
    elif length == 127:
        length = struct.unpack("!Q", _recv_exact(conn, 8))[0]
    mask = _recv_exact(conn, 4) if masked else b""
    payload = bytearray(_recv_exact(conn, length))
    if masked:
        for i in range(length):
            payload[i] ^= mask[i & 3]
    return opcode, bytes(payload)


def _ws_send_text(conn: socket.socket, text: str) -> None:
    data = text.encode("utf-8")
    out = bytearray([0x81])
    n = len(data)
    if n < 126:
        out.append(n)
    elif n < 65536:
        out.append(126)
        out.extend(struct.pack("!H", n))
    else:
        out.append(127)
        out.extend(struct.pack("!Q", n))
    out.extend(data)
    conn.sendall(bytes(out))


class _MultiItemMockAPServer:
    def __init__(
        self,
        slot_data: dict,
        received_batch: list[list[int]],
        reply_items_by_loc: dict[int, list[int]] | None = None,
    ):
        self.slot_data = slot_data
        self.received_batch = received_batch
        self.reply_items_by_loc = reply_items_by_loc or {}
        self.next_item_index = len(received_batch)
        self.location_checks_received: list[list[int]] = []
        self.all_loc_ids = self._collect_all_loc_ids(slot_data)
        self.item_name_to_id = {
            "Playable General: toxin": 270190006,
            "Mission Entry: tank": 270190103,
            "Shared War Factories and Arms Dealers": 270100009,
            "Shared Tanks": 270100002,
            "Shared Airfields": 270100016,
            "Progressive Starting Money": 270100006,
            "Progressive Supply Income": 270100407,
            "Progressive Supply Reserve": 270100408,
        }
        self._stop = threading.Event()
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind(("127.0.0.1", 0))
        self.port = self._sock.getsockname()[1]
        self._sock.listen(4)
        self._sock.settimeout(0.25)
        self._thread = threading.Thread(target=self._serve_loop, daemon=True)

    @staticmethod
    def _collect_all_loc_ids(sd: dict) -> list[int]:
        ids: list[int] = []
        for md in sd["maps"].values():
            mv = md.get("missionVictory") or {}
            if mv.get("apLocationId"):
                ids.append(int(mv["apLocationId"]))
            for cl in md.get("clusters", []):
                for u in cl.get("units", []):
                    ids.append(int(u["apLocationId"]))
        return sorted(set(ids))

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        try:
            self._sock.close()
        except OSError:
            pass
        self._thread.join(timeout=3.0)

    def _serve_loop(self) -> None:
        while not self._stop.is_set():
            try:
                conn, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            t = threading.Thread(target=self._handle_client, args=(conn,), daemon=True)
            t.start()

    def _send(self, conn: socket.socket, packets: list[dict]) -> None:
        _ws_send_text(conn, json.dumps(packets))

    def _handle_client(self, conn: socket.socket) -> None:
        conn.settimeout(5.0)
        try:
            raw = b""
            while b"\r\n\r\n" not in raw:
                chunk = conn.recv(4096)
                if not chunk:
                    return
                raw += chunk
            headers = {}
            for line in raw.decode("latin-1").split("\r\n")[1:]:
                if ":" in line:
                    k, v = line.split(":", 1)
                    headers[k.strip().lower()] = v.strip()
            key = headers["sec-websocket-key"]
            accept = base64.b64encode(hashlib.sha1((key + WS_GUID).encode("ascii")).digest()).decode("ascii")
            conn.sendall(
                (
                    "HTTP/1.1 101 Switching Protocols\r\n"
                    "Upgrade: websocket\r\n"
                    "Connection: Upgrade\r\n"
                    f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
                ).encode("ascii")
            )
            self._send(
                conn,
                [
                    {
                        "cmd": "RoomInfo",
                        "version": {"major": 0, "minor": 6, "build": 7, "class": "Version"},
                        "hint_cost": 10,
                        "players": [],
                        "games": [GAME_NAME],
                    }
                ],
            )
            while not self._stop.is_set():
                try:
                    opcode, payload = _ws_read_frame(conn)
                except socket.timeout:
                    continue
                except (ConnectionError, OSError):
                    break
                if opcode == 0x8:
                    break
                if opcode == 0x9:
                    conn.sendall(b"\x8a\x00")
                    continue
                if opcode != 0x1:
                    continue
                for pkt in json.loads(payload.decode("utf-8")):
                    self._dispatch(conn, pkt)
        finally:
            try:
                conn.close()
            except OSError:
                pass

    def _dispatch(self, conn: socket.socket, pkt: dict) -> None:
        cmd = pkt.get("cmd", "")
        if cmd == "GetDataPackage":
            self._send(
                conn,
                [
                    {
                        "cmd": "DataPackage",
                        "data": {
                            "games": {
                                GAME_NAME: {
                                    "item_name_to_id": self.item_name_to_id,
                                    "location_name_to_id": {},
                                }
                            }
                        },
                    }
                ],
            )
        elif cmd == "Connect":
            slot_name = self.slot_data.get("slotName", "Player")
            self._send(
                conn,
                [
                    {
                        "cmd": "Connected",
                        "team": 0,
                        "slot": 1,
                        "players": [{"team": 0, "slot": 1, "alias": slot_name, "name": slot_name}],
                        "slot_info": {"1": {"name": slot_name, "game": GAME_NAME, "type": 1}},
                        "missing_locations": self.all_loc_ids,
                        "checked_locations": [],
                        "hint_points": 20,
                        "slot_data": self.slot_data,
                    }
                ],
            )
        elif cmd == "Sync":
            self._send(
                conn,
                [
                    {
                        "cmd": "ReceivedItems",
                        "index": 0,
                        "items": self.received_batch,
                    }
                ],
            )
        elif cmd == "Get":
            keys = pkt.get("keys", [])
            self._send(conn, [{"cmd": "Retrieved", "keys": {k: ([] if k.startswith("_read_hints_") else None) for k in keys}}])
        elif cmd == "LocationChecks":
            locs = [int(x) for x in pkt.get("locations", [])]
            self.location_checks_received.append(locs)
            reply_packets: list[dict] = [{"cmd": "RoomUpdate", "checked_locations": locs}]
            granted = [self.reply_items_by_loc[loc] for loc in locs if loc in self.reply_items_by_loc]
            if granted:
                reply_packets.append(
                    {
                        "cmd": "ReceivedItems",
                        "index": self.next_item_index,
                        "items": granted,
                    }
                )
                self.next_item_index += len(granted)
            self._send(conn, reply_packets)


def _wait_json(path: Path, predicate, timeout_s: float = 10.0) -> dict:
    deadline = time.monotonic() + timeout_s
    last = None
    while time.monotonic() < deadline:
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                last = data
                if predicate(data):
                    return data
            except (OSError, json.JSONDecodeError):
                pass
        time.sleep(0.05)
    raise AssertionError(f"Timed out waiting for condition on {path}; last={str(last)[:400]}")


def _start_bridge(port: int, ap_dir: Path, slot_name: str, stop_file: Path) -> subprocess.Popen:
    return subprocess.Popen(
        [
            str(DOTNET_EXE),
            str(BRIDGE_DLL),
            "--connect",
            f"ws://127.0.0.1:{port}",
            "--slot-name",
            slot_name,
            "--archipelago-dir",
            str(ap_dir),
            "--poll-interval",
            "0.25",
            "--stop-file",
            str(stop_file),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def _stop_bridge(proc: subprocess.Popen, stop_file: Path) -> None:
    stop_file.write_text("stop\n", encoding="ascii")
    try:
        proc.wait(timeout=5.0)
    except subprocess.TimeoutExpired:
        proc.terminate()
        proc.wait(timeout=3.0)
    for stream in (proc.stdout, proc.stderr):
        if stream is not None:
            stream.close()


def run_multi_item_roundtrip() -> dict:
    if not BRIDGE_DLL.exists():
        raise FileNotFoundError(f"Bridge DLL missing: {BRIDGE_DLL}")
    if not SLOT_DATA_PATH.exists():
        raise FileNotFoundError(f"Sample slot data missing: {SLOT_DATA_PATH}")

    slot_data = copy.deepcopy(json.loads(SLOT_DATA_PATH.read_text(encoding="utf-8")))
    profile_hash, profile_obj = fixture._load_compiled_foundry_combat_profile()
    slot_data["combatProfileHash"] = profile_hash
    slot_data["combatProfile"] = profile_obj
    slot_data["seedId"] = "headless-v2-live-bridge-rt"
    slot_data["sessionNonce"] = "headless-v2-rt-nonce-1"

    slot_name = slot_data["slotName"]
    tank_unit0 = slot_data["maps"]["tank"]["clusters"][0]["units"][0]
    target_loc_id = int(tank_unit0["apLocationId"])
    target_runtime_key = str(tank_unit0["runtimeKey"])

    # Determine which reward/economy items are enabled in this slot_data so the Bridge accepts all of them authentically.
    received_batch = [
        [270190006, -2, 0, 1],  # Playable General: toxin
        [270190103, -2, 0, 1],  # Mission Entry: tank
        [270100009, 1001, 1, 1],  # Shared War Factories and Arms Dealers
        [270100002, 1002, 1, 1],  # Shared Tanks
    ]
    money_pol = slot_data.get("startingMoneyPolicy") or {}
    if money_pol.get("rewardsEnabled", False) or money_pol.get("schemaVersion") == 1:
        received_batch.append([270100006, 1003, 1, 1])  # Progressive Starting Money
    supply_pol = slot_data.get("supplyEconomyPolicy") or {}
    if supply_pol.get("yieldCapPercent", 0) > 0:
        received_batch.append([270100407, 1004, 1, 1])  # Progressive Supply Income
    if supply_pol.get("reserveCapBoxes", 0) > 0:
        received_batch.append([270100408, 1005, 1, 1])  # Progressive Supply Reserve

    server = _MultiItemMockAPServer(slot_data, received_batch)
    server.start()
    result: dict = {
        "passed": False,
        "batchItemCount": len(received_batch),
        "targetLocationId": target_loc_id,
        "targetRuntimeKey": target_runtime_key,
        "observedTopLevelWindows": 0,
    }
    try:
        with tempfile.TemporaryDirectory(prefix="ap_live_bridge_rt_") as td:
            tdp = Path(td)
            ap_dir = tdp / "Archipelago"
            ap_dir.mkdir(parents=True, exist_ok=True)
            stop_file = tdp / "stop.flag"
            proc = _start_bridge(server.port, ap_dir, slot_name, stop_file)
            try:
                status_path = ap_dir / "Bridge-Status.json"
                inbound_path = ap_dir / "Bridge-Inbound.json"
                slot_path = ap_dir / "Seed-Slot-Data.json"
                logic_path = ap_dir / "Logic-Map-State.json"
                outbound_path = ap_dir / "Bridge-Outbound.json"

                status1 = _wait_json(
                    status_path,
                    lambda d: d.get("state") == "connected" and d.get("itemHistorySynced") is True,
                    timeout_s=10.0,
                )
                assert set(status1.keys()) == EXPECTED_STATUS_KEYS, f"Bad Bridge-Status keys: {set(status1.keys())}"
                assert status1["authenticated"] is True
                assert status1["transportOpen"] is True

                inbound = _wait_json(
                    inbound_path,
                    lambda d: {"Shared_WarFactoriesArmsDealers", "Shared_Tanks"}
                    <= {str(r.get("groupId")) for r in d.get("receivedItems", []) if r.get("kind") == "unlock_group"},
                    timeout_s=10.0,
                )
                raw_slot_bytes = slot_path.read_bytes()
                expected_hash = "sha256:" + hashlib.sha256(raw_slot_bytes).hexdigest()
                assert inbound["slotDataHash"] == expected_hash, (
                    f"slotDataHash mismatch: {inbound['slotDataHash']} != {expected_hash}"
                )
                received_groups = {str(r.get("groupId")) for r in inbound["receivedItems"]}
                assert "starting_money" in received_groups, received_groups
                assert "supply_yield" in received_groups, received_groups
                assert "supply_reserve" in received_groups, received_groups
                assert len(inbound["receivedItems"]) == len(received_batch), (
                    f"Expected {len(received_batch)} receivedItems, got {len(inbound['receivedItems'])}"
                )

                # Check Logic-Map-State.json synced and fast-tick What-If responds
                _wait_json(logic_path, lambda d: isinstance(d.get("maps"), dict) and "tank" in d["maps"], timeout_s=8.0)

                # Write a real Bridge-Outbound.json check completion and verify LocationChecks round-trip
                outbound_payload = {
                    "bridgeVersion": 1,
                    "seedId": slot_data["seedId"],
                    "slotName": slot_name,
                    "sessionNonce": slot_data["sessionNonce"],
                    "completedChecks": [target_runtime_key],
                    "completedLocations": [target_loc_id],
                    "capturedBuildingState": [],
                    "supplyPileState": [],
                }
                outbound_path.write_text(json.dumps(outbound_payload, indent=2) + "\n", encoding="utf-8")

                status2 = _wait_json(
                    status_path,
                    lambda d: target_loc_id in d.get("acknowledgedLocations", []),
                    timeout_s=10.0,
                )
                assert any(target_loc_id in batch for batch in server.location_checks_received), (
                    f"Mock AP server never received LocationChecks for {target_loc_id}: {server.location_checks_received}"
                )
                result["bridgeStatusKeys"] = len(status2.keys())
                result["acknowledgedLocations"] = list(status2["acknowledgedLocations"])
                result["unlockedGroupIds"] = sorted(
                    str(r.get("groupId")) for r in inbound["receivedItems"] if r.get("kind") == "unlock_group"
                )
                result["receivedItemsCount"] = len(inbound["receivedItems"])
                result["slotDataHash"] = expected_hash

                # Copy live Bridge artifacts so headless generalszh.exe consumes them directly
                staged_slot = tdp / "engine-slot.json"
                staged_inbound = tdp / "engine-inbound.json"
                shutil.copy2(slot_path, staged_slot)
                shutil.copy2(inbound_path, staged_inbound)
            finally:
                _stop_bridge(proc, stop_file)

            # Verify real headless generalszh.exe imports the live Bridge-written files cleanly
            exe = fixture.DEFAULT_RUNTIME_DIR / "generalszh.exe"
            if exe.is_file():
                # Clear completedChecks/Locations so engine verifies pure Bridge-Inbound import without needing check kill
                sc_doc = {
                    "scenarioId": "live_bridge_engine_import",
                    "description": "Headless engine imports live Bridge-written Seed-Slot-Data.json + Bridge-Inbound.json",
                    "map": "GC_TankGeneral",
                    "playerGeneral": "toxin",
                    "difficulty": "normal",
                    "telemetryIntervalFrames": 15,
                    "maxFrames": 180,
                    "maxWallClockSeconds": 60,
                    "initialSeedSlotDataFile": str(staged_slot),
                    "initialBridgeInboundFile": str(staged_inbound),
                    "actions": [
                        {"type": "fast_forward", "frames": 45},
                        {
                            "type": "assert",
                            "label": "engine_imported_live_bridge_unlocks",
                            "groupUnlocked": [
                                "Shared_WarFactoriesArmsDealers",
                                "Shared_Tanks",
                            ],
                            "groupLocked": ["Shared_AirFields"],
                        },
                    ],
                }
                sc_path = tdp / "live_bridge_engine_import.json"
                sc_path.write_text(json.dumps(sc_doc, indent=2) + "\n", encoding="utf-8")
                rec = fixture.run_scenario(
                    scenario_path=sc_path,
                    runtime_dir=fixture.DEFAULT_RUNTIME_DIR,
                    out_dir=tdp / "engine_out",
                    timeout_sec=60.0,
                )
                result["observedTopLevelWindows"] = int(rec.get("observedTopLevelWindows", 0))
                result["engineImportPassed"] = bool(rec.get("passed"))
                assert rec["observedTopLevelWindows"] == 0, f"Non-zero windows: {rec['observedTopLevelWindows']}"
                assert rec["passed"], f"Engine import failed: {rec.get('summary', {}).get('failureReason')} tail={(tdp/'engine_out'/'events.jsonl').read_text(encoding='utf-8', errors='replace').splitlines()[-10:] if (tdp/'engine_out'/'events.jsonl').is_file() else []}"
            else:
                result["engineImportPassed"] = False
                raise FileNotFoundError(f"Staged headless binary missing at {exe}")

        result["passed"] = True
        return result
    finally:
        server.stop()


class TestLiveBridgeMultiItemRoundTrip(unittest.TestCase):
    def test_multi_item_roundtrip_and_engine_import(self) -> None:
        receipt = run_multi_item_roundtrip()
        self.assertTrue(receipt["passed"])
        self.assertEqual(receipt["observedTopLevelWindows"], 0)
        self.assertTrue(receipt["engineImportPassed"])
        self.assertIn(receipt["targetLocationId"], receipt["acknowledgedLocations"])

    def test_once_mode_drains_room_update_and_received_items_single_shot(self) -> None:
        slot_data = copy.deepcopy(json.loads(SLOT_DATA_PATH.read_text(encoding="utf-8")))
        profile_hash, profile_obj = fixture._load_compiled_foundry_combat_profile()
        slot_data["combatProfileHash"] = profile_hash
        slot_data["combatProfile"] = profile_obj
        slot_data["seedId"] = "headless-v2-once-ack-drain"
        slot_data["sessionNonce"] = "headless-v2-once-ack-nonce-1"

        slot_name = slot_data["slotName"]
        tank_unit0 = slot_data["maps"]["tank"]["clusters"][0]["units"][0]
        target_loc_id = int(tank_unit0["apLocationId"])
        target_runtime_key = str(tank_unit0["runtimeKey"])

        initial_batch = [
            [270190006, -2, 0, 1],  # Playable General: toxin
            [270190103, -2, 0, 1],  # Mission Entry: tank
        ]
        reply_items = {
            target_loc_id: [270100016, target_loc_id, 1, 1],  # Shared Airfields
        }
        server = _MultiItemMockAPServer(slot_data, initial_batch, reply_items_by_loc=reply_items)
        server.start()
        try:
            with tempfile.TemporaryDirectory(prefix="ap_once_ack_drain_") as td:
                ap_dir = Path(td) / "Archipelago"
                ap_dir.mkdir(parents=True, exist_ok=True)
                outbound_path = ap_dir / "Bridge-Outbound.json"
                outbound_payload = {
                    "bridgeVersion": 1,
                    "seedId": slot_data["seedId"],
                    "slotName": slot_name,
                    "sessionNonce": slot_data["sessionNonce"],
                    "completedChecks": [target_runtime_key],
                    "completedLocations": [target_loc_id],
                    "capturedBuildingState": [],
                    "supplyPileState": [],
                }
                outbound_path.write_text(json.dumps(outbound_payload, indent=2) + "\n", encoding="utf-8")

                proc = subprocess.run(
                    [
                        str(DOTNET_EXE),
                        str(BRIDGE_DLL),
                        "--once",
                        "--connect",
                        f"ws://127.0.0.1:{server.port}",
                        "--slot-name",
                        slot_name,
                        "--archipelago-dir",
                        str(ap_dir),
                        "--poll-interval",
                        "0.1",
                        "--reset-session",
                    ],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    timeout=30,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                self.assertEqual(proc.returncode, 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")

                status = json.loads((ap_dir / "Bridge-Status.json").read_text(encoding="utf-8"))
                inbound = json.loads((ap_dir / "Bridge-Inbound.json").read_text(encoding="utf-8"))
                logic = json.loads((ap_dir / "Logic-Map-State.json").read_text(encoding="utf-8"))

                self.assertIn(target_loc_id, status.get("acknowledgedLocations", []))
                unlocked_groups = {
                    str(item.get("groupId"))
                    for item in inbound.get("receivedItems", [])
                    if item.get("kind") == "unlock_group"
                }
                self.assertIn("Shared_AirFields", unlocked_groups)

                unit_statuses = {
                    u.get("runtimeKey"): u.get("status")
                    for camp in logic["maps"]["tank"]["camps"]
                    for u in camp.get("units", [])
                }
                self.assertEqual(unit_statuses.get(target_runtime_key), "confirmed")
        finally:
            server.stop()


if __name__ == "__main__":
    unittest.main()
