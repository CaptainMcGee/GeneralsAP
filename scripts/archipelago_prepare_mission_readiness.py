"""Prepare reviewed Tank approaches in a NEW directory. No launch or seed generation."""
import argparse
from copy import deepcopy
from pathlib import Path

from archipelago_build_foundry import load_compiler, read
from archipelago_verify_offline_path import write_new


def assessment(threats, defense, recovery, assumptions, refs, objective=None):
    result = dict(threats=threats, defense=defense, recovery=recovery,
                  assumptions=assumptions, sourceRefs=refs)
    if objective:
        result['objectiveMethod'] = objective
    return result


class Purchases:
    """An example ordering, not a required player build order."""
    def __init__(self):
        self.actions = []
        self.last = {}

    def buy(self, label, count=1):
        for _ in range(count):
            key = 'purchase-' + str(len(self.actions) + 1)
            # Completing each purchase is conservative; different producers may
            # operate concurrently in real play. Never spend income in advance.
            self.actions.append(dict(id=key, kind='buy', template=label,
                after=[self.actions[-1]['id']] if self.actions else []))
            self.last[label] = key

    def add(self, key, kind, **fields):
        self.actions.append(dict(id=key, kind=kind,
            after=[self.actions[-1]['id']] if self.actions else [], **fields))


def permission_items(bundle, pack, plan):
    """A declared test inventory using the real same-general purchase tree."""
    from _foundry_offline import mission_readiness as m
    from _foundry_offline.item_groups import ITEM_BINDINGS
    from _foundry_offline.foundry_source import GENERAL_ROUTES, general_key
    from _foundry_offline.reinforcements import BY_KEY
    names = m.referenced_items({**pack, 'plans': [plan]})
    units = {row['unitId']: row for row in bundle['authoredSource']['unitBuildRules']}
    def visit(node):
        if 'item' in node:
            return {ITEM_BINDINGS.get(node['item'], (node['item'],))[0]}
        if 'all' in node:
            return set().union(*(visit(child) for child in node['all']))
        if 'any' in node:
            options = [visit(child) for child in node['any']]
            return min(options, key=lambda value: (len(value - names), sorted(value)))
        if 'science' in node:
            raise ValueError('This proposal cannot assume an optional/earned promotion')
        raise ValueError('Unresolved native permission expression')
    facts = pack['mechanics']['templates']
    labels = {a['template'] for a in plan['actions'] if a['kind'] == 'buy'}
    labels.update(plan['sustain']['replacementForce'])
    labels.update(BY_KEY[key]['engine'] for key in plan['startingReinforcements'])
    for label in sorted(labels):
        uid = facts[label].get('unitId')
        if not uid:
            continue
        unit = units[uid]
        paths = [path for path in unit['sourceBuildFacts']['paths']
                 if general_key(path['general']) == general_key(GENERAL_ROUTES[plan['general']][1])
                 and path['producer'] == facts[label]['producer']]
        if len(paths) != 1:
            raise ValueError('Ambiguous same-general purchase permission: ' + label)
        names.update(visit(paths[0]['requirements']))
    return names


def prepare(bundle, ledger, opening, decoded):
    load_compiler()
    from _foundry_offline import mission_readiness as m
    from _foundry_offline.permanent_rewards import RewardPolicy
    from _foundry_offline.reinforcements import BY_KEY, policy as reinforcement_policy
    from _foundry_offline.foundry_source import GENERAL_ROUTES, Route, unit_rules_by_id
    from _foundry_offline.reward_access import unit_access
    from _foundry_offline.item_groups import ITEM_BINDINGS
    from dataclasses import replace

    if ledger['unresolved']:
        raise ValueError('Native ledger still has unresolved facts')
    if ledger['sourceHash'] != m.digest(bundle['authoredSource']):
        raise ValueError('Native ledger does not describe this authored source')
    m.validate_rules(opening, bundle['sourceHash'])
    if (len(opening['plans']) != 1 or opening['plans'][0]['mapKey'] != 'tank'
            or opening['plans'][0]['general'] != 'toxin'):
        raise ValueError('Expected the separately reviewed Toxin/Tank opening')
    tank = decoded['GC_TankGeneral']
    mechanics = {k: deepcopy(ledger[k]) for k in ('templates', 'starts')}
    mechanics['incomeSources'] = deepcopy(opening['mechanics']['incomeSources'])
    mechanics['supplyStocks'] = {'tank-home': dict(amount=30000, mapKey='tank',
        sourceRef='GC_TankGeneral:SupplyDock_Player; 400 boxes at 75 credits')}
    for source in mechanics['incomeSources'].values():
        source.update(stock=7500, stockId='tank-home')
        source['assumptions'] = [
            'The reviewed near-home Stash placement and four reserved Workers are used.',
            'First payments remain at 60/61/62/63 seconds; 15-second subsequent trips are estimates.',
            'Each Worker has a disjoint 100-box quota from ONE 400-box depot.']
    mechanics['incomeSources']['tank-home-chinook'] = dict(amount=600, stock=30000,
        stockId='tank-home', periodFrames=1200, firstDelayFrames=2100, ratePercent=100,
        requires={'AirF_AmericaSupplyCenter': 1}, collectors={'AFG_AmericaVehicleChinook': 1},
        sourceRef='Tank near-home Supply Center placement review; native Chinook capacity 8 boxes',
        assumptions=['First payment 90 seconds after control, then one 600-credit deposit per 40 seconds.',
                     'Travel, landing, threat avoidance and congestion are reviewed estimates, not measured throughput.'])

    refs = ['GC_TankGeneral:' + tank['scriptSha256'],
            'Tank near-home supply footprint/approach review 2026-11-09',
            'THREAT-REVIEW-CORRECTION-R2.md', 'native-ledger.json:' + m.digest(ledger)]
    common = [
        'Normal native difficulty; configured 3000 start. No free rank, research, optional powers or imaginary income.',
        'Do not provoke camps while establishing the base. Camp access remains a different question.',
        'Sensible scouting, spread infantry, ordinary positioning and losses; no perfect laser lock or base-wipe reward run.',
        'The 120-second construction timer is NOT an attack-free window or a first-contact deadline.',
        'Amounts below are one conservative purchase example, not universal minimum force sizes.']
    plans = []

    def base(key, general, name, reinforcements, sustain):
        p = dict(id=key, name=name, mapKey='tank', general=general, basis='reviewed_estimate',
            sourceRefs=refs, assumptions=list(common), unresolved=[], admittedPlaytest=True,
            startingReinforcements=reinforcements, sustain=sustain, objectives=['tank-build-facilities'],
            gameplayQualified=False)
        p['assessments'] = {
            'opening': assessment(
                ['Incremental Tank ground attacks after AI construction activation; preplaced bunkers/turrets are distant, not disabled.'],
                ['Keep the starting screen between collection and the approach, with a builder available.'],
                ['Early paid units expand the screen before investing in the late attack force.'], common, refs),
            'hold': assessment(
                ['Repeated Battlemasters with Gattling/Troop Crawler support; later aircraft must be covered.'],
                ['Keep the declared home defense protecting the dock and completed producers.'],
                ['Retain the priced replacement bundle in cash, working queues, and enough undepleted supply to replenish it.'],
                ['Replacement work allowance covers this estimated loss bundle, not an arbitrary universal survival timer.'], refs),
            'win': assessment(
                ['Continued ground/air attacks, entrenched turrets/bunkers and possible native Nuclear Missile activation.'],
                ['Keep a separate home force; do not double-spend it on the assault.'],
                ['The same collection and replacement checks continue through the objective operation.'],
                ['Scout and prioritize enemy production, builders and any Nuclear Missile site; spread essential base assets.',
                 'Artillery escort adequacy and survival under sustained native pressure are tactical estimates, not combat evidence.'], refs,
                'A protected ground artillery advance destroys Tank build facilities/builders; END_Start_USA/GLA requires PLAYER_ALL_BUILDFACILITIES_DESTROYED(AIOpponent), then natural VICTORY. No medal substitutes for this operation.')}
        return p

    worker = 'Chem_GLAInfantryWorker'
    rebel = 'Chem_GLAInfantryRebel'
    rpg = 'Chem_GLAInfantryTunnelDefender'
    scorpion = 'Chem_GLATankScorpion'
    quad = 'Chem_GLAVehicleQuadCannon'
    buggy = 'Chem_GLAVehicleRocketBuggy'
    dealer = 'Chem_GLAArmsDealer'
    sources = list(opening['mechanics']['incomeSources'])
    for reinforced in (False, True):
        starting = ({'reinforcement.' + scorpion: 2, 'reinforcement.' + quad: 1}
                    if reinforced else {})
        home = {scorpion: 4, quad: 3, rebel: 4}
        if not reinforced:
            home[rpg] = 4
        sustain = dict(incomeSources=sources, producers={dealer: 1, 'Chem_GLABarracks': 1},
            defense=home, replacementForce={scorpion: 1, quad: 1, worker: 1}, recoveryFrames=1800)
        # The Command Center actually produces replacement Workers.
        sustain['producers']['Chem_GLACommandCenter'] = 1
        p = base('tank-toxin-' + ('reinforced-vehicles' if reinforced else 'infantry-to-vehicles'),
                 'toxin', 'Toxin: ' + ('reinforced Scorpions and Quads' if reinforced else 'RPG/Rebel screen, then vehicles'),
                 starting, sustain)
        if reinforced:
            p['assumptions'].append('Own exactly the two Scorpion and one Quad reinforcement copies, plus their normal unlock/building permissions. No RPG permission is required.')
        else:
            p['assumptions'].append('Early RPGs/Rebels cover initial tanks/infantry; no Scorpion Rockets, RPG laser-lock or optional promotion is assumed.')
        a = Purchases()
        # Preserve the already-reviewed opening placement/travel waits exactly.
        a.actions = deepcopy(opening['plans'][0]['actions'])
        a.actions = [x for x in a.actions if x['kind'] != 'checkpoint']
        if reinforced:
            a.actions = [x for x in a.actions if x.get('template') != rebel]
        else:
            a.buy(rpg, 4)
        a.add('opening', 'checkpoint', stage='opening', defense=({scorpion: 2, quad: 1} if reinforced else {rpg: 4, rebel: 4}))
        a.add('first-loss', 'pressure', defense=({scorpion: 2, quad: 1} if reinforced else {rpg: 4, rebel: 4}),
              losses=({scorpion: 1} if reinforced else {rpg: 1, rebel: 1}))
        if not reinforced:
            a.buy(rpg)
            a.buy(rebel)
        a.buy(dealer)
        a.buy(scorpion, 3 if reinforced else 4)
        a.buy(quad, 2 if reinforced else 3)
        if reinforced:
            a.buy(rebel, 4)
        a.add('hold', 'checkpoint', stage='hold', defense=home)
        a.buy('Chem_GLAPalace')
        a.add('technology-losses', 'pressure', defense=home, losses={scorpion: 1, quad: 1})
        a.buy(scorpion)
        a.buy(quad)
        a.buy(buggy, 6)
        a.buy(scorpion, 4)
        a.buy(quad, 2)
        a.add('massing-losses', 'pressure', defense=home, losses={scorpion: 1, quad: 1})
        a.buy(scorpion)
        a.buy(quad)
        p['assessments']['win']['recovery'].append('Two example Scorpion/Quad replacement bundles are actually purchased while developing and massing; this is a spending allowance, not an invented attack timetable.')
        attack = {buggy: 6, scorpion: 4, quad: 2}
        for label, count in attack.items():
            a.add('sortie-' + label, 'assign', template=label, count=count, to='attack')
        a.add('tank-objective', 'objective', objective='tank-build-facilities', force=attack,
              homeDefense=home, sourceRef=refs[0] + ':END_Start_GLA',
              method=p['assessments']['win']['objectiveMethod'])
        a.add('win', 'checkpoint', stage='win', defense=home)
        p['actions'] = a.actions
        plans.append(p)

    md = 'AirF_AmericaInfantryMissileDefender'
    ranger = 'AirF_AmericaInfantryRanger'
    humvee = 'AirF_AmericaVehicleHumvee'
    medic = 'AirF_AmericaVehicleMedic'
    tomahawk = 'AirF_AmericaVehicleTomahawk'
    factory = 'AirF_AmericaWarFactory'
    home = {md: 6, ranger: 4, humvee: 2, medic: 1}
    p = base('tank-air-force-reinforced', 'air_force', 'Air Force: reinforced screen, Humvees and protected Tomahawks',
        {'reinforcement.' + md: 2, 'reinforcement.' + ranger: 2},
        dict(incomeSources=['tank-home-chinook'], producers={factory: 1, 'AirF_AmericaBarracks': 1,
                                                          'AirF_AmericaSupplyCenter': 1},
             defense=home, replacementForce={md: 2, ranger: 1, humvee: 1, 'AFG_AmericaVehicleChinook': 1}, recoveryFrames=1800))
    p['assumptions'].append('Two owned MD and two Ranger reinforcements cover early development; no perfectly efficient laser lock is required.')
    a = Purchases()
    a.buy('AirF_AmericaPowerPlant')
    a.buy('AirF_AmericaSupplyCenter')
    a.add('chinook-income', 'income', source='tank-home-chinook')
    a.add('opening', 'checkpoint', stage='opening', defense={md: 2, ranger: 2})
    a.buy('AirF_AmericaBarracks')
    a.buy(md, 2)
    a.add('screen-loss', 'pressure', defense={md: 4, ranger: 2}, losses={md: 1, ranger: 1})
    a.buy(md, 3)
    a.buy(ranger, 3)
    a.buy(factory)
    a.buy(humvee, 2)
    a.buy(medic)
    a.add('hold', 'checkpoint', stage='hold', defense=home)
    # This adds enough real power before Strategy Center draw. Native prerequisites
    # allow War Factory OR Airfield, not both; the constructed factory is used.
    a.buy('AirF_AmericaPowerPlant')
    a.buy('AirF_AmericaStrategyCenter')
    a.add('technology-losses', 'pressure', defense=home, losses={md: 2, ranger: 1, humvee: 1})
    a.buy(md, 2)
    a.buy(ranger)
    a.buy(humvee)
    a.buy(tomahawk, 4)
    a.buy(humvee, 3)
    a.buy(md, 6)
    a.buy(ranger, 2)
    a.buy(medic)
    a.add('massing-losses', 'pressure', defense=home, losses={md: 2, ranger: 1, humvee: 1})
    a.buy(md, 2)
    a.buy(ranger)
    a.buy(humvee)
    p['assessments']['win']['recovery'].append('Two MD/Ranger/Humvee loss bundles are bought back during development; no casualty-free massing or fixed wave interval is assumed.')
    attack = {tomahawk: 4, humvee: 3, md: 6, ranger: 2, medic: 1}
    for label, count in attack.items():
        a.add('sortie-' + label, 'assign', template=label, count=count, to='attack')
    a.add('tank-objective', 'objective', objective='tank-build-facilities', force=attack,
          homeDefense=home, sourceRef=refs[0] + ':END_Start_USA',
          method=p['assessments']['win']['objectiveMethod'])
    a.add('win', 'checkpoint', stage='win', defense=home)
    p['actions'] = a.actions
    plans.append(p)

    pack = dict(kind=m.KIND, schemaVersion=3, sourceHash=bundle['sourceHash'],
        nativeDifficulty='normal', mechanics=mechanics, plans=plans,
        status='reviewed_provisional_not_gameplay_qualified',
        sourceBindings=dict(mapHash=tank['mapSha256'], scriptHash=tank['scriptSha256'],
                            loadedData=ledger['retailHashes']))
    pack['mechanicsHash'] = m.digest(mechanics)
    pack['rulesHash'] = m.digest(pack)
    m.validate_rules(pack, bundle['sourceHash'])
    policy = replace(RewardPolicy(), initial_cash=3000)
    results = []
    for plan in plans:
        owned = {BY_KEY[key]['name']: count for key, count in plan['startingReinforcements'].items()}
        # These are declared permission scenarios, never precollected AP seeds.
        names = permission_items(bundle, pack, plan)
        owned.update({name: max(1, owned.get(name, 0)) for name in names})
        can_field = unit_access(bundle, policy)
        units = unit_rules_by_id(bundle['authoredSource'])
        has = lambda n, _: owned.get(ITEM_BINDINGS.get(n, (n,))[0], 0) > 0
        route = Route(*GENERAL_ROUTES[plan['general']], native_science_has=lambda _: False)
        stages = {stage: m.evaluate_plan(pack, plan, policy, lambda n: owned.get(n, 0),
                    lambda uid: uid in units and can_field(has, 1, units[uid], route),
                    lambda _: False, stage=stage,
                    reinforcement_policy=reinforcement_policy((0, 6))) for stage in m.STAGES}
        results.append(dict(planId=plan['id'], declaredItems=sorted(owned),
                            declaredInventory=dict(sorted(owned.items())), stages=stages,
                            offlinePermissionsAndAccounting=True, gameplayQualified=False))
    return pack, dict(schemaVersion=1, kind='generalsap_mission_accounting_review',
        rulesHash=pack['rulesHash'], cases=results, launchedGame=False, generatedSeed=False,
        playedSeedUnchanged=True, reinforcedApproachesRequireOptInSeedPolicy=True,
        unresolved=['Other seven missions still need map-specific funded Hold/Win approaches.',
                    'Unreinforced Air Force Tank opening remains unresolved at the preserved 3000 start.',
                    'Reviewed tactical force/loss and collection estimates are not game acceptance.',
                    'Old 31-check preset still includes retired Building Repairs; no replacement pool is assumed.'])


def map_review(decoded):
    from _foundry_offline.native_mission_routes import native_general_can_enter
    from _foundry_offline.production import GENERAL_KEYS
    from _foundry_offline.constants import MAP_SLOTS
    maps = dict(air_force='GC_AirGeneral', toxin='GC_ChemGeneral', boss='GC_ChinaBoss',
        laser='GC_LaserGeneral', nuke='GC_NukeGeneral', stealth='GC_Stealth',
        superweapon='GC_SuperWeaponsGeneral', tank='GC_TankGeneral')
    pending = {
        'air_force': ('Toxin Quad-supported ground advance',
            'Price collection/AA defense under the actual air attacks before admitting a Buggy-supported advance; do not reuse Tank income or timers.'),
        'toxin': ('Air Force mobile defense and protected Tomahawks',
            'Review collector exposure, toxin clouds/garrisons, native attacks and the cost of continuing defense; no toxin-immunity assumption.'),
        'laser': ('Air Force protected Tomahawks or Toxin Buggies',
            'Fund the screen against Laser tanks and the artillery approach to powered defenses; trace construction-triggered attacks rather than assuming unlock ownership fires them.'),
        'nuke': ('Air Force mobile defense and a protected priority strike',
            'Review actual nuclear launch/production triggers and accessible supplies; stage an objective-capable force without leaving collectors or production undefended.'),
        'stealth': ('Air Force screened advance with owned detection',
            'Two hostile owners must lose build facilities. Verify a native detection method and its actual permission; no invisible-unit detection may be invented.'),
        'superweapon': ('Air Force air/ground operation',
            'Review EMP/air threats, Particle timing and separated objective access. Mission aircraft remain legal despite combat-lab exclusions; never borrow another general aircraft.'),
        'boss': ('A late same-general combined operation',
            'Seven medals admit the map only. Fund defense, rebuilding and access to the five native production/builder target types; verify all staged superweapon/reinforcement pressure.'),
        'tank': ('Three explicit Toxin/Air Force approaches',
            'Reviewed estimates now have priced home/attack/replacement forces. Unreinforced Air Force and tactical adequacy under native pressure remain unproved.'),
    }
    pressure_actions = {'CREATE_REINFORCEMENT_TEAM', 'RECRUIT_TEAM', 'TEAM_HUNT',
        'TEAM_ATTACK_AREA', 'SKIRMISH_FIRE_SPECIAL_POWER_AT_MOST_COST',
        'PLAYER_ENABLE_BASE_CONSTRUCTION', 'PLAYER_ENABLE_UNIT_CONSTRUCTION'}
    result = []
    for key in MAP_SLOTS:
        data = decoded[maps[key]]
        scripts = data['scripts']
        victories = [s for s in scripts if (s['name'].startswith('END_Start_')
                      or s['name'] in ('Boss is defeated', 'End the mission'))]
        pressure = [s for s in scripts if s['normal']
                    and any(a['name'] in pressure_actions for a in s['actions'])]
        result.append(dict(mapKey=key, mapHash=data['mapSha256'], scriptHash=data['scriptSha256'],
            legalGenerals=[g for g in GENERAL_KEYS if native_general_can_enter(key, g)],
            sourceBackedVictoryScripts=victories, sourceBackedPressureScripts=pressure,
            reviewedApproach=pending[key][0], remainingReview=pending[key][1],
            admittedApproaches=3 if key == 'tank' else 0, gameplayQualified=False,
            distinction='Scripts establish conditions/actions, not combat success or safe collection rates.'))
    return dict(schemaVersion=1, kind='generalsap_mission_source_review', maps=result,
        admittedRuleScope='Provisional Tank approaches only; remaining maps fail closed.',
        legalAllNineCombinations=sum(len(row['legalGenerals']) for row in result),
        legalHistoricalThreeCombinations=sum(sum(g in row['legalGenerals'] for g in ('air_force', 'tank', 'toxin')) for row in result),
        launchedGame=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('content', 'ledger', 'opening', 'decoded', 'out'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise ValueError('A fresh output directory is required')
    pack, report = prepare(read(args.content), read(args.ledger), read(args.opening), read(args.decoded))
    args.out.mkdir(parents=True)
    write_new(args.out / 'mission-rules-v3.json', pack)
    write_new(args.out / 'accounting-report.json', report)
    write_new(args.out / 'eight-map-review.json', map_review(read(args.decoded)))
    bundle = read(args.content)
    bundle['missionRules'] = pack
    compiler = load_compiler()
    bundle['bundleHash'] = compiler.digest({k: v for k, v in bundle.items() if k != 'bundleHash'})
    compiler.validate_bundle(bundle)
    write_new(args.out / 'content.provisional.json', bundle)
    print('Prepared', len(pack['plans']), 'provisional Tank approaches; no game or seed generation.')
    for row in report['cases']:
        print(row['planId'], {k: v['status'] for k, v in row['stages'].items()})
    if any(value['status'] != 'supported' for row in report['cases'] for value in row['stages'].values()):
        raise SystemExit('Accounting/permission failure retained in the new report; do not package this proposal.')


if __name__ == '__main__':
    main()
