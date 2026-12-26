"""Explicit new-seed roster/item scopes. Legacy contracts are not reinterpreted."""
from copy import deepcopy
from .roster_catalog import CATALOG
from .production import GENERAL_KEYS, validate_starter_generals

MODEL='generalszh-foundry-roster-scope-v1'
UNIT_MODES=('grouped','individual_shared','individual_general','grouped_per_general')
CAMP_COUNTS=(6,7,8,9)


def validate(policy,selected=None):
    if (not isinstance(policy,dict) or set(policy)!={'schemaVersion','roster','units','upgrades','campsPerMission','catalogHash'}
            or type(policy['schemaVersion']) is not int or policy['schemaVersion']!=1
            or policy['roster'] not in ('one_per_faction','all_nine') or policy['units'] not in UNIT_MODES
            or policy['upgrades'] not in ('shared','per_general') or policy['catalogHash']!=CATALOG['catalogHash']
            or type(policy['campsPerMission']) is not int or policy['campsPerMission'] not in CAMP_COUNTS):
        raise ValueError('Unsupported roster/unit/research scope policy')
    if selected is not None:
        ids=validate_starter_generals(selected)
        if policy['roster']=='all_nine':
            if ids!=tuple(range(9)):raise ValueError('All-nine policy requires all nine generals')
        elif len(ids)!=3 or len({g//3 for g in ids})!=3:
            raise ValueError('Legacy selection requires one general per faction')
    return policy


def from_options(options):
    get=lambda key,default:getattr(getattr(options,key,None),'value',default)
    roster=get('general_roster',0);upgrades=get('upgrade_unlock_mode',0);camps=get('camps_per_mission',0)
    mode=get('unit_unlock_mode',0)
    if type(roster) is not int or roster not in (0,1) or type(upgrades) is not int or upgrades not in (0,1):
        raise ValueError('Unknown general or research option')
    if type(mode) is not int or not 0<=mode<len(UNIT_MODES):raise ValueError('Unknown unit mode')
    if not (roster or upgrades or camps or mode==3):return None
    return validate(dict(schemaVersion=1,roster=('one_per_faction','all_nine')[roster],
        units=UNIT_MODES[mode],upgrades=('shared','per_general')[upgrades],campsPerMission=camps,
        catalogHash=CATALOG['catalogHash']))


def camps_for_count(bundle, count):
    """Project the first placed camps in registry order for each mission (0 on Boss when Boss camps are disabled)."""
    from .constants import MAP_SLOTS
    if type(count) is not int or count not in CAMP_COUNTS:
        raise ValueError('Choose 6-9 camps per mission')
    selected = []
    for map_key in MAP_SLOTS:
        available = sorted((camp for camp in bundle['camps'] if camp['mapKey'] == map_key),
                           key=lambda camp: bundle['identityRegistry']['camps'][camp['clusterId']]['index'])
        if map_key == 'boss' and len(available) == 0:
            continue
        if len(available) < count:
            raise ValueError(f'{map_key}: {count} placed camps required; only {len(available)} available')
        selected.extend(available[:count])
    return selected


def select_camps(bundle,policy):
    from .foundry_content import digest,validate_bundle
    validate(policy);validate_bundle(bundle)
    selected = camps_for_count(bundle, policy['campsPerMission'])
    result=deepcopy(bundle);result['camps']=deepcopy(selected)
    result['validation'].update(campCount=len(selected),rootCount=sum(len(r['units']) for r in selected))
    result['bundleHash']=digest({k:v for k,v in result.items() if k!='bundleHash'})
    validate_active_camps(result, policy)
    return result


def validate_active_camps(bundle,policy,*,skip_camp_context_review=False):
    from .constants import MAP_SLOTS
    from .mission_readiness import camp_context_review_issue
    validate(policy)
    requested = policy['campsPerMission']
    issues = []
    for key in MAP_SLOTS:
        count=sum(r['mapKey']==key for r in bundle['camps'])
        if key == 'boss' and count == 0:
            continue
        if count != requested:
            raise ValueError(f'{key}: active camp count {count} differs from requested {requested}')
        if not skip_camp_context_review:
            issue = camp_context_review_issue(bundle, key, camp_count=requested)
            if issue is not None:
                issues.append(f'{key}: {issue}')
    if issues:
        raise ValueError(f'Camp review failed for {requested} camps per mission. ' + ' | '.join(issues))


def category_items(selected):
    ids=set(validate_starter_generals(selected))
    return [r for r in CATALOG['categories'] if r['general'] in ids]


def upgrade_items(selected,scope):
    if scope not in ('shared','per_general'):raise ValueError('Unknown research scope')
    ids=set(validate_starter_generals(selected))
    return [r for r in CATALOG['upgrades'] if r['scope']==scope and
        (r['general'] in ids if scope=='per_general' else any(e['itemId']==r['id'] and e['general'] in ids for e in CATALOG['effects']))]


def upgrade_policy(policy):
    validate(policy)
    return dict(schemaVersion=4,delivery='free',scope=policy['upgrades'],catalogHash=CATALOG['catalogHash'])


def receipts(history,selected,scope):
    rows={r['id']:r for r in upgrade_items(selected,scope)};counts={};out=[];last=-1
    for sequence,item_id in history:
        if type(sequence) is not int or sequence<=last or type(item_id) is not int:
            raise ValueError('Invalid research receipt history')
        last=sequence
        if item_id not in rows:raise ValueError('Research item outside selected scope/general')
        row=rows[item_id];counts[item_id]=counts.get(item_id,0)+1
        if counts[item_id]<=row['copies']:
            out.append(dict(sequence=sequence,kind='grant_upgrade',groupId=row['key']+'.level'+str(counts[item_id]),apItemId=item_id))
    return out


def owned_upgrade(has,player,general,native,scope='shared',count=None):
    if general not in GENERAL_KEYS:return False
    g=GENERAL_KEYS.index(general)
    effect=next((r for r in CATALOG['effects'] if r['general']==g and r['native']==native and r['scope']==scope),None)
    if effect is None:return False
    row=next(r for r in CATALOG['upgrades'] if r['id']==effect['itemId'] and r['scope']==scope)
    return bool((count(row['name'],player)>=effect['level'] if count else effect['level']==1 and has(row['name'],player)))


def item_name(key,policy,g):
    from .item_groups import ITEM_BINDINGS
    if policy['upgrades']=='per_general':
        family=next((r['family'] for r in CATALOG['upgrades'] if r['scope']=='shared' and r['name']==key),None)
        if family:
            row=next((r for r in CATALOG['upgrades'] if r['scope']=='per_general' and r['general']==g and r['family']==family),None)
            return row['name'] if row else None
    if policy['units']=='grouped_per_general':
        categories={r['category'] for r in CATALOG['categories']}
        key=next((k for k in categories if k==key or ITEM_BINDINGS[k][0]==key),key)
        if key in categories:
            row=next((r for r in CATALOG['categories'] if r['general']==g and r['category']==key),None)
            return row['name'] if row else None
    return key


def route_has(has,policy,route):
    from .foundry_source import GENERAL_ROUTES,general_key
    if not policy:return has
    g=next((i for i,key in enumerate(GENERAL_KEYS) if GENERAL_ROUTES[key][0]==route.faction and general_key(GENERAL_ROUTES[key][1])==general_key(route.general)),None)
    if g is None:return lambda *args:False
    def scoped(key,player):
        name=item_name(key,policy,g)
        return bool(name is not None and has(name,player))
    return scoped


def mission_items(pack,policy,selected):
    from .mission_readiness import referenced_items
    from .item_groups import ITEM_BINDINGS
    result=set();ids=set(selected)
    for plan in pack['plans']:
        if plan['general'] not in GENERAL_KEYS or GENERAL_KEYS.index(plan['general']) not in ids:continue
        mini={**pack,'plans':[plan]}
        for key in referenced_items(mini):
            name=item_name(key,policy,GENERAL_KEYS.index(plan['general']))
            if name is None:raise ValueError('Mission requires research/category unavailable to its general: '+key)
            name=ITEM_BINDINGS.get(name,(name,))[0]
            result.add(name)
    return result


# INI-verified v4-only and v4-expanded PLAYER upgrade target witnesses.
# Kept outside free_upgrades.py / roster_catalog.py so catalogHash and v1-v3 contracts stay intact.
V4_PLAYER_TARGETS: dict[str, dict[str, tuple[str, ...]]] = {
    'AirF_Upgrade_StealthComanche': {
        'air_force': ('AirF_AmericaVehicleComanche',),
    },
    'Chem_Upgrade_GLAAnthraxGamma': {
        'toxin': (
            'Chem_GLAInfantryRebel',
            'Chem_GLAInfantryTerrorist',
            'Chem_GLAInfantryTunnelDefender',
            'Chem_GLATankScorpion',
            'Chem_GLAVehicleBombTruck',
            'Chem_GLAVehicleCombatBike',
            'Chem_GLAVehicleRocketBuggy',
            'Chem_GLAVehicleScudLauncher',
            'Chem_GLAVehicleToxinTruck',
        ),
    },
    'Demo_Upgrade_SuicideBomb': {
        'demolition': (
            'Demo_GLAInfantryJarmenKell',
            'Demo_GLAInfantryRebel',
            'Demo_GLAInfantryTerrorist',
            'Demo_GLAInfantryTunnelDefender',
            'Demo_GLAInfantryWorker',
            'Demo_GLATankMarauder',
            'Demo_GLATankScorpion',
            'Demo_GLAVehicleBattleBus',
            'Demo_GLAVehicleBombTruck',
            'Demo_GLAVehicleCombatBike',
            'Demo_GLAVehicleQuadCannon',
            'Demo_GLAVehicleRadarVan',
            'Demo_GLAVehicleRocketBuggy',
            'Demo_GLAVehicleScudLauncher',
            'Demo_GLAVehicleToxinTruck',
        ),
    },
    'Tank_Upgrade_ChinaTankAutoLoader': {
        'tank': ('Tank_ChinaTankBattleMaster', 'Tank_ChinaTankEmperor'),
    },
    'Upgrade_AmericaBunkerBusters': {
        'air_force': ('AirF_AmericaJetStealthFighter',),
        'laser': ('Lazr_AmericaJetStealthFighter',),
        'superweapon': ('SupW_AmericaJetStealthFighter',),
    },
    'Upgrade_AmericaChemicalSuits': {
        'air_force': (
            'AirF_AmericaInfantryColonelBurton',
            'AirF_AmericaInfantryMissileDefender',
            'AirF_AmericaInfantryPathfinder',
            'AirF_AmericaInfantryRanger',
        ),
        'laser': (
            'Lazr_AmericaInfantryColonelBurton',
            'Lazr_AmericaInfantryMissileDefender',
            'Lazr_AmericaInfantryPathfinder',
            'Lazr_AmericaInfantryRanger',
        ),
        'superweapon': (
            'SupW_AmericaInfantryColonelBurton',
            'SupW_AmericaInfantryMissileDefender',
            'SupW_AmericaInfantryPathfinder',
            'SupW_AmericaInfantryRanger',
        ),
    },
    'Upgrade_AmericaCountermeasures': {
        'air_force': (
            'AirF_AmericaJetAurora',
            'AirF_AmericaJetRaptor',
            'AirF_AmericaJetStealthFighter',
            'AirF_AmericaVehicleChinook',
            'AirF_AmericaVehicleComanche',
        ),
        'laser': (
            'Lazr_AmericaJetAurora',
            'Lazr_AmericaJetRaptor',
            'Lazr_AmericaJetStealthFighter',
            'Lazr_AmericaVehicleChinook',
            'Lazr_AmericaVehicleComanche',
        ),
        'superweapon': (
            'SupW_AmericaJetAurora',
            'SupW_AmericaJetRaptor',
            'SupW_AmericaJetStealthFighter',
            'SupW_AmericaVehicleChinook',
            'SupW_AmericaVehicleComanche',
        ),
    },
    'Upgrade_AmericaLaserMissiles': {
        'air_force': ('AirF_AmericaJetRaptor', 'AirF_AmericaJetStealthFighter'),
        'laser': ('Lazr_AmericaJetRaptor', 'Lazr_AmericaJetStealthFighter'),
        'superweapon': ('SupW_AmericaJetRaptor', 'SupW_AmericaJetStealthFighter'),
    },
    'Upgrade_AmericaSupplyLines': {
        'air_force': ('AirF_AmericaVehicleChinook',),
        'laser': ('Lazr_AmericaVehicleChinook',),
        'superweapon': ('SupW_AmericaVehicleChinook',),
    },
    'Upgrade_ChinaAircraftArmor': {
        'tank': ('Tank_ChinaJetMIG',),
        'infantry': ('Infa_ChinaJetMIG',),
        'nuke': ('Nuke_ChinaJetMIG',),
    },
    'Upgrade_ChinaChainGuns': {
        'infantry': ('Infa_ChinaInfantryMiniGunner',),
        'nuke': ('Nuke_ChinaTankGattling', 'Nuke_ChinaTankOverlordGattlingCannon', 'Nuke_ChinaVehicleHelix'),
        'tank': ('Tank_ChinaTankGattling', 'Tank_ChinaTankOverlordGattlingCannon', 'Tank_ChinaVehicleHelix'),
    },
    'Upgrade_ChinaIsotopeStability': {
        'nuke': ('Nuke_ChinaTankBattleMaster', 'Nuke_ChinaTankOverlord'),
    },
    'Upgrade_ChinaNeutronShells': {
        'infantry': ('Infa_ChinaVehicleNukeLauncher',),
        'nuke': ('Nuke_ChinaVehicleNukeLauncher',),
    },
    'Upgrade_ChinaSubliminalMessaging': {
        'tank': ('Tank_ChinaTankEmperor', 'Tank_ChinaVehicleHelix'),
        'infantry': ('Infa_ChinaVehicleListeningOutpost', 'Infa_ChinaVehicleTroopCrawler'),
        'nuke': ('Nuke_ChinaTankOverlord', 'Nuke_ChinaTankOverlordPropagandaTower', 'Nuke_ChinaVehicleHelix'),
    },
    'Upgrade_ChinaTacticalNukeMig': {
        'nuke': ('Nuke_ChinaJetMIG',),
    },
    'Upgrade_Fanaticism': {
        'infantry': ('Infa_ChinaInfantryMiniGunner',),
    },
    'Upgrade_GLABuggyAmmo': {
        'toxin': ('Chem_GLAVehicleRocketBuggy',),
        'demolition': ('Demo_GLAVehicleCombatBike', 'Demo_GLAVehicleRocketBuggy'),
        'stealth': ('Slth_GLAVehicleCombatBike', 'Slth_GLAVehicleRocketBuggy'),
    },
    'Upgrade_GLAWorkerShoes': {
        'toxin': ('Chem_GLAInfantryWorker',),
        'demolition': ('Demo_GLAInfantryWorker',),
        'stealth': ('Slth_GLAInfantryWorker',),
    },
}


def player_upgrade_targets(native: str, general: str) -> tuple[str, ...]:
    from .free_upgrades import BY_NATIVE, COMBAT_TEMPLATES
    targets: set[str] = set()
    row = BY_NATIVE.get(native)
    if row is not None:
        targets.update(COMBAT_TEMPLATES.get(row.key, {}).get(general, ()))
    targets.update(V4_PLAYER_TARGETS.get(native, {}).get(general, ()))
    return tuple(sorted(targets))


def all_player_upgrade_targets() -> dict[str, dict[str, list[str]]]:
    natives = sorted({e['native'] for e in CATALOG['effects'] if not e['object']})
    out: dict[str, dict[str, list[str]]] = {}
    for native in natives:
        by_gen: dict[str, list[str]] = {}
        for general in GENERAL_KEYS:
            targets = player_upgrade_targets(native, general)
            if targets:
                by_gen[general] = list(targets)
        if by_gen:
            out[native] = by_gen
    return out


def can_field_upgrade(has,player,unit,route,native,policy,count=None,unit_access=None):
    from .foundry_source import GENERAL_ROUTES,general_key,unit_buildable
    from .free_upgrades import COMBAT_TEMPLATES,GROUP_EFFECTS
    general=next((key for key in GENERAL_KEYS if GENERAL_ROUTES[key][0]==route.faction and general_key(GENERAL_ROUTES[key][1])==general_key(route.general)),None)
    if not general:return False
    group_row=next((r for r in GROUP_EFFECTS if r.native_name==native),None)
    if group_row is not None:
        if unit.get('sourceBuildFacts',{}).get('engineLabel') not in COMBAT_TEMPLATES.get(group_row.key,{}).get(general,()):return False
        if not route_has(has,policy,route)(group_row.required_group,player):return False
        return bool((unit_access or unit_buildable)(has if unit_access else route_has(has,policy,route),player,unit,route))
    if not owned_upgrade(has,player,general,native,policy['upgrades'],count):return False
    if native=='Upgrade_AmericaDroneArmor':
        if not any(owned_upgrade(has,player,general,drone,policy['upgrades'],count)
                   for drone in ('Upgrade_AmericaBattleDrone','Upgrade_AmericaScoutDrone','Upgrade_AmericaHellfireDrone')):
            return False
    effect=next((r for r in CATALOG['effects'] if r['native']==native and r['general']==GENERAL_KEYS.index(general) and r['scope']==policy['upgrades']),None)
    if not effect:return False
    if effect['object'] and unit.get('sourceBuildFacts',{}).get('engineLabel') not in effect['targets']:return False
    # A native PLAYER token may affect projectiles/children rather than the root.
    # Do not claim it is a counter for an arbitrary unit without a target witness.
    if not effect['object']:
        if unit.get('sourceBuildFacts',{}).get('engineLabel') not in player_upgrade_targets(native,general):return False
    return bool((unit_access or unit_buildable)(has if unit_access else route_has(has,policy,route),player,unit,route))
