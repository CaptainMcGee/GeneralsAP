"""Combat-Lab-Grounded Archipelago Logic v2 for Command & Conquer Generals: Zero Hour.

Architecture:
  1. Camp defender counters use the INI + 46e5 Canonical Combat Matrix (including AP Free Upgrades).
  2. Mission Opening / Hold / Win use transparent, player-readable same-general Capability Bundles
     plus tiered starting-cash floors (standard / tight / comfortable presets).
  3. Automatic progression/useful AP item classification & zero-filler pool scaling across
     1-map or 8-map bundles and all 6 roster/unit/research scopes.
"""
from __future__ import annotations

from collections import Counter
from itertools import combinations, product
import logging
import random as _py_random
from typing import TYPE_CHECKING

from .ap_logic_v2_data import ATTACKER_META, CONFIG_TO_FP, DEFENDER_TO_FP, MAP_PROFILES, WINNING_CELLS
from .constants import MAIN_MAP_KEYS, MAP_SLOTS, VICTORY_MEDAL_ITEM_NAMES
from .expanded_rewards import EXPANDED_REWARD_ITEMS, ExpandedRewardPolicy
from .filler_rewards import FILLER_ITEMS
from .foundry_source import GENERAL_ROUTES, Route, general_key
from .free_upgrades import can_field_upgrade
from .item_groups import ITEM_BINDINGS
from .native_mission_routes import native_general_can_enter
from .permanent_rewards import (
    PAUSED_REWARD_FAMILIES,
    RETIRED_REWARD_FAMILIES,
    REWARD_ITEMS,
    TRAP_ITEMS,
    RewardPolicy,
    current_world_economy,
    require_runtime,
)
from .production import GENERAL_KEYS, validate_starter_generals
from .promotions import promotion_mode, referenced_promotion_items
from .reward_access import state_has as ap_state_has, unit_access as make_unit_access

if TYPE_CHECKING:
    from .world import GeneralsZHWorld

# Exact INI-verified mobile StealthDetectorUpdate units (excludes Comanche, Helix, BattleDrone, KingRaptor solo!)
MOBILE_DETECTOR_KEYWORDS = (
    "RadarVan",
    "SentryDrone",
    "Pathfinder",
    "ListeningOutpost",
    "TroopCrawler",
    "BlackLotus",
)
SCOUT_DRONE_CARRIER_KEYWORDS = ("Humvee", "Avenger", "Crusader", "Paladin", "Tomahawk", "Microwave", "Medic")

SIEGE_KEYWORDS = (
    "VehicleTomahawk",
    "VehicleNukeLauncher",
    "VehicleInfernoCannon",
    "VehicleScudLauncher",
    "VehicleRocketBuggy",
)
DURABLE_ANTI_ARMOR_KEYWORDS = (
    "TankCrusader",
    "TankPaladin",
    "TankBattleMaster",
    "TankOverlord",
    "TankEmperor",
    "TankScorpion",
    "TankMarauder",
    "VehicleRocketBuggy",
    "VehicleListeningOutpost",
)
HEAVY_ANTI_ARMOR_KEYWORDS = (
    "TankOverlord",
    "TankEmperor",
    "TankPaladin",
    "TankCrusader",
    "TankBattleMaster",
    "TankMarauder",
    "VehicleRocketBuggy",
    "VehicleTomahawk",
    "VehicleNukeLauncher",
    "VehicleInfernoCannon",
    "VehicleScudLauncher",
    "VehicleListeningOutpost",
)
ANTI_INF_LIGHT_KEYWORDS = (
    "VehicleHumvee",
    "InfantryPathfinder",
    "VehicleComanche",
    "TankGattling",
    "TankDragon",
    "InfantryMiniGunner",
    "VehicleHelix",
    "JetMIG",
    "VehicleInfernoCannon",
    "VehicleQuadCannon",
    "VehicleToxinTruck",
    "VehicleTechnical",
    "VehicleRocketBuggy",
    "InfantryAngryMob",
)
LIGHT_AA_KEYWORDS = (
    "TankAvenger",
    "InfantryMissileDefender",
    "TankGattling",
    "InfantryMiniGunner",
    "InfantryTankHunter",
    "VehicleListeningOutpost",
    "VehicleQuadCannon",
    "InfantryTunnelDefender",
    "JetRaptor",
    "JetMIG",
)
FAST_HITSCAN_AA_KEYWORDS = (
    "TankAvenger",
    "TankGattling",
    "InfantryMiniGunner",
    "VehicleQuadCannon",
    "VehicleListeningOutpost",
    "AirF_AmericaJetRaptor",
)
ANTI_ARTY_MOBILE_KEYWORDS = (
    "VehicleHumvee",
    "TankCrusader",
    "TankPaladin",
    "TankBattleMaster",
    "TankGattling",
    "VehicleQuadCannon",
    "TankScorpion",
    "TankMarauder",
    "VehicleCombatBike",
    "VehicleTechnical",
    "VehicleListeningOutpost",
    "VehicleComanche",
    "VehicleHelix",
    "JetRaptor",
    "JetMIG",
    "JetAurora",
    "JetStealthFighter",
    "VehicleTomahawk",
    "VehicleRocketBuggy",
    "VehicleScudLauncher",
    "VehicleNukeLauncher",
    "VehicleInfernoCannon",
)
ROCKET_INF_KEYWORDS = ("InfantryMissileDefender", "InfantryTankHunter", "InfantryTunnelDefender")
HELI_KEYWORDS = ("VehicleComanche", "VehicleHelix")
PLANE_KEYWORDS = ("JetRaptor", "JetAurora", "JetStealthFighter", "JetMIG")
NON_LETHAL_OR_SUICIDE_KEYWORDS = (
    "TankECM",
    "TankMicrowave",
    "InfantryTerrorist",
    "VehicleBombTruck",
    "VehicleDozer",
    "InfantryWorker",
    "VehicleSupplyTruck",
    "VehicleChinook",
    "VehicleMedic",
    "VehicleAmbulance",
    "InfantryHacker",
)

# Tiered starting-cash floors (`standard` preset).
# Retail Normal starts at $13,000; AP `initial_cash` overrides lower starting banks and auto-promotes
# the needed Progressive Starting Money copies into progression!
# v2.2 Pre-Playtest Calibration (2026-12-28, grounded in 189-run v3 + 189-run Wave C1 matrices):
# - laser 6000/7000 -> 6500/7500 (5/27 v3, 3/27 c1, 14.0-14.3m avg loss, $9.4k med peak wave, 1 player-side Oil).
# - stealth 6000/7000 -> 6500/7500 + SecondaryIncome Win (non-tight) (2/27 v3, 0/27 c1, >=15m late attrition).
# - nuke 6000/7000 -> 6000/7500 + BaseDefenses Win (Hold stays BaseDefenses-exempt; 27/27 v3 & 25/27 c1 home supply dry).
# - superweapon 6500/7500 -> 6000/7500 (25/27 v3, 23/27 c1 turtle outlier, 4 Oils; Win stays $7500 + WaterCross + SecondaryIncome).
# - toxin (6000/7000), air_force (6500/7500), tank (6000/7000), boss (7500/8500) unchanged (max_required_cash == 8500).
MAP_CASH_FLOORS: dict[str, dict[str, int]] = {
    "tank": {"opening": 3500, "hold": 6000, "win": 7000},
    "air_force": {"opening": 3500, "hold": 6500, "win": 7500},
    "laser": {"opening": 3500, "hold": 6500, "win": 7500},
    "stealth": {"opening": 3500, "hold": 6500, "win": 7500},
    "toxin": {"opening": 3500, "hold": 6000, "win": 7000},
    "nuke": {"opening": 3500, "hold": 6000, "win": 7500},
    "superweapon": {"opening": 3500, "hold": 6000, "win": 7500},
    "boss": {"opening": 3500, "hold": 7500, "win": 8500},
}
# Verified player-side Oil Derrick counts within 1500u of baseAnchor (from 864-run v2.1 telemetry).
PLAYER_SIDE_OIL_COUNTS: dict[str, int] = {
    "air_force": 2,
    "laser": 1,
    "superweapon": 4,
    "tank": 0,
    "nuke": 4,
    "stealth": 4,
    "toxin": 2,
    "boss": 4,
}
HOLD_ECONOMY_CREDIT_CAP = 1000
SUPPLY_YIELD_HOLD_CREDIT_PER_COPY = 150
SUPPLY_YIELD_HOLD_CREDIT_MAX = 600
FREE_CAPTURE_OIL_HOLD_CREDIT = 400
SUPPLY_LINES_HOLD_CREDIT = 300
WORKER_SHOES_HOLD_CREDIT = 150
SUPPLY_RESERVE_WIN_CREDIT_PER_COPY = 250
SUPPLY_RESERVE_WIN_CREDIT_MAX = 500
ECONOMY_CREDIT_UPGRADE_NAMES = frozenset({"Capture Building", "Supply Lines", "Worker Shoes"})
_V2_EXCLUDED_UPGRADE_FAMILIES = frozenset({"Upgrade_AmericaSentryDroneGun"})
_V2_EXCLUDED_UPGRADE_NAMES = frozenset({"Sentry Drone Gun"})
_STATE_SIG_EXCLUDED = frozenset({
    "Victory",
    "Progressive Starting Money",
    "Progressive Supply Income",
    "Progressive Supply Reserve",
    "Progressive Production",
    "Infantry Discount",
    "Vehicle Discount",
    "Aircraft Discount",
    "Capture Training",
    "Extra Starting Dozer / Worker",
    "Secondary Income Boost",
    "Superweapon & General Power Cooldown Reduction",
    "Supply Drop Cash Crate",
    "General Experience Crate",
})

TIER_QUOTAS_BY_COUNT: dict[int, dict[str, int]] = {
    6: {"easy": 2, "medium": 2, "hard": 2},
    7: {"easy": 3, "medium": 2, "hard": 2},
    8: {"easy": 3, "medium": 3, "hard": 2},
    9: {"easy": 3, "medium": 3, "hard": 3},
}
COMFORT_NAMES = ("standard", "tight", "comfortable")
COMFORT_CASH_DELTA = {"standard": 0, "tight": -1000, "comfortable": 1500}

# Transformative Free Upgrades that directly unlock upgraded combat profiles or mobile detection
PROGRESSION_UPGRADE_NAMES = frozenset({
    "TOW Missiles",
    "Flashbangs",
    "Rocket Pods",
    "Laser Missiles",
    "Countermeasures",
    "Composite Armor",
    "Scout Drones",
    "Scorpion Rockets",
    "Anthrax Beta",
    "AP Rockets",
    "AP Bullets",
    "Buggy Ammo",
    "Arm the Mob",
    "Black Napalm",
    "Chain Guns",
    "Uranium Shells",
    "Autoloader",
    "Overlord Gattling Cannon",
    "Helix Gattling Cannon",
})

# GLA Sneak Attack exception: required progression even in shuffled_optional so GLA can cross water to Superweapons' off-island camps!
GLA_SNEAK_ATTACK_ITEM: dict[str, str] = {
    "toxin": "Sneak Attack (Toxin)",
    "demolition": "Sneak Attack (Demolition)",
    "stealth": "Sneak Attack (Stealth)",
}

_KNOWN_SCIENCES_BY_GEN: dict[str, tuple[str, ...]] = {
    "air_force": ("SCIENCE_Pathfinder",),
    "laser": ("SCIENCE_Pathfinder", "SCIENCE_StealthFighter"),
    "superweapon": ("SCIENCE_Pathfinder", "SCIENCE_StealthFighter"),
    "infantry": ("SCIENCE_NukeLauncher",),
    "toxin": ("SCIENCE_MarauderTank", "SCIENCE_ScudLauncher", "SCIENCE_SneakAttack"),
    "demolition": ("SCIENCE_MarauderTank", "SCIENCE_ScudLauncher", "SCIENCE_SneakAttack"),
    "stealth": ("SCIENCE_SneakAttack",),
}

# Pre-index upgraded profiles by template so buildable_kit never scans all CONFIG_TO_FP keys!
_UPGRADED_BY_TPL: dict[str, list[tuple[tuple[str, ...], str]]] = {}
for (_tpl, _upgs), _fp in CONFIG_TO_FP.items():
    if _upgs:
        _UPGRADED_BY_TPL.setdefault(_tpl, []).append((_upgs, _fp))

_SOURCE_UNIT_INDEX: dict[str, dict[str, list[dict]]] = {}
_KIT_CACHE: dict[tuple, dict] = {}


def _units_for_faction(bundle: dict, faction: str) -> list[dict]:
    sh = bundle["sourceHash"]
    by_fac = _SOURCE_UNIT_INDEX.get(sh)
    if by_fac is None:
        by_fac = {}
        for u in bundle["authoredSource"]["unitBuildRules"]:
            if u.get("sourceBuildFacts", {}).get("status") == "verified":
                by_fac.setdefault(u.get("faction", ""), []).append(u)
        _SOURCE_UNIT_INDEX[sh] = by_fac
    return by_fac.get(faction, ())


def selected(world) -> bool:
    return getattr(getattr(getattr(world, "options", None), "content_mode", None), "value", 0) == 4


def comfort_mode(world) -> str:
    val = getattr(getattr(getattr(world, "options", None), "logic_comfort", None), "value", 0)
    if isinstance(val, str) and val in COMFORT_CASH_DELTA:
        return val
    if isinstance(val, int) and 0 <= val < len(COMFORT_NAMES):
        return COMFORT_NAMES[val]
    return "standard"


def cash_floor(map_key: str, stage: str, comfort: str = "standard") -> int:
    base = MAP_CASH_FLOORS[map_key][stage]
    delta = COMFORT_CASH_DELTA.get(comfort, 0)
    if stage == "opening":
        return 3500
    return max(3500, base + delta)


def max_required_cash(comfort: str = "standard", map_keys=None) -> int:
    keys = tuple(map_keys) if map_keys is not None else tuple(MAP_CASH_FLOORS.keys())
    return max(cash_floor(mk, "win", comfort) for mk in keys)


def _route_general_key(route: Route) -> str | None:
    return next(
        (k for k in GENERAL_KEYS if GENERAL_ROUTES[k][0] == route.faction and general_key(GENERAL_ROUTES[k][1]) == general_key(route.general)),
        None,
    )


def _effective_cash(policy: RewardPolicy | None, count_fn, player: int) -> int:
    if policy is None or policy.initial_cash == -1:
        return 13000  # Verified retail Normal starting cash across all 8 Challenge maps
    copies = count_fn(REWARD_ITEMS["starting_money"][0], player) if count_fn else 0
    return policy.initial_cash + policy.benefit("starting_money", copies)


def _hold_economy_credit(
    policy: RewardPolicy | None,
    count_fn,
    has_fn,
    player: int,
    map_key: str,
    *,
    stage: str = "hold",
    route: Route | None = None,
    scope_policy: dict | None = None,
) -> int:
    """Bounded Hold/Win cash substitute credit for empirically verified AP economy items.

    - Never applied to `opening` (only `hold` / `win`), and $0 when `initial_cash == -1`.
    - `superweapon` Hold receives $0 slow-economy credit (fixes Capture Building leak).
    - Non-`superweapon` Hold & Win (capped at $1,000 total):
      - `Progressive Supply Income`: +$150/copy (cap $600, up to 4 copies).
      - `Capture Building` (scoped): +$400 when `PLAYER_SIDE_OIL_COUNTS[map_key] >= 2`.
      - `Supply Lines` (USA only, scoped): +$300.
      - `Worker Shoes` (GLA only, scoped): +$150.
    - `Progressive Supply Reserve`: $0 on non-boss Hold, +$250/copy (cap $500) on Win & boss Hold.
    """
    if stage == "opening" or policy is None or policy.initial_cash == -1:
        return 0
    from .roster_scope import route_has

    scoped_has = route_has(has_fn, scope_policy, route) if has_fn is not None and route is not None else has_fn
    credit = 0
    if map_key != "superweapon":
        if count_fn is not None:
            max_sy = policy.copy_count("supply_yield")
            if max_sy > 0:
                sy_copies = min(int(count_fn(REWARD_ITEMS["supply_yield"][0], player)), max_sy)
                if sy_copies > 0:
                    credit += min(SUPPLY_YIELD_HOLD_CREDIT_MAX, sy_copies * SUPPLY_YIELD_HOLD_CREDIT_PER_COPY)
        if PLAYER_SIDE_OIL_COUNTS.get(map_key, 0) >= 2 and scoped_has is not None:
            if scoped_has("Capture Building", player):
                credit += FREE_CAPTURE_OIL_HOLD_CREDIT
        if route is not None and route.faction == "USA" and scoped_has is not None:
            if scoped_has("Supply Lines", player):
                credit += SUPPLY_LINES_HOLD_CREDIT
        elif route is not None and route.faction == "GLA" and scoped_has is not None:
            if scoped_has("Worker Shoes", player):
                credit += WORKER_SHOES_HOLD_CREDIT
    if (stage == "win" or map_key == "boss") and count_fn is not None:
        max_sr = policy.copy_count("supply_reserve")
        if max_sr > 0:
            sr_copies = min(int(count_fn(REWARD_ITEMS["supply_reserve"][0], player)), max_sr)
            if sr_copies > 0:
                credit += min(SUPPLY_RESERVE_WIN_CREDIT_MAX, sr_copies * SUPPLY_RESERVE_WIN_CREDIT_PER_COPY)
    return min(HOLD_ECONOMY_CREDIT_CAP, credit)


def buildable_kit(
    bundle: dict,
    policy: RewardPolicy | None,
    scope_policy: dict | None,
    has_fn,
    count_fn,
    player: int,
    route: Route,
    *,
    allow_earned_science: bool = False,
    promo_mode: str = "earned",
    state_cache_key=None,
) -> dict:
    """Compute canonical combat profiles & INI-verified tactical capabilities `route` can legally field."""
    gen = _route_general_key(route)
    if not gen:
        return {
            "fps": frozenset(),
            "templates": frozenset(),
            "hasLethalUnit": False,
            "hasAntiArmorHold": False,
            "hasAntiHeavyArmor": False,
            "hasAntiInfLight": False,
            "hasLightAA": False,
            "hasHeavyAA": False,
            "hasAntiArty": False,
            "hasBaseDetect": False,
            "hasMobileDetect": False,
            "hasBaseDefenses": False,
            "hasMobileProducer": False,
            "hasTechTier": False,
            "hasSecondaryIncome": False,
            "hasWaterCross": False,
            "hasWaterCrossCamp": False,
            "baseBreakerPillars": frozenset(),
        }

    def sci_has(science: str) -> bool:
        if promo_mode == "earned":
            return allow_earned_science
        if promo_mode == "shuffled":
            return bool(route.native_science_has and route.native_science_has(science))
        return False  # shuffled_optional keeps unit-unlock promotions strictly useful/non-required

    use_cache = state_cache_key is not None and route.abstract_group_can_field is None
    ckey = None
    if use_cache:
        sci_sig = (
            tuple(bool(route.native_science_has and route.native_science_has(s)) for s in _KNOWN_SCIENCES_BY_GEN.get(gen, ()))
            if promo_mode == "shuffled"
            else None
        )
        scope_sig = tuple(sorted(scope_policy.items())) if isinstance(scope_policy, dict) else scope_policy
        ckey = (
            bundle["sourceHash"],
            gen,
            route.yaml_mode,
            allow_earned_science,
            promo_mode,
            policy.unit_unlock_mode if policy else "grouped",
            scope_sig,
            sci_sig,
            state_cache_key,
        )
        cached = _KIT_CACHE.get(ckey)
        if cached is not None:
            return cached

    eval_route = Route(route.faction, route.general, route.yaml_mode, route.abstract_group_can_field, sci_has)
    can_field = make_unit_access(bundle, policy, scope_policy)
    from .individual_unit_catalog import ATTACHMENT_ROOTS
    from .roster_scope import route_has

    scoped_has = route_has(has_fn, scope_policy, eval_route)
    fps: set[str] = set()
    templates: set[str] = set()
    aa_unit_types: set[str] = set()
    has_lethal = False
    has_durable_aa_armor = False
    has_heavy_aa_armor = False
    has_anti_inf = False
    has_fast_aa = False
    has_anti_arty = False
    has_mobile_detect = False
    has_rocket_inf = False
    has_humvee = False
    has_battle_bus = False
    has_heli = False
    has_planes = False
    has_hacker = False
    has_siege = False
    has_heavy_body = False
    has_strike_air_unit = False

    for unit in _units_for_faction(bundle, eval_route.faction):
        tpl = unit["sourceBuildFacts"]["engineLabel"]
        # Skip attachment pseudo-units (e.g. ChinaTankOverlordGattlingCannon): in-game free-upgrade modes block
        # buying Overlord addons via Vehicle Upgrades; real Overlord/Emperor units check can_field_upgrade() below!
        if tpl in ATTACHMENT_ROOTS:
            continue
        if not can_field(has_fn, player, unit, eval_route):
            continue
        templates.add(tpl)

        if "Hacker" in tpl:
            has_hacker = True
            continue

        # Combat matrix fingerprints (base + unlocked AP Free Upgrades)
        base_fp = CONFIG_TO_FP.get((tpl, ()))
        if base_fp:
            fps.add(base_fp)
        unlocked_upgs: set[str] = set()
        for cfg_upgs, u_fp in _UPGRADED_BY_TPL.get(tpl, ()):
            if all(
                can_field_upgrade(has_fn, player, unit, eval_route, nu, scope_policy=scope_policy, count=count_fn, unit_access=can_field)
                for nu in cfg_upgs
            ):
                fps.add(u_fp)
                unlocked_upgs.update(cfg_upgs)

        if not any(k in tpl for k in NON_LETHAL_OR_SUICIDE_KEYWORDS) and base_fp is not None:
            has_lethal = True

        # Exact INI-verified mobile stealth detection (NO Comanche, NO Helix, NO BattleDrone, NO KingRaptor solo!)
        if any(k in tpl for k in MOBILE_DETECTOR_KEYWORDS):
            has_mobile_detect = True
        if eval_route.faction == "USA" and any(k in tpl for k in SCOUT_DRONE_CARRIER_KEYWORDS):
            if can_field_upgrade(has_fn, player, unit, eval_route, "Upgrade_AmericaScoutDrone", scope_policy=scope_policy, count=count_fn, unit_access=can_field):
                has_mobile_detect = True
        if ("TankOverlord" in tpl or "TankEmperor" in tpl) and (
            "Upgrade_ChinaOverlordGattlingCannon" in unlocked_upgs
            or can_field_upgrade(has_fn, player, unit, eval_route, "Upgrade_ChinaOverlordGattlingCannon", scope_policy=scope_policy, count=count_fn, unit_access=can_field)
        ):
            has_mobile_detect = True
            has_fast_aa = True
            aa_unit_types.add("OverlordGattling")
        if "VehicleHelix" in tpl and (
            "Upgrade_ChinaHelixGattlingCannon" in unlocked_upgs
            or can_field_upgrade(has_fn, player, unit, eval_route, "Upgrade_ChinaHelixGattlingCannon", scope_policy=scope_policy, count=count_fn, unit_access=can_field)
        ):
            has_mobile_detect = True
            has_fast_aa = True
            aa_unit_types.add("HelixGattling")

        # Combined-arms role detection
        if any(k in tpl for k in ROCKET_INF_KEYWORDS):
            has_rocket_inf = True
        if "VehicleHumvee" in tpl:
            has_humvee = True
            if "Upgrade_AmericaTOWMissile" in unlocked_upgs:
                has_durable_aa_armor = True
                has_heavy_aa_armor = True
                aa_unit_types.add("HumveeTOW")
        if "VehicleBattleBus" in tpl:
            has_battle_bus = True
        if any(k in tpl for k in HELI_KEYWORDS):
            has_heli = True
        if any(k in tpl for k in PLANE_KEYWORDS):
            has_planes = True

        if any(k in tpl for k in DURABLE_ANTI_ARMOR_KEYWORDS):
            has_durable_aa_armor = True
        if any(k in tpl for k in HEAVY_ANTI_ARMOR_KEYWORDS):
            has_heavy_aa_armor = True
        if "TankScorpion" in tpl and "Upgrade_GLAScorpionRocket" in unlocked_upgs:
            has_heavy_aa_armor = True
        if any(k in tpl for k in ANTI_INF_LIGHT_KEYWORDS):
            has_anti_inf = True
        if "InfantryRanger" in tpl and "Upgrade_AmericaRangerFlashBangGrenade" in unlocked_upgs:
            has_anti_inf = True
        if any(k in tpl for k in LIGHT_AA_KEYWORDS):
            aa_unit_types.add(tpl.split("_")[-1])
        if any(k in tpl for k in FAST_HITSCAN_AA_KEYWORDS):
            has_fast_aa = True
        if any(k in tpl for k in ANTI_ARTY_MOBILE_KEYWORDS):
            has_anti_arty = True

        # Base-Breaker components
        if any(k in tpl for k in SIEGE_KEYWORDS):
            has_siege = True
        if any(k in tpl for k in ("TankOverlord", "TankEmperor", "TankPaladin", "Lazr_AmericaTankCrusader", "TankMarauder", "VehicleBattleBus")):
            has_heavy_body = True
        if "InfantryAngryMob" in tpl and "Upgrade_GLAArmTheMob" in unlocked_upgs:
            has_heavy_body = True
        if "TankBattleMaster" in tpl and (
            "Upgrade_ChinaUraniumShells" in unlocked_upgs or "Tank_Upgrade_ChinaTankAutoLoader" in unlocked_upgs
        ):
            has_heavy_body = True
        if any(k in tpl for k in ("JetAurora", "JetStealthFighter", "AirF_AmericaJetRaptor", "VehicleHelix", "Nuke_ChinaJetMIG")):
            has_strike_air_unit = True
        if "VehicleComanche" in tpl and ("Upgrade_ComancheRocketPods" in unlocked_upgs or "AirF_" in tpl):
            has_strike_air_unit = True
        if "JetMIG" in tpl and (
            "Upgrade_ChinaBlackNapalm" in unlocked_upgs
            or can_field_upgrade(has_fn, player, unit, eval_route, "Upgrade_ChinaBlackNapalm", scope_policy=scope_policy, count=count_fn, unit_access=can_field)
        ):
            has_strike_air_unit = True

    has_base_def = bool(scoped_has("Shared_BaseDefenses", player))
    has_war_factory = bool(scoped_has("Shared_WarFactoriesArmsDealers", player))
    has_airfield = bool(scoped_has("Shared_AirFields", player))
    has_income_bldg = bool(scoped_has("Shared_AltMoneyBuildings", player))
    has_superweapon_bldg = bool(scoped_has("Shared_Superweapons", player))
    has_radar_upgrade = bool(scoped_has("Upgrade_Radar", player))

    # Retail INIZH.big producer prerequisites:
    # - ChinaPropagandaCenter lives inside Shared_BaseDefenses and requires ChinaWarFactory.
    # - AmericaStrategyCenter lives inside Shared_StrategyBuildings and requires AmericaWarFactory OR AmericaAirfield.
    # - GLAPalace lives inside Shared_StrategyBuildings and requires GLAArmsDealer.
    if eval_route.faction == "China":
        has_tech = has_base_def and has_war_factory
        # China SecondaryIncome requires BOTH Internet Center (Income Buildings) AND Hacker!
        has_secondary_income = has_income_bldg and has_war_factory and has_base_def and has_hacker
    elif eval_route.faction == "USA":
        has_tech = bool(scoped_has("Shared_StrategyBuildings", player)) and (has_war_factory or has_airfield)
        has_secondary_income = has_income_bldg and has_tech
    else:  # GLA
        has_tech = bool(scoped_has("Shared_StrategyBuildings", player)) and has_war_factory
        has_secondary_income = has_income_bldg and has_tech

    # Combined-arms Hold / Win capability flags
    has_anti_armor_hold = (
        has_durable_aa_armor
        or (has_rocket_inf and (has_base_def or has_humvee or has_battle_bus))
        or has_heli
    )
    has_anti_heavy_armor = (
        has_heavy_aa_armor
        or (has_rocket_inf and (has_base_def or has_humvee or has_battle_bus))
        or (has_heli and (eval_route.faction == "China" or has_strike_air_unit))
        or (has_planes and has_strike_air_unit)
    )
    has_anti_inf_light = has_anti_inf or has_base_def
    has_light_aa = bool(aa_unit_types) or has_base_def
    has_heavy_aa = (
        (has_fast_aa and (has_base_def or len(aa_unit_types) >= 2))
        or (has_base_def and has_rocket_inf and (has_humvee or has_heli or has_planes))
    )
    has_mobile_producer = has_war_factory if eval_route.faction == "GLA" else (has_war_factory or has_airfield)
    has_base_detect = has_base_def or has_mobile_detect

    pillars: set[str] = set()
    if has_siege:
        pillars.add("siege")
    if has_tech and has_heavy_body:
        pillars.add("heavy_tech")
    if has_airfield and has_strike_air_unit:
        pillars.add("strike_air")
    if has_superweapon_bldg and has_tech:
        pillars.add("superweapon")

    # Water-crossing capability (GC_SuperWeaponsGeneral island barrier!):
    # Split Win (Superweapons CAN destroy Alexander's base buildings) vs Camp (Superweapons only deal 2.5% to AP camps!).
    if eval_route.faction in ("USA", "China"):
        has_water_cross_camp = bool(has_airfield and (has_heli or has_planes))
        has_water_cross_win = has_water_cross_camp or bool(has_superweapon_bldg and has_tech)
    else:  # GLA has zero aircraft/transports! Sneak Attack is required progression even in shuffled_optional.
        sneak_item = GLA_SNEAK_ATTACK_ITEM.get(gen)
        if promo_mode == "shuffled_optional":
            has_gla_sneak_attack = bool(sneak_item and has_fn(sneak_item, player))
        else:
            # In both 'earned' and 'shuffled' (legacy unit-only promos), GLA earns Sneak Attack natively via XP.
            has_gla_sneak_attack = bool(allow_earned_science)
        has_water_cross_camp = has_gla_sneak_attack
        has_water_cross_win = bool(
            (has_superweapon_bldg and has_tech and has_mobile_detect and has_radar_upgrade)
            or (has_gla_sneak_attack and has_tech)
        )

    res = {
        "fps": frozenset(fps),
        "templates": frozenset(templates),
        "hasLethalUnit": has_lethal,
        "hasAntiArmorHold": has_anti_armor_hold,
        "hasAntiHeavyArmor": has_anti_heavy_armor,
        "hasAntiInfLight": has_anti_inf_light,
        "hasLightAA": has_light_aa,
        "hasHeavyAA": has_heavy_aa,
        "hasAntiArty": has_anti_arty,
        "hasBaseDetect": has_base_detect,
        "hasMobileDetect": has_mobile_detect,
        "hasBaseDefenses": has_base_def,
        "hasMobileProducer": has_mobile_producer,
        "hasTechTier": has_tech,
        "hasSecondaryIncome": has_secondary_income,
        "hasWaterCross": has_water_cross_win,
        "hasWaterCrossCamp": has_water_cross_camp,
        "baseBreakerPillars": frozenset(pillars),
    }
    if ckey is not None:
        if len(_KIT_CACHE) > 16384:
            _KIT_CACHE.clear()
        _KIT_CACHE[ckey] = res
    return res


def _state_sig(state, player: int):
    prog = getattr(state, "prog_items", None)
    if prog is not None and player in prog:
        return tuple(
            sorted(
                (k, v)
                for k, v in prog[player].items()
                if v
                and k not in _STATE_SIG_EXCLUDED
                and not k.startswith(("Mission Entry:", "Playable General:", "Victory Medal:"))
            )
        )
    return None


def _answers_defender(fps: set[str], def_fp: str, tier: str, strict_hard: bool = False) -> bool:
    for afp in fps:
        cell = WINNING_CELLS.get((afp, def_fp, tier))
        if not cell:
            continue
        code, ratio = cell
        if code == 2:
            return True
        if code == 1 and (not strict_hard or ratio >= 1.45):
            return True
    return False


def explain_mission(world, bundle: dict, map_key: str, route: Route, state) -> dict:
    """Return human-readable pass/fail breakdown for Opening, Hold, and Win on `(map_key, route)`."""
    gen = _route_general_key(route)
    if not gen or map_key not in MAP_SLOTS or not native_general_can_enter(map_key, gen):
        return {"legal": False, "opening": False, "hold": False, "win": False, "missing": {"opening": ["illegal_matchup"]}}

    from .reward_pool import selected_policy

    policy = selected_policy(world)
    scope = world.scope_policy() if hasattr(world, "scope_policy") else None
    comfort = comfort_mode(world)
    pmode = promotion_mode(world)
    sig = _state_sig(state, world.player)
    cash = _effective_cash(policy, state.count, world.player)
    hold_credit = _hold_economy_credit(
        policy, state.count, ap_state_has(state), world.player, map_key,
        stage="hold", route=route, scope_policy=scope,
    )
    win_credit = _hold_economy_credit(
        policy, state.count, ap_state_has(state), world.player, map_key,
        stage="win", route=route, scope_policy=scope,
    )
    hold_cash = cash + hold_credit
    win_cash = cash + win_credit

    kit_hold = buildable_kit(
        bundle, policy, scope, ap_state_has(state), state.count, world.player, route,
        allow_earned_science=False, promo_mode=pmode, state_cache_key=sig,
    )
    kit_win = buildable_kit(
        bundle, policy, scope, ap_state_has(state), state.count, world.player, route,
        allow_earned_science=True, promo_mode=pmode, state_cache_key=sig,
    )

    miss_open: list[str] = []
    if cash < cash_floor(map_key, "opening", comfort):
        miss_open.append(f"cash>={cash_floor(map_key, 'opening', comfort)}")
    if not kit_hold["hasLethalUnit"]:
        miss_open.append("lethal_unit")
    ok_open = not miss_open

    miss_hold: list[str] = []
    if not ok_open:
        miss_hold.append("opening")
    h_cash = cash_floor(map_key, "hold", comfort)
    if hold_cash < h_cash:
        miss_hold.append(f"cash>={h_cash}")

    if map_key == "tank":
        if not kit_hold["hasAntiArmorHold"]:
            miss_hold.append("AntiArmor_Hold")
        if not kit_hold["hasAntiInfLight"]:
            miss_hold.append("AntiInf_Light")
        if not kit_hold["hasLightAA"]:
            miss_hold.append("LightAA")
        if not kit_hold["hasMobileProducer"]:
            miss_hold.append("MobileProducer")
    elif map_key == "air_force":
        if not kit_hold["hasHeavyAA"]:
            miss_hold.append("HeavyAA")
        if not kit_hold["hasAntiInfLight"]:
            miss_hold.append("AntiInf_Light")
        if not kit_hold["hasBaseDetect"]:
            miss_hold.append("BaseDetect")
    elif map_key == "laser":
        if not kit_hold["hasAntiArmorHold"]:
            miss_hold.append("AntiArmor_Hold")
        if not kit_hold["hasAntiInfLight"]:
            miss_hold.append("AntiInf_Light")
        if not kit_hold["hasAntiArty"]:
            miss_hold.append("AntiArty")
        if not kit_hold["hasLightAA"]:
            miss_hold.append("LightAA")
        if not kit_hold["hasBaseDetect"]:
            miss_hold.append("BaseDetect")
    elif map_key in ("stealth", "toxin"):
        if not kit_hold["hasAntiArmorHold"]:
            miss_hold.append("AntiArmor_Hold")
        if not kit_hold["hasAntiInfLight"]:
            miss_hold.append("AntiInf_Light")
        if not kit_hold["hasAntiArty"]:
            miss_hold.append("AntiArty")
        if not kit_hold["hasBaseDetect"]:
            miss_hold.append("BaseDetect")
    elif map_key == "nuke":
        if not kit_hold["hasAntiHeavyArmor"]:
            miss_hold.append("AntiHeavyArmor")
        if not kit_hold["hasAntiInfLight"]:
            miss_hold.append("AntiInf_Light")
        if not kit_hold["hasAntiArty"]:
            miss_hold.append("AntiArty")
        if not kit_hold["hasLightAA"]:
            miss_hold.append("LightAA")
    elif map_key == "superweapon":
        if not kit_hold["hasHeavyAA"]:
            miss_hold.append("HeavyAA")
        if not kit_hold["hasAntiInfLight"]:
            miss_hold.append("AntiInf_Light")
        if comfort != "tight" and not kit_hold["hasSecondaryIncome"]:
            miss_hold.append("SecondaryIncome")
    elif map_key == "boss":
        if not kit_hold["hasAntiHeavyArmor"]:
            miss_hold.append("AntiHeavyArmor")
        if not kit_hold["hasAntiInfLight"]:
            miss_hold.append("AntiInf_Light")
        if not kit_hold["hasHeavyAA"]:
            miss_hold.append("HeavyAA")
        if not kit_hold["hasAntiArty"]:
            miss_hold.append("AntiArty")
        if not kit_hold["hasBaseDetect"]:
            miss_hold.append("BaseDetect")
        if not kit_hold["hasSecondaryIncome"]:
            miss_hold.append("SecondaryIncome")

    needs_base_def = (map_key != "nuke") and not (map_key == "air_force" and route.faction == "China")
    if needs_base_def and not kit_hold["hasBaseDefenses"]:
        miss_hold.append("BaseDefenses")
    if comfort == "comfortable" and map_key == "nuke" and not kit_hold["hasBaseDefenses"]:
        miss_hold.append("BaseDefenses(comfortable)")
    ok_hold = not miss_hold

    miss_win: list[str] = []
    if not ok_hold:
        miss_win.append("hold")
    w_cash = cash_floor(map_key, "win", comfort)
    if win_cash < w_cash:
        miss_win.append(f"cash>={w_cash}")
    pillars = kit_win["baseBreakerPillars"]
    if map_key != "boss" and not pillars:
        miss_win.append("BaseBreaker(>=1)")
    if map_key == "air_force" and not kit_win["hasAntiArmorHold"]:
        miss_win.append("AntiArmor_Hold")
    if map_key in ("stealth", "toxin") and not kit_win["hasMobileDetect"]:
        miss_win.append("MobileDetect")
    if map_key == "stealth" and comfort != "tight" and not kit_win["hasSecondaryIncome"]:
        miss_win.append("SecondaryIncome")
    if map_key == "nuke":
        if not (kit_win["hasSecondaryIncome"] or "strike_air" in pillars or "superweapon" in pillars):
            miss_win.append("SecondaryIncome|StrikeAir|Superweapon")
        if comfort != "tight" and not kit_win["hasBaseDefenses"]:
            miss_win.append("BaseDefenses")
    if map_key == "superweapon":
        if not kit_win["hasWaterCross"]:
            miss_win.append("WaterCross")
        if not kit_win["hasSecondaryIncome"]:
            miss_win.append("SecondaryIncome")
    if map_key == "boss":
        if not kit_win["hasTechTier"]:
            miss_win.append("TechTier")
        if len(pillars) < 2:
            miss_win.append("BaseBreaker(>=2_pillars)")
        if not kit_win["hasMobileDetect"]:
            miss_win.append("MobileDetect")
        if not kit_win["hasSecondaryIncome"]:
            miss_win.append("SecondaryIncome")
    ok_win = not miss_win

    return {
        "legal": True,
        "general": gen,
        "mapKey": map_key,
        "comfort": comfort,
        "cash": cash,
        "holdEconomyCredit": hold_credit,
        "winEconomyCredit": win_credit,
        "opening": ok_open,
        "hold": ok_hold,
        "win": ok_win,
        "missing": {"opening": miss_open, "hold": miss_hold, "win": miss_win},
    }


def opening_access(world, bundle: dict, map_key: str, route: Route, state) -> bool:
    gen = _route_general_key(route)
    if not gen or map_key not in MAP_SLOTS or not native_general_can_enter(map_key, gen):
        return False
    from .reward_pool import selected_policy

    policy = selected_policy(world)
    if _effective_cash(policy, state.count, world.player) < cash_floor(map_key, "opening", comfort_mode(world)):
        return False
    scope = world.scope_policy() if hasattr(world, "scope_policy") else None
    kit = buildable_kit(
        bundle, policy, scope, ap_state_has(state), state.count, world.player, route,
        allow_earned_science=False, promo_mode=promotion_mode(world), state_cache_key=_state_sig(state, world.player),
    )
    return bool(kit["hasLethalUnit"])


def hold_access(world, bundle: dict, map_key: str, route: Route, state) -> bool:
    return explain_mission(world, bundle, map_key, route, state)["hold"]


def win_access(world, bundle: dict, map_key: str, route: Route, state) -> bool:
    return explain_mission(world, bundle, map_key, route, state)["win"]


def _is_off_island_camp(camp: dict) -> bool:
    return camp["mapKey"] == "superweapon" and float(camp.get("center", {}).get("y", 0.0)) > 1340.0


def camp_access(world, bundle: dict, camp: dict, state, *, routes=None, native_science=None) -> bool:
    from .reward_pool import selected_policy
    from .rules import foundry_routes

    active_routes = foundry_routes(world, state, native_science, map_key=camp["mapKey"]) if routes is None else routes
    if not active_routes:
        return False
    tier = camp["tier"]
    map_key = camp["mapKey"]
    policy = selected_policy(world)
    scope = world.scope_policy() if hasattr(world, "scope_policy") else None
    pmode = promotion_mode(world)
    needs_water = _is_off_island_camp(camp)

    def_fps = set()
    for root in camp["units"]:
        upgs = tuple(sorted(root.get("upgrades", ())))
        wflags = tuple(sorted(root.get("weaponSetFlags", ())))
        if wflags:
            return False  # Fail closed on unhandled weaponSetFlags instead of silently matching base stats
        fp = DEFENDER_TO_FP.get((root["defenderTemplate"], upgs))
        if fp is None and not upgs:
            fp = DEFENDER_TO_FP.get((root["defenderTemplate"], ()))
        if fp is None:
            return False
        def_fps.add(fp)

    strict = tier == "hard"
    for route in active_routes:
        if tier == "easy" and not opening_access(world, bundle, map_key, route, state):
            continue
        if tier == "medium" and not hold_access(world, bundle, map_key, route, state):
            continue
        if tier == "hard" and not win_access(world, bundle, map_key, route, state):
            continue
        kit = buildable_kit(
            bundle, policy, scope, ap_state_has(state), state.count, world.player, route,
            allow_earned_science=(tier != "easy"), promo_mode=pmode, state_cache_key=_state_sig(state, world.player),
        )
        if needs_water and not kit["hasWaterCrossCamp"]:
            continue
        if all(_answers_defender(kit["fps"], dfp, tier, strict_hard=strict) for dfp in def_fps):
            return True
    return False


def explain_coalition_boss(
    world,
    bundle: dict,
    state,
    *,
    routes=None,
    comfort_override: str | None = None,
) -> dict:
    """Evaluate Coalition Union Boss Logic v2 across all unlocked legal generals, with per-capability attribution."""
    from .reward_pool import selected_policy
    from .rules import foundry_routes, medals_required_for_boss

    policy = selected_policy(world)
    scope = world.scope_policy() if hasattr(world, "scope_policy") else None
    comfort = (
        comfort_override
        if comfort_override in ("standard", "tight", "comfortable")
        else comfort_mode(world)
    )
    pmode = promotion_mode(world)
    sig = _state_sig(state, world.player)

    active_routes = (
        foundry_routes(world, state, map_key="boss")
        if routes is None
        else list(routes)
    )
    # Keep only legal routes with valid general keys, sorted for deterministic attribution.
    # For Coalition Union, unlocked generals govern capability union; entryAllowed additionally checks medal gate.
    unlocked_by_key: dict[str, Route] = {}
    for route in active_routes:
        gen = _route_general_key(route)
        if gen and native_general_can_enter("boss", gen):
            unlocked_by_key[gen] = route
    unlocked_gens = sorted(unlocked_by_key.keys())

    medals_needed = medals_required_for_boss(world)
    owned_medals = sum(1 for m in VICTORY_MEDAL_ITEM_NAMES.values() if state.has(m, world.player))
    entry_allowed = bool(owned_medals >= medals_needed and len(unlocked_gens) >= 1)

    cash = _effective_cash(policy, state.count, world.player)
    hold_credit = max(
        (
            _hold_economy_credit(
                policy, state.count, ap_state_has(state), world.player, "boss",
                stage="hold", route=unlocked_by_key[g], scope_policy=scope,
            )
            for g in unlocked_gens
        ),
        default=0,
    )
    win_credit = max(
        (
            _hold_economy_credit(
                policy, state.count, ap_state_has(state), world.player, "boss",
                stage="win", route=unlocked_by_key[g], scope_policy=scope,
            )
            for g in unlocked_gens
        ),
        default=0,
    )
    hold_cash = cash + hold_credit
    win_cash = cash + win_credit

    cap_keys_hold = (
        ("lethalUnit", "hasLethalUnit"),
        ("antiHeavyArmor", "hasAntiHeavyArmor"),
        ("antiInfLight", "hasAntiInfLight"),
        ("heavyAA", "hasHeavyAA"),
        ("antiArty", "hasAntiArty"),
        ("baseDetect", "hasBaseDetect"),
        ("baseDefenses", "hasBaseDefenses"),
        ("secondaryIncome", "hasSecondaryIncome"),
    )
    cap_keys_win = (
        ("techTier", "hasTechTier"),
        ("mobileDetect", "hasMobileDetect"),
        ("secondaryIncomeWin", "hasSecondaryIncome"),
    )
    attribution: dict[str, list[str]] = {k: [] for k, _ in cap_keys_hold}
    for k, _ in cap_keys_win:
        attribution[k] = []
    pillar_attr: dict[str, list[str]] = {}

    for g in unlocked_gens:
        rt = unlocked_by_key[g]
        kit_h = buildable_kit(
            bundle, policy, scope, ap_state_has(state), state.count, world.player, rt,
            allow_earned_science=False, promo_mode=pmode, state_cache_key=sig,
        )
        kit_w = buildable_kit(
            bundle, policy, scope, ap_state_has(state), state.count, world.player, rt,
            allow_earned_science=True, promo_mode=pmode, state_cache_key=sig,
        )
        for out_k, src_k in cap_keys_hold:
            if kit_h[src_k]:
                attribution[out_k].append(g)
        for out_k, src_k in cap_keys_win:
            if kit_w[src_k]:
                attribution[out_k].append(g)
        for pillar in sorted(kit_w["baseBreakerPillars"]):
            pillar_attr.setdefault(pillar, []).append(g)

    pillars = sorted(pillar_attr.keys())
    attribution["pillars"] = pillar_attr

    miss_open: list[str] = []
    o_cash = cash_floor("boss", "opening", comfort)
    if not unlocked_gens:
        miss_open.append("unlocked_general")
    if cash < o_cash:
        miss_open.append(f"cash>={o_cash}")
    if not attribution["lethalUnit"]:
        miss_open.append("lethal_unit")
    ok_open = not miss_open

    miss_hold: list[str] = []
    if not ok_open:
        miss_hold.append("opening")
    h_cash = cash_floor("boss", "hold", comfort)
    if hold_cash < h_cash:
        miss_hold.append(f"cash>={h_cash}")
    if not attribution["antiHeavyArmor"]:
        miss_hold.append("AntiHeavyArmor")
    if not attribution["antiInfLight"]:
        miss_hold.append("AntiInf_Light")
    if not attribution["heavyAA"]:
        miss_hold.append("HeavyAA")
    if not attribution["antiArty"]:
        miss_hold.append("AntiArty")
    if not attribution["baseDetect"]:
        miss_hold.append("BaseDetect")
    if not attribution["secondaryIncome"]:
        miss_hold.append("SecondaryIncome")
    if not attribution["baseDefenses"]:
        miss_hold.append("BaseDefenses")
    ok_hold = not miss_hold

    miss_win: list[str] = []
    if not ok_hold:
        miss_win.append("hold")
    w_cash = cash_floor("boss", "win", comfort)
    if win_cash < w_cash:
        miss_win.append(f"cash>={w_cash}")
    if not attribution["techTier"]:
        miss_win.append("TechTier")
    if len(pillars) < 2:
        miss_win.append("BaseBreaker(>=2_pillars)")
    if not attribution["mobileDetect"]:
        miss_win.append("MobileDetect")
    if not attribution["secondaryIncomeWin"]:
        miss_win.append("SecondaryIncome")
    ok_win = not miss_win

    return {
        "legal": bool(unlocked_gens),
        "entryAllowed": entry_allowed,
        "unlockedGenerals": unlocked_gens,
        "comfort": comfort,
        "cash": cash,
        "holdEconomyCredit": hold_credit,
        "winEconomyCredit": win_credit,
        "opening": ok_open,
        "hold": ok_hold,
        "win": ok_win,
        "pillars": pillars,
        "missing": {"opening": miss_open, "hold": miss_hold, "win": miss_win},
        "attribution": attribution,
    }


def mission_access(world, bundle: dict, map_key: str, state, *, routes=None) -> bool:
    from .rules import foundry_routes

    active_routes = foundry_routes(world, state, map_key=map_key) if routes is None else routes
    if map_key == "boss":
        res = explain_coalition_boss(world, bundle, state, routes=active_routes)
        return bool(res["entryAllowed"] and res["win"])
    return any(win_access(world, bundle, map_key, route, state) for route in active_routes)


def resolve_granularity(granularity: str | int = "auto", pair_specific_camps: bool = False) -> str:
    if granularity in ("per_unit", 1):
        return "per_unit"
    if granularity in ("per_camp", 2):
        return "per_camp"
    if granularity not in ("auto", 0):
        raise ValueError(f"Unknown camp check granularity: {granularity!r}")
    return "per_camp" if pair_specific_camps else "per_unit"


def _camps_conflict(a: dict, b: dict) -> bool:
    a_excl = set(a.get("excludesClusterIds") or ())
    b_excl = set(b.get("excludesClusterIds") or ())
    if a["clusterId"] in b_excl or b["clusterId"] in a_excl:
        return True
    ag = a.get("exclusionGroup")
    bg = b.get("exclusionGroup")
    return bool(ag and bg and ag == bg)


def _camp_sort_key(bundle: dict, camp: dict) -> tuple[int, str]:
    camp_reg = bundle.get("identityRegistry", {}).get("camps", {})
    meta = camp_reg.get(camp["clusterId"])
    idx = meta["index"] if meta and "index" in meta else int(camp["clusterKey"][1:])
    return (idx, camp["clusterId"])


def _is_single_map_authoring_fixture(bundle: dict) -> bool:
    """True only for 1-map authoring/calibration slices (e.g. 3-camp Tank fixture without multi-map tables)."""
    camp_maps = {c["mapKey"] for c in bundle.get("camps", ())}
    return (
        len(camp_maps) == 1
        and not bundle.get("techBuildings")
        and "maps" not in bundle
    )


def select_camps_v2(bundle: dict, target_camp_count: int, rng=None) -> dict:
    """Select `target_camp_count` (6..9) non-conflicting camps per main map (and 0 on Boss when disabled) using seeded `rng`."""
    from copy import deepcopy
    from .foundry_content import digest, validate_bundle

    if type(target_camp_count) is not int or target_camp_count not in TIER_QUOTAS_BY_COUNT:
        raise ValueError(f"target_camp_count must be 6..9, got {target_camp_count!r}")
    if _is_single_map_authoring_fixture(bundle):
        return bundle
    missing_main = [mk for mk in MAIN_MAP_KEYS if not any(c["mapKey"] == mk for c in bundle.get("camps", ()))]
    if missing_main:
        raise ValueError(f"Campaign bundle missing candidate camps on main map(s): {', '.join(missing_main)}")

    rng = rng if rng is not None else _py_random.Random(0)
    quotas = TIER_QUOTAS_BY_COUNT[target_camp_count]
    selected: list[dict] = []

    for map_key in MAP_SLOTS:
        map_camps = sorted((c for c in bundle["camps"] if c["mapKey"] == map_key), key=lambda c: _camp_sort_key(bundle, c))
        if map_key == "boss":
            if len(map_camps) == 0:
                continue
            if len(map_camps) < target_camp_count:
                raise ValueError(f"boss: partial candidate camp pool ({len(map_camps)}) < {target_camp_count}")
        by_tier: dict[str, list[dict]] = {"hard": [], "medium": [], "easy": []}
        for c in map_camps:
            t = c.get("tier")
            if t in by_tier:
                by_tier[t].append(c)
        for t_name, q in quotas.items():
            if len(by_tier[t_name]) < q:
                raise ValueError(f"{map_key}: requires {q} {t_name} candidate camps; only {len(by_tier[t_name])} available")

        shuffled: dict[str, list[dict]] = {}
        for t_name in ("hard", "medium", "easy"):
            pool_t = list(by_tier[t_name])
            rng.shuffle(pool_t)
            shuffled[t_name] = pool_t

        chosen_map: list[dict] | None = None
        for h_comb in combinations(shuffled["hard"], quotas["hard"]):
            if any(_camps_conflict(a, b) for a, b in combinations(h_comb, 2)):
                continue
            for m_comb in combinations(shuffled["medium"], quotas["medium"]):
                if any(_camps_conflict(a, b) for a, b in combinations(m_comb, 2)):
                    continue
                hm = (*h_comb, *m_comb)
                if any(_camps_conflict(a, b) for a in h_comb for b in m_comb):
                    continue
                for e_comb in combinations(shuffled["easy"], quotas["easy"]):
                    if any(_camps_conflict(a, b) for a, b in combinations(e_comb, 2)):
                        continue
                    if any(_camps_conflict(a, b) for a in hm for b in e_comb):
                        continue
                    if map_key == "superweapon" and not any(not _is_off_island_camp(c) for c in e_comb):
                        continue
                    chosen_map = [*h_comb, *m_comb, *e_comb]
                    break
                if chosen_map is not None:
                    break
            if chosen_map is not None:
                break

        if chosen_map is None:
            raise ValueError(f"{map_key}: no non-conflicting {target_camp_count}-camp selection satisfies exclusion constraints")
        chosen_map.sort(key=lambda c: _camp_sort_key(bundle, c))
        selected.extend(chosen_map)

    selected.sort(key=lambda c: (MAP_SLOTS[c["mapKey"]], _camp_sort_key(bundle, c)))
    result = deepcopy(bundle)
    result["camps"] = deepcopy(selected)
    result["validation"]["campCount"] = len(selected)
    result["validation"]["rootCount"] = sum(len(c["units"]) for c in selected)
    result["bundleHash"] = digest({k: v for k, v in result.items() if k != "bundleHash"})
    validate_bundle(result)
    return result


def tech_building_access(world, bundle: dict, tech_building: dict, state, *, routes=None, native_science=None) -> bool:
    """Evaluate Capture Building + safetyTier + optional island water-crossing for a neutral Tech Building."""
    from .reward_pool import selected_policy
    from .roster_scope import route_has
    from .rules import foundry_routes

    map_key = tech_building["mapKey"]
    active_routes = foundry_routes(world, state, native_science, map_key=map_key) if routes is None else routes
    if not active_routes:
        return False

    tier = str(tech_building.get("safetyTier", "Opening")).strip().lower()
    if tier not in ("opening", "hold", "win"):
        raise ValueError(f"Unknown tech building safetyTier: {tech_building.get('safetyTier')!r}")
    pos = tech_building.get("position", tech_building)
    island_restricted = bool(tech_building.get("islandRestricted", False)) or (
        map_key == "superweapon" and float(pos.get("y", 0.0)) > 1340.0
    )

    policy = selected_policy(world)
    scope = world.scope_policy() if hasattr(world, "scope_policy") else None
    pmode = promotion_mode(world)
    has_fn = ap_state_has(state)
    sig = _state_sig(state, world.player)

    for route in active_routes:
        scoped_has = route_has(has_fn, scope, route)
        if not scoped_has("Capture Building", world.player):
            continue
        if tier == "opening" and not opening_access(world, bundle, map_key, route, state):
            continue
        if tier == "hold" and not hold_access(world, bundle, map_key, route, state):
            continue
        if tier == "win" and not win_access(world, bundle, map_key, route, state):
            continue
        if island_restricted:
            kit = buildable_kit(
                bundle, policy, scope, has_fn, state.count, world.player, route,
                allow_earned_science=(tier != "opening"), promo_mode=pmode, state_cache_key=sig,
            )
            if not kit["hasWaterCrossCamp"]:
                continue
        return True
    return False


def _count_bundle_locations_v2(
    bundle: dict,
    selected_ids: tuple[int, ...],
    *,
    camp_check_granularity: str = "per_unit",
    pair_specific_camps: bool = False,
    tech_building_checks_enabled: bool = True,
    per_general_victories_enabled: bool = False,
) -> int:
    total = len(MAIN_MAP_KEYS)
    if per_general_victories_enabled:
        total += sum(
            1
            for mk in MAIN_MAP_KEYS
            for gid in selected_ids
            if native_general_can_enter(mk, GENERAL_KEYS[gid])
        )
    if tech_building_checks_enabled:
        total += sum(1 for tb in bundle.get("techBuildings", ()) if tb.get("mapKey") != "boss")
    for camp in bundle["camps"]:
        mk = camp["mapKey"]
        mult = (
            sum(1 for gid in selected_ids if native_general_can_enter(mk, GENERAL_KEYS[gid]))
            if (pair_specific_camps and mk != "boss")
            else 1
        )
        per_camp_count = 1 if camp_check_granularity == "per_camp" else len(camp["units"])
        total += mult * per_camp_count
    return total


def _pool_components_v2(
    bundle: dict,
    policy: RewardPolicy,
    starters,
    promo_mode: str = "earned",
    precollected=None,
    *,
    scope_policy=None,
    reinforcement_policy=None,
    entry_policy=None,
    comfort: str = "standard",
    expanded_policy: ExpandedRewardPolicy | None = None,
    tech_building_checks_enabled: bool = True,
):
    from .foundry_readiness import requirement_atoms
    from .free_upgrades import selected_items as select_upgrades
    from .individual_units import selected_items as select_individual_items
    from .optional_promotions import selected_items as select_optional_promotions

    require_runtime(policy)
    policy = current_world_economy(policy)
    expanded_policy = expanded_policy if expanded_policy is not None else ExpandedRewardPolicy()
    if policy.unit_unlock_mode == "grouped_per_general" and not scope_policy:
        raise ValueError("unit_unlock_mode: grouped_per_general requires an active roster scope_policy")
    selected_ids = validate_starter_generals(starters)

    # 1. Core progression items: Medals + Entry items + Facilities + Income & Superweapon Buildings + Units + Shuffled Promos + Tiered Cash
    groups = {
        "Upgrade_Radar",
        "Shared_WarFactoriesArmsDealers",
        "Shared_StrategyBuildings",
        "Shared_BaseDefenses",
        "Shared_AltMoneyBuildings",
        "Shared_Superweapons",
    }
    if policy.unit_unlock_mode == "grouped":
        groups.update(("Shared_RocketInfantry", "Shared_Tanks", "Shared_MachineGunVehicles", "Shared_Artillery"))

    from .individual_unit_catalog import ATTACHMENT_ROOTS

    for unit in bundle["authoredSource"]["unitBuildRules"]:
        facts = unit.get("sourceBuildFacts", {})
        if facts.get("status") != "verified":
            continue
        if facts.get("engineLabel") in ATTACHMENT_ROOTS:
            continue
        starting = set(facts["startingItemIds"])
        own = set(unit.get("sourceUnlockGroupIds", [])) if policy.unit_unlock_mode != "grouped" or facts["alwaysUnlocked"] else set()
        for path in facts["paths"]:
            if not any(
                unit["faction"] == GENERAL_ROUTES[GENERAL_KEYS[n]][0]
                and general_key(path["general"]) == general_key(GENERAL_ROUTES[GENERAL_KEYS[n]][1])
                for n in selected_ids
            ):
                continue
            needed = set(unit["allRequiredItemIds"]) | {name for kind, name in requirement_atoms(path["requirements"]) if kind == "item"}
            for key in needed - starting - own:
                if key in ITEM_BINDINGS:
                    groups.add(key)

    core: list[str] = list(VICTORY_MEDAL_ITEM_NAMES.values())
    if entry_policy is not None:
        from .mission_entries import pool_items, validate as validate_entries

        validate_entries(entry_policy, selected_ids)
        core.extend(pool_items(entry_policy))

    if scope_policy and policy.unit_unlock_mode == "grouped_per_general":
        from .roster_scope import category_items

        cat_keys = {r["category"] for r in category_items(selected_ids)}
        core.extend(ITEM_BINDINGS[k][0] for k in sorted(groups - cat_keys))
        core.extend(r["name"] for r in category_items(selected_ids))
    else:
        core.extend(ITEM_BINDINGS[k][0] for k in sorted(groups))
        if policy.unit_unlock_mode in ("individual_shared", "individual_general"):
            core.extend(row[4] for row in select_individual_items(selected_ids, policy.unit_unlock_mode))

    if promo_mode == "shuffled":
        core.extend(referenced_promotion_items(bundle, selected_ids))

    # GLA Sneak Attack exception: required progression even in shuffled_optional for off-island Superweapons camps!
    core_gla_sneak: list[str] = []
    if promo_mode == "shuffled_optional":
        for gid in selected_ids:
            sn = GLA_SNEAK_ATTACK_ITEM.get(GENERAL_KEYS[gid])
            if sn:
                core_gla_sneak.append(sn)
        core.extend(core_gla_sneak)

    # Tiered cash floor progression: auto-promote exact Starting Money copies needed to reach max active map floor!
    active_maps = {c["mapKey"] for c in bundle["camps"]} | set(MAIN_MAP_KEYS) | {"boss"}
    target_cash = max_required_cash(comfort, active_maps)
    cash_needed_copies = 0
    if 0 <= policy.initial_cash < target_cash:
        max_avail = policy.copy_count("starting_money") if policy.starting_money_enabled else 0
        max_achievable = policy.initial_cash + policy.benefit("starting_money", max_avail)
        if max_achievable < target_cash:
            cap_desc = str(policy.starting_money_cap) if policy.starting_money_enabled else "0 (disabled)"
            raise ValueError(
                f"Configured initial_cash ({policy.initial_cash}) + starting_money_cap ({cap_desc}) "
                f"= {max_achievable}, below required {comfort} Boss cash floor ({target_cash})."
            )
        deficit = target_cash - policy.initial_cash
        cash_needed_copies = (deficit + policy.starting_money_step - 1) // policy.starting_money_step
        core.extend([REWARD_ITEMS["starting_money"][0]] * cash_needed_copies)

    # 2. Candidate Upgrades & Permanent Economy/Support Rewards
    if scope_policy:
        from .roster_scope import upgrade_items

        all_upgrades = [
            r["name"]
            for r in upgrade_items(selected_ids, scope_policy["upgrades"])
            if r.get("family") not in _V2_EXCLUDED_UPGRADE_FAMILIES
            for _ in range(r["copies"])
        ]
    else:
        all_upgrades = [
            u
            for u in select_upgrades(selected_ids, bundle["authoredSource"])
            if u not in _V2_EXCLUDED_UPGRADE_NAMES
            and not any(u.startswith(ex + " (") for ex in _V2_EXCLUDED_UPGRADE_NAMES)
        ]

    tech_capture_required = bool(
        tech_building_checks_enabled and any(tb.get("mapKey") != "boss" for tb in bundle.get("techBuildings", ()))
    )
    prog_upgrades = [
        u for u in all_upgrades
        if u in PROGRESSION_UPGRADE_NAMES
        or any(u.startswith(p + " (") for p in PROGRESSION_UPGRADE_NAMES)
        or (tech_capture_required and (u == "Capture Building" or u.startswith("Capture Building (")))
    ]
    useful_upgrades = [u for u in all_upgrades if u not in prog_upgrades]

    # Put Scout Drones, Overlord Gattling Cannon, and (when tech buildings enabled) Capture Building straight into core!
    core_upgrades = [
        u for u in prog_upgrades
        if "Scout Drones" in u
        or "Overlord Gattling Cannon" in u
        or (tech_capture_required and (u == "Capture Building" or u.startswith("Capture Building (")))
    ]
    rem_prog_upgrades = [u for u in prog_upgrades if u not in core_upgrades]
    core.extend(core_upgrades)

    disabled = set(RETIRED_REWARD_FAMILIES) | set(PAUSED_REWARD_FAMILIES)
    reward_copies: list[str] = []
    # Prioritize economy & supply buffs ahead of minor cosmetic upgrades
    ordered_reward_keys = (
        "starting_money",
        "supply_yield",
        "supply_reserve",
        "production",
        "capture",
        "infantry_discount",
        "vehicle_discount",
        "aircraft_discount",
    )
    for key in ordered_reward_keys:
        if key in disabled or key not in REWARD_ITEMS:
            continue
        r_name = REWARD_ITEMS[key][0]
        copies = policy.copy_count(key)
        if key == "starting_money":
            copies = max(0, copies - cash_needed_copies)
        reward_copies.extend([r_name] * copies)
    for key, (r_name, _) in REWARD_ITEMS.items():
        if key in disabled or key in ordered_reward_keys:
            continue
        reward_copies.extend([r_name] * policy.copy_count(key))

    expanded_copies: list[str] = []
    for exp_key in ("extra_starting_builder", "secondary_income_boost", "cooldown_reduction"):
        exp_name, _ = EXPANDED_REWARD_ITEMS[exp_key]
        expanded_copies.extend([exp_name] * expanded_policy.copy_count(exp_key))

    optional_promos_and_reinf: list[str] = []
    if promo_mode == "shuffled_optional":
        core_sneak_set = set(core_gla_sneak)
        optional_promos_and_reinf.extend(u for u in select_optional_promotions(selected_ids) if u not in core_sneak_set)
    if reinforcement_policy is not None:
        from .reinforcements import items as reinforcement_items, validate as validate_reinforcements

        validate_reinforcements(reinforcement_policy, selected_ids)
        optional_promos_and_reinf.extend(reinforcement_items(reinforcement_policy))

    before = Counter()
    if precollected:
        if isinstance(precollected, dict):
            raw_items = precollected.items()
        else:
            raw_items = Counter(precollected).items()
        trap_names = {n for n, _ in TRAP_ITEMS.values()}
        filler_names = {n for n, _ in FILLER_ITEMS.values()}
        max_allowed = (
            Counter(core)
            + Counter(rem_prog_upgrades)
            + Counter(reward_copies)
            + Counter(expanded_copies)
            + Counter(optional_promos_and_reinf)
            + Counter(useful_upgrades)
        )
        for k, v in raw_items:
            if type(v) is not int or v < 0:
                raise ValueError(f"Starting inventory count for {k!r} must be a non-negative integer")
            if v == 0:
                continue
            if k == "Supply Cache" or k in trap_names or k in filler_names:
                raise ValueError(f"Unsupported starting inventory item in combat_lab_v2: {k}")
            if max_allowed[k] == 0:
                raise ValueError(f"Starting inventory item not available for selected scope/generals: {k}")
            if v > max_allowed[k]:
                raise ValueError(f"Starting inventory count for {k!r} ({v}) exceeds bounded maximum ({max_allowed[k]})")
            before[k] = v

    core_counter = Counter(core)
    for k, v in before.items():
        if k in core_counter:
            take = min(core_counter[k], v)
            core_counter[k] -= take
    remaining_core = list(core_counter.elements())

    # Priority order: progression combat upgrades -> economy/supply/discount/expanded useful -> optional promos/reinforcements -> minor useful upgrades!
    candidates = [*rem_prog_upgrades, *reward_copies, *expanded_copies, *optional_promos_and_reinf, *useful_upgrades]
    rem_before = before - (Counter(core) - core_counter)
    filtered_candidates = []
    for item in candidates:
        if rem_before[item] > 0:
            rem_before[item] -= 1
        else:
            filtered_candidates.append(item)

    # Exact capped progression copy count for Progressive Starting Money (extra copies beyond floor are useful!)
    sm_name = REWARD_ITEMS["starting_money"][0]
    sm_prog_in_pool = max(0, cash_needed_copies - before[sm_name])
    return policy, selected_ids, before, core, prog_upgrades, remaining_core, filtered_candidates, sm_prog_in_pool


def choose_dynamic_camp_count_v2(
    bundle: dict,
    policy: RewardPolicy,
    starters,
    promo_mode: str = "earned",
    precollected=None,
    *,
    scope_policy=None,
    reinforcement_policy=None,
    entry_policy=None,
    comfort: str = "standard",
    expanded_policy: ExpandedRewardPolicy | None = None,
    camps_per_mission: int = 0,
    camp_check_granularity: str | int = "auto",
    pair_specific_camps: bool = False,
    tech_building_checks_enabled: bool = True,
    per_general_victories_enabled: bool = False,
    rng=None,
) -> int | None:
    """Resolve dynamic 6-9 camps per main map (default 7, auto-scaling 7->8->9 by item budget; 0 on Boss when disabled)."""
    if _is_single_map_authoring_fixture(bundle):
        return None
    missing_main = [mk for mk in MAIN_MAP_KEYS if not any(c["mapKey"] == mk for c in bundle.get("camps", ()))]
    if missing_main:
        raise ValueError(f"Campaign bundle missing candidate camps on main map(s): {', '.join(missing_main)}")
    boss_avail = sum(1 for c in bundle["camps"] if c["mapKey"] == "boss")
    if 0 < boss_avail < 6:
        raise ValueError(f"boss: partial candidate camp pool ({boss_avail}) unsupported; expected 0 or >=6")
    min_avail = min(sum(1 for c in bundle["camps"] if c["mapKey"] == mk) for mk in MAIN_MAP_KEYS)
    if boss_avail > 0:
        min_avail = min(min_avail, boss_avail)
    if camps_per_mission:
        if camps_per_mission not in TIER_QUOTAS_BY_COUNT:
            raise ValueError(f"camps_per_mission must be 6..9, got {camps_per_mission!r}")
        if min_avail < camps_per_mission:
            raise ValueError(f"Requested {camps_per_mission} camps per mission; bundle only provides {min_avail}")
        return camps_per_mission

    if min_avail < 6:
        raise ValueError(f"Bundle requires at least 6 camps per mission; found {min_avail}")
    if min_avail == 6:
        return 6

    granularity = resolve_granularity(camp_check_granularity, pair_specific_camps)
    eff_policy, selected_ids, _, _, _, remaining_core, filtered_candidates, _ = _pool_components_v2(
        bundle, policy, starters, promo_mode, precollected,
        scope_policy=scope_policy, reinforcement_policy=reinforcement_policy,
        entry_policy=entry_policy, comfort=comfort,
        expanded_policy=expanded_policy,
        tech_building_checks_enabled=tech_building_checks_enabled,
    )
    max_cand = min(9, min_avail)
    preview_rng = rng if rng is not None else _py_random.Random(0)
    for cand_count in (7, 8, 9):
        if cand_count > max_cand:
            break
        # Check exact location capacity for this camp count without mutating caller rng state
        probe_rng = _py_random.Random(preview_rng.randint(0, 2**31 - 1)) if rng is not None else _py_random.Random(0)
        cand_bundle = select_camps_v2(bundle, cand_count, probe_rng)
        locs = _count_bundle_locations_v2(
            cand_bundle,
            selected_ids,
            camp_check_granularity=granularity,
            pair_specific_camps=pair_specific_camps,
            tech_building_checks_enabled=tech_building_checks_enabled,
            per_general_victories_enabled=per_general_victories_enabled,
        )
        slots_left = locs - len(remaining_core)
        traps = (slots_left * eff_policy.trap_percent) // 100 if (eff_policy.trap_percent and slots_left > 0) else 0
        if slots_left >= len(filtered_candidates) + traps:
            return cand_count
    return max_cand


def scale_bundle_to_pool_v2(
    bundle: dict,
    policy: RewardPolicy,
    starters,
    promo_mode: str = "earned",
    precollected=None,
    *,
    scope_policy=None,
    reinforcement_policy=None,
    entry_policy=None,
    comfort: str = "standard",
    expanded_policy: ExpandedRewardPolicy | None = None,
    camps_per_mission: int = 0,
    camp_check_granularity: str | int = "auto",
    pair_specific_camps: bool = False,
    tech_building_checks_enabled: bool = True,
    per_general_victories_enabled: bool = False,
    rng=None,
) -> dict:
    """Select 6-9 full non-conflicting camps/map using world RNG (never trims camps below 6 or pops unit roots)."""
    target_count = choose_dynamic_camp_count_v2(
        bundle, policy, starters, promo_mode, precollected,
        scope_policy=scope_policy, reinforcement_policy=reinforcement_policy,
        entry_policy=entry_policy, comfort=comfort,
        expanded_policy=expanded_policy,
        camps_per_mission=camps_per_mission,
        camp_check_granularity=camp_check_granularity,
        pair_specific_camps=pair_specific_camps,
        tech_building_checks_enabled=tech_building_checks_enabled,
        per_general_victories_enabled=per_general_victories_enabled,
        rng=rng,
    )
    if target_count is None:
        return bundle
    return select_camps_v2(bundle, target_count, rng=rng)


def plan_pool_v2(
    bundle: dict,
    policy: RewardPolicy,
    starters,
    promo_mode: str = "earned",
    precollected=None,
    *,
    scope_policy=None,
    reinforcement_policy=None,
    entry_policy=None,
    comfort: str = "standard",
    expanded_policy: ExpandedRewardPolicy | None = None,
    camp_check_granularity: str | int = "auto",
    pair_specific_camps: bool = False,
    tech_building_checks_enabled: bool = True,
    per_general_victories_enabled: bool = False,
    rng=None,
) -> tuple[list[str], dict]:
    """Auto-derived progression/useful AP pool with persistent repeatable filler and upper-bound guardrail."""
    granularity = resolve_granularity(camp_check_granularity, pair_specific_camps)
    eff_policy, selected_ids, before, core, prog_upgrades, remaining_core, filtered_candidates, sm_prog_in_pool = _pool_components_v2(
        bundle, policy, starters, promo_mode, precollected,
        scope_policy=scope_policy, reinforcement_policy=reinforcement_policy,
        entry_policy=entry_policy, comfort=comfort,
        expanded_policy=expanded_policy,
        tech_building_checks_enabled=tech_building_checks_enabled,
    )
    total_locations = _count_bundle_locations_v2(
        bundle,
        selected_ids,
        camp_check_granularity=granularity,
        pair_specific_camps=pair_specific_camps,
        tech_building_checks_enabled=tech_building_checks_enabled,
        per_general_victories_enabled=per_general_victories_enabled,
    )

    if len(remaining_core) > total_locations:
        raise ValueError(
            f"Selected mode requires {len(remaining_core)} mandatory progression items across only {total_locations} locations; "
            f"reduce scope/modes or use per_unit camp checks."
        )

    slots_left = total_locations - len(remaining_core)
    desired_traps = (slots_left * eff_policy.trap_percent) // 100 if eff_policy.trap_percent else 0

    warnings: list[str] = []
    pool_overflow_warning = False
    if desired_traps + len(filtered_candidates) > slots_left:
        pool_overflow_warning = True
        excess = desired_traps + len(filtered_candidates) - slots_left
        # Trim priority: excess traps first, then lower-priority optional items from tail; never drop remaining_core.
        trap_count = max(0, min(desired_traps, slots_left - len(filtered_candidates)))
        slots_for_extras = slots_left - trap_count
        chosen_extras = filtered_candidates[:slots_for_extras]
        dropped_extras = filtered_candidates[slots_for_extras:]
        msg = (
            f"poolOverflowWarning: requested {len(remaining_core)} core + {len(filtered_candidates)} optional "
            f"+ {desired_traps} traps exceeds {total_locations} locations by {excess}; "
            f"trimmed {desired_traps - trap_count} trap(s) and {len(dropped_extras)} optional item(s)."
        )
        warnings.append(msg)
        logging.warning(msg)
    else:
        trap_count = desired_traps
        chosen_extras = list(filtered_candidates)
        dropped_extras = []

    traps = [TRAP_ITEMS[eff_policy.trap_types[i % len(eff_policy.trap_types)]][0] for i in range(trap_count)] if trap_count else []

    filler_slots = max(0, slots_left - len(chosen_extras) - len(traps))
    if filler_slots > 0:
        cash_name = FILLER_ITEMS["cash_crate"][0]
        xp_name = FILLER_ITEMS["xp_crate"][0]
        half = filler_slots // 2
        rem = filler_slots % 2
        if rem and rng is not None and rng.random() < 0.5:
            filler_items = [cash_name] * half + [xp_name] * (half + 1)
        else:
            filler_items = [cash_name] * (half + rem) + [xp_name] * half
        if rng is not None:
            rng.shuffle(filler_items)
    else:
        filler_items = []

    pool = [*remaining_core, *chosen_extras, *traps, *filler_items]

    # Auto-derive exact AP ItemClassification from role in active v2 logic!
    prog_set = set(core) | set(prog_upgrades)
    all_names = set(pool) | set(before)
    trap_names = {n for n, _ in TRAP_ITEMS.values()}
    filler_names = {n for n, _ in FILLER_ITEMS.values()}
    expanded_names = {n for n, _ in EXPANDED_REWARD_ITEMS.values()}
    tech_capture_required = bool(
        tech_building_checks_enabled and any(tb.get("mapKey") != "boss" for tb in bundle.get("techBuildings", ()))
    )
    deprio_eco_set = {
        name
        for name in all_names
        if (
            name in ECONOMY_CREDIT_UPGRADE_NAMES
            or any(name.startswith(p + " (") for p in ECONOMY_CREDIT_UPGRADE_NAMES)
        )
        and not (tech_capture_required and (name == "Capture Building" or name.startswith("Capture Building (")))
    }
    classes: dict[str, str] = {}
    sm_name = REWARD_ITEMS["starting_money"][0]
    sy_name = REWARD_ITEMS["supply_yield"][0]
    sr_name = REWARD_ITEMS["supply_reserve"][0]
    progression_counts: dict[str, int] = {}
    if sm_name in prog_set:
        progression_counts[sm_name] = sm_prog_in_pool
    if sy_name in all_names and eff_policy.copy_count("supply_yield") > 0:
        deprio_eco_set.add(sy_name)
        progression_counts[sy_name] = max(0, min(4, eff_policy.copy_count("supply_yield")) - before[sy_name])
    if sr_name in all_names and eff_policy.copy_count("supply_reserve") > 0:
        deprio_eco_set.add(sr_name)
        progression_counts[sr_name] = max(0, min(2, eff_policy.copy_count("supply_reserve")) - before[sr_name])
    for name in all_names:
        if name in trap_names:
            classes[name] = "trap"
        elif name in filler_names:
            classes[name] = "filler"
        elif name in expanded_names:
            classes[name] = "useful"
        elif name in prog_set:
            classes[name] = "progression"
        elif name in deprio_eco_set:
            classes[name] = "progression_deprioritized_skip_balancing"
        else:
            classes[name] = "useful"

    report = {
        "schemaVersion": 4,
        "kind": "generalsap_v2_auto_pool",
        "logicEngine": "ap_logic_v2",
        "logicComfort": comfort,
        "bundleHash": bundle["bundleHash"],
        "sourceHash": bundle["sourceHash"],
        "locationCount": total_locations,
        "itemCount": len(pool),
        "coreCount": len(remaining_core),
        "trapCount": len(traps),
        "fillerCount": len(filler_items),
        "fillerRatio": round(len(filler_items) / total_locations, 4) if total_locations else 0.0,
        "droppedOptionalCount": len(dropped_extras),
        "poolOverflowWarning": pool_overflow_warning,
        "warnings": warnings,
        "campCheckGranularity": granularity,
        "pairSpecificCamps": bool(pair_specific_camps),
        "techBuildingChecksEnabled": bool(tech_building_checks_enabled),
        "perGeneralVictoriesEnabled": bool(per_general_victories_enabled),
        "counts": dict(sorted(Counter(pool).items())),
        "starterGenerals": list(selected_ids),
        "unitUnlockMode": eff_policy.unit_unlock_mode,
        "promotionMode": promo_mode,
        "precollected": dict(sorted(before.items())),
        "classifications": dict(sorted(classes.items())),
        "progressionCounts": progression_counts,
        "rewardPolicy": eff_policy.to_dict(),
    }
    return pool, report
