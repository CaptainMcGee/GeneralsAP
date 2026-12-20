"""Conservative shared permissions from pinned retail definitions; no game execution."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import sys

from archipelago_build_foundry import REPO, read
from test_archipelago_general_sources import ARCHIVE_HASHES
from wnd_workbench import parse_big_index


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def blocks(text, kind):
    return dict(re.findall(r'^'+kind+r'[ \t]+(\w+)[^\n]*\n(.*?)^End[ \t]*(?:;[^\n]*)?$',
                           text.replace('\r', ''), re.M | re.S | re.I))


def clean(body):
    return '\n'.join(' '.join(line.split(';', 1)[0].split()) for line in body.splitlines()
                     if line.split(';', 1)[0].strip())


def signature(body, sets, buttons):
    # Purchase price, timing and prerequisite buildings stay native and route-
    # specific. Everything else (including appearance) must match exactly.
    body = re.sub(r'^\s*Prerequisites\s*\n.*?^\s*End\s*(?:;[^\n]*)?$', '', body, flags=re.M | re.S | re.I)
    body = re.sub(r'^\s*(?:Side|BuildCost|BuildTime)\s*=.*$', '', body, flags=re.M | re.I)
    def menu(match):
        name = match[1]
        if name not in sets:
            raise ValueError('Missing command set: '+name)
        def button(m):
            if m[2] not in buttons:
                raise ValueError('Missing command button: '+m[2])
            return m[1]+'='+clean(buttons[m[2]])
        return 'CommandSet = '+re.sub(r'^\s*(\d+)\s*=\s*(\w+)\s*(?:;[^\n]*)?$', button,
                                      sets[name], flags=re.M)
    body = re.sub(r'^\s*CommandSet\s*=\s*(\w+)\s*(?:;[^\n]*)?$', menu, body, flags=re.M | re.I)
    return digest(clean(body))


def inspect(root):
    objects, sets, buttons, pins, duplicates, players = {}, {}, {}, {}, set(), {}
    def merge(name, text):
        key = name.replace('\\', '/').lower()
        if '/object/' in key:
            for label, body in blocks(text, 'Object').items():
                if label in objects: duplicates.add(label)
                objects[label] = body
        elif key.endswith('/commandset.ini'): sets.update(blocks(text, 'CommandSet'))
        elif key.endswith('/commandbutton.ini'): buttons.update(blocks(text, 'CommandButton'))
        elif key.endswith('/playertemplate.ini'): players.update(blocks(text, 'PlayerTemplate'))
    for filename, expected in ARCHIVE_HASHES.items():
        path = root/filename; raw = path.read_bytes()
        pins[filename] = hashlib.sha256(raw).hexdigest()
        if pins[filename] != expected: raise ValueError('Unqualified retail archive: '+filename)
        for name, offset, size in parse_big_index(path):
            if name.lower().endswith('.ini'):
                merge(name, raw[offset:offset+size].decode('cp1252'))
    loose = list((root/'Data/INI/Object').rglob('*.ini'))
    loose += [root/'Data/INI'/name for name in ('CommandSet.ini', 'CommandButton.ini','PlayerTemplate.ini')]
    for path in sorted(loose):
        if path.is_file():
            name = path.relative_to(root).as_posix(); raw = path.read_bytes()
            pins[name] = hashlib.sha256(raw).hexdigest(); merge(name, raw.decode('cp1252'))
    return objects, sets, buttons, pins, duplicates, players


def catalog(units, sources, previous=None):
    objects, sets, buttons, pins, duplicates, players = sources
    sides=('AmericaAirForceGeneral','AmericaLaserGeneral','AmericaSuperWeaponGeneral','ChinaTankGeneral',
           'ChinaInfantryGeneral','ChinaNukeGeneral','GLAToxinGeneral','GLADemolitionGeneral','GLAStealthGeneral')
    buckets, audit = defaultdict(list), {}
    for row in units:
        label = row[2]
        player = players.get('Faction'+sides[row[3]])
        if label not in objects or label in duplicates or player is None:
            # Reskins and layered overrides require a deeper proof, not a guess.
            pin = 'separate:'+label
            reason = 'Unresolved inherited/layered definition; kept separate'
        else:
            ranks = dict(re.findall(r'^\s*ProductionVeterancyLevel\s*=\s*(\w+)\s+(\w+)', player, re.M|re.I))
            sciences = re.findall(r'^\s*IntrinsicSciences\s*=\s*([^;\n]+)', player, re.M|re.I)
            pin = digest([signature(objects[label], sets, buttons),ranks.get(label,'REGULAR'),[s.split() for s in sciences]])
            reason = 'All native fields and command-button definitions match except route, purchase price/time'
        audit[label] = {'signature': pin, 'reason': reason}
        buckets[pin].append(row)
    old = previous or {'schemaVersion': 1, 'reserved': {}}
    if old.get('schemaVersion') != 1: raise ValueError('Unknown shared registry')
    reserved = dict(old['reserved'])
    if any(type(n) is not int or not 270120000 <= n < 270130000 for n in reserved.values()) or len(set(reserved.values())) != len(reserved):
        raise ValueError('Invalid shared item ID registry')
    entries = []
    for rows in sorted(buckets.values(), key=lambda rows: min(r[0] for r in rows)):
        rows = sorted(rows)
        # Stable membership, not display name, determines an item. Changed
        # equivalence reserves the former ID rather than reinterpreting receipts.
        key = 'shared.'+digest([r[0] for r in rows])[:24]
        if key not in reserved: reserved[key] = max([270119999, *reserved.values()])+1
        if reserved[key] >= 270130000: raise ValueError('Shared item range exhausted')
        names = [r[4].removeprefix('Unit: ') for r in rows]
        label = names[0].rsplit(' (', 1)[0] if len(rows)>1 else names[0]
        entries.append([key, reserved[key], 'Shared Unit: '+label, [r[0] for r in rows]])
    if len({r[2] for r in entries}) != len(entries): raise ValueError('Ambiguous shared item names')
    if len({r[0] for r in entries}) != len(entries) or len({r[1] for r in entries}) != len(entries):
        raise ValueError('Colliding shared item identities')
    body = {'schemaVersion': 1, 'entries': entries, 'retailHashes': pins,
            'exactRowsHash': digest(sorted(units)), 'audit': audit}
    return {'schemaVersion': 1, 'reserved': reserved}, body, digest(body)


def outputs(registry, body, pin):
    entries = body['entries']
    py = '# Generated by archipelago_generate_shared_units.py. Do not hand edit.\n'
    py += f'CATALOG_HASH = {pin!r}\nUNITS = (\n'+''.join('    '+repr(tuple(r))+',\n' for r in entries)+')\n'
    h = '// Generated by archipelago_generate_shared_units.py. Do not hand edit.\n#pragma once\n#include <string>\nnamespace APSharedCatalog {\n'
    h += f'static const char* const Hash="{pin}";\nstruct Entry{{const char* key;int itemId;const char* name;}};\nstatic const Entry Entries[]={{\n'
    h += ''.join('{'+','.join(json.dumps(v) for v in r[:3])+'},\n' for r in entries)+'};\n'
    h += 'struct Member{const char* exact;const char* shared;};\nstatic const Member Members[]={\n'
    h += ''.join('{'+json.dumps(exact)+','+json.dumps(r[0])+'},\n' for r in entries for exact in r[3])+'};\n'
    h += 'inline const Entry* find(const std::string& k){for(const auto& r:Entries)if(k==r.key)return &r;return nullptr;}\ninline const char* permission(const std::string& k){for(const auto& r:Members)if(k==r.exact)return r.shared;return "";}\n}\n'
    cs = '// Generated by archipelago_generate_shared_units.py. Do not hand edit.\nnamespace GeneralsAP.Bridge;\ninternal static class SharedCatalog {\n'
    cs += f'internal const string Hash="{pin}";\ninternal sealed record Entry(string Key,int ItemId,string Name,string[] Members);\ninternal static readonly Entry[] Entries={{\n'
    cs += ''.join('new('+','.join(json.dumps(v) for v in r[:3])+',new[]{'+','.join(json.dumps(v) for v in r[3])+'}),\n' for r in entries)+'};\n}\n'
    return {'Data/Archipelago/contracts/shared_units_registry.json': json.dumps(registry, indent=2)+'\n',
            'Data/Archipelago/contracts/shared_units_audit.json': json.dumps(body, indent=2)+'\n',
            'vendor/archipelago/overlay/worlds/generalszh/shared_unit_catalog.py': py,
            'GeneralsMD/Code/GameEngine/Include/GameLogic/APSharedCatalog.h': h,
            'tools/bridge/GeneralsAPBridge/SharedCatalog.g.cs': cs}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--game-root', type=Path, required=True); p.add_argument('--out', type=Path, required=True)
    p.add_argument('--registry', type=Path)
    a = p.parse_args(); out = a.out.resolve()
    if out.exists() or not out.is_relative_to(REPO/'build/archipelago'): raise ValueError('Fresh isolated output required')
    sys.path.insert(0, str(REPO/'vendor/archipelago/overlay/worlds/generalszh'))
    from individual_unit_catalog import UNITS
    registry, body, pin = catalog(UNITS, inspect(a.game_root), read(a.registry) if a.registry else None)
    out.mkdir()
    for name, value in outputs(registry, body, pin).items():
        path = out/name; path.parent.mkdir(parents=True, exist_ok=True); path.write_text(value, encoding='utf-8')
    print(json.dumps({'exactUnits':len(UNITS),'sharedItems':len(body['entries']),
        'merged': [r for r in body['entries'] if len(r[3])>1], 'catalogHash':pin}, indent=2))


if __name__ == '__main__': main()
