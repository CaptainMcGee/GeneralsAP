"""Read native purchase menus and count proposed pools; never generate or launch."""
from collections import defaultdict
from dataclasses import replace
from itertools import product
from pathlib import Path
import argparse
import json
import re

from archipelago_build_foundry import REPO, load_compiler, read
from archipelago_generate_shared_units import inspect, digest, clean, blocks
from archipelago_audit_opening_money import field
from archipelago_verify_offline_path import write_new
from wnd_workbench import parse_big_index

REVIEW_NOTES = {
    'Upgrade_AmericaHellfireDrone':'Exclusive vehicle drone choice; preserve Battle/Scout Drone choices and Drone Armor dependencies.',
    'Upgrade_ChinaHelixBattleBunker':'Exclusive Helix attachment; Infantry has its own bunker variant, not a second item for other generals.',
    'Upgrade_ChinaHelixGattlingCannon':'Exclusive Helix attachment; never combine mutually exclusive attachments.',
    'Upgrade_ChinaHelixPropagandaTower':'Exclusive Helix attachment; never combine mutually exclusive attachments.',
    'Upgrade_ChinaEMPMines':'Requires an appropriate building and the ordinary mines stage.',
    'Upgrade_ChinaSatelliteHackOne':'Two ordered native levels, not two copies of the level-one effect.',
    'Upgrade_AmericaMOAB':'Retain the separate Fuel Air Bomb permission and native cooldown; receiving this cannot cast the power.',
    'Upgrade_AmericaSupplyLines':'Native income improvement; do not double-apply a separate AP income modifier.',
    'Upgrade_GLAWorkerShoes':'Native Worker collection improvement; do not double-apply a separate AP income modifier.',
    'Upgrade_Nationalism':'Infantry Fanaticism is a general-specific effect; do not remove its innate Nationalism.',
    'Chem_Upgrade_GLAAnthraxGamma':'Toxin-specific research; do not remove innate Anthrax Beta.',
}

INTERNAL = {
    'Upgrade_BecomeRealGLAArmsDealer','Upgrade_BecomeRealGLABarracks',
    'Upgrade_BecomeRealGLABlackMarket','Upgrade_BecomeRealGLACommandCenter',
    'Upgrade_BecomeRealGLASupplyStash','Upgrade_GLAWorkerFakeCommandSet',
    'Upgrade_GLAWorkerRealCommandSet',
}
# Shared permission families preserve variant-specific effects, not equal stats.
FAMILIES = {
    'SupW_Upgrade_AmericaAdvancedControlRods':'Upgrade_AmericaAdvancedControlRods',
    'Upgrade_Infa_ChinaHelixBattleBunker':'Upgrade_ChinaHelixBattleBunker',
    'Upgrade_Fanaticism':'Upgrade_Nationalism',
    'Upgrade_ChinaSatelliteHackTwo':'Upgrade_ChinaSatelliteHackOne',
}
NAMES = {
    'AirF_Upgrade_StealthComanche':'Stealth Comanche',
    'Chem_Upgrade_GLAAnthraxGamma':'Anthrax Gamma',
    'Demo_Upgrade_SuicideBomb':'Demolition upgrade',
    'Nuke_Upgrade_HelixNukeBomb':'Helix Nuclear Bomb',
    'Upgrade_AmericaAdvancedControlRods':'Advanced Control Rods',
    'Upgrade_AmericaBunkerBusters':'Bunker Busters',
    'Upgrade_AmericaChemicalSuits':'Chemical Suits',
    'Upgrade_AmericaHellfireDrone':'Hellfire Drones',
    'Upgrade_AmericaMOAB':'MOAB',
    'Upgrade_AmericaSentryDroneGun':'Sentry Drone Gun',
    'Upgrade_AmericaSupplyLines':'Supply Lines',
    'Upgrade_ChinaEMPMines':'EMP Mines',
    'Upgrade_ChinaHelixBattleBunker':'Helix Battle Bunker',
    'Upgrade_ChinaHelixGattlingCannon':'Helix Gattling Cannon',
    'Upgrade_ChinaHelixPropagandaTower':'Helix Propaganda Tower',
    'Upgrade_ChinaIsotopeStability':'Isotope Stability',
    'Upgrade_ChinaNeutronShells':'Neutron Shells',
    'Upgrade_ChinaSatelliteHackOne':'Progressive Satellite Hack',
    'Upgrade_ChinaTacticalNukeMig':'Tactical Nuclear MiG',
    'Upgrade_GLABombTruckBioBomb':'Bomb Truck Biological Payload',
    'Upgrade_GLABombTruckHighExplosiveBomb':'Bomb Truck High Explosive Payload',
    'Upgrade_GLACamoNetting':'Camo Netting',
    'Upgrade_GLAFortifiedStructure':'Fortified Structures',
    'Upgrade_GLAWorkerShoes':'Worker Shoes',
    'Upgrade_HelixNapalmBomb':'Helix Napalm Bomb',
}


def camp_checks(camps_per_mission, roots=8):
    if type(camps_per_mission) is not int or not 1<=camps_per_mission<=100:
        raise ValueError('Camp slots must fit existing identity registry')
    if type(roots) is not int or not 1<=roots<=99: raise ValueError('Invalid root count')
    return 8*camps_per_mission*roots+7


def audit(root, bundle):
    load_compiler()
    from _foundry_offline.economy_openings import STARTS
    from _foundry_offline.free_upgrades import BY_NATIVE, GROUP_EFFECTS, selected_items as upgrades
    from _foundry_offline.optional_promotions import selected_items as powers
    from _foundry_offline.individual_units import selected_items as units
    from _foundry_offline.foundry_source import GENERAL_ROUTES, general_key, unit_matches_route, Route
    from _foundry_offline.production import GENERAL_KEYS
    from _foundry_offline.item_groups import ITEM_BINDINGS
    from _foundry_offline.permanent_rewards import RewardPolicy, PoolMismatch
    from _foundry_offline.reward_pool import plan_pool
    source=bundle['authoredSource']
    objects,menus,buttons,pins,_,players=inspect(root)
    definitions={}
    for archive in ('INIZH.big','PatchINI.big'):
        raw=(root/archive).read_bytes()
        for name,offset,size in parse_big_index(root/archive):
            if name.replace('\\','/').lower()=='data/ini/upgrade.ini':
                definitions.update(blocks(raw[offset:offset+size].decode('cp1252'),'Upgrade'))
    loose=root/'Data/INI/Upgrade.ini'
    if loose.is_file(): definitions.update(blocks(loose.read_text(encoding='cp1252'),'Upgrade'))
    found=defaultdict(list); unresolved=[]
    for start in STARTS:
        pending=[start.command_center,start.builder];seen=set()
        while pending:
            label=pending.pop()
            if label in seen: continue
            seen.add(label)
            if label not in objects:
                unresolved.append({'general':start.general,'object':label,'reason':'Inherited/absent object needs separate review'})
                continue
            for menu in re.findall(r'^\s*CommandSet\s*=\s*(\w+)',objects[label],re.M):
                if menu not in menus:
                    unresolved.append(dict(general=start.general,object=label,menu=menu,reason='Missing command set'))
                for button in re.findall(r'^\s*\d+\s*=\s*(\w+)',menus.get(menu,''),re.M):
                    if button not in buttons:
                        unresolved.append(dict(general=start.general,object=label,button=button,reason='Missing command button'))
                    body=buttons.get(button,''); command=field(body,'Command')
                    upgrade=field(body,'Upgrade')
                    if upgrade and command in ('PLAYER_UPGRADE','OBJECT_UPGRADE'):
                        found[upgrade].append(dict(general=start.general,producer=label,button=button,
                            command=command,buttonHash=digest(clean(body))))
                    if command in ('UNIT_BUILD','DOZER_CONSTRUCT'):
                        target=field(body,'Object')
                        if target and target not in seen: pending.append(target)
    group_effects={r.native_name for r in GROUP_EFFECTS}
    rows=[]; families={}
    for label, paths in sorted(found.items()):
        family=FAMILIES.get(label,label)
        definition=definitions.get(label,'')
        status=('native_menu_operation' if label in INTERNAL else
                'existing_group_effect' if label in group_effects else
                'implemented_ap_item' if label in BY_NATIVE else 'missing_ap_item')
        row=dict(nativeUpgrade=label,family=family,status=status,
            displayName=NAMES.get(family,BY_NATIVE[family].item_name if family in BY_NATIVE else family),
            nativeDefinitionHash=digest(clean(definition)) if definition else None,
            nativeType=field(definition,'Type') or ('PLAYER' if definition else None),cost=field(definition,'BuildCost'),
            buildSeconds=field(definition,'BuildTime'),
            generals=sorted({p['general'] for p in paths}),paths=paths)
        if not definition: unresolved.append({'upgrade':label,'reason':'Upgrade definition missing'})
        rows.append(row)
        if status in ('native_menu_operation','existing_group_effect'):continue
        family_row=families.setdefault(family,dict(id=family,name=row['displayName'],variants=[],generals=set(),
            copies=2 if family=='Upgrade_ChinaSatelliteHackOne' else 1,
            reviewNote=REVIEW_NOTES.get(family,'Preserve native targets and prerequisites; delivery and AP ownership still need verification.')))
        family_row['variants'].append(label);family_row['generals'].update(row['generals'])
    for value in families.values(): value['generals']=sorted(value['generals'])
    categories=set(ITEM_BINDINGS)-{'Upgrade_Radar','Shared_WarFactoriesArmsDealers','Shared_StrategyBuildings',
        'Shared_BaseDefenses','Shared_AirFields','Upgrade_Vehicles'}
    scope_rows=[]
    policy=replace(RewardPolicy(),repairs_enabled=False)
    for selection in product(range(3),range(3,6),range(6,9)):
        general_names=[GENERAL_KEYS[i] for i in selection]
        eligible=[f for f in families.values() if set(f['generals']) & set(general_names)]
        upgrade_copies=sum(f['copies'] for f in eligible)
        grouped_by_general={}
        for general in general_names:
            route=Route(*GENERAL_ROUTES[general]); group_ids=set()
            for u in source['unitBuildRules']:
                facts=u.get('sourceBuildFacts',{})
                if facts.get('status')!='verified' or facts.get('alwaysUnlocked') or not unit_matches_route(u,route):continue
                if any(general_key(p['general'])==general_key(route.general) for p in facts['paths']):
                    group_ids.update(set(u.get('sourceUnlockGroupIds',[])) & categories)
            grouped_by_general[general]=sorted(group_ids)
        current={}
        for mode in ('grouped','individual_shared','individual_general'):
            try: _, report=plan_pool(bundle,replace(policy,unit_unlock_mode=mode),selection,'shuffled_optional')
            except PoolMismatch as error:report=error.report
            current[mode]=report['itemCount']
        old_upgrades=len(upgrades(selection,source))
        implemented_names=set(upgrades(selection,source))
        menu_names={r['displayName'] for r in rows if r['status']=='implemented_ap_item'
                    and set(r['generals']) & set(general_names)}
        per_general_delta=sum(map(len,grouped_by_general.values()))-len(set().union(*map(set,grouped_by_general.values())))
        scope_rows.append(dict(generals=general_names,currentItems=current,
            implementedUpgradeCopies=old_upgrades,proposedUpgradeFamilies=len(eligible),
            nativeMenuItemsMissingSourceApplicability=sorted(menu_names-implemented_names),
            proposedUpgradeCopies=upgrade_copies,promotionCopies=len(powers(selection)),
            individualUnitItems=len(units(selection)),groupedUnitCategories=grouped_by_general,
            proposedItemCeilings={k:n-old_upgrades+upgrade_copies for k,n in current.items()},
            proposedGroupedUnitsPerGeneralCeiling=current['grouped']-old_upgrades+upgrade_copies+per_general_delta,
            upgradeCopiesByGeneral={g:sum(f['copies'] for f in families.values() if g in f['generals']) for g in general_names},
            unitItemsByGeneral={g:len(units((selection[i],))) for i,g in enumerate(general_names)},
            currentGroupedCategories=len(set().union(*map(set,grouped_by_general.values()))),
            proposedGeneralSpecificCategories=sum(map(len,grouped_by_general.values())),
            gaps=[dict(campsPerMission=n,checks=camp_checks(n),
                current={k:camp_checks(n)-v for k,v in current.items()},
                auditedCeiling={k:camp_checks(n)-(v-old_upgrades+upgrade_copies) for k,v in current.items()}) for n in range(6,10)],
            groupedPerGeneralIsMathOnly=True))
    general_rows=[]
    for index,g in enumerate(GENERAL_KEYS):
        selection=next(row for row in scope_rows if g in row['generals'])
        general_rows.append(dict(general=g,individualUnitItems=len(units((index,))),
            unitCategories=selection['groupedUnitCategories'][g],
            implementedUpgradeCopies=len(upgrades((index,),source)),
            auditedUpgradeCopyCeiling=selection['upgradeCopiesByGeneral'][g],
            promotionCopies=len(powers((index,)))))
    return dict(schemaVersion=1,kind='generalsap_native_upgrade_and_pool_audit',retailHashes=pins,
        sourceHash=bundle['sourceHash'],rows=rows,families=list(families.values()),
        nativePurchaseLabels=len(rows),meaningfulFamilies=len(families),
        meaningfulCopies=sum(f['copies'] for f in families.values()),
        unresolved=unresolved,selections=scope_rows,generals=general_rows,
        camps=[dict(campsPerMission=n,checks=camp_checks(n)) for n in range(6,10)],
        caveats=['Missing items are audited candidates, NOT newly implemented delivery.',
            'Variant families dispatch native effects per general; not statistical equivalence.',
            'Fake-building conversions and Worker menu changes stay native, not AP rewards.',
            'Radar effects already belong to Upgrade Radar, never duplicate items.',
            'Destructive-unit and Helix-bomb upgrades may be useful-only; combat-lab exclusions do not erase mission items.',
            'Counts assume one selected general per faction, all8missions, default permanent caps, optional shuffled promotions, no repairs/traps.',
            'Per-general grouped math splits unit categories only; six infrastructure/radar groups remain shared.',
            'Audited item counts are ceilings: purchase-menu availability is not complete AP delivery/target proof. Existing source applicability excludes some menu upgrades.',
            'Innate traits, automatic veterancy, salvage earned in combat, unit modes and purchases/conversions are not extra research rewards.',
            'Six to nine camps fit stable camp/root ID capacity, but exact pool equality remains a blocker until the reward shortage is resolved.',
            'No new general mode, item IDs, effects, camps or generation implemented.'],
        generatedSeed=False,launchedGame=False)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('game-root','bundle','out'):p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args(); result=audit(a.game_root,read(a.bundle));write_new(a.out,result)
    print(json.dumps({k:result[k] for k in ('nativePurchaseLabels','meaningfulFamilies','meaningfulCopies','unresolved','camps')},indent=2))
