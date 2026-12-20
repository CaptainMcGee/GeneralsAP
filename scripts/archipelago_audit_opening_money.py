"""Read pinned retail definitions without launching, extracting or changing them."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import re

from archipelago_build_foundry import REPO, load_compiler
from archipelago_generate_shared_units import inspect, clean, digest
from archipelago_integration_snapshot import sha


def field(body, name):
    values = re.findall(r'^[ \t]*'+re.escape(name)+r'[ \t]*=[ \t]*([^;\n]+)', body, re.M | re.I)
    return values[-1].strip() if values else None


def prerequisites(body):
    blocks = re.findall(r'^[ \t]*Prerequisites[ \t]*\n(.*?)^[ \t]*End[ \t]*(?:;[^\n]*)?$',
        body, re.M | re.S | re.I)
    if not blocks:
        return []
    lines = [line.strip() for line in clean(blocks[-1]).splitlines() if line.strip()]
    if any(not re.fullmatch(r'Object = \w+', line) for line in lines):
        raise ValueError('Unresolved non-building or alternative economy prerequisite')
    return [line.split(' = ')[1] for line in lines]


def audit(root, sources=None, ap_ini=None):
    load_compiler()
    from _foundry_offline.economy_openings import STARTS
    objects, menus, buttons, pins, duplicates, players = sources or inspect(root)
    ap_ini = ap_ini if ap_ini is not None else (REPO/'Data/INI/Archipelago.ini').read_text()
    base = re.search(r'^AlwaysUnlocked\s*\n(.*?)^End', ap_ini, re.M | re.S)
    if not base:
        raise ValueError('Missing native baseline permissions')
    free_units = set((field(base[1], 'Units') or '').split())
    free_buildings = set((field(base[1], 'Buildings') or '').split())
    rows = []
    for row in STARTS:
        labels = [row.command_center, row.builder, row.supply, row.free_collector]
        if row.power:
            labels.append(row.power)
        if any(name not in objects or name in duplicates for name in labels):
            raise ValueError('Missing/layered economy definition: '+row.general)
        player = players.get(row.player_template, '')
        if (field(player, 'StartingBuilding') != row.command_center
                or field(player, 'StartingUnit0') != row.builder
                or re.search(r'^[ \t]*(?:ProductionCostChange\w*|StartingUnit[1-9])\b', player, re.M | re.I)):
            raise ValueError('Unresolved starting kit or player price modifier: '+row.general)
        if row.builder not in free_units or not set([row.command_center, row.supply] +
                ([row.power] if row.power else [])).issubset(free_buildings):
            raise ValueError('Economy start requires an unmodeled AP permission: '+row.general)
        # The spawned Air Force collector has a different retail template from
        # the ordinary Chinook purchase. Do not substitute the purchase label.
        flags = set((field(objects[row.free_collector], 'KindOf') or '').split())
        if 'HARVESTER' not in flags:
            raise ValueError('Free collector is not a harvester: '+row.general)
        if 'DOZER' not in (field(objects[row.builder], 'KindOf') or '').split():
            raise ValueError('Starting unit cannot build: '+row.general)
        # Workers have later fake-building menus; the initial root field is
        # needed, not the last nested CommandSetUpgrade value.
        builder_menu = re.search(r'^[ \t]*CommandSet[ \t]*=[ \t]*(\w+)', objects[row.builder], re.M)[1]
        if builder_menu not in menus:
            raise ValueError('Missing builder menu: '+row.general)
        targets = set()
        for name in re.findall(r'^[ \t]*\d+[ \t]*=[ \t]*(\w+)', menus[builder_menu], re.M):
            if name not in buttons:
                raise ValueError('Missing builder button: '+name)
            if field(buttons[name], 'Command') == 'DOZER_CONSTRUCT':
                targets.add(field(buttons[name], 'Object'))
        costs = [(row.supply, row.supply_cost)] + ([(row.power, row.power_cost)] if row.power else [])
        if any(name not in targets or field(objects[name], 'BuildCost') != str(cost) for name, cost in costs):
            raise ValueError('Changed economy price or unavailable build target: '+row.general)
        if prerequisites(objects[row.supply]) != ([row.power] if row.power else []):
            raise ValueError('Unresolved supply prerequisites: '+row.general)
        if row.power and (prerequisites(objects[row.power]) or
                int(field(objects[row.power], 'EnergyProduction')) + int(field(objects[row.supply], 'EnergyProduction')) <= 0):
            raise ValueError('Unresolved power availability: '+row.general)
        spawns = re.findall(r'^[ \t]*Behavior[ \t]*=[ \t]*SpawnBehavior\b[^\n]*\n(.*?)^[ \t]*End[ \t]*(?:;[^\n]*)?$',
            objects[row.supply], re.M | re.S | re.I)
        if (len(spawns) != 1 or field(spawns[0], 'SpawnNumber') != '1'
                or field(spawns[0], 'SpawnTemplateName') != row.free_collector
                or (field(spawns[0], 'OneShot') or '').lower() != 'yes'):
            raise ValueError('Unresolved free collector: '+row.general)
        rows.append({**asdict(row), 'minimumCash': row.minimum_cash,
            'definitionHashes': {name: digest(clean(objects[name])) for name in sorted(set(labels))},
            'playerTemplateHash': digest(clean(player))})
    pins = {'retail/'+name: value for name, value in pins.items()}
    for name in ('Data/INI/Archipelago.ini',
            'GeneralsMD/Code/GameEngine/Source/GameLogic/System/GameLogic.cpp',
            'GeneralsMD/Code/GameEngine/Source/GameLogic/Object/Behavior/SpawnBehavior.cpp',
            'GeneralsMD/Code/GameEngine/Source/Common/Thing/ThingTemplate.cpp'):
        pins['integration/'+name] = sha(REPO/name)
    return {'schemaVersion': 1, 'kind': 'generalsap_economy_affordability_audit',
        'starts': rows, 'sourceHashes': pins, 'missionOpeningsQualified': 0,
        'limitations': ['Assumes the native Command Center and builder successfully spawn',
            'Does not prove safe supply placement, pathing, income, survival, Hold/Win or camp access'],
        'mutatedInputs': False, 'launchedGame': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game-root', required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.game_root), indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
