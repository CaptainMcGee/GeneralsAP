"""Price a detached counter force alongside a working home defense. Offline only."""
import argparse
import json
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

from archipelago_build_foundry import load_compiler, read
from archipelago_matchup_register import explain
from archipelago_mission_mechanics import extract
from archipelago_prepare_mission_readiness import Purchases, permission_items
from archipelago_verify_offline_path import write_new


def example_units(start):
    prefix = start.builder.split('_')[0]+'_'
    if 'America' in start.builder:
        home = ('AmericaInfantryMissileDefender','AmericaInfantryRanger')
        away = ('AmericaVehicleHumvee','AmericaInfantryMissileDefender')
    elif start.general=='infantry':
        home = ('ChinaInfantryMiniGunner','ChinaInfantryTankHunter')
        away = ('ChinaTankDragon','ChinaInfantryTankHunter')
    elif 'China' in start.builder:
        home = ('ChinaTankGattling','ChinaTankBattleMaster')
        away = home
    else:
        home = ('GLAVehicleQuadCannon','GLAInfantryTunnelDefender')
        away = home
    return [prefix+v for v in home],[prefix+v for v in away]


def probe(content,case,extra_facts,rule,*,two_trucks=False,tank_hunters=False):
    from _foundry_offline import mission_readiness as m
    from _foundry_offline.economy_openings import BY_GENERAL
    from _foundry_offline.foundry_source import GENERAL_ROUTES, Route, cluster_local_access
    from _foundry_offline.item_groups import ITEM_BINDINGS
    from _foundry_offline.permanent_rewards import RewardPolicy

    start=BY_GENERAL[case['general']]
    home,away=example_units(start)
    if tank_hunters:
        home[1]=away[1]=start.builder.split('_')[0]+'_ChinaInfantryTankHunter'
    plan=deepcopy(case['plan'])
    mechanics=dict(case['mechanics'],templates={**case['mechanics']['templates'],**extra_facts})
    facts=mechanics['templates']
    sources=[a for a in plan['actions'] if a['kind']=='income'
             and mechanics['incomeSources'][a['source']].get('kind','supply')=='supply']
    last=plan['actions'].index(sources[-1])
    order=Purchases()
    order.actions=plan['actions'][:last+1]
    if two_trucks:
        original,=sources
        stream=original['source']
        primary=deepcopy(mechanics['incomeSources'][stream])
        secondary=deepcopy(primary)
        secondary['stock']=primary['stock']//150*75
        primary['stock']-=secondary['stock']
        secondary['firstDelayFrames']+=30
        extra=stream+'-second-truck'
        mechanics['incomeSources']={**mechanics['incomeSources'],stream:primary,extra:secondary}
        # Keep the included truck gathering while the second is being bought.
        order.buy(start.free_collector)
        order.add(extra,'income',source=extra)
        sources=[original,order.actions[-1]]
    built={start.builder,start.command_center}
    built.update(a['template'] for a in order.actions if a['kind']=='buy')

    def train(label,count):
        fact=facts[label]
        for needed in (fact['producer'],*fact['requires']):
            if needed not in built:
                train(needed,1)
        for choices in fact.get('requiresAny',[]):
            if not built.intersection(choices):
                train(choices[0],1)
        order.buy(label,count)
        built.add(label)

    defense={label:2 for label in home}
    for label,n in defense.items():
        train(label,n)
    order.add('screen','checkpoint',stage='opening',defense=defense)
    order.add('defensive-loss','pressure',defense=defense,losses={home[0]:1})
    train(home[0],1)
    plan['sustain']=dict(defense=defense,replacementForce={home[0]:1},recoveryFrames=30*120,
                         producers={facts[home[0]]['producer']:1},incomeSources=[a['source'] for a in sources])
    plan['actions']=order.actions
    plan['id'] += '-medium-cost-probe'
    plan['admittedPlaytest']=True  # Private evaluator copy; never export it as a rule.
    pack=dict(kind=m.KIND,schemaVersion=4,nativeDifficulty='normal',sourceHash=content['sourceHash'],
              plans=[plan],mechanics=mechanics)

    def replay(owned=None):
        pack['mechanicsHash']=m.digest(mechanics)
        pack['rulesHash']=m.digest({k:v for k,v in pack.items() if k!='rulesHash'})
        m.validate_rules(pack,content['sourceHash'])
        inventory = {name:1 for name in permission_items(content,pack,plan)} if owned is None else owned
        return explain(pack,plan,content,RewardPolicy(initial_cash=5000),inventory,'hold')

    # Run the same checkpoint before and after the sortie leaves. Each replay
    # starts with its own $5,000 wallet and completes the paid replacement.
    order.add('home-ready','checkpoint',stage='hold',defense=defense)
    home_result=replay()
    order.actions.pop()
    for label in away:
        train(label,2)
        order.add('send-'+label,'assign',template=label,count=2,to='attack')
    order.add('still-holding','checkpoint',stage='hold',defense=defense)
    away_result=replay()
    if away_result['status'] != 'resource-tested':
        raise ValueError(f'Cannot fund this comparison: {away_result}')
    inventory = away_result['items']
    route = Route(*GENERAL_ROUTES[start.general], native_science_has=lambda _: False)

    def departing_force_covers(labels):
        # The local AP predicate sees only units actually sent, even when the
        # inventory would allow more types at home or from other producers.
        unit_ids = {facts[label]['unitId'] for label in labels}
        source = content['authoredSource']
        selected = [unit for unit in source['unitBuildRules'] if unit['unitId'] in unit_ids]
        def has(item, _player):
            return inventory.get(ITEM_BINDINGS.get(item, (item,))[0], 0) > 0
        return cluster_local_access(has, 1, dict(source, unitBuildRules=selected), rule, route)

    if not departing_force_covers(away):
        raise ValueError(f'Departing force cannot answer the authored counter rule: {away}')
    missing_counter = {label: departing_force_covers(set(away) - {label}) for label in away}
    shared = next(unit for unit in away if unit in defense)
    departure = next(a for a in order.actions if a['kind'] == 'assign' and a['template'] == shared)
    departure['count'] += 1
    borrowed = replay()
    if borrowed.get('action') != 'still-holding' or borrowed['status'] != 'unfunded-or-unavailable':
        raise ValueError(f'Borrowing a home defender must fail at the home checkpoint: {borrowed}')
    departure['count'] -= 1
    four_actions = deepcopy(order.actions)

    def finish_eight():
        for label in away:
            train(label, 2)
            order.add('send-more-'+label, 'assign', template=label, count=2, to='attack')
        order.add('still-holding', 'checkpoint', stage='hold', defense=defense)
        return replay(inventory)

    order.actions.pop()
    eight_away = finish_eight()

    # Compare the same loss at the moment four counter units can depart.
    # Reserving the collector price can move that moment later. The new
    # collector must complete and pay into the original finite stream.
    stream = sources[0]['source']
    collector, = mechanics['incomeSources'][stream]['collectors']
    collector_price = facts[collector]['cost']

    def reserve_departure():
        # Let training finish as normal. The same home checkpoint can wait
        # for enough actual deposits to replace both losses from this bank.
        ordinary = plan['sustain']
        plan['sustain'] = dict(ordinary,
            replacementForce={**ordinary['replacementForce'], collector:1},
            producers={**ordinary['producers'], facts[collector]['producer']:1})
        try:
            return replay(inventory)
        finally:
            plan['sustain'] = ordinary

    trials = {}
    for strategy in ('asFunded', 'cashReserve'):
        order.actions = plan['actions'] = deepcopy(four_actions)
        launch = reserve_departure() if strategy == 'cashReserve' else away_result
        if launch['status'] != 'resource-tested':
            trials[strategy] = dict(departure=launch)
            continue
        order.actions.pop()
        order.add('collector-loss', 'pressure', defense=defense, losses={collector:1},
                  lossRole='income:'+stream, atFrame=launch['stage']['frame'])
        order.buy(collector)
        replacement_id = order.actions[-1]['id']
        order.add('restore-collection', 'assign', template=collector, count=1, to='income:'+stream)
        trials[strategy] = dict(departure=launch['stage'], replacementAction=replacement_id, eightAway=finish_eight())
    result = dict(general=start.general,opponent=plan['mapKey'],home=defense,secondTruck=two_trucks,
                usesTankHuntersInPlaceOfBattlemasters=tank_hunters,
                away={label:2 for label in away},replacement=home[0],homeOnly=home_result,
                withSortie=away_result,withEightAway=eight_away,homeBorrowControl=borrowed,localCounterWithUnitOmitted=missing_counter,
                collectorLoss=dict(template=collector, cost=collector_price, source=stream,
                                   activeStreams=len(sources), trials=trials),
                hasAuthoredMedium=any(c['mapKey']==plan['mapKey'] and c['tier']=='medium'
                    for c in content['camps']))
    if (start.general,plan['mapKey']) == ('air_force','tank'):
        # Existing two Humvees can carry two Missile Defenders each. Price
        # both extra infantry while keeping the paid home squad and its queue.
        order.actions = plan['actions'] = deepcopy(four_actions[:-1])
        missile_defender = 'AirF_AmericaInfantryMissileDefender'
        train(missile_defender, 2)
        order.add('send-extra-passengers','assign',template=missile_defender,count=2,to='attack')
        order.add('still-holding','checkpoint',stage='hold',defense=defense)
        result['twoHumveesFourMissileDefenders'] = replay(inventory)
        result['sixWithCollectorReserve'] = reserve_departure()
    return result


def tank_trip_sensitivity(content, cases, recorder):
    # This exact historical run has one Air Force Chinook. Stop before the
    # save so a second traversal of the same frames cannot count as a trip.
    raw = recorder.read_bytes()
    digest = sha256(raw).hexdigest()
    if digest != 'dba8031a9fd2a6316410ed2b22ec3347e1578e123533d417788630233e679589':
        raise ValueError('Expected reviewed Tank opening recorder')
    frames = []
    crews = set()
    for line in raw.splitlines():
        event = json.loads(line)
        if event['event'] == 'before_save':
            break
        if event['event'] == 'supply_delivery':
            chinook, = [u['id'] for u in event['units'] if u['template'] == 'AFG_AmericaVehicleChinook']
            crews.add(chinook)
            if event['amount'] != 600:
                raise ValueError('Expected full Air Force Chinook loads')
            frames.append(event['frame'])
    trips = [b-a for a,b in zip(frames, frames[1:])]
    if len(crews) != 1 or len(trips) != 7 or min(trips) <= 0:
        raise ValueError('Expected consecutive trips from one collector')

    case, = [c for c in cases['cases'] if c['general']=='air_force' and c['mapKey']=='tank']
    case = deepcopy(case)
    rule, = [r for r in content['authoredSource']['clusterAccessRules'] if r['clusterId']=='rocket_tank_hold_medium']
    source, = [s for s in case['mechanics']['incomeSources'].values() if s.get('kind','supply')=='supply']
    if source['amount'] != 600 or source.get('ratePercent', 100) != 100:
        raise ValueError('Mismatched Tank Chinook schedule')
    estimates = {}
    for name, period in [('published', source['periodFrames']), ('fastestRecorded', min(trips)),
                         ('slowestRecorded', max(trips))]:
        source['periodFrames'] = period
        comparison = probe(content, case, {}, rule)
        estimates[name] = dict(periodFrames=period, firstDelayFrames=source['firstDelayFrames'],
            four=comparison['withSortie']['stage'], six=comparison['twoHumveesFourMissileDefenders']['stage'],
            sixWithReserve=comparison['sixWithCollectorReserve']['stage'],
            eight=comparison['withEightAway']['stage'],
            collectorLoss=comparison['collectorLoss'])
    return dict(recorderSha256=digest, observedInitialCash=event['initialCash'], firstDeliveryFrame=frames[0],
                observedTripFrames=trips, estimates=estimates, gameplayQualified=False)


def review(content,cases,game_root,*,tank_recorder=None):
    compiler = load_compiler()
    compiler.validate_bundle(content)
    rules = content['missionRules']
    if rules['nativeDifficulty'] != 'normal' or cases['initialCash'] != rules['reviewedInitialCash'] or cases['initialCash'] != 5000:
        raise ValueError('Expected a matched Normal $5,000 opening')
    from _foundry_offline.native_mission_routes import native_general_can_enter
    from _foundry_offline.production import GENERAL_KEYS
    from _foundry_offline.constants import MAP_SLOTS
    ledger=extract(game_root,content['authoredSource'],armies={'infantry':{'Infa_ChinaTankDragon':1},
                   'tank':{'Tank_ChinaInfantryTankHunter':1},'nuke':{'Nuke_ChinaInfantryTankHunter':1}},extras={})
    if ledger['unresolved']:
        raise ValueError(ledger['unresolved'])
    if ledger['retailHashes'] != rules['sourceBindings']['loadedData']:
        raise ValueError('Different retail unit data')
    camp,=[c for c in content['camps'] if c['clusterId']=='rocket_tank_hold_medium']
    rule,=[r for r in content['authoredSource']['clusterAccessRules'] if r['clusterId']==camp['clusterId']]
    if camp['requiredMissionGate']!='hold' or rule['gate']!='mission_hold':
        raise ValueError('Changed reference camp gate')
    rows=[]
    for case in cases['cases']:
        general=case['general']
        plan = case['plan']
        if (plan['general'] != general or plan['mapKey'] != case['mapKey'] or plan['startingReinforcements']
                or plan['objectiveBinding']['scriptHash'] != rules['sourceBindings']['maps'][case['mapKey']]['scriptHash']):
            raise ValueError('Unmatched mission, general, script source or starting assets')
        # Preserve the existing matched ledger's enriched facts for common templates.
        extra={k:v for k,v in ledger['templates'].items() if k not in case['mechanics']['templates']}
        args=(content,case,extra,rule)
        base=probe(*args)
        alternatives=[]
        if general in ('tank','nuke','infantry'):
            alternatives.append(probe(*args,two_trucks=True))
        if general in ('tank','nuke'):
            for two in (False,True):
                alternatives.append(probe(*args,tank_hunters=True,two_trucks=two))
        rows.append(dict(base,alternatives=alternatives))
    expected={(g,k) for g in GENERAL_KEYS for k in MAP_SLOTS if native_general_can_enter(k,g)}
    if len(rows)!=len(expected) or {(r['general'],r['opponent']) for r in rows}!=expected:
        raise ValueError('Incomplete native matchup coverage')
    report = dict(kind='medium_camp_purchase_comparison',difficulty='normal',initialCash=5000,
                calibrationCamp=camp['clusterId'],authoredTags=rule['authoredWeaknessTagIds'],
                sourceHash=content['sourceHash'],combatProfileHash=content['combatProfileHash'],
                bundleHash=content['bundleHash'],rows=rows,gameplayQualified=False,
                interpretation='Four at home, one paid loss and four or eight separate counter units. Costs estimate departure only. Travel, wave survival and combat outcome are unmeasured.')
    if tank_recorder is not None:
        report['tankAirForceTripSensitivity'] = tank_trip_sensitivity(content, cases, tank_recorder)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for field in ('content','cases','game-root','out'):
        p.add_argument('--'+field,type=Path,required=True)
    p.add_argument('--tank-recorder', type=Path, help='Compare the historical one-Chinook trip interval on Tank')
    a=p.parse_args()
    result=review(read(a.content),read(a.cases),a.game_root,tank_recorder=a.tank_recorder)
    result['caseFileSha256']=sha256(a.cases.read_bytes()).hexdigest()
    write_new(a.out,result)
