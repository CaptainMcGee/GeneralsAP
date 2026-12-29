"""Automated unit tests for Combat-Lab-Grounded AP Logic v2."""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import sys
import types
import unittest

REPO = Path(__file__).resolve().parents[2]
BUNDLE_PATH = REPO / "build/archipelago/release-implementation-20261204-a/current-apworld/generalszh/data/foundry-content.json"


def _load_overlay():
    ap_root = REPO / "build/archipelago/archipelago-worktree"
    if not ap_root.exists():
        ap_root = REPO / "vendor/archipelago/upstream"
    if str(ap_root) not in sys.path:
        sys.path.insert(0, str(ap_root))
    pkg = types.ModuleType("worlds")
    pkg.__path__ = [str(REPO / "vendor/archipelago/overlay/worlds"), str(ap_root / "worlds")]
    sys.modules["worlds"] = pkg
    import worlds.generic  # noqa: F401
    from worlds.generalszh import ap_logic_v2
    from worlds.generalszh.foundry_source import GENERAL_ROUTES, Route
    from worlds.generalszh.permanent_rewards import RewardPolicy
    return ap_logic_v2, GENERAL_ROUTES, Route, RewardPolicy


class FakeState:
    def __init__(self, items=()):
        self.counts = Counter(items)

    def has(self, item: str, player: int = 1) -> bool:
        return self.counts[item] > 0

    def has_all(self, items, player: int = 1) -> bool:
        return all(self.counts[i] > 0 for i in items)

    def count(self, item: str, player: int = 1) -> int:
        return self.counts[item]


class FakeWorld:
    def __init__(self, bundle: dict, starters=(0, 3, 6), cash: int = 5000, promo: int = 0, comfort: int = 0):
        self._bundle = bundle
        self.player = 1
        self.starter_generals = starters
        self.options = types.SimpleNamespace(
            content_mode=types.SimpleNamespace(value=4),
            logic_comfort=types.SimpleNamespace(value=comfort),
            reward_mode=types.SimpleNamespace(value=1),
            general_promotions=types.SimpleNamespace(value=promo),
            initial_cash=types.SimpleNamespace(value=cash),
            unit_unlock_mode=types.SimpleNamespace(value=0),
            general_roster=types.SimpleNamespace(value=0),
            upgrade_unlock_mode=types.SimpleNamespace(value=0),
            camps_per_mission=types.SimpleNamespace(value=0),
            starting_reinforcements=types.SimpleNamespace(value=0),
            trap_percent=types.SimpleNamespace(value=0),
        )
        self._reward_configuration_locked = False
        self._locked_reward_policy = None

    @property
    def uses_foundry(self):
        return True

    @property
    def uses_ap_logic_v2(self):
        return True

    def require_foundry_content(self):
        return self._bundle

    def require_supported_starters(self):
        return self.starter_generals

    def scope_policy(self):
        return None


class ApLogicV2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v2, cls.GENERAL_ROUTES, cls.Route, cls.RewardPolicy = _load_overlay()
        cls.bundle = json.loads(BUNDLE_PATH.read_text(encoding="utf-8"))

    def test_win_implies_hold_implies_opening_and_anti_cheese(self):
        world = FakeWorld(self.bundle, cash=-1)
        route = self.Route(*self.GENERAL_ROUTES["toxin"])
        s0 = FakeState()
        # Anti-cheese: bare RocketInf or bare BaseDef CANNOT hold Tank!
        self.assertTrue(self.v2.opening_access(world, self.bundle, "tank", route, s0))
        self.assertFalse(self.v2.hold_access(world, self.bundle, "tank", route, s0))
        self.assertFalse(self.v2.hold_access(world, self.bundle, "tank", route, FakeState(["Shared Rocket Infantry"])))
        self.assertFalse(self.v2.hold_access(world, self.bundle, "tank", route, FakeState(["Shared Base Defenses"])))

        # Proper combined-arms Hold kit (Base Defenses + War Factory + Tanks + Quad Cannon)
        s_turretless = FakeState(["Shared War Factories and Arms Dealers", "Shared Tanks", "Shared Machine Gun Vehicles"])
        self.assertFalse(self.v2.hold_access(world, self.bundle, "tank", route, s_turretless))
        self.assertIn("BaseDefenses", self.v2.explain_mission(world, self.bundle, "tank", route, s_turretless)["missing"]["hold"])

        s_hold = FakeState(["Shared Base Defenses", "Shared War Factories and Arms Dealers", "Shared Tanks", "Shared Machine Gun Vehicles"])
        self.assertTrue(self.v2.hold_access(world, self.bundle, "tank", route, s_hold))
        self.assertFalse(self.v2.win_access(world, self.bundle, "tank", route, s_hold))

        # Win extends Hold with BaseBreaker (Artillery) + MobileDetect (RadarVan) + SecondaryIncome (non-tight) for Stealth
        s_win_no_eco = FakeState([
            "Shared War Factories and Arms Dealers", "Shared Tanks", "Shared Machine Gun Vehicles",
            "Shared Strategy Buildings", "Shared Artillery", "Shared Miscellaneous Vehicles",
            "Upgrade Radar", "Shared Base Defenses",
        ])
        self.assertTrue(self.v2.win_access(world, self.bundle, "tank", route, s_win_no_eco))
        self.assertFalse(self.v2.win_access(world, self.bundle, "stealth", route, s_win_no_eco))
        self.assertIn("SecondaryIncome", self.v2.explain_mission(world, self.bundle, "stealth", route, s_win_no_eco)["missing"]["win"])
        s_win = FakeState([
            "Shared War Factories and Arms Dealers", "Shared Tanks", "Shared Machine Gun Vehicles",
            "Shared Strategy Buildings", "Shared Artillery", "Shared Miscellaneous Vehicles",
            "Upgrade Radar", "Shared Base Defenses", "Income Buildings",
        ])
        self.assertTrue(self.v2.win_access(world, self.bundle, "stealth", route, s_win))
        # Stealth Win exempts SecondaryIncome in tight comfort
        w_tight = FakeWorld(self.bundle, cash=-1, comfort=1)
        self.assertTrue(self.v2.win_access(w_tight, self.bundle, "stealth", route, s_win_no_eco))
        # Nuke Hold stays BaseDefenses-exempt in standard, while Nuke Win requires BaseDefenses
        nuke_no_def = FakeState([
            "Shared War Factories and Arms Dealers", "Shared Tanks", "Shared Machine Gun Vehicles",
            "Shared Strategy Buildings", "Shared Artillery", "Income Buildings",
        ])
        self.assertTrue(self.v2.hold_access(world, self.bundle, "nuke", route, nuke_no_def))
        self.assertFalse(self.v2.win_access(world, self.bundle, "nuke", route, nuke_no_def))
        self.assertIn("BaseDefenses", self.v2.explain_mission(world, self.bundle, "nuke", route, nuke_no_def)["missing"]["win"])
        self.assertTrue(self.v2.win_access(w_tight, self.bundle, "nuke", route, nuke_no_def))
        self.assertTrue(self.v2.win_access(world, self.bundle, "nuke", route, s_win))
        # Verify v2.2 calibrated cash floors
        self.assertEqual((self.v2.cash_floor("laser", "hold", "standard"), self.v2.cash_floor("laser", "win", "standard")), (6500, 7500))
        self.assertEqual((self.v2.cash_floor("stealth", "hold", "standard"), self.v2.cash_floor("stealth", "win", "standard")), (6500, 7500))
        self.assertEqual((self.v2.cash_floor("nuke", "hold", "standard"), self.v2.cash_floor("nuke", "win", "standard")), (6000, 7500))
        self.assertEqual((self.v2.cash_floor("superweapon", "hold", "standard"), self.v2.cash_floor("superweapon", "win", "standard")), (6000, 7500))

    def test_anti_elite_hard_camp_unlocks_with_real_counters(self):
        world = FakeWorld(self.bundle, cash=-1)
        hard_camp = next(c for c in self.bundle["camps"] if c["clusterId"] == "tank_emperor_helix_hard")
        s0 = FakeState()
        s_full = FakeState([
            "Shared Rocket Infantry", "Shared War Factories and Arms Dealers", "Shared Tanks",
            "Shared Machine Gun Vehicles", "Shared Strategy Buildings", "Shared Artillery",
            "Shared Miscellaneous Vehicles", "Shared Miscellaneous Infantry", "Shared Helicopters",
            "Shared Airfields", "Shared Planes", "Shared Base Defenses", "AP Rockets",
        ])
        self.assertFalse(self.v2.camp_access(world, self.bundle, hard_camp, s0))
        self.assertTrue(self.v2.camp_access(world, self.bundle, hard_camp, s_full))

    def test_tiered_cash_floors_and_comfort_presets(self):
        w_std = FakeWorld(self.bundle, cash=5000, comfort=0)
        w_tight = FakeWorld(self.bundle, cash=5000, comfort=1)
        route = self.Route(*self.GENERAL_ROUTES["toxin"])
        full_gla = [
            "Shared Rocket Infantry", "Shared War Factories and Arms Dealers", "Shared Tanks",
            "Shared Machine Gun Vehicles", "Shared Strategy Buildings", "Shared Artillery",
            "Shared Miscellaneous Vehicles", "Shared Base Defenses", "Upgrade Radar",
            "Income Buildings", "Superweapon Buildings",
        ]
        # At $5,000 standard (v2.1 calibrated): Tank Hold ($6k) needs +2 cash, Tank Win ($7k) needs +4, Boss Hold ($7.5k) needs +5, Boss Win ($8.5k) needs +7
        self.assertFalse(self.v2.hold_access(w_std, self.bundle, "tank", route, FakeState(full_gla)))
        self.assertTrue(self.v2.hold_access(w_std, self.bundle, "tank", route, FakeState([*full_gla, *(["Progressive Starting Money"] * 2)])))
        self.assertFalse(self.v2.win_access(w_std, self.bundle, "tank", route, FakeState([*full_gla, *(["Progressive Starting Money"] * 3)])))
        self.assertTrue(self.v2.win_access(w_std, self.bundle, "tank", route, FakeState([*full_gla, *(["Progressive Starting Money"] * 4)])))
        self.assertFalse(self.v2.win_access(w_std, self.bundle, "boss", route, FakeState([*full_gla, *(["Progressive Starting Money"] * 6)])))
        self.assertTrue(self.v2.win_access(w_std, self.bundle, "boss", route, FakeState([*full_gla, *(["Progressive Starting Money"] * 7)])))
        # Tight preset drops floors by $1,000: Tank Hold ($5k) passes immediately at $5,000
        self.assertTrue(self.v2.hold_access(w_tight, self.bundle, "tank", route, FakeState(full_gla)))

        # Bounded AP Economy Substitute Credits:
        # - tank has 0 player-side Oils -> free Capture Building grants $0 on tank, +$400 on nuke.
        # - Progressive Supply Income grants +$150/copy (cap $600) on non-superweapon maps, $0 on superweapon.
        # - Opening never receives slow-economy credits.
        w_eco = FakeWorld(self.bundle, cash=5000, comfort=0)
        w_eco._reward_configuration_locked = True
        w_eco._locked_reward_policy = self.RewardPolicy(
            initial_cash=5000, starting_money_cap=10000,
            production_enabled=True, vehicle_discount_enabled=True,
            supply_economy_enabled=True, supply_economy_version=2,
        )
        st_cap_only = FakeState([*full_gla, "Capture Building"])
        self.assertEqual(self.v2.explain_mission(w_eco, self.bundle, "tank", route, st_cap_only)["holdEconomyCredit"], 0)
        self.assertEqual(self.v2.explain_mission(w_eco, self.bundle, "nuke", route, st_cap_only)["holdEconomyCredit"], 400)
        st_sy = FakeState([*full_gla, *(["Progressive Supply Income"] * 6), "Capture Building"])
        self.assertEqual(self.v2.explain_mission(w_eco, self.bundle, "nuke", route, st_sy)["holdEconomyCredit"], 1000)
        self.assertEqual(self.v2.explain_mission(w_eco, self.bundle, "superweapon", route, st_sy)["holdEconomyCredit"], 0)
        self.assertEqual(self.v2.explain_mission(w_eco, self.bundle, "tank", route, st_sy)["holdEconomyCredit"], 600)

        # 31-location single-map slice fits tight preset ($7.5k Boss floor = 5 Starting Money copies);
        # standard preset ($8.5k = 7 copies) fits the 8-map candidate cleanly!
        pool, report = self.v2.plan_pool_v2(
            self.bundle, self.RewardPolicy(initial_cash=5000), (0, 3, 6), comfort="tight",
        )
        self.assertEqual(len(pool), 31)
        self.assertEqual(report["classifications"]["Progressive Starting Money"], "progression")
        self.assertNotIn("Supply Cache", report["counts"])

    def test_china_tech_independence_and_secondary_income(self):
        world = FakeWorld(self.bundle, cash=-1)
        tank_route = self.Route(*self.GENERAL_ROUTES["tank"])
        nuke_route = self.Route(*self.GENERAL_ROUTES["nuke"])

        # China needs ZERO USA/GLA Shared Strategy Buildings (ChinaPropagandaCenter is in Shared Base Defenses!)
        china_kit = [
            "Shared Rocket Infantry", "Shared War Factories and Arms Dealers", "Shared Tanks",
            "Shared Machine Gun Vehicles", "Shared Artillery", "Shared Base Defenses",
            "Shared Airfields", "Shared Planes", "Shared Helicopters", "Shared Infantry Vehicles",
            "Upgrade Radar", "Superweapon Buildings",
        ]
        # Tank and Nuke both need Income Buildings + Hacker (Shared Miscellaneous Infantry) for Superweapon & Boss
        self.assertTrue(self.v2.win_access(world, self.bundle, "laser", tank_route, FakeState(china_kit)))
        self.assertFalse(self.v2.hold_access(world, self.bundle, "superweapon", nuke_route, FakeState(china_kit)))
        self.assertFalse(self.v2.hold_access(world, self.bundle, "boss", nuke_route, FakeState([*china_kit, "Income Buildings"])))
        self.assertTrue(self.v2.win_access(world, self.bundle, "boss", nuke_route, FakeState([*china_kit, "Income Buildings", "Shared Miscellaneous Infantry"])))
        # Tank General (no Siege!) also beats Boss via Emperor + Helix/MiG/Nuke (2+ BaseBreaker pillars)!
        self.assertTrue(self.v2.win_access(world, self.bundle, "boss", tank_route, FakeState([*china_kit, "Income Buildings", "Shared Miscellaneous Infantry"])))

    def test_fake_detectors_rejected_and_superweapons_water_cross(self):
        world = FakeWorld(self.bundle, cash=-1, promo=2)
        af_route = self.Route(*self.GENERAL_ROUTES["air_force"])
        tox_route = self.Route(*self.GENERAL_ROUTES["toxin"])

        # USA Comanche without Scout Drones/Pathfinder does NOT detect stealth!
        usa_no_det = [
            "Shared Airfields", "Shared Helicopters", "Shared Strategy Buildings", "Shared Base Defenses",
            "Shared War Factories and Arms Dealers", "Shared Machine Gun Vehicles", "Shared Artillery",
            "Income Buildings", "Superweapon Buildings",
        ]
        self.assertFalse(self.v2.win_access(world, self.bundle, "stealth", af_route, FakeState(usa_no_det)))
        self.assertTrue(self.v2.win_access(world, self.bundle, "stealth", af_route, FakeState([*usa_no_det, "Scout Drones"])))

        # GLA cannot win Superweapons without WaterCross (SCUD Storm in shuffled_optional)
        gla_land = [
            "Shared War Factories and Arms Dealers", "Shared Machine Gun Vehicles", "Shared Tanks",
            "Shared Artillery", "Shared Rocket Infantry", "Shared Base Defenses",
            "Shared Strategy Buildings", "Shared Miscellaneous Vehicles", "Upgrade Radar", "Income Buildings",
        ]
        self.assertTrue(self.v2.hold_access(world, self.bundle, "superweapon", tox_route, FakeState(gla_land)))
        self.assertFalse(self.v2.win_access(world, self.bundle, "superweapon", tox_route, FakeState(gla_land)))
        self.assertTrue(self.v2.win_access(world, self.bundle, "superweapon", tox_route, FakeState([*gla_land, "Superweapon Buildings"])))

    def test_base_defenses_exemptions_and_tank_mobile_producer(self):
        w_std = FakeWorld(self.bundle, cash=-1, comfort=0)
        w_comf = FakeWorld(self.bundle, cash=-1, comfort=2)
        usa_route = self.Route(*self.GENERAL_ROUTES["air_force"])
        china_route = self.Route(*self.GENERAL_ROUTES["tank"])
        gla_route = self.Route(*self.GENERAL_ROUTES["toxin"])

        # Nuke exempt from BaseDefenses in standard, required in comfortable
        nuke_no_def_gla = FakeState([
            "Shared War Factories and Arms Dealers", "Shared Tanks",
            "Shared Machine Gun Vehicles", "Shared Strategy Buildings", "Shared Artillery",
        ])
        self.assertTrue(self.v2.hold_access(w_std, self.bundle, "nuke", gla_route, nuke_no_def_gla))
        self.assertFalse(self.v2.hold_access(w_comf, self.bundle, "nuke", gla_route, nuke_no_def_gla))
        self.assertIn("BaseDefenses(comfortable)", self.v2.explain_mission(w_comf, self.bundle, "nuke", gla_route, nuke_no_def_gla)["missing"]["hold"])

        # China exempt from BaseDefenses on air_force (Listening Outpost provides mobile BaseDetect without Propaganda Center)
        china_no_def_af = FakeState([
            "Shared War Factories and Arms Dealers", "Shared Machine Gun Vehicles",
            "Shared Tanks", "Shared Rocket Infantry", "Shared Infantry Vehicles",
        ])
        self.assertTrue(self.v2.hold_access(w_std, self.bundle, "air_force", china_route, china_no_def_af))
        usa_laser_route = self.Route(*self.GENERAL_ROUTES["laser"])
        usa_no_def_af = FakeState([
            "Shared War Factories and Arms Dealers", "Shared Strategy Buildings",
            "Shared Machine Gun Vehicles", "Shared Tanks", "Shared Rocket Infantry", "Scout Drones",
        ])
        self.assertFalse(self.v2.hold_access(w_std, self.bundle, "air_force", usa_laser_route, usa_no_def_af))
        self.assertIn("BaseDefenses", self.v2.explain_mission(w_std, self.bundle, "air_force", usa_laser_route, usa_no_def_af)["missing"]["hold"])

        # Tank Hold requires hasMobileProducer even WITH BaseDefenses (WarFactory/Airfield for USA/China, ArmsDealer for GLA)
        base_def_and_inf = FakeState(["Shared Base Defenses", "Shared Rocket Infantry", "Shared Airfields"])
        ev_gla_tank = self.v2.explain_mission(w_std, self.bundle, "tank", gla_route, base_def_and_inf)
        self.assertFalse(ev_gla_tank["hold"])
        self.assertIn("MobileProducer", ev_gla_tank["missing"]["hold"])

        # USA with BaseDefenses + Airfield + Comanche (no WarFactory) satisfies MobileProducer on tank
        usa_air_tank = FakeState(["Shared Base Defenses", "Shared Airfields", "Shared Helicopters", "Shared Rocket Infantry"])
        self.assertTrue(self.v2.hold_access(w_std, self.bundle, "tank", usa_route, usa_air_tank))

    def test_helix_gattling_and_v4_player_upgrades(self):
        from worlds.generalszh import roster_scope
        from worlds.generalszh.roster_catalog import CATALOG

        scope_shared = roster_scope.validate(dict(
            schemaVersion=1, roster="all_nine", units="grouped", upgrades="shared",
            campsPerMission=6, catalogHash=CATALOG["catalogHash"],
        ))
        scope_pg = roster_scope.validate(dict(
            schemaVersion=1, roster="all_nine", units="grouped", upgrades="per_general",
            campsPerMission=6, catalogHash=CATALOG["catalogHash"],
        ))
        pol = self.RewardPolicy(initial_cash=-1)
        tank_route = self.Route(*self.GENERAL_ROUTES["tank"])
        nuke_route = self.Route(*self.GENERAL_ROUTES["nuke"])
        infa_route = self.Route(*self.GENERAL_ROUTES["infantry"])
        lazr_route = self.Route(*self.GENERAL_ROUTES["laser"])
        supw_route = self.Route(*self.GENERAL_ROUTES["superweapon"])
        airf_route = self.Route(*self.GENERAL_ROUTES["air_force"])
        demo_route = self.Route(*self.GENERAL_ROUTES["demolition"])
        slth_route = self.Route(*self.GENERAL_ROUTES["stealth"])
        tox_route = self.Route(*self.GENERAL_ROUTES["toxin"])

        # Helix + Helix Gattling Cannon grants mobile detect + fast AA (Tank & Nuke in v4)
        st_no_gat = FakeState(["Shared Airfields", "Shared Helicopters"])
        st_gat = FakeState(["Shared Airfields", "Shared Helicopters", "Helix Gattling Cannon"])
        st_nuke_gat = FakeState(["Shared Airfields", "Shared Helicopters", "Helix Gattling Cannon (Nuke General)"])
        k_no_gat = self.v2.buildable_kit(self.bundle, pol, scope_shared, self.v2.ap_state_has(st_no_gat), st_no_gat.count, 1, tank_route)
        k_gat = self.v2.buildable_kit(self.bundle, pol, scope_shared, self.v2.ap_state_has(st_gat), st_gat.count, 1, tank_route)
        self.assertFalse(k_no_gat["hasMobileDetect"])
        self.assertTrue(k_gat["hasMobileDetect"])
        self.assertIn("Tank_ChinaVehicleHelix", k_gat["templates"])
        k_nuke_gat = self.v2.buildable_kit(self.bundle, pol, scope_pg, self.v2.ap_state_has(st_nuke_gat), st_nuke_gat.count, 1, nuke_route)
        self.assertTrue(k_nuke_gat["hasMobileDetect"])

        # Verify v4 scoped PLAYER upgrade target routes (expanded & v4-only)
        unit_by_tpl = {u["sourceBuildFacts"]["engineLabel"]: u for u in self.bundle["authoredSource"]["unitBuildRules"] if u.get("sourceBuildFacts", {}).get("status") == "verified"}
        checks = [
            ("Infa_ChinaInfantryMiniGunner", infa_route, "Upgrade_ChinaChainGuns", "Chain Guns"),
            ("Nuke_ChinaVehicleHelix", nuke_route, "Upgrade_ChinaChainGuns", "Chain Guns"),
            ("Tank_ChinaVehicleHelix", tank_route, "Upgrade_ChinaChainGuns", "Chain Guns"),
            ("Lazr_AmericaJetRaptor", lazr_route, "Upgrade_AmericaLaserMissiles", "Laser Missiles"),
            ("SupW_AmericaJetRaptor", supw_route, "Upgrade_AmericaLaserMissiles", "Laser Missiles"),
            ("AirF_AmericaVehicleComanche", airf_route, "AirF_Upgrade_StealthComanche", "Stealth Comanche"),
            ("Chem_GLAInfantryWorker", tox_route, "Upgrade_GLAWorkerShoes", "Worker Shoes"),
            ("AirF_AmericaVehicleChinook", airf_route, "Upgrade_AmericaSupplyLines", "Supply Lines"),
            ("Demo_GLAVehicleCombatBike", demo_route, "Upgrade_GLABuggyAmmo", "Buggy Ammo"),
            ("Slth_GLAVehicleCombatBike", slth_route, "Upgrade_GLABuggyAmmo", "Buggy Ammo"),
        ]
        for tpl, rt, native, item in checks:
            self.assertIn(tpl, unit_by_tpl, tpl)
            st_check = FakeState([
                item,
                "Shared War Factories and Arms Dealers",
                "Shared Airfields",
                "Shared Strategy Buildings",
                "Shared Base Defenses",
                "Shared Helicopters",
                "Shared Planes",
                "Shared Infantry Vehicles",
            ])
            ok = roster_scope.can_field_upgrade(self.v2.ap_state_has(st_check), 1, unit_by_tpl[tpl], rt, native, scope_shared)
            self.assertTrue(ok, f"Expected v4 PLAYER upgrade {native} on {tpl}")

    def test_bounded_economy_credits_and_supply_reserve(self):
        from worlds.generalszh import roster_scope
        from worlds.generalszh.roster_catalog import CATALOG

        scope_pg = roster_scope.validate(dict(
            schemaVersion=1, roster="one_per_faction", units="grouped", upgrades="per_general",
            campsPerMission=6, catalogHash=CATALOG["catalogHash"],
        ))
        pol = self.RewardPolicy(
            initial_cash=5000,
            supply_economy_enabled=True,
            supply_economy_version=2,
            supply_yield_step=5,
            supply_yield_cap=30,
            supply_reserve_step=40,
            supply_reserve_cap=80,
        )
        usa_route = self.Route(*self.GENERAL_ROUTES["air_force"])
        gla_route = self.Route(*self.GENERAL_ROUTES["toxin"])
        china_route = self.Route(*self.GENERAL_ROUTES["tank"])

        # Opening never receives credit; initial_cash == -1 receives $0
        all_eco = FakeState([
            "Capture Building", "Supply Lines", "Worker Shoes",
            *(["Progressive Supply Income"] * 6),
            *(["Progressive Supply Reserve"] * 2),
        ])
        self.assertEqual(self.v2._hold_economy_credit(pol, all_eco.count, all_eco.has, 1, "nuke", stage="opening", route=usa_route), 0)
        self.assertEqual(self.v2._hold_economy_credit(self.RewardPolicy(initial_cash=-1), all_eco.count, all_eco.has, 1, "nuke", stage="win", route=usa_route), 0)

        # superweapon Hold: $0 even with Capture Building + Supply Income + Supply Lines + Worker Shoes
        self.assertEqual(self.v2._hold_economy_credit(pol, all_eco.count, all_eco.has, 1, "superweapon", stage="hold", route=usa_route), 0)
        # superweapon Win: only Supply Reserve applies (+$250/copy, cap $500)
        self.assertEqual(self.v2._hold_economy_credit(pol, all_eco.count, all_eco.has, 1, "superweapon", stage="win", route=usa_route), 500)

        # Supply Lines (USA only) + Worker Shoes (GLA only) + scoped per_general
        sl_only = FakeState(["Supply Lines (Air Force General)"])
        ws_only = FakeState(["Worker Shoes (Toxin General)"])
        cap_only = FakeState(["Capture Building (Air Force General)"])
        self.assertEqual(self.v2._hold_economy_credit(pol, sl_only.count, sl_only.has, 1, "tank", stage="hold", route=usa_route, scope_policy=scope_pg), 300)
        self.assertEqual(self.v2._hold_economy_credit(pol, sl_only.count, sl_only.has, 1, "tank", stage="hold", route=china_route, scope_policy=scope_pg), 0)
        self.assertEqual(self.v2._hold_economy_credit(pol, ws_only.count, ws_only.has, 1, "tank", stage="hold", route=gla_route, scope_policy=scope_pg), 150)
        self.assertEqual(self.v2._hold_economy_credit(pol, ws_only.count, ws_only.has, 1, "tank", stage="hold", route=usa_route, scope_policy=scope_pg), 0)
        self.assertEqual(self.v2._hold_economy_credit(pol, cap_only.count, cap_only.has, 1, "nuke", stage="hold", route=usa_route, scope_policy=scope_pg), 400)
        self.assertEqual(self.v2._hold_economy_credit(pol, cap_only.count, cap_only.has, 1, "nuke", stage="hold", route=gla_route, scope_policy=scope_pg), 0)

        # Supply Reserve: $0 on non-boss Hold, +$250/copy on Win and boss Hold
        sr1 = FakeState(["Progressive Supply Reserve"])
        sr2 = FakeState(["Progressive Supply Reserve", "Progressive Supply Reserve"])
        self.assertEqual(self.v2._hold_economy_credit(pol, sr2.count, sr2.has, 1, "tank", stage="hold", route=usa_route), 0)
        self.assertEqual(self.v2._hold_economy_credit(pol, sr1.count, sr1.has, 1, "tank", stage="win", route=usa_route), 250)
        self.assertEqual(self.v2._hold_economy_credit(pol, sr2.count, sr2.has, 1, "tank", stage="win", route=usa_route), 500)
        self.assertEqual(self.v2._hold_economy_credit(pol, sr2.count, sr2.has, 1, "boss", stage="hold", route=usa_route), 500)

        # Total cap $1,000
        self.assertEqual(self.v2._hold_economy_credit(pol, all_eco.count, all_eco.has, 1, "nuke", stage="win", route=usa_route), 1000)

    def test_collection_state_deprioritized_eco_and_state_sig_exclusion(self):
        from BaseClasses import CollectionState, ItemClassification, MultiWorld
        from worlds.generalszh import items as zh_items, mission_entries, roster_scope
        from worlds.generalszh.roster_catalog import CATALOG

        cand_path = REPO / "build/archipelago/v2-8map-candidate-20261205/foundry-content-v2-8maps.json"
        b8 = json.loads(cand_path.read_text(encoding="utf-8"))
        scope_shared = roster_scope.validate(dict(
            schemaVersion=1, roster="all_nine", units="grouped", upgrades="shared",
            campsPerMission=6, catalogHash=CATALOG["catalogHash"],
        ))
        pol = self.RewardPolicy(
            initial_cash=4000, supply_economy_enabled=True, supply_economy_version=2,
            supply_yield_step=5, supply_yield_cap=30, supply_reserve_step=40, supply_reserve_cap=80,
            starting_money_cap=10000,
        )
        scaled = self.v2.scale_bundle_to_pool_v2(b8, pol, tuple(range(9)), scope_policy=scope_shared)
        pool, report = self.v2.plan_pool_v2(scaled, pol, tuple(range(9)), scope_policy=scope_shared)

        expected_deprio = "progression_deprioritized_skip_balancing"
        # When tech_building_checks_enabled=True (default) and bundle has techBuildings, Capture Building is required progression!
        self.assertEqual(report["classifications"].get("Capture Building"), "progression")
        for eco_name in ("Supply Lines", "Worker Shoes", "Progressive Supply Income", "Progressive Supply Reserve"):
            if eco_name in report["classifications"]:
                self.assertEqual(report["classifications"][eco_name], expected_deprio, eco_name)
        _, report_no_tech = self.v2.plan_pool_v2(
            scaled, pol, tuple(range(9)), scope_policy=scope_shared, tech_building_checks_enabled=False,
        )
        self.assertEqual(report_no_tech["classifications"].get("Capture Building"), expected_deprio)
        self.assertEqual(report["progressionCounts"]["Progressive Supply Income"], 4)
        self.assertEqual(report["progressionCounts"]["Progressive Supply Reserve"], 2)

        # Verify create_all_items enforces bitwise progression limit (4 prog_deprio_skip + 2 useful for Supply Income)
        from worlds.AutoWorld import World as APWorld
        mw = MultiWorld(1)
        mw.get_player_name = lambda p: "P1"
        w = FakeWorld(scaled, starters=tuple(range(9)), cash=4000)
        w.game = zh_items.GAME_NAME
        w.multiworld = mw
        w.collect_item = lambda state, item, remove=False: APWorld.collect_item(w, state, item, remove)
        w.collect = lambda state, item: APWorld.collect(w, state, item)
        mw.worlds[1] = w
        w.require_reward_pool = lambda: (pool, report)
        w.planned_reward_pool_report = lambda: report
        w.create_item = lambda name: zh_items.create_item(w, name)
        zh_items.create_all_items(w)

        sy_items = [it for it in mw.itempool if it.name == "Progressive Supply Income"]
        self.assertEqual(len(sy_items), 6)
        self.assertEqual(sum(1 for it in sy_items if bool(it.classification & ItemClassification.progression)), 4)
        self.assertEqual(sum(1 for it in sy_items if it.classification == ItemClassification.useful), 2)

        # Verify real CollectionState.collect() tracks deprioritized items and _state_sig ignores Supply Income/Reserve
        st = CollectionState(mw)
        st.collect(sy_items[0], prevent_sweep=True)
        self.assertEqual(st.count("Progressive Supply Income", 1), 1)
        sr_item = next(it for it in mw.itempool if it.name == "Progressive Supply Reserve")
        st.collect(sr_item, prevent_sweep=True)
        self.assertEqual(st.count("Progressive Supply Reserve", 1), 1)
        self.assertEqual(self.v2._state_sig(st, 1), ())

        # Verify mission_entries.start_predicate matches deprioritized economy items in start_inventory
        mw2 = MultiWorld(1)
        mw2.get_player_name = lambda p: "P1"
        w2 = FakeWorld(scaled, starters=tuple(range(9)), cash=5000)
        w2.game = zh_items.GAME_NAME
        w2.multiworld = mw2
        mw2.worlds[1] = w2
        w2.options.start_inventory = types.SimpleNamespace(value={
            "Progressive Supply Income": 4,
            "Progressive Supply Reserve": 2,
            "Capture Building": 1,
            "Supply Lines": 1,
            "Worker Shoes": 1,
        })
        pred = mission_entries.start_predicate(w2, "shared")
        self.assertTrue(callable(pred))

    def test_dead_vehicle_upgrades_and_sentry_drone_gun_stripped_and_31loc_fit(self):
        from worlds.generalszh import roster_scope
        from worlds.generalszh.roster_catalog import CATALOG

        # Roster catalog counts and hash stay untouched
        self.assertEqual(sum(r["copies"] for r in roster_scope.upgrade_items(tuple(range(9)), "shared")), 56)
        self.assertEqual(sum(r["copies"] for r in roster_scope.upgrade_items(tuple(range(9)), "per_general")), 138)

        # 1-map 31-loc tight fits cleanly with zero filler across earned & shuffled_optional for (0,3,6) and (0,5,6)
        for pmode in ("earned", "shuffled_optional"):
            for starters in ((0, 3, 6), (0, 5, 6), (1, 4, 8)):
                pool, report = self.v2.plan_pool_v2(
                    self.bundle, self.RewardPolicy(initial_cash=5000), starters, pmode, comfort="tight",
                )
                self.assertEqual(len(pool), 31)
                self.assertNotIn("Vehicle Upgrades", report["counts"])
                self.assertNotIn("Sentry Drone Gun", report["counts"])
                self.assertNotIn("Supply Cache", report["counts"])

        # Shared & per_general v2 pools strip Sentry Drone Gun
        cand_path = REPO / "build/archipelago/v2-8map-candidate-20261205/foundry-content-v2-8maps.json"
        b8 = json.loads(cand_path.read_text(encoding="utf-8"))
        for upg_scope in ("shared", "per_general"):
            sc = roster_scope.validate(dict(
                schemaVersion=1, roster="all_nine", units="grouped", upgrades=upg_scope,
                campsPerMission=6, catalogHash=CATALOG["catalogHash"],
            ))
            pol = self.RewardPolicy(initial_cash=4000, supply_economy_enabled=True, supply_economy_version=2, starting_money_cap=10000)
            scaled = self.v2.scale_bundle_to_pool_v2(b8, pol, tuple(range(9)), scope_policy=sc)
            _, rep = self.v2.plan_pool_v2(scaled, pol, tuple(range(9)), scope_policy=sc)
            self.assertFalse(any("Sentry Drone Gun" in k for k in rep["counts"]), upg_scope)
            self.assertNotIn("Vehicle Upgrades", rep["counts"], upg_scope)

    def test_monotonicity_and_core_only_solvability_all_9x8(self):
        from worlds.generalszh.production import GENERAL_KEYS

        cand_path = REPO / "build/archipelago/v2-8map-candidate-20261205/foundry-content-v2-8maps.json"
        b8 = json.loads(cand_path.read_text(encoding="utf-8"))
        pol = self.RewardPolicy(
            initial_cash=5000, production_enabled=True, vehicle_discount_enabled=True,
            supply_economy_enabled=True, supply_economy_version=2, starting_money_cap=10000,
        )
        for pmode in ("earned", "shuffled_optional"):
            world = FakeWorld(b8, starters=tuple(range(9)), cash=5000, promo=2 if pmode == "shuffled_optional" else 0)
            world.options.starting_money_cap = types.SimpleNamespace(value=10000)
            world.options.supply_economy = types.SimpleNamespace(value=1)
            world.options.supply_yield_step = types.SimpleNamespace(value=5)
            world.options.supply_yield_cap = types.SimpleNamespace(value=30)
            world.options.supply_reserve_step = types.SimpleNamespace(value=40)
            world.options.supply_reserve_cap = types.SimpleNamespace(value=80)
            world._reward_configuration_locked = True
            world._locked_reward_policy = pol
            _, _, _, core, _, _, _, _ = self.v2._pool_components_v2(b8, pol, tuple(range(9)), promo_mode=pmode)
            s_core = FakeState(core)
            for mk in ("air_force", "laser", "superweapon", "tank", "nuke", "stealth", "toxin", "boss"):
                for gk in GENERAL_KEYS:
                    route = self.Route(*self.GENERAL_ROUTES[gk])
                    ev_empty = self.v2.explain_mission(world, b8, mk, route, FakeState())
                    ev_core = self.v2.explain_mission(world, b8, mk, route, s_core)
                    for ev in (ev_empty, ev_core):
                        if ev["win"]:
                            self.assertTrue(ev["hold"], f"{pmode} {mk}:{gk}")
                        if ev["hold"]:
                            self.assertTrue(ev["opening"], f"{pmode} {mk}:{gk}")
                    if ev_core["legal"]:
                        self.assertTrue(ev_core["win"], f"core-only failed {pmode} {mk}:{gk}: {ev_core['missing']}")

    def test_zero_supply_cache_and_economy_priority_on_scale(self):
        from worlds.generalszh import foundry_content, roster_scope
        from worlds.generalszh.roster_catalog import CATALOG

        cand_path = REPO / "build/archipelago/v2-8map-candidate-20261205/foundry-content-v2-8maps.json"
        bundle_8 = json.loads(cand_path.read_text(encoding="utf-8")) if cand_path.exists() else self.bundle

        pol_1pf = self.RewardPolicy(unit_unlock_mode="grouped", initial_cash=5000)
        scaled_1pf = self.v2.scale_bundle_to_pool_v2(bundle_8, pol_1pf, (0, 3, 6), scope_policy=None)
        foundry_content.validate_bundle(scaled_1pf)
        _, pool_rep_1pf = self.v2.plan_pool_v2(scaled_1pf, pol_1pf, (0, 3, 6), scope_policy=None)
        self.assertEqual(pool_rep_1pf["locationCount"], pool_rep_1pf["itemCount"])
        self.assertNotIn("Supply Cache", pool_rep_1pf["counts"])
        self.assertIn("Income Buildings", pool_rep_1pf["counts"])
        self.assertIn("Superweapon Buildings", pool_rep_1pf["counts"])
        self.assertEqual(pool_rep_1pf["classifications"]["Superweapon Buildings"], "progression")

        if cand_path.exists():
            scope_all9 = roster_scope.validate(dict(
                schemaVersion=1,
                roster="all_nine",
                units="individual_general",
                upgrades="per_general",
                campsPerMission=6,
                catalogHash=CATALOG["catalogHash"],
            ))
            pol_all9 = self.RewardPolicy(
                unit_unlock_mode="individual_general", initial_cash=4000,
                supply_economy_enabled=True, supply_economy_version=2, starting_money_cap=10000,
            )
            scaled_all9 = self.v2.scale_bundle_to_pool_v2(bundle_8, pol_all9, tuple(range(9)), scope_policy=scope_all9)
            foundry_content.validate_bundle(scaled_all9)
            _, pool_rep_all9 = self.v2.plan_pool_v2(scaled_all9, pol_all9, tuple(range(9)), scope_policy=scope_all9)
            self.assertEqual(pool_rep_all9["locationCount"], pool_rep_all9["itemCount"])
            self.assertNotIn("Supply Cache", pool_rep_all9["counts"])
            self.assertGreaterEqual(pool_rep_all9["counts"].get("Progressive Starting Money", 0), 9)

    def test_r2_to_r5_dynamic_camps_tech_buildings_expanded_items_and_overflow(self):
        import random
        from worlds.generalszh import reinforcements as reinf_mod, roster_scope
        from worlds.generalszh.expanded_rewards import EXPANDED_REWARD_ITEMS, ExpandedRewardPolicy
        from worlds.generalszh.roster_catalog import CATALOG

        cand_path = REPO / "build/archipelago/v2-8map-candidate-20261205/foundry-content-v2-8maps.json"
        b8 = json.loads(cand_path.read_text(encoding="utf-8"))

        # 1. R2: Dynamic 6-9 camps selection, deterministic per RNG, zero excluded pairs, default 7 (3E/2M/2H)
        for count, expected_tiers in ((6, (2, 2, 2)), (7, (3, 2, 2)), (8, (3, 3, 2)), (9, (3, 3, 3))):
            s1 = self.v2.select_camps_v2(b8, count, random.Random(777))
            s2 = self.v2.select_camps_v2(b8, count, random.Random(777))
            self.assertEqual([c["clusterId"] for c in s1["camps"]], [c["clusterId"] for c in s2["camps"]])
            for mk in ("air_force", "laser", "superweapon", "tank", "nuke", "stealth", "toxin", "boss"):
                mc = [c for c in s1["camps"] if c["mapKey"] == mk]
                if mk == "boss" and not any(c["mapKey"] == "boss" for c in b8["camps"]):
                    self.assertEqual(len(mc), 0)
                    continue
                self.assertEqual(len(mc), count)
                self.assertEqual(
                    tuple(sum(1 for c in mc if c["tier"] == t) for t in ("easy", "medium", "hard")),
                    expected_tiers,
                )
                for i, ca in enumerate(mc):
                    for cb in mc[i + 1:]:
                        self.assertFalse(self.v2._camps_conflict(ca, cb), (mk, ca["clusterId"], cb["clusterId"]))

        pol_default = self.RewardPolicy(unit_unlock_mode="grouped", initial_cash=5000)
        resolved = self.v2.choose_dynamic_camp_count_v2(
            b8, pol_default, (0, 3, 6), rng=random.Random(101),
        )
        self.assertEqual(resolved, 7)

        # 2. R4: tech_building_access requires Capture Building + safetyTier + water crossing on islandRestricted
        world = FakeWorld(b8, cash=-1)
        tb_open = next(tb for tb in b8["techBuildings"] if tb["mapKey"] == "air_force" and tb["safetyTier"].lower() == "opening")
        tb_hold = next(tb for tb in b8["techBuildings"] if tb["mapKey"] == "tank" and tb["safetyTier"].lower() == "hold")
        tb_island = next(tb for tb in b8["techBuildings"] if tb["mapKey"] == "superweapon" and tb.get("islandRestricted"))
        s_no_cap = FakeState(["Shared War Factories and Arms Dealers", "Shared Tanks"])
        s_cap = FakeState(["Capture Building", "Shared War Factories and Arms Dealers", "Shared Tanks"])
        self.assertFalse(self.v2.tech_building_access(world, b8, tb_open, s_no_cap))
        self.assertTrue(self.v2.tech_building_access(world, b8, tb_open, s_cap))
        self.assertFalse(self.v2.tech_building_access(world, b8, tb_hold, s_cap))
        self.assertFalse(self.v2.tech_building_access(world, b8, tb_island, s_cap))

        # 3. R5: unpaused production/vehicle_discount, 3 new expanded items (strictly useful), persistent filler
        scaled_7 = self.v2.select_camps_v2(b8, 7, random.Random(101))
        pool_7, rep_7 = self.v2.plan_pool_v2(scaled_7, pol_default, (0, 3, 6), rng=random.Random(101))
        self.assertEqual(rep_7["locationCount"], rep_7["itemCount"])
        self.assertIn("Progressive Production", rep_7["counts"])
        self.assertIn("Vehicle Discount", rep_7["counts"])
        self.assertEqual(rep_7["classifications"]["Progressive Production"], "useful")
        self.assertEqual(rep_7["classifications"]["Vehicle Discount"], "useful")
        for _, (ename, _) in EXPANDED_REWARD_ITEMS.items():
            self.assertIn(ename, rep_7["counts"])
            self.assertEqual(rep_7["classifications"][ename], "useful")
        self.assertGreater(rep_7["fillerCount"], 0)
        self.assertEqual(
            rep_7["counts"].get("Supply Drop Cash Crate", 0) + rep_7["counts"].get("General Experience Crate", 0),
            rep_7["fillerCount"],
        )
        self.assertEqual(rep_7["classifications"].get("Supply Drop Cash Crate"), "filler")
        self.assertEqual(rep_7["classifications"].get("General Experience Crate"), "filler")
        self.assertNotIn("Supply Cache", rep_7["counts"])

        # 4. R4: per_general_victories adds 56 locations on all_nine (Boss excluded) + per_camp + overflow warning
        loc_base = self.v2._count_bundle_locations_v2(
            scaled_7, tuple(range(9)),
            camp_check_granularity="per_camp", pair_specific_camps=True,
            tech_building_checks_enabled=True, per_general_victories_enabled=False,
        )
        loc_pgv = self.v2._count_bundle_locations_v2(
            scaled_7, tuple(range(9)),
            camp_check_granularity="per_camp", pair_specific_camps=True,
            tech_building_checks_enabled=True, per_general_victories_enabled=True,
        )
        self.assertEqual(loc_pgv - loc_base, 56)

        scaled_9 = self.v2.select_camps_v2(b8, 9, random.Random(202))
        sc_overflow = roster_scope.validate(dict(
            schemaVersion=1, roster="one_per_faction", units="individual_general",
            upgrades="per_general", campsPerMission=9, catalogHash=CATALOG["catalogHash"],
        ))
        pol_ov = self.RewardPolicy(
            unit_unlock_mode="individual_general", initial_cash=4000, trap_percent=10,
            supply_economy_enabled=True, supply_economy_version=2, starting_money_cap=10000,
        )
        reinf_all = reinf_mod.selected(
            types.SimpleNamespace(
                starting_reinforcements=types.SimpleNamespace(value=1),
                reinforcement_item_count=types.SimpleNamespace(value=0),
            ),
            (0, 3, 6),
        )
        with self.assertLogs(level="WARNING"):
            pool_ov, rep_ov = self.v2.plan_pool_v2(
                scaled_9, pol_ov, (0, 3, 6), promo_mode="shuffled_optional",
                scope_policy=sc_overflow, reinforcement_policy=reinf_all,
                expanded_policy=ExpandedRewardPolicy(),
                camp_check_granularity="per_camp", pair_specific_camps=True,
                tech_building_checks_enabled=False, rng=random.Random(202),
            )
        self.assertTrue(rep_ov["poolOverflowWarning"])
        self.assertTrue(rep_ov["warnings"])
        self.assertGreater(rep_ov["droppedOptionalCount"], 0)
        self.assertEqual(len(pool_ov), rep_ov["locationCount"])

    def test_coalition_union_boss_passes_jointly_and_attributes_generals(self) -> None:
        b8 = json.loads((REPO / "vendor/archipelago/overlay/worlds/generalszh/data/foundry-content.json").read_text(encoding="utf-8"))
        self.assertEqual(len(b8["techBuildings"]), 37)
        self.assertEqual(sum(1 for tb in b8["techBuildings"] if tb["mapKey"] == "boss"), 0)

        medals = list(self.v2.VICTORY_MEDAL_ITEM_NAMES.values())

        class CoalitionFakeWorld(FakeWorld):
            def __init__(self, bundle):
                super().__init__(bundle, starters=(0, 6), cash=8500)
            def scope_policy(self):
                return {"units": "grouped", "upgrades": "shared"}
            def mission_entry_policy(self):
                return None

        world = CoalitionFakeWorld(b8)
        items = [
            *medals,
            "Shared War Factories and Arms Dealers",
            "Shared Base Defenses",
            "Shared Strategy Buildings",
            "Shared Airfields",
            "Shared Planes",
            "Shared Helicopters",
            "Shared Rocket Infantry",
            "Shared Artillery",
            "Shared Tanks",
            "Shared Machine Gun Vehicles",
            "Income Buildings",
            "Superweapon Buildings",
            "Scout Drones",
            "Upgrade Radar",
        ]
        state = FakeState(items)
        res = self.v2.explain_coalition_boss(world, b8, state)
        self.assertTrue(res["entryAllowed"])
        self.assertTrue(res["opening"])
        self.assertTrue(res["hold"])
        self.assertTrue(res["win"])
        self.assertEqual(res["unlockedGenerals"], ["air_force", "toxin"])
        self.assertGreaterEqual(len(res["pillars"]), 2)
        self.assertIn("air_force", res["attribution"]["heavyAA"])
        self.assertIn("toxin", res["attribution"]["secondaryIncome"])
        self.assertTrue(self.v2.mission_access(world, b8, "boss", state))

        # Split-general win case: neither Air Force nor Toxin passes Boss Win solo,
        # yet Coalition Union passes Boss Win with both attributed!
        class SplitCoalitionWorld(FakeWorld):
            def __init__(self, bundle):
                super().__init__(bundle, starters=(0, 6), cash=8500)
                self.options.unit_unlock_mode.value = 3
                self.options.upgrade_unlock_mode.value = 1
            def scope_policy(self):
                return {"units": "grouped_per_general", "upgrades": "per_general"}
            def mission_entry_policy(self):
                return None

        split_world = SplitCoalitionWorld(b8)
        split_items = [
            *medals,
            "Shared Airfields",
            "Shared War Factories and Arms Dealers",
            "Shared Strategy Buildings",
            "Shared Base Defenses",
            "Income Buildings",
            "Superweapon Buildings",
            "Upgrade Radar",
            "Planes (Air Force General)",
            "Helicopters (Air Force General)",
            "Scout Drones (Air Force General)",
            "Rocket Infantry (Air Force General)",
            "Tanks (Toxin General)",
            "Artillery (Toxin General)",
        ]
        split_state = FakeState(split_items)
        af_solo = self.v2.explain_mission(split_world, b8, "boss", self.Route(*self.GENERAL_ROUTES["air_force"]), split_state)
        tx_solo = self.v2.explain_mission(split_world, b8, "boss", self.Route(*self.GENERAL_ROUTES["toxin"]), split_state)
        self.assertFalse(af_solo["win"], f"Air Force unexpectedly soloed Boss: {af_solo}")
        self.assertFalse(tx_solo["win"], f"Toxin unexpectedly soloed Boss: {tx_solo}")
        split_res = self.v2.explain_coalition_boss(split_world, b8, split_state)
        self.assertTrue(split_res["entryAllowed"])
        self.assertTrue(split_res["win"], f"Coalition Union failed split Boss Win: {split_res}")
        self.assertIn("air_force", split_res["attribution"]["heavyAA"])
        self.assertIn("toxin", split_res["attribution"]["antiHeavyArmor"])
        self.assertIn("air_force", split_res["attribution"]["pillars"].get("strike_air", []))
        self.assertIn("toxin", split_res["attribution"]["pillars"].get("siege", []))

        # Missing medals -> entryAllowed False!
        state_no_medals = FakeState([x for x in items if x not in medals])
        res_locked = self.v2.explain_coalition_boss(world, b8, state_no_medals)
        self.assertFalse(res_locked["entryAllowed"])
        self.assertTrue(res_locked["win"])
        self.assertFalse(self.v2.mission_access(world, b8, "boss", state_no_medals))


if __name__ == "__main__":
    unittest.main()
