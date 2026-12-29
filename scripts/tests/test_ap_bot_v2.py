"""Unit tests for the pure Zero Hour v2 Medium-Player Macro Bot & Foundry v3 cash-floor payloads."""

from __future__ import annotations

import pathlib
import sys
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

_ORIG_MODULES: dict[str, object] | None = None
sweep = None
ApmGovernor = None
MacroBotV2Controller = None


def setUpModule() -> None:
    global _ORIG_MODULES, sweep, ApmGovernor, MacroBotV2Controller
    _ORIG_MODULES = dict(sys.modules)
    import ap_balance_sweep as _sweep
    from ap_bot.apm import ApmGovernor as _ApmGovernor
    from ap_bot.controller import MacroBotV2Controller as _MacroBotV2Controller

    sweep = _sweep
    ApmGovernor = _ApmGovernor
    MacroBotV2Controller = _MacroBotV2Controller


def tearDownModule() -> None:
    if _ORIG_MODULES is None:
        return
    for key in list(sys.modules.keys()):
        if key not in _ORIG_MODULES:
            del sys.modules[key]
    for key, val in _ORIG_MODULES.items():
        if sys.modules.get(key) is not val:
            sys.modules[key] = val  # type: ignore[assignment]


class TestApBotV2(unittest.TestCase):
    def test_ap_bot_has_zero_ap_metadata_references(self) -> None:
        bot_dir = SCRIPTS_DIR / "ap_bot"
        forbidden = (
            "spawnedChecks",
            "MAP_CLUSTER_CENTERS",
            "testing_catalog",
            "ap_logic_v2",
            "checkId",
            "clusterId",
        )
        for py in sorted(bot_dir.glob("*.py")):
            text = py.read_text(encoding="utf-8")
            for token in forbidden:
                if py.name == "controller.py" and token == "spawnedChecks":
                    continue
                if py.name == "config.py" and token == "checkId":
                    continue
                self.assertNotIn(token, text, f"{py.name} must not reference {token!r}")

    def test_apm_governor_stays_in_casual_band(self) -> None:
        gov = ApmGovernor()
        frame = 0
        while frame < 27000:
            step = gov.next_step_frames(frame, in_combat=(frame % 1800 < 600), pushing=(frame >= 18000))
            gov.commit_orders(2)
            frame += step
        apm = gov.realized_apm(frame)
        self.assertGreaterEqual(apm, 25.0)
        self.assertLessEqual(apm, 48.0)

    def test_controller_ignores_spawned_checks_and_caps_orders(self) -> None:
        gen = sweep.GENERAL_PROFILES["tank"]
        mp = sweep.MAP_PROFILES["tank"]
        kit = {
            "id": "07_win_siege_no_sw",
            "mode": "win_no_sw",
            "horizon": 54000,
            "groups": ["Shared_BaseDefenses", "Shared_WarFactoriesArmsDealers", "Shared_Tanks", "Upgrade_CaptureBuilding"],
        }
        ctrl = MacroBotV2Controller(gen, mp, "tank", kit, upgrade_mode="free-v3")
        status = {
            "logicFrame": 15,
            "cash": 5500,
            "supplyIncomeTotal": 0,
            "commandCenterCount": 1,
            "productionBuildingCount": 0,
            "builderCount": 1,
            "idleBuilderCount": 1,
            "harvesterCount": 0,
            "armyCount": 0,
            "armyTotalCost": 0,
            "localStructures": {"Tank_ChinaCommandCenter": 1},
            "localCompletedStructures": {"Tank_ChinaCommandCenter": 1},
            "localUnfinishedStructures": [],
            "localArmyTemplates": {},
            "enemyWavePressureNearBase": {"unitCount": 0, "totalCost": 0, "centroid": None, "templates": {}},
            "spawnedChecks": {"alive": 6, "units": [{"template": "Bad", "tier": "easy"}]},
            "neutralTechBuildings": [],
            "garrisonableBuildings": [],
            "localDamagedStructures": [],
            "visibleEnemyStructures": [],
            "readySpecialPowers": [],
            "hasCaptureUpgrade": True,
            "counters": {"victory": False, "defeat": False},
        }
        cmd = ctrl.next_command(status)
        self.assertEqual(cmd["command"], "step")
        self.assertLessEqual(len(cmd.get("appendActions", [])), 2)
        self.assertEqual(ctrl.initial_cash_observed, 5500)

    def test_ap_floor_payload_uses_foundry_v3_money_policy(self) -> None:
        for gen_key, expect_comp_armor in (("air_force", False), ("laser", True), ("tank", False)):
            slot, inbound = sweep.build_bridge_payloads(
                gen_prof=sweep.GENERAL_PROFILES[gen_key],
                map_key="tank",
                seed_id=f"test-{gen_key}",
                nonce="nonce-1",
                unlocked_groups=["Upgrade_CaptureBuilding", "Upgrade_Vehicles"],
                promotion_mode="earned",
                initial_cash=5000,
            )
            self.assertEqual(slot["version"], 3)
            self.assertEqual(slot["logicModel"], "generalszh-foundry-shared-cash-v1")
            self.assertEqual(slot["promotionPolicy"], {"schemaVersion": 1, "mode": "earned"})
            self.assertEqual(slot["startingMoneyPolicy"]["schemaVersion"], 2)
            self.assertEqual(slot["startingMoneyPolicy"]["initialCash"], 5000)
            self.assertEqual(slot["startingMoneyPolicy"]["id"], "starting-money-v2:500:6000:5000:0")
            self.assertEqual(inbound["startingMoneyPolicy"], slot["startingMoneyPolicy"])
            self.assertEqual(inbound["sessionOptions"]["startingCashBonus"], 0)
            self.assertEqual(inbound["upgradeMode"], "free-v3")
            upg_keys = {r["groupId"] for r in inbound["receivedItems"] if r["kind"] == "grant_upgrade"}
            self.assertIn("capture_building", upg_keys)
            self.assertEqual("composite_armor" in upg_keys, expect_comp_armor)

    def test_composite_armor_only_on_laser(self) -> None:
        for gen_key in ("air_force", "laser", "superweapon"):
            upgs = {u[0] for u in sweep.GENERAL_PROFILES[gen_key]["upgrades"]}
            self.assertEqual("Upgrade_AmericaCompositeArmor" in upgs, gen_key == "laser")

    def test_usa_avenger_requires_strategy_center(self) -> None:
        for gen_key in ("air_force", "laser", "superweapon"):
            self.assertTrue(
                sweep.GENERAL_PROFILES[gen_key].get("mobileAAReqStrat", False),
                f"{gen_key} Avenger must require StrategyCenter",
            )

    def test_tactics_filters_props_and_blacklists_stuck_targets(self) -> None:
        from ap_bot.config import merge_general_config
        from ap_bot.tactics import TacticsManager

        g = merge_general_config(sweep.GENERAL_PROFILES["tank"])
        m = sweep.MAP_PROFILES["air_force"]
        tm = TacticsManager(g, m, "air_force", {"Shared_Tanks"}, "win_sw")
        tm.pushing = True
        vis = [
            {"objectId": 141, "template": "GermanTownHouse1", "x": 1039.0, "y": 1185.0, "hpPct": 100.0, "shroud": "clear", "isSuperweapon": False, "isDefense": False, "isProducer": False, "countsForVictory": False},
            {"objectId": 237, "template": "AirF_AmericaAirfield", "x": 2021.0, "y": 2228.0, "hpPct": 0.0, "shroud": "clear", "isSuperweapon": False, "isDefense": False, "isProducer": True, "countsForVictory": True},
            {"objectId": 300, "template": "AirF_AmericaPatriotBattery", "x": 1526.0, "y": 1633.0, "hpPct": 100.0, "shroud": "clear", "isSuperweapon": False, "isDefense": True, "isProducer": False, "countsForVictory": True},
            {"objectId": 400, "template": "AirF_AmericaCommandCenter", "x": 1722.0, "y": 2293.0, "hpPct": 100.0, "shroud": "fogged", "isSuperweapon": False, "isDefense": False, "isProducer": True, "countsForVictory": True},
        ]
        notes: list[str] = []
        ctx = {
            "frame": 10000,
            "wave_u": 0,
            "army_cnt": 20,
            "army_cost": 16000,
            "garrisoned_inf_cnt": 0,
            "visible_enemy": vis,
            "base_anchor": (268.0, 456.0),
            "cc_cnt": 1,
            "note": notes.append,
        }
        act1 = tm.maybe_push_or_ferry(ctx)
        self.assertIsNotNone(act1)
        self.assertEqual(tm.current_push_target_id, 300)
        self.assertTrue(act1["includeSupport"])

        # In win_sw mode (Wave C1), sticky siege patience waits 2100 frames before blacklisting:
        # at +1500 frames target 300 remains engaged; at +2100 frames it is blacklisted and push moves to 400.
        ctx["frame"] = 11500
        act_mid = tm.maybe_push_or_ferry(ctx)
        self.assertIsNotNone(act_mid)
        self.assertNotIn(300, tm.ignored_target_ids)
        self.assertEqual(tm.current_push_target_id, 300)

        ctx["frame"] = 12100
        act2 = tm.maybe_push_or_ferry(ctx)
        self.assertIsNotNone(act2)
        self.assertIn(300, tm.ignored_target_ids)
        self.assertEqual(tm.current_push_target_id, 400)

    def test_emergency_reserve_and_water_barrier_supply_2(self) -> None:
        from ap_bot.army import ArmyManager
        from ap_bot.config import merge_general_config
        from ap_bot.economy import EconomyManager

        # Lost ArmsDealer sets emergency_reserve = 2500 and ArmyManager refuses to drain cash on $300 infantry.
        g_gla = merge_general_config(sweep.GENERAL_PROFILES["toxin"])
        m_sw = sweep.MAP_PROFILES["superweapon"]
        groups = {"Shared_BaseDefenses", "Shared_WarFactoriesArmsDealers", "Shared_RocketInfantry", "Shared_Tanks"}
        eco = EconomyManager(g_gla, m_sw, groups, "win_sw", "free-v3")
        army = ArmyManager(g_gla, m_sw, groups, "win_sw", "free-v3")
        notes: list[str] = []
        ctx = {
            "status": {"hasCaptureUpgrade": True},
            "frame": 12000,
            "cash": 900,
            "initial_cash": 13000,
            "supply_income": 15000,
            "cc_cnt": 1,
            "builder_cnt": 7,
            "idle_builders": 7,
            "harvester_cnt": 0,
            "army_cnt": 4,
            "veh_combat_cnt": 0,
            "all_structs": {"Chem_GLACommandCenter": 1, "Chem_GLASupplyStash": 1, "Chem_GLABarracks": 1, "Chem_GLAStingerSite": 2, "Chem_GLATunnelNetwork": 1},
            "done_structs": {"Chem_GLACommandCenter": 1, "Chem_GLASupplyStash": 1, "Chem_GLABarracks": 1, "Chem_GLAStingerSite": 2, "Chem_GLATunnelNetwork": 1},
            "army_tmpls": {},
            "garrisoned_inf_cnt": 0,
            "ungarrisoned_inf": 0,
            "has_core_defenses": True,
            "wave_u": 0,
            "base_anchor": (920.0, 474.0),
            "emergency_reserve": 0,
            "save_reserve": 0,
            "note": notes.append,
        }
        self.assertIsNone(eco.maybe_core_infra(ctx))
        self.assertEqual(ctx["emergency_reserve"], 2500)
        self.assertIsNone(army.maybe_produce_ground(ctx))

        # On waterBarrier map with fac_done=1 and supply_cnt=1, economy must NOT attempt supply_2.
        ctx["all_structs"]["Chem_GLAArmsDealer"] = 1
        ctx["done_structs"]["Chem_GLAArmsDealer"] = 1
        ctx["cash"] = 3000
        ctx["frame"] = 13000
        self.assertIsNone(eco.maybe_core_infra(ctx))
        self.assertEqual(eco.expand_attempts, 0)

    def test_defense_skips_remote_sneak_attack_and_hole_repairs(self) -> None:
        from ap_bot.config import merge_general_config
        from ap_bot.defense import DefenseManager

        g = merge_general_config(sweep.GENERAL_PROFILES["toxin"])
        m = sweep.MAP_PROFILES["superweapon"]
        dm = DefenseManager(g, m, {"Shared_BaseDefenses"}, "win_sw")
        notes: list[str] = []
        ctx = {
            "frame": 12000,
            "builder_cnt": 4,
            "idle_builders": 4,
            "wave_u": 0,
            "base_anchor": (920.0, 474.0),
            "unfinished_structs": [],
            "damaged_structs": [
                {"objectId": 1, "template": "GLASneakAttackTunnelNetworkStart", "x": 960.0, "y": 1520.0, "hpPct": 50.0},
                {"objectId": 2, "template": "GLAHoleBarracks", "x": 1000.0, "y": 500.0, "hpPct": 40.0},
                {"objectId": 3, "template": "Chem_GLASupplyStash", "x": 2800.0, "y": 2400.0, "hpPct": 30.0},
            ],
            "note": notes.append,
        }
        self.assertIsNone(dm.maybe_repair(ctx))

    def test_emperor_uses_shared_tanks_and_regroup_pullback(self) -> None:
        from ap_bot.army import ArmyManager
        from ap_bot.config import merge_general_config
        from ap_bot.tactics import TacticsManager

        # Emperor must build when Shared_Tanks is unlocked (even without Shared_Artillery).
        g = merge_general_config(sweep.GENERAL_PROFILES["tank"])
        m = sweep.MAP_PROFILES["air_force"]
        army = ArmyManager(g, m, {"Shared_Tanks", "Shared_WarFactoriesArmsDealers"}, "win_sw", "free-v3")
        notes: list[str] = []
        ctx = {
            "frame": 12000,
            "cash": 4000,
            "emergency_reserve": 0,
            "save_reserve": 0,
            "done_structs": {"Tank_ChinaWarFactory": 1, "Tank_ChinaPropagandaCenter": 1, "Tank_ChinaBarracks": 1},
            "army_tmpls": {"Tank_ChinaTankGattling": 2, "Tank_ChinaTankBattleMaster": 4},
            "garrisoned_inf_cnt": 0,
            "note": notes.append,
        }
        act = army.maybe_produce_ground(ctx)
        self.assertIsNotNone(act)
        self.assertEqual(act["template"], "Tank_ChinaTankEmperor")

        # Win-mode regroup pullback triggers below 5 mobile combat units (+900f cooldown);
        # Hold-mode regroup pullback triggers below 7 mobile combat units (+1800f cooldown).
        tm = TacticsManager(g, m, "air_force", {"Shared_Tanks"}, "win_sw")
        tm.pushing = True
        p_ctx = {
            "frame": 20000,
            "wave_u": 0,
            "army_cnt": 10,
            "army_cost": 9000,
            "mobile_combat_cnt": 6,
            "mobile_combat_cost": 5400,
            "garrisoned_inf_cnt": 0,
            "visible_enemy": [],
            "base_anchor": (268.0, 456.0),
            "cc_cnt": 1,
            "note": notes.append,
        }
        keep_push = tm.maybe_push_or_ferry(p_ctx)
        self.assertIsNotNone(keep_push)
        self.assertTrue(tm.pushing)

        p_ctx["frame"] = 20500
        p_ctx["mobile_combat_cnt"] = 4
        rb = tm.maybe_push_or_ferry(p_ctx)
        self.assertIsNotNone(rb)
        self.assertFalse(tm.pushing)
        self.assertEqual(tm.regroup_until_frame, 21400)

        tm_hold = TacticsManager(g, m, "air_force", {"Shared_Tanks"}, "hold_combined")
        tm_hold.pushing = True
        p_ctx_hold = dict(p_ctx, frame=20000, mobile_combat_cnt=6)
        rb_hold = tm_hold.maybe_push_or_ferry(p_ctx_hold)
        self.assertIsNotNone(rb_hold)
        self.assertFalse(tm_hold.pushing)
        self.assertEqual(tm_hold.regroup_until_frame, 21800)

    def test_mid_map_patrol_and_guards(self) -> None:
        from ap_bot.config import MAP_LANDMARKS, merge_general_config
        from ap_bot.tactics import TacticsManager

        g = merge_general_config(sweep.GENERAL_PROFILES["superweapon"])
        m = sweep.MAP_PROFILES["tank"]
        tm = TacticsManager(g, m, "tank", {"Shared_BaseDefenses", "Shared_WarFactoriesArmsDealers", "Shared_InfantryVehicles"}, "hold_combined")
        notes: list[str] = []
        base_ctx = {
            "frame": 7200,
            "wave_u": 0,
            "has_core_defenses": True,
            "mobile_combat_cnt": 5,
            "mobile_combat_cost": 4000,
            "note": notes.append,
        }

        # Too early -> None
        self.assertIsNone(tm.maybe_mid_map_patrol({**base_ctx, "frame": 7199}))
        # Under wave pressure -> None
        self.assertIsNone(tm.maybe_mid_map_patrol({**base_ctx, "wave_u": 1}))
        # Without core defenses -> None
        self.assertIsNone(tm.maybe_mid_map_patrol({**base_ctx, "has_core_defenses": False}))
        # While pushing -> None
        tm.pushing = True
        self.assertIsNone(tm.maybe_mid_map_patrol(base_ctx))
        tm.pushing = False

        # Healthy between-waves patrol cycles through midMapPatrols.
        pts = MAP_LANDMARKS["tank"]["midMapPatrols"]
        a1 = tm.maybe_mid_map_patrol(base_ctx)
        self.assertIsNotNone(a1)
        self.assertEqual(a1["verb"], "attack_move")
        self.assertTrue(a1["combatOnly"])
        self.assertTrue(a1["excludeGarrisoned"])
        self.assertEqual(a1["pos"], {"x": pts[0][0], "y": pts[0][1]})
        # Respects 900-frame cooldown.
        self.assertIsNone(tm.maybe_mid_map_patrol({**base_ctx, "frame": 8099}))
        a2 = tm.maybe_mid_map_patrol({**base_ctx, "frame": 8100})
        self.assertIsNotNone(a2)
        self.assertEqual(a2["pos"], {"x": pts[1][0], "y": pts[1][1]})

    def test_score_medium_camp_reach_on_and_off_island(self) -> None:
        # On-island reached -> HOLD_REACH
        s_ok = sweep._score_medium_camp_reach(
            "tank",
            {
                "total": 1,
                "reached": 1,
                "allReached": True,
                "threshold": 300.0,
                "clusters": [{"clusterId": "c01", "x": 1380.6, "y": 791.4, "minDist": 142.3, "reached": True, "reachedFrame": 12000}],
            },
            "HELD_HORIZON",
        )
        self.assertTrue(s_ok["holdReach"])
        self.assertEqual(s_ok["holdScore"], "HOLD_REACH")
        self.assertEqual(s_ok["onIslandReached"], 1)
        self.assertEqual(s_ok["onIslandTotal"], 1)
        self.assertEqual(s_ok["offIslandTotal"], 0)
        self.assertAlmostEqual(s_ok["minOnIslandDist"], 142.3)

        # On-island NOT reached -> HELD_ONLY
        s_miss = sweep._score_medium_camp_reach(
            "tank",
            {
                "total": 1,
                "reached": 0,
                "allReached": False,
                "threshold": 300.0,
                "clusters": [{"clusterId": "c01", "x": 1380.6, "y": 791.4, "minDist": 512.0, "reached": False, "reachedFrame": None}],
            },
            "HELD_HORIZON",
        )
        self.assertFalse(s_miss["holdReach"])
        self.assertEqual(s_miss["holdScore"], "HELD_ONLY")

        # Superweapon off-island medium camp (y > 1340) tracked separately from on-island camps.
        s_sw = sweep._score_medium_camp_reach(
            "superweapon",
            {
                "total": 2,
                "reached": 1,
                "allReached": False,
                "threshold": 300.0,
                "clusters": [
                    {"clusterId": "c01", "x": 2100.0, "y": 820.0, "minDist": 220.0, "reached": True, "reachedFrame": 9900},
                    {"clusterId": "c02", "x": 1080.0, "y": 1485.0, "minDist": 950.0, "reached": False, "reachedFrame": None},
                ],
            },
            "HELD_HORIZON",
        )
        self.assertTrue(s_sw["holdReach"])
        self.assertEqual(s_sw["holdScore"], "HOLD_REACH")
        self.assertEqual(s_sw["onIslandTotal"], 1)
        self.assertEqual(s_sw["onIslandReached"], 1)
        self.assertEqual(s_sw["offIslandTotal"], 1)
        self.assertEqual(s_sw["offIslandReached"], 0)
        self.assertTrue(s_sw["offIslandRequiresWaterCross"])
        self.assertFalse(s_sw["allReached"])

        # Boss has 0 medium clusters -> must NOT trivially score HOLD_REACH.
        s_boss = sweep._score_medium_camp_reach(
            "boss",
            {"total": 0, "reached": 0, "allReached": True, "threshold": 300.0, "clusters": []},
            "HELD_HORIZON",
        )
        self.assertFalse(s_boss["holdReach"])
        self.assertIsNone(s_boss["allOnIslandReached"])
        self.assertEqual(s_boss["holdScore"], "N/A (0 med)")

    def test_radar_van_scan_guard_and_soft_fail_flag(self) -> None:
        from ap_bot.air_powers import AirAndPowersManager
        from ap_bot.config import merge_general_config

        g = merge_general_config(sweep.GENERAL_PROFILES["stealth"])
        m = sweep.MAP_PROFILES["toxin"]
        ap = AirAndPowersManager(g, m, "toxin", {"Upgrade_Radar"}, "win_full")
        notes: list[str] = []
        ctx = {
            "frame": 5000,
            "ready_powers": {"SpecialPowerRadarVanScan"},
            "army_tmpls": {},
            "visible_enemy": [],
            "note": notes.append,
        }
        # No alive Radar Van -> must skip scan.
        self.assertIsNone(ap.maybe_scout_scan(ctx))
        # Alive Radar Van -> emits scan with softFailIfUnavailable=True.
        ctx["army_tmpls"] = {g["detector"]: 1}
        act = ap.maybe_scout_scan(ctx)
        self.assertIsNotNone(act)
        self.assertEqual(act["specialPower"], "SpecialPowerRadarVanScan")
        self.assertTrue(act["softFailIfUnavailable"])

    def test_permanent_rewards_payload_and_ap_hold_exact_groups(self) -> None:
        slot, inbound = sweep.build_bridge_payloads(
            gen_prof=sweep.GENERAL_PROFILES["infantry"],
            map_key="tank",
            seed_id="perm-test",
            nonce="perm-nonce",
            unlocked_groups=sweep._ap_hold_exact_groups(sweep.GENERAL_PROFILES["infantry"], "superweapon"),
            initial_cash=5000,
            supply_yield_copies=4,
            supply_reserve_copies=2,
            discount_copies=2,
            capture_copies=2,
            force_v3_free_upgrades=True,
        )
        self.assertEqual(slot["logicModel"], "generalszh-foundry-supply-economy-v2")
        self.assertEqual(slot["workRewardPolicy"]["id"], "work-rewards-v1:production:0:25:100:repairs:0:10:50")
        self.assertEqual(inbound["workRewardPolicy"], slot["workRewardPolicy"])
        self.assertEqual(slot["supplyEconomyPolicy"]["id"], "supply-economy-v2:5:30:40:80")
        self.assertEqual(inbound["supplyEconomyPolicy"], slot["supplyEconomyPolicy"])
        self.assertEqual(
            slot["unitSupportPolicy"]["id"],
            "unit-support-v1:infantry_discount:1:5:10:vehicle_discount:1:5:10:aircraft_discount:1:5:10:capture:1:5:20",
        )
        self.assertEqual(inbound["unitSupportPolicy"], slot["unitSupportPolicy"])
        supply_ids = [r["groupId"] for r in inbound["receivedItems"] if r["kind"] == "grant_supply"]
        self.assertEqual(supply_ids.count("supply_yield"), 4)
        self.assertEqual(supply_ids.count("supply_reserve"), 2)
        support_ids = [r["groupId"] for r in inbound["receivedItems"] if r["kind"] == "grant_support"]
        self.assertEqual(support_ids.count("infantry_discount"), 2)
        self.assertEqual(support_ids.count("vehicle_discount"), 2)
        self.assertEqual(support_ids.count("aircraft_discount"), 2)
        self.assertEqual(support_ids.count("capture"), 2)

        # China superweapon Hold kit includes RocketInfantry, Upgrade_Vehicles, AltMoneyBuildings, and MiscInfantry (Hacker).
        cn_sw = set(sweep._ap_hold_exact_groups(sweep.GENERAL_PROFILES["infantry"], "superweapon"))
        for req in ("Shared_RocketInfantry", "Upgrade_Vehicles", "Shared_AltMoneyBuildings", "Shared_MiscInfantry"):
            self.assertIn(req, cn_sw)
        # USA laser Hold kit includes Upgrade_Radar and StrategyBuildings.
        usa_lz = set(sweep._ap_hold_exact_groups(sweep.GENERAL_PROFILES["superweapon"], "laser"))
        for req in ("Shared_RocketInfantry", "Upgrade_Vehicles", "Upgrade_Radar", "Shared_StrategyBuildings"):
            self.assertIn(req, usa_lz)

    def test_economy_captures_neutral_and_plyr_civilian_other_tech_buildings(self) -> None:
        from ap_bot.config import merge_general_config
        from ap_bot.economy import EconomyManager

        g = merge_general_config(sweep.GENERAL_PROFILES["air_force"])
        m = sweep.MAP_PROFILES["stealth"]
        eco = EconomyManager(g, m, {"Upgrade_CaptureBuilding"}, "hold_tech", "free-v3")
        notes: list[str] = []
        base_ctx = {
            "status": {"hasCaptureUpgrade": True},
            "frame": 3000,
            "cash": 2000,
            "done_structs": {g["rax"]: 1},
            "army_tmpls": {g["rifle"]: 2},
            "ungarrisoned_inf": 2,
            "wave_u": 0,
            "pushing": False,
            "base_anchor": (2516.0, 578.0),
            "note": notes.append,
        }

        # Enemy and local tech buildings must be ignored; PlyrCivilian ("other") must be captured.
        ctx_other = {
            **base_ctx,
            "tech_buildings": [
                {"objectId": 10, "template": "TechOilDerrick", "owner": "local", "x": 2600.0, "y": 600.0},
                {"objectId": 11, "template": "TechOilDerrick", "owner": "enemy", "x": 2620.0, "y": 600.0},
                {"objectId": 12, "template": "TechOilDerrick", "owner": "other", "x": 2700.0, "y": 620.0},
            ],
        }
        act_other = eco.maybe_capture_or_hack(ctx_other)
        self.assertIsNotNone(act_other)
        self.assertEqual(act_other["verb"], "capture")
        self.assertEqual(act_other["targetObjectId"], 12)

        # Standard "neutral" tech buildings continue to be captured.
        ctx_neutral = {
            **base_ctx,
            "frame": 3200,
            "tech_buildings": [
                {"objectId": 13, "template": "TechOilDerrick", "owner": "neutral", "x": 2650.0, "y": 600.0},
            ],
        }
        act_neutral = eco.maybe_capture_or_hack(ctx_neutral)
        self.assertIsNotNone(act_neutral)
        self.assertEqual(act_neutral["verb"], "capture")
        self.assertEqual(act_neutral["targetObjectId"], 13)

        # Only local/enemy tech buildings -> no capture order issued.
        ctx_none = {
            **base_ctx,
            "frame": 3400,
            "tech_buildings": [
                {"objectId": 10, "template": "TechOilDerrick", "owner": "local", "x": 2600.0, "y": 600.0},
                {"objectId": 11, "template": "TechOilDerrick", "owner": "enemy", "x": 2620.0, "y": 600.0},
            ],
        }
        self.assertIsNone(eco.maybe_capture_or_hack(ctx_none))

    def test_v4_extra_free_upgrades_supply_lines_and_worker_shoes(self) -> None:
        # USA Supply Lines switches to free-v4-shared with 6 camps/map and padded checks completed.
        slot_usa, inb_usa = sweep.build_bridge_payloads(
            gen_prof=sweep.GENERAL_PROFILES["laser"],
            map_key="tank",
            seed_id="v4-sl-test",
            nonce="v4-sl-nonce",
            unlocked_groups=sweep._ap_hold_exact_groups(sweep.GENERAL_PROFILES["laser"], "tank"),
            initial_cash=5700,
            extra_free_upgrade_keys=["supply_lines"],
            force_v3_free_upgrades=True,
        )
        self.assertEqual(slot_usa["logicModel"], "generalszh-foundry-roster-scope-v1")
        self.assertEqual(slot_usa["upgradePolicy"]["schemaVersion"], 4)
        self.assertEqual(slot_usa["upgradePolicy"]["scope"], "shared")
        self.assertEqual(slot_usa["rosterScopePolicy"]["campsPerMission"], 6)
        for mk in sweep.ALL_MAP_KEYS:
            self.assertEqual(len(slot_usa["maps"][mk]["clusters"]), 6)
        self.assertEqual(inb_usa["upgradeMode"], "free-v4-shared")
        self.assertEqual(len(inb_usa["completedChecks"]), 3)
        self.assertEqual(len(inb_usa["completedLocations"]), 3)
        upg_map = {r["groupId"]: r["apItemId"] for r in inb_usa["receivedItems"] if r["kind"] == "grant_upgrade"}
        self.assertEqual(upg_map.get("research.shared.all.Upgrade_AmericaSupplyLines.level1"), 270100340)
        self.assertEqual(upg_map.get("research.shared.all.Upgrade_InfantryCaptureBuilding.level1"), 270100321)
        self.assertEqual(upg_map.get("research.shared.all.Upgrade_AmericaTOWMissile.level1"), 270100307)

        # GLA Worker Shoes switches cleanly to free-v4-shared.
        slot_gla, inb_gla = sweep.build_bridge_payloads(
            gen_prof=sweep.GENERAL_PROFILES["toxin"],
            map_key="air_force",
            seed_id="v4-ws-test",
            nonce="v4-ws-nonce",
            unlocked_groups=sweep._ap_hold_exact_groups(sweep.GENERAL_PROFILES["toxin"], "air_force"),
            initial_cash=6200,
            extra_free_upgrade_keys=["worker_shoes"],
            force_v3_free_upgrades=True,
        )
        self.assertEqual(slot_gla["logicModel"], "generalszh-foundry-roster-scope-v1")
        self.assertEqual(inb_gla["upgradeMode"], "free-v4-shared")
        upg_gla = {r["groupId"]: r["apItemId"] for r in inb_gla["receivedItems"] if r["kind"] == "grant_upgrade"}
        self.assertEqual(upg_gla.get("research.shared.all.Upgrade_GLAWorkerShoes.level1"), 270100353)
        self.assertEqual(upg_gla.get("research.shared.all.Upgrade_GLAAPBullets.level1"), 270100315)

        # Combining explicit free_upgrade_keys with extra_free_upgrade_keys must retain BOTH (not drop extras).
        _, inb_combo = sweep.build_bridge_payloads(
            gen_prof=sweep.GENERAL_PROFILES["laser"],
            map_key="tank",
            seed_id="v4-combo-test",
            nonce="v4-combo-nonce",
            unlocked_groups=sweep._ap_hold_exact_groups(sweep.GENERAL_PROFILES["laser"], "tank"),
            initial_cash=5700,
            free_upgrade_keys=["tow_missiles"],
            extra_free_upgrade_keys=["supply_lines"],
            force_v3_free_upgrades=True,
        )
        self.assertEqual(inb_combo["upgradeMode"], "free-v4-shared")
        upg_combo = {r["groupId"]: r["apItemId"] for r in inb_combo["receivedItems"] if r["kind"] == "grant_upgrade"}
        self.assertEqual(
            upg_combo,
            {
                "research.shared.all.Upgrade_AmericaTOWMissile.level1": 270100307,
                "research.shared.all.Upgrade_AmericaSupplyLines.level1": 270100340,
            },
        )


    def test_win_threat_adaptive_defense_budget_and_hold_unchanged(self) -> None:
        from ap_bot.config import merge_general_config
        from ap_bot.defense import DefenseManager

        g = merge_general_config(sweep.GENERAL_PROFILES["tank"])
        m_nuke = sweep.MAP_PROFILES["nuke"]
        groups = {"Shared_BaseDefenses", "Shared_WarFactoriesArmsDealers"}
        notes: list[str] = []

        # Early Win-mode nuke keeps lean core (3/2), then scales to (5/3) once economy/army is online.
        dm_nuke = DefenseManager(g, m_nuke, groups, "win_sw", map_key="nuke")
        base_ctx = {
            "frame": 3000,
            "cash": 3000,
            "idle_builders": 2,
            "cc_cnt": 1,
            "base_anchor": (307.0, 320.0),
            "all_structs": {"Tank_ChinaBarracks": 1, "Tank_ChinaWarFactory": 1, "Tank_ChinaGattlingCannon": 3, "Tank_ChinaBunker": 2},
            "done_structs": {"Tank_ChinaBarracks": 1, "Tank_ChinaWarFactory": 1, "Tank_ChinaGattlingCannon": 3, "Tank_ChinaBunker": 2},
            "emergency_reserve": 0,
            "save_reserve": 0,
            "supply_income": 5000,
            "alt_done": False,
            "mobile_combat_cnt": 4,
            "wave_u": 0,
            "note": notes.append,
        }
        # Early frame < 7200: capped at 3 AA / 2 Sec -> no extra turret yet.
        self.assertIsNone(dm_nuke.maybe_build_defense(base_ctx))

        # Mid/late frame >= 7200 with economy online: scales up to 5 AA / 3 Sec.
        late_ctx = dict(base_ctx, frame=8400, alt_done=True, supply_income=26000, mobile_combat_cnt=12)
        act_aa4 = dm_nuke.maybe_build_defense(late_ctx)
        self.assertIsNotNone(act_aa4)
        self.assertEqual(act_aa4["template"], "Tank_ChinaGattlingCannon")
        # Offset rotates when a prior placement retry did not increase live count.
        pos1 = act_aa4["pos"]
        late_ctx_retry = dict(late_ctx, frame=8800, cash=3000, idle_builders=2)
        act_retry = dm_nuke.maybe_build_defense(late_ctx_retry)
        self.assertIsNotNone(act_retry)
        self.assertNotEqual(act_retry["pos"], pos1)

        # Stealth map scales up to 5 AA / 4 Sec and gets early 4/3 protection.
        dm_stealth = DefenseManager(g, sweep.MAP_PROFILES["stealth"], groups, "win_full", map_key="stealth")
        early_st = dict(base_ctx, frame=3000, base_anchor=(2516.0, 579.0))
        act_st = dm_stealth.maybe_build_defense(early_st)
        self.assertIsNotNone(act_st)
        self.assertEqual(act_st["template"], "Tank_ChinaGattlingCannon")

        # Hold mode behavior stays unchanged (5 AA / 2 Sec before 9000f).
        dm_hold = DefenseManager(g, m_nuke, groups, "hold_combined", map_key="nuke")
        hold_ctx = dict(base_ctx, frame=3000, all_structs={"Tank_ChinaBarracks": 1, "Tank_ChinaWarFactory": 1, "Tank_ChinaGattlingCannon": 5, "Tank_ChinaBunker": 2})
        self.assertIsNone(dm_hold.maybe_build_defense(hold_ctx))

    def test_win_stealth_detector_escort_and_anti_defense_siege_composition(self) -> None:
        from ap_bot.army import ArmyManager
        from ap_bot.config import merge_general_config
        from ap_bot.tactics import TacticsManager

        groups = {"Shared_Tanks", "Shared_Artillery", "Shared_WarFactoriesArmsDealers", "Shared_MachineGunVehicles", "Upgrade_Radar"}
        notes: list[str] = []

        # GLA on stealth map in Win mode trains up to 2 Radar Vans (1 home + 1 escort) then stops.
        g_gla = merge_general_config(sweep.GENERAL_PROFILES["toxin"])
        army_gla = ArmyManager(g_gla, sweep.MAP_PROFILES["stealth"], groups, "win_sw", "free-v3", map_key="stealth")
        ctx_gla = {
            "frame": 6000,
            "cash": 3000,
            "emergency_reserve": 0,
            "save_reserve": 0,
            "done_structs": {"Chem_GLAArmsDealer": 1, "Chem_GLAPalace": 1, "Chem_GLABarracks": 1},
            "army_tmpls": {"Chem_GLAVehicleQuadCannon": 2, "Chem_GLAVehicleRadarVan": 1},
            "garrisoned_inf_cnt": 0,
            "note": notes.append,
        }
        det_act = army_gla.maybe_produce_ground(ctx_gla)
        self.assertIsNotNone(det_act)
        self.assertEqual(det_act["template"], "Chem_GLAVehicleRadarVan")

        ctx_gla["frame"] = 6300
        ctx_gla["cash"] = 3000
        ctx_gla["army_tmpls"]["Chem_GLAVehicleRadarVan"] = 2
        no_spam = army_gla.maybe_produce_ground(ctx_gla)
        self.assertIsNotNone(no_spam)
        self.assertNotEqual(no_spam["template"], "Chem_GLAVehicleRadarVan")

        # Tactics waits to launch ground push on stealth map until detector is alive (before 19800f).
        tm_st = TacticsManager(g_gla, sweep.MAP_PROFILES["stealth"], "stealth", groups, "win_full")
        p_ctx = {
            "frame": 12000,
            "wave_u": 0,
            "army_cnt": 20,
            "army_cost": 16000,
            "mobile_combat_cnt": 20,
            "mobile_combat_cost": 16000,
            "garrisoned_inf_cnt": 0,
            "detector_alive": 0,
            "strat_done": True,
            "ground_siege_cnt": 3,
            "visible_enemy": [],
            "base_anchor": (2516.0, 579.0),
            "cc_cnt": 1,
            "note": notes.append,
        }
        self.assertIsNone(tm_st.maybe_push_or_ferry(p_ctx))
        p_ctx["detector_alive"] = 1
        push_act = tm_st.maybe_push_or_ferry(p_ctx)
        self.assertIsNotNone(push_act)
        self.assertTrue(tm_st.pushing)

        # China on stealth map raises minimum mobileAA (detector) floor to 3 before frontline tanks.
        g_cn = merge_general_config(sweep.GENERAL_PROFILES["tank"])
        army_cn = ArmyManager(g_cn, sweep.MAP_PROFILES["stealth"], groups, "win_full", "free-v3", map_key="stealth")
        ctx_cn = {
            "frame": 6000,
            "cash": 3000,
            "emergency_reserve": 0,
            "save_reserve": 0,
            "done_structs": {"Tank_ChinaWarFactory": 1, "Tank_ChinaPropagandaCenter": 1, "Tank_ChinaBarracks": 1},
            "army_tmpls": {"Tank_ChinaTankGattling": 2, "Tank_ChinaTankBattleMaster": 4},
            "garrisoned_inf_cnt": 0,
            "note": notes.append,
        }
        cn_aa = army_cn.maybe_produce_ground(ctx_cn)
        self.assertIsNotNone(cn_aa)
        self.assertEqual(cn_aa["template"], "Tank_ChinaTankGattling")

    def test_win_siege_focus_finish_patience_and_long_blacklist(self) -> None:
        from ap_bot.config import merge_general_config
        from ap_bot.tactics import TacticsManager

        g = merge_general_config(sweep.GENERAL_PROFILES["infantry"])
        m = sweep.MAP_PROFILES["air_force"]
        tm = TacticsManager(g, m, "air_force", {"Shared_Tanks", "Shared_Artillery"}, "win_no_sw")
        tm.pushing = True
        notes: list[str] = []
        vis = [
            {"objectId": 272, "template": "AirF_AmericaSupplyCenter", "x": 1405.0, "y": 2098.0, "hpPct": 100.0, "shroud": "clear", "isSuperweapon": False, "isDefense": False, "isProducer": True, "countsForVictory": True},
            {"objectId": 249, "template": "AirF_AmericaCommandCenter", "x": 1735.0, "y": 2267.0, "hpPct": 55.0, "shroud": "clear", "isSuperweapon": False, "isDefense": False, "isProducer": True, "countsForVictory": True},
        ]
        ctx = {
            "frame": 20000,
            "wave_u": 0,
            "army_cnt": 30,
            "army_cost": 24000,
            "mobile_combat_cnt": 30,
            "mobile_combat_cost": 24000,
            "garrisoned_inf_cnt": 0,
            "visible_enemy": vis,
            "base_anchor": (268.0, 456.0),
            "cc_cnt": 1,
            "note": notes.append,
        }
        # Strongly favors finishing low-HP revealed CC (55% HP) with focused `attack` verb!
        act1 = tm.maybe_push_or_ferry(ctx)
        self.assertIsNotNone(act1)
        self.assertEqual(tm.current_push_target_id, 249)
        self.assertEqual(act1["verb"], "attack")
        self.assertEqual(act1["targetObjectId"], 249)

        # Wounded CC gets extended 3600f siege patience (NOT dropped at +2100f!).
        ctx["frame"] = 22100
        act_wait = tm.maybe_push_or_ferry(ctx)
        self.assertIsNotNone(act_wait)
        self.assertNotIn(249, tm.ignored_target_ids)
        self.assertEqual(tm.current_push_target_id, 249)

        # Blacklisted healthy (100% HP) target stays ignored for 7200f (prevents ping-pong).
        ctx["frame"] = 23600
        tm.current_push_target_id = 272
        tm.push_target_started_frame = 20000
        tm.push_target_best_hp = 100.0
        act_bl = tm.maybe_push_or_ferry(ctx)
        self.assertIsNotNone(act_bl)
        self.assertEqual(tm.ignored_target_ids.get(272), 23600 + 7200)

        # Anti-trickle reinforce gap in Win mode is 600f and requires >=12 mobile combat units.
        tm.last_push_frame = 25000
        tm.last_reinforce_frame = 25000
        tm.current_push_target_id = 249
        tm.push_target_started_frame = 25000
        ctx["frame"] = 25400
        ctx["mobile_combat_cnt"] = 10
        self.assertIsNone(tm.maybe_push_or_ferry(ctx))
        ctx["mobile_combat_cnt"] = 14
        self.assertIsNone(tm.maybe_push_or_ferry(ctx))
        ctx["frame"] = 25600
        reinf = tm.maybe_push_or_ferry(ctx)
        self.assertIsNotNone(reinf)
        self.assertTrue(any("reinforce_push" in n for n in notes))

    def test_win_secondary_economy_transition_and_offset_rotation(self) -> None:
        from ap_bot.config import merge_general_config
        from ap_bot.economy import EconomyManager

        # 1. When home supply is running low (<=140), USA prioritizes finishing all 3 Drop Zones before SW saving.
        g_usa = merge_general_config(sweep.GENERAL_PROFILES["superweapon"])
        m_sw = sweep.MAP_PROFILES["superweapon"]
        groups = {"Shared_BaseDefenses", "Shared_WarFactoriesArmsDealers", "Shared_StrategyBuildings", "Shared_AltMoneyBuildings", "Shared_Superweapons"}
        eco = EconomyManager(g_usa, m_sw, groups, "win_sw", "free-v3")
        notes: list[str] = []
        ctx = {
            "status": {
                "hasCaptureUpgrade": True,
                "commandCenterHpPct": 100.0,
                "powerProduction": 40,
                "powerConsumption": 20,
                "hasSufficientPower": True,
            },
            "frame": 11000,
            "cash": 2800,
            "initial_cash": 13000,
            "supply_income": 25000,
            "home_supply_boxes": 100,
            "cc_cnt": 1,
            "cc_hp_pct": 100.0,
            "builder_cnt": 2,
            "idle_builders": 2,
            "harvester_cnt": 2,
            "army_cnt": 10,
            "mobile_combat_cnt": 10,
            "ground_siege_cnt": 0,
            "all_structs": {
                "SupW_AmericaCommandCenter": 1,
                "SupW_AmericaPowerPlant": 4,
                "SupW_AmericaSupplyCenter": 1,
                "SupW_AmericaBarracks": 1,
                "SupW_AmericaWarFactory": 1,
                "SupW_AmericaStrategyCenter": 1,
                "SupW_AmericaPatriotBattery": 3,
                "SupW_AmericaFireBase": 1,
                "SupW_AmericaSupplyDropZone": 2,
            },
            "done_structs": {
                "SupW_AmericaCommandCenter": 1,
                "SupW_AmericaPowerPlant": 4,
                "SupW_AmericaSupplyCenter": 1,
                "SupW_AmericaBarracks": 1,
                "SupW_AmericaWarFactory": 1,
                "SupW_AmericaStrategyCenter": 1,
                "SupW_AmericaPatriotBattery": 3,
                "SupW_AmericaFireBase": 1,
                "SupW_AmericaSupplyDropZone": 2,
            },
            "army_tmpls": {},
            "garrisoned_inf_cnt": 0,
            "ungarrisoned_inf": 0,
            "has_core_defenses": True,
            "wave_u": 0,
            "base_anchor": (920.0, 474.0),
            "emergency_reserve": 0,
            "save_reserve": 0,
            "note": notes.append,
        }
        act_alt3 = eco.maybe_core_infra(ctx)
        self.assertIsNotNone(act_alt3)
        self.assertEqual(act_alt3["template"], "SupW_AmericaSupplyDropZone")
        self.assertEqual(ctx["save_reserve"], g_usa["altMoneyCost"])

        # 2. Mid-game GLA recovery with both SupplyStash and Barracks lost rebuilds SupplyStash first
        # and rotates offsets if rax_1 ever fails repeatedly.
        g_gla = merge_general_config(sweep.GENERAL_PROFILES["demolition"])
        eco_gla = EconomyManager(g_gla, m_sw, groups, "win_sw", "free-v3")
        gla_ctx = {
            **ctx,
            "frame": 18000,
            "cash": 2300,
            "builder_cnt": 4,
            "idle_builders": 4,
            "all_structs": {"Demo_GLACommandCenter": 1},
            "done_structs": {"Demo_GLACommandCenter": 1},
        }
        rec_act = eco_gla.maybe_core_infra(gla_ctx)
        self.assertIsNotNone(rec_act)
        self.assertEqual(rec_act["template"], "Demo_GLASupplyStash")

        # Offset rotation on consecutive failed rax_1 builds during opening.
        eco_rot = EconomyManager(g_gla, m_sw, groups, "win_sw", "free-v3")
        o_ctx = {**gla_ctx, "frame": 300}
        a1 = eco_rot.maybe_core_infra(o_ctx)
        o_ctx["frame"] = 700
        o_ctx["cash"] = 2300
        o_ctx["idle_builders"] = 2
        a2 = eco_rot.maybe_core_infra(o_ctx)
        self.assertIsNotNone(a1)
        self.assertIsNotNone(a2)
        self.assertNotEqual(a1["pos"], a2["pos"])

    def test_superweapon_bypasses_minor_cooldown_and_airfield_rotates_offsets(self) -> None:
        from ap_bot.air_powers import AirAndPowersManager
        from ap_bot.config import merge_general_config

        g = merge_general_config(sweep.GENERAL_PROFILES["superweapon"])
        m = sweep.MAP_PROFILES["superweapon"]
        ap = AirAndPowersManager(g, m, "superweapon", {"Shared_AirFields", "Shared_BaseDefenses", "Shared_WarFactoriesArmsDealers"}, "win_sw")
        notes: list[str] = []

        # Minor power fired 30 frames ago must NOT block a ready Superweapon targeting an enemy SW!
        ap.last_power_frame = 29970
        vis = [
            {"objectId": 10, "template": "SupW_AmericaPatriotBattery", "x": 2307.0, "y": 2100.0, "hpPct": 50.0, "shroud": "clear", "isSuperweapon": False, "isDefense": True, "isProducer": False, "countsForVictory": False},
            {"objectId": 278, "template": "SupW_AmericaParticleCannonUplink", "x": 2339.0, "y": 2191.0, "hpPct": 100.0, "shroud": "clear", "isSuperweapon": True, "isDefense": False, "isProducer": False, "countsForVictory": True},
        ]
        p_ctx = {
            "frame": 30000,
            "ready_powers": {"SupW_SuperweaponParticleUplinkCannon", "SuperweaponA10ThunderboltMissileStrike"},
            "visible_enemy": vis,
            "note": notes.append,
        }
        sw_act = ap.maybe_fire_offensive_power(p_ctx)
        self.assertIsNotNone(sw_act)
        self.assertEqual(sw_act["specialPower"], "SupW_SuperweaponParticleUplinkCannon")
        self.assertEqual(sw_act["pos"], {"x": 2339.0, "y": 2191.0})
        self.assertEqual(ap.current_sw_target_id, 278)

        # Airfield retries rotate placement offsets instead of retrying (-100, 220) endlessly.
        af_ctx = {
            "frame": 15000,
            "cash": 3000,
            "idle_builders": 2,
            "cc_cnt": 1,
            "army_cnt": 12,
            "has_core_defenses": True,
            "all_structs": {"SupW_AmericaSupplyCenter": 1, "SupW_AmericaWarFactory": 1},
            "done_structs": {"SupW_AmericaSupplyCenter": 1, "SupW_AmericaWarFactory": 1},
            "emergency_reserve": 0,
            "save_reserve": 0,
            "base_anchor": (920.0, 474.0),
            "note": notes.append,
        }
        af1 = ap.maybe_build_airfield(af_ctx)
        af_ctx["frame"] = 15600
        af_ctx["cash"] = 3000
        af_ctx["idle_builders"] = 2
        af2 = ap.maybe_build_airfield(af_ctx)
        self.assertIsNotNone(af1)
        self.assertIsNotNone(af2)
        self.assertNotEqual(af1["pos"], af2["pos"])


if __name__ == "__main__":
    unittest.main()
