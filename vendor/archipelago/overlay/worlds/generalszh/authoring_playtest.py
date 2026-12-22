"""Explicit authored full-world playtest. Never a gameplay qualification.

Matthew approved this path on November 1: all real checks and the seven-medal /
Boss goal remain, with an explicit useful subset instead of the strict full pool.
Production's evidence registries, limits and default mode are unchanged.
"""
from collections import Counter
from .native_mission_routes import native_route_can_enter

from .constants import MAP_SLOTS
from .economy_openings import minimum_cash
from .foundry_evidence import digest
from .foundry_source import cluster_local_access, mission_alternative_access, unit_buildable
from .mission_readiness import mission_pool_items as mission_pool_items
from .permanent_rewards import REWARD_ITEMS
from .mission_stages import stage_access

OPTIONAL_ITEMS = ('Vehicle Discount', 'Progressive Production', 'Building Repairs',
                  'Capture Training', 'Flashbangs', 'TOW Missiles', 'Countermeasures',
                  'Progressive Production', 'Building Repairs')
CURRENT_OPTIONAL_ITEMS = tuple(name for name in OPTIONAL_ITEMS if name != 'Building Repairs')
STANDARD_INITIAL_CASH = 5000


def pool_version(bundle):
    version = bundle.get('playtestPoolVersion', 1)
    if type(version) is not int or version not in (1, 2):
        raise ValueError('Unsupported authored playtest pool revision')
    return version
HOLD_TAGS = ('anti_air', 'anti_rifle_infantry', 'anti_rocket_infantry',
             'anti_tank', 'anti_light_vehicle', 'anti_elite')
MEANINGS = {'hold': 'Defend the base while continuing to gather and produce.',
            'win': 'The same general has the tools to finish the mission naturally; actual prior victory is not required.'}


def selected(world):
    return getattr(getattr(getattr(world, 'options', None), 'content_mode', None), 'value', 0) == 2


def validate(world, policy):
    bundle = world.require_foundry_content()
    # Unmarked historical packages were reviewed with the $3,000 player file.
    expected_cash = bundle.get('missionRules', {}).get('reviewedInitialCash', 3000)
    if type(expected_cash) is not int or expected_cash not in (3000, STANDARD_INITIAL_CASH):
        raise ValueError('Unknown authored playtest starting cash')
    if (world.starter_generals != (0, 3, 6) or policy is None or policy.initial_cash != expected_cash
            or policy.unit_unlock_mode != 'grouped' or policy.trap_percent
            or len(bundle['camps']) != 3 or sum(len(camp['units']) for camp in bundle['camps']) != 24
            or any(camp['mapKey'] != 'tank' for camp in bundle['camps'])):
        raise ValueError(f'This labelled authoring playtest uses the reviewed full-world Tank package, grouped Air Force/Tank/Toxin, ${expected_cash} and no traps')
    if getattr(world.options.start_inventory, 'value', {}):
        raise ValueError('Authoring playtest does not precollect its required items or rewards')


def pool(core, optional, policy, count, precollected, *, version=1):
    chosen_optional = OPTIONAL_ITEMS if version == 1 else CURRENT_OPTIONAL_ITEMS
    if type(version) is not int or version not in (1, 2) or count != 31 or len(core) != (22 if version == 1 else 24) or precollected:
        raise ValueError('The explicit playtest pool requires 31 real checks and its complete core, without precollection')
    eligible = Counter(optional)
    for key, (name, _) in REWARD_ITEMS.items():
        eligible[name] += policy.copy_count(key)
    if any(eligible[name] < count for name, count in Counter(chosen_optional).items()):
        raise ValueError('A named playtest reward is disabled or unavailable to the selected native routes')
    chosen = [*core, *chosen_optional]
    omitted = Counter(core) + eligible - Counter(chosen)
    report = {'locationCount': count, 'requiredCount': len(core), 'coreCount': len(core),
        'permanentRewardCount': 6 if version == 1 else 4, 'trapCount': 0, 'itemCount': len(chosen), 'difference': count-len(chosen),
        'counts': dict(sorted(Counter(chosen).items())), 'authoringPlaytest': True,
        'qualification': 'unqualified_until_played', 'explicitOptionalItems': list(chosen_optional),
        'omittedOptionalItems': dict(sorted(omitted.items())), 'originalConfiguredItemCount': len(core)+sum(eligible.values())}
    if version != 1:
        report['playtestPoolVersion'] = version
    return chosen, report


def opening_access(policy, route, state_has, player, *, count=None, native_initial_cash=None):
    from .foundry_source import GENERAL_ROUTES, general_key
    general = next((key for key, pair in GENERAL_ROUTES.items()
        if pair[0] == route.faction and general_key(pair[1]) == general_key(route.general)), None)
    # Boolean ownership is not a progressive copy count. Callers with an actual
    # CollectionState supply count; legacy callers receive no invented bonus.
    if policy is None or not general:
        return False
    base = native_initial_cash if policy.initial_cash == -1 else policy.initial_cash
    copies = count(REWARD_ITEMS['starting_money'][0], player) if count else 0
    return bool(type(base) is int and base >= 0
                and base + policy.benefit('starting_money', copies) >= minimum_cash(general))


def mission_access(bundle, policy, map_key, stage, route, has, player, *, count=None,
                   reinforcement_policy=None, scope_policy=None):
    if map_key not in MAP_SLOTS or stage not in ('opening', 'hold', 'win') or not native_route_can_enter(map_key, route):
        return False
    if 'missionRules' in bundle:
        from .mission_readiness import readiness
        return readiness(bundle, policy, map_key, stage, route, has, count, player,
                         reinforcement_policy=reinforcement_policy, scope_policy=scope_policy)['status'] == 'supported'
    if scope_policy is not None:
        return False
    if not opening_access(policy, route, has, player, count=count):
        return False
    source = bundle['authoredSource']
    return stage_access(stage, lambda required: mission_alternative_access(
        source, map_key, required, route, has, player))


def played_ranger_raid(bundle, camp, policy, route, has, player):
    """Air Force cleared these eight roots before losing its base on November 9.

    The case's Player.json, review-20261109/REVIEW.md and native save belong
    to medium-placement-tank-check-20261108-a. It witnessed only a camp raid.
    Source and profile bind the authored counter, native unit data and balance.
    The camp fingerprint also covers the authored center, radius, loadouts and root IDs.
    """
    if (camp['clusterId'] != 'tank_red_guard_easy' or (route.faction, route.general) != ('USA', 'Air Force')
            or bundle.get('sourceHash') != '6871bc97ed857368e2d0503f3f4449991f04d1e96e1cf725b835ba6c7cc0c4b0'
            or bundle.get('combatProfileHash') != '825c479c41b5018f582678f7308b5b8fb2dff1b438056e9a4071736b0816e748'
            or route.yaml_mode != 'general_specific' or policy is None or policy.initial_cash < 3000
            or policy.unit_unlock_mode != 'grouped' or policy.trap_percent != 0):
        return False
    rules = bundle['missionRules']
    if (rules.get('nativeDifficulty') != 'normal'
            or rules.get('sourceBindings', {}).get('maps', {}).get('tank') != {
                'mapHash': 'a70ac3b0ed16442b6783784bb4dc0ca4fcd05a194ca208ba4463ca2c174f836c',
                'scriptHash': '9ad09400be4f6e9a6a2ec686b7af20d976d50e17824b39b72a088c7789683213'}
            or digest(camp) != 'e9fdc03a9f3d1bfd29013b47f3cc4da9c3bcc0e52b86857cba30fe11c3e5e26e'):
        return False
    return any(unit['unitId'] == 'unit_AirF_AmericaInfantryRanger' and unit_buildable(has, player, unit, route)
               for unit in bundle['authoredSource']['unitBuildRules'])


def camp_access(bundle, camp, policy, has, player, routes, *, count=None,
                reinforcement_policy=None, scope_policy=None):
    from .mission_readiness import camp_context_changed
    from .reward_access import unit_access
    if camp_context_changed(bundle, camp['mapKey'],
                            camp_count=scope_policy['campsPerMission'] if scope_policy is not None else None):
        return False
    if policy is not None and policy.unit_unlock_mode == 'grouped_per_general' and scope_policy is None:
        return False
    can_field = unit_access(bundle, policy, scope_policy)
    rule = next(row for row in bundle['authoredSource']['clusterAccessRules'] if row['clusterId'] == camp['clusterId'])
    for route in routes:
        if not native_route_can_enter(camp['mapKey'], route): continue
        if 'missionRules' in bundle:
            if not mission_access(bundle, policy, camp['mapKey'], 'opening', route, has, player, count=count,
                                  reinforcement_policy=reinforcement_policy, scope_policy=scope_policy):
                if (scope_policy is not None or reinforcement_policy is not None
                        or not played_ranger_raid(bundle, camp, policy, route, has, player)):
                    continue
        elif not opening_access(policy, route, has, player, count=count): continue
        if not cluster_local_access(has, player, bundle['authoredSource'], rule, route, can_field=can_field): continue
        if camp['requiredMissionGate'] == 'none' or mission_access(bundle, policy, camp['mapKey'], camp['requiredMissionGate'], route, has, player, count=count,
                                                                  reinforcement_policy=reinforcement_policy, scope_policy=scope_policy):
            return True
    return False


def declaration(pool_report):
    access=('Version-'+str(pool_report.get('missionRulesVersion', 1))+' resource-aware same-general mission plans; rules hash '+pool_report['missionRulesHash']
            if 'missionRulesHash' in pool_report else
            'Reviewed schema-3 same-general army alternatives; Hold and Win both required on that general')
    result = {'schemaVersion': 1, 'kind': 'generalsap_authored_full_world_playtest',
        'qualification': 'unqualified_until_played', 'sourceOfTruth': 'authored',
        'missionMeanings': MEANINGS, 'missionAccess': access,
        'uncertainty': 'Reviewed estimates retain unplayed economy, timing, Hold and Win uncertainties; not strict evidence',
        'explicitOptionalItems': list(pool_report.get('explicitOptionalItems', OPTIONAL_ITEMS)),
        'omittedOptionalItems': pool_report['omittedOptionalItems'],
        'worldGoal': 'Seven shuffled General Medals admit Boss; natural Boss victory completes AP.',
        'nativeEvidenceQualified': False}
    if 'playtestPoolVersion' in pool_report:
        result['playtestPoolVersion'] = pool_report['playtestPoolVersion']
    return result
