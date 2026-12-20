"""Explain the paid Hold/Win examples using their actual AP items, by matchup."""
import argparse
from collections import Counter
import hashlib
from pathlib import Path

from archipelago_build_foundry import load_compiler, read
from archipelago_mission_objectives import matchup_tactics, tank_boss_opening_budget
from archipelago_verify_offline_path import write_new


def economy_frontier(replay, inventory, policy, income_item, reserve_item):
    """Bounded hypothetical receipts for one fixed paid plan, never AP admission.

    Keep existing permissions; enumerate only cash and the two supply rewards.
    A Win alternative must independently fund Hold on this same plan/inventory.
    Component-wise minima retain interpretable tradeoffs without inventing grind.
    """
    cash_item = 'Progressive Starting Money'
    families = (cash_item, income_item, reserve_item)
    base = dict(inventory)
    limits = tuple(policy.copy_count(key) for key in ('starting_money','supply_yield','supply_reserve'))
    if any(type(base.get(name,0)) is not int or not 0<=base.get(name,0)<=limit
           for name,limit in zip(families,limits)):
        raise ValueError('Existing receipts exceed the bounded comparison policy')
    trials = []
    for income in range(base.get(income_item, 0), limits[1]+1):
        for reserve in range(base.get(reserve_item, 0), limits[2]+1):
            for cash in range(base.get(cash_item, 0), limits[0]+1):
                copies = (cash, income, reserve)
                if any(r['hold']['status']=='supported' and r['win']['status']=='supported'
                       and all(a<=b for a,b in zip(r['copies'],copies)) for r in trials):
                    break
                owned = dict(base)
                owned.update(zip(families, copies))
                hold = replay(owned, 'hold')
                win = replay(owned, 'win')
                trials.append(dict(copies=copies, hold=hold, win=win))
                # Any larger cash inventory at these same supply counts is
                # dominated by this already verified Hold+Win witness. No
                # monotonic-success assumption or untested binary search.
                if hold['status']=='supported' and win['status']=='supported':
                    break
    def supported(row, stage):
        return (row[stage]['status']=='supported' and
                (stage!='win' or row['hold']['status']=='supported'))
    result = {}
    for stage in ('hold', 'win'):
        feasible = [r for r in trials if supported(r, stage)]
        minima = [r for r in feasible if not any(
            other['copies'] != r['copies'] and
            all(a<=b for a,b in zip(other['copies'],r['copies']))
            for other in feasible)]
        result[stage] = [dict(hypotheticalEarnedInventory=True,
                            additionalReceipts={name:n-base.get(name,0) for name,n in zip(families,r['copies']) if n>base.get(name,0)},
                            startingCash=policy.initial_cash+policy.benefit('starting_money',r['copies'][0]),
                            checkpoint=r[stage].get('stages',{}).get(stage),
                            holdCheckpoint=r['hold'].get('stages',{}).get('hold')) for r in sorted(minima,key=lambda row:row['copies'])]
    return dict(trialCount=len(trials), configuredCopyLimits=dict(zip(families,limits)), alternatives=result,
                baseline={stage:trials[0][stage] for stage in ('hold','win')},
                basis='Fixed paid buy order; hypothetical earned receipts, not seed reachability or gameplay qualification')


def compare_economy(content, cases, policy, income_item, reserve_item):
    from _foundry_offline import mission_readiness as m
    from _foundry_offline.foundry_source import GENERAL_ROUTES, Route
    from _foundry_offline.item_groups import ITEM_BINDINGS
    rules = m.unit_rules_by_id(content['authoredSource'])
    access = m.unit_access(content, policy, None)
    rows = []
    already_funded = []
    tactics = {}
    maps = content.get('missionRules', {}).get('sourceBindings', {}).get('maps', {})
    for case in cases:
        plan = dict(case['plan'], admittedPlaytest=True)
        tactics[plan['id']] = matchup_tactics(plan, maps.get(plan['mapKey'], {}).get('mapHash'))
        pack = dict(kind=m.KIND, nativeDifficulty='normal', schemaVersion=4,
                    sourceHash=content['sourceHash'], mechanics=case['mechanics'], plans=[plan])
        route = Route(*GENERAL_ROUTES[plan['general']], native_science_has=lambda _:False)
        def replay(owned, stage):
            def count(name):
                return owned.get(ITEM_BINDINGS.get(name,(name,))[0],0)
            def can_field(uid):
                return uid in rules and access(lambda name,_:count(name)>0,1,rules[uid],route)
            return m.evaluate_plan(pack,plan,policy,count,can_field,lambda _:False,stage=stage)
        base = case['declaredInventory']
        if all(replay(base,stage)['status']=='supported' for stage in ('hold','win')):
            already_funded.append(plan['id'])
            continue
        result = economy_frontier(replay,base,policy,income_item,reserve_item)
        rows.append(dict(general=plan['general'],opponent=plan['mapKey'],planId=plan['id'],
                         declaredPermissions=base,**result))
    return dict(kind='generalsap_hypothetical_economy_frontiers',sourceHash=content['sourceHash'],
                policy=policy.to_dict(),cases=rows,alreadyFundedWithoutAdditionalReceipts=already_funded,
                tacticsByPlan=tactics, admittedForAP=False,gameplayQualified=False,
                limitation='Successful scheduled deliveries and fixed provisional paid armies only; receipts must actually be earned. No route search, grant or seed edit.')


def explain(pack, plan, content, policy, inventory, stage):
    from _foundry_offline import mission_readiness as m
    from _foundry_offline.foundry_source import GENERAL_ROUTES, Route
    from _foundry_offline.item_groups import ITEM_BINDINGS

    route = Route(*GENERAL_ROUTES[plan['general']], native_science_has=lambda _: False)
    rules = m.unit_rules_by_id(content['authoredSource'])
    access = m.unit_access(content, policy, None)

    def replay(owned, frames=()):
        def count(name):
            return owned.get(ITEM_BINDINGS.get(name, (name,))[0], 0)
        def can_field(uid):
            return uid in rules and access(lambda name, _: count(name) > 0, 1, rules[uid], route)
        return m.evaluate_plan(pack, plan, policy, count, can_field, lambda _: False, stage=stage, observe_frames=frames)

    def opening_detail(owned, result):
        if stage != 'win':
            return {}
        terrain = content['missionRules'].get('sourceBindings', {}).get('maps', {}).get(plan['mapKey'], {})
        budget = tank_boss_opening_budget(pack, plan, terrain.get('mapHash'), result, lambda frames: replay(owned, frames))
        return {'openingBudget': budget} if budget is not None else {}

    owned = dict(inventory)
    result = replay(owned)
    if result['status'] != 'supported':
        return dict(status='unfunded-or-unavailable', reason=result.get('reason'), action=result.get('action'),
                    **opening_detail(owned, result))
    # Minimize only this particular buy order. An alternative army may need different items.
    for name in sorted(owned):
        while owned.get(name, 0) > 0:
            fewer = dict(owned)
            fewer[name] -= 1
            if replay(fewer)['status'] != 'supported':
                break
            owned = fewer
    owned = {k:v for k,v in owned.items() if v}
    result = replay(owned)
    if result['status'] != 'supported':
        raise ValueError(f'Inconsistent minimized example {plan["id"]} {stage}')
    losses = {}
    for name in owned:
        fewer = dict(owned)
        fewer[name] -= 1
        rejected = replay(fewer)
        if rejected['status'] == 'supported':
            raise ValueError(f'Redundant item in minimized example: {name}')
        losses[name] = rejected.get('reason')
    explanation=dict(status='resource-tested', items=owned, stage=result['stages'][stage], missingOne=losses,
                     **opening_detail(owned, result))
    transitions=[dict(switch=after['incomeTransition'], frame=after['frame'], bank=after['bank'],
                      replacementCost=after['replacementCost'], priorUncollected=before['remainingProtectedSupply'],
                      newUncollected=after['remainingProtectedSupply'])
                 for before,after in zip(result.get('sustainChecks',[]),result.get('sustainChecks',[])[1:])
                 if 'incomeTransition' in after]
    if transitions:
        explanation['incomeTransitions']=transitions
    return explanation


def register(content, cases, reviewed_funding, alternatives=(), *, economy_policy=None):
    from _foundry_offline import mission_readiness as m
    from _foundry_offline.native_mission_routes import native_general_can_enter
    from _foundry_offline.production import GENERAL_KEYS
    from _foundry_offline.constants import MAP_SLOTS
    from _foundry_offline.permanent_rewards import RewardPolicy, current_world_economy, STANDARD_STARTING_MONEY_CAP

    standard = content['missionRules']['reviewedInitialCash']
    if standard != cases['initialCash'] or reviewed_funding['admittedRulesHash'] != content['missionRules']['rulesHash']:
        raise ValueError('Income policy or reviewed-funding artifact differs from selected content')
    policy = economy_policy or (RewardPolicy.from_dict(cases['economyPolicy']) if 'economyPolicy' in cases else
                               current_world_economy(RewardPolicy(initial_cash=standard,starting_money_cap=STANDARD_STARTING_MONEY_CAP,supply_economy_enabled=True,supply_economy_version=2)))
    if 'economyPolicy' in cases and RewardPolicy.from_dict(cases['economyPolicy'])!=policy:
        raise ValueError('Selected economy policy differs from prepriced cases; regenerate cases with that exact policy')
    if policy.initial_cash!=standard:
        raise ValueError('Selected economy base cash differs from the authored and prepriced cases')
    rows = {}

    names = {u['unitId']:u.get('displayName') for u in content['authoredSource']['unitBuildRules']}

    def include(key, pack, plan, inventory, basis, expected_stages=None):
        if (plan['general'], plan['mapKey']) != key or plan.get('startingReinforcements'):
            raise ValueError('Wrong matchup or an unoffered starting reinforcement')
        # The exported economic plan stays outside the AP admission list. Replay
        # its own effect dependencies privately, as the source economics tests do.
        if not plan['admittedPlaytest']:
            plan = dict(plan, admittedPlaytest=True)
            pack = dict(pack, plans=[plan])
        templates = pack['mechanics']['templates']
        def army(force):
            counts = Counter()
            for label, count in force.items():
                counts[names.get(templates[label].get('unitId')) or label] += count
            return dict(counts)
        objective = next(a for a in plan['actions'] if a['kind']=='objective')
        entry = dict(planId=plan['id'], basis=basis, home=army(plan['sustain']['defense']),
                     replacement=army(plan['sustain']['replacementForce']), attack=army(objective['force']))
        entry['incomeSources'] = {a['source']:pack['mechanics']['incomeSources'][a['source']]
                                  for a in plan['actions'] if a['kind']=='income'}
        entry['protectedIncomeSources'] = plan['sustain']['incomeSources']
        entry['tactics'] = matchup_tactics(plan, content['missionRules']['sourceBindings']['maps'][key[1]].get('mapHash'))
        if basis=='GLA dock defense followed by operating markets':
            entry['paidMarkets'] = sum(a.get('count',1) for a in plan['actions'] if a['kind']=='buy'
                                       and 'BlackMarket' in a['template'])
        if 'detectorEntitlement' in plan:
            entry['detectorEntitlement'] = plan['detectorEntitlement']
        for stage in ('hold','win'):
            entry[stage] = explain(pack, plan, content, policy, inventory, stage)
            if expected_stages and stage in expected_stages:
                if ((entry[stage]['status']=='resource-tested') !=
                        (expected_stages[stage]['status']=='supported')):
                    raise ValueError(f'Source replay disagrees for {key} {stage}: {entry[stage]}')
        if entry['win']['status']=='resource-tested' and entry['hold']['status']!='resource-tested':
            raise ValueError('Win without a funded Hold for the same general')
        rows[key]['routes'].append(entry)

    expected = {(g,k) for g in GENERAL_KEYS for k in MAP_SLOTS if native_general_can_enter(k,g)}
    baseline = [(case['general'], case['mapKey']) for case in cases['cases']]
    if set(baseline) != expected or len(baseline) != len(expected):
        raise ValueError('Expected one baseline per native matchup')
    for case in [*cases['cases'], *alternatives]:
        key = case['general'], case['mapKey']
        if not native_general_can_enter(key[1], key[0]):
            raise ValueError(f'Unexpected matchup {key}')
        plan = case['plan']
        binding = plan['objectiveBinding']
        if binding['scriptHash'] != content['missionRules']['sourceBindings']['maps'][key[1]]['scriptHash']:
            raise ValueError('Economic case and authored mission bind different scripts')
        row = rows.setdefault(key, dict(general=key[0], opponent=key[1], objective=binding, routes=[]))
        if row['objective'] != binding:
            raise ValueError(f'Alternative binds different objectives: {key}')
        pack = dict(kind=m.KIND, nativeDifficulty='normal', schemaVersion=4, sourceHash=content['sourceHash'],
                    mechanics=case['mechanics'], plans=[plan])
        kind = {'baseline':'paid candidate', 'conventional_boss':'conventional Boss assault',
                'conventional_boss_two_collectors':'conventional Boss assault with two collectors',
                'tank_conventional_ordinary':'conventional Tank assault',
                'deferred_markets_after_dock_replacement':'GLA dock defense before markets',
                'boss_dock_to_markets':'GLA dock defense followed by operating markets',
                'owned_scout_drone_entitlement':'paid candidate with Scout Drones'}[case['routeVariant']]
        row['openQuestions'] = list(dict.fromkeys([*row.get('openQuestions', []), *case['tacticalUnknown']]))
        include(key, pack, plan, case['declaredInventory'], kind, case['stages'])
        for alt in case.get('alternatives', []):
            if alt.get('stages',{}).get('win',{}).get('status') != 'supported':
                continue
            # Older case files contain alternatives priced using the paused rewards.
            if any(alt['declaredInventory'].get(name) for name in ('Vehicle Discount','Progressive Production')):
                continue
            include(key, dict(pack, mechanics=alt['mechanics']), alt['plan'], alt['declaredInventory'],
                    kind + ' with received bonuses', alt['stages'])

    installed = {p['id']:p for p in content['missionRules']['plans']}
    for tested in reviewed_funding['cases']:
        plan = installed[tested['planId']]
        if plan['startingReinforcements'] or not plan['admittedPlaytest'] or plan['unresolved']:
            continue
        include((plan['general'],plan['mapKey']),content['missionRules'],plan,tested['declaredInventory'],
                'current reviewed playtest')
    return dict(sourceHash=content['sourceHash'], rulesHash=content['missionRules']['rulesHash'],
                bundleHash=content['bundleHash'], campContextBinding=content['missionRules'].get('campContextBinding'),
                difficulty='normal',initialCash=standard,matchups=list(rows.values()),gameplayQualified=False)


OPPONENTS = {
    'tank': 'Protect the working dock from armor. The Air Force home-dock Tomahawk has a static firing position in range. Whether the force can reach it, keep collecting and finish the factories and builders is open.',
    'air_force': 'Put damaging anti-air near the collectors early. Buying it ahead of armor brings the first Gattling to 2:00 for Tank or 2:45 for Nuke, and the first Quad to 2:20 for Toxin or Demolition on the reviewed opening. A Chinook dropping Rangers also needs a ground response. The native reinforcement script sends a second pair seven seconds after the first. Its first arrival at the base is unmeasured.',
    'laser': 'Three Particle Cannons can begin targeting at 5:00, 5:50 and 6:30 from setup. Ordinary production is eligible. Check whether the dock and a replacement queue survive while a camp force is away. Reaching the power network and finishing the defended approach belong to Win.',
    'nuke': 'The first two silos start their charging sequence at 2:00 and 5:03 from setup. Their named targets are north of the player base and at the west choke. Each script also tries a highest-value target. Check where the dock and the expedition are exposed before choosing a camp route.',
    'toxin': 'Units can be built from the opening. The named SCUD Storm starts as a planned building. Normal releases base construction after 6:00. Its fire script requires the enemy to own a ready SCUD and targets the player start. Keep income working through the ordinary waves and check the later strike separately. The GLA ending enables the USA final victory script.',
    'stealth': 'Both hostile owners must lose their build facilities. Keep detection at home and with the assault. The Chinese and GLA candidates buy detectors. For the USA examples, Scout Drones can attach to separate paid carriers when Scout Drone is the only owned vehicle addon in its conflict group and free upgrade delivery is active. Native detection range is 150. Attachment, survival and coverage of both objectives remain unobserved.',
    'superweapon': 'The first encounter dispatches a Comanche 55 seconds after its trigger. An infantry unit entering Area - PARTICLE 1 can trigger the first cannon sale 26 seconds later. Entry under fire and recovery from subsequent strikes remain open.',
    'boss': 'Seven distinct medals admit the mission. The native ending checks the Boss Airfield, Barracks, War Factory, Command Center and Dozers. All five counts must reach zero. Three superweapons reset to 900 seconds, and taking out the named nuclear bunker can reset them once more. Compare the army-ready time from mission opening with the strike interval from its script trigger. Travel, damage and getting the first disabling strike off still need a Challenge observation.',
}

GENERAL_NAMES = {'air_force':'Air Force', 'laser':'Laser', 'superweapon':'Superweapon', 'tank':'Tank',
                 'infantry':'Infantry', 'nuke':'Nuke', 'toxin':'Toxin', 'demolition':'Demolition',
                 'stealth':'Stealth', 'boss':'Boss'}


def format_list(counts):
    return ', '.join(f'{count}× {name}' if count > 1 else name for name, count in sorted(counts.items()))


def display_register(report):
    import re
    def clock(frame):
        seconds = frame // 30
        return f'{seconds // 60}:{seconds % 60:02}'

    intro = [
        '# Hold and Win by Challenge matchup',
        'Normal difficulty. Each example starts with $5,000 and its native starting assets. Read the row only after obtaining that playable general and opponent entry. The Boss requires all seven different General Medals.',
        'Each row prices a home defense and a separate expedition for the same general, assuming successful scheduled collections. The two permission columns describe the purchases in that example. A finite dock can pay for an army and still run out during a siege.',
        'Judge Hold by what the opponent actually sends against the chosen opening, whether the home force can answer it at the dock, and whether collection and replacement continue while a camp party is away. Win also needs a sustainable push through the chosen approach, a response to recurring strikes and a way to finish every native objective.',
        'Rows labelled “reviewed” have an existing unreinforced AP playtest rule. Practical Hold and Win remain unverified unless separately observed. The played Tank Easy Ranger raid qualifies eight camp checks.',
    ]
    sections = ['\n\n'.join(intro)]
    for opponent, note in OPPONENTS.items():
        block = [f'## Against {GENERAL_NAMES[opponent]}', '', note, '',
                 '| Player | Home purchase permissions | Additional expedition permissions | Home purchases | Expedition purchases |',
                 '| --- | --- | --- | --- | --- |']
        rows = sorted((row for row in report['matchups'] if row['opponent']==opponent),
                      key=lambda row: list(GENERAL_NAMES).index(row['general']))
        for row in rows:
            routes = [route for route in row['routes'] if route['win']['status']=='resource-tested']
            if not routes:
                block.append(f"| {GENERAL_NAMES[row['general']]} | See stage record | Win funding open | | |")
                continue
            # Show an already reviewed route first. Otherwise prefer a funded
            # route with less extra starting money and fewer permissions.
            def preference(route):
                items = route['win']['items']
                return (route['basis']!='current reviewed playtest',
                        opponent=='stealth' and row['general'] in ('air_force','laser','superweapon')
                        and 'detectorEntitlement' not in route,
                        items.get('Progressive Starting Money',0),
                        sum(items.values()), sum(route['hold']['items'].values()), route['win']['stage']['frame'])
            chosen = min(routes, key=preference)
            hold = Counter(chosen['hold']['items'])
            win = Counter(chosen['win']['items'])
            # A different minimization can exchange a permission for a discount.
            # Print the full Win inventory if it isn't an extension of Hold.
            win_text = (format_list(win-hold) or 'Same permissions') if hold <= win else 'Full expedition inventory — '+format_list(win)
            def units(force):
                cleaned = Counter()
                for name, count in force.items():
                    cleaned[re.sub(r' \([^()]*\)$','',name)] += count
                return format_list(cleaned)
            label = GENERAL_NAMES[row['general']]
            if chosen['basis']=='current reviewed playtest':
                label += ' (reviewed)'
            assessment = chosen.get('tactics', {})
            expedition = units(chosen['attack'])
            if assessment.get('win') == 'rejected':
                expedition += ' **(rejected for this assault)**'
            block.append(f"| {label} | {format_list(hold)} | {win_text} | {units(chosen['home'])} | {expedition} |")
        if opponent=='boss':
            for row in rows:
                reviews = [route.get('tactics', {}) for route in row['routes']]
                if row['general'] == 'tank' and any('holdReason' in review for review in reviews):
                    review = next(review for review in reviews if 'holdReason' in review)
                    block.extend(['', '**Tank Hold remains open.** ' + review['holdReason'] +
                                  ' A barracks can also draw four Rangers at interest tick 5 and a placed bunker '
                                  'or Gattling Cannon can draw two Paladins at tick 8. Actual construction '
                                  'determines which branches can fire. Arrival at the dock also takes travel time.', ''])
                    for route in row['routes']:
                        if route['basis'] not in ('conventional Boss assault', 'conventional Boss assault with two collectors'):
                            continue
                        budget = route['win'].get('openingBudget')
                        if not budget:
                            continue
                        buggies = next(w for w in budget['dispatches'] if w['team'] == '2 Rocket Buggies')
                        state = buggies.get('paidState')
                        if not state:
                            continue
                        tanks = state['assetsByRole'].get('home', {}).get('Tank_ChinaTankBattleMaster', 0)
                        first = next((p for p in budget['firstPurchases'] if p['template'] == 'Tank_ChinaTankBattleMaster'), None)
                        if first:
                            trucks = 'Two trucks' if 'two collectors' in route['basis'] else 'One truck'
                            block.append(f"- {trucks}. First Battlemaster at {clock(first['readyFrame'])}. "
                                         f"At nominal Buggy dispatch ({clock(state['frame'])}), {tanks} home Battlemasters "
                                         f"and ${state['bank']:,} remain under the successful-trip assumption.")
                reasons = dict.fromkeys(review['winReason'] for review in reviews if 'winReason' in review)
                if reasons:
                    block.extend(['', f"**{GENERAL_NAMES[row['general']]} assault.** " + ' '.join(reasons)])
            dock_only = [row for row in rows if any(r['basis']=='GLA dock defense before markets'
                         and r['hold']['status']=='resource-tested' and r['win']['status']!='resource-tested'
                         for r in row['routes'])]
            market_routes=[(row,r) for row in rows for r in row['routes']
                           if 'paidMarkets' in r and r['win'].get('incomeTransitions')]
            if market_routes:
                block.extend(['','**GLA dock to Black Markets.** Each general pays for an ordinary loss before building a Palace. The first market takes over after it pays while the dock can still finance another replacement. A second market can then help pay for the same assault army. The time shown ends at assembly. Defending the markets through Boss strikes and reaching the objectives remain open.','',
                              '| Player | Black Markets | Markets take over | Dock funds still collectible | Assault ready |',
                              '| --- | --- | --- | --- | --- |'])
                for row,route in sorted(market_routes,key=lambda pair:(list(GENERAL_NAMES).index(pair[0]['general']),
                                                      pair[1]['paidMarkets'])):
                    transition,=route['win']['incomeTransitions']
                    block.append(f"| {GENERAL_NAMES[row['general']]} | {route['paidMarkets']} | {clock(transition['frame'])} | ${transition['priorUncollected']:,} | {clock(route['win']['stage']['frame'])} |")
            elif dock_only:
                players = ', '.join(GENERAL_NAMES[row['general']] for row in dock_only)
                block.extend(['', f'**Earlier Hold for {players}.** The dock alone also pays for these GLA home armies and a replacement without Income Buildings or Strategy Buildings. Keeping that dock as the protected source through the Boss assault exhausted it. The complete Win examples above fund their markets earlier.'])
            faster = []
            for row in rows:
                routes = [r['win'] for r in row['routes'] if 'two collectors' in r['basis']
                          and r['win']['status']=='resource-tested']
                if routes:
                    best = min(routes, key=lambda win: (win['items'].get('Progressive Starting Money',0),win['stage']['frame']))
                    secs = best['stage']['frame']//30
                    bonus = {k:v for k,v in best['items'].items() if k=='Progressive Starting Money'}
                    faster.append(f"{GENERAL_NAMES[row['general']]} {secs//60}:{secs%60:02}"
                                  + (' with '+format_list(bonus) if bonus else ''))
            if faster:
                block.extend(['','**Assembly with a second paid collector.** '+', '.join(faster)+
                              '. These times assume successful trips to the same finite dock.'])
        sections.append('\n'.join(block))
    return '\n\n'.join(sections)+'\n'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('content','cases','funding','out'):
        parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--alternatives', '--boss-alternatives', type=Path, action='append', default=[])
    parser.add_argument('--markdown', type=Path)
    parser.add_argument('--economy-policy',type=Path,help='Exact serialized seed-specific RewardPolicy')
    parser.add_argument('--economy-out',type=Path,help='Fresh fixed-plan hypothetical earned-receipt frontier')
    args = parser.parse_args()
    if args.economy_out and (args.economy_out.exists() or args.economy_out.resolve()==args.out.resolve()
                            or args.markdown and args.economy_out.resolve()==args.markdown.resolve()):
        raise ValueError('Choose a fresh, separate economy output')
    load_compiler()
    case_data=read(args.cases)
    alternatives = [row for path in args.alternatives for row in read(path)['cases']]
    from _foundry_offline.permanent_rewards import RewardPolicy, current_world_economy, STANDARD_STARTING_MONEY_CAP
    policy=(RewardPolicy.from_dict(read(args.economy_policy)) if args.economy_policy else
            RewardPolicy.from_dict(case_data['economyPolicy']) if 'economyPolicy' in case_data else
            current_world_economy(RewardPolicy(initial_cash=5000,starting_money_cap=STANDARD_STARTING_MONEY_CAP,supply_economy_enabled=True,supply_economy_version=2)))
    for path in args.alternatives:
        data=read(path)
        if 'economyPolicy' in data and RewardPolicy.from_dict(data['economyPolicy'])!=policy:
            raise ValueError('Selected economy policy differs from prepriced alternative '+str(path)+'; regenerate it with that exact policy')
    report = register(read(args.content), case_data, read(args.funding), alternatives,economy_policy=policy)
    report['inputs'] = [dict(name=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
                        for path in (args.content, args.cases, args.funding, *args.alternatives)]
    if args.markdown and (args.markdown.exists() or args.markdown.resolve()==args.out.resolve()):
        raise ValueError('Choose a fresh, separate Markdown output')
    write_new(args.out, report)
    if args.economy_out:
        write_new(args.economy_out,compare_economy(read(args.content),[*case_data['cases'],*alternatives],policy,
                                                'Progressive Supply Income','Progressive Supply Reserve'))
    if args.markdown:
        args.markdown.parent.mkdir(parents=True, exist_ok=True)
        with args.markdown.open('x', encoding='utf-8') as stream:
            stream.write(display_register(report))
