"""Extract a small native mission-army ledger. Read-only; never launch or qualify play."""
import argparse
from decimal import Decimal
from pathlib import Path
import re

from archipelago_audit_opening_money import field, audit
from archipelago_build_foundry import load_compiler, read, REPO
from archipelago_integration_snapshot import sha
from archipelago_generate_shared_units import inspect, clean, digest
from archipelago_verify_offline_path import write_new

ARMIES = {
    'air_force': {'AirF_AmericaVehicleHumvee':3, 'AirF_AmericaInfantryMissileDefender':9,
                  'AirF_AmericaVehicleMedic':1},
    'tank': {'Tank_ChinaTankBattleMaster':4, 'Tank_ChinaTankGattling':3},
    'toxin': {'Chem_GLATankScorpion':6, 'Chem_GLAVehicleQuadCannon':3},
}

# These extend only the inspected prerequisite closure, not the proposed armies.
EXTRA_TEMPLATES = {
    'air_force': ('AirF_AmericaInfantryRanger',),
    'toxin': ('Chem_GLAVehicleRocketBuggy',),
}


def extract(game_root, source, *, armies=None, extras=None):
    load_compiler()
    from _foundry_offline.economy_openings import STARTS
    from _foundry_offline.foundry_source import GENERAL_ROUTES, general_key
    from _foundry_offline.item_groups import ITEM_BINDINGS
    objects,menus,buttons,pins,duplicates,players=sources=inspect(game_root)
    economy=audit(game_root,sources,ap_ini=(game_root/'Data/INI/Archipelago.ini').read_text())
    armies=ARMIES if armies is None else armies
    extras=EXTRA_TEMPLATES if extras is None else extras
    starts={s.general:s for s in STARTS if s.general in armies}
    templates={}; problems=[]
    base=re.search(r'^AlwaysUnlocked\s*\n(.*?)^End',
        (game_root/'Data/INI/Archipelago.ini').read_text(),re.M|re.S)[1]
    free=set((field(base,'Units') or '').split()+(field(base,'Buildings') or '').split())
    group_items={}
    for name,body in re.findall(r'^UnlockGroup\s+(\w+)\s*\n(.*?)^End',
            (game_root/'Data/INI/Archipelago.ini').read_text(),re.M|re.S):
        for label in (field(body,'Buildings') or '').split():
            if label not in free:
                group_items.setdefault(label,set()).add(name)

    def targets(label):
        body=objects.get(label,'')
        match=re.search(r'^\s*CommandSet\s*=\s*(\w+)',body,re.M)
        menu=menus.get(match[1],'') if match else ''
        found={}
        for button in re.findall(r'^\s*\d+\s*=\s*(\w+)',menu,re.M):
            definition=buttons.get(button,'')
            if field(definition,'Command') in ('UNIT_BUILD','DOZER_CONSTRUCT'):
                found[field(definition,'Object')]=button
        return found

    for general,army in armies.items():
        start=starts[general]; native=players[start.player_template]
        # Prices/work can also be changed by player/science/handicap effects.
        # Do not call an unresolved modifier the native baseline.
        if re.search(r'^\s*Production(?:Cost|Time)Change\w*\s*=',native,re.M):
            problems.append(general+': player price/time modifiers need explicit expansion')
            continue
        builders=targets(start.builder)
        route=GENERAL_ROUTES[general][1]
        units={u['sourceBuildFacts'].get('engineLabel'):u for u in source['unitBuildRules']
            if u['sourceBuildFacts']['status']=='verified'
            and u.get('general')==route and u['unitId']=='unit_'+str(u['sourceBuildFacts'].get('engineLabel'))}
        requested=set(army)|set(extras.get(general,()))|{start.builder,start.command_center,start.supply,start.free_collector}
        if start.power: requested.add(start.power)
        pending=list(requested)
        while pending:
            label=pending.pop()
            if label in templates: continue
            body=objects.get(label)
            if not body or label in duplicates:
                problems.append(label+': inherited/layered or absent definition'); continue
            flags=set((field(body,'KindOf') or '').split())
            building='STRUCTURE' in flags
            paths=[p for p in units.get(label,{}).get('sourceBuildFacts',{}).get('paths',[])
                   if general_key(p['general'])==general_key(route)]
            producers={p['producer'] for p in paths}
            if label in builders: producers={start.builder}
            if label==start.builder: producers={start.command_center}
            if label==start.free_collector and label!=start.builder: producers={start.supply}
            if label==start.command_center: producers={start.builder}
            if len(producers)!=1:
                problems.append(label+': unique legal producer missing'); continue
            producer=next(iter(producers))
            if label not in targets(producer):
                # A free collector need not be the purchasable collector label.
                if label!=start.free_collector:
                    problems.append(label+': not in loaded native producer menu'); continue
            requirements=[]; sciences=[];alternatives=[]
            blocks=re.findall(r'^\s*Prerequisites\s*\n(.*?)^\s*End\s*(?:;[^\n]*)?$',
                              body,re.M|re.S)
            for block in blocks:
                for line in clean(block).splitlines():
                    match=re.fullmatch(r'(Object|Science) = (\w+(?: \w+)*)',line)
                    if not match:
                        problems.append(label+': alternative/unknown prerequisite '+line); continue
                    names=match[2].split()
                    if match[1]=='Object' and len(names)>1:alternatives.append(names)
                    elif len(names)==1:(requirements if match[1]=='Object' else sciences).append(names[0])
                    else:problems.append(label+': alternative native science needs explicit review')
            cost=field(body,'BuildCost'); work=field(body,'BuildTime')
            if cost is None or work is None:
                problems.append(label+': missing price/work'); continue
            category=('building' if building else 'collector' if 'HARVESTER' in flags
                      else 'aircraft' if 'AIRCRAFT' in flags else 'infantry' if 'INFANTRY' in flags else 'vehicle')
            items=[]
            for key in sorted(group_items.get(label,set())):
                if key not in ITEM_BINDINGS:
                    problems.append(label+': unsupported building item '+key)
                else: items.append(ITEM_BINDINGS[key][0])
            fact=dict(cost=int(cost),workFrames=int(Decimal(work)*30),category=category,
                producer=producer,requires=requirements,power=int(field(body,'EnergyProduction') or 0),
                items=items,sciences=sciences,sourceRef='loaded-objects:'+label,
                definitionHash=digest(clean(body)))
            # Preserve relevant native modules verbatim after comment removal.
            # Dock delays/capacity are not a map-specific income rate.
            modules=re.findall(r'^\s*Behavior\s*=\s*(\w+)\b[^\n]*\n(.*?)^\s*End\s*(?:;[^\n]*)?$',body,re.M|re.S)
            fact['sourceModules']=[dict(kind=kind,body=clean(module)) for kind,module in modules
                if kind in ('WorkerAIUpdate','SupplyAIUpdate','ChinookAIUpdate',
                            'SupplyWarehouseDockUpdate','SupplyCenterDockUpdate',
                            'TransportContain','ObjectCreationUpgrade','WeaponSetUpgrade',
                            'AutoDepositUpdate')]
            deposits=[module for kind,module in modules if kind=='AutoDepositUpdate']
            if deposits:
                if (len(deposits)!=1 or field(deposits[0],'DepositAmount') is None
                        or field(deposits[0],'DepositTiming') is None
                        or (field(deposits[0],'ActualMoney') or 'Yes').lower()!='yes'):
                    problems.append(label+': unproved recurring income')
                else:
                    fact['recurringIncome']=dict(kind='native_auto_deposit',
                        amount=int(field(deposits[0],'DepositAmount')),
                        periodFrames=int(Decimal(field(deposits[0],'DepositTiming'))*30/1000),
                        sourceRef='loaded-objects:'+label+':AutoDepositUpdate')
            if label in units: fact['unitId']=units[label]['unitId']
            if label==start.free_collector and category=='collector' and label not in units:
                permission_source=REPO/'GeneralsMD/Code/GameEngine/Source/GameLogic/ArchipelagoState.cpp'
                native_permission=permission_source.read_text()
                # Retail's free AFG_ supply Chinook is absent from the combat
                # catalog. Its native economy permission is not a combat alias.
                guard='if ((endsWithNoCase(templateName, "Chinook") || containsNoCase(templateName, "Chinook")) && !containsNoCase(templateName, "Battle"))'
                if not (label.endswith('Chinook') and 'Battle' not in label and guard in native_permission):
                    problems.append(label+': native collector permission unproved')
                else:
                    fact['nativeEconomyPermission']=dict(kind='supply_chinook_always_unlocked',
                        sourceRef='ArchipelagoState.cpp:isAlwaysUnlocked supply-Chinook fallback',
                        sourceHash=sha(permission_source))
            if alternatives:fact['requiresAny']=alternatives
            spawn=re.findall(r'^\s*Behavior\s*=\s*SpawnBehavior\b[^\n]*\n(.*?)^\s*End\s*(?:;[^\n]*)?$',body,re.M|re.S)
            if label==start.supply:
                if len(spawn)!=1 or field(spawn[0],'SpawnTemplateName')!=start.free_collector:
                    problems.append(label+': unexpected free collector')
                else: fact['freeChildren']={start.free_collector:1}
            templates[label]=fact
            pending.extend(x for x in [producer,*requirements,*[x for choices in alternatives for x in choices]] if x not in templates)
    rows=[]
    for general,army in armies.items():
        missing=sorted(set(army)-templates.keys())
        rows.append(dict(general=general,army=army,missing=missing,
            armyCost=None if missing else sum(templates[k]['cost']*v for k,v in army.items()),
            queueWorkFrames=None if missing else {
                producer:sum(templates[k]['workFrames']*v for k,v in army.items() if templates[k]['producer']==producer)
                for producer in sorted({templates[k]['producer'] for k in army})},
            tacticQualified=False))
    return dict(schemaVersion=1,kind='generalsap_mission_mechanical_ledger',
        sourceHash=digest(source),retailHashes=pins,templates=templates,armies=rows,
        starts={k:dict(assets={s.command_center:1,s.builder:1},nativeCash={}) for k,s in starts.items()},
        incomeSources={},economyAudit=economy,unresolved=sorted(set(problems)),
        limitations=['Supply travel, deposits, finite stock and threats must be bound to a specific map plan',
            'Extracted collection capacities and dock delays do not establish safe travel, deposit timing or throughput',
            'Work is ordinary full-power single-facility baseline; no unearned science/handicap bonus',
            'Army quantities are reviewed design estimates, not observed successful forces'],
        launchedGame=False,gameplayQualified=False)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('game-root','source','out'): parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args()
    if args.out.exists(): raise ValueError('Fresh output required')
    document=read(args.source)
    result=extract(args.game_root,document.get('authoredSource',document)); write_new(args.out,result)
    print('Read-only native ledger:',len(result['templates']),'templates;',len(result['unresolved']),'unresolved facts')
