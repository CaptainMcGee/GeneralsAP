#!/usr/bin/env python3
"""Unit, live-fixture, and render smoke tests for spatial telemetry & MP4 timelapse rendering."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

import cv2

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import ap_headless_fixture as runner  # noqa: E402
import render_match_timelapse as rmt  # noqa: E402


class RenderMatchTimelapseTests(unittest.TestCase):
    def test_parse_map_terrain_challenge_maps(self) -> None:
        maps_dir = REPO_ROOT / "tools" / "cluster-editor" / "public" / "maps"
        expectations = (
            ("GC_SuperWeaponsGeneral.map", 2500.0, 3000.0, True),
            ("GC_TankGeneral.map", 4000.0, 3000.0, True),
            ("GC_AirGeneral.map", 2200.0, 2850.0, True),
        )
        for fname, exp_w, exp_h, expect_water in expectations:
            path = maps_dir / fname
            if not path.is_file():
                self.skipTest(f"Missing challenge map {path}")
            terrain = rmt.parse_map_terrain(path)
            self.assertAlmostEqual(terrain.map_width, exp_w, places=1)
            self.assertAlmostEqual(terrain.map_height, exp_h, places=1)
            self.assertGreater(terrain.heights_playable.size, 0)
            if expect_water:
                self.assertGreaterEqual(len(terrain.water_polygons), 1)

    def test_fixture_spatial_telemetry_opt_in_contract(self) -> None:
        exe = runner.DEFAULT_RUNTIME_DIR / "generalszh.exe"
        if not exe.is_file():
            self.skipTest("Staged generalszh.exe not present")

        with tempfile.TemporaryDirectory() as tmp:
            # 1) Default / false emits zero spatial events.
            sc_off = Path(tmp) / "spatial_off.json"
            sc_off.write_text(
                json.dumps(
                    {
                        "scenarioId": "test_spatial_off",
                        "map": "GC_TankGeneral",
                        "playerGeneral": "superweapon",
                        "recordSpatialTelemetry": False,
                        "telemetryIntervalFrames": 15,
                        "maxFrames": 300,
                        "actions": [{"type": "fast_forward", "frames": 45}],
                    }
                ),
                encoding="utf-8",
            )
            out_off = Path(tmp) / "out_off"
            r_off = runner.run_scenario(sc_off, runtime_dir=runner.DEFAULT_RUNTIME_DIR, out_dir=out_off, timeout_sec=60.0)
            self.assertTrue(r_off["passed"], r_off["summary"].get("failureReason"))
            self.assertEqual(r_off["observedTopLevelWindows"], 0)
            self.assertTrue(r_off["uniqueJsonKeysVerified"], r_off.get("jsonKeyError"))
            ev_off = [
                runner.loads_strict_unique_keys(line)
                for line in (out_off / "events.jsonl").read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            self.assertEqual(sum(1 for e in ev_off if e.get("event") == "spatial"), 0)

            # 2) Opt-in true emits map extents, spatial snapshots, and action targetX/targetY.
            sc_on = Path(tmp) / "spatial_on.json"
            sc_on.write_text(
                json.dumps(
                    {
                        "scenarioId": "test_spatial_on",
                        "map": "GC_TankGeneral",
                        "playerGeneral": "superweapon",
                        "recordSpatialTelemetry": True,
                        "telemetryIntervalFrames": 15,
                        "maxFrames": 600,
                        "actions": [
                            {"type": "fast_forward", "frames": 20},
                            {
                                "type": "build",
                                "template": "SupW_AmericaPowerPlant",
                                "instantComplete": True,
                                "tag": "pp_test",
                            },
                            {
                                "type": "command",
                                "verb": "move",
                                "template": "SupW_AmericaVehicleDozer",
                                "pos": {"anchor": "local_cc", "dx": 180, "dy": 80},
                            },
                            {"type": "fast_forward", "frames": 30},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            out_on = Path(tmp) / "out_on"
            r_on = runner.run_scenario(sc_on, runtime_dir=runner.DEFAULT_RUNTIME_DIR, out_dir=out_on, timeout_sec=60.0)
            self.assertTrue(r_on["passed"], r_on["summary"].get("failureReason"))
            self.assertEqual(r_on["observedTopLevelWindows"], 0)
            self.assertTrue(r_on["uniqueJsonKeysVerified"], r_on.get("jsonKeyError"))

            ev_on = [
                runner.loads_strict_unique_keys(line)
                for line in (out_on / "events.jsonl").read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            sc_start = next(e for e in ev_on if e.get("event") == "scenario_start")
            self.assertTrue(sc_start.get("recordSpatialTelemetry"))
            self.assertAlmostEqual(float(sc_start.get("mapWidth", 0.0)), 4000.0, places=1)
            self.assertAlmostEqual(float(sc_start.get("mapHeight", 0.0)), 3000.0, places=1)

            sp_events = [e for e in ev_on if e.get("event") == "spatial"]
            self.assertGreaterEqual(len(sp_events), 2)
            last_sp = sp_events[-1]
            self.assertIn("localBuildings", last_sp)
            self.assertIn("localUnits", last_sp)
            self.assertIn("enemies", last_sp)
            self.assertIn("supplyDocks", last_sp)
            self.assertGreaterEqual(len(last_sp["localBuildings"]), 2)
            self.assertGreaterEqual(len(last_sp["localUnits"]), 1)

            act_events = [e for e in ev_on if e.get("event") == "action_executed" and e.get("actionType") in ("build", "command")]
            self.assertGreaterEqual(len(act_events), 2)
            for ae in act_events:
                self.assertIn("targetX", ae)
                self.assertIn("targetY", ae)

    def test_synthetic_render_smoke_writes_decodable_mp4s(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp) / "run"
            out_dir = Path(tmp) / "out"
            run_dir.mkdir()

            events = [
                {
                    "event": "scenario_start",
                    "frame": 0,
                    "wallClockMs": 10,
                    "scenarioId": "synth_smoke",
                    "mapSpec": "GC_TankGeneral",
                    "resolvedMap": r"Maps\GC_TankGeneral\GC_TankGeneral.map",
                    "playerGeneral": 2,
                    "recordSpatialTelemetry": True,
                    "mapWidth": 4000.0,
                    "mapHeight": 3000.0,
                },
                {
                    "event": "telemetry",
                    "frame": 0,
                    "cash": 13000,
                    "supplyIncomeTotal": 0,
                    "moneySpentTotal": 0,
                    "armyCount": 2,
                    "armyTotalCost": 1600,
                    "mobileCombatCount": 2,
                    "mobileCombatCost": 1600,
                    "builderCount": 1,
                    "idleBuilderCount": 1,
                    "harvesterCount": 0,
                    "commandCenterCount": 1,
                    "productionBuildingCount": 1,
                    "powerProduction": 5,
                    "powerConsumption": 2,
                    "hasSufficientPower": True,
                    "baseAnchor": {"x": 420.0, "y": 430.0},
                    "localStructures": {"SupW_AmericaCommandCenter": 1, "SupW_AmericaPowerPlant": 1},
                    "localCompletedStructures": {"SupW_AmericaCommandCenter": 1, "SupW_AmericaPowerPlant": 1},
                    "localArmyTemplates": {"SupW_AmericaVehicleHumvee": 2},
                    "neutralTechBuildings": [{"objectId": 99, "template": "TechOilDerrick", "owner": "neutral", "x": 1100.0, "y": 800.0, "hpPct": 100.0}],
                    "garrisonableBuildings": [],
                    "visibleEnemyStructures": [],
                    "readySpecialPowers": ["SpecialPowerSpySatellite"],
                    "enemyWavePressureNearBase": {"unitCount": 0, "totalCost": 0, "radius": 600, "centroid": None, "templates": {}},
                    "spawnedChecks": {"alive": 1, "completed": 0, "total": 1, "units": [{"objectId": 500, "checkId": "c1", "clusterId": "c00", "tier": "easy", "guardX": 1400.0, "guardY": 900.0, "hpPct": 100.0}]},
                    "counters": {"checkKills": 0, "victory": False, "defeat": False},
                },
                {
                    "event": "spatial",
                    "frame": 0,
                    "mapWidth": 4000.0,
                    "mapHeight": 3000.0,
                    "supplyDocks": [{"x": 240.0, "y": 250.0, "boxes": 350}],
                    "localBuildings": [
                        {"id": 1, "x": 420.0, "y": 430.0, "template": "SupW_AmericaCommandCenter", "hpPct": 100.0, "isUnderConstruction": False, "category": "cc"},
                        {"id": 2, "x": 360.0, "y": 540.0, "template": "SupW_AmericaPowerPlant", "hpPct": 80.0, "isUnderConstruction": True, "category": "power"},
                    ],
                    "localUnits": [
                        {"id": 10, "x": 470.0, "y": 460.0, "template": "SupW_AmericaVehicleDozer", "hpPct": 100.0, "category": "builder"},
                        {"id": 11, "x": 520.0, "y": 500.0, "template": "SupW_AmericaVehicleHumvee", "hpPct": 90.0, "category": "vehicle"},
                    ],
                    "enemies": [
                        {"id": 200, "x": 3200.0, "y": 2200.0, "template": "Tank_ChinaCommandCenter", "hpPct": 100.0, "isStructure": True, "shroud": "shrouded", "isApCheck": False, "category": "cc"},
                    ],
                },
                {
                    "event": "action_executed",
                    "frame": 60,
                    "actionIndex": 0,
                    "actionType": "command",
                    "verb": "attack_move",
                    "ok": True,
                    "detail": "attack_move issued",
                    "originX": 520.0,
                    "originY": 500.0,
                    "targetX": 900.0,
                    "targetY": 750.0,
                },
                {
                    "event": "telemetry",
                    "frame": 900,
                    "cash": 9500,
                    "supplyIncomeTotal": 4000,
                    "moneySpentTotal": 7500,
                    "armyCount": 4,
                    "armyTotalCost": 3200,
                    "mobileCombatCount": 4,
                    "mobileCombatCost": 3200,
                    "builderCount": 2,
                    "idleBuilderCount": 1,
                    "harvesterCount": 2,
                    "commandCenterCount": 1,
                    "productionBuildingCount": 2,
                    "powerProduction": 5,
                    "powerConsumption": 3,
                    "hasSufficientPower": True,
                    "baseAnchor": {"x": 420.0, "y": 430.0},
                    "localStructures": {"SupW_AmericaCommandCenter": 1, "SupW_AmericaPowerPlant": 1},
                    "localCompletedStructures": {"SupW_AmericaCommandCenter": 1, "SupW_AmericaPowerPlant": 1},
                    "localArmyTemplates": {"SupW_AmericaVehicleHumvee": 4},
                    "neutralTechBuildings": [{"objectId": 99, "template": "TechOilDerrick", "owner": "local", "x": 1100.0, "y": 800.0, "hpPct": 100.0}],
                    "garrisonableBuildings": [],
                    "visibleEnemyStructures": [],
                    "readySpecialPowers": [],
                    "enemyWavePressureNearBase": {"unitCount": 2, "totalCost": 1400, "radius": 600, "centroid": {"x": 750.0, "y": 600.0}, "templates": {"Tank_ChinaTankBattleMaster": 2}},
                    "spawnedChecks": {"alive": 0, "completed": 1, "total": 1, "units": []},
                    "counters": {"checkKills": 1, "victory": False, "defeat": False},
                },
                {
                    "event": "spatial",
                    "frame": 900,
                    "mapWidth": 4000.0,
                    "mapHeight": 3000.0,
                    "supplyDocks": [{"x": 240.0, "y": 250.0, "boxes": 280}],
                    "localBuildings": [
                        {"id": 1, "x": 420.0, "y": 430.0, "template": "SupW_AmericaCommandCenter", "hpPct": 92.0, "isUnderConstruction": False, "category": "cc"},
                        {"id": 2, "x": 360.0, "y": 540.0, "template": "SupW_AmericaPowerPlant", "hpPct": 100.0, "isUnderConstruction": False, "category": "power"},
                    ],
                    "localUnits": [
                        {"id": 10, "x": 500.0, "y": 510.0, "template": "SupW_AmericaVehicleDozer", "hpPct": 100.0, "category": "builder"},
                        {"id": 11, "x": 720.0, "y": 620.0, "template": "SupW_AmericaVehicleHumvee", "hpPct": 70.0, "category": "vehicle"},
                    ],
                    "enemies": [
                        {"id": 200, "x": 3200.0, "y": 2200.0, "template": "Tank_ChinaCommandCenter", "hpPct": 100.0, "isStructure": True, "shroud": "clear", "isApCheck": False, "category": "cc"},
                        {"id": 201, "x": 760.0, "y": 610.0, "template": "Tank_ChinaTankBattleMaster", "hpPct": 85.0, "isStructure": False, "shroud": "clear", "isApCheck": False, "category": "vehicle"},
                    ],
                },
                {
                    "event": "scenario_end",
                    "frame": 900,
                    "passed": True,
                    "counters": {"checkKills": 1, "victory": False, "defeat": False},
                },
            ]
            (run_dir / "events.jsonl").write_text("\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")
            (run_dir / "bot_decisions.jsonl").write_text(
                json.dumps({"frame": 60, "phase": "DEFEND", "note": "defend_base", "why": "wave=2u cash=$13000", "actionType": "command"}) + "\n",
                encoding="utf-8",
            )
            (run_dir / "match_meta.json").write_text(
                json.dumps({
                    "general": "superweapon",
                    "generalLabel": "USA Superweapon General",
                    "faction": "usa",
                    "mapName": "GC_TankGeneral",
                    "kitId": "05_hold_combined",
                    "cashMode": "retail",
                    "configuredInitialCash": 13000,
                    "horizon": 900,
                    "botVersion": "v2",
                }),
                encoding="utf-8",
            )

            manifest = rmt.render_match(run_dir, out_dir, speed="15", fps=10, hold_end_sec=0.5)
            ff = rmt.find_ffmpeg()
            expected_codec = "h264" if ff is not None else "mp4v"
            self.assertEqual(manifest["h264Requested"], True)
            for key, (ew, eh) in (("map_timelapse", (1080, 1080)), ("decisions_hud", (840, 1080)), ("combined", (1920, 1080))):
                info = manifest["videos"][key]
                self.assertEqual(info["codec"], expected_codec)
                self.assertTrue(info["decodable"])
                self.assertGreater(info["fileBytes"], 0)
                self.assertEqual((info["width"], info["height"]), (ew, eh))
                self.assertGreater(info["frameCount"], 0)
                cap = cv2.VideoCapture(info["path"])
                try:
                    ok, frame = cap.read()
                    self.assertTrue(ok)
                    self.assertEqual(frame.shape[:2], (eh, ew))
                finally:
                    cap.release()
            for kf in ("keyframe_early.png", "keyframe_mid.png", "keyframe_late.png"):
                self.assertTrue((out_dir / kf).is_file())

            # Graceful fallback when ffmpeg is absent.
            out_fb = Path(tmp) / "out_fallback"
            with mock.patch.object(rmt, "find_ffmpeg", return_value=None):
                fb_manifest = rmt.render_match(run_dir, out_fb, speed="15", fps=10, hold_end_sec=0.5)
            self.assertIsNone(fb_manifest["ffmpegPath"])
            for key in ("map_timelapse", "decisions_hud", "combined"):
                self.assertEqual(fb_manifest["videos"][key]["codec"], "mp4v")
                self.assertTrue(fb_manifest["videos"][key]["decodable"])

            # Explicit --no-h264 skip.
            out_no = Path(tmp) / "out_no_h264"
            no_manifest = rmt.render_match(run_dir, out_no, speed="15", fps=10, hold_end_sec=0.5, h264=False)
            self.assertFalse(no_manifest["h264Requested"])
            for key in ("map_timelapse", "decisions_hud", "combined"):
                self.assertEqual(no_manifest["videos"][key]["codec"], "mp4v")
                self.assertTrue(no_manifest["videos"][key]["decodable"])


if __name__ == "__main__":
    unittest.main()
