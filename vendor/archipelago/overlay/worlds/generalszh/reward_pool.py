"""Exact, bounded AP pools. No Supply Cache, synthetic locations or silent truncation."""
from collections import Counter
from dataclasses import replace
from collections.abc import Mapping
from .permanent_rewards import (RewardPolicy, REWARD_ITEMS, TRAP_ITEMS, reward_pool,
    require_runtime, PoolMismatch, RETIRED_REWARD_FAMILIES, PAUSED_REWARD_FAMILIES, current_world_economy)
from .production import GENERAL_KEYS, validate_starter_generals
from .foundry_source import GENERAL_ROUTES, general_key
from .item_groups import ITEM_BINDINGS
from .foundry_readiness import requirement_atoms
from .mission_readiness import mission_pool_items
from .constants import VICTORY_MEDAL_ITEM_NAMES
from .reward_openings import progression_families


def selected_policy(world):
    value = getattr(getattr(getattr(world, 'options', None), 'reward_mode', None), 'value', 0)
    if type(value) is not int or value not in (0, 1):
        raise ValueError('Unknown reward mode')
    if not value:
        if getattr(world, '_reward_configuration_locked', False) and world._locked_reward_policy is not None:
            raise ValueError('Reward mode changed after generation started')
        return None
    if not world.uses_foundry:
        raise ValueError('Permanent rewards require Foundry content, not the development fixture')
    from .reward_options import policy_from_options
    full_world = not getattr(world, 'uses_authoring_playtest', False)
    policy = policy_from_options(world.options, full_world=full_world)
    if full_world:
        policy = current_world_economy(policy)
    require_runtime(policy)
    if getattr(world, '_reward_configuration_locked', False) and world._locked_reward_policy != policy:
        raise ValueError('Reward settings changed after generation started')
    return policy


def plan_pool(bundle, policy, starters, promotion_mode='earned', precollected=None, *, authoring_playtest=False,scope_policy=None,reinforcement_policy=None,entry_policy=None):
    from .foundry_content import validate_bundle
    from .free_upgrades import selected_items as upgrades
    from .promotions import referenced_promotion_items
    from .optional_promotions import selected_items as optional_promotions
    from .individual_units import selected_items as individual_items
    require_runtime(policy)
    if not authoring_playtest:
        policy = current_world_economy(policy)
    pool_policy = replace(policy, **{key+'_enabled':False for key in RETIRED_REWARD_FAMILIES})
    validate_bundle(bundle)
    if bundle['validation']['errors']:
        raise ValueError('Blocked Foundry content cannot create an AP item pool')
    selected = validate_starter_generals(starters)
    if policy.unit_unlock_mode=='grouped_per_general' and not scope_policy:
        raise ValueError('General-specific categories require an explicit roster scope')
    if scope_policy:
        from .roster_scope import validate,validate_active_camps
        validate(scope_policy,selected)
        validate_active_camps(bundle,scope_policy)
        if policy.unit_unlock_mode!=scope_policy['units']:raise ValueError('Unit scope disagrees with reward policy')
        if authoring_playtest:raise ValueError('Legacy playtest cannot use new scopes')
    elif len(selected) != 3 or len({n//3 for n in selected}) != 3:
        raise ValueError('One selected general per faction is required')
    if promotion_mode not in ('earned', 'shuffled', 'shuffled_optional'):
        raise ValueError('Unsupported promotion mode')
    groups = {'Upgrade_Radar','Shared_WarFactoriesArmsDealers','Shared_StrategyBuildings','Shared_BaseDefenses'}
    if 'missionRules' in bundle:
        from .mission_readiness import referenced_items
        selected_plans=[p for p in bundle['missionRules']['plans'] if p['general'] in {GENERAL_KEYS[n] for n in selected}]
        required_buildings=referenced_items({**bundle['missionRules'],'plans':selected_plans})
        groups.update(key for key in ('Shared_AltMoneyBuildings','Shared_Superweapons')
                      if ITEM_BINDINGS[key][0] in required_buildings)
    if authoring_playtest:
        from .authoring_playtest import pool_version
        if pool_version(bundle) == 2:
            groups.update(('Shared_AltMoneyBuildings','Shared_Superweapons'))
    if policy.unit_unlock_mode == 'grouped':
        groups.update(('Shared_RocketInfantry','Shared_Tanks','Shared_MachineGunVehicles','Shared_Artillery'))
    for unit in bundle['authoredSource']['unitBuildRules']:
        facts = unit.get('sourceBuildFacts', {})
        if facts.get('status') != 'verified':
            continue
        starting = set(facts['startingItemIds'])
        own = set(unit.get('sourceUnlockGroupIds', [])) if policy.unit_unlock_mode != 'grouped' or facts['alwaysUnlocked'] else set()
        for path in facts['paths']:
            if not any(unit['faction'] == GENERAL_ROUTES[GENERAL_KEYS[n]][0]
                and general_key(path['general']) == general_key(GENERAL_ROUTES[GENERAL_KEYS[n]][1]) for n in selected):
                continue
            needed = set(unit['allRequiredItemIds']) | {name for kind,name in requirement_atoms(path['requirements']) if kind=='item'}
            for key in needed-starting-own:
                if key not in ITEM_BINDINGS:
                    raise ValueError('Required item has no delivery binding: '+key)
                groups.add(key)
    core = list(VICTORY_MEDAL_ITEM_NAMES.values()) + [ITEM_BINDINGS[k][0] for k in sorted(groups)]
    if entry_policy is not None:
        from .mission_entries import validate as validate_entries, pool_items
        validate_entries(entry_policy, selected)
        if authoring_playtest:
            raise ValueError('Historical playtest pools cannot add mission entry items')
        core += pool_items(entry_policy)
    if policy.unit_unlock_mode != 'grouped':
        core += [row[4] for row in individual_items(selected, policy.unit_unlock_mode)]
    if promotion_mode == 'shuffled':
        core += referenced_promotion_items(bundle, selected)
    if scope_policy:
        from .roster_scope import upgrade_items
        optional=[r['name'] for r in upgrade_items(selected,scope_policy['upgrades']) for _ in range(r['copies'])]
    else:
        optional = upgrades(selected, bundle['authoredSource'])
    if promotion_mode == 'shuffled_optional':
        optional += optional_promotions(selected)
    if reinforcement_policy is not None:
        from .reinforcements import validate as validate_reinforcements, items as reinforcement_items
        validate_reinforcements(reinforcement_policy,selected)
        if authoring_playtest:raise ValueError('Historical playtest pools cannot add reinforcements')
        optional += reinforcement_items(reinforcement_policy)
    if precollected is not None and not isinstance(precollected, Mapping):
        raise ValueError('Starting inventory must map names to counts')
    before = Counter()
    maximum = Counter(core+optional)
    maximum.update({name:pool_policy.copy_count(key) for key,(name,_) in REWARD_ITEMS.items()})
    for name,count in (precollected or {}).items():
        if not isinstance(name,str) or not name or type(count) is not int or count < 0:
            raise ValueError('Invalid starting inventory count')
        if count and (name not in maximum or count > maximum[name]):
            raise ValueError('Starting inventory exceeds the selected useful pool: '+str(name))
        if count:
            before[name]=count
    required_mission = set()
    if 'missionRules' in bundle and not authoring_playtest:
        required_mission = mission_pool_items(bundle['missionRules'], selected, maximum,
                                              scope_policy=scope_policy)
    count = 7 + sum(len(c['units']) for c in bundle['camps'])
    if authoring_playtest:
        from .authoring_playtest import OPTIONAL_ITEMS, CURRENT_OPTIONAL_ITEMS, pool_version
        version=pool_version(bundle)
        chosen_optional=OPTIONAL_ITEMS if version == 1 else CURRENT_OPTIONAL_ITEMS
        retired={REWARD_ITEMS[key][0] for key in RETIRED_REWARD_FAMILIES}
        kept=[*core, *(n for n in chosen_optional if n not in retired)]
        if any(n in retired for n in chosen_optional):
            report={'locationCount':count,'itemCount':len(kept),'coreCount':len(core),
                'requiredCount':len(core),'difference':count-len(kept),
                'counts':dict(sorted(Counter(kept).items())),
                'retiredItems':sorted(retired),'authoringPlaytest':True}
            raise PoolMismatch('Historical 31-check preset contains retired Building Repairs; '
                'choose a new meaningful pool before generating, without rewriting old seeds', report)
        from .authoring_playtest import pool as review_pool
        pool, report = review_pool(core, optional, pool_policy, count, before, version=version)
        if 'missionRules' in bundle:
            required_mission = mission_pool_items(bundle['missionRules'], selected, pool)
    else:
        pool, report = reward_pool(pool_policy, count, core, optional, before)
    classes = {name:'progression' for name in core}
    classes.update({name:'useful' for name in optional})
    families = progression_families(bundle, policy, selected)
    classes.update({name:('progression' if key in families else 'useful') for key,(name,_) in REWARD_ITEMS.items()})
    classes.update({name:'progression' for name in required_mission})
    classes.update({name:'trap' for name,_ in TRAP_ITEMS.values()})
    if scope_policy and not authoring_playtest and 'missionRules' in bundle:
        from .mission_readiness import progression_supply_research
        logical_research = progression_supply_research(bundle['missionRules'], policy, scope_policy, selected)
        classes.update({name:'progression' for name in logical_research & set(optional)})
    report.update(schemaVersion=1, kind='generalsap_permanent_pool', bundleHash=bundle['bundleHash'],
        sourceHash=bundle['sourceHash'], starterGenerals=list(selected), unitUnlockMode=policy.unit_unlock_mode,
        promotionMode=promotion_mode, precollected=dict(sorted(before.items())),
        classifications={name:classes[name] for name in sorted(set(pool)|set(before))},
        rewardPolicy=policy.to_dict(), generationQualified=False)
    report['retiredRewardFamilies']=sorted(RETIRED_REWARD_FAMILIES)
    if not authoring_playtest:
        report['pausedRewardFamilies']=list(PAUSED_REWARD_FAMILIES)
    if scope_policy:report['rosterScopePolicy']=dict(scope_policy)
    if reinforcement_policy:report['reinforcementPolicy']=dict(reinforcement_policy)
    if entry_policy:report['missionEntryPolicy']=dict(entry_policy)
    if 'missionRules' in bundle:
        report['missionRulesHash']=bundle['missionRules']['rulesHash']
        report['missionRulesVersion']=bundle['missionRules']['schemaVersion']
    return pool, report
