"""Build a reviewed, inert mission candidate and generate real AP data offline."""
import argparse
from collections import Counter
from copy import deepcopy
import logging
import os
from pathlib import Path
import shutil
import sys
import types

from archipelago_build_foundry import REPO, load_compiler, read
from archipelago_package_foundry import stage
from archipelago_verify_offline_path import write_new


def assemble(bundle_path, source_path, contract, out, *, mission_rules=None):
    compiler = load_compiler()
    bundle = read(bundle_path)
    compiler.validate_bundle(bundle)
    source = read(source_path)
    compiler.validate_logic_foundry_source(source)
    original = bundle['authoredSource']
    for key in ('clusters', 'clusterAccessRules', 'unitBuildRules', 'productionFacilities',
                'enemySpawnableUnits', 'playerUnitGroups', 'missions', 'worldGoal'):
        if original.get(key) != source.get(key):
            raise ValueError('Mission export changed protected camp source: ' + key)
    source = deepcopy(source)
    if mission_rules is not None:
        # The new derived rules bind the saved source verbatim. Never stamp an
        # entire old proposal catalog "reviewed" while adding a different model.
        if source != original:
            raise ValueError('Resource-aware candidate must preserve its authored source')
        from _foundry_offline.mission_readiness import validate_rules
        bundle['missionRules'] = validate_rules(read(mission_rules), bundle['sourceHash'])
    else:
        raise ValueError('Explicit versioned mission rules required; blanket proposal admission is disabled')
    bundle['bundleHash'] = compiler.digest({k: v for k, v in bundle.items() if k != 'bundleHash'})
    compiler.validate_bundle(bundle)
    out.mkdir(parents=True, exist_ok=False)
    write_new(out / 'content.json', bundle)
    write_new(out / 'authored-source.json', source)
    stage(bundle, out / 'APWorld', candidate_contract=contract)
    return bundle


def progression_report(multi, bundle):
    """Explain real AP spheres using only inventory from earlier spheres."""
    from BaseClasses import CollectionState
    from worlds.generalszh.authoring_playtest import camp_access
    from worlds.generalszh.constants import MAP_SLOTS, mission_location_name
    from worlds.generalszh.mission_readiness import readiness
    from worlds.generalszh.reward_pool import selected_policy
    from worlds.generalszh.rules import foundry_routes, foundry_state_has

    precollected = [item.name for items in multi.precollected_items.values() for item in items]
    world = multi.worlds[1]
    entry = getattr(world, '_mission_entry_policy', None)
    expected_start = ()
    if entry is not None:
        from worlds.generalszh.mission_entries import starting_items
        expected_start = starting_items(entry)
    if Counter(precollected) != Counter(expected_start):
        raise ValueError('Candidate precollected items differ from its starting entry grants')
    policy = selected_policy(world)
    mission_options = {}
    if hasattr(world, 'reinforcement_policy'):
        mission_options['reinforcement_policy'] = world.reinforcement_policy()
    if hasattr(world, 'scope_policy'):
        mission_options['scope_policy'] = world.scope_policy()
    state = CollectionState(multi)
    missions = {mission_location_name(key): key for key in MAP_SLOTS}
    roots = {root['apLocationId']: (camp, root)
             for camp in bundle['camps'] for root in camp['units']}

    def witness(location):
        has = foundry_state_has(state)
        camp = None
        if location.address in roots:
            camp, root = roots[location.address]
            map_key = camp['mapKey']
            stage = camp['requiredMissionGate']
            stage = 'opening' if stage == 'none' else stage
            identity = {'clusterId': camp['clusterId'], 'rootId': root['rootId']}
        elif location.name in missions:
            map_key, stage = missions[location.name], 'win'
            identity = {}
        else:
            raise ValueError('Unknown candidate location: ' + location.name)
        routes = (foundry_routes(world, state, map_key=map_key) if entry is not None
                  else foundry_routes(world, state))
        for route in routes:
            if camp is not None and not camp_access(bundle, camp, policy, has, 1, [route],
                                                    count=state.count, **mission_options):
                continue
            result = readiness(bundle, policy, map_key, stage, route, has, state.count, 1, **mission_options)
            if result['status'] == 'supported':
                return dict(identity, mapKey=map_key, stage=stage,
                            general=result['general'], planId=result['planId'],
                            basis=result['basis'], stages=result['stages'],
                            effects=result['effects'], gameplayQualified=False)
            if camp is not None and camp['requiredMissionGate'] == 'none' and not any(mission_options.values()):
                from worlds.generalszh.authoring_playtest import played_ranger_raid
                if played_ranger_raid(bundle, camp, policy, route, has, 1):
                    return dict(identity, mapKey=map_key, stage='raid', general='air_force',
                                basis='played_tank_easy_ranger_raid', witnessedInitialCash=3000,
                                initialCash=policy.initial_cash, gameplayQualified=False)
        raise ValueError('Reachable location lacks a same-inventory plan witness: ' + location.name)

    remaining = set(multi.get_filled_locations())
    maximum_spheres = len(remaining)
    spheres = []
    for locations in multi.get_spheres():
        if not locations:
            break
        if len(spheres) >= maximum_spheres:
            raise ValueError('Unbounded candidate spheres')
        rows = []
        for location in sorted(locations, key=lambda loc: (loc.player, loc.name)):
            if location not in remaining or not location.can_reach(state):
                raise ValueError('Candidate sphere disagrees with CollectionState')
            rows.append({'name': location.name, 'address': location.address,
                         'item': location.item.name, 'itemId': location.item.code,
                         'itemClassification': location.item.classification.name,
                         'witness': witness(location)})
        spheres.append({'sphere': len(spheres), 'locations': rows})
        for location in locations:
            state.collect(location.item, True, location)
        remaining -= locations
    numeric = [loc for loc in multi.get_filled_locations() if loc.address is not None]
    rules = bundle['missionRules']
    return {'kind': 'actual_ap_collection_state_spheres', 'schemaVersion': 1,
            'missionRulesVersion': rules['schemaVersion'], 'missionRulesHash': rules['rulesHash'],
            'locationCount': len(numeric), 'rootCount': len(roots),
            'itemCounts': dict(sorted(Counter(loc.item.name for loc in numeric).items())),
            'precollectedItems': precollected, 'spheres': spheres,
            'unreachableLocations': sorted(loc.name for loc in remaining),
            'logicallyCompletable': multi.has_beaten_game(state), 'gameplayQualified': False}


def generate(candidate, document_path, settings_path, seed, *,
             output_name='GeneralsAP-Reviewed-Mission-Camps-31'):
    if (not isinstance(output_name, str) or not output_name or output_name in ('.', '..')
            or Path(output_name).name != output_name):
        raise ValueError('Output name must be a nonempty filename component')
    os.environ['SKIP_REQUIREMENTS_UPDATE'] = '1'
    sys.dont_write_bytecode = True

    def offline(event, args):
        if event in ('socket.connect', 'socket.bind', 'socket.getaddrinfo', 'socket.gethostbyname',
                     'socket.sendto', 'urllib.Request'):
            raise RuntimeError('Offline candidate generation attempted network access: ' + event)

    sys.addaudithook(offline)
    core = REPO / 'build/archipelago/archipelago-worktree'
    sys.path.insert(0, str(core))
    import Utils
    data = candidate / 'APData'
    data.mkdir(exist_ok=False)
    Utils.user_path.cached_path = str(data)
    import settings
    settings.no_gui = True
    settings.skip_autosave = True
    settings.get_settings._cache = settings.Settings(str(settings_path))
    package = types.ModuleType('worlds')
    package.__path__ = [str(candidate / 'APWorld'), str(core / 'worlds')]
    sys.modules['worlds'] = package
    import worlds.generic
    import worlds.generalszh
    from worlds.AutoWorld import AutoWorldRegister
    package.AutoWorldRegister = AutoWorldRegister
    package.network_data_package = {'games': {
        name: cls.get_data_package_data() for name, cls in AutoWorldRegister.world_types.items()}}
    package.failed_world_loads = []
    from Fill import FillError
    from Generate import main as roll_player_options, mystery_argparse
    from Main import main as generate_world
    from worlds.generalszh.options import ContentMode
    players = candidate / 'Players'
    players.mkdir(exist_ok=False)
    with document_path.open('rb') as original, (players / 'Candidate.yaml').open('xb') as copy:
        shutil.copyfileobj(original, copy)
    args = mystery_argparse(['--player_files_path', str(players), '--weights_file_path', 'weights.yaml',
        '--meta_file_path', 'meta.yaml', '--outputpath', str(candidate / 'Generated'),
        '--seed', str(seed), '--multi', '1', '--spoiler', '2', '--plando', ''])
    args.race = False
    logging.basicConfig(level=logging.INFO)
    args, rolled_seed = roll_player_options(args)
    from worlds.generalszh.constants import GAME_NAME
    if args.multi != 1 or args.game != {1: GAME_NAME}:
        raise ValueError('Offline candidate requires exactly one GeneralsZH player document')
    args.outputname = output_name
    mode = args.content_mode[1].value
    kinds = {ContentMode.option_foundry: 'real_offline_restrictive_strict_foundry',
             ContentMode.option_authored_playtest: 'real_offline_restrictive_31_check_authored_playtest',
             ContentMode.option_entry_aware_estimate: 'real_offline_restrictive_entry_aware_estimate'}
    if mode not in kinds:
        raise ValueError('Offline mission candidates require a Foundry content mode')
    identity = {'kind': kinds[mode], 'requestedSeed': seed, 'outputName': output_name,
                'gameplayQualified': False, 'placementApproved': False, 'serverStarted': False,
                'gameStarted': False, 'playedRoomModified': False}
    try:
        multi = generate_world(args, seed=rolled_seed, baked_server_options={
            'host': '127.0.0.1', 'password': None, 'server_password': None, 'disable_item_cheat': True})
    except (ValueError, FillError) as error:
        bundle = read(candidate / 'content.json')
        write_new(candidate / 'generation.blocked.json', dict(identity, generated=False,
            errorType=type(error).__name__, reason=str(error),
            sourceHash=bundle['sourceHash'], missionRulesHash=bundle['missionRules']['rulesHash'],
            compiledCampMaps=sorted({camp['mapKey'] for camp in bundle['camps']})))
        raise
    numeric = [location for location in multi.get_locations() if location.address is not None]
    world = multi.worlds[1]
    bundle = world.require_foundry_content()
    from worlds.generalszh.constants import MAIN_MAP_KEYS, mission_victory_location_id
    roots = {unit['apLocationId'] for camp in bundle['camps'] for unit in camp['units']}
    expected = roots | {mission_victory_location_id(map_key) for map_key in MAIN_MAP_KEYS}
    if (len(numeric) != len(expected) or {loc.address for loc in numeric} != expected
            or not multi.can_beat_game()):
        raise ValueError('Restrictive generation must reach victory with the authored check set')
    progression = progression_report(multi, bundle)
    if progression['rootCount'] != len(roots) or not progression['logicallyCompletable'] or progression['unreachableLocations']:
        raise ValueError('Generated candidate lacks complete witnessed progression')
    write_new(candidate / 'progression.generated.json', progression)
    slot = multi.worlds[1].fill_slot_data()
    pool_report = multi.worlds[1].require_reward_pool()[1]
    write_new(candidate / 'Seed-Slot-Data.generated.json', slot)
    write_new(candidate / 'placements.generated.json', [
        {'name': location.name, 'address': location.address, 'item': location.item.name,
         'itemId': location.item.code} for location in numeric])
    receipt = {
        **identity, 'generated': True,
        'logicallyCompletable': True, 'locationCount': len(numeric), 'coreCount': pool_report['coreCount'],
        'sourceHash': slot['sourceHash'],
        'combatProfileHash': slot['combatProfileHash'], 'seedId': slot['seedId'],
        'missionRulesHash': bundle['missionRules']['rulesHash'],
        'missionRulesVersion': bundle['missionRules']['schemaVersion'],
        'rootCount': progression['rootCount'],
        'itemCounts': progression['itemCounts'],
        'precollectedItems': progression['precollectedItems']}
    if 'explicitOptionalItems' in pool_report:
        receipt['optionalCount'] = len(pool_report['explicitOptionalItems'])
    write_new(candidate / 'generation.json', receipt)
    print(f'PASS real offline restrictive AP fill with {len(numeric)} checks.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--mission-rules', type=Path, required=True)
    parser.add_argument('--contract', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--player', type=Path, default=REPO / 'Data/Archipelago/Authored-Playtest.yaml')
    parser.add_argument('--settings', type=Path, required=True)
    parser.add_argument('--seed', type=int, default=20261108)
    parser.add_argument('--output-name', default='GeneralsAP-Reviewed-Mission-Camps-31')
    args = parser.parse_args()
    assemble(args.bundle, args.source, args.contract, args.out, mission_rules=args.mission_rules)
    generate(args.out, args.player, args.settings, args.seed, output_name=args.output_name)
