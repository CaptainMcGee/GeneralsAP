"""Convert explicitly linked, reviewed cluster-editor exports into Foundry placements."""
import argparse
import json
import math
from pathlib import Path

from archipelago_build_foundry import load_compiler, read

EDITOR_MAPS = {
    'GC_AirGeneral': 'air_force', 'GC_LaserGeneral': 'laser',
    'GC_SuperWeaponsGeneral': 'superweapon', 'GC_TankGeneral': 'tank',
    'GC_NukeGeneral': 'nuke', 'GC_ChemGeneral': 'toxin',
    'GC_Stealth': 'stealth', 'GC_ChinaBoss': 'boss',
}


def finite(value, name, minimum):
    if type(value) not in (int, float) or not math.isfinite(value) or value < minimum:
        raise ValueError('Invalid ' + name)
    return value


def convert_positions(editor, source, links):
    compiler = load_compiler()
    compiler.validate_logic_foundry_source(source)
    if type(links.get('schemaVersion')) is not int or links['schemaVersion'] != 1 or not isinstance(links.get('camps'), dict):
        raise ValueError('Explicit camp links are required')
    if type(editor.get('version')) is not int or editor['version'] != 1:
        raise ValueError('Unsupported placement editor version')
    maps = editor.get('maps') if 'maps' in editor else {editor.get('map_id'): editor}
    if not isinstance(maps, dict):
        raise ValueError('Invalid editor maps')
    index = {}
    for map_id, data in maps.items():
        if map_id not in EDITOR_MAPS or not isinstance(data, dict) or data.get('map_id') != map_id:
            raise ValueError('Unknown/mismatched editor map: ' + str(map_id))
        if type(data.get('version')) is not int or data['version'] != 1 or not isinstance(data.get('clusters'), list):
            raise ValueError('Invalid editor map state: ' + map_id)
        for cluster in data['clusters']:
            if not isinstance(cluster, dict):
                raise ValueError('Invalid editor cluster')
            cid = cluster.get('cluster_id')
            if not isinstance(cid, str) or not cid or (map_id, cid) in index:
                raise ValueError('Duplicate or empty editor cluster identity')
            index[map_id, cid] = cluster
    authored = compiler.unique_index(source['clusterAccessRules'], 'clusterId')
    missions = compiler.unique_index(source['missions'], 'id')
    camps, used = {}, set()
    for cid, link in sorted(links['camps'].items()):
        if cid not in authored:
            raise ValueError('Unknown Foundry camp: ' + cid)
        if not isinstance(link, dict) or any(not isinstance(link.get(k), str) for k in ('mapId', 'editorClusterId')):
            raise ValueError('Invalid explicit camp link: ' + cid)
        if link.get('reviewed') is not True:
            raise ValueError('Placement has not been reviewed: ' + cid)
        key = (link.get('mapId'), link.get('editorClusterId'))
        if key in used or key not in index:
            raise ValueError('Missing or multiply assigned editor cluster: ' + cid)
        used.add(key)
        cluster, rule = index[key], authored[cid]
        mission = missions[rule['missionId']]
        map_key = mission.get('mapKey', mission['id'])
        if EDITOR_MAPS[key[0]] != map_key or cluster.get('tier') != rule['tier']:
            raise ValueError('Camp map/tier differs from editor position: ' + cid)
        count = cluster.get('num_units')
        if any(type(e['count']) is not int or not 1 <= e['count'] <= 99 for e in rule['enemyUnits']):
            raise ValueError('Invalid authored root counts: ' + cid)
        if type(count) is not int or count != sum(e['count'] for e in rule['enemyUnits']):
            raise ValueError('Camp root count differs from editor position: ' + cid)
        if cluster.get('center_reserved_radius', 0) != 0:
            raise ValueError('Reserved center areas are not supported by Foundry spawning: ' + cid)
        spread = finite(cluster.get('spread'), 'spread', 1)
        defend = finite(cluster.get('defend_radius'), 'defend_radius', 1)
        chase = finite(cluster.get('chase_radius'), 'chase_radius', defend)
        # Both editor and native spawning apply 0.70 to spread internally.
        # Do not scale here, or the actual spawn footprint would shrink twice.
        camps[cid] = {'mapKey': map_key,
                      'center': {'x': finite(cluster.get('x'), 'x', 0),
                                 'y': finite(cluster.get('y'), 'y', 0), 'radius': spread},
                      'defendRadius': defend, 'maxChaseRadius': chase}
    for cid, camp in camps.items():
        for other_id, other in camps.items():
            if cid >= other_id or camp['mapKey'] != other['mapKey']:
                continue
            a, b = camp['center'], other['center']
            if math.hypot(a['x'] - b['x'], a['y'] - b['y']) < .70 * (a['radius'] + b['radius']):
                raise ValueError('Overlapping camp spawn areas: ' + cid + ', ' + other_id)
    return {'schemaVersion': 1, 'camps': camps}, {
        'schemaVersion': 1, 'kind': 'generalsap_placement_import_report',
        'editorHash': compiler.digest(editor), 'sourceHash': compiler.digest(source),
        'linksHash': compiler.digest(links), 'placedCampIds': sorted(camps),
        'missingCampIds': sorted(set(authored) - camps.keys()),
        'unassignedEditorClusters': sorted([{'mapId': m, 'editorClusterId': c}
                                           for m, c in index if (m, c) not in used],
                                          key=lambda r: (r['mapId'], r['editorClusterId'])),
        'livePlacementVerified': False, 'mutatedInputs': False,
        'limitations': ['Review must check map edges, terrain, obstructions, routes and mission scripts.',
                        'This converter does not certify ground pathability or change camp counts.'],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('editor', 'source', 'links', 'out'):
        parser.add_argument('--' + key, required=True, type=Path)
    args = parser.parse_args()
    placements, report = convert_positions(read(args.editor), read(args.source), read(args.links))
    args.out.mkdir(parents=True, exist_ok=False)
    for name, data in (('placements.json', placements), ('report.json', report)):
        (args.out / name).write_text(json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + '\n', encoding='utf-8')
    print(f"{len(placements['camps'])} camps linked; {len(report['missingCampIds'])} still need positions.")
    return 2 if report['missingCampIds'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
