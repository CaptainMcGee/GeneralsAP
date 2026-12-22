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


if __name__ == "__main__":
    unittest.main()
