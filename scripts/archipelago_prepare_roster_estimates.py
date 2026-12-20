"""Source-bound provisional roster economics; no seed, save or gameplay writes.

This deliberately produces a review artifact, never an admitted AP bundle.
"""
import argparse
import hashlib
import re
from copy import deepcopy
from decimal import Decimal, ROUND_CEILING
from pathlib import Path

from archipelago_build_foundry import read
from archipelago_mission_mechanics import extract
from archipelago_verify_offline_path import write_new
from archipelago_prepare_mission_readiness import Purchases, assessment, permission_items
from archipelago_prepare_world_missions import MAPS, stock_for
from archipelago_mission_objectives import matchup_tactics, mission_objective


# Exact variant labels, not substitutions between nominally similar generals.
ROUTES = {
    'air_force': dict(home={'AirF_AmericaInfantryMissileDefender':6,'AirF_AmericaInfantryRanger':4,'AirF_AmericaVehicleHumvee':3,'AirF_AmericaVehicleMedic':1}, attack={'AirF_AmericaVehicleTomahawk':4,'AirF_AmericaVehicleHumvee':3}),
    'laser': dict(home={'Lazr_AmericaInfantryMissileDefender':6,'Lazr_AmericaInfantryRanger':4,'Lazr_AmericaVehicleHumvee':3,'Lazr_AmericaTankAvenger':2}, attack={'Lazr_AmericaTankCrusader':6,'Lazr_AmericaTankAvenger':2}),
    'superweapon': dict(home={'SupW_AmericaInfantryMissileDefender':6,'SupW_AmericaInfantryRanger':4,'SupW_AmericaVehicleHumvee':3,'SupW_AmericaVehicleMedic':1},attack={'SupW_AmericaVehicleTomahawk':4,'SupW_AmericaVehicleHumvee':3}),
    'tank': dict(home={'Tank_ChinaTankBattleMaster':4,'Tank_ChinaTankGattling':4},attack={'Tank_ChinaTankEmperor':3,'Tank_ChinaTankGattling':2}),
    'infantry': dict(home={'Infa_ChinaInfantryMiniGunner':6,'Infa_ChinaInfantryTankHunter':8,'Infa_ChinaVehicleListeningOutpost':3},attack={'Infa_ChinaVehicleInfernoCannon':6,'Infa_ChinaVehicleListeningOutpost':4}),
    'nuke': dict(home={'Nuke_ChinaTankBattleMaster':4,'Nuke_ChinaTankGattling':4},attack={'Nuke_ChinaVehicleInfernoCannon':6,'Nuke_ChinaTankOverlord':3,'Nuke_ChinaTankGattling':2}),
    'toxin': dict(home={'Chem_GLATankScorpion':4,'Chem_GLAVehicleQuadCannon':4,'Chem_GLAInfantryTunnelDefender':6,'Chem_GLAInfantryRebel':2},attack={'Chem_GLAVehicleRocketBuggy':6,'Chem_GLATankScorpion':4,'Chem_GLAVehicleQuadCannon':2}),
    'demolition': dict(home={'Demo_GLATankScorpion':4,'Demo_GLAVehicleQuadCannon':4,'Demo_GLAInfantryTunnelDefender':6,'Demo_GLAInfantryRebel':2},attack={'Demo_GLAVehicleRocketBuggy':6,'Demo_GLATankScorpion':4,'Demo_GLAVehicleQuadCannon':2}),
    'stealth': dict(home={'Slth_GLAVehicleQuadCannon':6,'Slth_GLAInfantryTunnelDefender':8,'Slth_GLAInfantryRebel':4},attack={'Slth_GLAVehicleRocketBuggy':6,'Slth_GLAVehicleQuadCannon':4}),
}
USA = ('air_force', 'laser', 'superweapon')
CHINA = ('tank', 'infantry', 'nuke')
GLA = ('toxin', 'demolition', 'stealth')


def active_module(body, name):
    modules = re.findall(r'^\s*Behavior\s*=\s*' + name + r'\b[^\n]*\n(.*?)^\s*End\s*(?:;[^\n]*)?$', body, re.M | re.S)
    if len(modules) != 1:
        raise ValueError('Unresolved native income module ' + name)
    return modules[0]


def retail_income_ini(game_root, pins, filename):
    from wnd_workbench import parse_big_index
    path = 'Data/INI/' + filename
    if (game_root / path).exists():
        raise ValueError('Unreviewed loose income source ' + path)
    source = None
    for archive in ('INIZH.big', 'PatchINI.big'):
        archive_path = game_root / archive
        for name, offset, size in parse_big_index(archive_path):
            if name.replace('\\', '/').casefold() == path.casefold():
                raw = archive_path.read_bytes()
                if hashlib.sha256(raw).hexdigest() != pins[archive]:
                    raise ValueError('Native income archive changed during inspection')
                source = raw[offset:offset + size].decode('cp1252')
    if source is None:
        raise ValueError('Missing archived income source ' + path)
    return source


def add_native_income_facts(game_root, ledger, objects, menus, buttons):
    from archipelago_audit_opening_money import field
    from archipelago_build_foundry import REPO
    from archipelago_generate_shared_units import blocks
    from archipelago_integration_snapshot import sha

    def frames(milliseconds):
        return int((Decimal(milliseconds) * 30 / 1000).to_integral_value(rounding=ROUND_CEILING))

    templates = ledger['templates']
    ocl_key = 'OCL_AmericaSupplyDropZoneCrateDrop'
    ocl = blocks(retail_income_ini(game_root, ledger['retailHashes'], 'ObjectCreationList.ini'),
                 'ObjectCreationList')[ocl_key]
    if not re.search(r'^\s*DeliverPayload\s*$', ocl, re.M) or field(ocl, 'Payload') != 'SupplyDropZoneCrate 6':
        raise ValueError('Unreviewed Supply Drop Zone cargo')
    crate = blocks(retail_income_ini(game_root, ledger['retailHashes'], 'Crate.ini'), 'Object')['SupplyDropZoneCrate']
    cash = active_module(crate, 'MoneyCrateCollide')
    if field(cash, 'MoneyProvided') != '250':
        raise ValueError('Unreviewed Supply Drop Zone cash value')
    for label, fact in templates.items():
        if label.endswith('_AmericaSupplyDropZone'):
            module = active_module(objects[label], 'OCLUpdate')
            period = frames(field(module, 'MinDelay'))
            if (field(module, 'OCL') != ocl_key or period != frames(field(module, 'MaxDelay'))
                    or field(module, 'CreateAtEdge') != 'Yes' or fact['power'] >= 0):
                raise ValueError('Unreviewed edge delivery for ' + label)
            fact['recurringIncome'] = dict(kind='native_supply_drop', amount=6 * int(field(cash, 'MoneyProvided')),
                periodFrames=period, firstDelayFrames=period,
                sourceRef=f'{label}:OCLUpdate / {ocl_key}:DeliverPayload / SupplyDropZoneCrate:MoneyCrateCollide')
        if label.endswith('_ChinaInfantryHacker'):
            module = active_module(objects[label], 'HackInternetAIUpdate')
            menu = menus[field(objects[label], 'CommandSet')]
            commands = re.findall(r'^\s*\d+\s*=\s*(\w+)', menu, re.M)
            if sum(field(buttons[name], 'Command') == 'HACK_INTERNET' for name in commands) != 1 or not fact.get('unitId'):
                raise ValueError('Unproved paid Internet Hack command for ' + label)
            period = frames(field(module, 'CashUpdateDelay')) + 1
            unpack_max = Decimal(field(module, 'UnpackTime')) * (1 + Decimal(field(module, 'PackUnpackVariationFactor')))
            fact['recurringIncome'] = dict(kind='native_hacker', amount=int(field(module, 'RegularCashAmount')),
                periodFrames=period, firstDelayFrames=frames(unpack_max) + 1 + period,
                sourceRef=f'{label}:HackInternetAIUpdate / loaded HACK_INTERNET button / native unpack and deposit timers')
    paths = ('GeneralsMD/Code/GameEngine/Source/GameLogic/Object/Update/OCLUpdate.cpp',
             'GeneralsMD/Code/GameEngine/Source/GameLogic/Object/Collide/CrateCollide/MoneyCrateCollide.cpp',
             'GeneralsMD/Code/GameEngine/Source/GameLogic/Object/Update/AIUpdate/HackInternetAIUpdate.cpp',
             'GeneralsMD/Code/GameEngine/Source/GameLogic/Object/Update/AutoDepositUpdate.cpp')
    ledger['continuingIncomeSourceHashes'] = {path: sha(REPO / path) for path in paths}
    ledger['continuingIncomeSourceHashes']['loaded Data/INI/Archipelago.ini'] = sha(
        game_root / 'Data/INI/Archipelago.ini')


def modeled_deliveries(mechanics,plan,result,stage):
    """Count scheduled successful trips, not observed native collections."""
    checkpoint=result.get('stages',{}).get(stage)
    if checkpoint is None:return []
    trace={row['action']:row for row in result['trace']}
    deliveries=[]
    for action in plan['actions']:
        if action['kind']!='income' or action['id'] not in trace:continue
        key=action['source'];source=mechanics['incomeSources'][key]
        first=trace[action['id']]['frame']+source['firstDelayFrames']
        percent=source.get('ratePercent',100)
        period=(source['periodFrames']*100+percent-1)//percent
        count=min((source['stock']+source['amount']-1)//source['amount'],max(0,(checkpoint['frame']-first)//period+1))
        deliveries.append(dict(source=key,firstFrame=first,periodFrames=period,numberOfPayments=count,credits=min(source['stock'],count*source['amount']),remainingScheduledStock=source['stock']-min(source['stock'],count*source['amount']),basis='modeled_successful_collection_not_observed'))
    if sum(row['credits'] for row in deliveries)!=checkpoint['income']:
        raise ValueError('Scheduled-delivery summary disagrees with actual resource replay')
    return deliveries


def income_stream(actions, mechanics, opponent, key, producer, *, collector=None):
    native = mechanics['templates'][producer]['recurringIncome']
    method = native['kind']
    period = native['periodFrames']
    first = native.get('firstDelayFrames', period)
    if method == 'native_supply_drop':
        # The native timer launches the delivery. Allow an additional 30 seconds
        # for the provisional flight, parachutes and reserved pickup crew.
        first += 30 * 30
    horizon = 30 * 3600
    crews = {collector: 1} if collector else {}
    required = {} if method == 'native_hacker' else {producer: 1}
    mechanics['incomeSources'][key] = dict(kind=method, producer=producer, mapKey=opponent,
        amount=native['amount'], periodFrames=period, firstDelayFrames=first, horizonFrames=horizon,
        stock=native['amount'] * (horizon // period), requires=required, collectors=crews,
        sourceRef=native['sourceRef'])
    actions.add(key, 'income', source=key)
    return first


def native_ledger(game_root, source):
    armies={general:{**row['home'],**row['attack']} for general,row in ROUTES.items()}
    extras={
        'air_force':('AirF_AmericaSupplyDropZone','AirF_AmericaParticleCannonUplink'),
        'laser':('Lazr_AmericaSupplyDropZone','Lazr_AmericaParticleCannonUplink'),
        'superweapon':('SupW_AmericaSupplyDropZone','SupW_AmericaParticleCannonUplink'),
        'tank':('Tank_ChinaNuclearMissileLauncher','Tank_ChinaVehicleListeningOutpost','Tank_ChinaInfantryHacker'),
        'infantry':('Infa_ChinaNuclearMissileLauncher','Infa_ChinaInfantryHacker'),
        'nuke':('Nuke_ChinaNuclearMissileLauncher','Nuke_ChinaVehicleListeningOutpost','Nuke_ChinaInfantryHacker'),
        'toxin':('Chem_GLABlackMarket','Chem_GLAVehicleRadarVan','Chem_GLAScudStorm'),
        'demolition':('Demo_GLABlackMarket','Demo_GLAVehicleRadarVan','Demo_GLAScudStorm'),
        'stealth':('Slth_GLABlackMarket','Slth_GLAVehicleRadarVan','Slth_GLAScudStorm'),
    }
    ledger=extract(game_root,source,armies=armies,extras=extras)
    # Contained passengers are part of a paid transport, never independent
    # free home units when that transport leaves for the objective.
    from archipelago_generate_shared_units import inspect
    from archipelago_audit_opening_money import field
    objects,menus,buttons,*_=inspect(game_root)
    for label,fact in ledger['templates'].items():
        payload=dict((child,int(count)) for child,count in re.findall(r'^\s*InitialPayload\s*=\s*(\w+)\s+(\d+)',objects[label],re.M))
        if payload:fact['nativeInitialPayload']=payload
        detector=re.search(r'^\s*Behavior\s*=\s*StealthDetectorUpdate\b[^\n]*\n(.*?)^\s*End\s*(?:;[^\n]*)?$',objects[label],re.M|re.S)
        if detector:
            fact['nativeDetection']=dict(range=field(detector[1],'DetectionRange'),periodMilliseconds=field(detector[1],'DetectionRate'),initiallyDisabled=(field(detector[1],'InitiallyDisabled') or 'No').lower()=='yes',extraRequiredKindOf=field(detector[1],'ExtraRequiredKindOf'),extraForbiddenKindOf=field(detector[1],'ExtraForbiddenKindOf'))
    add_native_income_facts(game_root, ledger, objects, menus, buttons)
    return ledger


def prepare_cases(content, ledger, source_audit, decoded, terrain, *, boss_conventional=False, early_aa=True, extra_collector=False, usa_scout=False, gla_dock_hold=False, tank_conventional=False, boss_markets=0, continuing_income=False, economy_policy=None):
    """Replay candidate costs separately from tactical/AP admission.

    A successful replay establishes resource consistency only. In particular a
    buy order cannot establish first-contact survival or objective access.
    """
    from archipelago_build_foundry import load_compiler
    load_compiler()
    from _foundry_offline import mission_readiness as m
    from _foundry_offline.economy_openings import BY_GENERAL
    from _foundry_offline.foundry_source import GENERAL_ROUTES, Route, unit_rules_by_id
    from _foundry_offline.native_mission_routes import native_route_can_enter
    from _foundry_offline.permanent_rewards import RewardPolicy, current_world_economy, STANDARD_STARTING_MONEY_CAP
    from _foundry_offline.reward_access import unit_access
    from _foundry_offline.item_groups import ITEM_BINDINGS
    if extra_collector and not boss_conventional:raise ValueError('Extra collector comparison is restricted to the six conventional Boss cases')
    if usa_scout and boss_conventional:raise ValueError('Scout receipt comparison is restricted to USA versus Stealth')
    if type(boss_markets) is not int or boss_markets not in (0,1,2):
        raise ValueError('Boss market comparison uses one or two paid markets')
    gla_dock_hold = gla_dock_hold or bool(boss_markets)
    if sum((boss_conventional,usa_scout,gla_dock_hold,tank_conventional,continuing_income))>1:raise ValueError('Choose one optional comparison family')
    if ledger['unresolved']:raise ValueError('Unresolved native facts: '+repr(ledger['unresolved']))
    if ledger['sourceHash']!=content['sourceHash']:raise ValueError('Mismatched authored source')
    facts=ledger['templates']; units=unit_rules_by_id(content['authoredSource'])
    sources={row['mapKey']:row for row in source_audit['maps']}
    terrains={row['mapKey']:row for row in terrain['maps']}
    policy=economy_policy or current_world_economy(RewardPolicy(initial_cash=5000,starting_money_cap=STANDARD_STARTING_MONEY_CAP,supply_economy_enabled=True,supply_economy_version=2))
    if policy.initial_cash!=5000:raise ValueError('These roster openings are authored for the $5000 base')
    if continuing_income and policy.unit_unlock_mode != 'grouped':
        raise ValueError('Continuing income comparison uses the grouped entry-aware reward policy')
    field=unit_access(content,policy)
    cases=[]
    for general, spec in ROUTES.items():
        start=BY_GENERAL[general]
        route=Route(*GENERAL_ROUTES[general],native_science_has=lambda _:False)
        for opponent,map_name in MAPS.items():
            if boss_markets and opponent!='boss':continue
            if gla_dock_hold and general not in ('toxin','demolition','stealth'):continue
            if tank_conventional and (general!='tank' or opponent=='boss'):continue
            if usa_scout and (opponent!='stealth' or general not in ('air_force','laser','superweapon')):continue
            if boss_conventional and (opponent!='boss' or start.power is None):continue
            if not native_route_can_enter(opponent,route):continue
            row=sources[opponent]; native=decoded[map_name]
            objective_binding=mission_objective(opponent,general,native)
            if row['mapSha256']!=native['mapSha256'] or terrains[opponent]['mapSha256']!=native['mapSha256']:
                raise ValueError('Mismatched native map source')
            dock,amount=stock_for(row)
            connection=next(x for x in terrains[opponent]['nearbySupplies'] if x['uniqueId']==dock['uniqueId'])
            if connection['terrainOnlyGroundConnection'] is not True:raise ValueError('Unreviewed home dock connection')
            key=opponent+'-'+general
            pack=dict(kind=m.KIND,nativeDifficulty='normal',schemaVersion=4,sourceHash=content['sourceHash'],mechanics=dict(templates=deepcopy(facts),starts=deepcopy(ledger['starts']),incomeSources={},supplyStocks={key:dict(amount=amount,mapKey=opponent,sourceRef=map_name+':'+dock['uniqueId'])}),plans=[])
            home=deepcopy(spec['home']); attack=deepcopy(spec['attack'])
            if boss_conventional and general=='infantry':
                if facts['Infa_ChinaVehicleListeningOutpost'].get('nativeInitialPayload')!={'Infa_ChinaInfantryTankHunter':3}:
                    raise ValueError('Changed native Attack Outpost payload')
                home.pop('Infa_ChinaInfantryTankHunter')
            if boss_conventional and general=='nuke':
                attack.pop('Nuke_ChinaTankOverlord')
                attack['Nuke_ChinaTankBattleMaster']=4
                # Base InfernoCannonGun has a three-hit/three-second local
                # historic bonus. Four paid cannons supply that battery plus a
                # spare; actual synchronized impacts/firestorm remain tactical.
                attack['Nuke_ChinaVehicleInfernoCannon']=4
            if opponent=='stealth' and start.power is None:
                detector=start.builder.split('_')[0]+'_GLAVehicleRadarVan'
                home[detector]=1;attack[detector]=1
            if opponent=='stealth' and general in ('tank','nuke'):
                detector=start.builder.split('_')[0]+'_ChinaVehicleListeningOutpost'
                if facts[detector].get('nativeDetection',{}).get('initiallyDisabled',True):
                    raise ValueError('No active native moving detector')
                home[detector]=1;attack[detector]=1
            refs=[map_name+':'+native['scriptSha256']+':'+script for script in objective_binding['scripts']]
            refs.append('retail-ledger:'+m.digest(ledger))
            assumptions=['Normal $5000 start, no starting reinforcement, rank or optional research grant.','Army sizes, arrival, protection and objective tactics remain provisional; resource replay is not mission admission.']
            if boss_conventional and general=='infantry':
                assumptions.append('Each native paid Attack Outpost includes three contained Tank Hunters; Rocket Infantry remains explicitly owned. No passenger is credited separately at home after its transport leaves.')
            if boss_conventional and general=='nuke':
                assumptions.append('Four base-weapon Infernos form a possible three-hit local firestorm battery plus one spare; no Black Napalm, guaranteed synchronization or guaranteed bunker kill is assumed. Four paid nuclear Battlemasters and two Gattlings escort it, separately from the home force.')
            goals=objective_binding.get('zeroObjectCounts',objective_binding['owners'])
            plan=dict(id=key+'-resource-candidate',name=key+' source-bound economic candidate',general=general,mapKey=opponent,basis='reviewed_estimate',admittedPlaytest=False,unresolved=[],gameplayQualified=False,startingReinforcements={},sourceRefs=refs,assumptions=assumptions,objectives=[key+'-'+goal for goal in goals],objectiveBinding=objective_binding)
            if boss_conventional:plan['id']=key+'-conventional-resource-candidate'
            if tank_conventional:plan['id']=key+'-conventional-ordinary-resource-candidate'
            if gla_dock_hold:plan['id']=key+'-resource-candidate-dock-hold-deferred-markets'
            if extra_collector:
                plan['id']=key+'-conventional-two-collectors-resource-candidate'
                assumptions.append('The included collector starts after the Supply Center. A second collector starts its own trips upon paid completion. Both draw disjoint quotas of the same finite dock. Trip timing and congestion remain provisional.')
            if usa_scout:
                prefix=start.builder.split('_')[0]
                home_carrier=prefix+'_AmericaVehicleHumvee'
                sortie_carrier=prefix+('_AmericaTankAvenger' if general=='laser' else '_AmericaVehicleHumvee')
                plan['id']=key+'-owned-scout-drone-resource-candidate'
                plan['detectorEntitlement']=dict(requiredItem='Scout Drones',itemId=270100326,nativeUpgrade='Upgrade_AmericaScoutDrone',requiredPolicy='free-research-v3; Scout Drone is the sole owned conflicting addon',homeCarrier=dict(template=home_carrier,minimumCount=1,paidArmyCount=home[home_carrier]),sortieCarrier=dict(template=sortie_carrier,minimumCount=1,paidArmyCount=attack[sortie_carrier]),nativeDetectionRange=150,periodMilliseconds=500,entitlementOnly=True,appliedWitness=False,detectedInPlay=False,sourceProof='matched scout-alternative-proof.json; ObjectCreationUpgrade/OCL/StealthDetectorUpdate and native sole-addon choice')
                assumptions.append('Explicitly own Scout Drones under free-research-v3, as the sole conflicting addon. Separate already-paid home and sortie carriers can receive it; entitlement does not prove native attachment or detection in play.')
            plan['assessments']={stage:assessment(['Native pressure must be checked against this paid opening.'],['Retain the separately paid home force and protect collection.'],['Retain priced replacements, their producer and future legitimate deposits.'],assumptions,refs,'Source-bound provisional operation; objective access remains unqualified.' if stage=='win' else None) for stage in m.STAGES}
            a=Purchases();built={start.command_center:1,start.builder:1}; power=sum(facts[k]['power']*n for k,n in built.items())
            def buy(label,count=1):
                nonlocal power
                for _ in range(count):
                    fact=facts[label]
                    for needed in [fact['producer'],*fact['requires']]:
                        if not built.get(needed):buy(needed)
                    for choices in fact.get('requiresAny',[]):
                        if not any(built.get(n) for n in choices):buy(choices[0])
                    if power+fact['power']<0:
                        if not start.power:raise ValueError('Unexpected GLA power dependency')
                        while power+fact['power']<0:buy(start.power)
                    a.buy(label);built[label]=built.get(label,0)+1;power+=fact['power']
                    for child,n in fact.get('freeChildren',{}).items():built[child]=built.get(child,0)+n
            if general in ('toxin','demolition','stealth'):buy(start.builder,3)
            if start.power:buy(start.power)
            buy(start.supply)
            collectors=4 if start.power is None else 2 if extra_collector else 1
            streams=[]
            for i in range(collectors):
                if extra_collector and i == 1:
                    buy(start.free_collector)
                source=key+'-supply-'+str(i);streams.append(source)
                # These are bounded conservative map-travel ESTIMATES. Native
                # collector capacity is not claimed to measure map throughput.
                deposit=75 if start.power is None else 600 if general in ('air_force','laser','superweapon') else 300
                stock=(amount//75//collectors+(i<amount//75%collectors))*75
                pack['mechanics']['incomeSources'][source]=dict(amount=deposit,stock=stock,stockId=key,requires={start.supply:1},collectors={start.free_collector:1},firstDelayFrames=(90+i)*30,periodFrames=(25 if start.power is None else 45)*30,sourceRef=map_name+':'+dock['uniqueId']+':provisional conservative home collection')
                a.add(source,'income',source=source)
            # Buy the first useful infantry/vehicle screen before late economy.
            replacement_label=next(iter(home))
            first=replacement_label
            if early_aa and opponent in ('air_force','superweapon'):
                if general in ('tank','nuke'):first=start.builder.split('_')[0]+'_ChinaTankGattling'
                if general in ('toxin','demolition'):first=start.builder.split('_')[0]+'_GLAVehicleQuadCannon'
            buy(first,min(2,home[first]))
            a.add('opening','checkpoint',stage='opening',defense={first:min(2,home[first])})
            for label,count in home.items():buy(label,max(0,count-built.get(label,0)))
            if usa_scout:a.add('own-scout-drone-entitlement','wait',items=['Scout Drones'])
            if boss_conventional and general=='infantry':
                a.add('own-contained-tank-hunters','wait',items=['Shared Rocket Infantry'])
            market_count=boss_markets or 2
            prefix = start.builder.split('_', 1)[0]
            if general in GLA and not continuing_income:
                producer = prefix + '_GLABlackMarket'
                buy(producer,market_count);streams=[]
                for i in range(market_count):
                    source=key+'-secondary-'+str(i);streams.append(source)
                    income_stream(a, pack['mechanics'], opponent, source, producer)
            replacement={replacement_label:1}
            plan['sustain']=dict(incomeSources=streams,producers={facts[replacement_label]['producer']:1},defense=home,replacementForce=replacement,recoveryFrames=30*120)
            a.add('hold','checkpoint',stage='hold',defense=home)
            a.add('ordinary-loss','pressure',defense=home,losses=replacement)
            buy(replacement_label)
            income_route = None
            if continuing_income:
                if general in USA:
                    producer, collector, count = prefix + '_AmericaSupplyDropZone', prefix + '_AmericaInfantryRanger', 1
                    material = 'Income Buildings'
                elif general in CHINA:
                    producer = collector = prefix + '_ChinaInfantryHacker'
                    count, material = 4, 'Shared Miscellaneous Infantry'
                else:
                    producer, collector, count = prefix + '_GLABlackMarket', None, 2
                    material = 'Income Buildings'
                plan['id'] = key + '-continuing-income-candidate'
                secondary = []
                for index in range(count):
                    buy(producer)
                    if collector is not None and collector != producer:
                        buy(collector)
                    name = f'{key}-secondary-{index}'
                    secondary.append(name)
                    first = income_stream(a, pack['mechanics'], opponent, name, producer, collector=collector)
                    if general in CHINA:
                        a.actions[-1]['items'] = [material]
                    if index == 0:
                        a.add('wait-for-secondary-payment', 'wait', durationFrames=first)
                        a.add('protect-operating-secondary', 'switch_income', sources=[name])
                income_route = dict(producer=producer, materialPermission=material, streams=secondary,
                    protectedStream=secondary[0], producerReplacementCash=facts[producer]['cost'],
                    producerReplacementBuildFrames=facts[producer]['workFrames'])
            for label,count in attack.items():buy(label,count)
            # The provisional Laser direct advance is distinct from a paid
            # remote strike. Do not turn missing Tomahawks into a requirement
            # for a Particle Cannon on every ordinary map.
            remote=(general=='tank' or opponent in ('superweapon','boss')) and not (boss_conventional or tank_conventional)
            if remote:
                strike=next(label for label in facts if label.startswith(start.builder.split('_')[0]+'_') and any(n in label for n in ('ParticleCannonUplink','NuclearMissileLauncher','ScudStorm')))
                buy(strike)
                a.add('native-strike-charge','wait',durationFrames=30*360)
            if opponent=='stealth' and start.power is None:
                a.add('own-radar-scan','wait',items=['Upgrade Radar'])
            for label,count in attack.items():a.add('attack-'+label,'assign',template=label,count=count,to='attack')
            for objective in plan['objectives']:
                    a.add('objective-'+objective,'objective',objective=objective,force=attack,homeDefense=home,method='Provisional screened operation against '+', '.join(objective_binding['owners'])+'; '+('zero native counts for '+', '.join(objective_binding['zeroObjectCounts']) if 'zeroObjectCounts' in objective_binding else 'native build-facility destruction')+' leads through '+', '.join(objective_binding['scripts'])+'. Access, losses and strike timing remain unqualified.',sourceRef=refs[0])
            win_fields = (dict(buffer=facts[producer]['cost'] + facts[replacement_label]['cost'])
                          if income_route else {})
            a.add('win','checkpoint',stage='win',defense=home,**win_fields)
            plan['actions']=a.actions;pack['plans']=[plan]
            if gla_dock_hold:
                original=plan['actions']
                hold=next(i for i,action in enumerate(original) if action.get('stage')=='hold')
                recovery=original[hold:hold+3]
                if ([action['kind'] for action in recovery]!=['checkpoint','pressure','buy']
                        or recovery[2]['template']!=replacement_label):
                    raise ValueError('Changed ordinary Hold/replacement sequence')
                moved=[action for action in original[:hold]
                       if action['kind']=='buy' and any(label in action['template'] for label in ('Palace','BlackMarket'))
                       or action['kind']=='income' and '-secondary-' in action['source']]
                if len(moved)!=1+2*market_count:raise ValueError('Changed Palace/Market setup')
                if boss_markets:
                    plan['id']=f'{key}-dock-to-{boss_markets}-operating-markets'
                    # The first building earns its own native tick even if the
                    # player cannot yet afford a second. The second accelerates
                    # production of the assault army and is optional for sustain.
                    palace,=[a for a in moved if 'Palace' in a.get('template','')]
                    buys=[a for a in moved if 'BlackMarket' in a.get('template','')]
                    activations=[a for a in moved if a['kind']=='income']
                    first=activations[0]['source']
                    moved=[palace,buys[0],activations[0],
                           dict(id='wait-for-market-payment',kind='wait',durationFrames=pack['mechanics']['incomeSources'][first]['firstDelayFrames']),
                           dict(id='protect-operating-markets',kind='switch_income',sources=[first])]
                    if boss_markets==2:
                        moved.extend([buys[1],activations[1]])
                plan['actions']=[action for action in original[:hold] if action not in moved]+recovery+moved+original[hold+3:]
                for i,action in enumerate(plan['actions']):action['after']=[plan['actions'][i-1]['id']] if i else []
                plan['sustain']['incomeSources']=[source for source in pack['mechanics']['incomeSources'] if '-secondary-' not in source]
            pack['mechanicsHash']=m.digest(pack['mechanics']);pack['rulesHash']=m.digest(pack)
            m.validate_rules(pack,content['sourceHash'])
            # The existing dependency/effect helpers filter admitted plans.
            # Opt in only this disposable accounting copy. Exported plans stay
            # closed even if a consumer assembles them into a content bundle.
            resource_plan=deepcopy(plan);resource_plan['admittedPlaytest']=True
            resource_pack={**pack,'plans':[resource_plan]}
            resource_pack['rulesHash']=m.digest({k:v for k,v in resource_pack.items() if k!='rulesHash'})
            inventory={name:1 for name in permission_items(content,resource_pack,resource_plan)}
            has=lambda name,player:bool(inventory.get(ITEM_BINDINGS.get(name,(name,))[0],0))
            can_field=lambda uid:uid in units and field(has,1,units[uid],route)
            stages = m.STAGES if continuing_income else ('hold', 'win')
            def replay(stage, review_pack=resource_pack, review_plan=resource_plan):
                return m.evaluate_plan(review_pack, review_plan, policy, lambda name: inventory.get(name, 0),
                                       can_field, lambda _: False, stage=stage)
            outcomes={stage:replay(stage) for stage in stages}
            if income_route:
                if material not in inventory:
                    raise ValueError('Missing identified AP income permission ' + material)
                inventory[material] = 0
                income_route['missingMaterialPermission'] = {stage: replay(stage) for stage in ('hold', 'win')}
                inventory[material] = 1
                trace = {row['action']: row for row in outcomes['win']['trace']}
                transition = trace.get('protect-operating-secondary')
                if transition:
                    delayed = deepcopy(resource_pack)
                    protected = income_route['protectedStream']
                    activated = trace[protected]['frame']
                    source = delayed['mechanics']['incomeSources'][protected]
                    source['firstDelayFrames'] = max(source['firstDelayFrames'] + source['periodFrames'],
                                                     transition['frame'] - activated + 1)
                    delayed_plan = delayed['plans'][0]
                    next(action for action in delayed_plan['actions'] if action['kind'] == 'switch_income')[
                        'atFrame'] = transition['frame']
                    income_route['missedFirstPayment'] = replay('win', delayed, delayed_plan)
            # A nearby missing-factory control tests this concrete candidate;
            # failure never proves that no other legal owned army can work.
            facility='Shared War Factories and Arms Dealers'
            if facility not in inventory:raise ValueError('Missing candidate facility permission')
            inventory[facility]=0
            negatives={stage:m.evaluate_plan(resource_pack,resource_plan,policy,lambda name:inventory.get(name,0),can_field,lambda _:False,stage=stage) for stage in ('hold','win')}
            inventory[facility]=1
            alternatives=[]
            if outcomes['win']['status']!='supported':
                # Price the identical army on a return visit with earned starting money.
                for money in range(1,policy.copy_count('starting_money')+1):
                    owned={**inventory, 'Progressive Starting Money':money}
                    result=m.evaluate_plan(resource_pack,resource_plan,policy,lambda name:owned.get(name,0),can_field,lambda _:False,stage='win')
                    if result['status']=='supported':
                        alternatives.append(dict(kind='hypothetical_owned_bonus_receipts',startingMoneyCopies=money,vehicleDiscountCopies=0,additionalCash=policy.benefit('starting_money',money),stages={'win':result},plan=deepcopy(plan),mechanics=pack['mechanics'],declaredInventory=owned,admittedForAP=False))
                        break
            tactical_unknown=['First contact and collection protection through replacement are not measured.','Army adequacy, objective approach, damage and losses remain provisional.']
            if boss_markets:
                tactical_unknown.append('The paid market income and home defense must survive Boss pressure during the transition and assault.')
            elif gla_dock_hold:
                tactical_unknown.append('Single sustain contract protects the finite dock at Hold and Win; no stage-dependent income-source switch is assumed.')
            if opponent=='stealth' and general in ('air_force','laser','superweapon'):
                tactical_unknown.append('Scout Drone entitlement and separate paid carriers are conditional; native application and actual detection are unobserved.' if usa_scout else 'A licensed and commanded moving detector has not been established; economics alone cannot support this operation.')
            summary=dict(plannedNativePurchaseCost=sum(facts[action['template']]['cost'] for action in plan['actions'] if action['kind']=='buy'),nativeReplacementCost=sum(facts[label]['cost']*count for label,count in replacement.items()),homeDockStock=amount,baseInitialCash=5000,stageDeliveries={stage:modeled_deliveries(pack['mechanics'],plan,outcome,stage) for stage,outcome in outcomes.items()})
            variant='deferred_markets_after_dock_replacement' if gla_dock_hold else 'tank_conventional_ordinary' if tank_conventional else 'owned_scout_drone_entitlement' if usa_scout else 'conventional_boss_two_collectors' if extra_collector else 'conventional_boss' if boss_conventional else 'baseline'
            if boss_markets:
                variant='boss_dock_to_markets'
            income_fields = {}
            if income_route:
                variant = 'dock_to_continuing_income'
                income_fields['continuingIncome'] = income_route
                tactical_unknown.append('A paid home defense, its replacement and a surviving income source must withstand native pressure; model payments are provisional.')
                if general in USA:
                    tactical_unknown.append('First cargo arrival, parachute landing and crew pickup under pressure require map evidence.')
                if general in CHINA:
                    tactical_unknown.append('Regular ground Hacker income assumes a protected work area and an explicit Internet Hack order, with no Internet Center or veteran-rate credit.')
            cases.append(dict(general=general,mapKey=opponent,routeVariant=variant,plan=plan,mechanics=pack['mechanics'],declaredInventory=inventory,stages=outcomes,fundingSummary=summary,missingFactoryControls=negatives,alternatives=alternatives,discountTrials=[],tacticalUnknown=tactical_unknown,
                              tactics=matchup_tactics(plan, native['mapSha256']),admittedForAP=False,gameplayQualified=False,**income_fields))
    return dict(kind='generalsap_roster_resource_candidates',schemaVersion=1,initialCash=5000,economyPolicy=policy.to_dict(),cases=cases,generatedSeed=False,launchedGame=False,admittedForAP=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game-root',type=Path,required=True)
    parser.add_argument('--content',type=Path,required=True)
    parser.add_argument('--economy-policy',type=Path,help='Exact serialized seed-specific RewardPolicy')
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--all-cases',action='store_true')
    parser.add_argument('--boss-conventional',action='store_true')
    parser.add_argument('--extra-collector',action='store_true')
    parser.add_argument('--usa-scout',action='store_true')
    parser.add_argument('--gla-dock-hold',action='store_true')
    parser.add_argument('--continuing-income', action='store_true',
                        help='Compare paid secondary incomes after a finite-dock Hold across the 65 legal matchups')
    parser.add_argument('--boss-market-transition',type=int,choices=(1,2),default=0,metavar='COUNT',
                        help='Protect the Boss dock until this many paid Black Markets are producing')
    parser.add_argument('--tank-conventional-ordinary',action='store_true')
    args=parser.parse_args()
    if args.extra_collector and not args.boss_conventional:parser.error('--extra-collector requires --boss-conventional')
    if args.out.exists():raise ValueError('Fresh output required')
    content=read(args.content)
    result=native_ledger(args.game_root,content['authoredSource'])
    emit_cases=any((args.all_cases,args.boss_conventional,args.usa_scout,args.gla_dock_hold,args.tank_conventional_ordinary,args.boss_market_transition,args.continuing_income))
    if emit_cases:
        base=Path('build/archipelago')
        from _foundry_offline.permanent_rewards import RewardPolicy
        policy=RewardPolicy.from_dict(read(args.economy_policy)) if args.economy_policy else None
        result=prepare_cases(content,result,read(base/'mission-openings-20261031-a/source-audit-final.json'),read(base/'mission-readiness-v2-20261109-a/content/decoded-mission-sources.json'),read(base/'mission-openings-20261031-a/terrain-survey-final.json'),boss_conventional=args.boss_conventional,extra_collector=args.extra_collector,usa_scout=args.usa_scout,gla_dock_hold=args.gla_dock_hold,tank_conventional=args.tank_conventional_ordinary,boss_markets=args.boss_market_transition,continuing_income=args.continuing_income,economy_policy=policy)
    write_new(args.out,result)
    if emit_cases:
        print('matchups',len(result['cases']))
        for case in result['cases']:print(case['general'],case['mapKey'],{s:(r['status'],r.get('reason')) for s,r in case['stages'].items()})
    else:
        print('templates',len(result['templates']),'generals',len(result['starts']))
        print('unresolved',result['unresolved'])


if __name__=='__main__':main()
