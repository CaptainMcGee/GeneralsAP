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
from typing import TYPE_CHECKING

from .ap_logic_v2_data import ATTACKER_META, CONFIG_TO_FP, DEFENDER_TO_FP, MAP_PROFILES, WINNING_CELLS
from .constants import MAIN_MAP_KEYS, MAP_SLOTS, VICTORY_MEDAL_ITEM_NAMES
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
# v2.1 Final Calibration (2026-12-21, grounded in 864-run v2.1 matrix + 16 boundary runs):
# - Raised tank 5000/5500 -> 6000/7000 (0 player-side Oil Derricks, CapFree=$0, worst ap-floor cliff:
#   China 11/18 -> 1/18, GLA 3/18 -> 0/18, peak waves 24-124u).
# - Raised air_force 6000/7000 -> 6500/7500 (0.33m Wave 1 rush, $20.5k peak wave, GLA 7/18 -> 0/18).
# - Raised laser & toxin 5500/6500 -> 6000/7000 (GLA 2/18 -> 0/18 on both; laser has only 1 player-side Oil).
# - Kept nuke/stealth at 6000/7000 (4 player-side Oils), superweapon at 6500/7500 (17/18 USA/CN, 12/18 GLA),
#   and boss at 7500/8500 (preserves max_required_cash and 31-location tight pool fit).
MAP_CASH_FLOORS: dict[str, dict[str, int]] = {
    "tank": {"opening": 3500, "hold": 6000, "win": 7000},
    "air_force": {"opening": 3500, "hold": 6500, "win": 7500},
    "laser": {"opening": 3500, "hold": 6000, "win": 7000},
    "stealth": {"opening": 3500, "hold": 6000, "win": 7000},
    "toxin": {"opening": 3500, "hold": 6000, "win": 7000},
    "nuke": {"opening": 3500, "hold": 6000, "win": 7000},
    "superweapon": {"opening": 3500, "hold": 6500, "win": 7500},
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
})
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
    if map_key == "nuke" and not (kit_win["hasSecondaryIncome"] or "strike_air" in pillars or "superweapon" in pillars):
        miss_win.append("SecondaryIncome|StrikeAir|Superweapon")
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


def mission_access(world, bundle: dict, map_key: str, state, *, routes=None) -> bool:
    from .rules import foundry_routes

    active_routes = foundry_routes(world, state, map_key=map_key) if routes is None else routes
    return any(win_access(world, bundle, map_key, route, state) for route in active_routes)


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
):
    from .foundry_content import validate_bundle
    from .foundry_readiness import requirement_atoms
    from .free_upgrades import selected_items as select_upgrades
    from .individual_units import selected_items as select_individual_items
    from .optional_promotions import selected_items as select_optional_promotions

    require_runtime(policy)
    policy = current_world_economy(policy)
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

    # 2. Candidate Upgrades & Permanent Economy/Support Rewards (zero dead Supply Cache filler!)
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

    prog_upgrades = [
        u for u in all_upgrades
        if u in PROGRESSION_UPGRADE_NAMES or any(u.startswith(p + " (") for p in PROGRESSION_UPGRADE_NAMES)
    ]
    useful_upgrades = [u for u in all_upgrades if u not in prog_upgrades]

    # Put Scout Drones & Overlord Gattling Cannon straight into core so high-scope seeds NEVER lose required detection/AA!
    core_upgrades = [u for u in prog_upgrades if "Scout Drones" in u or "Overlord Gattling Cannon" in u]
    rem_prog_upgrades = [u for u in prog_upgrades if u not in core_upgrades]
    core.extend(core_upgrades)

    disabled = set(RETIRED_REWARD_FAMILIES) | set(PAUSED_REWARD_FAMILIES)
    reward_copies: list[str] = []
    # Prioritize economy & supply buffs ahead of minor cosmetic upgrades
    ordered_reward_keys = (
        "starting_money",
        "supply_yield",
        "supply_reserve",
        "capture",
        "infantry_discount",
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
        max_allowed = Counter(core) + Counter(rem_prog_upgrades) + Counter(reward_copies) + Counter(optional_promos_and_reinf) + Counter(useful_upgrades)
        for k, v in raw_items:
            if type(v) is not int or v < 0:
                raise ValueError(f"Starting inventory count for {k!r} must be a non-negative integer")
            if v == 0:
                continue
            if k == "Supply Cache" or k in trap_names:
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

    # Priority order: progression combat upgrades -> economy/supply/discount buffs -> optional promos/reinforcements -> minor useful upgrades!
    candidates = [*rem_prog_upgrades, *reward_copies, *optional_promos_and_reinf, *useful_upgrades]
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
) -> dict:
    """Scale active camps/roots down to fit the chosen mode's real permanent item capacity (zero filler, zero dead items)."""
    from copy import deepcopy
    from .foundry_content import digest, validate_bundle

    eff_policy, _, _, _, _, remaining_core, filtered_candidates, _ = _pool_components_v2(
        bundle, policy, starters, promo_mode, precollected,
        scope_policy=scope_policy, reinforcement_policy=reinforcement_policy,
        entry_policy=entry_policy, comfort=comfort,
    )
    raw_roots = sum(len(c["units"]) for c in bundle["camps"])
    raw_locations = len(MAIN_MAP_KEYS) + raw_roots

    target_locations = raw_locations
    while target_locations > len(remaining_core):
        sl = target_locations - len(remaining_core)
        tc = (sl * eff_policy.trap_percent) // 100 if eff_policy.trap_percent else 0
        if sl - tc <= len(filtered_candidates):
            break
        target_locations -= 1

    if target_locations >= raw_locations:
        return bundle

    target_roots = target_locations - len(MAIN_MAP_KEYS)
    result = deepcopy(bundle)
    camps = result["camps"]
    camp_reg = result.get("identityRegistry", {}).get("camps", {})

    def _camp_idx(c: dict) -> tuple[int, str]:
        meta = camp_reg.get(c["clusterId"])
        return (meta["index"] if meta and "index" in meta else int(c["clusterKey"][1:]), c["clusterKey"])

    if scope_policy is None and all(sum(1 for c in camps if c["mapKey"] == mk) >= 4 for mk in MAP_SLOTS) and target_roots <= 180:
        tier_quotas = {"easy": 1, "medium": 1, "hard": 1} if target_roots <= 136 else {"easy": 2, "medium": 1, "hard": 1}
        selected_camps = []
        for mk in MAP_SLOTS:
            map_camps = sorted((c for c in camps if c["mapKey"] == mk), key=_camp_idx)
            picked_ids = set()
            for t_name, q in tier_quotas.items():
                for tc in [c for c in map_camps if c["tier"] == t_name][:q]:
                    picked_ids.add(tc["clusterId"])
            selected_camps.extend([c for c in map_camps if c["clusterId"] in picked_ids])
        camps = selected_camps

    camp_groups: list[list[list[dict]]] = []
    for c in camps:
        by_type: dict[tuple, list[dict]] = {}
        for u in c["units"]:
            sig = (u["defenderTemplate"], tuple(sorted(u.get("upgrades", ()))), tuple(sorted(u.get("weaponSetFlags", ()))))
            by_type.setdefault(sig, []).append(u)
        camp_groups.append(list(by_type.values()))

    min_possible = sum(len(gs) for gs in camp_groups)
    if target_roots < min_possible:
        raise ValueError(f"Cannot trim {len(camps)} active camps below {min_possible} minimum defender roots (target={target_roots})")

    cur_roots = sum(sum(len(g) for g in gs) for gs in camp_groups)
    while cur_roots > target_roots:
        best_ci = max(
            range(len(camps)),
            key=lambda ci: (sum(len(g) - 1 for g in camp_groups[ci]), -ci),
        )
        gs = camp_groups[best_ci]
        best_gi = max(range(len(gs)), key=lambda gi: (len(gs[gi]), -gi))
        if len(gs[best_gi]) <= 1:
            break
        gs[best_gi].pop()
        cur_roots -= 1

    for ci, c in enumerate(camps):
        flat_units = sorted(
            (deepcopy(u) for g in camp_groups[ci] for u in g),
            key=lambda u: int(u["unitKey"][1:]),
        )
        c["units"] = flat_units

    result["camps"] = camps
    result["validation"]["campCount"] = len(camps)
    result["validation"]["rootCount"] = sum(len(c["units"]) for c in camps)
    result["bundleHash"] = digest({k: v for k, v in result.items() if k != "bundleHash"})
    validate_bundle(result)
    return result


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
) -> tuple[list[str], dict]:
    """Auto-derived progression/useful AP pool using 100% real permanent rewards (zero filler, zero dead items)."""
    eff_policy, selected_ids, before, core, prog_upgrades, remaining_core, filtered_candidates, sm_prog_in_pool = _pool_components_v2(
        bundle, policy, starters, promo_mode, precollected,
        scope_policy=scope_policy, reinforcement_policy=reinforcement_policy,
        entry_policy=entry_policy, comfort=comfort,
    )
    total_locations = len(MAIN_MAP_KEYS) + sum(len(c["units"]) for c in bundle["camps"])

    if len(remaining_core) > total_locations:
        raise ValueError(
            f"Selected mode requires {len(remaining_core)} mandatory progression items across only {total_locations} locations; "
            f"use grouped units or a multi-map camp bundle."
        )

    slots_left = total_locations - len(remaining_core)
    trap_count = (slots_left * eff_policy.trap_percent) // 100 if eff_policy.trap_percent else 0
    traps = [TRAP_ITEMS[eff_policy.trap_types[i % len(eff_policy.trap_types)]][0] for i in range(trap_count)] if trap_count else []
    slots_left -= len(traps)

    if len(filtered_candidates) < slots_left:
        raise ValueError(
            f"Bundle has {total_locations} locations requiring {slots_left} non-core permanent rewards, "
            f"but selected scope only provides {len(filtered_candidates)} real items (Supply Cache filler is retired)."
        )

    chosen_extras = filtered_candidates[:slots_left]
    dropped_extras = filtered_candidates[slots_left:]
    pool = [*remaining_core, *chosen_extras, *traps]

    # Auto-derive exact AP ItemClassification from role in active v2 logic!
    prog_set = set(core) | set(prog_upgrades)
    all_names = set(pool) | set(before)
    trap_names = {n for n, _ in TRAP_ITEMS.values()}
    deprio_eco_set = {
        name
        for name in all_names
        if name in ECONOMY_CREDIT_UPGRADE_NAMES
        or any(name.startswith(p + " (") for p in ECONOMY_CREDIT_UPGRADE_NAMES)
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
        elif name in prog_set:
            classes[name] = "progression"
        elif name in deprio_eco_set:
            classes[name] = "progression_deprioritized_skip_balancing"
        else:
            classes[name] = "useful"

    report = {
        "schemaVersion": 3,
        "kind": "generalsap_v2_auto_pool",
        "logicEngine": "ap_logic_v2",
        "logicComfort": comfort,
        "bundleHash": bundle["bundleHash"],
        "sourceHash": bundle["sourceHash"],
        "locationCount": total_locations,
        "itemCount": len(pool),
        "coreCount": len(remaining_core),
        "trapCount": len(traps),
        "droppedOptionalCount": len(dropped_extras),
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
