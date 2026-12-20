"""Read one existing Tank mission's script chunks; never modify or execute them."""
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
DONOR = Path('C:/Users/Matt/.codex/worktrees/46e5/GeneralsAP')
MAP = ROOT / 'tools/cluster-editor/public/maps/GC_TankGeneral.map'
SOURCE_REVIEW = ROOT / 'build/archipelago/tank-check-prep-20261024-a/mission-source.json'
sys.path.insert(0, str(ROOT / 'scripts'))
from archipelago_tank_mission import map_reader


def nested(reader, names):
    while reader.pos < len(reader.data):
        if len(reader.data) - reader.pos < 10:
            raise ValueError('Incomplete nested chunk header')
        key, version, size = reader.read_u32(), reader.read_u16(), reader.read_i32()
        if key not in names or size < 0 or size > len(reader.data) - reader.pos:
            raise ValueError('Unknown or oversized nested chunk')
        yield names[key], version, reader.read_bytes(size)


def parameter(reader):
    kind = reader.read_i32()
    if not 0 <= kind <= 51:  # Parameter::PERCENT is the final retail kind.
        raise ValueError('Unknown native parameter kind')
    if kind == 16:  # Parameter::COORD3D
        value = [reader.read_f32() for _ in range(3)]
        if not all(math.isfinite(v) for v in value):
            raise ValueError('Non-finite position')
        return {'type': kind, 'position': value}
    integer, real, value = reader.read_i32(), reader.read_f32(), reader.read_ascii()
    return {'type': kind, 'integer': integer, 'real': real if math.isfinite(real) else None, 'text': value}


def expression(reader_module, version, data, names, is_condition):
    reader = reader_module.Reader(data)
    numeric_type = reader.read_i32()
    name = None
    if version >= (4 if is_condition else 2):
        key = reader.read_u32()
        if key & 255 != 3 or key >> 8 not in names:
            raise ValueError('Invalid native expression name key')
        name = names[key >> 8]
    count = reader.read_i32()
    if not 0 <= count <= 32:
        raise ValueError('Invalid native parameter count')
    parameters = [parameter(reader) for _ in range(count)]
    if reader.pos != len(data):
        raise ValueError('Unexpected expression data')
    return {'name': name, 'numericType': numeric_type, 'parameters': parameters}


def parse_script(reader_module, version, data, names, group):
    if version not in (1, 2):
        raise ValueError('Unsupported script version')
    reader = reader_module.Reader(data)
    title, comment, condition_comment, action_comment = [reader.read_ascii() for _ in range(4)]
    flags = [reader.read_u8() for _ in range(6)]
    if any(flag not in (0, 1) for flag in flags):
        raise ValueError('Invalid script flags')
    delay = reader.read_i32() if version >= 2 else 0
    ors, actions, else_actions = [], [], []
    for kind, child_version, child in nested(reader, names):
        if kind == 'OrCondition':
            conditions = []
            for subkind, subversion, payload in nested(reader_module.Reader(child), names):
                if subkind != 'Condition' or subversion not in (1, 2, 3, 4):
                    raise ValueError('Unsupported condition chunk')
                conditions.append(expression(reader_module, subversion, payload, names, True))
            ors.append(conditions)
        elif kind in ('ScriptAction', 'ScriptActionFalse') and child_version in (1, 2):
            (actions if kind == 'ScriptAction' else else_actions).append(
                expression(reader_module, child_version, child, names, False))
        else:
            raise ValueError('Unsupported script child: ' + kind)
    return {'group': group, 'name': title, 'comment': comment,
        'conditionComment': condition_comment, 'actionComment': action_comment,
        'active': bool(flags[0]), 'oneShot': bool(flags[1]), 'easy': bool(flags[2]),
        'normal': bool(flags[3]), 'hard': bool(flags[4]), 'subroutine': bool(flags[5]),
        'delaySeconds': delay, 'conditionsAny': ors, 'actions': actions, 'elseActions': else_actions}


def parse_list(reader_module, data, names):
    result = []
    for kind, version, payload in nested(reader_module.Reader(data), names):
        if kind == 'Script':
            result.append(parse_script(reader_module, version, payload, names, None))
        elif kind == 'ScriptGroup' and version in (1, 2):
            group = reader_module.Reader(payload)
            title, active = group.read_ascii(), group.read_u8()
            subroutine = group.read_u8() if version == 2 else 0
            if active not in (0, 1) or subroutine not in (0, 1):
                raise ValueError('Invalid script group flags')
            for childkind, childversion, child in nested(group, names):
                if childkind != 'Script':
                    raise ValueError('Unsupported group child: ' + childkind)
                row = parse_script(reader_module, childversion, child, names, title)
                row.update(groupActive=bool(active), groupSubroutine=bool(subroutine))
                result.append(row)
        else:
            raise ValueError('Unsupported script list child: ' + kind)
    return result


def sides_and_scripts(reader_module, raw):
    parsed = reader_module.parse_map(reader_module.decompress_ear(raw))
    _, names = reader_module.toc_maps(parsed.toc)
    matches = [chunk for chunk in parsed.chunks if chunk.name == 'SidesList']
    if len(matches) != 1 or matches[0].version not in (2, 3):
        raise ValueError('Expected one supported SidesList')
    chunk = matches[0]
    reader = reader_module.Reader(chunk.data)
    count = reader.read_i32()
    if not 1 <= count <= 16:
        raise ValueError('Invalid side count')
    sides = []
    for _ in range(count):
        sides.append(reader_module.read_dict(reader, names))
        count_buildings = reader.read_i32()
        if not 0 <= count_buildings <= 10000:
            raise ValueError('Invalid building count')
        for _ in range(count_buildings):
            reader.read_ascii(); reader.read_ascii()
            for _ in range(4): reader.read_f32()
            reader.read_u8(); reader.read_i32()
            if chunk.version >= 3:
                reader.read_ascii(); reader.read_i32()
                for _ in range(3): reader.read_u8()
    teams = reader.read_i32()
    if not 0 <= teams <= 10000:
        raise ValueError('Invalid team count')
    for _ in range(teams): reader_module.read_dict(reader, names)
    remaining = reader.data[reader.pos:]
    blocks = list(nested(reader_module.Reader(remaining), names))
    if len(blocks) != 1 or blocks[0][0] != 'PlayerScriptsList':
        raise ValueError('Expected one PlayerScriptsList')
    lists = list(nested(reader_module.Reader(blocks[0][2]), names))
    if len(lists) != len(sides) or any(kind != 'ScriptList' for kind, _, _ in lists):
        raise ValueError('Script list and side counts differ')
    return sides, [parse_list(reader_module, payload, names) for _, _, payload in lists], remaining


def follow_enable_chain(scripts, seeds):
    """Collect static ENABLE_SCRIPT references; this does not execute conditions."""
    index = {}
    for row in scripts:
        index.setdefault(row['name'], []).append(row)
    pending, visited, missing, result = list(seeds), set(), set(), []
    while pending:
        name = pending.pop(0)
        if name in visited:
            continue
        visited.add(name)
        matches = index.get(name, [])
        if len(matches) != 1:
            missing.add(name)
            continue
        row = matches[0]
        result.append(row)
        for action in row['actions'] + row['elseActions']:
            if action['name'] == 'ENABLE_SCRIPT':
                pending.extend(p['text'] for p in action['parameters']
                               if p['type'] == 2 and p.get('text'))
        if len(visited) > 100:
            raise ValueError('Script reference bound exceeded')
    return {'scripts': result, 'unresolvedOrAmbiguous': sorted(missing)}


def inspect():
    before = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in (MAP, SOURCE_REVIEW)}
    reader = map_reader(DONOR)
    sides, lists, remaining = sides_and_scripts(reader, MAP.read_bytes())
    prior = json.loads(SOURCE_REVIEW.read_text(encoding='utf-8'))
    if hashlib.sha256(remaining).hexdigest() != prior['mapMetadata']['playerScriptSha256']:
        raise ValueError('The mission script bytes differ from the earlier saved source review')
    terms = ('rank', 'science', 'skill', 'experience', 'xp', 'victory', 'defeat', 'lose', 'win')
    relevant = []
    unknown_expression_names = 0
    for side, scripts in zip(sides, lists):
        for script in scripts:
            expressions = script['actions'] + script['elseActions'] + [c for group in script['conditionsAny'] for c in group]
            unknown_expression_names += sum(expression['name'] is None for expression in expressions)
            index = ' '.join([script['name'], script['group'] or '', script['comment'],
                script['conditionComment'], script['actionComment']] + [str(e.get('name') or '') for e in expressions]
                + [p.get('text', '') for e in expressions for p in e['parameters']]).lower()
            if any(term in index for term in terms):
                relevant.append({'side': side.get('playerName'), **script})
    if any(hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest for path, digest in before.items()):
        raise ValueError('Inspected inputs changed')
    neutral = next((rows for side, rows in zip(sides, lists) if side.get('playerName') == ''), None)
    if neutral is None:
        raise ValueError('Neutral script list not found')
    chain = follow_enable_chain(neutral, ('Win_Loss_Enable - USA', 'END_Start_USA', 'Lose_END_Start_USA'))
    return {'schemaVersion': 1, 'kind': 'tank_mission_script_source_inspection',
        'inputSha256': before, 'scriptSha256': prior['mapMetadata']['playerScriptSha256'],
        'scriptCountsBySide': {side.get('playerName', str(index)): len(rows)
                               for index, (side, rows) in enumerate(zip(sides, lists))},
        'unnamedLegacyExpressions': unknown_expression_names, 'relevantScripts': relevant,
        'usaVictoryAndDefeatChain': chain,
        'missionOutcomeProved': False, 'independentXpProved': False, 'gameLaunched': False}


if __name__ == '__main__':
    print(json.dumps(inspect(), indent=2, sort_keys=True, allow_nan=False))
