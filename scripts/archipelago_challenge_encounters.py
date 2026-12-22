"""Index Normal Challenge encounter sources without running the maps or scoring fights."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
from pathlib import Path
import re

from archipelago_audit_mission_openings import MAPS
from archipelago_audit_opening_money import field
from archipelago_build_foundry import read
from archipelago_generate_shared_units import clean, inspect
from archipelago_tank_mission import map_reader, side_metadata
from archipelago_verify_offline_path import write_new
from wnd_workbench import parse_big_index


def parameters(action):
    # Keep both parameter type and value. The engine uses the same strings for
    # team IDs, object lists, abilities, waypoint paths and named objects.
    return [action['name'], action['parameters']]


def map_ini(game, leaf, members):
    target = f'Maps/{leaf}/map.ini'
    loose = game/target
    if loose.is_file():
        raw = loose.read_bytes()
        source = str(loose)
    elif target.lower() in members:
        offset, size = members[target.lower()]
        with (game/'MapsZH.big').open('rb') as archive:
            archive.seek(offset)
            raw = archive.read(size)
        source = target
    else:
        return None
    overrides = defaultdict(list)
    for line in raw.decode('cp1252').splitlines():
        words = line.split(';', 1)[0].split()
        if words and not line[0].isspace() and words[0].lower() != 'end':
            overrides[words[0]].append(words[1] if len(words) > 1 else '')
    return dict(member=source, sha256=hashlib.sha256(raw).hexdigest(), overrides=dict(overrides))


def menu_products(label, objects, menus, buttons):
    body = clean(objects.get(label, ''))
    for menu in sorted(set(re.findall(r'^CommandSet\s*=\s*(\w+)', body, re.M | re.I))):
        for name in re.findall(r'^\s*\d+\s*=\s*(\w+)', menus.get(menu, ''), re.M):
            button = buttons.get(name, '')
            if field(button, 'Command') in ('UNIT_BUILD', 'DOZER_CONSTRUCT'):
                target = field(button, 'Object')
                if target:
                    yield target, menu


def map_context(reader, decoded, game, leaf, definitions, members):
    objects, menus, buttons = definitions
    raw = Path(decoded['mapPath']).read_bytes()
    meta = side_metadata(reader, raw)
    if (hashlib.sha256(raw).hexdigest() != decoded['mapSha256']
            or meta['playerScriptSha256'] != decoded['scriptSha256']):
        raise ValueError('Mismatched map and decoded scripts for ' + leaf)
    data = reader.parse_map(reader.decompress_ear(raw))
    _, names = reader.toc_maps(data.toc)
    chunk, = [c for c in data.chunks if c.name == 'ObjectsList']
    placed = reader.parse_objects(chunk.data, names)
    overrides = map_ini(game, leaf, members)
    map_objects = set((overrides or {}).get('overrides', {}).get('Object', []))
    script_objects = {p['text'] for s in decoded['scripts'] if s['normal']
                      for branch in [s['actions'], s['elseActions'], *s['conditionsAny']]
                      for a in branch for p in a['parameters'] if p['type'] == 14 and p.get('text')}
    sides = {s['index']:s['properties']['playerName'] for s in meta['sides']}
    teams = {t['teamName']:t for t in meta['teams']}
    neutral = {'', 'PlyrCivilian', 'CivilianPlayer', 'Civilian'}
    local = {'ThePlayer', '<Local Player>'}
    references = defaultdict(list)
    excluded = Counter()
    producers = set()
    team_members = defaultdict(Counter)
    neutral_roles = {'CAN_ATTACK', 'INFANTRY', 'AIRCRAFT', 'TECH_BUILDING', 'CAPTURABLE',
                     'GARRISONABLE_UNTIL_DESTROYED', 'GARRISONABLE', 'SUPPLY_SOURCE'}

    def add(label, owner, kind, **detail):
        if owner in local:
            return
        record = dict(source=kind, owner=owner, **detail)
        references[label].append(record)
        if owner not in neutral and owner is not None:
            producers.add(label)

    named = defaultdict(set)
    for obj in placed:
        label = obj['template']
        props = obj['properties']
        team = props.get('originalOwner')
        owner = teams.get(team, {}).get('teamOwner')
        if props.get('objectName'):
            named[props['objectName']].add(label)
        if team:
            team_members[team][label] += 1
        if owner in local or label.startswith('*'):
            continue
        flags = set((field(objects.get(label, ''), 'KindOf') or '').split())
        if (owner in neutral and team in ('team', 'team' + owner) and not flags & neutral_roles
                and label not in map_objects and props.get('objectName') not in script_objects):
            excluded[label] += 1
            continue
        add(label, owner, 'placed', team=team, name=props.get('objectName'), x=obj['x'], y=obj['y'],
            enabled=props.get('objectEnabled'), neutralOrUnresolved=owner in neutral or owner is None)

    for building in meta['buildings']:
        label, owner = building['template'], sides[building['ownerIndex']]
        if building['name']:
            named[building['name']].add(label)
        add(label, owner, 'build-list', name=building['name'], initiallyBuilt=building['initiallyBuilt'],
            rebuilds=building['rebuilds'], x=building['x'], y=building['y'])

    for team, row in teams.items():
        for i in range(1, 8):
            label = row.get('teamUnitType' + str(i))
            if label and label.casefold() != '<none>':
                add(label, row.get('teamOwner'), 'team-template', team=team,
                    minimum=row.get('teamUnitMinCount' + str(i)), maximum=row.get('teamUnitMaxCount' + str(i)))

    scripts = []
    create = {'CREATE_OBJECT', 'CREATE_NAMED_ON_TEAM_AT_WAYPOINT',
              'CREATE_UNNAMED_ON_TEAM_AT_WAYPOINT', 'UNIT_SPAWN_NAMED_LOCATION_ORIENTATION'}
    for index, row in enumerate(decoded['scripts']):
        if not row['normal']:
            continue
        actions = [*row['actions'], *row['elseActions']]
        for action in actions:
            args = action['parameters']
            if action['name'] in create:
                team = next((p.get('text') for p in args if p['type'] == 3), None)
                for p in args:
                    if p['type'] == 15 and p.get('text'):
                        add(p['text'], teams.get(team, {}).get('teamOwner'), 'script-creation',
                            scriptIndex=index, team=team, action=action['name'])
        scripts.append(dict(index=index, name=row['name'], group=row['group'], side=row.get('side'),
                            active=row['active'], groupActive=row.get('groupActive', True),
                            subroutine=row.get('subroutine'), groupSubroutine=row.get('groupSubroutine'),
                            oneShot=row['oneShot'], delaySeconds=row['delaySeconds'],
                            conditionsAny=[[parameters(c) for c in branch] for branch in row['conditionsAny']],
                            actions=[parameters(a) for a in row['actions']],
                            elseActions=[parameters(a) for a in row['elseActions']]))

    # A production option is a possible encounter only. Owning the building,
    # AI construction permission, its command set and prerequisites still matter.
    pending = list(sorted(producers))
    visited = set()
    while pending:
        producer = pending.pop()
        if producer in visited:
            continue
        visited.add(producer)
        for target, menu in sorted(set(menu_products(producer, objects, menus, buttons))):
            references[target].append(dict(source='possible-native-purchase', producer=producer, menu=menu))
            if target not in visited:
                pending.append(target)
    templates = [dict(template=label, sources=refs, nativeObjectParsed=label in objects)
                 for label, refs in sorted(references.items())]
    return dict(mapHash=decoded['mapSha256'], scriptHash=decoded['scriptSha256'],
                mapIni=overrides, sides=meta['sides'], templates=templates,
                teamDefinitions=meta['teams'], placedByTeam=team_members,
                namedObjects={n:sorted(v) for n,v in named.items()}, scripts=scripts,
                otherNeutralPlacements=dict(sorted(excluded.items())))


def build_context(decoded_path, game, donor):
    decoded = read(decoded_path)
    reader = map_reader(donor)
    objects, menus, buttons, pins, _, _ = inspect(game)
    members = {n.replace('\\','/').lower():(off,size) for n,off,size in parse_big_index(game/'MapsZH.big')}
    return dict(scope='Normal Challenge source candidates; actual activation, allegiance changes, '
                      'targeting, movement, casualties and income survival depend on play.',
                definitionHashes=pins, decodedHash=hashlib.sha256(decoded_path.read_bytes()).hexdigest(),
                maps={key:map_context(reader, decoded[leaf], game, leaf, (objects, menus, buttons), members)
                      for key, leaf in MAPS.items()})


def encounter_orders(context):
    """Bind actor references to map templates where the literal script identifies them."""
    tags = {
        'target-choice': ('ATTACK', 'HUNT', 'PRIORITY', 'GUARD', 'ATTITUDE'),
        'approach-or-position': ('ATTACK_AREA', 'WAYPOINT', 'APPROACH_PATH', 'MOVE_', 'WANDER', 'GUARD'),
        'occupants-or-garrison': ('GARRISON', 'TRANSPORT', 'TUNNEL', 'ENTER_NAMED', 'EXIT_ALL'),
        'ability-or-special-power': ('COMMANDBUTTON', 'SPECIAL_POWER'),
        'roster-or-reinforcement': ('RECRUIT', 'BUILD_TEAM', 'CREATE_', 'SPAWN_', 'MERGE_INTO_TEAM', 'TEAM_DELETE'),
        'ownership-or-capture': ('OWNERSHIP', 'CAPTURE', 'RELAT'),
        'producer-or-upgrade': ('CONSTRUCTION', 'AI_PLAYER_BUILD', 'SCIENCE'),
        'indirect-script': ('SEQUENTIAL_SCRIPT', 'CALL_SUBROUTINE'),
    }
    maps = {}
    for key, data in context['maps'].items():
        team_templates = defaultdict(set)
        for row in data['templates']:
            for source in row['sources']:
                if source.get('team'):
                    team_templates[source['team']].add(row['template'])
        # A named team may pass itself to nested sequential scripts. Propagate
        # candidate teams only along typed calls to unambiguous script names.
        scripts_by_name = defaultdict(list)
        for script in data['scripts']:
            scripts_by_name[script['name']].append(script['index'])
        callers = defaultdict(set)
        for team in data['teamDefinitions']:
            for name, value in team.items():
                if (name.endswith('Script') or 'GenericScriptHook' in name) and isinstance(value, str):
                    ids = scripts_by_name.get(value, [])
                    if len(ids) == 1:
                        callers[ids[0]].add(team['teamName'])
        edges = []
        for script in data['scripts']:
            for op, args in script['actions'] + script['elseActions']:
                if op in ('TEAM_EXECUTE_SEQUENTIAL_SCRIPT', 'TEAM_EXECUTE_SEQUENTIAL_SCRIPT_LOOPING'):
                    targets = scripts_by_name.get(args[1]['text'], [])
                    if len(targets) == 1:
                        team = args[0]['text']
                        if team == '<This Team>':
                            edges.append((script['index'], targets[0]))
                        elif team in team_templates:
                            callers[targets[0]].add(team)
        changed = True
        while changed:
            changed = False
            for parent, child in edges:
                if not callers[parent] <= callers[child]:
                    callers[child].update(callers[parent])
                    changed = True
        rows = []
        for script in data['scripts']:
            for branch in ('actions', 'elseActions'):
                for index, (op, args) in enumerate(script[branch]):
                    if not (op.startswith(('TEAM_', 'PLAYER_', 'SKIRMISH_', 'NAMED_', 'CREATE_', 'UNIT_', 'AI_PLAYER_', 'MOVE_TEAM_', 'MOVE_NAMED_'))
                            or op in ('RECRUIT_TEAM', 'BUILD_TEAM', 'CALL_SUBROUTINE', 'SET_ATTACK_PRIORITY_THING')):
                        continue
                    issues = [issue for issue, fragments in tags.items() if any(term in op for term in fragments)]
                    # Do not treat a target named by the second argument as an
                    # attacker. A creation command instead identifies its payload.
                    actor = None
                    labels = set()
                    if op.startswith(('CREATE_', 'UNIT_SPAWN_')):
                        labels = {p['text'] for p in args if p['type'] == 15 and p.get('text')}
                        actor = next((p['text'] for p in args if p['type'] == 3), None)
                        if not labels:
                            labels.update(team_templates.get(actor, ()))
                    elif args and args[0]['type'] in (3, 11, 14):
                        actor = args[0].get('text')
                        if args[0]['type'] == 3:
                            labels.update(team_templates.get(actor, ()))
                            if actor == '<This Team>':
                                for candidate in callers[script['index']]:
                                    labels.update(team_templates.get(candidate, ()))
                        if args[0]['type'] == 14:
                            labels.update(data['namedObjects'].get(actor, ()))
                    if actor == '<This Team>' and labels:
                        issues.append('conditional-team-caller')
                    if not labels:
                        issues.append('actor-or-payload-needs-context')
                    rows.append(dict(scriptIndex=script['index'], script=script['name'], branch=branch,
                                     actionIndex=index, operation=op, actor=actor,
                                     templateCandidates=sorted(labels), issues=issues))
        maps[key] = dict(mapHash=data['mapHash'], scriptHash=data['scriptHash'], orders=rows)
    return dict(scope='Normal Challenge script order references. Script state, conditions, side, '
                      'arguments and targets are retained in the corresponding context script. '
                      'A team declaration may represent a conditional or mixed force.', maps=maps)


def write_team_members(path, context):
    """Index each map roster member's team membership without assuming a team ever deploys."""
    columns = ('map_key', 'team', 'owner', 'defender_id', 'map_placed_count', 'indexed_placements',
               'declared_min_max', 'script_creations')
    with path.open('x', encoding='utf-8-sig', newline='') as dest:
        writer = csv.DictWriter(dest, columns)
        writer.writeheader()
        for key, data in context['maps'].items():
            scripts = {row['index']: row for row in data['scripts']}
            rows = {}
            for entry in data['templates']:
                label = entry['template']
                for source in entry['sources']:
                    team = source.get('team')
                    if not team:
                        continue
                    row = rows.setdefault((team, label), dict(
                        map_key=key, team=team, owner=source.get('owner'), defender_id=f'{key}/{label}',
                        map_placed_count=data['placedByTeam'].get(team, {}).get(label, 0),
                        indexed_placements=0, declared_min_max=[], script_creations=[]))
                    if source['source'] == 'placed':
                        row['indexed_placements'] += 1
                    elif source['source'] == 'team-template':
                        row['declared_min_max'].append(f"{source['minimum']}..{source['maximum']}")
                    elif source['source'] == 'script-creation':
                        index = source['scriptIndex']
                        row['script_creations'].append(f"{index} {scripts[index]['name']}")
            for _, row in sorted(rows.items()):
                writer.writerow({**row, 'declared_min_max': ' | '.join(row['declared_min_max']),
                                 'script_creations': ' | '.join(row['script_creations'])})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('decoded', 'game', 'donor', 'out'):
        parser.add_argument('--' + name, required=True, type=Path)
    parser.add_argument('--orders', type=Path)
    parser.add_argument('--team-members', type=Path, help='optional CSV keyed to encounter defender IDs')
    args = parser.parse_args()
    context = build_context(args.decoded, args.game, args.donor)
    write_new(args.out, context)
    if args.orders:
        write_new(args.orders, encounter_orders(context))
    if args.team_members:
        write_team_members(args.team_members, context)
