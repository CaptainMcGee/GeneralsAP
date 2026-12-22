"""Recover legacy Tank camp centers and read collision metadata without writes to inputs."""
import argparse
import configparser
import json
import math
from pathlib import Path
import re

from archipelago_integration_snapshot import sha
from wnd_workbench import parse_big_index

FIELDS = ('Geometry', 'GeometryMajorRadius', 'GeometryMinorRadius', 'GeometryOffset', 'KindOf', 'AdditionalGeometry')


def parse_geometry(text, source, database):
    # Match only top-level Object blocks, as used by the existing INI audit.
    pattern = r'^(Object|ObjectReskin|ChildObject)[ \t]+(\w+)(?:[ \t]+(\w+))?[^\r\n]*\r?\n(.*?)^End[ \t]*\r?$'
    for match in re.finditer(pattern, text, re.M | re.S | re.I):
        _, name, parent, body = match.groups()
        old = database.get(name, {})
        attrs = dict(old.get('fields', {}))
        for field in FIELDS:
            values = re.findall(r'^\s*' + field + r'\s*=\s*([^;\r\n]+)', body, re.M | re.I)
            if values:
                attrs[field] = values[-1].strip()
        database[name] = {'parent': parent or old.get('parent'), 'fields': attrs,
                          'sources': sorted(set(old.get('sources', []) + [source]))}


def resolve_geometry(database, name, seen=()):
    if name not in database or name in seen:
        return None
    row = database[name]
    base = resolve_geometry(database, row['parent'], (*seen, name)) if row['parent'] else {}
    if base is None:
        return None
    attrs = {**base, **row['fields']}
    return attrs


def legacy_centers(ini_text, inspection):
    config = configparser.ConfigParser(interpolation=None)
    config.read_string(ini_text)
    section = config['GC_TankGeneral']
    def values(key):
        return [v.strip() for v in section[key].split(',')]
    starts = [o for o in inspection['objects'] if o['properties'].get('waypointName', {}).get('value') == 'Player_1_Start']
    if len(starts) != 1:
        raise ValueError('Player_1_Start missing or ambiguous')
    start = starts[0]
    arrays = [values(k) for k in ('ClusterIds', 'ClusterTiers', 'ClusterAngles', 'ClusterRadii', 'ClusterSpreads')]
    if len({len(a) for a in arrays}) != 1:
        raise ValueError('Legacy placement arrays differ in length')
    result = []
    for cid, tier, angle, radius, spread in zip(*arrays):
        angle, radius, spread = map(float, (angle, radius, spread))
        result.append({'id': cid, 'tier': tier, 'x': start['x'] + math.cos(angle) * radius,
                       'y': start['y'] + math.sin(angle) * radius, 'spread': max(90, spread),
                       'rootCount': max(1, section.get('UnitClusterIds', '').split(',').count(cid)),
                       'phaseZeroSpawnScalar': 1.3 if tier == 'hard' else 1.0,
                       'configuredSpread': spread, 'defendRadius': float(section['DefendRadius']),
                       'maxChaseRadius': float(section['MaxChaseRadius']), 'source': 'legacy_waypoint_offset',
                       'reviewed': False, 'runtimeRelocationPossible': True})
    return result, {'x': start['x'], 'y': start['y']}


def prepare(repo, inspection_path, archives, out):
    if out.exists() or not out.resolve().is_relative_to((repo / 'build/archipelago').resolve()):
        raise ValueError('Use a new output under integration build/archipelago')
    paths = [inspection_path, repo / 'Data/INI/UnlockableChecksDemo.ini',
             repo / 'GeneralsMD/Code/GameEngine/Source/GameLogic/UnlockableCheckSpawner.cpp']
    paths += sorted((repo / 'Data/INI/Object').glob('*.ini')) + archives
    hashes = {str(p.resolve()): sha(p) for p in paths}
    database = {}
    for file in sorted((repo / 'Data/INI/Object').glob('*.ini')):
        parse_geometry(file.read_text(encoding='utf-8', errors='replace'), str(file.relative_to(repo)), database)
    archive_entries = []
    for archive in archives:
        with archive.open('rb') as stream:
            for name, offset, size in parse_big_index(archive):
                normalized = name.replace('\\', '/').lower()
                if normalized.startswith('data/ini/object/') and normalized.endswith('.ini'):
                    if size > 16 * 1024 * 1024:
                        raise ValueError('Unexpected INI size')
                    stream.seek(offset)
                    parse_geometry(stream.read(size).decode('latin1'), archive.name + ':' + name, database)
                    archive_entries.append(archive.name + ':' + name)
    inspection = json.loads(inspection_path.read_text())
    centers, start = legacy_centers(paths[1].read_text(), inspection)
    native = paths[2].read_text()
    block = re.search(r'kAuthoredHardCenters\[\]\[2\]\s*=\s*\{(.*?)\};', native, re.S)
    if block:
        centers += [{'id': 'TG_Hard_preferred_' + str(i + 1), 'tier': 'hard', 'x': float(x), 'y': float(y),
                     'spread': centers[2]['spread'], 'rootCount': centers[2]['rootCount'], 'phaseZeroSpawnScalar': 1.3,
                     'defendRadius': centers[2]['defendRadius'],
                     'maxChaseRadius': centers[2]['maxChaseRadius'], 'source': 'native_preferred_center',
                     'reviewed': False, 'runtimeRelocationPossible': True}
                    for i, (x, y) in enumerate(re.findall(r'\{\s*([\d.]+)f,\s*([\d.]+)f\s*\}', block.group(1)))]
    names = sorted({o['name'] for o in inspection['objects']} | {o['templateName'] for o in inspection['build_list']})
    geometry = {name: {'fields': resolve_geometry(database, name), 'sources': database.get(name, {}).get('sources', [])} for name in names}
    result = {'schemaVersion': 1, 'kind': 'generalsap_legacy_placement_inputs', 'mapId': inspection['map_id'],
              'mapSha256': inspection['sha256'], 'inputHashes': hashes, 'playerStart': start,
              'centers': centers, 'geometry': geometry, 'archiveEntriesRead': archive_entries,
              'limits': ['Legacy desired/preferred centers are not observed final runtime centers.',
                         'INI primary geometry is a conservative preview, not native collision/pathfinding.',
                         'Additional geometry, unresolved templates and script changes remain explicit review gaps.']}
    if any(sha(Path(p)) != value for p, value in hashes.items()):
        raise ValueError('Placement inputs changed')
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2, sort_keys=True)
    print(f'Recovered {len(centers)} Tank center rules; {len(geometry)} object templates, no placements changed.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inspection', required=True, type=Path)
    parser.add_argument('--archive', action='append', default=[], type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    prepare(Path(__file__).resolve().parents[1], args.inspection, args.archive, args.out)
