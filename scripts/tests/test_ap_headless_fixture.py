#!/usr/bin/env python3
"""Unit and headless engine edge-case tests for APTestFixture and ap_headless_fixture.py."""

from __future__ import annotations

import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import ap_headless_fixture as runner  # noqa: E402


class APHeadlessFixtureUnitAndEdgeTests(unittest.TestCase):
    def test_seeded_bridge_staging_matches_raw_file_sha256(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            user_data = Path(tmp) / "UserData"
            info = runner._stage_seeded_bridge_files(
                user_data_dir=user_data,
                runner_setup={
                    "mode": "seeded",
                    "seedId": "edge-test-seed",
                    "slotName": "EdgeSlot",
                    "sessionNonce": "edge-nonce",
                    "starterGenerals": [2],
                    "unlockedGroupIds": ["Shared_WarFactoriesArmsDealers"],
                },
                default_general=2,
            )
            slot_bytes = Path(info["seedSlotDataPath"]).read_bytes()
            expected_hash = "sha256:" + hashlib.sha256(slot_bytes).hexdigest()
            self.assertEqual(info["slotDataHash"], expected_hash)

            inbound = json.loads(Path(info["bridgeInboundPath"]).read_text(encoding="utf-8"))
            self.assertEqual(inbound["slotDataHash"], expected_hash)
            self.assertEqual(inbound["slotDataPath"], "Seed-Slot-Data.json")
            self.assertEqual(inbound["receivedItems"][0]["groupId"], "Shared_WarFactoriesArmsDealers")

    def test_staged_runtime_excludes_third_party_big_archives(self) -> None:
        runtime_dir = runner.DEFAULT_RUNTIME_DIR
        if not runtime_dir.is_dir():
            self.skipTest("Headless runtime not staged yet")
        staged_bigs = {p.name for p in runtime_dir.glob("*.big")}
        for forbidden in ("310_ExpandedLANLobbyMenu.big", "990_DecalsZH.big", "PatchData.big", "PatchINI.big"):
            self.assertNotIn(forbidden, staged_bigs)
        self.assertIn("INIZH.big", staged_bigs)
        self.assertIn("MapsZH.big", staged_bigs)

    def test_cli_rejects_missing_headless_and_missing_userdata_with_zero_windows(self) -> None:
        exe = runner.DEFAULT_RUNTIME_DIR / "generalszh.exe"
        if not exe.is_file():
            self.skipTest("Staged generalszh.exe not present")

        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        with tempfile.TemporaryDirectory() as tmp:
            dummy_scenario = Path(tmp) / "dummy.json"
            dummy_scenario.write_text('{"scenarioId":"dummy","map":"GC_TankGeneral","actions":[]}', encoding="utf-8")

            # 1) Missing -headless MUST exit non-zero immediately before window init.
            proc_no_headless = subprocess.run(
                [str(exe), "-userDataDir", str(Path(tmp) / "UD1"), "-apTestFixture", str(dummy_scenario)],
                cwd=str(runner.DEFAULT_RUNTIME_DIR),
                capture_output=True,
                text=True,
                timeout=15,
                creationflags=creationflags,
            )
            self.assertNotEqual(proc_no_headless.returncode, 0)
            self.assertIn("requires -headless", proc_no_headless.stderr)

            # 2) Missing -userDataDir MUST exit non-zero immediately without touching Documents.
            proc_no_ud = subprocess.run(
                [str(exe), "-headless", "-apTestFixture", str(dummy_scenario)],
                cwd=str(runner.DEFAULT_RUNTIME_DIR),
                capture_output=True,
                text=True,
                timeout=15,
                creationflags=creationflags,
            )
            self.assertNotEqual(proc_no_ud.returncode, 0)
            self.assertIn("-userDataDir", proc_no_ud.stderr)

    def test_trigger_victory_refused_without_explicit_opt_in(self) -> None:
        exe = runner.DEFAULT_RUNTIME_DIR / "generalszh.exe"
        if not exe.is_file():
            self.skipTest("Staged generalszh.exe not present")

        with tempfile.TemporaryDirectory() as tmp:
            sc_path = Path(tmp) / "unauthorized_victory.json"
            sc_path.write_text(
                json.dumps(
                    {
                        "scenarioId": "edge_unauthorized_trigger_victory",
                        "map": "GC_TankGeneral",
                        "playerGeneral": "superweapon",
                        "allowTriggerVictory": False,
                        "maxFrames": 300,
                        "maxWallClockSeconds": 45,
                        "actions": [
                            {"type": "fast_forward", "frames": 5},
                            {"type": "trigger_victory", "quick": True},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            receipt = runner.run_scenario(
                scenario_path=sc_path,
                runtime_dir=runner.DEFAULT_RUNTIME_DIR,
                out_dir=Path(tmp) / "out_unauth",
                timeout_sec=60.0,
            )
            self.assertFalse(receipt["passed"])
            self.assertNotEqual(receipt["exitCode"], 0)
            self.assertEqual(receipt["observedTopLevelWindows"], 0)
            self.assertIn("allowTriggerVictory", receipt["summary"].get("failureReason", ""))

    def test_hard_max_frames_timeout_terminates_cleanly(self) -> None:
        exe = runner.DEFAULT_RUNTIME_DIR / "generalszh.exe"
        if not exe.is_file():
            self.skipTest("Staged generalszh.exe not present")

        with tempfile.TemporaryDirectory() as tmp:
            sc_path = Path(tmp) / "frame_timeout.json"
            sc_path.write_text(
                json.dumps(
                    {
                        "scenarioId": "edge_frame_timeout",
                        "map": "GC_TankGeneral",
                        "playerGeneral": "superweapon",
                        "maxFrames": 25,
                        "maxWallClockSeconds": 45,
                        "actions": [
                            {"type": "fast_forward", "frames": 400},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            receipt = runner.run_scenario(
                scenario_path=sc_path,
                runtime_dir=runner.DEFAULT_RUNTIME_DIR,
                out_dir=Path(tmp) / "out_timeout",
                timeout_sec=60.0,
            )
            self.assertFalse(receipt["passed"])
            self.assertNotEqual(receipt["exitCode"], 0)
            self.assertEqual(receipt["observedTopLevelWindows"], 0)
            self.assertIn("maxFrames", receipt["summary"].get("failureReason", ""))

    def test_v2_step_pause_interactive_seam(self) -> None:
        exe = runner.DEFAULT_RUNTIME_DIR / "generalszh.exe"
        if not exe.is_file():
            self.skipTest("Staged generalszh.exe not present")

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "out_step"
            out_dir.mkdir(parents=True, exist_ok=True)
            user_data = out_dir / "UserData"
            (user_data / "Save").mkdir(parents=True, exist_ok=True)
            (user_data / "Archipelago").mkdir(parents=True, exist_ok=True)

            sc_path = Path(tmp) / "step_pause.json"
            sc_path.write_text(
                json.dumps(
                    {
                        "scenarioId": "edge_v2_step_pause",
                        "executionMode": "step_pause",
                        "startPaused": True,
                        "map": "GC_TankGeneral",
                        "playerGeneral": "superweapon",
                        "maxFrames": 600,
                        "maxWallClockSeconds": 45,
                        "actions": [
                            {"type": "fast_forward", "frames": 12},
                            {"type": "assert", "label": "stepped_past_frame_12", "cashMin": 1000},
                        ],
                    }
                ),
                encoding="utf-8",
            )

            cmd = [
                str(exe),
                "-headless",
                "-noFPSLimit",
                "-userDataDir",
                str(user_data),
                "-apTestFixture",
                str(sc_path),
                "-apTestOutputDir",
                str(out_dir),
            ]
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.Popen(
                cmd,
                cwd=str(runner.DEFAULT_RUNTIME_DIR),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creationflags,
            )
            try:
                control_file = out_dir / "step-control.json"
                status_file = out_dir / "step-status.json"
                events_file = out_dir / "events.jsonl"

                # Wait for scenario_start in events.jsonl while paused.
                deadline = time.monotonic() + 25.0
                while time.monotonic() < deadline:
                    if events_file.is_file() and "scenario_start" in events_file.read_text(encoding="utf-8"):
                        break
                    time.sleep(0.05)

                # Step 15 frames first, wait for ack + paused=True in step-status.json,
                # dynamically append an assert via appendActions, step 2 frames, then quit cleanly.
                control_file.write_text(
                    json.dumps({"sequence": 1, "command": "step", "frames": 15}),
                    encoding="utf-8",
                )
                while time.monotonic() < deadline:
                    if status_file.is_file():
                        st = runner.loads_strict_unique_keys(status_file.read_text(encoding="utf-8"))
                        if st.get("acknowledgedSequence") == 1 and st.get("paused") is True:
                            break
                    time.sleep(0.05)

                control_file.write_text(
                    json.dumps(
                        {
                            "sequence": 2,
                            "command": "step",
                            "frames": 3,
                            "appendActions": [
                                {"type": "assert", "label": "dynamic_step_assert", "cashMin": 1000}
                            ],
                        }
                    ),
                    encoding="utf-8",
                )
                while time.monotonic() < deadline:
                    if status_file.is_file():
                        st = runner.loads_strict_unique_keys(status_file.read_text(encoding="utf-8"))
                        if st.get("acknowledgedSequence") == 2 and st.get("paused") is True:
                            break
                    time.sleep(0.05)

                control_file.write_text(
                    json.dumps({"sequence": 3, "command": "quit"}),
                    encoding="utf-8",
                )
                rc = proc.wait(timeout=25.0)
                self.assertEqual(rc, 0)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=5)

            summary = runner.loads_strict_unique_keys((out_dir / "summary.json").read_text(encoding="utf-8"))
            self.assertTrue(summary.get("passed"))
            step_events = [
                runner.loads_strict_unique_keys(line)
                for line in (out_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            self.assertEqual(step_events[0]["event"], "scenario_start")
            self.assertEqual(step_events[-1]["event"], "scenario_end")

    def test_unknown_assert_key_and_missing_target_tag_fail_closed(self) -> None:
        exe = runner.DEFAULT_RUNTIME_DIR / "generalszh.exe"
        if not exe.is_file():
            self.skipTest("Staged generalszh.exe not present")

        with tempfile.TemporaryDirectory() as tmp:
            # 1) Unknown/typo assert key MUST fail instead of counting as a passing assert.
            typo_sc = Path(tmp) / "typo_assert.json"
            typo_sc.write_text(
                json.dumps(
                    {
                        "scenarioId": "edge_typo_assert_key",
                        "map": "GC_TankGeneral",
                        "playerGeneral": "superweapon",
                        "maxFrames": 300,
                        "actions": [
                            {"type": "fast_forward", "frames": 5},
                            {"type": "assert", "label": "typo_cashEqual", "cashEqual": 99999999},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            r_typo = runner.run_scenario(typo_sc, runtime_dir=runner.DEFAULT_RUNTIME_DIR, out_dir=Path(tmp) / "out_typo", timeout_sec=60.0)
            self.assertFalse(r_typo["passed"])
            self.assertNotEqual(r_typo["exitCode"], 0)
            self.assertIn("unknown assert property 'cashEqual'", r_typo["summary"].get("failureReason", ""))

            # 2) Missing targetTag without pos MUST fail instead of falling back to Command Center coordinates.
            bad_target_sc = Path(tmp) / "missing_target.json"
            bad_target_sc.write_text(
                json.dumps(
                    {
                        "scenarioId": "edge_missing_target_tag",
                        "map": "GC_TankGeneral",
                        "playerGeneral": "superweapon",
                        "maxFrames": 300,
                        "actions": [
                            {"type": "fast_forward", "frames": 5},
                            {
                                "type": "spawn_unit",
                                "template": "ChinaTankOverlord",
                                "owner": "local",
                                "tag": "my_tank",
                                "pos": {"anchor": "local_cc", "dx": 120, "dy": 0},
                            },
                            {
                                "type": "command",
                                "verb": "attack",
                                "tag": "my_tank",
                                "targetTag": "nonexistent_target",
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            r_target = runner.run_scenario(
                bad_target_sc, runtime_dir=runner.DEFAULT_RUNTIME_DIR, out_dir=Path(tmp) / "out_target", timeout_sec=60.0
            )
            self.assertFalse(r_target["passed"])
            self.assertNotEqual(r_target["exitCode"], 0)
            self.assertIn("target selector did not match", r_target["summary"].get("failureReason", ""))

    def test_special_power_untargeted_cia_shortcut_spysatellite_and_invalid_actor_refusal(self) -> None:
        exe = runner.DEFAULT_RUNTIME_DIR / "generalszh.exe"
        if not exe.is_file():
            self.skipTest("Staged generalszh.exe not present")

        with tempfile.TemporaryDirectory() as tmp:
            # 1) Invalid actor lacking SpecialPowerModule MUST fail closed.
            bad_sp = Path(tmp) / "bad_actor_sp.json"
            bad_sp.write_text(
                json.dumps(
                    {
                        "scenarioId": "edge_invalid_actor_special_power",
                        "map": "GC_TankGeneral",
                        "playerGeneral": "superweapon",
                        "maxFrames": 300,
                        "actions": [
                            {"type": "fast_forward", "frames": 5},
                            {
                                "type": "command",
                                "verb": "special_power",
                                "template": "SupW_AmericaVehicleDozer",
                                "specialPower": "SpecialPowerSpySatellite",
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            r_bad = runner.run_scenario(bad_sp, runtime_dir=runner.DEFAULT_RUNTIME_DIR, out_dir=Path(tmp) / "out_bad_sp", timeout_sec=60.0)
            self.assertFalse(r_bad["passed"])
            self.assertNotEqual(r_bad["exitCode"], 0)
            self.assertIn("does not own SpecialPowerModule", r_bad["summary"].get("failureReason", ""))

            # 2) Untargeted Command_CIAIntelligence (SpyVisionSpecialPower::doSpecialPower) + shortcut Command_SpySatelliteScan.
            good_sp = Path(tmp) / "good_sp.json"
            good_sp.write_text(
                json.dumps(
                    {
                        "scenarioId": "edge_untargeted_and_shortcut_special_powers",
                        "map": "GC_TankGeneral",
                        "playerGeneral": "superweapon",
                        "maxFrames": 600,
                        "runnerSetup": {
                            "mode": "seeded",
                            "starterGenerals": [2],
                            "unlockedGroupIds": ["Shared_StrategyCentersPalacesPropaganda", "Upgrade_BattlePlans"],
                        },
                        "actions": [
                            {"type": "fast_forward", "frames": 15, "untilSpawnedChecksMin": 6, "maxFrames": 240},
                            {
                                "type": "spawn_unit",
                                "template": "SupW_AmericaPowerPlant",
                                "owner": "local",
                                "tag": "pp",
                                "pos": {"anchor": "local_cc", "dx": -180, "dy": -60},
                            },
                            {
                                "type": "spawn_unit",
                                "template": "SupW_AmericaStrategyCenter",
                                "owner": "local",
                                "tag": "strat",
                                "pos": {"anchor": "local_cc", "dx": -180, "dy": -180},
                            },
                            {"type": "fast_forward", "frames": 5},
                            {
                                "type": "command",
                                "verb": "special_power",
                                "tag": "strat",
                                "commandButton": "Command_CIAIntelligence",
                                "force": True,
                            },
                            {
                                "type": "command",
                                "verb": "special_power",
                                "commandButton": "Command_SpySatelliteScan",
                                "pos": {"anchor": "local_cc", "dx": 900, "dy": 700},
                            },
                            {"type": "fast_forward", "frames": 15},
                            {
                                "type": "assert",
                                "label": "cia_and_spysatellite_activated_in_engine",
                                "specialPowerOnCooldown": [
                                    "SuperweaponCIAIntelligence",
                                    "SpecialPowerSpySatellite",
                                ],
                                "positionRevealed": {"anchorCheckId": "cluster.tank.c02.u01"},
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            r_good = runner.run_scenario(good_sp, runtime_dir=runner.DEFAULT_RUNTIME_DIR, out_dir=Path(tmp) / "out_good_sp", timeout_sec=60.0)
            self.assertTrue(r_good["passed"], r_good["summary"].get("failureReason"))
            self.assertEqual(r_good["observedTopLevelWindows"], 0)

    def test_non_instant_dozer_build_until_construction_complete_and_unit_queue(self) -> None:
        exe = runner.DEFAULT_RUNTIME_DIR / "generalszh.exe"
        if not exe.is_file():
            self.skipTest("Staged generalszh.exe not present")

        with tempfile.TemporaryDirectory() as tmp:
            sc_path = Path(tmp) / "dozer_real_build.json"
            sc_path.write_text(
                json.dumps(
                    {
                        "scenarioId": "edge_real_dozer_construction",
                        "map": "GC_TankGeneral",
                        "playerGeneral": "superweapon",
                        "maxFrames": 2400,
                        "runnerSetup": {"mode": "seeded", "starterGenerals": [2]},
                        "actions": [
                            {"type": "fast_forward", "frames": 10},
                            {
                                "type": "build",
                                "template": "SupW_AmericaPowerPlant",
                                "instantComplete": False,
                                "tag": "real_pp",
                            },
                            {
                                "type": "fast_forward",
                                "untilConstructionComplete": "real_pp",
                                "maxFrames": 900,
                            },
                            {
                                "type": "build",
                                "template": "SupW_AmericaBarracks",
                                "instantComplete": False,
                                "tag": "real_rax",
                            },
                            {
                                "type": "fast_forward",
                                "untilConstructionComplete": "real_rax",
                                "maxFrames": 900,
                            },
                            {
                                "type": "build",
                                "template": "SupW_AmericaInfantryRanger",
                                "producerTag": "real_rax",
                                "tag": "real_ranger",
                            },
                            {
                                "type": "fast_forward",
                                "untilTagExists": "real_ranger",
                                "maxFrames": 450,
                            },
                            {
                                "type": "assert",
                                "label": "dozer_constructed_buildings_and_trained_ranger",
                                "tagConstructed": ["real_pp", "real_rax"],
                                "tagAlive": ["real_pp", "real_rax", "real_ranger"],
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            r = runner.run_scenario(sc_path, runtime_dir=runner.DEFAULT_RUNTIME_DIR, out_dir=Path(tmp) / "out_dozer", timeout_sec=90.0)
            self.assertTrue(r["passed"], r["summary"].get("failureReason"))
            self.assertEqual(r["observedTopLevelWindows"], 0)

    def test_fallback_21_unit_save_load_and_parallel_runner_workers(self) -> None:
        exe = runner.DEFAULT_RUNTIME_DIR / "generalszh.exe"
        if not exe.is_file():
            self.skipTest("Staged generalszh.exe not present")

        with tempfile.TemporaryDirectory() as tmp:
            # 1) Fallback 21-unit save_load + mid-mission pilot-sniped vehicle hulk across save_load.
            fb_sc = Path(tmp) / "fb_saveload.json"
            fb_sc.write_text(
                json.dumps(
                    {
                        "scenarioId": "edge_fallback_21unit_saveload_and_hulk",
                        "map": "GC_TankGeneral",
                        "playerGeneral": "superweapon",
                        "maxFrames": 3600,
                        "runnerSetup": {"mode": "fallback"},
                        "actions": [
                            {"type": "fast_forward", "frames": 15, "untilSpawnedChecksMin": 21, "maxFrames": 240},
                            {"type": "record_snapshot", "name": "pre_snipe"},
                            {
                                "type": "spawn_unit",
                                "template": "GLATankScorpion",
                                "owner": "enemy",
                                "tag": "edge_scorp",
                                "checkId": "kill_supw_vs_tank_21",
                                "hp": 150,
                                "holdPosition": True,
                                "pos": {"anchor": "local_cc", "dx": 230, "dy": 140},
                            },
                            {
                                "type": "spawn_unit",
                                "template": "GLAInfantryJarmenKell",
                                "owner": "local",
                                "tag": "kell",
                                "pos": {"anchorTag": "edge_scorp", "dx": -100, "dy": 0},
                            },
                            {
                                "type": "command",
                                "verb": "fire_weapon",
                                "tag": "kell",
                                "weaponSlot": "secondary",
                                "targetTag": "edge_scorp",
                            },
                            {"type": "fast_forward", "untilCheckComplete": "kill_supw_vs_tank_21", "maxFrames": 450},
                            {"type": "command", "verb": "despawn", "tag": "kell"},
                            {
                                "type": "assert",
                                "label": "sniped_paid_once_before_save",
                                "tagUnmanned": "edge_scorp",
                                "cashRef": "pre_snipe",
                                "cashDeltaEquals": 1000,
                                "checkKillsEquals": 1,
                            },
                            {"type": "save_load", "filename": "Fallback21UnitsEdge.sav", "verifySpawnerSnapshot": True},
                            {
                                "type": "assert",
                                "label": "fallback_units_and_hulk_restored",
                                "spawnedCheckSnapshotRestored": True,
                                "spawnedChecksAliveMin": 21,
                                "tagUnmanned": "edge_scorp",
                            },
                            {"type": "record_snapshot", "name": "post_load_pre_hulk"},
                            {
                                "type": "spawn_unit",
                                "template": "AmericaTankPaladin",
                                "owner": "local",
                                "veterancy": 3,
                                "count": 2,
                                "pos": {"anchorTag": "edge_scorp", "dx": -65, "dy": 0},
                            },
                            {
                                "type": "command",
                                "verb": "force_attack",
                                "template": "AmericaTankPaladin",
                                "targetTag": "edge_scorp",
                            },
                            {"type": "fast_forward", "untilObjectDead": "edge_scorp", "maxFrames": 450},
                            {
                                "type": "assert",
                                "label": "post_load_hulk_zero_double_pay",
                                "tagDead": "edge_scorp",
                                "cashRef": "post_load_pre_hulk",
                                "cashDeltaEquals": 0,
                                "checkKillsEquals": 1,
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            r_fb = runner.run_scenario(fb_sc, runtime_dir=runner.DEFAULT_RUNTIME_DIR, out_dir=Path(tmp) / "out_fb", timeout_sec=90.0)
            self.assertTrue(r_fb["passed"], r_fb["summary"].get("failureReason"))

            # 2) 4 concurrent CLI 'ap_headless_fixture.py run' processes WITHOUT --skip-stage (verifies stage lock + idempotence).
            fast_sc = REPO_ROOT / "scripts" / "fixtures" / "headless_v1" / "05b_boss_victory_fallback.json"

            def _run_parallel_worker(idx: int) -> tuple[int, int, str]:
                proc = subprocess.run(
                    [
                        sys.executable,
                        str(REPO_ROOT / "scripts" / "ap_headless_fixture.py"),
                        "run",
                        "--scenario",
                        str(fast_sc),
                        "--out-dir",
                        str(Path(tmp) / f"parallel_cli_{idx}"),
                    ],
                    cwd=str(REPO_ROOT),
                    capture_output=True,
                    text=True,
                    timeout=90,
                )
                return idx, proc.returncode, proc.stderr

            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                results = list(pool.map(_run_parallel_worker, range(4)))

            for idx, rc, stderr in results:
                self.assertEqual(rc, 0, f"Parallel worker {idx} failed (rc={rc}): {stderr}")

    def test_loads_strict_unique_keys_rejects_nested_and_top_level_duplicate_keys(self) -> None:
        valid = runner.loads_strict_unique_keys('{"event":"telemetry","wallClockMs":100,"counters":{"bridgeUnlocks":0}}')
        self.assertEqual(valid["wallClockMs"], 100)

        with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
            runner.loads_strict_unique_keys('{"event":"telemetry","wallClockMs":100,"cash":500,"wallClockMs":100}')

        with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
            runner.loads_strict_unique_keys('{"telemetry":{"cash":100,"cash":200}}')

    def test_hard_max_wall_clock_seconds_timeout_terminates_cleanly(self) -> None:
        exe = runner.DEFAULT_RUNTIME_DIR / "generalszh.exe"
        if not exe.is_file():
            self.skipTest("Staged generalszh.exe not present")

        with tempfile.TemporaryDirectory() as tmp:
            sc_path = Path(tmp) / "wall_clock_timeout.json"
            sc_path.write_text(
                json.dumps(
                    {
                        "scenarioId": "edge_wall_clock_timeout",
                        "map": "GC_TankGeneral",
                        "playerGeneral": "superweapon",
                        "maxFrames": 900000,
                        "maxWallClockSeconds": 3,
                        "actions": [
                            {"type": "fast_forward", "frames": 800000},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            out_dir = Path(tmp) / "out_wall_timeout"
            receipt = runner.run_scenario(
                scenario_path=sc_path,
                runtime_dir=runner.DEFAULT_RUNTIME_DIR,
                out_dir=out_dir,
                timeout_sec=45.0,
            )
            self.assertFalse(receipt["passed"])
            self.assertFalse(receipt["timedOut"])
            self.assertNotEqual(receipt["exitCode"], 0)
            self.assertEqual(receipt["observedTopLevelWindows"], 0)
            self.assertTrue(receipt["uniqueJsonKeysVerified"], receipt.get("jsonKeyError"))
            self.assertIn("maxWallClockSeconds", receipt["summary"].get("failureReason", ""))

            events = [
                runner.loads_strict_unique_keys(line)
                for line in (out_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            self.assertEqual(events[0]["event"], "scenario_start")
            self.assertEqual(events[-1]["event"], "scenario_end")
            self.assertEqual(events[-1].get("category"), "wall_clock_timeout")

    def test_sell_deconstruction_refund_and_fail_closed_invalid_targets(self) -> None:
        exe = runner.DEFAULT_RUNTIME_DIR / "generalszh.exe"
        if not exe.is_file():
            self.skipTest("Staged generalszh.exe not present")

        with tempfile.TemporaryDirectory() as tmp:
            # 1) Selling a non-structure unit MUST fail closed.
            non_struct_sc = Path(tmp) / "sell_non_structure.json"
            non_struct_sc.write_text(
                json.dumps(
                    {
                        "scenarioId": "edge_sell_non_structure",
                        "map": "GC_TankGeneral",
                        "playerGeneral": "superweapon",
                        "maxFrames": 300,
                        "actions": [
                            {"type": "fast_forward", "frames": 5},
                            {"type": "command", "verb": "sell", "template": "SupW_AmericaVehicleDozer"},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            r_non_struct = runner.run_scenario(
                non_struct_sc, runtime_dir=runner.DEFAULT_RUNTIME_DIR, out_dir=Path(tmp) / "out_sell_non_struct", timeout_sec=60.0
            )
            self.assertFalse(r_non_struct["passed"])
            self.assertIn("cannot sell non-structure", r_non_struct["summary"].get("failureReason", ""))

            # 2) Selling an under-construction structure MUST fail closed.
            under_con_sc = Path(tmp) / "sell_under_construction.json"
            under_con_sc.write_text(
                json.dumps(
                    {
                        "scenarioId": "edge_sell_under_construction",
                        "map": "GC_TankGeneral",
                        "playerGeneral": "superweapon",
                        "maxFrames": 300,
                        "actions": [
                            {"type": "fast_forward", "frames": 5},
                            {
                                "type": "build",
                                "template": "SupW_AmericaPowerPlant",
                                "instantComplete": False,
                                "tag": "uc_pp",
                            },
                            {"type": "command", "verb": "sell", "tag": "uc_pp"},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            r_under_con = runner.run_scenario(
                under_con_sc, runtime_dir=runner.DEFAULT_RUNTIME_DIR, out_dir=Path(tmp) / "out_sell_uc", timeout_sec=60.0
            )
            self.assertFalse(r_under_con["passed"])
            self.assertIn("cannot sell under-construction", r_under_con["summary"].get("failureReason", ""))

            # 3) Selling an already-sold structure a second time MUST fail closed.
            double_sell_sc = Path(tmp) / "sell_twice.json"
            double_sell_sc.write_text(
                json.dumps(
                    {
                        "scenarioId": "edge_sell_already_sold",
                        "map": "GC_TankGeneral",
                        "playerGeneral": "superweapon",
                        "maxFrames": 300,
                        "actions": [
                            {"type": "fast_forward", "frames": 5},
                            {
                                "type": "build",
                                "template": "SupW_AmericaPowerPlant",
                                "instantComplete": True,
                                "tag": "twice_pp",
                            },
                            {"type": "command", "verb": "sell", "tag": "twice_pp"},
                            {"type": "command", "verb": "sell", "tag": "twice_pp"},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            r_twice = runner.run_scenario(
                double_sell_sc, runtime_dir=runner.DEFAULT_RUNTIME_DIR, out_dir=Path(tmp) / "out_sell_twice", timeout_sec=60.0
            )
            self.assertFalse(r_twice["passed"])
            self.assertIn("cannot sell already-sold", r_twice["summary"].get("failureReason", ""))

            # 4) Issuing attack_move on a structure lacking AIUpdateInterface MUST fail closed.
            non_ai_sc = Path(tmp) / "amove_structure.json"
            non_ai_sc.write_text(
                json.dumps(
                    {
                        "scenarioId": "edge_attack_move_non_ai_structure",
                        "map": "GC_TankGeneral",
                        "playerGeneral": "superweapon",
                        "maxFrames": 300,
                        "actions": [
                            {"type": "fast_forward", "frames": 5},
                            {
                                "type": "build",
                                "template": "SupW_AmericaPowerPlant",
                                "instantComplete": True,
                                "tag": "static_pp",
                            },
                            {
                                "type": "command",
                                "verb": "attack_move",
                                "tag": "static_pp",
                                "pos": {"anchor": "local_cc", "dx": 200, "dy": 0},
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            r_non_ai = runner.run_scenario(
                non_ai_sc, runtime_dir=runner.DEFAULT_RUNTIME_DIR, out_dir=Path(tmp) / "out_non_ai", timeout_sec=60.0
            )
            self.assertFalse(r_non_ai["passed"])
            self.assertIn("lack AIUpdateInterface", r_non_ai["summary"].get("failureReason", ""))

            # 5) Positive live sell deconstruction + 50% refund ($450 on $900 SupW_AmericaPowerPlant) + position guard.
            good_sell_sc = Path(tmp) / "sell_refund_and_pos_guard.json"
            good_sell_sc.write_text(
                json.dumps(
                    {
                        "scenarioId": "edge_sell_refund_and_position_guard",
                        "map": "GC_TankGeneral",
                        "playerGeneral": "superweapon",
                        "maxFrames": 1800,
                        "actions": [
                            {"type": "fast_forward", "frames": 10},
                            {
                                "type": "build",
                                "template": "SupW_AmericaPowerPlant",
                                "instantComplete": True,
                                "tag": "refund_pp",
                            },
                            {"type": "record_snapshot", "name": "pre_sell_pp"},
                            {"type": "command", "verb": "sell", "tag": "refund_pp"},
                            {"type": "fast_forward", "untilObjectDead": "refund_pp", "maxFrames": 360},
                            {
                                "type": "spawn_unit",
                                "template": "ChinaTankGattling",
                                "owner": "local",
                                "veterancy": 3,
                                "tag": "pos_guard_tank",
                                "pos": {"anchor": "local_cc", "dx": 170, "dy": -130},
                            },
                            {
                                "type": "command",
                                "verb": "guard",
                                "tag": "pos_guard_tank",
                                "pos": {"anchor": "local_cc", "dx": 220, "dy": -130},
                            },
                            {"type": "fast_forward", "frames": 40},
                            {
                                "type": "spawn_unit",
                                "template": "ChinaInfantryRedguard",
                                "owner": "enemy",
                                "hp": 40,
                                "holdPosition": True,
                                "tag": "pos_intruder",
                                "pos": {"anchor": "local_cc", "dx": 245, "dy": -130},
                            },
                            {"type": "fast_forward", "untilObjectDead": "pos_intruder", "maxFrames": 360},
                            {
                                "type": "assert",
                                "label": "power_plant_deconstructed_with_450_refund_and_pos_guard_killed_intruder",
                                "tagDead": ["refund_pp", "pos_intruder"],
                                "cashRef": "pre_sell_pp",
                                "cashDeltaEquals": 450,
                                "bridgeUnlocksEquals": 0,
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            r_good_sell = runner.run_scenario(
                good_sell_sc, runtime_dir=runner.DEFAULT_RUNTIME_DIR, out_dir=Path(tmp) / "out_good_sell", timeout_sec=60.0
            )
            self.assertTrue(r_good_sell["passed"], r_good_sell["summary"].get("failureReason"))
            self.assertTrue(r_good_sell["uniqueJsonKeysVerified"], r_good_sell.get("jsonKeyError"))

    def test_crit04_shuffled_promotions_lock_then_unlock_and_empty_bridge_admission(self) -> None:
        exe = runner.DEFAULT_RUNTIME_DIR / "generalszh.exe"
        if not exe.is_file():
            self.skipTest("Staged generalszh.exe not present")

        with tempfile.TemporaryDirectory() as tmp:
            # 1) Foundry shuffled_optional: Rank-1 player WITH 3 science points is still CRIT-04 blocked
            # from buying SCIENCE_Pathfinder / SCIENCE_SpyDrone or firing Command_SpyDrone until grant_promotion arrives.
            promo_sc = Path(tmp) / "shuffled_promo_crit04.json"
            promo_sc.write_text(
                json.dumps(
                    {
                        "scenarioId": "edge_crit04_shuffled_promotions",
                        "map": "GC_TankGeneral",
                        "playerGeneral": "superweapon",
                        "maxFrames": 1800,
                        "runnerSetup": {
                            "mode": "seeded",
                            "seedId": "crit04-shuffled-promo-seed",
                            "slotName": "FixturePlayer",
                            "sessionNonce": "crit04-promo-01",
                            "promotionMode": "shuffled_optional",
                            "starterGenerals": [2, 3, 6],
                        },
                        "actions": [
                            {"type": "fast_forward", "frames": 15},
                            {
                                "type": "spawn_unit",
                                "template": "SupW_AmericaInfantryRanger",
                                "owner": "local",
                                "grantSciencePurchasePoints": 3,
                                "pos": {"anchor": "local_cc", "dx": 120, "dy": 0},
                            },
                            {"type": "upgrade", "science": "SCIENCE_Pathfinder", "expectBlocked": True},
                            {"type": "upgrade", "science": "SCIENCE_SpyDrone", "expectBlocked": True},
                            {
                                "type": "command",
                                "verb": "special_power",
                                "commandButton": "Command_SpyDrone",
                                "expectBlocked": True,
                                "pos": {"anchor": "local_cc", "dx": 300, "dy": 200},
                            },
                            {
                                "type": "command",
                                "verb": "special_power",
                                "commandButton": "Command_SpyDroneFromShortcut",
                                "expectBlocked": True,
                                "pos": {"anchor": "local_cc", "dx": 300, "dy": 200},
                            },
                            {
                                "type": "assert",
                                "label": "shuffled_sciences_and_spydrone_refused_despite_4_science_points",
                                "lacksScience": ["SCIENCE_Pathfinder", "SCIENCE_SpyDrone"],
                                "sciencePurchasePointsEquals": 4,
                                "lockRefusalsEquals": 4,
                                "bridgeUnlocksEquals": 0,
                            },
                            {
                                "type": "bridge_inject",
                                "pollImmediately": True,
                                "addReceivedItems": [
                                    {
                                        "sequence": 1,
                                        "kind": "grant_promotion",
                                        "groupId": "superweapon:SCIENCE_Pathfinder",
                                        "apItemId": 270100202,
                                    },
                                    {
                                        "sequence": 2,
                                        "kind": "grant_promotion",
                                        "groupId": "superweapon:SCIENCE_SpyDrone",
                                        "apItemId": 270101021,
                                    },
                                ],
                            },
                            {
                                "type": "assert",
                                "label": "grant_promotion_unlocked_sciences_and_counted_one_bridge_unlock",
                                "hasScience": ["SCIENCE_Pathfinder", "SCIENCE_SpyDrone"],
                                "sciencePurchasePointsEquals": 4,
                                "bridgeUnlocksEquals": 1,
                            },
                            {
                                "type": "command",
                                "verb": "special_power",
                                "commandButton": "Command_SpyDroneFromShortcut",
                                "pos": {"anchor": "local_cc", "dx": 320, "dy": 180},
                            },
                            {"type": "fast_forward", "frames": 10},
                            {
                                "type": "assert",
                                "label": "spydrone_activated_after_promotion_unlock",
                                "specialPowerOnCooldown": "SpecialPowerSpyDrone",
                                "bridgeUnlocksEquals": 1,
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            r_promo = runner.run_scenario(
                promo_sc, runtime_dir=runner.DEFAULT_RUNTIME_DIR, out_dir=Path(tmp) / "out_promo", timeout_sec=60.0
            )
            self.assertTrue(r_promo["passed"], r_promo["summary"].get("failureReason"))
            self.assertTrue(r_promo["uniqueJsonKeysVerified"], r_promo.get("jsonKeyError"))

            # 2) Mid-mission empty Bridge-Inbound.json admission on unbound fallback profile MUST keep bridgeUnlocks == 0.
            empty_admit_sc = Path(tmp) / "empty_unbound_admission.json"
            empty_admit_sc.write_text(
                json.dumps(
                    {
                        "scenarioId": "edge_empty_mid_mission_unbound_admission",
                        "map": "GC_TankGeneral",
                        "playerGeneral": "superweapon",
                        "maxFrames": 600,
                        "runnerSetup": {"mode": "fallback"},
                        "actions": [
                            {"type": "fast_forward", "frames": 15},
                            {"type": "bridge_inject", "pollImmediately": True},
                            {"type": "fast_forward", "frames": 10},
                            {
                                "type": "assert",
                                "label": "empty_profile_admission_emitted_zero_bridge_unlocks",
                                "bridgeUnlocksEquals": 0,
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            out_empty = Path(tmp) / "out_empty_admit"
            r_empty = runner.run_scenario(
                empty_admit_sc, runtime_dir=runner.DEFAULT_RUNTIME_DIR, out_dir=out_empty, timeout_sec=60.0
            )
            self.assertTrue(r_empty["passed"], r_empty["summary"].get("failureReason"))
            self.assertTrue(r_empty["uniqueJsonKeysVerified"], r_empty.get("jsonKeyError"))
            empty_events = [
                runner.loads_strict_unique_keys(line)["event"]
                for line in (out_empty / "events.jsonl").read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            self.assertNotIn("bridge_unlock", empty_events)

    def test_alpha_package_validator_rejects_fixture_enabled_binary(self) -> None:
        exe = runner.DEFAULT_RUNTIME_DIR / "generalszh.exe"
        if not exe.is_file():
            self.skipTest("Staged generalszh.exe not present")

        pwsh = shutil.which("pwsh") or shutil.which("powershell")
        if not pwsh:
            self.skipTest("PowerShell unavailable")

        with tempfile.TemporaryDirectory() as tmp:
            pkg_out = Path(tmp) / "pkg_out"
            pkg_out.mkdir()
            proc = subprocess.run(
                [
                    pwsh,
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(REPO_ROOT / "scripts" / "package_generalsap_alpha.ps1"),
                    "-RuntimeDir",
                    str(runner.DEFAULT_RUNTIME_DIR),
                    "-OutputDir",
                    str(pkg_out),
                    "-PackageVersion",
                    "0.1.0-fixture-reject",
                ],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                timeout=60,
            )
            self.assertNotEqual(proc.returncode, 0)
            combined = proc.stdout + "\n" + proc.stderr
            self.assertIn("contains test-fixture code", combined)

    def test_parse_general_index_matches_cpp_aliases_and_rejects_invalid_specs(self) -> None:
        self.assertEqual(runner._parse_general_index(None), 2)
        self.assertEqual(runner._parse_general_index(0), 0)
        self.assertEqual(runner._parse_general_index(8), 8)
        self.assertEqual(runner._parse_general_index("3"), 3)
        self.assertEqual(runner._parse_general_index("FactionChinaTankGeneral"), 3)
        self.assertEqual(runner._parse_general_index("infa"), 4)
        self.assertEqual(runner._parse_general_index("slth"), 8)
        self.assertEqual(runner._parse_general_index("FactionAmericaSuperWeaponGeneral"), 2)

        with self.assertRaises(ValueError):
            runner._parse_general_index("nonexistent_general")
        with self.assertRaises(ValueError):
            runner._parse_general_index(9)
        with self.assertRaises(ValueError):
            runner._parse_general_index(True)

    def test_multi_sell_atomicity_and_mid_deconstruction_save_load(self) -> None:
        exe = runner.DEFAULT_RUNTIME_DIR / "generalszh.exe"
        if not exe.is_file():
            self.skipTest("Staged generalszh.exe not present")

        with tempfile.TemporaryDirectory() as tmp:
            # 1) Multi-object sell with [valid_pp, under_construction_pp] MUST fail atomically without selling valid_pp.
            mixed_uc_sc = Path(tmp) / "multi_sell_mixed_uc.json"
            mixed_uc_sc.write_text(
                json.dumps(
                    {
                        "scenarioId": "edge_multi_sell_mixed_uc",
                        "map": "GC_TankGeneral",
                        "playerGeneral": "superweapon",
                        "maxFrames": 300,
                        "actions": [
                            {"type": "fast_forward", "frames": 5},
                            {"type": "build", "template": "SupW_AmericaPowerPlant", "instantComplete": True, "tag": "valid_pp"},
                            {"type": "build", "template": "SupW_AmericaPowerPlant", "instantComplete": False, "tag": "uc_pp"},
                            {"type": "command", "verb": "sell", "tag": ["valid_pp", "uc_pp"]},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            out_mixed_uc = Path(tmp) / "out_mixed_uc"
            r_mixed_uc = runner.run_scenario(
                mixed_uc_sc, runtime_dir=runner.DEFAULT_RUNTIME_DIR, out_dir=out_mixed_uc, timeout_sec=60.0
            )
            self.assertFalse(r_mixed_uc["passed"])
            self.assertIn("cannot sell under-construction", r_mixed_uc["summary"].get("failureReason", ""))
            # valid_pp + CommandCenter + uc_pp: production/structure telemetry confirms valid_pp stayed alive at failure.
            self.assertEqual(r_mixed_uc["summary"]["telemetry"]["commandCenterCount"], 1)

            # 2) Multi-object sell with [valid_pp, missing_tag] MUST fail closed without selling valid_pp.
            missing_tag_sc = Path(tmp) / "multi_sell_missing_tag.json"
            missing_tag_sc.write_text(
                json.dumps(
                    {
                        "scenarioId": "edge_multi_sell_missing_tag",
                        "map": "GC_TankGeneral",
                        "playerGeneral": "superweapon",
                        "maxFrames": 300,
                        "actions": [
                            {"type": "fast_forward", "frames": 5},
                            {"type": "build", "template": "SupW_AmericaPowerPlant", "instantComplete": True, "tag": "valid_pp"},
                            {"type": "command", "verb": "sell", "tag": ["valid_pp", "missing_tag"]},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            r_missing = runner.run_scenario(
                missing_tag_sc, runtime_dir=runner.DEFAULT_RUNTIME_DIR, out_dir=Path(tmp) / "out_missing_tag", timeout_sec=60.0
            )
            self.assertFalse(r_missing["passed"])
            self.assertIn("missing_tag", r_missing["summary"].get("failureReason", ""))

            # 3) Multi-object sell with duplicate [valid_pp, valid_pp] MUST fail closed atomically.
            dup_tag_sc = Path(tmp) / "multi_sell_dup_tag.json"
            dup_tag_sc.write_text(
                json.dumps(
                    {
                        "scenarioId": "edge_multi_sell_dup_tag",
                        "map": "GC_TankGeneral",
                        "playerGeneral": "superweapon",
                        "maxFrames": 300,
                        "actions": [
                            {"type": "fast_forward", "frames": 5},
                            {"type": "build", "template": "SupW_AmericaPowerPlant", "instantComplete": True, "tag": "valid_pp"},
                            {"type": "command", "verb": "sell", "tag": ["valid_pp", "valid_pp"]},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            r_dup = runner.run_scenario(
                dup_tag_sc, runtime_dir=runner.DEFAULT_RUNTIME_DIR, out_dir=Path(tmp) / "out_dup_tag", timeout_sec=60.0
            )
            self.assertFalse(r_dup["passed"])
            self.assertIn("duplicate target ObjectID", r_dup["summary"].get("failureReason", ""))

            # 4) Mid-deconstruction save_load while structure is actively in BuildAssistant::m_sellList,
            # verifying post-load deconstruction completes and deposits exact $450 refund.
            mid_sell_save_sc = Path(tmp) / "mid_sell_save_load.json"
            mid_sell_save_sc.write_text(
                json.dumps(
                    {
                        "scenarioId": "edge_mid_deconstruction_save_load",
                        "map": "GC_TankGeneral",
                        "playerGeneral": "superweapon",
                        "maxFrames": 1200,
                        "actions": [
                            {"type": "fast_forward", "frames": 15, "untilSpawnedChecksMin": 21, "maxFrames": 240},
                            {"type": "build", "template": "SupW_AmericaPowerPlant", "instantComplete": True, "tag": "mid_sell_pp"},
                            {"type": "record_snapshot", "name": "before_mid_sell"},
                            {"type": "command", "verb": "sell", "tag": "mid_sell_pp"},
                            {"type": "fast_forward", "frames": 15},
                            {"type": "assert", "label": "still_deconstructing_before_save", "tagAlive": "mid_sell_pp"},
                            {"type": "save_load", "filename": "MidDeconstructionSell.sav", "verifySpawnerSnapshot": True},
                            {"type": "assert", "label": "still_alive_immediately_after_load", "tagAlive": "mid_sell_pp"},
                            {"type": "fast_forward", "untilObjectDead": "mid_sell_pp", "maxFrames": 360},
                            {
                                "type": "assert",
                                "label": "mid_deconstruction_save_load_completed_and_refunded_450",
                                "tagDead": "mid_sell_pp",
                                "cashRef": "before_mid_sell",
                                "cashDeltaEquals": 450,
                                "spawnedCheckSnapshotRestored": True,
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            r_mid_sell = runner.run_scenario(
                mid_sell_save_sc, runtime_dir=runner.DEFAULT_RUNTIME_DIR, out_dir=Path(tmp) / "out_mid_sell", timeout_sec=60.0
            )
            self.assertTrue(r_mid_sell["passed"], r_mid_sell["summary"].get("failureReason"))
            self.assertTrue(r_mid_sell["uniqueJsonKeysVerified"], r_mid_sell.get("jsonKeyError"))

    def test_crit04_combat_drop_and_moab_upgrade_science_lock_plus_noop_bridge_receipt(self) -> None:
        exe = runner.DEFAULT_RUNTIME_DIR / "generalszh.exe"
        if not exe.is_file():
            self.skipTest("Staged generalszh.exe not present")

        with tempfile.TemporaryDirectory() as tmp:
            sc_path = Path(tmp) / "crit04_combat_drop_and_moab.json"
            sc_path.write_text(
                json.dumps(
                    {
                        "scenarioId": "edge_crit04_combat_drop_and_moab_science_lock",
                        "map": "GC_TankGeneral",
                        "playerGeneral": "FactionAmericaSuperWeaponGeneral",
                        "maxFrames": 2400,
                        "runnerSetup": {
                            "mode": "seeded",
                            "seedId": "crit04-combatdrop-moab-seed",
                            "slotName": "FixturePlayer",
                            "sessionNonce": "crit04-cd-moab-01",
                            "promotionMode": "shuffled_optional",
                        },
                        "actions": [
                            {"type": "fast_forward", "frames": 15},
                            {
                                "type": "spawn_unit",
                                "template": "SupW_AmericaStrategyCenter",
                                "owner": "local",
                                "tag": "strat",
                                "pos": {"anchor": "local_cc", "dx": -180, "dy": -180},
                            },
                            {
                                "type": "spawn_unit",
                                "template": "SupW_AmericaVehicleChinook",
                                "owner": "local",
                                "riderTemplate": "SupW_AmericaInfantryRanger",
                                "tag": "drop_chinook",
                                "pos": {"anchor": "local_cc", "dx": 140, "dy": -120},
                            },
                            {"type": "fast_forward", "frames": 5},
                            {"type": "record_snapshot", "name": "before_locked_attempts"},
                            {
                                "type": "upgrade",
                                "upgrade": "Upgrade_AmericaMOAB",
                                "producerTag": "strat",
                                "expectBlocked": True,
                                "checkMultiSelectUI": True,
                            },
                            {
                                "type": "command",
                                "verb": "combat_drop",
                                "tag": "drop_chinook",
                                "expectBlocked": True,
                                "checkMultiSelectUI": True,
                                "pos": {"anchor": "local_cc", "dx": 190, "dy": -120},
                            },
                            {
                                "type": "assert",
                                "label": "moab_and_combat_drop_refused_across_ui_and_backend",
                                "cashRef": "before_locked_attempts",
                                "cashDeltaEquals": 0,
                                "tagNonEmptyContainer": "drop_chinook",
                                "lockRefusalsEquals": 2,
                                "bridgeUnlocksEquals": 0,
                            },
                            {
                                "type": "bridge_inject",
                                "pollImmediately": True,
                                "addReceivedItems": [
                                    {
                                        "sequence": 1,
                                        "kind": "unlock_group",
                                        "groupId": "Shared_Barracks",
                                    }
                                ],
                            },
                            {
                                "type": "assert",
                                "label": "already_unlocked_baseline_group_did_not_inflate_bridge_unlocks",
                                "bridgeUnlocksEquals": 0,
                            },
                            {
                                "type": "bridge_inject",
                                "pollImmediately": True,
                                "addUnlockedUnits": ["Command_CombatDrop"],
                                "addReceivedItems": [
                                    {
                                        "sequence": 2,
                                        "kind": "grant_promotion",
                                        "groupId": "superweapon:SCIENCE_DaisyCutter",
                                        "apItemId": 270101017,
                                    }
                                ],
                            },
                            {
                                "type": "assert",
                                "label": "real_unlock_delivery_incremented_bridge_unlocks_once",
                                "hasScience": "SCIENCE_DaisyCutter",
                                "bridgeUnlocksEquals": 1,
                            },
                            {
                                "type": "upgrade",
                                "upgrade": "Upgrade_AmericaMOAB",
                                "producerTag": "strat",
                            },
                            {
                                "type": "command",
                                "verb": "combat_drop",
                                "tag": "drop_chinook",
                                "pos": {"anchor": "local_cc", "dx": 175, "dy": -120},
                            },
                            {"type": "fast_forward", "frames": 300},
                            {
                                "type": "assert",
                                "label": "unlocked_combat_drop_deployed_ranger_and_moab_deducted_cost",
                                "tagEmptyContainer": "drop_chinook",
                                "cashRef": "before_locked_attempts",
                                "cashMax": 11000,
                                "bridgeUnlocksEquals": 1,
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            r = runner.run_scenario(
                sc_path, runtime_dir=runner.DEFAULT_RUNTIME_DIR, out_dir=Path(tmp) / "out_cd_moab", timeout_sec=60.0
            )
            self.assertTrue(r["passed"], r["summary"].get("failureReason"))
            self.assertTrue(r["uniqueJsonKeysVerified"], r.get("jsonKeyError"))


if __name__ == "__main__":
    unittest.main()
