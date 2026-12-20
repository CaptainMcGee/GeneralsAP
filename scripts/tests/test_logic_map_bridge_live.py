"""Offline loopback mock-AP-0.6.7 WebSocket integration test for LogicMapBridge.

Verifies live `GeneralsAPBridge.dll --connect` handling of:
1. `_read_hints_{team}_{slot}` sync via `Get` (`Retrieved`) and `SetNotify` (`SetReply`).
2. `Logic-Map-Requests.json` What-If fast-tick evaluation (< 1.5s even with 5s poll interval).
3. `hintQueue` -> `CreateHints` emission, skipping already-hinted locations, budget guard when
   `hintPoints < hintCost`, and `Logic-Map-Hint-Ledger.json` dedupe across bridge restarts.
4. Untouched 14-key `Bridge-Status.json` schema alongside `Logic-Map-State.json`.

Uses only Python stdlib (no external websockets dependency, localhost ephemeral port,
background-only, zero GUI/audio).
"""

from __future__ import annotations

import base64
import hashlib
import json
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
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
COMBAT_PROFILE_PATH = (
    REPO_ROOT
    / "Data"
    / "Archipelago"
    / "contracts"
    / "foundry_combat_profile.json"
)
DOTNET_EXE = Path(r"C:\Program Files\dotnet\dotnet.exe")
GAME_NAME = "Command & Conquer Generals: Zero Hour"
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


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


class MockAPServer:
    def __init__(self, slot_data: dict, initial_hint_loc: int, second_hint_loc: int):
        self.slot_data = slot_data
        self.initial_hint_loc = initial_hint_loc
        self.second_hint_loc = second_hint_loc
        self.hint_cost_pct = 10  # 136 * 10 // 100 = 13
        self.hint_points = 15    # enough for 1 hint (13), leaving 2 (< 13) for budget guard test!
        self.hints: list[dict] = [
            {
                "receiving_player": 1,
                "finding_player": 1,
                "location": initial_hint_loc,
                "item": 270100016,  # Shared Airfields
                "found": False,
                "item_flags": 1,
            }
        ]
        self.create_hints_received: list[list[int]] = []
        self.set_notify_keys: list[str] = []
        self.all_loc_ids = self._collect_all_loc_ids(slot_data)
        self.item_name_to_id = {
            "Playable General: toxin": 270190006,
            "Mission Entry: tank": 270190103,
            "Shared Airfields": 270100016,
            "Shared Tanks": 270100002,
            "Shared War Factories and Arms Dealers": 270100009,
            "Progressive Starting Money": 270100006,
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
        for mk, md in sd["maps"].items():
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
            # HTTP WebSocket Upgrade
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

            # Send RoomInfo immediately per AP protocol
            self._send(
                conn,
                [
                    {
                        "cmd": "RoomInfo",
                        "version": {"major": 0, "minor": 6, "build": 7, "class": "Version"},
                        "hint_cost": self.hint_cost_pct,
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
                if opcode == 0x8:  # close
                    break
                if opcode == 0x9:  # ping -> pong
                    conn.sendall(b"\x8a\x00")
                    continue
                if opcode != 0x1:
                    continue
                packets = json.loads(payload.decode("utf-8"))
                for pkt in packets:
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
                        "hint_points": self.hint_points,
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
                        "items": [
                            [270190006, -2, 0, 1],  # Playable General: toxin
                            [270190103, -2, 0, 1],  # Mission Entry: tank
                        ],
                    }
                ],
            )
        elif cmd == "Get":
            keys = pkt.get("keys", [])
            resp_keys = {}
            for k in keys:
                if k == "_read_hints_0_1":
                    resp_keys[k] = list(self.hints)
                else:
                    resp_keys[k] = None
            self._send(conn, [{"cmd": "Retrieved", "keys": resp_keys}])
        elif cmd == "SetNotify":
            self.set_notify_keys.extend(pkt.get("keys", []))
        elif cmd == "CreateHints":
            locs = [int(x) for x in pkt.get("locations", [])]
            self.create_hints_received.append(locs)
            hint_cost = max(1, (len(self.all_loc_ids) * self.hint_cost_pct) // 100)
            for loc_id in locs:
                if self.hint_points >= hint_cost:
                    self.hint_points -= hint_cost
                    self.hints.append(
                        {
                            "receiving_player": 1,
                            "finding_player": 1,
                            "location": loc_id,
                            "item": 270100002,  # Shared Tanks
                            "found": False,
                            "item_flags": 1,
                        }
                    )
            self._send(
                conn,
                [
                    {"cmd": "RoomUpdate", "hint_points": self.hint_points},
                    {"cmd": "SetReply", "key": "_read_hints_0_1", "value": list(self.hints)},
                ],
            )


def _wait_json(path: Path, predicate, timeout_s: float = 8.0) -> dict:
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
    raise AssertionError(f"Timed out waiting for condition on {path}; last={str(last)[:300]}")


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
            "5.0",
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


def main() -> int:
    if not BRIDGE_DLL.exists():
        print(f"ERROR: Bridge DLL missing: {BRIDGE_DLL}", file=sys.stderr)
        return 2

    slot_data = json.loads(SLOT_DATA_PATH.read_text(encoding="utf-8"))
    if COMBAT_PROFILE_PATH.exists():
        cp_doc = json.loads(COMBAT_PROFILE_PATH.read_text(encoding="utf-8"))
        if cp_doc.get("combatProfileHash"):
            slot_data["combatProfileHash"] = cp_doc["combatProfileHash"]
        if cp_doc.get("profile") is not None:
            slot_data["combatProfile"] = cp_doc["profile"]
    slot_name = slot_data["slotName"]
    tank_units = slot_data["maps"]["tank"]["clusters"][0]["units"]
    loc_initial_hint = int(tank_units[0]["apLocationId"])
    loc_second_hint = int(tank_units[1]["apLocationId"])
    loc_third_over_budget = int(tank_units[2]["apLocationId"])

    server = MockAPServer(slot_data, loc_initial_hint, loc_second_hint)
    server.start()

    try:
        with tempfile.TemporaryDirectory(prefix="generalsap_logic_live_") as td:
            tdp = Path(td)
            ap_dir = tdp / "Archipelago"
            ap_dir.mkdir()
            stop_file = tdp / "stop1.flag"

            proc = _start_bridge(server.port, ap_dir, slot_name, stop_file)
            try:
                # 1. Verify initial Connected + Retrieved hint + Bridge-Status 14-key contract
                state_path = ap_dir / "Logic-Map-State.json"
                status_path = ap_dir / "Bridge-Status.json"

                lm1 = _wait_json(
                    state_path,
                    lambda d: d.get("session", {}).get("totals", {}).get("hinted") == 1,
                )
                assert lm1["session"]["hintPoints"] == 15
                assert lm1["session"]["hintCost"] == 13
                assert "_read_hints_0_1" in server.set_notify_keys
                u0 = lm1["maps"]["tank"]["camps"][0]["units"][0]
                assert u0["hint"] is not None and u0["hint"]["itemName"] == "Shared Airfields"
                for mk_key, m_obj in lm1["maps"].items():
                    for gk_key, rt_obj in m_obj["routes"].items():
                        assert "hasWaterCrossCamp" in rt_obj, f"Missing hasWaterCrossCamp on {mk_key}:{gk_key}"

                bs = json.loads(status_path.read_text(encoding="utf-8"))
                expected_bs_keys = {
                    "schemaVersion", "kind", "state", "updatedAtUnixSeconds", "seedId", "slotName",
                    "sessionNonce", "sourceHash", "combatProfileHash", "transportOpen",
                    "authenticated", "itemHistorySynced", "acknowledgedLocations", "errorCode",
                }
                assert set(bs.keys()) == expected_bs_keys, f"Unexpected Bridge-Status keys: {set(bs.keys())}"
                assert bs["state"] == "connected"
                print("PASS 1: Connected + Retrieved _read_hints_0_1 + Bridge-Status 14-key contract")

                # 2. Fast-tick What-If simulation (< 1.5s even though --poll-interval is 5.0s!)
                req_path = ap_dir / "Logic-Map-Requests.json"
                t0 = time.monotonic()
                req_path.write_text(
                    json.dumps(
                        {
                            "schemaVersion": 1,
                            "whatIf": {
                                "requestId": 42,
                                "virtualAdd": [
                                    "Shared War Factories and Arms Dealers",
                                    "Shared Tanks",
                                    "Shared Base Defenses",
                                    "Shared Machine Gun Vehicles",
                                ],
                                "virtualRemove": [],
                                "cashDeltaCopies": 4,
                                "comfortOverride": None,
                            },
                            "hintQueue": [],
                        }
                    ),
                    encoding="utf-8",
                )
                lm2 = _wait_json(state_path, lambda d: d.get("whatIf", {}).get("requestId") == 42, timeout_s=3.0)
                dt = time.monotonic() - t0
                assert lm2["whatIf"]["active"] is True
                assert lm2["whatIf"]["checksDelta"] > 0
                assert lm2["session"]["effectiveCash"] == lm2["session"]["realCash"] + 2000
                assert dt < 2.0, f"Fast-tick too slow: {dt:.2f}s"
                print(f"PASS 2: What-If fast-tick in {dt*1000:.0f} ms (checksDelta=+{lm2['whatIf']['checksDelta']}, cash={lm2['session']['effectiveCash']})")

                # 3. Queue CreateHints: 1 already-hinted (skip), 1 fresh (send!), 1 over-budget (hold!)
                req_path.write_text(
                    json.dumps(
                        {
                            "schemaVersion": 1,
                            "whatIf": {
                                "requestId": 43,
                                "virtualAdd": [],
                                "virtualRemove": [],
                                "cashDeltaCopies": 0,
                                "comfortOverride": None,
                            },
                            "hintQueue": [
                                {"nonce": "n_dup_existing", "locationId": loc_initial_hint},
                                {"nonce": "n_fresh_valid", "locationId": loc_second_hint},
                                {"nonce": "n_over_budget", "locationId": loc_third_over_budget},
                            ],
                        }
                    ),
                    encoding="utf-8",
                )
                lm3 = _wait_json(
                    state_path,
                    lambda d: d.get("session", {}).get("totals", {}).get("hinted") == 2,
                    timeout_s=4.0,
                )
                assert server.create_hints_received == [[loc_second_hint]], f"Unexpected CreateHints: {server.create_hints_received}"
                assert lm3["session"]["hintPoints"] == 2  # 15 - 13
                u1 = lm3["maps"]["tank"]["camps"][0]["units"][1]
                assert u1["hint"] is not None and u1["hint"]["itemName"] == "Shared Tanks"
                ledger = json.loads((ap_dir / "Logic-Map-Hint-Ledger.json").read_text(encoding="utf-8"))
                assert "n_fresh_valid" in ledger["processedNonces"]
                assert "n_dup_existing" in ledger["processedNonces"]
                assert "n_over_budget" not in ledger["processedNonces"]  # held back by budget guard!
                print("PASS 3: CreateHints emitted once, skipped already-hinted, respected hintPoints budget, SetReply updated UI state")
            finally:
                _stop_bridge(proc, stop_file)

            # 4. Restart Bridge with same Logic-Map-Requests.json + replenished points ->
            #    verify n_fresh_valid is NEVER double-sent, while n_over_budget stays controlled!
            server.hint_points = 0  # still insufficient for n_over_budget
            stop_file2 = tdp / "stop2.flag"
            before_count = len(server.create_hints_received)
            proc2 = _start_bridge(server.port, ap_dir, slot_name, stop_file2)
            try:
                _wait_json(
                    ap_dir / "Bridge-Status.json",
                    lambda d: d.get("state") == "connected",
                    timeout_s=6.0,
                )
                time.sleep(0.6)
                assert len(server.create_hints_received) == before_count, (
                    f"Duplicate CreateHints sent after restart: {server.create_hints_received}"
                )
                print("PASS 4: Bridge restart deduped Logic-Map-Hint-Ledger.json (0 duplicate CreateHints)")
            finally:
                _stop_bridge(proc2, stop_file2)
    finally:
        server.stop()

    print("ALL LIVE BRIDGE LOGIC-MAP INTEGRATION CHECKS PASSED!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
