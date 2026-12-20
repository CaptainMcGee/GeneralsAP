"""Read Tank Challenge identities and teams. Never change or execute map content."""
import hashlib
import importlib.util
from pathlib import Path
import re
import sys

from wnd_workbench import parse_big_index
from archipelago_integration_snapshot import sha


def map_reader(donor):
    path = donor / 'scripts/archipelago_generate_combat_lab_map.py'
    spec = importlib.util.spec_from_file_location('_tank_offline_map_reader', path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def archive_member(archive, member):
    matches = [(offset, size) for name, offset, size in parse_big_index(archive)
               if name.replace('\\', '/').lower() == member.lower()]
    if len(matches) != 1 or matches[0][1] > 64 * 1024 * 1024:
        raise ValueError('Missing, ambiguous or oversized archive member: ' + member)
    with archive.open('rb') as stream:
        stream.seek(matches[0][0])
        return stream.read(matches[0][1])


def campaign_mission(text, campaign_id, leaf):
    campaign = mission = None
    candidates = []
    challenge = False
    for raw in text.splitlines():
        line = raw.split(';', 1)[0].strip()
        if not line:
            continue
        parts = line.split(None, 1)
        key, value = parts[0].lower(), parts[1].strip() if len(parts) == 2 else ''
        if key == 'campaign':
            campaign, mission, challenge = value, None, False
        elif key == 'mission' and campaign:
            mission = value
        elif key == 'end':
            if mission is not None:
                mission = None
            else:
                campaign = None
        elif campaign == campaign_id and key == 'ischallengecampaign':
            challenge = value.lower() == 'yes'
        elif campaign == campaign_id and mission and key == 'map':
            if Path(value.replace('\\', '/')).stem.lower() == leaf.lower():
                candidates.append({'campaign': campaign, 'mission': mission, 'map': value,
                                   'isChallengeCampaign': challenge})
    if len(candidates) != 1 or not candidates[0]['isChallengeCampaign']:
        raise ValueError('Requested map is not uniquely in this Challenge campaign')
    return candidates[0]


def persona(text, template):
    matches = []
    for block in re.finditer(r'\b(GeneralPersona\d+)\s*\n(.*?)\bEND\b', text, re.S | re.I):
        fields = dict(re.findall(r'^\s*(\w+)\s*=\s*([^;\r\n]+)', block[2], re.M))
        if fields.get('PlayerTemplate', '').strip() == template:
            matches.append({'persona': block[1], 'template': template, 'campaign': fields['Campaign'].strip()})
    if len(matches) != 1:
        raise ValueError('Missing or ambiguous Challenge persona')
    return matches[0]


def side_metadata(reader_module, raw):
    data = reader_module.parse_map(reader_module.decompress_ear(raw))
    chunks = [chunk for chunk in data.chunks if chunk.name == 'SidesList']
    if len(chunks) != 1 or chunks[0].version not in (2, 3):
        raise ValueError('Unsupported or ambiguous SidesList')
    chunk = chunks[0]
    stream = reader_module.Reader(chunk.data)
    _, names = reader_module.toc_maps(data.toc)
    count = stream.read_i32()
    if not 1 <= count <= 16:
        raise ValueError('Invalid side count')
    sides, buildings = [], []
    for index in range(count):
        sides.append({'index': index, 'properties': reader_module.read_dict(stream, names)})
        count_buildings = stream.read_i32()
        if not 0 <= count_buildings <= 10000:
            raise ValueError('Invalid building count')
        for _ in range(count_buildings):
            row = {'ownerIndex': index, 'name': stream.read_ascii(), 'template': stream.read_ascii(),
                   'x': stream.read_f32(), 'y': stream.read_f32(), 'z': stream.read_f32(),
                   'angle': stream.read_f32(), 'initiallyBuilt': bool(stream.read_u8()),
                   'rebuilds': stream.read_i32()}
            if chunk.version >= 3:
                row.update(script=stream.read_ascii(), health=stream.read_i32(), whiner=bool(stream.read_u8()),
                           unsellable=bool(stream.read_u8()), repairable=bool(stream.read_u8()))
            buildings.append(row)
    team_count = stream.read_i32()
    if not 0 <= team_count <= 10000:
        raise ValueError('Invalid team count')
    teams = [reader_module.read_dict(stream, names) for _ in range(team_count)]
    remaining = chunk.data[stream.pos:]
    return {'sides': sides, 'teams': teams, 'buildings': buildings,
            'unparsedPlayerScriptBytes': len(remaining), 'playerScriptSha256': hashlib.sha256(remaining).hexdigest(),
            'scriptSemanticsVerified': False}


def resolve_teams(metadata):
    human = [s for s in metadata['sides'] if s['properties'].get('playerName') == 'ThePlayer']
    enemy = [s for s in metadata['sides'] if s['properties'].get('playerFaction') == 'FactionChinaTankGeneral']
    if len(human) != 1 or len(enemy) != 1:
        raise ValueError('Expected one ThePlayer and one Tank General side')
    h, e = human[0]['properties'], enemy[0]['properties']
    if e['playerName'] not in h.get('playerEnemies', '').split() or h['playerName'] not in e.get('playerEnemies', '').split():
        raise ValueError('Expected explicit mutual enemies')
    return {'humanMapName': h['playerName'], 'humanMapFaction': h.get('playerFaction'),
            'enemyMapName': e['playerName'], 'enemyFaction': e['playerFaction'],
            'humanEnemies': h['playerEnemies'], 'enemyEnemies': e['playerEnemies'],
            'enemyDefaultTeamCandidates': [t for t in metadata['teams'] if t.get('teamOwner') == e['playerName']],
            'runtimeOwnerVerified': False}


def launch_review(general, starters, mission):
    if type(general) is not int or general not in starters or general != 0:
        raise ValueError('This bounded Tank check uses the selected Air Force route (AP index 0)')
    if not mission.get('isChallengeCampaign') or Path(mission['map'].replace('\\', '/')).stem != 'GC_TankGeneral':
        raise ValueError('Wrong Challenge mission')
    return {'authorized': False, 'executableMayBeRun': False, 'playerGeneralApIndex': general,
            'playerTemplate': 'FactionAmericaAirForceGeneral', 'mission': mission,
            'proposedArguments': ['-win', '-userDataDir', '.\\UserData\\', '-file', mission['map'], '-apSmokeChallenge', '0'],
            'constraints': ['Fresh foreground authorization and reviewed launcher required; current native permit remains blocked.',
                            'No direct -file-only launch, Tank-vs-Tank self-match, hidden/headless workaround or old smoke runner.',
                            'No automatic completion, lab settings, free resources, forced power or army orders.'],
            'optionalDumpFlagNames': ['Enable-Runtime-Smoke.flag', 'Runtime-Smoke-DumpSpawned.flag'],
            'forbiddenFiles': ['Runtime-Smoke-Complete.json', 'Bridge-Outbound.json', 'CombatLab.ini', 'UnlockableChecksDemo.ini'],
            'flagFilesCreated': False}


def inspect_mission(repo, donor, map_path):
    retail = donor / 'build/win32-vcpkg-playtest/GeneralsMD/Release'
    ini, maps = retail / 'INIZH.big', retail / 'MapsZH.big'
    inputs = [ini, maps, map_path, Path(__file__), donor / 'scripts/archipelago_generate_combat_lab_map.py',
              repo / 'GeneralsMD/Code/GameEngine/Source/Common/GameEngine.cpp',
              repo / 'GeneralsMD/Code/GameEngine/Source/Common/CommandLine.cpp',
              repo / 'GeneralsMD/Code/GameEngine/Source/GameLogic/UnlockableCheckSpawner.cpp',
              repo / 'Core/GameEngine/Source/GameClient/GUI/ChallengeGenerals.cpp']
    before = {str(p.resolve()): sha(p) for p in inputs}
    reader = map_reader(donor)
    source = map_path.read_bytes()
    archived = archive_member(maps, 'Maps/GC_TankGeneral/GC_TankGeneral.map')
    if reader.decompress_ear(source) != reader.decompress_ear(archived):
        raise ValueError('Editor Tank map differs from the existing retail map; do not guess mission setup')
    challenge_bytes = archive_member(ini, 'Data/INI/ChallengeMode.ini')
    player = persona(challenge_bytes.decode('latin1'), 'FactionAmericaAirForceGeneral')
    mission = campaign_mission(archive_member(ini, 'Data/INI/Campaign.ini').decode('latin1'), player['campaign'], 'GC_TankGeneral')
    metadata = side_metadata(reader, source)
    teams = resolve_teams(metadata)
    player_text = archive_member(ini, 'Data/INI/PlayerTemplate.ini').decode('latin1')
    block = re.search(r'^PlayerTemplate[ \t]+FactionAmericaAirForceGeneral\b(.*?)^End\b', player_text, re.M | re.S)
    if not block:
        raise ValueError('Air Force starting template missing')
    starts = dict(re.findall(r'^\s*(StartingBuilding|StartingUnit\d+|StartMoney)\s*=\s*([^;\r\n]+)', block[1], re.M))
    companion = [name for name, _, _ in parse_big_index(maps)
                 if name.lower().startswith('maps/gc_tankgeneral/') and not name.lower().endswith('.map')]
    if any(sha(Path(p)) != digest for p, digest in before.items()):
        raise ValueError('Mission inspection source changed')
    return {'schemaVersion': 1, 'kind': 'generalsap_tank_mission_source_review', 'inputHashes': before,
            'playerPersona': player, 'mission': mission, 'teams': teams, 'mapMetadata': metadata,
            'nativeStartingTemplate': {key: value.strip() for key, value in starts.items()},
            'retailMapEquivalent': True, 'mapCompanionEntries': companion,
            'challengeModeSha256': hashlib.sha256(challenge_bytes).hexdigest(),
            'launchReview': launch_review(0, (0, 3, 6), mission), 'gameLaunched': False}, challenge_bytes


if __name__ == '__main__':
    import argparse
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('donor', 'map', 'out'):
        parser.add_argument('--' + name, required=True, type=Path)
    args = parser.parse_args()
    if args.out.exists():
        raise ValueError('Output must be new')
    result, _ = inspect_mission(Path(__file__).resolve().parents[1], args.donor, args.map)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2, sort_keys=True)
    print(json.dumps({'mission': result['mission'], 'human': result['teams']['humanMapName'],
                      'enemy': result['teams']['enemyMapName'], 'starts': result['nativeStartingTemplate']}))
