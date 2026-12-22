"""Bind each Normal matchup to the retail map's actual victory conditions."""
from collections import deque


BOSS_MAP = 'e3760b7cff1f4caf33f8254c9d62b93724c33b666e6545e871e3d8cfbcf75e2d'
BOSS_SCRIPT = 'b9f1ce5b2d429b66e4a81015a017cdab4e79cde2bef9f366df1197dc752efa4c'
TANK_BOSS_BRANCHES = (
    (5, '4 Rangers', ('Tank_ChinaBarracks',)),
    (8, '2 Paladins', ('Tank_ChinaBunker', 'Tank_ChinaGattlingCannon')),
    (12, '2 Rocket Buggies', ('Tank_ChinaWarFactory',)),
)


def tank_boss_opening_budget(pack, plan, map_hash, result, replay_at):
    """Compare paid assets to selected Normal dispatches from the end of the intro."""
    if (plan['general'] != 'tank' or plan['mapKey'] != 'boss' or map_hash != BOSS_MAP
            or plan.get('objectiveBinding', {}).get('scriptHash') != BOSS_SCRIPT):
        return None
    starts = pack['mechanics']['starts']['tank']['assets']
    first_ready = {label:0 for label, quantity in starts.items() if quantity}
    purchases = []
    actions = {a['id']:a for a in plan['actions']}
    for step in result.get('trace', []):
        action = actions[step['action']]
        if action['kind'] == 'buy':
            label = action['template']
            if label not in first_ready:
                first_ready[label] = step['completionFrame']
                purchases.append(dict(template=label, orderFrame=step['frame'], readyFrame=step['completionFrame'],
                                      bankAfterOrder=step['bank'], incomeAtOrder=step['income']))

    # The Normal interest counter advances once per 25 game seconds. The
    # object-count predicate excludes unfinished buildings. Tick 17 dispatches
    # Gattlings against a non-GLA player regardless of airfield ownership.
    windows = []
    for tick, team, required in (*TANK_BOSS_BRANCHES, (17, '2 Gattling Tanks', ())):
        earliest = tick * 25 * 30
        ready = min((first_ready[k] for k in required if k in first_ready), default=None)
        due = max(earliest, ready or 0) if not required or ready is not None else None
        windows.append(dict(team=team, timerFrame=earliest, earliestCandidateFrame=due,
                            eligibleFrame=None, requiresAny=list(required)))
    observed = replay_at(sorted({w['earliestCandidateFrame'] for w in windows if w['earliestCandidateFrame'] is not None}))
    samples = {s['frame']:s for s in observed.get('observations', [])}
    for window in windows:
        sample = samples.get(window['earliestCandidateFrame'])
        if sample is None:
            continue
        required = window['requiresAny']
        if not required or any(assets.get(k, 0) for assets in sample['assetsByRole'].values() for k in required):
            window['eligibleFrame'] = sample['frame']
            window['paidState'] = sample
    return dict(firstPurchases=purchases, dispatches=windows,
                basis='Time from player control and ticker setup, successful scheduled trips. '
                      'Dispatch eligibility precedes travel and combat. Enemy damage is unmeasured.')


def matchup_tactics(plan, map_hash):
    """Reviewed tactical limits for a specific retail layout and proposed army."""
    review = dict(hold='unverified', win='unverified')
    binding = plan.get('objectiveBinding', {})
    if (plan['mapKey'] != 'boss'
            or map_hash != BOSS_MAP or binding.get('scriptHash') != BOSS_SCRIPT):
        return review
    objectives = [a['force'] for a in plan['actions'] if a['kind'] == 'objective']
    if plan['general'] == 'air_force' and any(f.get('AirF_AmericaVehicleTomahawk') for f in objectives):
        review['winReason'] = ('The Tomahawk reaches 350 against an isolated Patriot’s primary ground range of 225. '
                               'Linked Patriots have a 450-range assist weapon. A usable firing position, '
                               'missile delivery and protection for the launcher still need evidence.')
    if plan['general'] != 'tank':
        return review

    # These paid orders start from native assets. Read purchases before the home
    # checkpoint. An AP permit or a building bought during the assault cannot
    # activate the corresponding opening branch by itself.
    structures = set()
    for action in plan['actions']:
        if action.get('stage') == 'hold':
            break
        if action['kind'] == 'buy':
            structures.add(action['template'])
    review['homePressure'] = [
        dict(tick=tick, team=team, qualifyingHomePurchase=bool(structures.intersection(buildings)))
        for tick, team, buildings in TANK_BOSS_BRANCHES
    ]
    home = plan.get('sustain', {}).get('defense', {})
    if 'Tank_ChinaWarFactory' in structures and set(home) == {'Tank_ChinaTankBattleMaster', 'Tank_ChinaTankGattling'}:
        review['holdReason'] = ('A completed War Factory makes the two-Buggy area attack eligible at interest tick 12. '
                                'Two player-owned Battlemasters survived the stock 2v2 midpoint fight against '
                                'two computer-owned Rocket Buggies. On the Boss map the order designates '
                                'a base area and building priorities. The first target and damage to the player economy '
                                'remain unobserved. Judge this opening by the damage '
                                'taken, deliveries completed and losses replaced through the next wave.')
    if objectives and all(force == {'Tank_ChinaTankEmperor': 3, 'Tank_ChinaTankGattling': 2}
                          for force in objectives):
        if any(a.get('template') == 'Tank_ChinaNuclearMissileLauncher' and a['kind'] == 'buy' for a in plan['actions']):
            review['winReason'] = ('The nuclear variant buys a launcher. A strike aimed between one War Factory '
                                   'and its three nearest Patriots puts all four building centers within the '
                                   '210-unit blast radius. The two factory centers are 1,124 units apart. '
                                   'Damage, repair, a second approach and the remaining Dozers still matter.')
        elif plan['id'] in ('boss-tank-conventional-resource-candidate',
                           'boss-tank-conventional-two-collectors-resource-candidate'):
            review['win'] = 'rejected'
            review['winReason'] = ('Three Emperors and two Gattlings alone lack a credible breach. The enemy '
                                   'bridge team has five Tank Hunters and a Pathfinder. Three Patriots near '
                                   'one required War Factory have 225 ground range against 175 for the Emperor '
                                   'and 150 for the Gattling Tank.')
    return review


def mission_objective(map_key, general, decoded):
    from _foundry_offline.economy_openings import BY_GENERAL
    from _foundry_offline.native_mission_routes import native_general_can_enter
    if not native_general_can_enter(map_key, general):
        raise ValueError(f'Unavailable native matchup: {general} against {map_key}')
    scripts = [s for s in decoded['scripts'] if s['normal'] and s.get('groupActive') is not False]

    def named(name):
        matches = [s for s in scripts if s['name'].casefold() == name.casefold()]
        if len(matches) != 1:
            raise ValueError(f'{map_key}: ambiguous or missing Normal script {name}')
        return matches[0]

    if map_key == 'boss':
        first, last = named('Boss is defeated'), named('End the mission')
        conditions, = first['conditionsAny']
        targets = []
        for condition in conditions:
            owner, comparison, quantity, unit = condition['parameters']
            if (condition['name'] != 'PLAYER_HAS_OBJECT_COMPARISON' or owner['text'] != 'PlyrBossGeneral'
                    or comparison['integer'] != 2 or quantity['integer'] != 0):
                raise ValueError('Unreviewed Boss victory condition')
            targets.append(unit['text'])
        expected = {'Boss_Airfield', 'Boss_Barracks', 'Boss_WarFactory', 'Boss_CommandCenter', 'Boss_VehicleDozer'}
        if set(targets) != expected or len(targets) != len(expected):
            raise ValueError('Changed Boss production/builders')
        terminal, = last['conditionsAny']
        timer, = terminal
        if (not first['active'] or not last['active'] or timer['name'] != 'TIMER_EXPIRED'
                or not any(a['name'] == 'SET_MILLISECOND_TIMER' and a['parameters'][0]['text'] == timer['parameters'][0]['text']
                           for a in first['actions']) or not any(a['name'] == 'VICTORY' for a in last['actions'])):
            raise ValueError('Boss defeat does not lead to the reviewed victory timer')
        return dict(owners=['PlyrBossGeneral'], zeroObjectCounts=targets, scriptHash=decoded['scriptSha256'],
                    scripts=[first['name'], last['name']])

    faction = BY_GENERAL[general].player_template.removeprefix('Faction')
    suffix = next(s for prefix, s in [('America', 'USA'), ('China', 'China'), ('GLA', 'GLA')] if faction.startswith(prefix))
    first = named('END_Start_' + suffix)
    enabling = [s for s in scripts if s['active']
                and any(a['name'] == 'ENABLE_SCRIPT' and a['parameters'][0]['text'] == first['name'] for a in s['actions'])
                and any(len(branch) == 1 and branch[0]['name'] == 'SKIRMISH_PLAYER_FACTION'
                        and branch[0]['parameters'][0]['text'] in ('ThePlayer', '<Local Player>')
                        and branch[0]['parameters'][1]['text'] == faction
                        for branch in s['conditionsAny'])]
    if len(enabling) != 1:
        raise ValueError(f'{map_key}: no unique victory enabler for {faction}')
    conditions, = first['conditionsAny']
    if not conditions or any(c['name'] != 'PLAYER_ALL_BUILDFACILITIES_DESTROYED' for c in conditions):
        raise ValueError(f'{map_key}: new objective predicate for {faction}')
    owners = [c['parameters'][0]['text'] for c in conditions]
    # GC_ChemGeneral's GLA audio script explicitly enables END_Final_USA.
    # Follow the literal target across active groups; reject ambiguous names.
    by_name = {}
    for script in scripts:
        if script['side'] == first['side']:
            by_name.setdefault(script['name'], []).append(script)
    todo = deque([(first['name'], [enabling[0]['name'], first['name']])])
    seen = set()
    while todo:
        name, path = todo.popleft()
        if name in seen:
            continue
        seen.add(name)
        script, = by_name[name]
        actions = script['actions']
        if any(a['name'] == 'VICTORY' for a in actions):
            return dict(owners=owners, scriptHash=decoded['scriptSha256'], scripts=path)
        for action in actions:
            if action['name'] == 'ENABLE_SCRIPT':
                target = action['parameters'][0]['text']
                if target in by_name:
                    todo.append((target, [*path, target]))
    raise ValueError(f'{map_key}: no Normal path from {first["name"]} to victory')
