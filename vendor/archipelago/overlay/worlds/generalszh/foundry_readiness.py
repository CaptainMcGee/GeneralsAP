"""Read-only seed preflight. Missing content is reported, never filled in."""
from .constants import MAP_SLOTS, MAP_DISPLAY_NAMES
from .foundry_content import ITEM_BINDINGS, camp_access, unit_delivery_issues, unit_matches_counter, validate_bundle
from .foundry_source import GENERAL_ROUTES, Route, general_key
from .production import GENERAL_KEYS, validate_starter_generals


def requirement_atoms(node):
    for key, value in node.items():
        if key in ('all', 'any'):
            for child in value:
                yield from requirement_atoms(child)
        else:
            yield key, value


def seed_readiness(bundle, starters=None, promotion_mode='earned', *, reward_policy=None,scope_policy=None):
    validate_bundle(bundle)
    selected = validate_starter_generals(starters) if starters is not None else tuple(range(9))
    if scope_policy:
        from .roster_scope import validate, validate_active_camps
        validate(scope_policy,selected)
        validate_active_camps(bundle, scope_policy)
    elif starters is not None and (len(selected) != 3 or len({i // 3 for i in selected}) != 3):
        raise ValueError('Readiness requires one selected starting general per faction')
    routes = [(GENERAL_KEYS[i], *GENERAL_ROUTES[GENERAL_KEYS[i]]) for i in selected]
    from .promotions import promotion_item
    from .foundry_missions import mission_access
    if promotion_mode not in ('earned', 'shuffled', 'shuffled_optional'):
        raise ValueError('Unsupported promotion mode')
    source = bundle['authoredSource']
    from .reward_access import unit_access
    from .reward_openings import access as opening_access, money_requirements
    from .permanent_rewards import REWARD_ITEMS, require_runtime
    can_field = unit_access(bundle, reward_policy,scope_policy)
    if reward_policy is not None:
        require_runtime(reward_policy)
    from .individual_units import selected_items
    exact_names = {row[4] for row in selected_items(selected,reward_policy.unit_unlock_mode)} if reward_policy and reward_policy.unit_unlock_mode != 'grouped' else set()
    owns_supported = lambda item, _: item in ITEM_BINDINGS or item in exact_names
    def opening_gate(map_key, route):
        return reward_policy is None or opening_access(bundle, reward_policy, map_key, route, owns_supported,
            lambda name, _: next((reward_policy.copy_count(key) for key,(label,_) in REWARD_ITEMS.items() if name==label),0), 1)
    blockers = [{'kind': 'camp_content', **error} for error in bundle['validation']['errors']]
    opening_gaps = []
    if reward_policy is not None and reward_policy.initial_cash != -1:
        for key in MAP_SLOTS:
            if not any(opening_gate(key,Route(faction,general)) for _,faction,general in routes):
                opening_gaps.append({'kind':'opening_rule','mapKey':key,
                    'message': f'{MAP_DISPLAY_NAMES[key]}: no proved opening supports the selected starting money and generals'})
        blockers.extend(opening_gaps)
    missions = {mission.get('mapKey', mission['id']): mission for mission in source['missions']}
    # Upper-bound only: a real route still needs actual AP ownership at play time.
    # Draft condition labels and camp evidence are not mission qualification.
    mission_gaps = []
    for map_key in MAP_SLOTS:
        for stage in ('hold', 'win'):
            def upper_bound(key, faction, general):
                science = (lambda name: promotion_item(key, name) is not None) if promotion_mode == 'shuffled' else None
                return mission_access(bundle, map_key, stage, Route(faction, general, native_science_has=science),
                                      owns_supported, 1, unit_access=can_field, opening_gate=opening_gate)
            if not any(upper_bound(*route) for route in routes):
                mission_gaps.append({'mapKey': map_key, 'stage': stage,
                    'conditionIds': missions.get(map_key, {}).get(stage + 'ConditionIds', []),
                    'message': f'{MAP_DISPLAY_NAMES[map_key]}: {stage.title()} has no supported, independently proved route'})
    blockers.extend({'kind': 'mission_rule', **gap} for gap in mission_gaps)
    tested = [unit for unit in source['unitBuildRules'] if any(
        unit_matches_counter(unit, counter) for counter in bundle['counters'])]
    delivery, promotions = [], []
    for unit in tested:
        for message in unit_delivery_issues(unit):
            delivery.append({'unitId': unit['unitId'], 'general': unit.get('general'), 'message': message})
        for path in unit['sourceBuildFacts']['paths']:
            if not any(general_key(path['general']) == general_key(general) and unit['faction'] == faction
                       for _, faction, general in routes):
                continue
            for kind, name in requirement_atoms(path['requirements']):
                if kind == 'science':
                    promotions.append({'unitId': unit['unitId'], 'general': path['general'], 'science': name})
    promotions = sorted({(r['unitId'], r['general'], r['science']): r for r in promotions}.values(),
                        key=lambda r: (r['general'], r['science'], r['unitId']))
    coverage = []
    for camp in bundle['camps']:
        available, with_promotions = [], []
        for key, faction, general in routes:
            # An upper-bound diagnostic only. No real CollectionState is modified,
            # no items are precollected, and mission gates are deliberately excluded.
            for granted, matches in ((False, available), (True, with_promotions)):
                science = (lambda _: True) if granted else (
                    (lambda name, g=key: promotion_item(g, name) is not None) if promotion_mode == 'shuffled' else None)
                route = Route(faction, general, native_science_has=science)
                if camp_access(bundle, camp, owns_supported, 1, [route], lambda *args: True,
                               unit_access=can_field, opening_gate=opening_gate):
                    matches.append(key)
        coverage.append({'campId': camp['clusterId'], 'tier': camp['tier'],
                         'generalsWithCounter': available,
                         'generalsIfPromotionsBecomeAvailable': with_promotions})
        if not with_promotions:
            blockers.append({'kind': 'combat_evidence', 'campId': camp['clusterId'],
                             'message': 'No selected general has tested answers to all camp weaknesses and configurations'})
        elif not available:
            blockers.append({'kind': 'promotion_rule', 'campId': camp['clusterId'],
                             'message': 'The only tested routes require a native promotion whose availability is undefined'})
    return {'schemaVersion': 1, 'kind': 'generalsap_seed_readiness', 'bundleHash': bundle['bundleHash'],
            'sourceHash': bundle['sourceHash'], 'combatProfileHash': bundle['combatProfileHash'],
            'starterGenerals': list(selected) if starters is not None else None, 'promotionMode': promotion_mode,
            'campCount': len(bundle['camps']), 'rootCount': sum(len(c['units']) for c in bundle['camps']),
            'counterCount': len(bundle['counters']), 'blockers': blockers,
            'missionRuleGaps': mission_gaps, 'openingRuleGaps': opening_gaps, 'counterAvailability': coverage,
            'startingMoneyRequirements': money_requirements(bundle, reward_policy, selected) if reward_policy else [],
            'nativePromotionReferences': promotions, 'itemDeliveryGaps': delivery,
            'rewardPolicy': reward_policy.to_dict() if reward_policy else None,
            'readyForGeneration': not blockers and starters is not None,
            'mutatedInputs': False}


def readiness_lines(report):
    lines = [f"{report['campCount']} placed camps, {report['rootCount']} checks, {report['counterCount']} tested answers.",
             'Seed generation is blocked.' if not report['readyForGeneration'] else 'Offline seed requirements pass.']
    lines += [f"{r.get('campId', r.get('mapKey', 'Content'))}: {r['message']}" for r in report['blockers']]
    lines += [f"{r['general']} / {r['unitId']}: native build path mentions separate promotion {r['science']}"
              for r in report['nativePromotionReferences']]
    lines += [f"{r['unitId']}: {r['message']}" for r in report['itemDeliveryGaps']]
    return lines
