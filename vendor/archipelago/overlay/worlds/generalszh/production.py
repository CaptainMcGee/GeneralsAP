"""Source-backed build prerequisites for the existing shared-item fixture rules.

Base witnesses come from FactionUnit.ini/CommandSet.ini. General witnesses below
were checked against retail build menus, not the synthesized unlock-name list.
No disabled Logic Foundry example or final weakness mapping is imported here.
"""

from dataclasses import dataclass


FACTORY_ITEM = "Shared War Factories and Arms Dealers"
STRATEGY_ITEM = "Shared Strategy Buildings"
DEFENSE_ITEM = "Shared Base Defenses"
FACILITY_ITEMS = {
    FACTORY_ITEM: "Shared_WarFactoriesArmsDealers",
    STRATEGY_ITEM: "Shared_StrategyBuildings",
    DEFENSE_ITEM: "Shared_BaseDefenses",
}
BASE_FACTIONS = ("usa", "china", "gla")
GENERAL_KEYS = ("air_force", "laser", "superweapon", "tank", "infantry", "nuke", "toxin", "demolition", "stealth")
GENERAL_FACTIONS = ("usa", "usa", "usa", "china", "china", "china", "gla", "gla", "gla")

# None means the actual building is baseline, not a synthetic AP item. Group
# ownership comes from groups.json and AlwaysUnlocked in Archipelago.ini.
FACILITY_ITEM_BY_TEMPLATE = {
    "AmericaBarracks": None,
    "ChinaBarracks": None,
    "GLABarracks": None,
    "AmericaCommandCenter": None,
    "ChinaCommandCenter": None,
    "AmericaWarFactory": FACTORY_ITEM,
    "ChinaWarFactory": FACTORY_ITEM,
    "GLAArmsDealer": FACTORY_ITEM,
    "AmericaStrategyCenter": STRATEGY_ITEM,
    "GLAPalace": STRATEGY_ITEM,
    "ChinaPropagandaCenter": DEFENSE_ITEM,
}


@dataclass(frozen=True)
class ProductionRoute:
    faction: str
    template: str
    facilities: tuple[str, ...]
    general: str | None = None

    def available(self, state, player: int, faction: str, general: str | None) -> bool:
        if self.faction != faction or self.general != general:
            return False
        return all(
            item is None or state.has(item, player)
            for item in (FACILITY_ITEM_BY_TEMPLATE[facility] for facility in self.facilities)
        )


# One ordinary buildable witness per shared item/faction suffices. Do not use
# elite variants with extra science requirements to prove basic group access.
ITEM_PRODUCTION_ROUTES = {
    "Shared Rocket Infantry": (
        ProductionRoute("usa", "AmericaInfantryMissileDefender", ("AmericaBarracks",)),
        ProductionRoute("china", "ChinaInfantryTankHunter", ("ChinaBarracks",)),
        ProductionRoute("gla", "GLAInfantryTunnelDefender", ("GLABarracks",)),
    ),
    "Shared Tanks": (
        ProductionRoute("usa", "AmericaTankCrusader", ("AmericaWarFactory",)),
        ProductionRoute("china", "ChinaTankBattleMaster", ("ChinaWarFactory",)),
        ProductionRoute("gla", "GLATankScorpion", ("GLAArmsDealer",)),
    ),
    "Shared Machine Gun Vehicles": (
        ProductionRoute("china", "ChinaTankGattling", ("ChinaWarFactory",)),
        ProductionRoute("gla", "GLAVehicleQuadCannon", ("GLAArmsDealer",)),
    ),
    "Shared Artillery": (
        ProductionRoute("usa", "AmericaVehicleTomahawk", ("AmericaWarFactory", "AmericaStrategyCenter")),
        ProductionRoute("china", "ChinaVehicleInfernoCannon", ("ChinaWarFactory", "ChinaPropagandaCenter")),
        ProductionRoute("gla", "GLAVehicleRocketBuggy", ("GLAArmsDealer", "GLAPalace")),
    ),
}

# Verified ordinary UNIT_BUILD witnesses in INIZH.big + PatchINI.big, excluding
# absent general units. See scripts/test_archipelago_general_sources.py for the
# read-only archive/menu/prerequisite proof and pinned source hashes.
GENERAL_WITNESS_ITEMS = {
    "air_force": ("AirF_", ("Shared Rocket Infantry", "Shared Artillery")),
    "laser": ("Lazr_", ("Shared Rocket Infantry", "Shared Tanks")),
    "superweapon": ("SupW_", ("Shared Rocket Infantry", "Shared Artillery")),
    "tank": ("Tank_", ("Shared Rocket Infantry", "Shared Tanks", "Shared Machine Gun Vehicles")),
    "infantry": ("Infa_", ("Shared Rocket Infantry", "Shared Artillery")),
    "nuke": ("Nuke_", ("Shared Rocket Infantry", "Shared Tanks", "Shared Machine Gun Vehicles", "Shared Artillery")),
    "toxin": ("Chem_", ("Shared Rocket Infantry", "Shared Tanks", "Shared Machine Gun Vehicles", "Shared Artillery")),
    "demolition": ("Demo_", ("Shared Rocket Infantry", "Shared Tanks", "Shared Machine Gun Vehicles", "Shared Artillery")),
    "stealth": ("Slth_", ("Shared Rocket Infantry", "Shared Machine Gun Vehicles", "Shared Artillery")),
}
for general_id, general_key in enumerate(GENERAL_KEYS):
    prefix, witnessed_items = GENERAL_WITNESS_ITEMS[general_key]
    faction = GENERAL_FACTIONS[general_id]
    for item in witnessed_items:
        base = next(route for route in ITEM_PRODUCTION_ROUTES[item]
                    if route.faction == faction and route.general is None)
        facilities = tuple(prefix + facility for facility in base.facilities)
        for facility, general_facility in zip(base.facilities, facilities):
            FACILITY_ITEM_BY_TEMPLATE[general_facility] = FACILITY_ITEM_BY_TEMPLATE[facility]
        ITEM_PRODUCTION_ROUTES[item] += (ProductionRoute(faction, prefix + base.template, facilities, general_key),)


def validate_starter_generals(value) -> tuple[int, ...]:
    if not isinstance(value, (list, tuple)) or not value:
        raise ValueError("starterGenerals must explicitly list at least one runtime general ID")
    if any(type(general) is not int or not 0 <= general < len(GENERAL_KEYS) for general in value):
        raise ValueError("starterGenerals must contain runtime general IDs 0..8")
    if len(set(value)) != len(value):
        raise ValueError("starterGenerals must not contain duplicates")
    return tuple(sorted(value))


def can_use_unit_item(state, player: int, item: str, faction: str, general: str | None = None) -> bool:
    return state.has(item, player) and any(
        route.available(state, player, faction, general)
        for route in ITEM_PRODUCTION_ROUTES.get(item, ())
    )


def has_unit_route(item: str, faction: str, general: str) -> bool:
    return any(route.faction == faction and route.general == general
               for route in ITEM_PRODUCTION_ROUTES.get(item, ()))
