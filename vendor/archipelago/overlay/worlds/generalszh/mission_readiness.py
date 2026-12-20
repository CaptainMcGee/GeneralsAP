"""Finite mission plans: real permissions, one wallet and occupied queues.

This calculator does not simulate combat. Pressure/loss and collection assumptions
are separately identified estimates; an engine witness must test them later.
"""
import hashlib
import heapq
import json
import re
from collections import Counter

from .foundry_source import GENERAL_ROUTES, general_key, unit_rules_by_id
from .native_mission_routes import native_route_can_enter
from .permanent_rewards import REWARD_ITEMS, require_runtime
from .reward_access import unit_access
from .constants import MAP_SLOTS

KIND = 'generalsap_mission_readiness'
VERSION = 1
SUPPORTED_VERSIONS = (VERSION, 2, 3, 4)
STAGES = ('opening', 'hold', 'win')
RECURRING_BUILDING_INCOME = ('native_auto_deposit', 'native_supply_drop')
RECURRING_INCOME = (*RECURRING_BUILDING_INCOME, 'native_hacker')


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                    allow_nan=False).encode()).hexdigest()


def camp_context_hash(bundle, map_key, *, camps=None):
    """Bind effective camp placement/threats, excluding labels and array order."""
    context = []
    for camp in bundle['camps'] if camps is None else camps:
        if camp['mapKey'] != map_key:
            continue
        threats = [dict(template=root['defenderTemplate'], upgrades=sorted(root.get('upgrades', [])),
                        weaponSetFlags=sorted(root.get('weaponSetFlags', []))) for root in camp['units']]
        context.append(dict(id=camp['clusterId'], center=camp['center'], defendRadius=camp['defendRadius'],
            maxChaseRadius=camp['maxChaseRadius'], tier=camp['tier'], tierScaling=camp['tierScaling'],
            requiredMissionGate=camp['requiredMissionGate'], requiredWeaknesses=sorted(camp['requiredWeaknesses']),
            threats=sorted(threats, key=digest)))
    return digest(dict(mapKey=map_key, combatProfileHash=bundle['combatProfileHash'],
                       camps=sorted(context, key=lambda camp: camp['id'])))


def camp_context_binding(bundle):
    return dict(schemaVersion=1, maps={key: camp_context_hash(bundle, key) for key in MAP_SLOTS})


def validate_camp_context_binding(binding):
    from .roster_scope import CAMP_COUNTS

    def valid_maps(maps):
        return (isinstance(maps, dict) and set(maps) == set(MAP_SLOTS)
                and all(isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value)
                        for value in maps.values()))

    if isinstance(binding, dict) and type(binding.get('schemaVersion')) is int:
        version = binding['schemaVersion']
        if version == 1 and set(binding) == {'schemaVersion', 'maps'} and valid_maps(binding['maps']):
            return binding
        if version == 2 and set(binding) == {'schemaVersion', 'maps', 'counts'}:
            maps, counts = binding['maps'], binding['counts']
            if ((maps is None or valid_maps(maps)) and isinstance(counts, dict) and counts
                    and set(counts) <= {str(count) for count in CAMP_COUNTS}
                    and all(valid_maps(row) for row in counts.values())):
                return binding
    raise ValueError('Malformed per-map camp context binding')


def camp_context_review_issue(bundle, map_key, *, camp_count=None, camps=None):
    rules = bundle.get('missionRules', {})
    binding = validate_camp_context_binding(rules['campContextBinding']) if 'campContextBinding' in rules else None
    if camp_count is None:
        maps = binding['maps'] if binding else None
    else:
        maps = binding.get('counts', {}).get(str(camp_count)) if binding else None
        if maps is None:
            return f'Missing reviewed camp layout for {camp_count} camps per mission'
    if maps is not None and maps[map_key] != camp_context_hash(bundle, map_key, camps=camps):
        return 'Compiled camp placement or effective threats changed on this map; mission estimates require review'
    return None


def camp_context_changed(bundle, map_key, *, camp_count=None):
    return camp_context_review_issue(bundle, map_key, camp_count=camp_count) is not None


def integer(value, name, low=0, high=10000000):
    if type(value) is not int or not low <= value <= high:
        raise ValueError('Invalid mission ' + name)
    return value


def validate_assessments(plan):
    """Missing stages remain unresolved; supplied evidence must be well formed."""
    assessments = plan.get('assessments', {})
    if not isinstance(assessments, dict) or any(key not in STAGES for key in assessments):
        raise ValueError('Invalid mission assessments')
    for stage, assessment in assessments.items():
        if not isinstance(assessment, dict):
            raise ValueError('Invalid mission assessment: ' + stage)
        for key in ('threats', 'defense', 'recovery', 'assumptions', 'sourceRefs'):
            values = assessment.get(key)
            if (not isinstance(values, list) or not values
                    or any(not isinstance(value, str) or not value.strip() for value in values)):
                raise ValueError('Invalid mission assessment ' + stage + ': ' + key)
        if stage == 'win' and (not isinstance(assessment.get('objectiveMethod'), str)
                               or not assessment['objectiveMethod'].strip()):
            raise ValueError('Invalid mission win objectiveMethod')
        if 'fundedRecoveryActionIds' in assessment:
            ids = assessment['fundedRecoveryActionIds']
            if (not isinstance(ids, list) or not ids
                    or any(not isinstance(value, str) or not value.strip() for value in ids)
                    or len(set(ids)) != len(ids)):
                raise ValueError('Invalid funded recovery action IDs')
    return assessments


def validate_v2_action(action):
    if action.get('kind') == 'checkpoint' and action.get('stage') in ('opening', 'hold'):
        field = 'defense'
    elif action.get('kind') == 'objective':
        field = 'homeDefense'
    else:
        return
    defense = action.get(field)
    if not isinstance(defense, dict):
        raise ValueError('Missing explicit mission ' + field)
    if not defense and (field == 'defense'
            or not isinstance(action.get('homeThreatResolution'), str)
            or not action['homeThreatResolution'].strip()):
        raise ValueError('Missing mission defense or home threat resolution')
    for label, count in defense.items():
        if not isinstance(label, str) or not label.strip():
            raise ValueError('Invalid mission defense template')
        integer(count, 'defense count', 1, 256)


def validate_rules(pack, source_hash):
    if (not isinstance(pack, dict) or pack.get('kind') != KIND
            or type(pack.get('schemaVersion')) is not int or pack['schemaVersion'] not in SUPPORTED_VERSIONS
            or pack.get('sourceHash') != source_hash
            or pack.get('rulesHash') != digest({k:v for k,v in pack.items() if k != 'rulesHash'})
            or pack.get('mechanicsHash') != digest(pack.get('mechanics'))
            or pack.get('nativeDifficulty') != 'normal'):
        raise ValueError('Unsupported or mismatched mission rules')
    mechanics = pack['mechanics']
    if 'campContextBinding' in pack:
        validate_camp_context_binding(pack['campContextBinding'])
    if not isinstance(mechanics, dict) or not isinstance(mechanics.get('templates'), dict):
        raise ValueError('Missing mission mechanics')
    for label, fact in mechanics['templates'].items():
        if not isinstance(label,str) or not label or not isinstance(fact,dict):
            raise ValueError('Malformed template fact')
        for key in ('cost','workFrames'):
            integer(fact.get(key),key)
        if fact.get('category') not in ('building','collector','infantry','vehicle','aircraft'):
            raise ValueError('Unknown purchase category')
        if (not isinstance(fact.get('requires'),list)
                or any(not isinstance(x,str) for x in fact['requires'])
                or not isinstance(fact.get('producer'),str)
                or type(fact.get('power')) is not int
                or not -1000 <= fact['power'] <= 1000
                or not isinstance(fact.get('sourceRef'),str) or not fact['sourceRef']):
            raise ValueError('Incomplete mechanical fact')
        for child, count in fact.get('freeChildren', {}).items():
            if child not in mechanics['templates']:
                raise ValueError('Unknown free child')
            integer(count, 'free child count', 1, 64)
        for choices in fact.get('requiresAny',[]):
            if not isinstance(choices,list) or not choices or any(not isinstance(x,str) for x in choices):
                raise ValueError('Invalid alternative physical prerequisites')
        if 'nativeEconomyPermission' in fact:
            permission=fact['nativeEconomyPermission']
            if (label!='AFG_AmericaVehicleChinook' or fact['category']!='collector' or not isinstance(permission,dict)
                    or set(permission)!={'kind','sourceRef','sourceHash'}
                    or permission['kind']!='supply_chinook_always_unlocked'
                    or not isinstance(permission['sourceRef'],str) or not permission['sourceRef']
                    or not isinstance(permission['sourceHash'],str) or len(permission['sourceHash'])!=64
                    or any(c not in '0123456789abcdef' for c in permission['sourceHash'])):
                raise ValueError('Unproved native economy permission')
    for start in mechanics.get('starts', {}).values():
        if not isinstance(start, dict) or not isinstance(start.get('assets'), dict):
            raise ValueError('Missing starting assets')
        for label, count in start['assets'].items():
            if label not in mechanics['templates']:
                raise ValueError('Unknown starting asset')
            integer(count, 'starting count', 1, 128)
    for source in mechanics.get('incomeSources', {}).values():
        method = source.get('kind', 'supply') if isinstance(source, dict) else None
        recurring = pack['schemaVersion'] >= 4 and method in RECURRING_INCOME
        if (not isinstance(source, dict) or not source.get('sourceRef')
                or not isinstance(source.get('requires'), dict)
                or not source['requires'] and not (recurring and method == 'native_hacker')
                or not isinstance(source.get('collectors'), dict)
                or not source['collectors'] and not (recurring and method == 'native_auto_deposit')):
            raise ValueError('Unidentified collection setup')
        for label,count in {**source['requires'],**source['collectors']}.items():
            if label not in mechanics['templates']: raise ValueError('Unknown income asset')
            integer(count,'income asset count',1,64)
        for key in ('amount', 'stock', 'periodFrames', 'firstDelayFrames'):
            integer(source.get(key), key, 1)
        integer(source.get('ratePercent', 100), 'collection estimate', 1, 100)
        if recurring:
            producer = source.get('producer')
            if not isinstance(producer, str):raise ValueError('Missing native income producer')
            fact = mechanics['templates'].get(producer, {})
            native = fact.get('recurringIncome', {})
            if not isinstance(native, dict):raise ValueError('Malformed native income fact')
            native_amount = integer(native.get('amount'), 'native deposit amount', 1)
            earliest = integer(native.get('firstDelayFrames', 0), 'native first deposit delay')
            if method == 'native_hacker':
                setup = (fact.get('category') == 'infantry' and fact.get('unitId')
                         and not source['requires'] and source['collectors'] == {producer: 1})
            else:
                setup = (fact.get('category') == 'building' and source['requires'] == {producer: 1}
                         and (sum(source['collectors'].values()) == 1 and all(
                             mechanics['templates'][label]['category'] in ('infantry', 'vehicle')
                             for label in source['collectors']) if method == 'native_supply_drop'
                              else not source['collectors']))
            if (not setup or native.get('kind') != method
                    or source['amount'] != native_amount
                    or source['periodFrames']<integer(native.get('periodFrames'),'native deposit interval',1)
                    or source['firstDelayFrames'] < max(source['periodFrames'], earliest)
                    or method != 'native_auto_deposit' and source.get('ratePercent', 100) != 100
                    or source.get('mapKey') not in MAP_SLOTS):
                raise ValueError('Unproved recurring native income')
            horizon=integer(source.get('horizonFrames'),'bounded native income horizon',1,30*7200)
            if source['stock']!=source['amount']*(horizon//source['periodFrames']):
                raise ValueError('Recurring income must have a finite declared accounting horizon')
        elif method in RECURRING_INCOME or pack['schemaVersion'] >= 4 and method != 'supply':
            raise ValueError('Unsupported native income method')
    if pack['schemaVersion']>=3:
        stocks=mechanics.get('supplyStocks')
        if not isinstance(stocks,dict) or not stocks:
            raise ValueError('Missing finite mission supply stocks')
        for key,stock in stocks.items():
            if (not isinstance(key,str) or not key or not isinstance(stock,dict)
                    or not isinstance(stock.get('sourceRef'),str) or not stock['sourceRef']
                    or stock.get('mapKey') not in MAP_SLOTS):
                raise ValueError('Unidentified finite mission supply stock')
            integer(stock.get('amount'),'supply stock',1)
        for source in mechanics.get('incomeSources',{}).values():
            if pack['schemaVersion']>=4 and source.get('kind') in RECURRING_INCOME:continue
            key=source.get('stockId')
            if not isinstance(key,str) or key not in stocks:
                raise ValueError('Income needs an identified finite supply stock')
            if source['stock']>stocks[key]['amount']:
                raise ValueError('Income quotas exceed the actual shared supply stock')
    plans=pack.get('plans')
    if not isinstance(plans,list) or len(plans)>300:
        raise ValueError('Unbounded mission plans')
    seen=set()
    for plan in plans:
        if (not isinstance(plan,dict) or not isinstance(plan.get('id'),str)
                or not plan['id'] or plan['id'] in seen or plan.get('general') not in GENERAL_ROUTES
                or plan.get('mapKey') not in MAP_SLOTS
                or type(plan.get('admittedPlaytest')) is not bool
                or plan.get('basis') not in ('reviewed_estimate','source_fact','observed_in_loaded_mod')
                or not isinstance(plan.get('sourceRefs'),list) or not plan['sourceRefs']
                or not isinstance(plan.get('assumptions'),list)
                or not isinstance(plan.get('unresolved'),list)):
            raise ValueError('Invalid mission plan identity or basis')
        seen.add(plan['id'])
        if pack['schemaVersion'] >= 2:
            validate_assessments(plan)
        if pack['schemaVersion']>=3:
            sustain=plan.get('sustain')
            fields={'incomeSources','producers','defense','replacementForce','recoveryFrames'}
            if (not isinstance(sustain,dict) or not fields<=set(sustain)
                    or set(sustain)-fields-{'releaseAfterObjectives'}):
                raise ValueError('Mission needs an explicit Hold/Win sustain contract')
            if 'releaseAfterObjectives' in sustain:
                release=sustain['releaseAfterObjectives']
                if (not isinstance(release,list) or not release
                        or any(not isinstance(x,str) or x not in plan.get('objectives',[]) for x in release)
                        or len(set(release))!=len(release)):
                    raise ValueError('Unidentified home-threat resolution objective')
            if (not isinstance(sustain['incomeSources'],list) or not sustain['incomeSources']
                    or any(not isinstance(x,str) or x not in mechanics.get('incomeSources',{}) for x in sustain['incomeSources'])
                    or len(set(sustain['incomeSources']))!=len(sustain['incomeSources'])):
                raise ValueError('Unknown or missing protected mission income')
            for field in ('producers','defense','replacementForce'):
                if not isinstance(sustain[field],dict) or not sustain[field]:raise ValueError('Missing sustain '+field)
                for label,count in sustain[field].items():
                    if label not in mechanics['templates']:raise ValueError('Unknown sustain template')
                    integer(count,'sustain count',1,128)
            integer(sustain['recoveryFrames'],'recovery work allowance',1,30*600)
        reinforcements=plan.get('startingReinforcements',{})
        if (not isinstance(reinforcements,dict) or reinforcements and pack['schemaVersion']<2):
            raise ValueError('Starting reinforcements require explicit version-2 mission rules')
        if reinforcements:
            from .reinforcements import BY_KEY
            from .production import GENERAL_KEYS
            for key,count in reinforcements.items():
                row=BY_KEY.get(key)
                if row is None or GENERAL_KEYS[row['general']]!=plan['general']:
                    raise ValueError('Unknown or wrong-general mission reinforcement')
                integer(count,'starting reinforcement count',1,row['copies'])
        actions=plan.get('actions')
        if not isinstance(actions,list) or not 1 <= len(actions) <= 300:
            raise ValueError('Invalid action budget')
        ids=set()
        for action in actions:
            if (not isinstance(action,dict) or not isinstance(action.get('id'),str)
                    or not action['id'] or action['id'] in ids
                    or action.get('kind') not in ('buy','income','switch_income','wait','pressure','assign','checkpoint','repair','capture','objective')):
                raise ValueError('Invalid mission action')
            if action['kind']=='switch_income':
                sources=action.get('sources')
                if (pack['schemaVersion']<4 or not isinstance(sources,list) or not sources
                        or any(not isinstance(k,str) or k not in mechanics['incomeSources'] for k in sources)
                        or len(sources)!=len(set(sources))):
                    raise ValueError('Income transition requires distinct named version-4 income sources')
            if action['kind']=='checkpoint' and action.get('stage') not in STAGES:
                raise ValueError('Unknown checkpoint stage')
            if pack['schemaVersion'] >= 2:
                validate_v2_action(action)
            if (not isinstance(action.get('items',[]),list)
                    or any(not isinstance(n,str) or not n for n in action.get('items',[]))):
                raise ValueError('Invalid item requirement')
            if 'atFrame' in action:
                integer(action['atFrame'], 'action frame')
            if 'durationFrames' in action:
                if pack['schemaVersion']<4 or action['kind']!='wait':
                    raise ValueError('Relative waits require version-4 mission rules')
                integer(action['durationFrames'],'relative wait',1,30*2400)
            if (not isinstance(action.get('after', []), list)
                    or any(dep not in ids for dep in action.get('after', []))):
                raise ValueError('Unknown or forward action dependency')
            ids.add(action['id'])
        if pack['schemaVersion']>=3:
            quotas={};used_sources=set()
            for action in actions:
                if action['kind']!='income':continue
                key=action.get('source');source=mechanics['incomeSources'].get(key)
                if source is None or key in used_sources:raise ValueError('Duplicate or unknown mission income')
                used_sources.add(key)
                if pack['schemaVersion']>=4 and source.get('kind') in RECURRING_INCOME:
                    if source['mapKey']!=plan['mapKey']:raise ValueError('Income belongs to another mission')
                    continue
                stock=source['stockId'];quotas[stock]=quotas.get(stock,0)+source['stock']
                if mechanics['supplyStocks'][stock].get('mapKey')!=plan['mapKey']:raise ValueError('Income belongs to another mission')
            if any(total>mechanics['supplyStocks'][key]['amount'] for key,total in quotas.items()):
                raise ValueError('Plan duplicates a finite supply stock across collectors')
        if pack['schemaVersion'] >= 2:
            by_id = {action['id']: action for action in actions}
            for assessment in validate_assessments(plan).values():
                for key in assessment.get('fundedRecoveryActionIds', []):
                    recovery = by_id.get(key, {})
                    if recovery.get('kind') not in ('buy', 'repair'):
                        raise ValueError('Invalid funded recovery action reference: ' + key)
    return pack


def used_effects(pack):
    """Effects logically considered by these plans, not every configured item."""
    result=set()
    facts=pack['mechanics']['templates']
    for plan in pack['plans']:
        if not plan['admittedPlaytest'] or plan['unresolved']: continue
        for label in plan.get('sustain',{}).get('replacementForce',{}):
            result.add('production')
            category=facts[label]['category']
            if category in ('infantry','vehicle','aircraft'):result.add(category+'_discount')
        result.add('starting_money')
        for action in plan['actions']:
            if action['kind']=='buy':
                result.add('production')
                category=facts.get(action.get('template'),{}).get('category')
                if category in ('infantry','vehicle','aircraft'):
                    result.add(category+'_discount')
            elif action['kind'] in ('repair','capture'):
                result.add('repairs' if action['kind']=='repair' else 'capture')
            elif action['kind']=='income':
                source=pack['mechanics']['incomeSources'][action['source']]
                if source['collectors'] and source.get('kind','supply')=='supply':
                    result.add('supply_yield')
        if supply_reserve_quotas(pack, plan, 40):
            result.add('supply_reserve')
    return result


def referenced_items(pack):
    result=set()
    for plan in pack['plans']:
        if not plan['admittedPlaytest'] or plan['unresolved']: continue
        if plan.get('startingReinforcements'):
            from .reinforcements import BY_KEY
            result.update(BY_KEY[key]['name'] for key in plan['startingReinforcements'])
        for label in plan.get('sustain',{}).get('replacementForce',{}):
            result.update(pack['mechanics']['templates'][label].get('items',[]))
        for action in plan['actions']:
            result.update(action.get('items', []))
            if action['kind']=='buy':
                result.update(pack['mechanics']['templates'][action['template']].get('items', []))
            if action['kind']=='income':
                result.update(pack['mechanics']['incomeSources'][action['source']].get('items', []))
    return result


def mission_pool_items(pack, starters, pool, *, scope_policy=None):
    """Find offered same-general plans at each map and authored checkpoint.

    A plan must supply its own opening through the requested stage. Actual
    ownership, affordability and combat access are checked by the location rules.
    """
    from .item_groups import ITEM_BINDINGS
    from .native_mission_routes import native_general_can_enter
    from .optional_promotions import BY_ITEM as useful_only_powers
    from .production import GENERAL_KEYS
    from .reinforcements import BY_KEY
    from .roster_scope import item_name

    selected = {GENERAL_KEYS[index] for index in starters}
    offered = Counter(pool)
    required = set()
    supported = set()
    failures = {}
    for plan in pack['plans']:
        map_key, general = plan['mapKey'], plan['general']
        if (not plan['admittedPlaytest'] or plan['unresolved'] or general not in selected
                or not native_general_can_enter(map_key, general)):
            continue
        general_index = GENERAL_KEYS.index(general)
        reinforcements = {BY_KEY[key]['name']: count
                          for key, count in plan.get('startingReinforcements', {}).items()}
        ordered_checkpoints = {}
        for index, action in enumerate(plan['actions']):
            if action['kind'] != 'checkpoint' or action['stage'] in ordered_checkpoints:
                continue
            stage = action['stage']
            stages = STAGES[:STAGES.index(stage) + 1]
            ordered_checkpoints[stage] = all(ordered_checkpoints.get(s) for s in stages[:-1])
            if pack['schemaVersion'] >= 2 and any(s not in plan.get('assessments', {}) for s in stages):
                continue
            prefix = dict(plan, actions=plan['actions'][:index + 1])
            if stage == 'opening':
                prefix.pop('sustain', None)
            names = {}
            for name in referenced_items(dict(pack, plans=[prefix])):
                scoped = item_name(name, scope_policy, general_index) if scope_policy else name
                names[name] = ITEM_BINDINGS.get(scoped, (scoped,))[0]
            missing = {scoped or name for name, scoped in names.items() if scoped not in reinforcements
                       and (scoped is None or scoped in useful_only_powers or not offered[scoped])}
            short = {name: (count, offered[name]) for name, count in reinforcements.items()
                     if offered[name] < count}
            reasons = []
            if not ordered_checkpoints[stage]:
                reasons.append('lacks an earlier checkpoint')
            if missing:
                reasons.append('needs ' + ', '.join(sorted(missing)))
                if useful_only_powers.keys() & set(missing):
                    reasons.append('Useful-only promotions cannot satisfy required mission plans')
            if short:
                copies = ', '.join(f'{name} ({needed} needed, {have} offered)'
                                   for name, (needed, have) in sorted(short.items()))
                reason = ('starting reinforcements absent from this seed' if not any(offered[name] for name in reinforcements)
                          else 'insufficient starting reinforcement copies')
                reasons.append(f'{reason}: {copies}')
            key = (map_key, stage)
            if reasons:
                failures.setdefault(key, []).append(plan['id'] + ' ' + ', '.join(reasons))
            else:
                required.update(names.values())
                supported.add(key)
    blocked = {}
    for key, reasons in failures.items():
        if key not in supported:
            blocked.setdefault((key[0], tuple(sorted(reasons))), []).append(key[1])
    if blocked:
        reasons = [f"{mission} {'/'.join(sorted(stages, key=STAGES.index))} ({' or '.join(choices)})"
                   for (mission, choices), stages in sorted(blocked.items())]
        raise ValueError('No offered mission alternative for ' + '; '.join(reasons))
    return required


class PlanFailure(Exception):
    def __init__(self, reason, unresolved=False):
        self.reason, self.unresolved=reason,unresolved


# Exact donor-map home docks, not arbitrary supplies reached on the same map.
HOME_SUPPLY_REFS = dict(air_force='GC_AirGeneral:SupplyDock 34',
    boss='GC_ChinaBoss:SupplyDock 3', laser='GC_LaserGeneral:SupplyDock 252',
    nuke='GC_NukeGeneral:SupplyDock 20', stealth='GC_Stealth:SupplyDock 18',
    superweapon='GC_SuperWeaponsGeneral:SupplyDock 247',
    tank='GC_TankGeneral:SupplyDock 306', toxin='GC_ChemGeneral:SupplyDock 241')


def supply_reserve_quotas(pack, plan, boxes):
    """Partition one physical reserve among the plan's existing cargo quotas."""
    if not boxes or pack['schemaVersion'] < 3:
        return {}
    stocks = pack['mechanics'].get('supplyStocks', {})
    expected = HOME_SUPPLY_REFS.get(plan['mapKey'])
    refs = {expected}
    if plan['mapKey'] == 'tank':
        refs.add('GC_TankGeneral:SupplyDock_Player; 400 boxes at 75 credits')
    candidates = [key for key, stock in stocks.items()
                  if stock.get('mapKey') == plan['mapKey'] and stock.get('sourceRef') in refs]
    # Ambiguous identities fail closed; never grant multiple home reserves.
    if len(candidates) != 1:
        return {}
    home = candidates[0]
    sources = pack['mechanics']['incomeSources']
    keys = sorted({a['source'] for a in plan['actions'] if a['kind'] == 'income'
                   and sources[a['source']].get('stockId') == home
                   and sources[a['source']].get('kind', 'supply') == 'supply'})
    total = sum(sources[key]['stock'] for key in keys)
    if not total:
        return {}
    shares = {key: boxes * sources[key]['stock'] // total for key in keys}
    order = sorted(keys, key=lambda key: (-(boxes * sources[key]['stock'] % total), key))
    for key in order[:boxes - sum(shares.values())]:
        shares[key] += 1
    return {key: count * 75 for key, count in shares.items()}


def native_supply_bonus(facts, source, general, owned):
    """Native per-load bonus from the exact collector module and eligible receipt.

    `owned` is the active scope's adapter (readiness supplies it); a plain direct
    evaluator call recognizes shared receipts only. Aggregate crews are unresolved
    here because their amount does not identify how many native unloads occurred.
    """
    if source.get('kind', 'supply') != 'supply' or sum(source['collectors'].values()) != 1:
        return 0
    from .roster_scope import owned_upgrade
    result = 0
    for label in source['collectors']:
        fact = facts[label]
        for module in fact.get('sourceModules', []):
            native = {'ChinookAIUpdate': 'Upgrade_AmericaSupplyLines',
                      'SupplyAIUpdate': 'Upgrade_AmericaSupplyLines',
                      'WorkerAIUpdate': 'Upgrade_GLAWorkerShoes'}.get(module['kind'])
            if not native or not owned_upgrade(lambda name, _: bool(owned(name)), 0, general, native,
                                                count=lambda name, _: owned(name)):
                continue
            values = re.findall(r'^\s*UpgradedSupplyBoost\s*=\s*(\d+)\s*$', module['body'], re.M)
            if len(values) == 1:
                result += integer(int(values[0]), 'native collector bonus', 0, 100000)
    return result


def progression_supply_research(pack, policy, scope_policy, selected):
    """Optional, offered research whose income can advance an admitted plan.

    This is classification, never a mandatory entitlement for every alternative.
    Archived/unscoped pools must not acquire the new research receipts.
    """
    if not getattr(policy, 'supply_economy_enabled', False) or not scope_policy:
        return set()
    from .roster_scope import upgrade_items, item_name
    from .production import GENERAL_KEYS
    offered = upgrade_items(selected, scope_policy['upgrades'])
    facts = pack['mechanics']['templates']
    sources = pack['mechanics'].get('incomeSources', {})
    result = set()
    for plan in pack['plans']:
        general = plan['general']
        if (not plan['admittedPlaytest'] or plan['unresolved'] or general not in GENERAL_KEYS
                or GENERAL_KEYS.index(general) not in selected):
            continue
        g = GENERAL_KEYS.index(general)
        for row in offered:
            if row['family'] not in ('Upgrade_AmericaSupplyLines', 'Upgrade_GLAWorkerShoes'):
                continue
            owned = lambda name: int(item_name(name, scope_policy, g) == row['name'])
            if any(action['kind'] == 'income' and native_supply_bonus(
                    facts, sources[action['source']], general, owned) > 0 for action in plan['actions']):
                result.add(row['name'])
    return result


def evaluate_plan(pack, plan, policy, owned, can_field, science_has, *, stage='win', reinforcement_policy=None,
                  observe_frames=()):
    """Replay a bounded plan without altering inventory, data or engine state."""
    require_runtime(policy)
    facts=pack['mechanics']['templates']
    if pack['schemaVersion'] >= 2:
        assessments = validate_assessments(plan)
        if stage not in STAGES:
            return {'status':'unresolved','reason':'Unknown requested stage','planId':plan['id']}
        missing = [name for name in STAGES[:STAGES.index(stage)+1] if name not in assessments]
        if missing:
            return {'status':'unresolved','reason':'Missing mission assessment: '+', '.join(missing),
                    'planId':plan['id'],'gameplayQualified':False}
    if plan['unresolved']:
        return {'status':'unresolved','reason':'; '.join(plan['unresolved']),'planId':plan['id']}
    effects={key:policy.benefit(key,integer(owned(REWARD_ITEMS[key][0]),'owned copies',0,1000000))
             for key in used_effects(pack)}
    if getattr(policy, 'supply_economy_enabled', False):
        for key in ('supply_yield', 'supply_reserve'):
            effects[key] = policy.benefit(key, integer(owned(REWARD_ITEMS[key][0]), 'owned copies', 0, 1000000))
    reserve_quotas = supply_reserve_quotas(pack, plan, effects.get('supply_reserve', 0))
    native_bonuses = {key: native_supply_bonus(facts, source, plan['general'], owned)
                      for key, source in pack['mechanics'].get('incomeSources', {}).items()
                      } if getattr(policy, 'supply_economy_enabled', False) else {}
    yield_carry = 0
    start=pack['mechanics'].get('starts',{}).get(plan['general'])
    if not isinstance(start,dict):
        return {'status':'unresolved','reason':'Missing native starting assets','planId':plan['id']}
    native=start.get('nativeCash',{}).get(plan['mapKey'])
    base=native if policy.initial_cash == -1 else policy.initial_cash
    if type(base) is not int or base<0:
        return {'status':'unresolved','reason':'Missing native mission cash','planId':plan['id']}
    money=base+effects.get('starting_money',0)
    frame=0; paid=0; income=0; serial=0; pressure_count=0
    assets={}; events=[]; lanes={}; ends={}; trace=[]; stages={}; incomes=set(); objectives=set()
    income_producers={}
    paying_sources=set()
    drop_sources={}
    interrupted_drops=set()
    protected_sources=plan.get('sustain',{}).get('incomeSources',[])
    supply_roles={}
    supply_resume_after={}
    paid_actions={}
    power=0; reserved_power=0
    requested_frames = iter(sorted({integer(f, 'observation frame') for f in observe_frames}))
    next_observation = next(requested_frames, None)
    observations = []

    def observe_before(limit):
        # Consume observations only when the replay moves past the frame.
        # Purchases, deliveries and completions on that frame have then settled.
        nonlocal next_observation
        while next_observation is not None and next_observation < limit:
            by_role = {}
            for (label, role), amount in assets.items():
                if amount:
                    by_role.setdefault(role, {})[label] = amount
            observations.append(dict(frame=next_observation, bank=money, spent=paid,
                                     income=income, assetsByRole=by_role))
            next_observation = next(requested_frames, None)

    def observed_result():
        if not observe_frames:
            return {}
        observe_before(frame + 1)
        return {'observations': observations}
    for label,count in start.get('assets',{}).items():
        if label not in facts: return {'status':'unresolved','reason':'Missing starting template '+label,'planId':plan['id']}
        integer(count,'starting quantity',0,128)
        assets[(label,'home')]=count
        power+=facts[label]['power']*count

    # A plan chooses a bounded subset of the opening force. More inventory never
    # forces extra construction, spending, or a different strategy. Combat and
    # Hold/Win assessments remain required independently of these free roots.
    if plan.get('startingReinforcements'):
        from .reinforcements import BY_KEY, validate as validate_reinforcements, limit
        if reinforcement_policy is None:
            return {'status':'unresolved','reason':'Mission requires a bound starting-reinforcement policy','planId':plan['id'],'gameplayQualified':False}
        validate_reinforcements(reinforcement_policy)
        for key,count in plan['startingReinforcements'].items():
            row=BY_KEY.get(key)
            from .production import GENERAL_KEYS
            if row is None or GENERAL_KEYS[row['general']]!=plan['general'] or type(count) is not int or count<1:
                raise ValueError('Invalid mission starting reinforcement')
            if count>limit(reinforcement_policy,key) or integer(owned(row['name']),'reinforcement copies',0,155)<count:
                return {'status':'rejected','reason':'Missing starting reinforcement: '+row['name'],'planId':plan['id'],'gameplayQualified':False}
            label=row['engine']; fact=facts.get(label)
            if not fact or fact.get('unitId')!=row['unitId']:
                return {'status':'unresolved','reason':'Missing exact reinforcement mechanics: '+label,'planId':plan['id'],'gameplayQualified':False}
            if not can_field(row['unitId']) or any(not science_has(s) for s in fact.get('sciences',[])):
                return {'status':'rejected','reason':'Unavailable reinforced unit: '+label,'planId':plan['id'],'gameplayQualified':False}
            if fact.get('freeChildren',{})!=row['children']:
                return {'status':'unresolved','reason':'Reinforcement passenger mechanics mismatch: '+label,'planId':plan['id'],'gameplayQualified':False}
            for child,n in row['children'].items():
                child_fact=facts.get(child)
                if not child_fact or not child_fact.get('unitId') or not can_field(child_fact['unitId']):
                    return {'status':'rejected','reason':'Unavailable reinforcement passenger: '+child,'planId':plan['id'],'gameplayQualified':False}
                assets[(child,'home')]=assets.get((child,'home'),0)+n*count
                power+=child_fact['power']*n*count
            assets[(label,'home')]=assets.get((label,'home'),0)+count
            power+=fact['power']*count

    def quantity(label, role=None):
        return sum(n for (name,r),n in assets.items() if name==label and (role is None or r==role))

    def require_assets(required, role='home'):
        for label,count in required.items():
            integer(count,'required quantity',1,256)
            if quantity(label,role)<count: raise PlanFailure('Missing '+role+' force: '+label)

    def native_collector_allowed(label, fact):
        return bool(plan['general']=='air_force' and label=='AFG_AmericaVehicleChinook'
                    and fact['category']=='collector' and fact.get('nativeEconomyPermission'))

    def event(at,kind,payload):
        nonlocal serial
        serial+=1
        heapq.heappush(events,(at,serial,kind,payload))

    def add_to_role(label, role, count, at):
        previous = assets.get((label, role), 0)
        assets[(label, role)] = previous + count
        if (label, role) in supply_roles:
            key, required, trip_frames = supply_roles[label, role]
            if previous < required <= previous + count:
                supply_resume_after[key] = max(supply_resume_after.get(key, 0), at + trip_frames)

    def update_drop_availability(at):
        for key, source in drop_sources.items():
            producer = source['producer']
            if power - reserved_power < 0 or quantity(producer) < income_producers[producer]:
                interrupted_drops.add(key)
            elif key in interrupted_drops:
                # A new route must wait through delivery and pickup after a
                # blackout or rebuilding; the old schedule never back-pays.
                supply_resume_after[key] = max(supply_resume_after.get(key, 0), at + source['firstDelayFrames'])
                interrupted_drops.remove(key)

    def advance(target):
        nonlocal frame,money,income,power,reserved_power,yield_carry
        if target<frame: raise PlanFailure('Plan missed its pressure/operation deadline')
        while events and events[0][0]<=target:
            at,_,kind,data=heapq.heappop(events)
            if next_observation is not None:
                observe_before(at)
            frame=at
            if kind=='complete':
                label,role=data; add_to_role(label,role,1,at)
                power+=facts[label]['power']
                reserved_power-=max(0,-facts[label]['power'])
                for child,count in facts[label].get('freeChildren',{}).items():
                    if child not in facts: raise PlanFailure('Missing generated-child mechanics',True)
                    assets[(child,'home')]=assets.get((child,'home'),0)+count
                    power+=facts[child]['power']*count
                update_drop_availability(at)
            else:
                key,amount=data; source=pack['mechanics']['incomeSources'][key]
                method = source.get('kind', 'supply') if pack['schemaVersion'] >= 4 else 'supply'
                if method == 'native_supply_drop' and key in interrupted_drops:
                    continue
                require_assets(source['requires'])
                if pack['schemaVersion'] >= 4 and source['collectors']:
                    crew = source['collectors']
                    if (at < supply_resume_after.get(key, 0) or
                            any(assets.get((label, 'income:'+key), 0) < count for label, count in crew.items())):
                        # Miss this stream's slot. Other crews keep collecting and
                        # the bounded schedule never back-pays a missed delivery.
                        continue
                    supply_resume_after.pop(key, None)
                else:
                    require_assets(source['collectors'],'income:'+key)
                if method in RECURRING_BUILDING_INCOME:
                    require_assets({source['producer']:income_producers[source['producer']]})
                elif amount > 0 and source['collectors'] and source.get('kind', 'supply') == 'supply':
                    bonus, yield_carry = divmod(amount * effects.get('supply_yield', 0) + yield_carry, 100)
                    amount += bonus
                    amount += native_bonuses.get(key, 0)
                money+=amount; income+=amount
                paying_sources.add(key)
        if next_observation is not None:
            observe_before(target)
        frame=target

    def spend(cost, buffer):
        nonlocal money,paid
        # Finishing work sooner must not forbid waiting for already-established
        # income. Never cross a declared timed action or borrow future deposits.
        if pack['schemaVersion'] >= 2:
            deadlines=[a['atFrame'] for a in plan['actions'][action_index:]
                       if 'atFrame' in a]
            deadline=min(deadlines) if deadlines else None
            while money-cost<buffer and events:
                at=events[0][0]
                if deadline is not None and at>deadline:
                    break
                advance(at)
        if money-cost<buffer:
            raise PlanFailure('Cash shortfall: need '+str(cost+buffer)+', have '+str(money))
        money-=cost; paid+=cost

    current='start'
    sustain_checks=[]
    win_checkpoint_buffer=max((integer(a.get('buffer',0),'remaining buffer') for a in plan['actions']
                               if a['kind']=='checkpoint' and a['stage']=='win'),default=0)

    def check_sustain(*, wait_for_reserve=True, cash_margin=0, reserve_floor=0):
        contract=plan['sustain']
        release=contract.get('releaseAfterObjectives')
        if release and set(release)<=objectives:
            if cash_margin:
                spend(0,reserve_floor+cash_margin)
            sustain_checks.append(dict(frame=frame,releasedAfterObjectives=list(release)))
            return
        require_assets(contract['defense'])
        require_assets(contract['producers'])
        cost=0
        for label,count in contract['replacementForce'].items():
            fact=facts[label];producer=fact['producer'];capacity=contract['producers'].get(producer,0)
            if not capacity:raise PlanFailure('Replacement producer unavailable: '+producer)
            if fact.get('unitId'):
                if not can_field(fact['unitId']):raise PlanFailure('Replacement unit unavailable: '+label)
            elif not native_collector_allowed(label,fact):
                raise PlanFailure('Replacement unit unavailable: '+label)
            if any(not owned(n) for n in fact.get('items',[])):raise PlanFailure('Replacement building permission missing')
            if any(not science_has(s) for s in fact.get('sciences',[])):raise PlanFailure('Replacement promotion missing')
            for needed in fact['requires']:require_assets({needed:1})
            for choices in fact.get('requiresAny',[]):
                if not any(quantity(n)>0 for n in choices):raise PlanFailure('Replacement technology missing')
            discount=effects.get(fact['category']+'_discount',0)
            cost+=((fact['cost']*(100-discount)+99)//100)*count
            if fact['cost']<=0:raise PlanFailure('Missing native replacement price',True)
            if power-reserved_power+min(0,fact['power'])*count<0:
                raise PlanFailure('Replacement force lacks working power')
        # Faster owned production may reach this checkpoint sooner. It may wait
        # for real deposits, but cannot cross a declared pressure deadline.
        if wait_for_reserve:
            spend(0,max(cost,reserve_floor)+cash_margin)
        elif money < cost:
            raise PlanFailure('Win lacks the currently funded home replacement reserve')
        if power-reserved_power<0:raise PlanFailure('Hold lacks working power')
        remaining=0; remaining_payout=0; future_cargo=0
        for key in protected_sources:
            if key not in incomes:raise PlanFailure('Hold lacks established collection: '+key)
            source=pack['mechanics']['incomeSources'][key]
            require_assets(source['requires']);require_assets(source['collectors'],'income:'+key)
            if key in supply_resume_after:
                raise PlanFailure('Protected collection has not resumed: '+key)
            if pack['schemaVersion']>=4 and source.get('kind') in RECURRING_BUILDING_INCOME:
                require_assets({source['producer']:income_producers[source['producer']]})
            future=sum(data[1] for _,_,kind,data in events if kind=='deposit' and data[0]==key)
            if future<=0:raise PlanFailure('Protected supply is exhausted: '+key)
            remaining+=future
            remaining_payout += sum(1 for _,_,kind,data in events
                                    if kind=='deposit' and data[0]==key and data[1]>0) * native_bonuses.get(key, 0)
            if source['collectors'] and source.get('kind', 'supply') == 'supply':
                future_cargo += future
            else:
                remaining_payout += future
        # Unprotected deliveries may consume today's fractional carry first.
        # Forecast the guaranteed protected payout; actual deposits share carry.
        remaining_payout += future_cargo + future_cargo * effects.get('supply_yield', 0) // 100
        queue={}
        for label,count in contract['replacementForce'].items():
            fact=facts[label];producer=fact['producer'];capacity=contract['producers'][producer]
            work=(fact['workFrames']*100+99+effects.get('production',0))//(100+effects.get('production',0))
            available=queue.setdefault(producer,[max(frame,lanes.get((producer,i),0)) for i in range(capacity)])
            for _ in range(count):
                lane=min(range(capacity),key=lambda i:available[i]);available[lane]+=work
        recovery=max(end-frame for lanes_ready in queue.values() for end in lanes_ready)
        if remaining_payout<cost:raise PlanFailure('Finite supply cannot replenish the replacement reserve')
        if recovery>contract['recoveryFrames']:raise PlanFailure('Owned production cannot replace the reviewed losses in time')
        sustain_checks.append(dict(frame=frame,replacementCost=cost,recoveryFrames=recovery,bank=money,
                                   remainingProtectedSupply=remaining,remainingProtectedPayout=remaining_payout,
                                   defense=dict(contract['defense'])))

    try:
        for action_index,action in enumerate(plan['actions']):
            current=action['id']; kind=action['kind']
            if pack['schemaVersion'] >= 2:
                validate_v2_action(action)
            if any(key not in ends for key in action.get('after',[])):
                raise PlanFailure('Unknown or forward action dependency',True)
            ready=max([frame,*[ends[key] for key in action.get('after',[])]])
            advance(ready)
            if 'atFrame' in action:
                advance(integer(action['atFrame'],'action frame'))
            for name in action.get('items',[]):
                if not owned(name): raise PlanFailure('Missing item: '+name)
            for science in action.get('sciences',[]):
                if not science_has(science): raise PlanFailure('Missing separate promotion: '+science)
            buffer=integer(action.get('buffer',0),'remaining buffer')
            continuing_win = (stage == 'win' and 'hold' in stages
                              and getattr(policy, 'supply_economy_version', 1) >= 2)
            if kind=='buy':
                label=action['template']; fact=facts.get(label)
                if fact is None: raise PlanFailure('Missing mechanics: '+label,True)
                if fact.get('unitId') and not can_field(fact['unitId']):
                    raise PlanFailure('Unavailable native/AP unit: '+label)
                if (pack['schemaVersion']>=3 and fact['category']!='building' and not fact.get('unitId')
                        and not native_collector_allowed(label,fact)):
                    raise PlanFailure('Unproved native/AP purchase permission: '+label,True)
                for name in fact.get('items',[]):
                    if not owned(name): raise PlanFailure('Missing building permission: '+name)
                for science in fact.get('sciences', []):
                    if not science_has(science): raise PlanFailure('Missing separate promotion: '+science)
                for label_needed in fact['requires']:
                    if not quantity(label_needed): raise PlanFailure('Physical prerequisite missing: '+label_needed)
                for choices in fact.get('requiresAny',[]):
                    if not any(quantity(n)>0 for n in choices):raise PlanFailure('Alternative physical prerequisite missing')
                producer=fact['producer']; lane=integer(action.get('lane',0),'producer lane',0,127)
                if quantity(producer,'home')<=lane: raise PlanFailure('Producer/builder missing: '+producer)
                count=integer(action.get('count',1),'purchase count',1,256)
                recovering_power = pack['schemaVersion'] >= 4 and fact['category'] == 'building' and fact['power'] > 0
                if power-reserved_power+min(0,fact['power'])*count<0 and not recovering_power:
                    raise PlanFailure('Insufficient power')
                discount=effects.get(fact['category']+'_discount',0)
                cost=(fact['cost']*(100-discount)+99)//100
                spend(cost*count,buffer)
                paid_actions[current]=cost*count
                reserved_power+=max(0,-fact['power'])*count
                work=(fact['workFrames']*100+99+effects.get('production',0))//(100+effects.get('production',0))
                lane_key=(producer,lane); end=max(frame,lanes.get(lane_key,0))
                for _ in range(count):
                    end+=work; event(end,'complete',(label,action.get('role','home')))
                lanes[lane_key]=end; ends[current]=end
            elif kind=='income':
                key=action['source']; source=pack['mechanics'].get('incomeSources',{}).get(key)
                if source is None: raise PlanFailure('Missing collection mechanics: '+key,True)
                if key in incomes: raise PlanFailure('Finite income source counted twice',True)
                require_assets(source['requires'])
                require_assets(source['collectors'])
                if pack['schemaVersion']>=4 and source.get('kind') in RECURRING_BUILDING_INCOME:
                    producer=source['producer'];needed=income_producers.get(producer,0)+1
                    if any(not owned(n) for n in facts[producer].get('items',[])):
                        raise PlanFailure('Missing native income building permission')
                    require_assets({producer:needed})
                    income_producers[producer]=needed
                for label,count in source['collectors'].items():
                    if any(name==label and until>frame for (name,_),until in lanes.items()):
                        raise PlanFailure('Collector is occupied with construction/production: '+label)
                    assets[(label,'home')]-=count
                    assets[(label,'income:'+key)]=count
                for name in source.get('items',[]):
                    if not owned(name): raise PlanFailure('Missing income permission: '+name)
                amount=integer(source['amount'],'deposit',1)
                stock=integer(source['stock'],'finite stock',1)
                stock += reserve_quotas.get(key, 0)
                period=integer(source['periodFrames'],'collection period',1)
                first=integer(source['firstDelayFrames'],'first deposit delay',1)
                # Conservative rate is a declared estimate, not a game modifier.
                percent=integer(source.get('ratePercent',100),'collection estimate',1,100)
                period=(period*100+percent-1)//percent
                if pack['schemaVersion'] >= 4:
                    for label, count in source['collectors'].items():
                        supply_roles[label, 'income:'+key] = (key, count, max(first, period))
                payments=(stock+amount-1)//amount
                if payments>4096: raise PlanFailure('Income schedule exceeds bounds',True)
                for n in range(payments):
                    event(frame+first+n*period,'deposit',(key,min(amount,stock-n*amount)))
                incomes.add(key); ends[current]=frame
                if pack['schemaVersion'] >= 4 and source.get('kind') == 'native_supply_drop':
                    drop_sources[key] = source
                    update_drop_availability(frame)
            elif kind=='switch_income':
                if 'hold' not in stages or objectives:
                    raise PlanFailure('Income transition must follow Hold and precede the assault objectives')
                # Test both economies at the same funded reserve. Keep the home
                # army, replacement queue, wallet and original event schedules.
                check_sustain()
                new_sources=action['sources']
                if any(key not in paying_sources for key in new_sources):
                    raise PlanFailure('New protected income has not delivered a payment')
                previous=protected_sources
                protected_sources=new_sources
                check_sustain()
                sustain_checks[-1]['incomeTransition']={'from':list(previous),'to':list(new_sources)}
                ends[current]=frame
            elif kind in ('repair','capture'):
                producer=action['actor']; lane=integer(action.get('lane',0),'service lane',0,127)
                if quantity(producer,'home')<=lane: raise PlanFailure('Missing repair/capture actor')
                work=integer(action['workFrames'],'service work')
                if kind=='repair': work=(work*100+99+effects.get('repairs',0))//(100+effects.get('repairs',0))
                else: work=(work*(100-effects.get('capture',0))+99)//100
                service_cost=integer(action.get('cost',0),'service cost')
                spend(service_cost,buffer)
                if kind=='repair': paid_actions[current]=service_cost
                key=(producer,lane); ends[current]=max(frame,lanes.get(key,0))+work
                lanes[key]=ends[current]
            elif kind=='pressure':
                require_assets(action['defense']); pressure_count+=1
                for label,count in action.get('losses',{}).items():
                    role=action.get('lossRole','home')
                    require_assets({label:count},role); assets[(label,role)]-=count
                    power-=facts[label]['power']*count
                update_drop_availability(frame)
                ends[current]=frame
            elif kind=='assign':
                if continuing_win and action['to']=='attack':
                    # The reviewed home force remains intact while real loads
                    # fund departure. Timed actions still bound this legal wait.
                    if pack['schemaVersion']>=3:check_sustain(cash_margin=500,reserve_floor=win_checkpoint_buffer)
                    else:spend(0,max(buffer,win_checkpoint_buffer)+500)
                count=integer(action['count'],'assignment count',1,256)
                label=action['template']; source=action.get('from','home'); dest=action['to']
                require_assets({label:count},source)
                if source != dest:
                    if source == 'home' and (label, dest) in supply_roles:
                        remaining = quantity(label, 'home') - count
                        if any(name == label and lane >= remaining and until > frame
                               for (name, lane), until in lanes.items()):
                            raise PlanFailure('Collector is occupied with construction/production: '+label)
                    assets[(label,source)]-=count
                    add_to_role(label,dest,count,frame)
                ends[current]=frame
            elif kind=='objective':
                if 'hold' not in stages: raise PlanFailure('Objective before productive Hold')
                require_assets(action['force'],'attack')
                require_assets(action.get('homeDefense',{}))
                if pack['schemaVersion']>=3:
                    check_sustain(cash_margin=500 if continuing_win else 0,
                                  reserve_floor=win_checkpoint_buffer if continuing_win else 0)
                elif continuing_win:
                    spend(0,max(buffer,win_checkpoint_buffer)+500)
                if not action.get('method') or not action.get('sourceRef'):
                    raise PlanFailure('Unresolved objective access method',True)
                objectives.add(action['objective']); ends[current]=frame
            elif kind=='checkpoint':
                checkpoint=action['stage']; require_assets(action.get('defense',{}))
                win_margin = checkpoint == 'win' and getattr(policy, 'supply_economy_version', 1) >= 2
                if money<buffer: raise PlanFailure('Recovery reserve exhausted')
                if checkpoint in ('hold','win'):
                    if 'opening' not in stages:
                        raise PlanFailure('Hold/Win lacks a completed opening')
                    if pack['schemaVersion'] == 2 and checkpoint == 'hold':
                        recovery=assessments['hold'].get('fundedRecoveryActionIds', [])
                        if recovery:
                            if any(key not in paid_actions or paid_actions[key] <= 0
                                   or key not in ends or ends[key] > frame for key in recovery):
                                raise PlanFailure('Funded recovery purchase/repair incomplete', True)
                        elif buffer <= 0:
                            raise PlanFailure('Hold lacks funded recovery actions or reserve', True)
                    if pack['schemaVersion']>=3:check_sustain(wait_for_reserve=not win_margin)
                    if pack['schemaVersion'] == 1:
                        if pressure_count<integer(plan.get('pressureEpisodes',2),'pressure episodes',1,10):
                            raise PlanFailure('Productive recovery not covered',True)
                        investment=plan.get('investmentId')
                        purchase=next((a for a in plan['actions'] if a['id']==investment),{})
                        if (investment not in ends or ends[investment]>frame
                                or purchase.get('kind')!='buy' or not purchase.get('purpose')
                                or facts[purchase['template']]['cost']<=0):
                            raise PlanFailure('Next useful investment incomplete')
                if checkpoint=='win' and ('hold' not in stages or set(plan.get('objectives',[]))-objectives or not objectives):
                    raise PlanFailure('Win lacks coherent Hold/objective continuation')
                margin_report = {}
                if win_margin:
                    # Paid purchases already left the wallet. Only the still-
                    # retained home replacement budget is earmarked here, and
                    # an authored cash buffer may cover that same budget.
                    retained = max(buffer, sustain_checks[-1].get('replacementCost', 0) if pack['schemaVersion'] >= 3 else 0)
                    if money < retained + 500:
                        raise PlanFailure('Win safety margin shortfall: need '+str(retained+500)+', have '+str(money))
                    margin_report = dict(homeReplacementBudget=retained, winSafetyMargin=500,
                                         uncommittedCash=money-retained)
                stages[checkpoint]={'frame':frame,'bank':money,'spent':paid,'income':income}
                stages[checkpoint].update(margin_report)
                ends[current]=frame
            else:
                if pack['schemaVersion']>=4 and kind=='wait' and 'durationFrames' in action:
                    advance(frame+integer(action['durationFrames'],'relative wait',1,30*2400))
                ends[current]=frame
            trace.append({'action':current,'frame':frame,'bank':money,'spent':paid,'income':income})
            if kind=='buy':
                trace[-1]['completionFrame'] = ends[current]
            if kind=='checkpoint' and action['stage']==stage:
                return {'status':'supported','planId':plan['id'],'basis':plan['basis'],
                        'stages':stages,'trace':trace,'effects':effects,'gameplayQualified':False,
                          **({'sustainChecks':sustain_checks} if pack['schemaVersion']>=3 else {}), **observed_result()}
        raise PlanFailure('Plan has no requested stage',True)
    except (KeyError,TypeError) as error:
        raise ValueError('Malformed mission action '+current) from error
    except PlanFailure as error:
        return {'status':'unresolved' if error.unresolved else 'rejected','planId':plan['id'],
                'reason':error.reason,'action':current,'trace':trace,'stages':stages,
                'gameplayQualified':False, **observed_result()}


def readiness(bundle, policy, map_key, stage, route, has, count, player, *, reinforcement_policy=None,scope_policy=None):
    pack=validate_rules(bundle['missionRules'],bundle['sourceHash'])
    if stage not in STAGES or not native_route_can_enter(map_key,route):
        return {'status':'rejected','reason':'Illegal mission/stage/general'}
    issue = camp_context_review_issue(bundle, map_key,
        camp_count=scope_policy['campsPerMission'] if scope_policy is not None else None)
    if issue is not None:
        return {'status': 'unresolved', 'mission': map_key, 'gameplayQualified': False,
                'reason': issue}
    general=next((g for g,pair in GENERAL_ROUTES.items() if pair[1] is not None
        and pair[0]==route.faction and general_key(pair[1])==general_key(route.general)),None)
    if count is None:
        return {'status':'unresolved','reason':'Actual inventory counts are required'}
    def owned(name):
        from .item_groups import ITEM_BINDINGS
        if scope_policy:
            from .roster_scope import item_name
            from .production import GENERAL_KEYS
            name=item_name(name,scope_policy,GENERAL_KEYS.index(general))
            if name is None:return 0
        return count(ITEM_BINDINGS.get(name,(name,))[0],player)
    units=unit_rules_by_id(bundle['authoredSource']); field=unit_access(bundle,policy,scope_policy)
    candidates=[]
    for plan in pack['plans']:
        if plan['general']!=general or plan['mapKey']!=map_key or not plan['admittedPlaytest']: continue
        result=evaluate_plan(pack,plan,policy,owned,
            lambda uid:uid in units and field(has,player,units[uid],route),
            route.native_science_has or (lambda _:False),stage=stage,reinforcement_policy=reinforcement_policy)
        candidates.append(result)
        if result['status']=='supported': return {**result,'general':general,'mission':map_key}
    return {'status':'unresolved' if any(r['status']=='unresolved' for r in candidates) or not candidates else 'rejected',
            'general':general,'mission':map_key,'candidates':candidates,
            'reason':'No admitted supported same-general plan'}
