"""Stable IDs for existing native unlock groups. Never renumber these entries."""

ITEM_BINDINGS = {
    'Shared_RocketInfantry': ('Shared Rocket Infantry', 270100001),
    'Shared_Tanks': ('Shared Tanks', 270100002),
    'Shared_MachineGunVehicles': ('Shared Machine Gun Vehicles', 270100003),
    'Shared_Artillery': ('Shared Artillery', 270100004),
    'Upgrade_Radar': ('Upgrade Radar', 270100005),
    'Shared_WarFactoriesArmsDealers': ('Shared War Factories and Arms Dealers', 270100009),
    'Shared_StrategyBuildings': ('Shared Strategy Buildings', 270100010),
    'Shared_BaseDefenses': ('Shared Base Defenses', 270100011),
    'Shared_InfantryVehicles': ('Shared Infantry Vehicles', 270100012),
    'Shared_MiscInfantry': ('Shared Miscellaneous Infantry', 270100013),
    'Shared_MiscVehicles': ('Shared Miscellaneous Vehicles', 270100014),
    'Shared_ComanchesHelixes': ('Shared Helicopters', 270100015),
    'Shared_AirFields': ('Shared Airfields', 270100016),
    'Shared_PlaneTypeAircraft': ('Shared Planes', 270100017),
    'Upgrade_Vehicles': ('Vehicle Upgrades', 270100018),
    'Shared_AltMoneyBuildings': ('Income Buildings', 270100019),
    'Shared_Superweapons': ('Superweapon Buildings', 270100020),
}

# Existing development-fixture contents and their pool remain unchanged.
FOUNDRY_EXTRA_GROUPS = (
    'Shared_InfantryVehicles', 'Shared_MiscInfantry', 'Shared_MiscVehicles',
    'Shared_ComanchesHelixes', 'Shared_AirFields', 'Shared_PlaneTypeAircraft', 'Upgrade_Vehicles',
)
FOUNDRY_EXTRA_GROUPS_SET = frozenset(FOUNDRY_EXTRA_GROUPS)
MISSION_BUILDING_GROUPS = ('Shared_AltMoneyBuildings', 'Shared_Superweapons')


def foundry_extra_item_names(bundle):
    """Include extra groups referenced by verified native build records, not beta labels."""
    groups = set()
    for unit in bundle['authoredSource']['unitBuildRules']:
        facts = unit['sourceBuildFacts']
        if facts['status'] != 'verified':
            continue
        starting = set(facts['startingItemIds'])
        required = set(unit['allRequiredItemIds']) - starting
        if facts['alwaysUnlocked']:
            required -= set(unit.get('sourceUnlockGroupIds', []))
        groups.update(required & FOUNDRY_EXTRA_GROUPS_SET)
        for path in facts['paths']:
            # Enumerate every item atom, including unchosen OR alternatives.
            pending = [path['requirements']]
            while pending:
                node = pending.pop()
                if 'all' in node or 'any' in node:
                    pending.extend(node.get('all', node.get('any', [])))
                elif 'item' in node:
                    item = node['item']
                    if item not in starting and item in FOUNDRY_EXTRA_GROUPS_SET:
                        groups.add(item)
    return [ITEM_BINDINGS[key][0] for key in FOUNDRY_EXTRA_GROUPS if key in groups]
