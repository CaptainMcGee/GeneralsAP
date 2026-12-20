"""Read-only, same-general route audit of one preserved native/AP snapshot."""
import argparse
import importlib
import json
from pathlib import Path

from archipelago_build_foundry import load_compiler, read
from archipelago_verify_offline_path import write_new


def audit(bundle, progress):
    load_compiler()
    f = importlib.import_module('_foundry_offline.foundry_source')
    a = importlib.import_module('_foundry_offline.authoring_playtest')
    # Use only native-confirmed group ownership; no all-items inventory or grants.
    owned = set(progress['unlockedGroupIds'])
    has = lambda name, player: name in owned
    source = bundle['authoredSource']
    result = {'kind': 'preserved_received_item_route_audit', 'ownedGroups': sorted(owned),
              'promotionAssumption': 'No unrecorded earned promotion is assumed available.',
              'gameplayQualified': False, 'routes': {}}
    for key in ('air_force', 'tank', 'toxin'):
        route = f.Route(*f.GENERAL_ROUTES[key], native_science_has=lambda science: False)
        units = [u for u in source['unitBuildRules'] if f.unit_buildable(has, 1, u, route)]
        maps = {}
        for map_key in ('air_force', 'tank', 'toxin', 'laser', 'nuke', 'stealth', 'superweapon', 'boss'):
            legal = a.native_route_can_enter(map_key, route)
            stages = {stage: legal and f.mission_alternative_access(source, map_key, stage, route, has, 1)
                      for stage in ('opening', 'hold', 'win')}
            maps[map_key] = stages
        camps = {}
        for camp in bundle['camps']:
            rule = next(r for r in source['clusterAccessRules'] if r['clusterId'] == camp['clusterId'])
            local = f.cluster_local_access(has, 1, source, rule, route)
            legal = a.native_route_can_enter(camp['mapKey'], route)
            gate = camp['requiredMissionGate']
            camps[camp['clusterId']] = {'localCounter': local, 'missionSelectable': legal,
                'gate': gate, 'reachable': legal and local and (gate == 'none' or maps[camp['mapKey']][gate])}
        result['routes'][key] = {'buildableUnits': [{k: u.get(k) for k in ('unitId', 'name', 'gameCodeLabels')} for u in units],
                                'missionEstimates': maps, 'camps': camps}
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', required=True, type=Path)
    parser.add_argument('--progress', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    write_new(args.out, audit(read(args.bundle), read(args.progress)))
    print('Read-only route audit written; no state changed.')
