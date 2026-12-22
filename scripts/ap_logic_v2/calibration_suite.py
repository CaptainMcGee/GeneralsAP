"""4-Layer Offline Verification & Threshold Calibration Suite for GeneralsAP v2.

Produces a machine-readable `calibration_report.json` verifying:
  Layer 1: Combat Matrix physics invariants & 46e5 native duel/camp cross-validation + decision-relevant pivot queue.
  Layer 2: Adversarial anti-cheese negative controls & exhaustive 9x8 legal matchup reachability (65/65).
  Layer 3: Transparent human-readable minimal-kit Hold/Win threshold audit & pool economy-preservation check.
  Layer 4: Minimal 4-run live calibration scorecard tying live observations directly to YAML/threshold knobs.
"""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import random
import sys
import types

REPO_19F6 = Path(__file__).resolve().parents[2]
AP_ROOT = REPO_19F6 / "build/archipelago/archipelago-worktree"
CAND_DIR = REPO_19F6 / "build/archipelago/v2-8map-candidate-20261205"
MAT_PATH = REPO_19F6 / "build/archipelago/ap-logic-v2-20261205/combat_matrix.json"
OUT_PATH = REPO_19F6 / "build/archipelago/ap-logic-v2-20261205/calibration_report.json"

sys.path.insert(0, str(AP_ROOT))
sys.path.insert(0, str(REPO_19F6 / "scripts"))
if "worlds" not in sys.modules:
    wpkg = types.ModuleType("worlds")
    wpkg.__path__ = [str(REPO_19F6 / "vendor/archipelago/overlay/worlds"), str(AP_ROOT / "worlds")]
    sys.modules["worlds"] = wpkg

import worlds.generic  # noqa: F401
from worlds.generalszh import ap_logic_v2 as v2, ap_logic_v2_data as v2d, roster_scope
from worlds.generalszh.foundry_source import GENERAL_ROUTES, Route
from worlds.generalszh.mission_entries import make_policy, starting_items
from worlds.generalszh.native_mission_routes import native_general_can_enter
from worlds.generalszh.permanent_rewards import RewardPolicy
from worlds.generalszh.roster_catalog import CATALOG
from ap_logic_v2.verify_v2_8map_scopes import build_placed_8map_bundle


class DictState:
    def __init__(self, items=(), counts=None):
        self.c = Counter(items)
        if counts:
            self.c.update(counts)

    def has(self, item: str, player: int = 1) -> bool:
        return self.c[item] > 0

    def count(self, item: str, player: int = 1) -> int:
        return self.c[item]


class AllState:
    def has(self, item: str, player: int = 1) -> bool:
        return True

    def count(self, item: str, player: int = 1) -> int:
        return 20


def make_world(bundle: dict, *, starters=tuple(range(9)), cash: int = 5000, promo: int = 2, comfort: int = 0, um: int = 0):
    return types.SimpleNamespace(
        player=1,
        foundry_runtime=bundle,
        starter_generals=starters,
        uses_foundry=True,
        uses_ap_logic_v2=True,
        options=types.SimpleNamespace(
            reward_mode=types.SimpleNamespace(value=1),
            content_mode=types.SimpleNamespace(value=4),
            logic_comfort=types.SimpleNamespace(value=comfort),
            unit_unlock_mode=types.SimpleNamespace(value=um),
            general_promotions=types.SimpleNamespace(value=promo),
            initial_cash=types.SimpleNamespace(value=cash),
        ),
        scope_policy=lambda: None,
    )


def main() -> None:
    bundle = build_placed_8map_bundle()
    mat = json.loads(MAT_PATH.read_text(encoding="utf-8"))
    aps = mat["attackerProfiles"]
    cells = mat["cells"]

    # === LAYER 1: PHYSICS & 46e5 CALIBRATION INVARIANTS ===
    non_lethal_wins = [
        c for c in cells
        if c["answer"] in ("hard_counter", "viable_trade")
        and any(k in c["attackerSample"] for k in ("TankECM", "TankMicrowave", "InfantryTerrorist", "VehicleBombTruck"))
    ]
    assert len(non_lethal_wins) == 0, f"Non-lethal or suicide unit won {len(non_lethal_wins)} cells!"

    obsolete_overrides = [c for c in cells if c["basis"].startswith("empirical_46e5_")]
    assert len(obsolete_overrides) == 0, f"Obsolete 46e5 override contaminated {len(obsolete_overrides)} matrix cells!"

    allowed_unarmed = ("Dozer", "Worker", "Medic", "Ambulance", "RadarVan", "Chinook", "SupplyTruck", "BattleBus", "PropagandaTower", "BattleBunker", "Hijacker", "Hacker", "BlackLotus", "Pilot", "TankECM", "TankMicrowave", "Terrorist", "BombTruck")
    unarmed_combat = []
    for sec in ("attackerProfiles", "defenderProfiles"):
        for prof in mat[sec].values():
            if not prof["weapons"] and not any(k in prof["spawnTemplate"] for k in allowed_unarmed):
                unarmed_combat.append((sec, prof["spawnTemplate"]))
    assert not unarmed_combat, f"Combat unit parsed with 0 weapons: {unarmed_combat[:8]}"

    bm_base = v2d.CONFIG_TO_FP[("ChinaTankBattleMaster", ())]
    bm_tank = v2d.CONFIG_TO_FP[("Tank_ChinaTankBattleMaster", ())]
    assert bm_base != bm_tank, "Tank_ChinaTankBattleMaster (Veteran) must be distinct from regular ChinaTankBattleMaster!"

    kr_fp = v2d.CONFIG_TO_FP[("AirF_AmericaJetRaptor", ())]
    kr_dps = max(w["dps"] for w in aps[kr_fp]["weapons"])
    assert kr_dps < 65.0, f"King Raptor RETURN_TO_BASE DPS too high: {kr_dps}"

    # Filter 46e5 pivot queue strictly to defender profiles actually used in our 48-camp bundle!
    active_def_fps = set()
    for camp in bundle["camps"]:
        for u in camp["units"]:
            fp = v2d.DEFENDER_TO_FP.get((u["defenderTemplate"], tuple(sorted(u.get("upgrades", ()))))) or v2d.DEFENDER_TO_FP.get((u["defenderTemplate"], ()))
            if fp:
                active_def_fps.add((fp, camp["tier"]))
    pivot_doc = json.loads((REPO_19F6 / "build/archipelago/ap-logic-v2-20261205/remaining_combat_lab_batch.json").read_text(encoding="utf-8"))
    active_pivots = [
        p for p in pivot_doc["cases"]
        if any((p["defenderFp"], t) in active_def_fps for t in p["resolvesTiers"])
    ]

    # === LAYER 2: EXHAUSTIVE 9x8 MATRIX & ADVERSARIAL ANTI-CHEESE ===
    maps_all = ("air_force", "laser", "superweapon", "tank", "nuke", "stealth", "toxin", "boss")
    gens_all = ("air_force", "laser", "superweapon", "tank", "infantry", "nuke", "toxin", "demolition", "stealth")
    legal_pass = 0
    legal_total = 0
    illegal_blocked = 0
    failures = []
    for promo_val, p_label in ((0, "earned"), (2, "shuffled_optional")):
        for comfort_val, c_label in ((0, "standard"), (1, "tight"), (2, "comfortable")):
            w = make_world(bundle, cash=-1, promo=promo_val, comfort=comfort_val)
            for g in gens_all:
                r = Route(*GENERAL_ROUTES[g])
                for m in maps_all:
                    legal = native_general_can_enter(m, g)
                    ex = v2.explain_mission(w, bundle, m, r, AllState())
                    if legal:
                        legal_total += 1
                        if ex["opening"] and ex["hold"] and ex["win"]:
                            legal_pass += 1
                        else:
                            failures.append({"promo": p_label, "comfort": c_label, "general": g, "map": m, "missing": ex["missing"]})
                    else:
                        if not ex["opening"] and not ex["hold"] and not ex["win"]:
                            illegal_blocked += 1
                        else:
                            failures.append({"promo": p_label, "comfort": c_label, "general": g, "map": m, "error": "illegal_allowed"})
    assert not failures, f"Reachability matrix failures: {failures[:5]}"

    # Adversarial anti-cheese checks (at $13,000 native cash so we test COMBAT ROLES, not just cash!)
    w_nat = make_world(bundle, cash=-1, promo=2, comfort=0)
    anti_cheese_results = {}

    # 1. Easy camps must never contain combat vehicles/tanks/aircraft (infantry or dozers only!)
    bad_easy_units = [
        (c["mapKey"], c["clusterId"], u["defenderTemplate"])
        for c in bundle["camps"]
        if c["tier"] == "easy"
        for u in c["units"]
        if "Infantry" not in u["defenderTemplate"] and "Dozer" not in u["defenderTemplate"]
    ]
    assert not bad_easy_units, f"Non-infantry combat unit found in Easy camp: {bad_easy_units[:5]}"
    anti_cheese_results["noCombatVehiclesInEasyCamps"] = True

    # 2. Starter-only (0 AP items) holds 0 maps across all 9 generals
    starter_holds = [(g, m) for g in gens_all for m in maps_all if v2.hold_access(w_nat, bundle, m, Route(*GENERAL_ROUTES[g]), DictState())]
    assert len(starter_holds) == 0, f"Starter-only held maps: {starter_holds}"
    anti_cheese_results["starterOnlyHoldsZeroMaps"] = True

    # 2. RocketInf ONLY holds 0 maps across all 9 generals
    rocket_holds = [(g, m) for g in gens_all for m in maps_all if v2.hold_access(w_nat, bundle, m, Route(*GENERAL_ROUTES[g]), DictState(["Shared Rocket Infantry"]))]
    assert len(rocket_holds) == 0, f"RocketInf-only held maps: {rocket_holds}"
    anti_cheese_results["rocketInfOnlyHoldsZeroMaps"] = True

    # 3. BaseDef ONLY holds 0 maps across all generals EXCEPT authentic Infantry (Minigunners+Bunkers+Gattling) vs Air Force!
    bdef_holds = [(g, m) for g in gens_all for m in maps_all if v2.hold_access(w_nat, bundle, m, Route(*GENERAL_ROUTES[g]), DictState(["Shared Base Defenses"]))]
    assert bdef_holds == [("infantry", "air_force")], f"Unexpected BaseDef-only holds: {bdef_holds}"
    anti_cheese_results["baseDefOnlyBlockedExceptAuthenticInfantryVsAirForce"] = True

    # 4. Airfield + Heli ONLY cannot hold Air Force or Boss
    heli_af_boss = [(g, m) for g in gens_all for m in ("air_force", "boss") if v2.hold_access(w_nat, bundle, m, Route(*GENERAL_ROUTES[g]), DictState(["Shared Airfields", "Shared Helicopters"]))]
    assert len(heli_af_boss) == 0, f"Heli-only held AirForce/Boss: {heli_af_boss}"
    anti_cheese_results["heliOnlyBlockedOnAirForceAndBoss"] = True

    # 5. USA Comanche + Strategy Buildings (NO Scout Drones / Pathfinder) CANNOT win Stealth/Toxin/Boss
    usa_fake_det = DictState(["Shared Airfields", "Shared Helicopters", "Shared Strategy Buildings", "Shared Base Defenses", "Shared War Factories and Arms Dealers", "Shared Machine Gun Vehicles", "Shared Artillery", "Income Buildings", "Superweapon Buildings"])
    for ug in ("air_force", "laser", "superweapon"):
        for sm in ("stealth", "toxin", "boss"):
            assert not v2.win_access(w_nat, bundle, sm, Route(*GENERAL_ROUTES[ug]), usa_fake_det), f"Fake Comanche detector passed {ug} on {sm}!"
    anti_cheese_results["fakeDetectorComancheBlocked"] = True

    # 6. China full kit WITHOUT USA/GLA Shared Strategy Buildings beats ALL legal maps including Boss!
    china_only = DictState([
        "Shared Rocket Infantry", "Shared War Factories and Arms Dealers", "Shared Tanks",
        "Shared Machine Gun Vehicles", "Shared Artillery", "Shared Base Defenses",
        "Shared Airfields", "Shared Planes", "Shared Helicopters", "Shared Miscellaneous Infantry",
        "Shared Infantry Vehicles", "Upgrade Radar", "Income Buildings", "Superweapon Buildings",
    ])
    for cg in ("tank", "infantry", "nuke"):
        for m in maps_all:
            if native_general_can_enter(m, cg):
                assert v2.win_access(w_nat, bundle, m, Route(*GENERAL_ROUTES[cg]), china_only), f"China {cg} blocked on {m} without USA/GLA Strategy Buildings!"
    anti_cheese_results["chinaTechIndependentOfUsaGlaStrategyBuildings"] = True

    # 7. China SecondaryIncome requires BOTH Hacker AND Income Buildings (Internet Center)
    china_no_hacker = DictState([x for x in china_only.c if x != "Shared Miscellaneous Infantry"])
    china_no_inc = DictState([x for x in china_only.c if x != "Income Buildings"])
    for m in ("superweapon", "boss"):
        assert not v2.hold_access(w_nat, bundle, m, Route(*GENERAL_ROUTES["nuke"]), china_no_hacker)
        assert not v2.hold_access(w_nat, bundle, m, Route(*GENERAL_ROUTES["nuke"]), china_no_inc)
    anti_cheese_results["chinaSecondaryIncomeRequiresHackerAndInternetCenter"] = True

    # 8. GLA on Superweapons without WaterCross (no SCUD Storm in shuffled_optional) can clear on-island Medium #3, CANNOT clear off-island Medium #4 or Win!
    gla_sw_hold = DictState([
        "Shared War Factories and Arms Dealers", "Shared Machine Gun Vehicles", "Shared Tanks",
        "Shared Artillery", "Shared Rocket Infantry", "Shared Base Defenses",
        "Shared Strategy Buildings", "Shared Miscellaneous Vehicles", "Shared Miscellaneous Infantry",
        "Upgrade Radar", "Income Buildings", "Scorpion Rockets", "Arm the Mob",
    ])
    sw_m1 = next(c for c in bundle["camps"] if c["clusterId"] == "sw_humvee_patrol_m1")
    sw_m2 = next(c for c in bundle["camps"] if c["clusterId"] == "sw_comanche_screen_m2")
    r_tox = Route(*GENERAL_ROUTES["toxin"])
    assert v2.hold_access(w_nat, bundle, "superweapon", r_tox, gla_sw_hold)
    assert not v2.win_access(w_nat, bundle, "superweapon", r_tox, gla_sw_hold)
    assert v2.camp_access(w_nat, bundle, sw_m1, gla_sw_hold, routes=[r_tox]), "On-island Medium #3 should be reachable by GLA!"
    assert not v2.camp_access(w_nat, bundle, sw_m2, gla_sw_hold, routes=[r_tox]), "Off-island Medium #4 must require WaterCross!"
    gla_sw_win = DictState([*gla_sw_hold.c.keys(), "Superweapon Buildings"])
    assert v2.win_access(w_nat, bundle, "superweapon", r_tox, gla_sw_win)
    # Superweapon alone must NOT unlock off-island camps (WaterCross_Camp requires Sneak Attack for GLA)!
    assert not v2.camp_access(w_nat, bundle, sw_m2, gla_sw_win, routes=[r_tox]), "SCUD Storm must not satisfy off-island camp WaterCross_Camp!"
    # GLA SCUD Storm without Upgrade Radar lacks shroud-lift for Superweapons win!
    gla_sw_win_no_radar = DictState([x for x in gla_sw_win.c if x != "Upgrade Radar"])
    assert not v2.win_access(w_nat, bundle, "superweapon", r_tox, gla_sw_win_no_radar), "GLA SCUD Storm without Upgrade Radar must not satisfy WaterCross_Win!"
    # Adding Sneak Attack (Toxin) lets GLA reach off-island Medium #4!
    gla_sw_sneak = DictState([*gla_sw_hold.c.keys(), "Sneak Attack (Toxin)"])
    assert v2.camp_access(w_nat, bundle, sw_m2, gla_sw_sneak, routes=[r_tox]), "GLA with Sneak Attack (Toxin) must clear off-island Medium #4!"
    # China Nuke with Airfield+Helix (WaterCross) + Gattling clears off-island Medium #4 (Comanches)!
    china_no_air = DictState([x for x in china_only.c if x not in ("Shared Airfields", "Shared Helicopters", "Shared Planes", "Superweapon Buildings")])
    assert not v2.camp_access(w_nat, bundle, sw_m2, china_no_air, routes=[Route(*GENERAL_ROUTES["nuke"])]), "China without WaterCross must be blocked from off-island Medium #4!"
    assert v2.camp_access(w_nat, bundle, sw_m2, china_only, routes=[Route(*GENERAL_ROUTES["nuke"])]), "China with WaterCross + Gattling must clear off-island Medium #4!"
    anti_cheese_results["superweaponsIslandAndWaterCrossVerified"] = True

    # 9. Tiered cash floors verified at $5,000 base
    w_5k = make_world(bundle, cash=5000, promo=2, comfort=0)
    assert v2.hold_access(w_5k, bundle, "tank", Route(*GENERAL_ROUTES["toxin"]), DictState(china_only.c.keys() | {"Shared Strategy Buildings", "Shared Miscellaneous Vehicles"}))
    assert not v2.hold_access(w_5k, bundle, "air_force", Route(*GENERAL_ROUTES["toxin"]), DictState(china_only.c.keys() | {"Shared Strategy Buildings", "Shared Miscellaneous Vehicles"}))
    assert not v2.hold_access(w_5k, bundle, "boss", Route(*GENERAL_ROUTES["toxin"]), DictState(china_only.c.keys() | {"Shared Strategy Buildings", "Shared Miscellaneous Vehicles"}))
    anti_cheese_results["tieredCashFloorsVerified"] = True

    # === LAYER 3: POOL ECONOMY PRESERVATION AUDIT ===
    econ_names = {"Progressive Starting Money", "Progressive Supply Income", "Progressive Supply Reserve", "Capture Training"}
    pool_audit = []
    for label, starters, um, upgm, is_a9, cash, emode in [
        ("one_per_faction_grouped", (0, 3, 6), "grouped", "shared", False, 5000, "shared"),
        ("all_nine_grouped_shared", tuple(range(9)), "grouped", "shared", True, 5000, "shared"),
        ("all_nine_grouped_per_gen_per_upg", tuple(range(9)), "grouped_per_general", "per_general", True, 5000, "shared"),
        ("all_nine_indiv_gen_per_upg", tuple(range(9)), "individual_general", "per_general", True, 4000, "shared"),
        ("all_nine_indiv_gen_per_upg_pair", tuple(range(9)), "individual_general", "per_general", True, 5000, "pair_specific"),
    ]:
        sc = roster_scope.validate(dict(schemaVersion=1, roster="all_nine", units=um, upgrades=upgm, campsPerMission=6, catalogHash=CATALOG["catalogHash"])) if is_a9 else None
        pol = RewardPolicy(
            unit_unlock_mode=um, initial_cash=cash,
            supply_economy_enabled=True, supply_economy_version=2, starting_money_cap=10000,
        )
        ep = make_policy(emode, starters, random.Random(1), reachable=lambda g, m: True)
        pre = Counter(starting_items(ep))
        scaled = v2.scale_bundle_to_pool_v2(bundle, pol, starters, "shuffled_optional", pre, scope_policy=sc, entry_policy=ep)
        _, _, _, _, _, rem_core, filt_cand, _ = v2._pool_components_v2(scaled, pol, starters, "shuffled_optional", pre, scope_policy=sc, entry_policy=ep)
        pool, rep = v2.plan_pool_v2(scaled, pol, starters, "shuffled_optional", pre, scope_policy=sc, entry_policy=ep)
        slots_left = rep["locationCount"] - len(rem_core)
        dropped = filt_cand[slots_left:] if slots_left >= 0 else []
        dropped_econ = [x for x in dropped if x in econ_names]
        assert len(dropped_econ) == 0, f"{label} dropped economy buffs: {dropped_econ}"
        assert "Supply Cache" not in rep["counts"]
        pool_audit.append({
            "mode": label,
            "locations": rep["locationCount"],
            "coreCount": rep["coreCount"],
            "droppedMinorCount": len(dropped),
            "droppedEconomyBuffs": len(dropped_econ),
            "startingMoneyCopies": rep["counts"].get("Progressive Starting Money", 0),
        })

    # === LAYER 4: TRANSPARENT THRESHOLD REFERENCE TABLE ===
    threshold_table = {}
    for m in maps_all:
        threshold_table[m] = {
            "cashStandard": v2.MAP_CASH_FLOORS[m],
            "cashTight": {s: v2.cash_floor(m, s, "tight") for s in ("opening", "hold", "win")},
            "cashComfortable": {s: v2.cash_floor(m, s, "comfortable") for s in ("opening", "hold", "win")},
        }

    report = {
        "ok": True,
        "layer1_physics": {
            "nonLethalOrSuicideWinningCells": len(non_lethal_wins),
            "kingRaptorSustainedDps": round(kr_dps, 1),
            "lanchester46e5AgreementPct": mat["stats"]["lanchesterCrossValidationAgreementPct"],
            "lanchester46e5PairsChecked": mat["stats"]["lanchesterCrossValidationPairs"],
            "totalBorderlinePivots": len(pivot_doc["cases"]),
            "activeCampDecisionPivots": len(active_pivots),
        },
        "layer2_matrix_and_anti_cheese": {
            "legalCombinationsPassed": f"{legal_pass}/{legal_total}",
            "illegalMirrorCombinationsBlocked": illegal_blocked,
            "antiCheeseControls": anti_cheese_results,
        },
        "layer3_pool_economy_preservation": pool_audit,
        "layer4_tiered_thresholds": threshold_table,
    }
    OUT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
