"""Unit tests for v2.2 hardened ap_balance_sweep.py evidence, kits, floors, and JSON integrity."""

from __future__ import annotations

import hashlib
import json
import math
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

        # Hold/Win economy credit helper matches ap_logic_v2 constants dynamically.
        self.assertEqual(sweep._hold_economy_credit_for_kit("tank", supply_yield_copies=4, has_free_capture=True), 600)
        self.assertEqual(sweep._hold_economy_credit_for_kit("laser", supply_yield_copies=4, has_free_capture=True), 600)
        self.assertEqual(sweep._hold_economy_credit_for_kit("superweapon", supply_yield_copies=4, has_free_capture=True), 0)
        self.assertEqual(sweep._hold_economy_credit_for_kit("superweapon", supply_yield_copies=4, has_free_capture=True, supply_reserve_copies=2, stage="win"), 500)
        self.assertEqual(sweep._hold_economy_credit_for_kit("nuke", supply_yield_copies=4, has_free_capture=True), 1000)
        self.assertEqual(sweep._hold_economy_credit_for_kit("boss", supply_yield_copies=4, has_free_capture=True), 1000)
        self.assertEqual(sweep._hold_economy_credit_for_kit("air_force", supply_yield_copies=4, has_free_capture=True), 1000)
        self.assertEqual(sweep._hold_economy_credit_for_kit("toxin", supply_yield_copies=4, has_free_capture=True), 1000)
        self.assertEqual(sweep._hold_economy_credit_for_kit("tank", has_supply_lines=True, faction="usa"), 300)
        self.assertEqual(sweep._hold_economy_credit_for_kit("tank", has_worker_shoes=True, faction="gla"), 150)
        self.assertEqual(sweep._hold_economy_credit_for_kit("tank", supply_yield_copies=4, has_free_capture=True, stage="opening"), 0)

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

    def test_single_dock_save_reserve_never_starves_under_attack(self) -> None:
        from ap_bot.config import merge_general_config
        from ap_bot.economy import EconomyManager

        g = merge_general_config(sweep.GENERAL_PROFILES["stealth"])
        m = sweep.MAP_PROFILES["laser"]  # single-dock map (secondaryDock > 1550u from pStart)
        groups = {
            "Shared_BaseDefenses",
            "Shared_WarFactoriesArmsDealers",
            "Shared_StrategyBuildings",
            "Shared_AltMoneyBuildings",
        }
        eco = EconomyManager(g, m, groups, "win_full", "free-v3")

        def make_ctx(*, wave_u: int, cc_hp_pct: float, mobile_cnt: int, strat_done: bool = False) -> dict:
            structs = {
                g["supply"]: 1,
                g["rax"]: 1,
                g["factory"]: 1,
                g["defAA"]: 2,
                g["defSec"]: 1,
            }
            if strat_done:
                structs[g["strategy"]] = 1
            return {
                "frame": 6500,
                "cash": 1800,
                "initial_cash": 13000,
                "supply_income": 12000,
                "cc_cnt": 1,
                "cc_hp_pct": cc_hp_pct,
                "builder_cnt": 3,
                "idle_builders": 2,
                "harvester_cnt": 3,
                "army_cnt": mobile_cnt,
                "veh_combat_cnt": mobile_cnt,
                "mobile_combat_cnt": mobile_cnt,
                "ground_siege_cnt": 0,
                "all_structs": dict(structs),
                "done_structs": dict(structs),
                "army_tmpls": {},
                "has_core_defenses": True,
                "wave_u": wave_u,
                "base_anchor": m["pStart"],
                "emergency_reserve": 0,
                "save_reserve": 0,
                "note": lambda _msg: None,
            }

        # Active wave -> save_reserve MUST be 0 (for both Strategy and AltMoney).
        for sd in (False, True):
            ctx_wave = make_ctx(wave_u=4, cc_hp_pct=100.0, mobile_cnt=10, strat_done=sd)
            eco.maybe_core_infra(ctx_wave)
            self.assertEqual(ctx_wave["save_reserve"], 0)

        # Damaged CC (< 90%) -> save_reserve MUST be 0 even with wave_u == 0.
        ctx_dmg = make_ctx(wave_u=0, cc_hp_pct=85.0, mobile_cnt=10, strat_done=False)
        eco.maybe_core_infra(ctx_dmg)
        self.assertEqual(ctx_dmg["save_reserve"], 0)

        # Thin mobile force (< 6) -> save_reserve MUST be 0 even at frame >= 6000.
        ctx_thin = make_ctx(wave_u=0, cc_hp_pct=100.0, mobile_cnt=4, strat_done=True)
        eco.maybe_core_infra(ctx_thin)
        self.assertEqual(ctx_thin["save_reserve"], 0)

        # Safe base (wave_u == 0, cc_hp >= 90%, mobile_cnt >= 6) -> saves for Strategy / AltMoney.
        ctx_safe = make_ctx(wave_u=0, cc_hp_pct=95.0, mobile_cnt=8, strat_done=False)
        eco.maybe_core_infra(ctx_safe)
        self.assertEqual(ctx_safe["save_reserve"], g["strategyCost"])
        ctx_safe_alt = make_ctx(wave_u=0, cc_hp_pct=95.0, mobile_cnt=8, strat_done=True)
        eco.maybe_core_infra(ctx_safe_alt)
        self.assertEqual(ctx_safe_alt["save_reserve"], g["altMoneyCost"])

    def test_earned_science_purchasing_and_08_09_promotions_catalog(self) -> None:
        from ap_bot.air_powers import AirAndPowersManager
        from ap_bot.config import BOT_EXTRA_GENERAL_DATA, merge_general_config
        from worlds.generalszh.optional_promotion_catalog import CATALOG

        all_catalog_sciences = {
            s for fam in CATALOG.get("families", []) for s in fam.get("sciences", [])
        }
        for gk, gprof in sweep.GENERAL_PROFILES.items():
            promos = gprof.get("promotions", [])
            self.assertGreaterEqual(len(promos), 5, f"{gk} should have populated 08/09 promotions")
            for pkey in promos:
                self.assertIn(pkey, sweep.PROMO_ITEM_IDS, f"unknown promo key {pkey}")
                self.assertIn(pkey, sweep.PROMO_ITEM_NAMES, f"missing itemName for {pkey}")
            earned_scis = BOT_EXTRA_GENERAL_DATA[gk].get("earnedSciences", [])
            self.assertGreaterEqual(len(earned_scis), 7, f"{gk} missing earnedSciences")
            for min_rank, sci_name in earned_scis:
                self.assertIn(min_rank, (1, 3, 5))
                self.assertIn(sci_name, all_catalog_sciences, f"unknown earned science {sci_name}")

        # Verify AirAndPowersManager respects promotion_mode, rank_level, and softFailIfUnavailable.
        g = merge_general_config(sweep.GENERAL_PROFILES["tank"])
        m = sweep.MAP_PROFILES["laser"]
        ap_earned = AirAndPowersManager(g, m, "laser", set(), "hold_combined", promotion_mode="earned")
        ap_shuf = AirAndPowersManager(g, m, "laser", set(), "win_full", promotion_mode="shuffled_optional")
        notes: list[str] = []
        ctx = {"frame": 120, "science_points": 1, "rank_level": 1, "note": notes.append}
        self.assertIsNone(ap_shuf.maybe_purchase_science(ctx))
        act1 = ap_earned.maybe_purchase_science(ctx)
        self.assertIsNotNone(act1)
        self.assertEqual(act1["type"], "upgrade")
        self.assertEqual(act1["science"], "SCIENCE_BattlemasterTraining")
        self.assertTrue(act1["softFailIfUnavailable"])

        # Spend all Rank 1 sciences; must NOT attempt Rank 3 science while rank_level == 1.
        for fstep in (400, 700):
            ctx["frame"] = fstep
            self.assertIsNotNone(ap_earned.maybe_purchase_science(ctx))
        ctx["frame"] = 1000
        self.assertIsNone(ap_earned.maybe_purchase_science(ctx))
        # Once rank_level reaches 3, purchases Rank 3 science cleanly.
        ctx["rank_level"] = 3
        ctx["frame"] = 1300
        act3 = ap_earned.maybe_purchase_science(ctx)
        self.assertIsNotNone(act3)
        self.assertEqual(act3["science"], "SCIENCE_ArtilleryBarrage1")

    def test_ap_hold_mobile_exact_satisfies_logic_v2_without_base_defenses(self) -> None:
        kits = {k["id"]: k for k in sweep._kit_defs(sweep.GENERAL_PROFILES["stealth"])}
        self.assertIn("04b_ap_hold_mobile_exact", kits)
        self.assertTrue(kits["04b_ap_hold_mobile_exact"]["dynamicMobileHoldGroups"])
        self.assertTrue(kits["04b_ap_hold_mobile_exact"]["optInOnly"])

        for gk, gprof in sweep.GENERAL_PROFILES.items():
            for mk in sweep.ALL_MAP_KEYS:
                groups, fallback = sweep._ap_hold_mobile_exact_groups(gprof, mk)
                if gprof["faction"] == "china" and mk in ("superweapon", "boss"):
                    self.assertIn("Shared_BaseDefenses", groups)
                    self.assertIsNotNone(fallback)
                else:
                    self.assertNotIn("Shared_BaseDefenses", groups, f"{gk} vs {mk} unexpectedly used BaseDefenses")
                    self.assertIsNone(fallback)
                extra_upgs = ["scout_drones"] if gprof["faction"] == "usa" else []
                _, inbound = sweep.build_bridge_payloads(
                    gen_prof=gprof,
                    map_key=mk,
                    seed_id=f"mob-{gk}-{mk}",
                    nonce=f"mob-{gk}-{mk}",
                    unlocked_groups=groups,
                    initial_cash=ap_logic_v2.cash_floor(mk, "hold", "standard"),
                    extra_free_upgrade_keys=extra_upgs,
                    force_v3_free_upgrades=True,
                )
                granted = [r["groupId"] for r in inbound["receivedItems"] if r["kind"] == "grant_upgrade"]
                ev = sweep._evaluate_run_logic_v2(
                    general_key=gk,
                    map_key=mk,
                    mode="mobile_only",
                    groups=groups,
                    granted_upgrade_keys=granted,
                    grant_promotions=[],
                    promotion_mode="earned",
                    cash_mode="ap-floor",
                    configured_initial_cash=ap_logic_v2.cash_floor(mk, "hold", "standard"),
                    supply_yield_copies=0,
                    supply_reserve_copies=0,
                    outcome="HELD_HORIZON",
                    is_victory=False,
                )
                if ev["logicLegal"]:
                    turret_exempt = (mk == "nuke") or (mk == "air_force" and gprof["faction"] == "china") or (gprof["faction"] == "china" and mk in ("superweapon", "boss"))
                    if turret_exempt:
                        self.assertTrue(ev["logicExpectedHold"], f"{gk} vs {mk} mobile Hold failed: {ev['logicMissing']}")
                        self.assertEqual(ev["logicVerdictClass"], "TRUE_POSITIVE")
                    else:
                        self.assertFalse(ev["logicExpectedHold"], f"{gk} vs {mk} should require BaseDefenses")
                        self.assertIn("BaseDefenses", ev["logicMissing"]["hold"])
                        self.assertEqual(ev["logicVerdictClass"], "LOGIC_FALSE_NEGATIVE")
                else:
                    self.assertEqual(ev["logicVerdictClass"], "N/A (mirror)")

    def test_logic_v2_confusion_matrix_verdicts(self) -> None:
        # 1. Legal Hold expected=True (with BaseDefenses), actual wiped -> LOGIC_FALSE_POSITIVE (softlock signal!)
        gprof = sweep.GENERAL_PROFILES["stealth"]
        groups = sweep._ap_hold_exact_groups(gprof, "laser")
        fp = sweep._evaluate_run_logic_v2(
            general_key="stealth",
            map_key="laser",
            mode="hold_tech",
            groups=groups,
            granted_upgrade_keys=["capture_building", "ap_bullets", "ap_rockets"],
            grant_promotions=[],
            promotion_mode="earned",
            cash_mode="ap-floor",
            configured_initial_cash=6000,
            supply_yield_copies=0,
            supply_reserve_copies=0,
            outcome="BASE_WIPED (7.90m)",
            is_victory=False,
        )
        self.assertTrue(fp["logicExpectedHold"])
        self.assertEqual(fp["logicVerdictClass"], "LOGIC_FALSE_POSITIVE")

        # 2. Baseline kit expected=False, actual wiped -> TRUE_NEGATIVE
        tn = sweep._evaluate_run_logic_v2(
            general_key="stealth",
            map_key="laser",
            mode="baseline",
            groups=[],
            granted_upgrade_keys=[],
            grant_promotions=[],
            promotion_mode="earned",
            cash_mode="ap-floor",
            configured_initial_cash=6000,
            supply_yield_copies=0,
            supply_reserve_copies=0,
            outcome="BASE_WIPED (5.10m)",
            is_victory=False,
        )
        self.assertTrue(tn["logicExpectedOpening"])
        self.assertFalse(tn["logicExpectedHold"])
        self.assertEqual(tn["logicVerdictClass"], "TRUE_NEGATIVE")

        # 3. Baseline kit expected=False, actual held -> LOGIC_FALSE_NEGATIVE
        fn = sweep._evaluate_run_logic_v2(
            general_key="stealth",
            map_key="laser",
            mode="baseline",
            groups=[],
            granted_upgrade_keys=[],
            grant_promotions=[],
            promotion_mode="earned",
            cash_mode="ap-floor",
            configured_initial_cash=6000,
            supply_yield_copies=0,
            supply_reserve_copies=0,
            outcome="HELD_HORIZON",
            is_victory=False,
        )
        self.assertEqual(fn["logicVerdictClass"], "LOGIC_FALSE_NEGATIVE")

        # 4. Economy credit applied cleanly on nuke (4x supply_yield + Capture Building = +$1,000)
        eco_tp = sweep._evaluate_run_logic_v2(
            general_key="stealth",
            map_key="nuke",
            mode="hold_tech",
            groups=sweep._ap_hold_exact_groups(gprof, "nuke"),
            granted_upgrade_keys=["capture_building"],
            grant_promotions=[],
            promotion_mode="earned",
            cash_mode="ap-floor",
            configured_initial_cash=5000,
            supply_yield_copies=4,
            supply_reserve_copies=0,
            outcome="HELD_HORIZON",
            is_victory=False,
        )
        self.assertEqual(eco_tp["logicHoldEconomyCredit"], 1000)
        self.assertTrue(eco_tp["logicExpectedHold"])
        self.assertEqual(eco_tp["logicVerdictClass"], "TRUE_POSITIVE")

    def test_retail_logic_model_matches_foundry_slot_validation(self) -> None:
        # Verify promotion_mode -> logicModel mapping in retail mode (initial_cash=None)
        # matches FoundrySlotValidation.h:83-85 / APFreeUpgradePolicy.h:70-75.
        af_prof = sweep.GENERAL_PROFILES["air_force"]
        for promo_mode, expected_model in (
            ("shuffled_optional", "generalszh-foundry-optional-promotions-v1"),
            ("shuffled", "generalszh-foundry-free-upgrades-promotions-v3"),
            ("earned", "generalszh-foundry-free-upgrades-v3"),
        ):
            slot, _ = sweep.build_bridge_payloads(
                gen_prof=af_prof,
                map_key="air_force",
                seed_id=f"retail-{promo_mode}",
                nonce=f"retail-{promo_mode}",
                unlocked_groups=["Shared_WarFactoriesArmsDealers"],
                promotion_mode=promo_mode,
                initial_cash=None,
                force_v3_free_upgrades=True,
            )
            self.assertEqual(slot["version"], 3)
            self.assertEqual(slot["logicModel"], expected_model)
            self.assertEqual(slot["promotionPolicy"]["mode"], promo_mode)

        # Verify 04b_ap_hold_mobile_exact, 06b_ap_hold_exact, and 06c_ap_hold_exact_eco
        # in retail mode (initial_cash=None) across standard maps and superweapon.
        for gk in ("air_force", "tank", "toxin"):
            gprof = sweep.GENERAL_PROFILES[gk]
            kits = {k["id"]: k for k in sweep._kit_defs(gprof)}
            for mk in ("air_force", "superweapon"):
                # 04b_ap_hold_mobile_exact
                k04b = kits["04b_ap_hold_mobile_exact"]
                groups_04b, _ = sweep._ap_hold_mobile_exact_groups(gprof, mk)
                slot_04b, _ = sweep.build_bridge_payloads(
                    gen_prof=gprof,
                    map_key=mk,
                    seed_id=f"r04b-{gk}-{mk}",
                    nonce=f"r04b-{gk}-{mk}",
                    unlocked_groups=groups_04b,
                    promotion_mode=k04b.get("promotionMode", "earned"),
                    initial_cash=None,
                    extra_free_upgrade_keys=k04b.get("extraFreeUpgradeKeys"),
                    force_v3_free_upgrades=bool(k04b.get("forceV3FreeUpgrades", False)),
                )
                self.assertEqual(slot_04b["version"], 3)
                self.assertEqual(slot_04b["logicModel"], "generalszh-foundry-free-upgrades-v3")

                # 06b_ap_hold_exact
                k06b = kits["06b_ap_hold_exact"]
                slot_06b, _ = sweep.build_bridge_payloads(
                    gen_prof=gprof,
                    map_key=mk,
                    seed_id=f"r06b-{gk}-{mk}",
                    nonce=f"r06b-{gk}-{mk}",
                    unlocked_groups=sweep._ap_hold_exact_groups(gprof, mk),
                    promotion_mode=k06b.get("promotionMode", "earned"),
                    initial_cash=None,
                    force_v3_free_upgrades=bool(k06b.get("forceV3FreeUpgrades", False)),
                )
                self.assertEqual(slot_06b["version"], 3)
                self.assertEqual(slot_06b["logicModel"], "generalszh-foundry-free-upgrades-v3")

                # 06c_ap_hold_exact_eco (superweapon disables supply_yield -> free-upgrades-v3;
                # other maps grant 4x supply_yield -> supply-economy-v2)
                k06c = kits["06c_ap_hold_exact_eco"]
                eff_sy = 0 if mk == "superweapon" else int(k06c.get("defaultSupplyYieldCopies", 4))
                slot_06c, _ = sweep.build_bridge_payloads(
                    gen_prof=gprof,
                    map_key=mk,
                    seed_id=f"r06c-{gk}-{mk}",
                    nonce=f"r06c-{gk}-{mk}",
                    unlocked_groups=sweep._ap_hold_exact_groups(gprof, mk),
                    promotion_mode=k06c.get("promotionMode", "earned"),
                    initial_cash=None,
                    supply_yield_copies=eff_sy,
                    force_v3_free_upgrades=bool(k06c.get("forceV3FreeUpgrades", False)),
                )
                self.assertEqual(slot_06c["version"], 3)
                expected_06c = (
                    "generalszh-foundry-free-upgrades-v3"
                    if mk == "superweapon"
                    else "generalszh-foundry-supply-economy-v2"
                )
                self.assertEqual(slot_06c["logicModel"], expected_06c)

    def test_f5_01_sweep_hardened_macro_bot_fixes(self) -> None:
        # 1) Air Force Combat Chinook requires War Factory before Supply Center queues Chinook #2:
        #    Must place AirF_AmericaWarFactory instead of phantom-draining $1,200 on doomed Chinook #2.
        af_prof = sweep.GENERAL_PROFILES["air_force"]
        tank_map = sweep.MAP_PROFILES["tank"]
        af_kit = {
            "id": "06c_ap_hold_exact_eco",
            "mode": "hold_tech",
            "horizon": 27000,
            "groups": sweep._ap_hold_exact_groups(af_prof, "tank"),
        }
        af_ctrl = sweep.SweepHardenedMacroBotV2Controller(af_prof, tank_map, "tank", af_kit, upgrade_mode="free-v3")
        notes: list[str] = []
        ctx_af = {
            "frame": 1600,
            "cash": 2300,
            "initial_cash": 5400,
            "builder_cnt": 2,
            "idle_builders": 1,
            "cc_cnt": 1,
            "cc_hp_pct": 100.0,
            "base_anchor": tuple(tank_map["pStart"]),
            "all_structs": {
                af_ctrl.g["power"]: 2,
                af_ctrl.g["supply"]: 1,
                af_ctrl.g["rax"]: 1,
            },
            "done_structs": {
                af_ctrl.g["power"]: 2,
                af_ctrl.g["supply"]: 1,
                af_ctrl.g["rax"]: 1,
            },
            "harvester_cnt": 1,
            "supply_income": 1200,
            "wave_u": 0,
            "has_core_defenses": False,
            "army_cnt": 4,
            "mobile_combat_cnt": 4,
            "garrisoned_inf_cnt": 0,
            "ground_siege_cnt": 0,
            "army_tmpls": {},
            "status": {"hasSufficientPower": True, "powerProduction": 10, "powerConsumption": 4},
            "note": notes.append,
        }
        act_before_wf = af_ctrl.economy.maybe_core_infra(ctx_af)
        self.assertIsNotNone(act_before_wf)
        assert act_before_wf is not None
        self.assertEqual(act_before_wf["template"], af_ctrl.g["factory"])
        self.assertNotEqual(act_before_wf["template"], "AirF_AmericaVehicleChinook")

        # Once AirF_AmericaWarFactory is done, Chinook #2 queues cleanly.
        ctx_af["cash"] = 2300
        ctx_af["idle_builders"] = 1
        ctx_af["frame"] = 2600
        ctx_af["all_structs"][af_ctrl.g["factory"]] = 1
        ctx_af["done_structs"][af_ctrl.g["factory"]] = 1
        act_after_wf = af_ctrl.economy.maybe_core_infra(ctx_af)
        self.assertIsNotNone(act_after_wf)
        assert act_after_wf is not None
        self.assertEqual(act_after_wf["template"], "AirF_AmericaVehicleChinook")

        # 2) Duplicate supply_main guard: while Dozer #1 is driving to primaryDock (300f after placement),
        #    idle Dozer #2 must NOT place a second $2,000 supply_main!
        laser_map = sweep.MAP_PROFILES["laser"]
        af_laser_ctrl = sweep.SweepHardenedMacroBotV2Controller(af_prof, laser_map, "laser", af_kit, upgrade_mode="free-v3")
        ctx_sup = {
            "frame": 765,
            "cash": 4500,
            "initial_cash": 6000,
            "builder_cnt": 1,
            "idle_builders": 1,
            "cc_cnt": 1,
            "cc_hp_pct": 100.0,
            "base_anchor": tuple(laser_map["pStart"]),
            "all_structs": {af_laser_ctrl.g["power"]: 1},
            "done_structs": {af_laser_ctrl.g["power"]: 1},
            "harvester_cnt": 1,
            "supply_income": 0,
            "wave_u": 0,
            "has_core_defenses": False,
            "army_cnt": 0,
            "mobile_combat_cnt": 0,
            "garrisoned_inf_cnt": 0,
            "ground_siege_cnt": 0,
            "army_tmpls": {},
            "status": {"hasSufficientPower": True, "powerProduction": 5, "powerConsumption": 0},
            "note": lambda _: None,
        }
        act_sup1 = af_laser_ctrl.economy.maybe_core_infra(ctx_sup)
        self.assertIsNotNone(act_sup1)
        assert act_sup1 is not None
        self.assertEqual(act_sup1.get("tag"), "supply_main")
        # 300 frames later, supply_cnt is still 0 because Dozer is en route: must place rax_1, NOT duplicate supply_main!
        ctx_sup["frame"] = 1065
        ctx_sup["idle_builders"] = 1
        act_sup2 = af_laser_ctrl.economy.maybe_core_infra(ctx_sup)
        self.assertIsNotNone(act_sup2)
        assert act_sup2 is not None
        self.assertEqual(act_sup2.get("tag"), "rax_1")

        # 3) Opening bank reserve & ArmyManager surplus-cash guard while supply_main is under construction:
        #    GLA Toxin on $6,000 opening bank must protect $2,000 ArmsDealer reserve and NOT boost rocket_tgt to 12.
        tox_prof = sweep.GENERAL_PROFILES["toxin"]
        tox_kit = {
            "id": "06b_ap_hold_exact",
            "mode": "hold_tech",
            "horizon": 27000,
            "groups": sweep._ap_hold_exact_groups(tox_prof, "laser"),
        }
        tox_ctrl = sweep.SweepHardenedMacroBotV2Controller(tox_prof, laser_map, "laser", tox_kit, upgrade_mode="free-v3")
        ctx_tox = {
            "frame": 1100,
            "cash": 3400,
            "initial_cash": 6000,
            "builder_cnt": 2,
            "idle_builders": 0,
            "cc_cnt": 1,
            "cc_hp_pct": 100.0,
            "base_anchor": tuple(laser_map["pStart"]),
            "all_structs": {tox_ctrl.g["rax"]: 1, tox_ctrl.g["supply"]: 1},
            "done_structs": {tox_ctrl.g["rax"]: 1},  # supply_main still under construction!
            "harvester_cnt": 0,
            "supply_income": 0,
            "wave_u": 0,
            "has_core_defenses": False,
            "army_cnt": 7,
            "mobile_combat_cnt": 7,
            "garrisoned_inf_cnt": 0,
            "ground_siege_cnt": 0,
            "army_tmpls": {tox_ctrl.g["rocket"]: 7, tox_ctrl.g["rifle"]: 4},
            "status": {},
            "note": lambda _: None,
        }
        tox_ctrl.economy.maybe_core_infra(ctx_tox)
        self.assertEqual(ctx_tox["emergency_reserve"], tox_ctrl.g["factoryCost"])
        # Already at opening target (7 rocket + 4 rifle); surplus-cash boost to 12 MUST be suppressed until infra is online!
        self.assertIsNone(tox_ctrl.army.maybe_produce_ground(ctx_tox))

        # 4) Safe mid_map_patrol: must NOT march a 6-unit defensive force away from home; only sends 2 scouts at >=12 mobile units.
        ctx_patrol = {
            "frame": 12000,
            "wave_u": 0,
            "has_core_defenses": True,
            "mobile_combat_cnt": 6,
            "mobile_combat_cost": 4800,
            "base_anchor": tuple(tank_map["pStart"]),
            "note": lambda _: None,
        }
        self.assertIsNone(af_ctrl.tactics.maybe_mid_map_patrol(ctx_patrol))
        ctx_patrol["mobile_combat_cnt"] = 12
        patrol_act = af_ctrl.tactics.maybe_mid_map_patrol(ctx_patrol)
        self.assertIsNotNone(patrol_act)
        assert patrol_act is not None
        self.assertEqual(patrol_act["maxCount"], 2)
        self.assertTrue(patrol_act["idleOnly"])
        dist_from_base = math.hypot(
            patrol_act["pos"]["x"] - tank_map["pStart"][0],
            patrol_act["pos"]["y"] - tank_map["pStart"][1],
        )
        self.assertLessEqual(dist_from_base, 555.0)

        # 5) DefenseManager respects emergency_reserve (never steals $2,000 supply_main reserve) and builds USA FireBase first.
        ctx_def = {
            "frame": 1600,
            "cash": 2600,
            "emergency_reserve": 2000,
            "save_reserve": 0,
            "idle_builders": 1,
            "cc_cnt": 1,
            "base_anchor": tuple(laser_map["pStart"]),
            "all_structs": {af_laser_ctrl.g["power"]: 1, af_laser_ctrl.g["rax"]: 1},
            "done_structs": {af_laser_ctrl.g["power"]: 1, af_laser_ctrl.g["rax"]: 1},
            "note": lambda _: None,
        }
        self.assertIsNone(af_laser_ctrl.defense.maybe_build_defense(ctx_def))
        ctx_def["emergency_reserve"] = 0
        def_first = af_laser_ctrl.defense.maybe_build_defense(ctx_def)
        self.assertIsNotNone(def_first)
        assert def_first is not None
        self.assertEqual(def_first["template"], af_laser_ctrl.g["defSec"])  # FireBase (0 Power!) before Patriot

        # 6) Free Capture Building + nearby Oil Derrick triggers at least 1 capture rifle even when rocket_tgt is unfilled.
        ctx_cap_rifle = {
            "frame": 3900,
            "cash": 900,
            "emergency_reserve": 0,
            "save_reserve": 0,
            "wave_u": 1,
            "base_anchor": tuple(tank_map["pStart"]),
            "all_structs": {
                af_ctrl.g["power"]: 2,
                af_ctrl.g["supply"]: 1,
                af_ctrl.g["rax"]: 1,
                af_ctrl.g["factory"]: 1,
            },
            "done_structs": {
                af_ctrl.g["power"]: 2,
                af_ctrl.g["supply"]: 1,
                af_ctrl.g["rax"]: 1,
                af_ctrl.g["factory"]: 1,
            },
            "army_tmpls": {af_ctrl.g["rocket"]: 2, af_ctrl.g["rifle"]: 0},
            "garrisoned_inf_cnt": 2,
            "tech_buildings": [
                {"objectId": 77, "template": "TechOilDerrick", "owner": "neutral", "x": 600.0, "y": 500.0}
            ],
            "status": {"hasCaptureUpgrade": True},
            "note": lambda _: None,
        }
        rifle_act = af_ctrl.army.maybe_produce_ground(ctx_cap_rifle)
        self.assertIsNotNone(rifle_act)
        assert rifle_act is not None
        self.assertEqual(rifle_act["template"], af_ctrl.g["rifle"])

        # 7) GLA dedicated non-ferrying builder: when all 7 workers are ferrying supplies (idle=0, harv=7), trains worker #8.
        ctx_gla_idle = {
            "frame": 16500,
            "cash": 1200,
            "initial_cash": 6000,
            "builder_cnt": 7,
            "idle_builders": 0,
            "cc_cnt": 1,
            "cc_hp_pct": 95.0,
            "base_anchor": tuple(tank_map["pStart"]),
            "all_structs": {tox_ctrl.g["rax"]: 1, tox_ctrl.g["supply"]: 2, tox_ctrl.g["factory"]: 1},
            "done_structs": {tox_ctrl.g["rax"]: 1, tox_ctrl.g["supply"]: 2, tox_ctrl.g["factory"]: 1},
            "harvester_cnt": 7,
            "supply_income": 18000,
            "wave_u": 2,
            "has_core_defenses": True,
            "army_cnt": 8,
            "mobile_combat_cnt": 5,
            "garrisoned_inf_cnt": 3,
            "ground_siege_cnt": 0,
            "army_tmpls": {},
            "status": {},
            "note": lambda _: None,
        }
        gla_w8 = tox_ctrl.economy.maybe_core_infra(ctx_gla_idle)
        self.assertIsNotNone(gla_w8)
        assert gla_w8 is not None
        self.assertEqual(gla_w8["template"], tox_ctrl.g["builder"])

        # 8) GLA on GC_LaserGeneral places supply_main FIRST at sheltered west dock pos (394.0, 509.0)
        #    and rax_1 at tucked west flank (-20, 200) matching USA/China so rax_1 never blocks worker pathing.
        tox_laser_ctrl = sweep.SweepHardenedMacroBotV2Controller(tox_prof, laser_map, "laser", tox_kit, upgrade_mode="free-v3")
        tox_laser_ctrl.economy.did_initial_dozer_order = True
        ctx_gla_sup = {
            "frame": 90,
            "cash": 5800,
            "initial_cash": 6000,
            "builder_cnt": 2,
            "idle_builders": 1,
            "cc_cnt": 1,
            "cc_hp_pct": 100.0,
            "base_anchor": tuple(laser_map["pStart"]),
            "all_structs": {},
            "done_structs": {},
            "harvester_cnt": 0,
            "supply_income": 0,
            "wave_u": 0,
            "has_core_defenses": False,
            "army_cnt": 0,
            "mobile_combat_cnt": 0,
            "garrisoned_inf_cnt": 0,
            "ground_siege_cnt": 0,
            "army_tmpls": {},
            "status": {"homeSupplyBoxesRemaining": 400},
            "note": lambda _: None,
        }
        gla_sup_act = tox_laser_ctrl.economy.maybe_core_infra(ctx_gla_sup)
        self.assertIsNotNone(gla_sup_act)
        assert gla_sup_act is not None
        self.assertEqual(gla_sup_act.get("tag"), "supply_main")
        self.assertEqual(gla_sup_act["pos"], {"x": 394.0, "y": 509.0})

        ctx_gla_rax = dict(ctx_gla_sup)
        ctx_gla_rax.update({
            "frame": 390,
            "cash": 4300,
            "idle_builders": 1,
            "all_structs": {tox_laser_ctrl.g["supply"]: 1},
        })
        gla_rax_act = tox_laser_ctrl.economy.maybe_core_infra(ctx_gla_rax)
        self.assertIsNotNone(gla_rax_act)
        assert gla_rax_act is not None
        self.assertEqual(gla_rax_act.get("tag"), "rax_1")
        self.assertEqual(gla_rax_act["pos"], sweep._bot_cc_offset(laser_map, -20, 200))

        # Mid-game SupplyStash loss with boxes remaining borrows a busy worker (requireIdleBuilder=False),
        # whereas 0 boxes remaining after ArmsDealer is up does NOT lock emergency_reserve = $1,500
        # (only keeps the $200 GLA worker lifeline reserve).
        ctx_gla_rebuild = dict(ctx_gla_sup)
        ctx_gla_rebuild.update({
            "frame": 11000,
            "cash": 1800,
            "builder_cnt": 4,
            "idle_builders": 0,
            "all_structs": {tox_laser_ctrl.g["rax"]: 1, tox_laser_ctrl.g["factory"]: 1},
            "done_structs": {tox_laser_ctrl.g["rax"]: 1, tox_laser_ctrl.g["factory"]: 1},
            "status": {"homeSupplyBoxesRemaining": 250},
        })
        gla_reb_act = tox_laser_ctrl.economy.maybe_core_infra(ctx_gla_rebuild)
        self.assertIsNotNone(gla_reb_act)
        assert gla_reb_act is not None
        self.assertEqual(gla_reb_act.get("tag"), "supply_main")
        self.assertFalse(gla_reb_act["requireIdleBuilder"])

        ctx_gla_dry = dict(ctx_gla_rebuild)
        ctx_gla_dry["frame"] = 20000
        ctx_gla_dry["idle_builders"] = 2
        ctx_gla_dry["status"] = {"homeSupplyBoxesRemaining": 0}
        self.assertIsNone(tox_laser_ctrl.economy.maybe_core_infra(ctx_gla_dry))
        self.assertEqual(ctx_gla_dry["emergency_reserve"], tox_laser_ctrl.g["builderCost"])

        # 9) Single-dock GLA saves for 2nd Tunnel / Stinger once 7+ mobile defenders are fielded and base is safe.
        ctx_gla_def2 = dict(ctx_gla_sup)
        ctx_gla_def2.update({
            "frame": 9000,
            "cash": 850,
            "builder_cnt": 8,
            "idle_builders": 2,
            "harvester_cnt": 6,
            "has_core_defenses": True,
            "army_cnt": 10,
            "mobile_combat_cnt": 8,
            "garrisoned_inf_cnt": 2,
            "all_structs": {
                tox_laser_ctrl.g["rax"]: 1,
                tox_laser_ctrl.g["supply"]: 1,
                tox_laser_ctrl.g["factory"]: 1,
                tox_laser_ctrl.g["defSec"]: 1,
                tox_laser_ctrl.g["defAA"]: 1,
            },
            "done_structs": {
                tox_laser_ctrl.g["rax"]: 1,
                tox_laser_ctrl.g["supply"]: 1,
                tox_laser_ctrl.g["factory"]: 1,
                tox_laser_ctrl.g["defSec"]: 1,
                tox_laser_ctrl.g["defAA"]: 1,
            },
        })
        tox_laser_ctrl.economy.maybe_core_infra(ctx_gla_def2)
        self.assertEqual(ctx_gla_def2["save_reserve"], tox_laser_ctrl.g["defSecCost"] + 250)
        self.assertTrue(ctx_gla_def2["save_for_second_def"])
        ctx_gla_def2["cash"] = tox_laser_ctrl.g["builderCost"] + tox_laser_ctrl.g["defSecCost"] + 250
        def2_act = tox_laser_ctrl.defense.maybe_build_defense(ctx_gla_def2)
        self.assertIsNotNone(def2_act)
        assert def2_act is not None
        self.assertEqual(def2_act["template"], tox_laser_ctrl.g["defSec"])


if __name__ == "__main__":
    unittest.main()
