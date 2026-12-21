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
    if str(REPO / "build/archipelago/archipelago-worktree") not in sys.path:
        sys.path.insert(0, str(REPO / "build/archipelago/archipelago-worktree"))
    pkg = types.ModuleType("worlds")
    pkg.__path__ = [str(REPO / "vendor/archipelago/overlay/worlds"), str(REPO / "build/archipelago/archipelago-worktree/worlds")]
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

        # Proper combined-arms Hold kit (War Factory + Tanks + Quad Cannon)
        s_hold = FakeState(["Shared War Factories and Arms Dealers", "Shared Tanks", "Shared Machine Gun Vehicles"])
        self.assertTrue(self.v2.hold_access(world, self.bundle, "tank", route, s_hold))
        self.assertFalse(self.v2.win_access(world, self.bundle, "tank", route, s_hold))

        # Win extends Hold with BaseBreaker (Artillery) + MobileDetect (RadarVan) for Stealth
        s_win = FakeState([
            "Shared War Factories and Arms Dealers", "Shared Tanks", "Shared Machine Gun Vehicles",
            "Shared Strategy Buildings", "Shared Artillery", "Shared Miscellaneous Vehicles",
            "Upgrade Radar", "Shared Base Defenses",
        ])
        self.assertTrue(self.v2.win_access(world, self.bundle, "tank", route, s_win))
        self.assertTrue(self.v2.win_access(world, self.bundle, "stealth", route, s_win))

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
        w_eco._locked_reward_policy = self.RewardPolicy(initial_cash=5000, supply_economy_enabled=True, supply_economy_version=2)
        st_cap_only = FakeState([*full_gla, "Capture Building"])
        self.assertEqual(self.v2.explain_mission(w_eco, self.bundle, "tank", route, st_cap_only)["holdEconomyCredit"], 0)
        self.assertEqual(self.v2.explain_mission(w_eco, self.bundle, "nuke", route, st_cap_only)["holdEconomyCredit"], 400)
        st_sy = FakeState([*full_gla, *(["Progressive Supply Income"] * 6), "Capture Building"])
        self.assertEqual(self.v2.explain_mission(w_eco, self.bundle, "nuke", route, st_sy)["holdEconomyCredit"], 1000)
        self.assertEqual(self.v2.explain_mission(w_eco, self.bundle, "superweapon", route, st_sy)["holdEconomyCredit"], 400)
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


if __name__ == "__main__":
    unittest.main()
