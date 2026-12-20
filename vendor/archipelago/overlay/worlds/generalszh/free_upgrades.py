"""Separate free upgrade items. Acquisition never unlocks a research building."""
from dataclasses import dataclass
from .foundry_source import GENERAL_ROUTES, Route, general_key, unit_buildable, unit_matches_route
from .production import GENERAL_KEYS, validate_starter_generals

POLICY = {'schemaVersion': 3, 'delivery': 'free'}
MODEL = 'generalszh-foundry-free-upgrades-v3'
PROMOTIONS_MODEL = 'generalszh-foundry-free-upgrades-promotions-v3'


@dataclass(frozen=True)
class FreeUpgrade:
    id: int
    key: str
    item_name: str
    native_name: str
    kind: str
    generals: tuple[str, ...]
    catalog_version: int = 1
    required_group: str = ''


# Reserved independent IDs; Buggy Ammo is not Vehicle Upgrades or a building.
_INITIAL = (
    FreeUpgrade(270100300, 'tank_autoloader', 'Autoloader', 'Tank_Upgrade_ChinaTankAutoLoader', 'PLAYER', ('tank',)),
    FreeUpgrade(270100301, 'countermeasures', 'Countermeasures', 'Upgrade_AmericaCountermeasures', 'PLAYER', ('air_force','laser','superweapon')),
    FreeUpgrade(270100302, 'battle_drones', 'Battle Drones', 'Upgrade_AmericaBattleDrone', 'OBJECT', ('air_force','laser','superweapon')),
    FreeUpgrade(270100303, 'buggy_ammo', 'Buggy Ammo', 'Upgrade_GLABuggyAmmo', 'PLAYER', ('toxin','demolition','stealth')),
)
# Native owner upgrades also affect real projectiles and child units. These
# witnesses restrict applicability; they do not establish combat counters.
from .free_upgrade_effects import EFFECTS as _EFFECTS
_ADDITIONS = (
    ('advanced_training', 'Advanced Training', 'Upgrade_AmericaAdvancedTraining'),
    ('composite_armor', 'Composite Armor', 'Upgrade_AmericaCompositeArmor'),
    ('flashbangs', 'Flashbangs', 'Upgrade_AmericaRangerFlashBangGrenade'),
    ('tow_missiles', 'TOW Missiles', 'Upgrade_AmericaTOWMissile'),
    ('aircraft_armor', 'Aircraft Armor', 'Upgrade_ChinaAircraftArmor'),
    ('black_napalm', 'Black Napalm', 'Upgrade_ChinaBlackNapalm'),
    ('chain_guns', 'Chain Guns', 'Upgrade_ChinaChainGuns'),
    ('nuclear_tanks', 'Nuclear Tanks', 'Upgrade_ChinaNuclearTanks'),
    ('subliminal_messaging', 'Subliminal Messaging', 'Upgrade_ChinaSubliminalMessaging'),
    ('uranium_shells', 'Uranium Shells', 'Upgrade_ChinaUraniumShells'),
    ('rocket_pods', 'Rocket Pods', 'Upgrade_ComancheRocketPods'),
    ('ap_bullets', 'AP Bullets', 'Upgrade_GLAAPBullets'),
    ('ap_rockets', 'AP Rockets', 'Upgrade_GLAAPRockets'),
    ('anthrax_beta', 'Anthrax Beta', 'Upgrade_GLAAnthraxBeta'),
    ('arm_the_mob', 'Arm the Mob', 'Upgrade_GLAArmTheMob'),
    ('junk_repair', 'Junk Repair', 'Upgrade_GLAJunkRepair'),
    ('scorpion_rockets', 'Scorpion Rockets', 'Upgrade_GLAScorpionRocket'),
    ('capture_building', 'Capture Building', 'Upgrade_InfantryCaptureBuilding'),
    ('nationalism', 'Nationalism', 'Upgrade_Nationalism'),
    ('laser_missiles', 'Laser Missiles', 'Upgrade_AmericaLaserMissiles'),
    ('drone_armor', 'Drone Armor', 'Upgrade_AmericaDroneArmor'),
    ('land_mines', 'Land Mines', 'Upgrade_ChinaMines'),
)
UPGRADES = _INITIAL + tuple(FreeUpgrade(270100304+i, key, label, native,
    'OBJECT' if key == 'land_mines' else 'PLAYER', tuple(sorted(_EFFECTS[native])), 2)
    for i, (key, label, native) in enumerate(_ADDITIONS))

# Existing verified ordinary build menus, not beta/cinematic/script-only units.
DRONE_TEMPLATES = {
    'air_force': ('AirF_AmericaTankAvenger','AirF_AmericaTankMicrowave','AirF_AmericaVehicleHumvee','AirF_AmericaVehicleMedic','AirF_AmericaVehicleTomahawk'),
    'laser': ('Lazr_AmericaTankAvenger','Lazr_AmericaTankCrusader','Lazr_AmericaTankMicrowave','Lazr_AmericaVehicleHumvee','Lazr_AmericaVehicleMedic'),
    'superweapon': ('SupW_AmericaTankAvenger','SupW_AmericaTankMicrowave','SupW_AmericaVehicleHumvee','SupW_AmericaVehicleMedic','SupW_AmericaVehicleTomahawk'),
}
_OVERLORD = {'nuke': ('Nuke_ChinaTankOverlord',)}
_GATTLING = {**_OVERLORD, 'tank': ('Tank_ChinaTankEmperor',)}
_CHINA_RADAR = {'infantry': ('Infa_ChinaCommandCenter',), 'nuke': ('Nuke_ChinaCommandCenter',), 'tank': ('Tank_ChinaCommandCenter',)}
_GLA_SCAN = {g: (prefix+'_GLAVehicleRadarVan',) for g,prefix in
             (('toxin','Chem'),('demolition','Demo'),('stealth','Slth'))}
UPGRADES += (
    FreeUpgrade(270100326,'scout_drones','Scout Drones','Upgrade_AmericaScoutDrone','OBJECT',tuple(DRONE_TEMPLATES),3),
    FreeUpgrade(270100327,'overlord_bunker','Overlord Bunker','Upgrade_ChinaOverlordBattleBunker','OBJECT',('nuke',),3),
    FreeUpgrade(270100328,'overlord_gattling','Overlord Gattling Cannon','Upgrade_ChinaOverlordGattlingCannon','OBJECT',('nuke','tank'),3),
    FreeUpgrade(270100329,'overlord_tower','Overlord Propaganda Tower','Upgrade_ChinaOverlordPropagandaTower','OBJECT',('nuke',),3),
)
# These effects derive from the existing Radar group receipt, never extra items
# or extra sequence numbers. Baseline USA/GLA radar remains native and intrinsic.
GROUP_EFFECTS = (
    FreeUpgrade(270100005,'china_radar','Upgrade Radar','Upgrade_ChinaRadar','OBJECT',tuple(_CHINA_RADAR),3,'Upgrade_Radar'),
    FreeUpgrade(270100005,'radar_scan','Upgrade Radar','Upgrade_GLARadarVanScan','PLAYER',tuple(_GLA_SCAN),3,'Upgrade_Radar'),
)
BY_KEY = {r.key:r for r in (*UPGRADES,*GROUP_EFFECTS)}
BY_NATIVE = {r.native_name:r for r in (*UPGRADES,*GROUP_EFFECTS)}
BY_ITEM = {r.item_name:r for r in UPGRADES}
# Stable per-vehicle choice codes; unmanaged Hellfire is a conflict, not a grant.
ADDONS = {'battle_drones': (1,1), 'scout_drones': (1,2), 'overlord_bunker': (2,4),
          'overlord_gattling': (2,5), 'overlord_tower': (2,6)}
NATIVE_ADDONS = ((1,1,'Upgrade_AmericaBattleDrone'),(1,2,'Upgrade_AmericaScoutDrone'),
    (1,3,'Upgrade_AmericaHellfireDrone'),(2,4,'Upgrade_ChinaOverlordBattleBunker'),
    (2,5,'Upgrade_ChinaOverlordGattlingCannon'),(2,6,'Upgrade_ChinaOverlordPropagandaTower'))
COMBAT_TEMPLATES = {
    'tank_autoloader': {'tank': ('Tank_ChinaTankBattleMaster',)},
    'countermeasures': {'air_force': ('AirF_AmericaVehicleComanche',), 'laser': ('Lazr_AmericaVehicleComanche',), 'superweapon': ('SupW_AmericaVehicleComanche',)},
    'battle_drones': DRONE_TEMPLATES,
    'buggy_ammo': {'toxin': ('Chem_GLAVehicleRocketBuggy',), 'demolition': ('Demo_GLAVehicleRocketBuggy',), 'stealth': ('Slth_GLAVehicleRocketBuggy',)},
}


COMBAT_TEMPLATES.update({r.key: _EFFECTS[r.native_name] for r in UPGRADES if r.catalog_version == 2})
OBJECT_TARGETS = {'battle_drones': DRONE_TEMPLATES, 'land_mines': _EFFECTS['Upgrade_ChinaMines']}
COMBAT_TEMPLATES.update(scout_drones=DRONE_TEMPLATES,overlord_bunker=_OVERLORD,
    overlord_gattling=_GATTLING,overlord_tower=_OVERLORD,china_radar=_CHINA_RADAR,radar_scan=_GLA_SCAN)
OBJECT_TARGETS.update({key:COMBAT_TEMPLATES[key] for key in
    ('scout_drones','overlord_bunker','overlord_gattling','overlord_tower','china_radar')})


def validate_policy(policy):
    if (not isinstance(policy, dict) or set(policy) != {'schemaVersion','delivery'}
        or type(policy.get('schemaVersion')) is not int or policy['schemaVersion'] not in (1,2,3)
        or policy.get('delivery') != 'free'):
        raise ValueError('Unsupported free-upgrade delivery policy')
    return 'free' if policy['schemaVersion'] == 1 else 'free-v'+str(policy['schemaVersion'])


def policy_model(policy, shuffled=False):
    validate_policy(policy)
    if shuffled == 'shuffled_optional':
        from .optional_promotions import MODEL as OPTIONAL_MODEL
        if policy != POLICY:
            raise ValueError('Optional promotions require the current free-upgrade catalog')
        return OPTIONAL_MODEL
    if isinstance(shuffled, str):
        if shuffled not in ('earned', 'shuffled'):
            raise ValueError('Unknown promotion mode')
        shuffled = shuffled == 'shuffled'
    return ('generalszh-foundry-free-upgrades-promotions-v' if shuffled else
            'generalszh-foundry-free-upgrades-v') + str(policy['schemaVersion'])


def selected_items(starters, source=None):
    selected = {GENERAL_KEYS[n] for n in validate_starter_generals(starters)}
    return [r.item_name for r in UPGRADES if any(g in selected and (source is None or any(
        (unit.get('sourceBuildFacts', {}).get('engineLabel') in COMBAT_TEMPLATES[r.key].get(g, ())
         or (r.key == 'land_mines' and unit.get('sourceBuildFacts', {}).get('status') == 'verified'))
        and unit_matches_route(unit, Route(*GENERAL_ROUTES[g])) for unit in source.get('unitBuildRules', [])))
        for g in r.generals)]


def can_field_upgrade(state_has, player, unit, route, native_upgrade, *,scope_policy=None,count=None,unit_access=None):
    """Free acquisition removes only purchase gates, never the unit's own needs."""
    if scope_policy:
        from .roster_scope import can_field_upgrade as scoped
        return scoped(state_has,player,unit,route,native_upgrade,scope_policy,count,unit_access)
    row = BY_NATIVE.get(native_upgrade)
    general = next((key for key in row.generals if GENERAL_ROUTES[key][0] == route.faction
        and general_key(GENERAL_ROUTES[key][1]) == general_key(route.general)), None) if row else None
    label = unit.get('sourceBuildFacts', {}).get('engineLabel')
    return bool(row and general and label in COMBAT_TEMPLATES[row.key].get(general, ())
        and state_has(row.item_name, player)
        and (row.key != 'drone_armor' or state_has('Battle Drones', player) or state_has('Scout Drones', player))
        and (unit_access or unit_buildable)(state_has, player, unit, route))


def can_use_upgrade(state, player, unit, route, native_upgrade):
    """Actual AP CollectionState adapter; no purchase facility/cost requirement."""
    from .item_groups import ITEM_BINDINGS
    def has(name, owner):
        binding = ITEM_BINDINGS.get(name)
        return bool((binding and state.has(binding[0], owner))
                    or ((name in BY_ITEM or name == 'Upgrade Radar') and state.has(name, owner)))
    return can_field_upgrade(has, player, unit, route, native_upgrade)
