"""Unit tests for v2.2 hardened ap_balance_sweep.py evidence, kits, floors, and JSON integrity."""

from __future__ import annotations

import hashlib
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import ap_balance_sweep as sweep  # noqa: E402
from worlds.generalszh import ap_logic_v2  # noqa: E402


class TestApBalanceSweepHardening(unittest.TestCase):
    def test_dynamic_calibrated_cash_floors(self) -> None:
        expected = {
            "tank": (6000, 7000),
            "air_force": (6500, 7500),
            "laser": (6000, 7000),
            "stealth": (6000, 7000),
            "toxin": (6000, 7000),
            "nuke": (6000, 7000),
            "superweapon": (6500, 7500),
            "boss": (7500, 8500),
        }
        self.assertEqual(set(ap_logic_v2.MAP_CASH_FLOORS.keys()), set(expected.keys()))
        for mk, (hold_f, win_f) in expected.items():
            self.assertEqual(ap_logic_v2.cash_floor(mk, "hold", "standard"), hold_f, f"{mk} hold floor")
            self.assertEqual(ap_logic_v2.cash_floor(mk, "win", "standard"), win_f, f"{mk} win floor")

    def test_ap_hold_exact_and_eco_kits(self) -> None:
        kits = {k["id"]: k for k in sweep._kit_defs(sweep.GENERAL_PROFILES["infantry"])}
        self.assertIn("06b_ap_hold_exact", kits)
        self.assertIn("06c_ap_hold_exact_eco", kits)
        self.assertTrue(kits["06b_ap_hold_exact"]["optInOnly"])
        self.assertTrue(kits["06c_ap_hold_exact_eco"]["optInOnly"])
        self.assertTrue(kits["06c_ap_hold_exact_eco"]["applyHoldEconomyCredit"])
        self.assertEqual(kits["06c_ap_hold_exact_eco"]["defaultSupplyYieldCopies"], 4)

        # Hold economy credit helper matches ap_logic_v2 constants dynamically.
        self.assertEqual(sweep._hold_economy_credit_for_kit("tank", supply_yield_copies=4, has_free_capture=True), 600)
        self.assertEqual(sweep._hold_economy_credit_for_kit("laser", supply_yield_copies=4, has_free_capture=True), 600)
        self.assertEqual(sweep._hold_economy_credit_for_kit("superweapon", supply_yield_copies=4, has_free_capture=True), 400)
        self.assertEqual(sweep._hold_economy_credit_for_kit("nuke", supply_yield_copies=4, has_free_capture=True), 1000)
        self.assertEqual(sweep._hold_economy_credit_for_kit("boss", supply_yield_copies=4, has_free_capture=True), 1000)
        self.assertEqual(sweep._hold_economy_credit_for_kit("air_force", supply_yield_copies=4, has_free_capture=True), 1000)
        self.assertEqual(sweep._hold_economy_credit_for_kit("toxin", supply_yield_copies=4, has_free_capture=True), 1000)

        # Superweapon/Boss Hold kits include SecondaryIncome prerequisites for all 3 factions.
        for gen_key, req_extra in (
            ("air_force", ("Shared_AltMoneyBuildings", "Shared_StrategyBuildings")),
            ("infantry", ("Shared_AltMoneyBuildings", "Shared_MiscInfantry")),
            ("toxin", ("Shared_AltMoneyBuildings", "Shared_StrategyBuildings")),
        ):
            for mk in ("superweapon", "boss"):
                groups = set(sweep._ap_hold_exact_groups(sweep.GENERAL_PROFILES[gen_key], mk))
                self.assertIn("Shared_RocketInfantry", groups)
                for r in req_extra:
                    self.assertIn(r, groups)

    def test_isolated_free_upgrade_receipts_and_anthrax_beta(self) -> None:
        veh_keys = {u[0]: (u[1], u[2]) for u in sweep.FREE_V3_UPGRADE_RECEIPTS["Upgrade_Vehicles"]}
        self.assertEqual(veh_keys["anthrax_beta"], (270100317, {8}))

        # Isolating tow_missiles emits ONLY tow_missiles (not battle_drones/capture_building/etc.).
        slot, inbound = sweep.build_bridge_payloads(
            gen_prof=sweep.GENERAL_PROFILES["air_force"],
            map_key="air_force",
            seed_id="iso-tow",
            nonce="iso-tow-nonce",
            unlocked_groups=["Shared_BaseDefenses", "Shared_WarFactoriesArmsDealers", "Upgrade_Vehicles"],
            initial_cash=6500,
            free_upgrade_keys=["tow_missiles"],
        )
        self.assertEqual(slot["version"], 3)
        self.assertEqual(inbound["upgradeMode"], "free-v3")
        upgs = [r for r in inbound["receivedItems"] if r["kind"] == "grant_upgrade"]
        self.assertEqual(upgs, [{"sequence": 4, "kind": "grant_upgrade", "groupId": "tow_missiles", "apItemId": 270100307}])

        # Isolating anthrax_beta on Stealth works cleanly.
        _, inbound_st = sweep.build_bridge_payloads(
            gen_prof=sweep.GENERAL_PROFILES["stealth"],
            map_key="tank",
            seed_id="iso-ab",
            nonce="iso-ab-nonce",
            unlocked_groups=["Shared_WarFactoriesArmsDealers"],
            initial_cash=6000,
            free_upgrade_keys=["anthrax_beta"],
        )
        upgs_st = [r for r in inbound_st["receivedItems"] if r["kind"] == "grant_upgrade"]
        self.assertEqual(upgs_st, [{"sequence": 2, "kind": "grant_upgrade", "groupId": "anthrax_beta", "apItemId": 270100317}])

        # Unknown upgrade key fails loudly.
        with self.assertRaises(ValueError):
            sweep.build_bridge_payloads(
                gen_prof=sweep.GENERAL_PROFILES["tank"],
                map_key="tank",
                seed_id="bad-upg",
                nonce="bad-upg-nonce",
                unlocked_groups=[],
                initial_cash=6000,
                free_upgrade_keys=["nonexistent_upgrade"],
            )

    def test_json_integrity_sha256_and_loud_single_retry(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tdp = pathlib.Path(td)
            good_jsonl = '{"event":"a","v":1}\n{"event":"b","v":2}\n'.encode("utf-8")
            bad_jsonl = b'{"event":"a","v":1}\n{"event":"b","bad":\x07}\n'
            p = tdp / "events.jsonl"
            p.write_bytes(good_jsonl)

            # Clean read -> retryCount == 0 + exact SHA-256.
            rows, meta = sweep._read_json_file_strict(p, is_jsonl=True, retry_delay_sec=0.0)
            self.assertTrue(meta["ok"])
            self.assertEqual(meta["retryCount"], 0)
            self.assertEqual(meta["lineCount"], 2)
            self.assertEqual(meta["sha256"], hashlib.sha256(good_jsonl).hexdigest())
            self.assertEqual(len(rows), 2)

            # Transient control-char bit flip on read 1 -> recovers on read 2 with retryCount == 1.
            with mock.patch.object(pathlib.Path, "read_bytes", side_effect=[bad_jsonl, good_jsonl]):
                rows_r, meta_r = sweep._read_json_file_strict(p, is_jsonl=True, retry_delay_sec=0.0)
            self.assertTrue(meta_r["ok"])
            self.assertEqual(meta_r["retryCount"], 1)
            self.assertEqual(meta_r["sha256"], hashlib.sha256(good_jsonl).hexdigest())
            self.assertEqual(len(rows_r), 2)

            # Persistent corruption -> fails loudly after exactly 1 retry.
            p.write_bytes(bad_jsonl)
            _, meta_f = sweep._read_json_file_strict(p, is_jsonl=True, retry_delay_sec=0.0)
            self.assertFalse(meta_f["ok"])
            self.assertEqual(meta_f["retryCount"], 1)
            self.assertIn("events.jsonl:2", meta_f["error"])

            # Duplicate keys rejected even when syntax is valid.
            dup_p = tdp / "summary.json"
            dup_p.write_text('{"a": 1, "a": 2}\n', encoding="utf-8")
            _, meta_d = sweep._read_json_file_strict(dup_p, is_jsonl=False, retry_delay_sec=0.0)
            self.assertFalse(meta_d["ok"])
            self.assertEqual(meta_d["retryCount"], 1)
            self.assertIn("Duplicate JSON key", meta_d["error"])

    def test_enriched_report_and_summary_columns(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            map_out = pathlib.Path(td) / "boss"
            run_dir = map_out / "06b_ap_hold_exact"
            run_dir.mkdir(parents=True)

            events_text = "\n".join([
                json.dumps({
                    "event": "telemetry",
                    "frame": 90,
                    "cash": 7500,
                    "commandCenterCount": 1,
                    "commandCenterHpPct": 100.0,
                    "productionBuildingCount": 1,
                    "supplyIncomeTotal": 0,
                    "moneySpentTotal": 0,
                    "enemyWavePressureNearBase": {"unitCount": 0, "totalCost": 0, "templates": {}},
                    "spawnedChecks": {"alive": 2, "total": 2, "units": []},
                }),
                json.dumps({
                    "event": "telemetry",
                    "frame": 1800,
                    "cash": 1200,
                    "commandCenterCount": 1,
                    "commandCenterHpPct": 88.5,
                    "productionBuildingCount": 2,
                    "supplyIncomeTotal": 9000,
                    "moneySpentTotal": 12000,
                    "enemyWavePressureNearBase": {
                        "unitCount": 9,
                        "totalCost": 8400,
                        "templates": {"Boss_TankPaladin": 5, "Boss_InfantryRanger": 4},
                    },
                    "spawnedChecks": {"alive": 2, "total": 2, "units": []},
                }),
                json.dumps({
                    "event": "action_executed",
                    "frame": 2000,
                    "actionType": "command",
                    "verb": "capture",
                    "ok": True,
                    "detail": "capture issued",
                }),
                json.dumps({
                    "event": "scenario_end",
                    "frame": 27000,
                    "mediumCampReach": {"total": 0, "reached": 0, "allReached": True, "clusters": []},
                }),
            ]) + "\n"
            ev_path = run_dir / "events.jsonl"
            ev_path.write_text(events_text, encoding="utf-8")
            ev_sha = hashlib.sha256(ev_path.read_bytes()).hexdigest()

            (run_dir / "summary.json").write_text(json.dumps({
                "passed": True,
                "finalFrame": 27000,
                "mapSpec": "GC_ChinaBoss",
                "mediumCampReach": {"total": 0, "reached": 0, "allReached": True, "clusters": []},
            }), encoding="utf-8")
            (run_dir / "runner-receipt.json").write_text(json.dumps({
                "passed": True,
                "exitCode": 0,
                "timedOut": False,
                "wallClockSeconds": 42.5,
                "observedTopLevelWindows": 0,
                "eventsSha256": ev_sha,
                "jsonRetryCount": 0,
            }), encoding="utf-8")
            (run_dir / "match_meta.json").write_text(json.dumps({
                "mapKey": "boss",
                "mapName": "GC_ChinaBoss",
                "cashMode": "ap-floor",
                "configuredInitialCash": 7500,
                "telemetryIntervalFrames": 90,
            }), encoding="utf-8")
            (run_dir / "controller-stats.json").write_text(json.dumps({
                "cashMode": "ap-floor",
                "configuredInitialCash": 7500,
                "initialCashObserved": 7500,
                "realizedApm": 14.2,
                "totalOrders": 213,
                "techCaptureOrders": 2,
                "repairOrders": 3,
                "garrisonOrders": 5,
                "superweaponOrPowerOrders": 1,
            }), encoding="utf-8")

            summary = sweep._write_map_report(
                sweep.GENERAL_PROFILES["air_force"],
                "boss",
                sweep.MAP_PROFILES["boss"],
                "normal",
                [],
                map_out,
            )
            r = summary["runs"][0]
            self.assertEqual(r["holdScore"], "N/A (0 med)")
            self.assertFalse(r["heldOnly"])
            self.assertFalse(r["win30m"])
            self.assertFalse(r["victory"])
            self.assertEqual(r["oilCaptures"], 2)
            self.assertEqual(r["oilCapturesExecuted"], 1)
            self.assertEqual(r["garrisons"], 5)
            self.assertEqual(r["repairs"], 3)
            self.assertEqual(r["powersFired"], 1)
            self.assertEqual(r["peakWaveCost"], 8400)
            self.assertEqual(r["minCash"], 1200)
            self.assertTrue(r["initialCashMatch"])
            self.assertEqual(r["jsonRetryCount"], 0)
            self.assertEqual(r["eventsSha256"], ev_sha)
            self.assertTrue(r["windowsZero"])

            report = (map_out / "REPORT.md").read_text(encoding="utf-8")
            for token in (
                "HOLD_REACH", "HELD_ONLY", "Win30m", "VICTORY", "AP kills (E/M/H)",
                "oilCaptures", "garrisons", "repairs", "powersFired", "peakWaveCost",
                "realizedApm", "minCash", "jsonRetryCount", "eventsSha256", "windows==0",
                "N/A (0 med)", "$8,400 (9u) [TankPaladin:5, InfantryRanger:4]",
                ev_sha[:12], "OK ($7,500)", "OK (0)", "--telemetry-interval 90",
            ):
                self.assertIn(token, report)

    def test_base_wipe_between_telemetry_ticks_not_held_horizon(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            run_dir = pathlib.Path(td) / "05_hold_combined"
            run_dir.mkdir(parents=True)
            ev_path = run_dir / "events.jsonl"
            ev_path.write_text("\n".join([
                json.dumps({
                    "event": "telemetry",
                    "frame": 14310,
                    "cash": 88,
                    "commandCenterCount": 1,
                    "commandCenterHpPct": 0.1,
                    "productionBuildingCount": 0,
                    "supplyIncomeTotal": 5588,
                    "moneySpentTotal": 9100,
                }),
                json.dumps({
                    "event": "scenario_end",
                    "frame": 14340,
                    "cash": 88,
                    "commandCenterCount": 0,
                    "commandCenterHpPct": 0.0,
                    "productionBuildingCount": 0,
                    "supplyIncomeTotal": 5588,
                    "moneySpentTotal": 9100,
                    "mediumCampReach": {"total": 1, "reached": 0, "allReached": False, "clusters": [{"clusterId": "c01", "x": 1380.6, "y": 791.4, "minDist": 521.8, "reached": False}]},
                }),
            ]) + "\n", encoding="utf-8")
            (run_dir / "summary.json").write_text(json.dumps({
                "passed": True,
                "finalFrame": 14340,
                "mapSpec": "GC_TankGeneral",
            }), encoding="utf-8")
            (run_dir / "runner-receipt.json").write_text(json.dumps({
                "passed": True,
                "exitCode": 0,
                "timedOut": False,
                "observedTopLevelWindows": 0,
                "jsonRetryCount": 0,
            }), encoding="utf-8")
            row = sweep._analyze_run_dir(run_dir, "desc", map_key="tank")
            self.assertIsNotNone(row)
            self.assertEqual(row["outcome"], "BASE_WIPED (7.97m)")
            self.assertFalse(row["heldOnly"])
            self.assertFalse(row["holdReach"])


if __name__ == "__main__":
    unittest.main()
