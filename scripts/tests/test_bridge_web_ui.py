"""Headless static + live HTTP/WebSocket contract tests for GeneralsAPBridge --web-ui.

Static contract tests always run (no build required). Live HTTP/WS contract tests
automatically skip if the built GeneralsAPBridge.dll does not yet include --web-ui.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import socket
import struct
import subprocess
import tempfile
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BRIDGE_DIR = REPO_ROOT / "tools" / "bridge" / "GeneralsAPBridge"
CSPROJ_PATH = BRIDGE_DIR / "GeneralsAPBridge.csproj"
PROGRAM_CS = BRIDGE_DIR / "Program.cs"
SERVER_CS = BRIDGE_DIR / "WebUi" / "CompanionWebServer.cs"
HTML_CS = BRIDGE_DIR / "WebUi" / "CompanionDashboardHtml.cs"
BRIDGE_DLL = BRIDGE_DIR / "bin" / "Release" / "net8.0" / "GeneralsAPBridge.dll"
DOTNET_EXE = Path(r"C:\Program Files\dotnet\dotnet.exe")


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _http_json(
    url: str,
    method: str = "GET",
    payload: dict | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 5.0,
) -> tuple[int, dict]:
    hdrs = dict(headers or {})
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
            return resp.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(body)
        except json.JSONDecodeError:
            parsed = {"raw": body}
        return err.code, parsed


def _ws_read_one_text_frame(
    host: str,
    port: int,
    path: str = "/ws",
    timeout: float = 5.0,
    sock_out: list[socket.socket] | None = None,
) -> tuple[socket.socket, dict]:
    key = base64.b64encode(os.urandom(16)).decode("ascii")
    s = socket.create_connection((host, port), timeout=timeout)
    s.settimeout(timeout)
    req = (
        f"GET {path} HTTP/1.1\r\n"
        f"Host: {host}:{port}\r\n"
        f"Upgrade: websocket\r\n"
        f"Connection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {key}\r\n"
        f"Sec-WebSocket-Version: 13\r\n\r\n"
    )
    s.sendall(req.encode("ascii"))
    buf = b""
    while b"\r\n\r\n" not in buf:
        chunk = s.recv(4096)
        if not chunk:
            raise AssertionError("WebSocket handshake closed early")
        buf += chunk
    header_bytes, remainder = buf.split(b"\r\n\r\n", 1)
    header_text = header_bytes.decode("latin-1")
    if "101 Switching Protocols" not in header_text:
        s.close()
        raise AssertionError(f"Expected 101 Switching Protocols, got:\n{header_text}")
    expected_accept = base64.b64encode(
        hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode("ascii")).digest()
    ).decode("ascii")
    if f"Sec-WebSocket-Accept: {expected_accept}" not in header_text:
        s.close()
        raise AssertionError("Invalid Sec-WebSocket-Accept header")
    if sock_out is not None:
        sock_out.append(s)
    frame = _ws_recv_json(s, remainder)
    return s, frame


def _ws_recv_json(s: socket.socket, initial: bytes = b"") -> dict:
    buf = initial

    def need(n: int) -> bytes:
        nonlocal buf
        while len(buf) < n:
            chunk = s.recv(4096)
            if not chunk:
                raise AssertionError("WebSocket closed before full frame arrived")
            buf += chunk
        out, buf = buf[:n], buf[n:]
        return out

    b1, b2 = struct.unpack("!BB", need(2))
    opcode = b1 & 0x0F
    if opcode != 1:
        raise AssertionError(f"Expected text frame (opcode 1), got opcode={opcode}")
    length = b2 & 0x7F
    if length == 126:
        (length,) = struct.unpack("!H", need(2))
    elif length == 127:
        (length,) = struct.unpack("!Q", need(8))
    if b2 & 0x80:
        mask = need(4)
        raw = bytes(b ^ mask[i % 4] for i, b in enumerate(need(length)))
    else:
        raw = need(length)
    return json.loads(raw.decode("utf-8"))


def _bridge_supports_web_ui() -> bool:
    if not DOTNET_EXE.exists() or not BRIDGE_DLL.exists():
        return False
    proc = subprocess.run(
        [str(DOTNET_EXE), str(BRIDGE_DLL), "--help"],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    return proc.returncode == 0 and "--web-ui" in proc.stdout


class TestBridgeWebUiStaticContracts(unittest.TestCase):
    def test_zero_nuget_dependencies(self) -> None:
        csproj = CSPROJ_PATH.read_text(encoding="utf-8")
        self.assertNotIn("PackageReference", csproj)

    def test_server_uses_builtin_httplistener_and_websockets(self) -> None:
        src = SERVER_CS.read_text(encoding="utf-8")
        self.assertIn("HttpListener", src)
        self.assertIn("System.Net.WebSockets", src)
        self.assertIn('DefaultHost = "127.0.0.1"', src)
        self.assertIn("DefaultPort = 18765", src)
        self.assertIn("SECURITY WARNING", src)
        self.assertIn("CryptographicOperations.FixedTimeEquals", src)
        self.assertIn("CancellationTokenSource", src)
        self.assertIn("web_chat_outbox.jsonl", src)
        self.assertIn("File.Replace", src)

    def test_map_image_keys_are_allowlisted(self) -> None:
        src = SERVER_CS.read_text(encoding="utf-8")
        self.assertIn("AllowedMapDirs", src)
        self.assertIn("MapKeyRegex", src)
        self.assertIn("Invalid or disallowed map key.", src)
        for key in ("air_force", "laser", "superweapon", "tank", "nuke", "stealth", "toxin", "boss"):
            self.assertIn(f'["{key}"]', src)

    def test_state_reader_matches_logic_map_state_schema(self) -> None:
        src = SERVER_CS.read_text(encoding="utf-8")
        for key in ('mo["camps"]', 'mo["techBuildings"]', 'mo["victoryStatus"]', 'mo["counts"]'):
            self.assertIn(key, src)

    def test_dashboard_html_has_no_external_cdn_refs(self) -> None:
        html = HTML_CS.read_text(encoding="utf-8")
        self.assertNotRegex(html, re.compile(r'https?://', re.IGNORECASE))
        self.assertIn("Live Mirror", html)
        self.assertIn("YAML Builder", html)
        self.assertIn("Setup Wizard", html)
        self.assertIn("/api/chat", html)
        self.assertIn("/api/presets/generate", html)
        self.assertIn("/api/setup/status", html)
        self.assertIn("/api/setup/prepare", html)
        self.assertIn("@media (max-width: 900px)", html)

    def test_program_wires_web_ui_flags_additively(self) -> None:
        src = PROGRAM_CS.read_text(encoding="utf-8")
        for flag in ("--web-ui", "--web-host", "--web-token"):
            self.assertIn(f'"{flag}"', src)
        self.assertIn("CompanionWebServer", src)


class TestBridgeWebUiLiveContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not _bridge_supports_web_ui():
            raise unittest.SkipTest(
                "Rebuilt GeneralsAPBridge.dll with --web-ui is not available yet."
            )

    def _start_server(
        self,
        archipelago_dir: Path,
        extra_args: list[str] | None = None,
    ) -> tuple[subprocess.Popen[str], int]:
        port = _find_free_port()
        cmd = [
            str(DOTNET_EXE),
            str(BRIDGE_DLL),
            "--web-ui",
            str(port),
            "--archipelago-dir",
            str(archipelago_dir),
        ]
        if extra_args:
            cmd.extend(extra_args)
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        deadline = time.monotonic() + 8.0
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                out, err = proc.communicate(timeout=2)
                raise AssertionError(f"Bridge web server exited early:\nSTDOUT:\n{out}\nSTDERR:\n{err}")
            try:
                status, data = _http_json(f"http://127.0.0.1:{port}/api/health", timeout=0.5)
                if status == 200 and data.get("ok"):
                    return proc, port
            except Exception:
                time.sleep(0.1)
        proc.terminate()
        raise AssertionError("Timed out waiting for companion web server /api/health")

    def _stop_server(self, proc: subprocess.Popen[str]) -> None:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2)

    def test_rest_and_websocket_contracts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ap_dir = Path(tmp) / "Archipelago"
            ap_dir.mkdir(parents=True)
            proc, port = self._start_server(ap_dir)
            sockets: list[socket.socket] = []
            try:
                base = f"http://127.0.0.1:{port}"

                # 1. HTML shell offline check
                with urllib.request.urlopen(base + "/", timeout=5) as resp:
                    html = resp.read().decode("utf-8")
                    self.assertEqual(resp.status, 200)
                    self.assertIn("GeneralsAP Companion", html)
                    self.assertIn("default-src 'self'", resp.headers.get("Content-Security-Policy", ""))

                # 2. Health
                st, health = _http_json(base + "/api/health")
                self.assertEqual(st, 200)
                self.assertTrue(health["ok"])
                self.assertTrue(health["isLoopback"])
                self.assertFalse(health["authRequired"])

                # 3. Setup status + path traversal guard
                st, setup = _http_json(base + "/api/setup/status")
                self.assertEqual(st, 200)
                self.assertIn("checks", setup)
                self.assertIn("dotnetOk", setup)
                bad_root = urllib.parse.quote(r"C:\Games\..\Windows", safe="")
                st, bad_setup = _http_json(f"{base}/api/setup/status?cloneRoot={bad_root}")
                self.assertEqual(st, 400)
                self.assertFalse(bad_setup["ok"])
                st, bad_prep = _http_json(
                    base + "/api/setup/prepare",
                    method="POST",
                    payload={"cloneRoot": "relative/path"},
                )
                self.assertEqual(st, 400)
                self.assertFalse(bad_prep["ok"])

                # 4. Presets catalog, generate, check
                st, presets_resp = _http_json(base + "/api/presets")
                self.assertEqual(st, 200)
                preset_ids = [p["id"] for p in presets_resp["presets"]]
                self.assertIn("standard-7camp", preset_ids)

                st, gen = _http_json(
                    base + "/api/presets/generate",
                    method="POST",
                    payload={
                        "preset": "standard-7camp",
                        "player": "TestPilot",
                        "overrides": {"camps_per_mission": "8", "trap_percent": "5"},
                    },
                )
                self.assertEqual(st, 200)
                self.assertIn("name: TestPilot", gen["yaml"])
                self.assertIn("camps_per_mission: 8", gen["yaml"])
                self.assertIn("poolOverflowWarning", gen["estimate"])

                st, chk = _http_json(
                    base + "/api/presets/check",
                    method="POST",
                    payload={"yaml": gen["yaml"]},
                )
                self.assertEqual(st, 200)
                self.assertTrue(chk["ok"])
                self.assertGreater(chk["optionCount"], 5)

                # 5. State offline/empty doesn't crash
                st, state = _http_json(base + "/api/state")
                self.assertEqual(st, 200)
                self.assertEqual(state["connectionState"], "offline")

                # 6. Chat outbox queuing + newline rejection
                st, chat_bad = _http_json(
                    base + "/api/chat",
                    method="POST",
                    payload={"message": "line1\nline2"},
                )
                self.assertEqual(st, 400)
                self.assertFalse(chat_bad["ok"])

                st, chat_ok = _http_json(
                    base + "/api/chat",
                    method="POST",
                    payload={"message": "!hint Tank General Medal"},
                )
                self.assertEqual(st, 200)
                self.assertTrue(chat_ok["queued"]["isCommand"])
                outbox = ap_dir / "web_chat_outbox.jsonl"
                self.assertTrue(outbox.exists())
                row = json.loads(outbox.read_text(encoding="utf-8").strip().splitlines()[-1])
                self.assertEqual(row["message"], "!hint Tank General Medal")

                # 7. Map-image traversal rejection
                for bad_key in ("..%2Fsecret", "unknown_map", "air_force.png"):
                    st, err = _http_json(f"{base}/api/map-image/{bad_key}")
                    self.assertIn(st, (400, 404), f"Expected 400/404 for map key {bad_key}, got {st}: {err}")

                # 8. WebSocket snapshot + live delta push on file change
                ws_sock, snap = _ws_read_one_text_frame("127.0.0.1", port, "/ws", sock_out=sockets)
                self.assertEqual(snap["type"], "snapshot")
                (ap_dir / "Bridge-Status.json").write_text(
                    json.dumps(
                        {
                            "schemaVersion": 1,
                            "state": "connected",
                            "seedId": "seed-ws-test",
                            "slotName": "WsTester",
                        }
                    ),
                    encoding="utf-8",
                )
                delta = _ws_recv_json(ws_sock)
                self.assertEqual(delta["type"], "delta")
                self.assertEqual(delta["state"]["connectionState"], "connected")
                self.assertEqual(delta["state"]["seedId"], "seed-ws-test")
            finally:
                for s in sockets:
                    try:
                        s.close()
                    except OSError:
                        pass
                self._stop_server(proc)

    def test_web_token_guard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ap_dir = Path(tmp) / "Archipelago"
            ap_dir.mkdir(parents=True)
            token = "s3cret-test-token-42"
            proc, port = self._start_server(ap_dir, extra_args=["--web-token", token])
            try:
                base = f"http://127.0.0.1:{port}"
                st, unauth = _http_json(base + "/api/state")
                self.assertEqual(st, 401)
                self.assertFalse(unauth["ok"])

                st, health = _http_json(base + "/api/health")
                self.assertEqual(st, 200)
                self.assertTrue(health["authRequired"])
                self.assertNotIn("archipelagoDir", health)

                st, authed = _http_json(
                    base + "/api/state",
                    headers={"X-GeneralsAP-Token": token},
                )
                self.assertEqual(st, 200)
                self.assertTrue(authed["ok"])

                st, q_authed = _http_json(f"{base}/api/state?token={token}")
                self.assertEqual(st, 200)
                self.assertTrue(q_authed["ok"])
            finally:
                self._stop_server(proc)


if __name__ == "__main__":
    unittest.main()
