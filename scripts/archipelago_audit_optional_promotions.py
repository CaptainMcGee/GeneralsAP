"""Audit selectable retail promotions without loading game, audio or network code."""
import argparse
import hashlib
import json
from pathlib import Path
import pprint
import re

from archipelago_tank_mission import archive_member
from archipelago_integration_snapshot import sha
from wnd_workbench import parse_big_index

REPO = Path(__file__).resolve().parents[1]
GENERALS = (
    ('air_force', 'Air Force', 'AmericaAirForceGeneral'),
    ('laser', 'Laser', 'AmericaLaserGeneral'),
    ('superweapon', 'Superweapons', 'AmericaSuperWeaponGeneral'),
    ('tank', 'Tank', 'ChinaTankGeneral'),
    ('infantry', 'Infantry', 'ChinaInfantryGeneral'),
    ('nuke', 'Nuke', 'ChinaNukeGeneral'),
    ('toxin', 'Toxin', 'GLAToxinGeneral'),
    ('demolition', 'Demolition', 'GLADemolitionGeneral'),
    ('stealth', 'Stealth', 'GLAStealthGeneral'),
)
NAMES = {
    'A10ThunderboltMissileStrike': 'A-10 Strike', 'Paradrop': 'Paratroopers',
    'ArtilleryBarrage': 'Artillery Barrage', 'CashHack': 'Cash Hack',
    'EmergencyRepair': 'Emergency Repair', 'RebelAmbush': 'Rebel Ambush',
    'CashBounty': 'Cash Bounty', 'TankParadrop': 'Tank Drop',
    'SpectreGunship': 'Spectre Gunship', 'ChinaCarpetBomb': 'Carpet Bomb',
    'CarpetBomb': 'Carpet Bomb', 'EMPPulse': 'EMP Pulse',
    'GPSScrambler': 'GPS Scrambler', 'SpyDrone': 'Spy Drone',
    'DaisyCutter': 'Daisy Cutter', 'LeafletDrop': 'Leaflet Drop',
    'ClusterMines': 'Cluster Mines', 'AnthraxBomb': 'Anthrax Bomb',
    'SneakAttack': 'Sneak Attack', 'Frenzy': 'Frenzy',
    'RedGuardTraining': 'Red Guard Training', 'BattlemasterTraining': 'Battlemaster Training',
    'ArtilleryTraining': 'Artillery Training', 'TechnicalTraining': 'Technical Training',
    'AirF_CarpetBomb': 'Carpet Bomb', 'SpectreGunshipSolo': 'Spectre Gunship',
    'InfantryParadrop': 'Infantry Drop',
}


def read_native_blocks(text, kind, duplicates):
    """Flat native INI fields assign in order; retain repeated assignments in audit."""
    result = {}
    pattern = re.compile(r'^\s*' + re.escape(kind) + r'\s+(\S+)\s*\n(.*?)^\s*End\s*$', re.M | re.S | re.I)
    for match in pattern.finditer(text):
        name, body = match.groups()
        if name in result:
            raise ValueError('Duplicate native block: ' + name)
        fields = {}
        for raw in body.splitlines():
            line = raw.split(';', 1)[0].strip()
            if '=' not in line:
                continue
            key, value = (v.strip() for v in line.split('=', 1))
            if key in fields:
                duplicates.append({'block': name, 'field': key, 'before': fields[key], 'after': value})
            fields[key] = value
        result[name] = fields
    return result


def native_definitions(retail):
    """Match private-runtime precedence: PatchINI, then INIZH. No default blocks."""
    archives = [retail / name for name in ('PatchINI.big', 'INIZH.big')]
    definitions, refs = {}, {}
    for leaf in ('science.ini', 'commandset.ini', 'commandbutton.ini', 'playertemplate.ini', 'specialpower.ini'):
        member = 'data/ini/' + leaf
        matches = [a for a in archives if any(n.replace('\\', '/').lower() == member
                   for n, _, _ in parse_big_index(a))]
        if not matches:
            raise ValueError('Missing retail definition: ' + member)
        data = archive_member(matches[0], member)
        definitions[leaf] = data.decode('latin1')
        refs[leaf] = {'archive': matches[0].name, 'archiveSha256': sha(matches[0]),
                     'member': member, 'sha256': hashlib.sha256(data).hexdigest()}
    return definitions, refs


def collect(retail):
    text, refs = native_definitions(retail)
    duplicates = []
    sciences = read_native_blocks(text['science.ini'], 'Science', duplicates)
    buttons = read_native_blocks(text['commandbutton.ini'], 'CommandButton', duplicates)
    sets = read_native_blocks(text['commandset.ini'], 'CommandSet', duplicates)
    players = read_native_blocks(text['playertemplate.ini'], 'PlayerTemplate', duplicates)
    powers = read_native_blocks(text['specialpower.ini'], 'SpecialPower', duplicates)
    rows, excluded, problems = [], [], []
    for general, label, side in GENERALS:
        player = players['Faction' + side]
        selectable = {}
        for rank in (1, 3, 8):
            command_set = player['PurchaseScienceCommandSetRank' + str(rank)]
            for button_name in sets[command_set].values():
                button = buttons[button_name]
                if button.get('Command') != 'PURCHASE_SCIENCE' or 'SCRIPT_ONLY' in button.get('Options', ''):
                    excluded.append({'general': general, 'button': button_name, 'reason': 'not_selectable'})
                    continue
                science = button.get('Science', '').split()
                if len(science) != 1 or science[0] not in sciences:
                    raise ValueError('Ambiguous purchase science: ' + button_name)
                s = science[0]
                if s in player.get('IntrinsicSciences', '').split() or s.startswith('SCIENCE_Rank'):
                    raise ValueError('Intrinsic/rank science entered purchase menu: ' + s)
                facts = sciences[s]
                if facts.get('IsGrantable', 'Yes').lower() != 'yes' or int(facts.get('SciencePurchasePointCost', '0')) < 1:
                    problems.append(general + '/' + s + ': not a normal grantable purchase')
                selectable[s] = {'button': button_name, 'commandSet': command_set,
                                 'prerequisites': facts.get('PrerequisiteSciences', '').split()}
        children, roots = {}, []
        for science, facts in selectable.items():
            parents = [s for s in facts['prerequisites'] if s in selectable]
            if len(parents) > 1:
                raise ValueError('Branched promotion prerequisites: ' + science)
            if parents:
                if parents[0] in children:
                    raise ValueError('Branching power family: ' + parents[0])
                children[parents[0]] = science
            else:
                roots.append(science)
        for root in sorted(roots):
            chain, current = [], root
            while current:
                if current in chain:
                    raise ValueError('Cyclic power family')
                chain.append(current)
                current = children.get(current)
            core = re.sub(r'\d+$', '', root.split('SCIENCE_', 1)[-1])
            pretty = NAMES.get(core, re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', core))
            uses = []
            for name, fields in powers.items():
                if set(fields.get('RequiredScience', '').split()) & set(chain):
                    uses.append({'kind': 'special_power', 'name': name})
            for name, fields in buttons.items():
                if fields.get('Command') != 'PURCHASE_SCIENCE' and set(fields.get('Science', '').split()) & set(chain):
                    uses.append({'kind': 'action_button', 'name': name})
            # Passive/unit consumers are witnessed separately by exact object INI lines.
            rows.append({'general': general, 'generalLabel': label, 'side': side,
                         'key': general + ':' + root, 'rootScience': root,
                         'sciences': chain, 'label': pretty, 'menu': [selectable[s] for s in chain],
                         'effectWitnesses': uses})
    referenced = {s for row in rows for s in row['sciences']}
    object_hits = {s: [] for s in referenced}
    for archive in (retail / 'PatchINI.big', retail / 'INIZH.big'):
        with archive.open('rb') as stream:
            for member, offset, size in parse_big_index(archive):
                key = member.replace('\\', '/').lower()
                if not key.startswith('data/ini/object/') or not key.endswith('.ini'):
                    continue
                stream.seek(offset)
                data = stream.read(size).decode('latin1')
                for number, raw in enumerate(data.splitlines(), 1):
                    line = raw.split(';', 1)[0].strip()
                    for science in set(re.findall(r'\b[A-Za-z_]*SCIENCE_[A-Za-z0-9_]+\b', line)) & referenced:
                        if len(object_hits[science]) < 8:
                            object_hits[science].append({'kind': 'object_reference', 'archive': archive.name,
                                'member': member, 'line': number, 'text': line})
    for row in rows:
        row['effectWitnesses'].extend(hit for s in row['sciences'] for hit in object_hits[s])
        if not row['effectWitnesses']:
            problems.append(row['key'] + ': missing native effect witness')
    return {'schemaVersion': 1, 'kind': 'optional_promotion_native_audit',
            'sources': refs, 'families': rows, 'excluded': excluded, 'blockers': problems,
            'repeatedNativeAssignments': duplicates,
            'runtimeVerified': False, 'gameLaunched': False}


def registry(audit, previous, legacy):
    if audit['blockers']:
        raise ValueError('Unsupported promotions: ' + '; '.join(audit['blockers']))
    old = {r['key']: r for r in previous.get('families', [])}
    used = ({r['id'] for r in old.values()} | {r.id for r in legacy}
            | {r['id'] for r in previous.get('reservedRetired', [])})
    by_legacy = {r.key: r for r in legacy}
    result = []
    next_id = 270101000
    for row in audit['families']:
        key = row['key']
        original = by_legacy.get(key)
        if original:
            item_id, item_name = original.id, original.item_name
        elif key in old:
            item_id, item_name = old[key]['id'], old[key]['itemName']
        else:
            while next_id in used:
                next_id += 1
            item_id = next_id
            used.add(item_id)
            item_name = ('Progressive ' if len(row['sciences']) > 1 else '') + row['label'] + ' (' + row['generalLabel'] + ')'
        if key in old and old[key]['sciences'] != row['sciences']:
            raise ValueError('Existing progressive family changed: ' + key)
        result.append({**row, 'id': item_id, 'itemName': item_name, 'legacy': bool(original)})
    if set(by_legacy) - {r['key'] for r in result}:
        raise ValueError('A legacy unit promotion is absent from actual selectable menus')
    retired = [r for key, r in old.items() if key not in {v['key'] for v in result}]
    return {'schemaVersion': 1, 'sources': audit['sources'], 'families': result,
            'reservedRetired': [*previous.get('reservedRetired', []), *retired]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--retail', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--write-registry', action='store_true')
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    audit = collect(args.retail)
    (args.out / 'audit.json').write_text(json.dumps(audit, indent=2) + '\n', encoding='utf-8')
    if args.write_registry:
        from archipelago_build_foundry import load_compiler
        import importlib
        load_compiler()
        legacy = importlib.import_module('_foundry_offline.promotions').PROMOTIONS
        target = REPO / 'Data/Archipelago/contracts/optional_promotions_registry.json'
        prior = json.loads(target.read_text()) if target.exists() else {}
        data = registry(audit, prior, legacy)
        target.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
        generated = REPO / 'vendor/archipelago/overlay/worlds/generalszh/optional_promotion_catalog.py'
        generated.write_text('# Generated from the pinned retail optional-promotion audit.\nCATALOG = '
                             + pprint.pformat(data, width=110, sort_dicts=True) + '\n', encoding='utf-8')
    print(json.dumps({'families': len(audit['families']), 'levels': sum(len(r['sciences']) for r in audit['families']),
                      'blockers': audit['blockers'], 'runtimeVerified': False}))


if __name__ == '__main__':
    main()
