"""Versioned entry permissions for new full Foundry worlds; absent means legacy."""
from .constants import MAIN_MAP_KEYS, MAP_SLOTS, VICTORY_MEDAL_ITEM_NAMES
from .production import GENERAL_KEYS, validate_starter_generals
from .native_mission_routes import native_general_can_enter
from .foundry_source import GENERAL_ROUTES, general_key


def general_item(general):
    return 'Playable General: ' + general


def entry_item(opponent, general=None):
    return 'Mission Entry: ' + (general + ' vs ' if general else '') + opponent


ITEM_IDS = {general_item(g): 270190000 + i for i, g in enumerate(GENERAL_KEYS)}
ITEM_IDS.update({entry_item(m): 270190100 + MAP_SLOTS[m] for m in MAIN_MAP_KEYS})
ITEM_IDS.update({entry_item(m, g): 270190200 + i * 8 + MAP_SLOTS[m]
                 for i, g in enumerate(GENERAL_KEYS) for m in MAIN_MAP_KEYS
                 if native_general_can_enter(m, g)})


def validate(policy, enabled=None):
    if not isinstance(policy, dict) or type(policy.get('schemaVersion')) is not int:
        raise ValueError('Unsupported mission entry policy')
    version = policy['schemaVersion']
    if version == 1:
        if (set(policy) != {'schemaVersion', 'mode', 'startingGeneral', 'startingOpponent', 'enabledGenerals'}
                or policy['mode'] not in ('shared', 'pair_specific')):
            raise ValueError('Unsupported mission entry policy')
        roster = validate_starter_generals(policy['enabledGenerals'])
        g = policy['startingGeneral']
        if (type(g) is not int or g not in roster or policy['startingOpponent'] not in MAIN_MAP_KEYS
                or not native_general_can_enter(policy['startingOpponent'], GENERAL_KEYS[g])
                or enabled is not None and tuple(enabled) != roster):
            raise ValueError('Mission entry policy requires a compatible starting pair and enabled roster')
        return policy
    if version == 2:
        expected = {
            'schemaVersion', 'mode', 'startingGeneral', 'startingOpponent',
            'startingGenerals', 'startingPairs', 'enabledGenerals',
        }
        if set(policy) != expected or policy['mode'] not in ('shared', 'pair_specific'):
            raise ValueError('Unsupported mission entry policy v2')
        roster = validate_starter_generals(policy['enabledGenerals'])
        pairs = policy['startingPairs']
        if not isinstance(pairs, list) or not pairs:
            raise ValueError('Mission entry policy v2 requires non-empty startingPairs')
        seen_pairs = set()
        for pair in pairs:
            if not isinstance(pair, dict) or set(pair) != {'general', 'opponent'}:
                raise ValueError('Invalid starting pair in mission entry policy v2')
            pg, popp = pair['general'], pair['opponent']
            if (type(pg) is not int or pg not in roster or popp not in MAIN_MAP_KEYS
                    or not native_general_can_enter(popp, GENERAL_KEYS[pg])):
                raise ValueError('Mission entry policy v2 has incompatible starting pair')
            if (pg, popp) in seen_pairs:
                raise ValueError('Duplicate starting pair in mission entry policy v2')
            seen_pairs.add((pg, popp))
        expected_gens = sorted({p['general'] for p in pairs})
        if policy['startingGenerals'] != expected_gens:
            raise ValueError('Mission entry policy v2 startingGenerals mismatch')
        if (policy['startingGeneral'] != pairs[0]['general']
                or policy['startingOpponent'] != pairs[0]['opponent']
                or (enabled is not None and tuple(enabled) != roster)):
            raise ValueError('Mission entry policy v2 startingGeneral/startingOpponent/roster mismatch')
        return policy
    raise ValueError('Unsupported mission entry policy')


def selected(world):
    policy = getattr(world, '_mission_entry_policy', None)
    if policy is not None:
        validate(policy, world.starter_generals)
    return policy


def make_policy(mode, enabled, rng, *, reachable=None, allow_external_start=False, pair_specific_camps=False):
    roster = validate_starter_generals(enabled)
    legal = [(g, m) for g in roster for m in MAIN_MAP_KEYS if native_general_can_enter(m, GENERAL_KEYS[g])]
    eligible = legal if reachable is None else [(g, m) for g, m in legal if reachable(g, m)]
    if not eligible:
        if not allow_external_start:
            raise ValueError('No legal starting pair has a reachable authored first check with the actual starting inventory')
        eligible = legal  # Other AP worlds may deliver the missing progression.
    if not pair_specific_camps:
        g, opponent = rng.choice(eligible)
        return validate(dict(schemaVersion=1, mode=mode, startingGeneral=g,
                             startingOpponent=opponent, enabledGenerals=list(roster)))

    # Sphere-0 pacing for pair_specific_camps:
    # - 1 entry per faction (3 pairings) on all_nine
    # - 2-3 unlocked entries across distinct factions on 3-gen rosters
    chosen = []
    used_opponents = set()
    by_faction = {}
    for pair in eligible:
        by_faction.setdefault(pair[0] // 3, []).append(pair)
    for faction_idx in sorted(by_faction):
        candidates = [p for p in by_faction[faction_idx] if p[1] not in used_opponents]
        if not candidates:
            candidates = by_faction[faction_idx]
        pick = rng.choice(candidates)
        chosen.append(pick)
        used_opponents.add(pick[1])
    if len(chosen) < 2 and len(eligible) >= 2:
        remaining = [p for p in eligible if p not in chosen and p[1] not in used_opponents]
        if not remaining:
            remaining = [p for p in eligible if p not in chosen]
        chosen.append(rng.choice(remaining))
    chosen.sort(key=lambda pair: (pair[0], MAIN_MAP_KEYS.index(pair[1])))
    starting_pairs = [{'general': g, 'opponent': opp} for g, opp in chosen]
    starting_generals = sorted({g for g, _ in chosen})
    return validate(dict(
        schemaVersion=2,
        mode=mode,
        startingGeneral=starting_pairs[0]['general'],
        startingOpponent=starting_pairs[0]['opponent'],
        startingGenerals=starting_generals,
        startingPairs=starting_pairs,
        enabledGenerals=list(roster),
    ))


def start_predicate(world, entry_mode='shared'):
    """Use installed-rule evaluators before committing one seeded initial pair."""
    from BaseClasses import CollectionState, ItemClassification
    from .ap_logic_v2 import ECONOMY_CREDIT_UPGRADE_NAMES, GLA_SNEAK_ATTACK_ITEM, PROGRESSION_UPGRADE_NAMES
    from .foundry_source import Route
    from .items import DEFAULT_ITEM_CLASSIFICATIONS
    from .promotions import can_use_science, promotion_mode
    from .rules import foundry_camp_access, foundry_mission_access
    baseline = CollectionState(world.multiworld)
    configured = getattr(getattr(world.options, 'start_inventory', None), 'value', {})
    sneak_items = set(GLA_SNEAK_ATTACK_ITEM.values())
    for name, count in configured.items():
        if not count:
            continue
        is_prog = (
            bool(DEFAULT_ITEM_CLASSIFICATIONS.get(name, ItemClassification.filler) & ItemClassification.progression)
            or name in ('Progressive Starting Money', 'Progressive Supply Income', 'Progressive Supply Reserve')
            or name in sneak_items
            or name in PROGRESSION_UPGRADE_NAMES
            or any(name.startswith(p + ' (') for p in PROGRESSION_UPGRADE_NAMES)
            or name in ECONOMY_CREDIT_UPGRADE_NAMES
            or any(name.startswith(p + ' (') for p in ECONOMY_CREDIT_UPGRADE_NAMES)
        )
        if is_prog:
            baseline.prog_items[world.player][name] = max(baseline.count(name, world.player), count)
    bundle = world.require_foundry_content()
    mode = promotion_mode(world)

    def reachable(g, opponent):
        state = baseline.copy()
        general = GENERAL_KEYS[g]
        state.prog_items[world.player][general_item(general)] += 1
        state.prog_items[world.player][entry_item(opponent, general if entry_mode == 'pair_specific' else None)] += 1
        route = Route(*GENERAL_ROUTES[general], native_science_has=lambda science:
            can_use_science(state, world.player, general, science, mode))
        return (any(camp['mapKey'] == opponent and foundry_camp_access(world, bundle, camp, state, routes=[route])
                    for camp in bundle['camps'])
                or foundry_mission_access(world, bundle, opponent, state, routes=[route]))
    return reachable


def pool_items(policy):
    validate(policy)
    generals = [GENERAL_KEYS[g] for g in policy['enabledGenerals']]
    entries = ([entry_item(m) for m in MAIN_MAP_KEYS] if policy['mode'] == 'shared' else
               [entry_item(m, g) for g in generals for m in MAIN_MAP_KEYS if native_general_can_enter(m, g)])
    return [*(general_item(g) for g in generals), *entries]


def starting_items(policy):
    validate(policy)
    if policy['schemaVersion'] == 1:
        g = GENERAL_KEYS[policy['startingGeneral']]
        return (general_item(g), entry_item(policy['startingOpponent'], g if policy['mode'] == 'pair_specific' else None))
    items = []
    for g_idx in policy['startingGenerals']:
        items.append(general_item(GENERAL_KEYS[g_idx]))
    for pair in policy['startingPairs']:
        g = GENERAL_KEYS[pair['general']]
        items.append(entry_item(pair['opponent'], g if policy['mode'] == 'pair_specific' else None))
    return tuple(dict.fromkeys(items))


def can_enter(policy, state, player, general, opponent, *, medals_required=7):
    if not native_general_can_enter(opponent, general):
        return False
    if policy is None:
        return True
    validate(policy)
    if GENERAL_KEYS.index(general) not in policy['enabledGenerals'] or not state.has(general_item(general), player):
        return False
    if opponent == 'boss':
        return sum(1 for m in VICTORY_MEDAL_ITEM_NAMES.values() if state.has(m, player)) >= medals_required
    return state.has(entry_item(opponent, general if policy['mode'] == 'pair_specific' else None), player)


def route_general(route):
    return next((g for g in GENERAL_KEYS if GENERAL_ROUTES[g][0] == route.faction
                 and general_key(GENERAL_ROUTES[g][1]) == general_key(route.general)), None)


def validate_estimate_content(world):
    """A labelled future seed needs real camps and current estimates, not fixtures."""
    from .mission_readiness import validate_rules
    from .reward_pool import selected_policy
    bundle = world.require_foundry_content()
    if selected(world) is None or selected_policy(world) is None:
        raise ValueError('Entry-aware estimates require mission entries and permanent rewards')
    if set(camp['mapKey'] for camp in bundle['camps']) != set(MAP_SLOTS):
        raise ValueError('Entry-aware estimated full seeds require actual authored camps on all eight maps; partial content is diagnostic only')
    pack = validate_rules(bundle.get('missionRules'), bundle['sourceHash'])
    if pack['schemaVersion'] != 4:
        raise ValueError('Entry-aware estimates require current version-four mission rules')
    scope = world.scope_policy() if hasattr(world, 'scope_policy') else None
    if scope is not None:
        from .roster_scope import validate_active_camps
        validate_active_camps(bundle, scope)
    elif pack.get('campContextBinding', {}).get('maps') is None:
        raise ValueError('Entry-aware estimates require reviewed per-map camp context bindings')


def validate_start_opportunity(world):
    """Check the real AP graph after rules exist; external worlds may deliver starts."""
    from BaseClasses import CollectionState
    state = CollectionState(world.multiworld)
    locations = world.multiworld.get_locations(world.player)
    if world.multiworld.players == 1 and not any(
            location.address is not None and location.can_reach(state) for location in locations):
        raise ValueError('Entry-aware starting pair has no reachable first check with its actual starting inventory')
    if getattr(world, 'uses_entry_estimates', False):
        # This is an impossibility check only. AP's ordinary fill/accessibility
        # checks must still prove actual placements and detect item cycles.
        for name in world.require_reward_pool()[0]:
            state.collect(world.create_item(name), prevent_sweep=True)
        missing = [location.name for location in locations if not location.can_reach(state)]
        if missing:
            raise ValueError('Entry-aware estimated full seed cannot reach all authored checks or Boss even with its offered pool: '
                             + ', '.join(missing))
