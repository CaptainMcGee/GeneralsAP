"""Prepare funded provisional mission routes offline. Never launch or generate a seed."""
import argparse
from copy import deepcopy
from dataclasses import replace
from math import ceil
from pathlib import Path

from archipelago_build_foundry import load_compiler, read
from archipelago_prepare_mission_readiness import Purchases, assessment, permission_items
from archipelago_verify_offline_path import write_new

MAPS = dict(air_force='GC_AirGeneral', toxin='GC_ChemGeneral', boss='GC_ChinaBoss',
    laser='GC_LaserGeneral', nuke='GC_NukeGeneral', stealth='GC_Stealth',
    superweapon='GC_SuperWeaponsGeneral', tank='GC_TankGeneral')
W='Chem_GLAInfantryWorker'
R='Chem_GLAInfantryRebel'
P='Chem_GLAInfantryTunnelDefender'
S='Chem_GLATankScorpion'
Q='Chem_GLAVehicleQuadCannon'
B='Chem_GLAVehicleRocketBuggy'
V='Chem_GLAVehicleRadarVan'
D='Chem_GLAArmsDealer'
K='Chem_GLABlackMarket'
U='Chem_GLAScudStorm'
MD='AirF_AmericaInfantryMissileDefender'
RG='AirF_AmericaInfantryRanger'
H='AirF_AmericaVehicleHumvee'
M='AirF_AmericaVehicleMedic'
T='AirF_AmericaVehicleTomahawk'
F='AirF_AmericaWarFactory'

# Tactical estimates are distinct from the raw script records below. No entry
# claims the timer describes an attack-free interval or a measured first contact.
REVIEW = {
    'air_force': dict(first=80, cycle=22, home={Q:6,P:4,R:2}, attack={B:6,Q:4,S:2},
        starts={Q:2}, threats=['King Raptor/Comanche attacks and protected airfields; missile interception makes Quads important.'],
        opening='Two owned starting Quads protect early collection; expand into separate paid AA and ground defense.',
        method='Clear air-defense approaches with protected Buggies, intercept returning aircraft with Quads, destroy AirGen_Grainger production and builders.',
        scripts=['USA AirGen Raptor Defense','USA Base Expansion Timers','END_Start_GLA']),
    'laser': dict(first=85, cycle=21, home={S:4,Q:2,P:6,R:2}, attack={B:6,S:4,Q:2},
        starts={S:2,P:2}, threats=['Laser tanks, Avengers and garrisons threaten the approach. Three powered Particle Cannons can target ordinary production as early as 5:00, 5:50 and 6:30 from cannon setup.'],
        opening='Owned starting Scorpions and RPGs cover development; no perfect micro or unreceived Scorpion Rockets.',
        method='Screen Buggies with Scorpions and infantry, remove powered defenses/production, then finish PlyrAmericaLaserGeneral build facilities and builders.',
        scripts=['Reset Attack Team Timer Normal','Start Building Teams','Able to Build','Start_Cannons_Timer',
                 'When Ready To Fire 1','When Ready To Fire 2','When Ready To Fire 3','PC_8','END_Start_GLA']),
    'nuke': dict(first=85, cycle=22, home={S:4,Q:4,P:4,R:2}, attack={B:6,S:4,Q:2},
        starts={S:2,Q:1}, threats=['Nuclear tanks, aircraft/artillery and Nuclear Missile pressure; radiation punishes clustered forces.'],
        opening='Owned starting vehicles cover the collection setup; spread facilities and approach routes.',
        method='Use a screened mobile Buggy operation to prioritize missile sites, production and builders; finish AIOpponent build facilities while retaining AA at home.',
        scripts=['Open_Disable_Timer','Nukes!_Initialization','Nukes!_Set Delay Timer','Nukes!_Startup_Nuke 1',
                 'Nukes!_Fire_Nuke 1','Nukes!_Startup_Nuke 2','Nukes!_Fire_Nuke 2','END_Start_GLA']),
    'stealth': dict(first=80, cycle=20, home={S:3,Q:4,P:4,R:4,V:1}, attack={B:6,S:3,Q:2,V:1},
        starts={S:1,Q:1,R:2}, threats=['Jarmen, hijackers, camouflaged defenses, Sneak Attacks and SCUD pressure from two hostile owners.'],
        opening='A starting screen covers collection. Purchase Radar Vans and own Radar scan access; do not assume radar alone sees stealth.',
        method='Use the real Radar Van scan granted by Upgrade Radar, protected by the army, to clear AIOpponent and AIOpponent2 facilities/builders in separate operations.',
        scripts=['General_Powers_Timer - NORM','SCUD TIMER - NORM','AI Build Units','END_Start_GLA']),
    'superweapon': dict(first=90, cycle=22, home={Q:6,P:6,R:4,S:2,V:1}, attack={B:4,Q:2,V:1},
        starts={Q:1,P:2}, threats=['A scripted early Comanche visit, EMP defenses, air attacks and repeated Particle Cannon strikes; some objectives are separated.'],
        opening='Owned starting Quad/RPGs cover the early Comanche while the base is built; no precise rush timing is assumed.',
        method='Use owned SCUD Storms and Radar Van scan to hit separated Particle Cannon/power targets without driving through EMP defenses. Follow with the protected ground force and finish AIOpponent build facilities.',
        scripts=['First Encounter - Player Base','ParticleCannon_Startup_Particle 1','ParticleCannon_Fire_Particle 1',
                 'ParticleCannon_Fire_Particle 2','General_Powers_Timers - NORM','Specter-Attack A','MOAB-Attack 2B','END_Start_GLA'], storms=True),
    'boss': dict(first=90, cycle=22, home={Q:6,P:6,R:4,S:4,V:1}, attack={B:6,Q:3,S:3,V:1},
        starts={S:2,Q:2,P:2}, threats=['Ticker/constructed-building attacks, heroes and Sneak Attacks, later production, and three native superweapon threats.'],
        opening='Use owned starting vehicles/RPGs and spread collection/production. Do not construct optional defenses just because their item is owned.',
        method='Use scanned SCUD strikes and protected ground follow-up against Boss_Airfield, Boss_Barracks, Boss_WarFactory, Boss_CommandCenter and Boss_VehicleDozer. Only natural Boss victory completes AP; medals only admit this map.',
        scripts=['Setup ticker (N)','T 5 - Ranger attack','T 8 + defense - paladin attack','T 50 - START PRODUCTION (N)','Boss is defeated'], storms=True),
}


def stock_for(row):
    warehouses=[s for s in row['supplies'] if s['template']=='SupplyDock']
    if not warehouses:
        raise ValueError('No reviewed near-home warehouse: '+row['mapKey'])
    source=min(warehouses,key=lambda s:s['distanceFromStart'])
    if source['distanceFromStart']>350:
        raise ValueError('Remote expansion cannot masquerade as initial collection')
    stock=int(source['startingBoxesDefinition'])*75
    normal=[edit for edit in source['warehouseValueScripts'] if edit['difficultyFlags']['normal']]
    if len(normal)>1:
        raise ValueError('Ambiguous supply reset')
    if normal:
        # SupplyWarehouseDockUpdate::setCashValue uses CEIL, not truncation.
        stock=ceil(normal[0]['action']['parameters'][1]['integer']/75)*75
    return source,stock


def paid_tank_air_force(reinforced):
    """Buy the Tank opening screen and retain the reviewed defense and sortie."""
    plan = deepcopy(reinforced)
    actions = plan['actions']
    index = next(i for i, action in enumerate(actions) if action.get('stage') == 'opening')
    opening, barracks = actions[index:index+2]
    screen = {MD: 2, RG: 2}
    if (plan['startingReinforcements'] != {'reinforcement.'+u: n for u, n in screen.items()}
            or opening['defense'] != screen or barracks.get('template') != 'AirF_AmericaBarracks'
            or barracks['after'] != [opening['id']]):
        raise ValueError('Paid Tank opening no longer matches the reviewed reinforced screen')

    # Move only this checkpoint. The later army, casualty allowances, protected
    # supply and native victory objective all come from the same reviewed route.
    barracks['after'] = opening['after']
    previous = barracks['id']
    purchases = []
    for template, count in screen.items():
        for number in range(count):
            key = f'paid-screen-{template}-{number+1}'
            purchases.append(dict(id=key, kind='buy', template=template, after=[previous]))
            previous = key
    opening['after'] = [previous]
    for action in actions[index+2:]:
        action['after'] = [opening['id'] if dep == barracks['id'] else dep for dep in action['after']]
    actions[index:index+2] = [barracks, *purchases, opening]

    plan.update(id='tank-air-force-paid', name='Air Force: paid missile infantry, Humvees and escorted Tomahawks',
                startingReinforcements={})
    opening_review = plan['assessments']['opening']
    plan['assumptions'] = [*opening_review['assumptions'],
        'Use the near-home Chinook income to train the opening infantry. First contact and protection of the Chinook are estimates.']
    opening_review['defense'] = ['Train Missile Defenders for armor and Rangers for infantry at the home approach.']
    plan['assessments']['hold']['defense'] = ['Add Humvees and an ambulance from a working War Factory; protect the Chinook and keep replacement production available.']
    plan['assessments']['win']['recovery'].append(
        'Pay for the opening and the escorted Tomahawk force from the same finite dock. Vehicle Discount can leave enough for replacements.')
    return plan


def prepare(original, ledger, source_audit, decoded, terrain):
    compiler=load_compiler()
    from _foundry_offline.authoring_playtest import STANDARD_INITIAL_CASH
    from _foundry_offline import mission_readiness as m
    from _foundry_offline.reinforcements import BY_KEY, policy as reinforcements
    from _foundry_offline.item_groups import ITEM_BINDINGS
    from _foundry_offline.foundry_source import GENERAL_ROUTES, Route, unit_rules_by_id
    from _foundry_offline.reward_access import unit_access
    if ledger['unresolved'] or ledger['sourceHash']!=original['sourceHash']:
        raise ValueError('Unresolved/mismatched native mechanics')
    pack=deepcopy(original['missionRules'])
    pack['schemaVersion']=4
    pack['reviewedInitialCash']=STANDARD_INITIAL_CASH
    # Earlier Tank assessments carry their original funding assumption in prose.
    historical = 'Normal native difficulty; configured 3000 start. No free rank, research, optional powers or imaginary income.'
    current = f'Normal native difficulty; configured ${STANDARD_INITIAL_CASH:,} start. No free rank, research, optional powers or imaginary income.'
    for plan in pack['plans']:
        for entry in (plan, *plan['assessments'].values()):
            entry['assumptions'] = [current if note == historical else note for note in entry['assumptions']]
    pack['mechanics']['templates'].update(deepcopy(ledger['templates']))
    pack['mechanics']['starts'].update(deepcopy(ledger['starts']))
    sources=pack['mechanics']['incomeSources']
    stocks=pack['mechanics']['supplyStocks']
    reviews=[]
    source_rows={row['mapKey']:row for row in source_audit['maps']}
    terrain_rows={row['mapKey']:row for row in terrain['maps']}
    for key, config in REVIEW.items():
        row=source_rows[key]; native=decoded[MAPS[key]]
        if row['mapSha256']!=native['mapSha256'] or terrain_rows[key]['mapSha256']!=native['mapSha256']:
            raise ValueError('Mismatched mission map evidence')
        dock,amount=stock_for(row)
        connection=next(s for s in terrain_rows[key]['nearbySupplies'] if s['uniqueId']==dock['uniqueId'])
        if connection['terrainOnlyGroundConnection'] is not True:
            raise ValueError('Unreviewed near-home ground supply route')
        stock_key=key+'-home';stocks[stock_key]=dict(amount=amount,mapKey=key,
            sourceRef=MAPS[key]+':'+dock['uniqueId'],positions={k:dock[k] for k in ('x','y')})
        refs=[MAPS[key]+':'+native['scriptSha256']+':'+name for name in config['scripts']]
        names={script['name'] for script in native['scripts']}
        if any(name not in names for name in config['scripts']):
            raise ValueError('Missing actual mission script: '+key)
        home=deepcopy(config['home']);attack=deepcopy(config['attack'])
        plan=dict(id=key+'-toxin-funded',name='Toxin: '+config['method'],general='toxin',mapKey=key,
            basis='reviewed_estimate',admittedPlaytest=True,unresolved=[],gameplayQualified=False,
            sourceRefs=refs, startingReinforcements={'reinforcement.'+u:n for u,n in config['starts'].items()},
            assumptions=[config['opening'],current,
                'Collection rates, army/loss allowances and tactical adequacy are reviewed estimates, not observed clears.',
                'Owning an item does not force construction or trigger a building-count attack.',
                'No AP camp counter, Hold/Win combat simulation, perfect micro or base-wipe reward run is inferred.'],
            objectives=([key+'-main',key+'-second-owner'] if key=='stealth' else [key+'-native-victory']))
        for stage in ('opening','hold','win'):
            plan.setdefault('assessments',{})[stage]=assessment(config['threats'],
                [config['opening'] if stage=='opening' else 'Retain the named home army while collecting and producing.'],
                ['Buy back reviewed losses and retain cash, completed producers and protected native income for another replacement bundle.'],
                plan['assumptions'],refs,config['method'] if stage=='win' else None)
        a=Purchases()
        a.buy(W,3)
        a.buy('Chem_GLASupplyStash')
        a.buy('Chem_GLABarracks')
        for i in range(4):
            source=stock_key+'-worker-'+str(i)
            sources[source]=dict(amount=75,stock=(amount//75//4+(i<amount//75%4))*75,stockId=stock_key,
                requires={'Chem_GLASupplyStash':1},collectors={W:1},sourceRef=refs[0]+':near-home dock',
                firstDelayFrames=(config['first']+i)*30-((3*3+10+10)*30),
                periodFrames=config['cycle']*30,ratePercent=80)
            a.add('income-'+str(i),'income',source=source)
        a.add('opening','checkpoint',stage='opening',defense=config['starts'])
        a.buy(R,max(0,home.get(R,0)-config['starts'].get(R,0)))
        a.buy(P,max(0,home.get(P,0)-config['starts'].get(P,0)))
        a.buy(D)
        for u in (Q,S,V):
            a.buy(u,max(0,home.get(u,0)-config['starts'].get(u,0)))
        a.buy('Chem_GLAPalace')
        for i in range(2):
            a.buy(K)
            source=key+'-market-'+str(i)
            sources[source]=dict(kind='native_auto_deposit',producer=K,mapKey=key,
                amount=20,stock=36000,periodFrames=90,firstDelayFrames=90,horizonFrames=162000,
                requires={K:1},collectors={},sourceRef=ledger['templates'][K]['sourceRef']+':AutoDepositUpdate')
            a.add('market-income-'+str(i),'income',source=source)
        plan['sustain']=dict(incomeSources=[key+'-market-'+str(i) for i in range(2)],
            producers={D:1,'Chem_GLABarracks':1,'Chem_GLACommandCenter':1},defense=home,
            replacementForce={Q:1,P:2,W:1},recoveryFrames=1800)
        a.add('hold','checkpoint',stage='hold',defense=home)
        if config.get('storms'):
            a.buy(U,2)
            a.add('scud-window-0','wait',durationFrames=30*360)
        for phase in ('development','operation'):
            a.add(phase+'-losses','pressure',defense=home,losses={Q:1,P:2})
            a.buy(Q);a.buy(P,2)
            if phase=='development':
                for u,n in attack.items():a.buy(u,n)
            if config.get('storms'):
                a.add('scud-window-'+('1' if phase=='development' else '2'),'wait',durationFrames=30*360)
        for u,n in attack.items():a.add('sortie-'+u,'assign',template=u,count=n,to='attack')
        objective_home=deepcopy(home)
        if config.get('storms'):
            # Native reload is five minutes; the extra minute allows ordinary
            # scouting/aiming and imperfect casts. These are paid building powers,
            # not optional General's Powers or automatic AP completions.
            objective_home[U]=2
            plan['assessments']['win']['assumptions'].append('Two owned SCUD Storm buildings remain protected through three six-minute firing windows; exact destruction per volley is not claimed.')
        for objective in plan['objectives']:
            a.add('objective-'+objective,'objective',objective=objective,force=attack,homeDefense=objective_home,
                method=config['method'],sourceRef=refs[-1])
        a.add('win','checkpoint',stage='win',defense=objective_home)
        plan['actions']=a.actions
        pack['plans'].append(plan)
        reviews.append(dict(mapKey=key,general='toxin',warehouse= dock['uniqueId'],warehouseCredits=amount,
            sourceScripts=[s for s in native['scripts'] if s['name'] in config['scripts']],
            reviewBasis='reviewed_estimate_with_native_sources',unresolvedGameplay=['Opening pressure/collection under fire','Tactical force adequacy and losses','Native income-building survival'],gameplayQualified=False))

    # Toxin's own challenge uses Air Force. Preserve the separately reviewed
    # reinforced opening and real permissions, but bind its economy/threats anew.
    tank_air = next(p for p in pack['plans'] if p['id'] == 'tank-air-force-reinforced')
    pack['plans'].append(paid_tank_air_force(tank_air))
    af=deepcopy(tank_air)
    af.update(id='toxin-air-force-funded',mapKey='toxin',name='Air Force: spread mobile defense and protected Tomahawks')
    row=source_rows['toxin'];dock,amount=stock_for(row);native=decoded['GC_ChemGeneral']
    connection=next(s for s in terrain_rows['toxin']['nearbySupplies'] if s['uniqueId']==dock['uniqueId'])
    if (row['mapSha256']!=native['mapSha256'] or terrain_rows['toxin']['mapSha256']!=native['mapSha256']
            or connection['terrainOnlyGroundConnection'] is not True):
        raise ValueError('Unreviewed Toxin near-home supply route')
    stocks['toxin-home']=dict(amount=amount,mapKey='toxin',sourceRef='GC_ChemGeneral:'+dock['uniqueId'])
    old=deepcopy(sources['tank-home-chinook'])
    old.update(stockId='toxin-home',stock=amount,firstDelayFrames=2400,periodFrames=1350,
               sourceRef='GC_ChemGeneral:'+dock['uniqueId']+':reviewed near-home Chinook collection')
    sources['toxin-home-chinook']=old
    for action in af['actions']:
        if action['kind']=='income':action['source']='toxin-home-chinook'
        if action['kind']=='objective':
            action.update(objective='toxin-build-facilities',method='Spread the base against the native SCUD Storm, protect mobile defense against Toxin infantry/vehicles, and use escorted Tomahawks to clear toxin garrisons, production and builders; finish SkirmishGLA build facilities.',sourceRef='GC_ChemGeneral:'+native['scriptSha256']+':END_Start_USA')
    af['sustain']['incomeSources']=['toxin-home-chinook']
    af['objectives']=['toxin-build-facilities']
    toxin_scripts = ('Turn Building On (NH)', 'Turn Structure Building On', 'GLA Fire SCUD Storm AI (NH)',
                     'GLA Fire SCUD Storm (NH)', 'END_Start_USA')
    af['sourceRefs']=['GC_ChemGeneral:'+native['scriptSha256']+':'+name for name in toxin_scripts]
    af['assumptions']=['Own the declared starting MD/Ranger copies and normal permissions; do not infer a safe early window from the 360-second construction timer.','Collection is a conservative reviewed estimate; toxin immunity is NOT assumed.','No borrowed faction, optional promotion or camp counter is used.']
    for stage in ('opening','hold','win'):
        af['assessments'][stage]=assessment(['Immediate native unit production, toxin infantry/vehicles and garrisons. The named SCUD is planned construction and must exist and be ready to attack the player start.'],
            ['Use the reinforced starting screen, then protected, spread mobile defense and paid replacements.'],
            ['Keep a replacement Chinook/army reserve and a separate home force; never abandon collection to win.'],
            af['assumptions'],af['sourceRefs'],next(a['method'] for a in af['actions'] if a['kind']=='objective') if stage=='win' else None)
    pack['plans'].append(af)
    reviews.append(dict(mapKey='toxin',general='air_force',warehouse=dock['uniqueId'],warehouseCredits=amount,
        sourceScripts=[s for s in native['scripts'] if s['name'] in toxin_scripts],
        reviewBasis='reviewed_estimate_with_native_sources',unresolvedGameplay=['Collection and mobile defense under toxin/SCUD pressure','Artillery operation and rebuilding'],gameplayQualified=False))
    pack['sourceBindings']=dict(maps={key:dict(mapHash=decoded[value]['mapSha256'],scriptHash=decoded[value]['scriptSha256']) for key,value in MAPS.items()},loadedData=ledger['retailHashes'])
    # The first funded review binds its actual compiled camps, including empty
    # maps. Repreparing an already-bound work copy must not bless moved/new camps.
    pack.setdefault('campContextBinding', m.camp_context_binding(original))
    pack['mechanicsHash']=m.digest(pack['mechanics']);pack.pop('rulesHash',None);pack['rulesHash']=m.digest(pack)
    m.validate_rules(pack,original['sourceHash'])
    bundle=deepcopy(original);bundle.update(missionRules=pack,playtestPoolVersion=2)
    bundle['bundleHash']=compiler.digest({k:v for k,v in bundle.items() if k!='bundleHash'})
    compiler.validate_bundle(bundle)
    from _foundry_offline.permanent_rewards import RewardPolicy
    policy=replace(RewardPolicy(),initial_cash=STANDARD_INITIAL_CASH)
    field=unit_access(bundle,policy);units=unit_rules_by_id(bundle['authoredSource']);results=[]
    for plan in pack['plans']:
        inventory={name:1 for name in permission_items(bundle,pack,plan)}
        inventory.update({BY_KEY[key]['name']:n for key,n in plan['startingReinforcements'].items()})
        has=lambda n,p:bool(inventory.get(ITEM_BINDINGS.get(n,(n,))[0],0))
        route=Route(*GENERAL_ROUTES[plan['general']],native_science_has=lambda _:False)
        stages={stage:m.evaluate_plan(pack,plan,policy,lambda n:inventory.get(n,0),lambda uid:uid in units and field(has,1,units[uid],route),lambda _:False,stage=stage,reinforcement_policy=reinforcements((0,3,6))) for stage in m.STAGES}
        results.append(dict(planId=plan['id'],mapKey=plan['mapKey'],general=plan['general'],declaredInventory=inventory,stages=stages,gameplayQualified=False))
    funding_hash=pack['rulesHash']
    unresolved_readiness=[]
    for plan in pack['plans']:
        if plan['mapKey'] not in ('superweapon','boss'):continue
        hold_reason = 'Collection, home production and replacement under early scripted strikes have not been established.'
        win_reason = 'Funded draft is too slow to establish a credible first disabling strike and rebuilding allowance under repeated native superweapon pressure.'
        plan['winDraft']=plan['assessments'].pop('win')
        plan['holdDraft']=plan['assessments'].pop('hold')
        plan['winAdmissionBlocker']=win_reason
        for stage, reason in [('hold', hold_reason), ('win', win_reason)]:
            unresolved_readiness.append(dict(mapKey=plan['mapKey'],stage=stage,reason=reason))
    for case in results:
        case['winAdmitted']=case['mapKey'] not in ('superweapon','boss')
        case['holdAdmitted']=case['winAdmitted']
    # Financial success is not tactical admission. Preserve the complete draft
    # above, but missing Hold/Win assessments keep unsupported AP gates closed.
    pack['rulesHash']=m.digest({k:v for k,v in pack.items() if k!='rulesHash'})
    bundle['bundleHash']=compiler.digest({k:v for k,v in bundle.items() if k!='bundleHash'})
    compiler.validate_bundle(bundle)
    return bundle,dict(kind='generalsap_funded_mission_review',schemaVersion=1,initialCash=policy.initial_cash,cases=results,mapReviews=reviews,
        fundingRulesHash=funding_hash,admittedRulesHash=pack['rulesHash'],unresolvedReadiness=unresolved_readiness,
        gameplayQualified=False,generatedSeed=False,launchedGame=False,
        poolConflict='The revised 31-check preset does not offer reinforcement items. Reinforced approaches therefore do NOT establish a connected seed under that preset; actual policy/copies are still mandatory.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('content','ledger','source-audit','decoded','terrain','out'):parser.add_argument('--'+key,type=Path,required=True)
    args=parser.parse_args()
    if args.out.exists():raise ValueError('Fresh output required')
    bundle,report=prepare(read(args.content),read(args.ledger),read(args.source_audit),read(args.decoded),read(args.terrain))
    args.out.mkdir(parents=True)
    write_new(args.out/'content.provisional.json',bundle)
    write_new(args.out/'funding-report.json',report)
    from _foundry_offline.reward_pool import plan_pool
    from _foundry_offline.permanent_rewards import RewardPolicy
    # Isolate pool arithmetic; never export a rule-free fallback content bundle.
    pool_only=deepcopy(bundle);pool_only.pop('missionRules')
    compiler=load_compiler()
    pool_only['bundleHash']=compiler.digest({k:v for k,v in pool_only.items() if k!='bundleHash'})
    pool,pool_report=plan_pool(pool_only,replace(RewardPolicy(),initial_cash=report['initialCash']),(0,3,6),
                               'shuffled_optional',authoring_playtest=True)
    pool_report.update(arithmeticOnly=True,notForGeneration=True,generatedSeed=False)
    write_new(args.out/'pool.arithmetic.json',pool_report)
    from _foundry_offline.reinforcements import BY_KEY
    required={}
    for plan in bundle['missionRules']['plans']:
        for key,count in plan.get('startingReinforcements',{}).items():
            name=BY_KEY[key]['name'];required[name]=max(required.get(name,0),count)
    write_new(args.out/'connection-report.json',dict(generatedSeed=False,connected=False,
        requiredReinforcementCopies=required,requiredCopyCount=sum(required.values()),
        offeredReinforcementCopies=0,minimumCoreAndDeclaredReinforcements=24+sum(required.values()),
        existingCheckCount=31,unresolvedReadiness=report['unresolvedReadiness'],
        conclusion='Do not generate this small preset as a connected world. Use a sufficiently populated real camp bundle or develop supported alternatives; never add dummy checks, precollection or unoffered copies.'))
    for row in report['cases']:print(row['planId'],{s:v['status'] for s,v in row['stages'].items()})
    if any(v['status']!='supported' for row in report['cases'] for v in row['stages'].values()):raise SystemExit('Funding problem preserved in report')


if __name__=='__main__':main()
