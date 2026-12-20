"""Read native research menus and AP permissions without granting or accepting any.

The explicit source-tools directory supplies the existing read-only INI parsers.
No install, gameplay, research grant, result rewriting or AP item creation occurs.
Output is an inspection report, not a qualified counter catalogue.
"""
from __future__ import annotations
import argparse
from collections import defaultdict
import hashlib
import importlib
import json
from pathlib import Path
import sys

from archipelago_build_foundry import load_compiler, read
from archipelago_expand_group_templates import parse_archipelago_ini

REPO = Path(__file__).resolve().parents[1]
SIDES = {'America': ('USA', 'Base'), 'China': ('China', 'Base'), 'GLA': ('GLA', 'Base'),
    'AmericaAirForceGeneral': ('USA', 'Air Force'), 'AmericaLaserGeneral': ('USA', 'Laser'),
    'AmericaSuperWeaponGeneral': ('USA', 'Superweapon'), 'ChinaTankGeneral': ('China', 'Tank'),
    'ChinaNukeGeneral': ('China', 'Nuke'), 'ChinaInfantryGeneral': ('China', 'Infantry'),
    'GLAToxinGeneral': ('GLA', 'Toxin'), 'GLADemolitionGeneral': ('GLA', 'Demolition'),
    'GLAStealthGeneral': ('GLA', 'Stealth')}


def audit(blocks, definitions, groups, always, item_bindings, *, object_text, sections, values, names):
    load_compiler()
    membership = defaultdict(set)
    for group in groups:
        for name in group.get('templates', []): membership[name].add(group['name'])
    starting = set(always.get('units', []) + always.get('buildings', []))
    prefixes = ('AirF_', 'Lazr_', 'SupW_', 'Tank_', 'Nuke_', 'Infa_', 'Demo_', 'Slth_', 'Chem_', 'Toxin_')
    def unlock(name):
        base = next((name[len(p):] for p in prefixes if name.startswith(p)), name)
        if name in starting or base in starting: return {'all': []}
        choices = sorted(membership.get(name) or membership.get(base) or [])
        choices = ['Shared_SupplyCenters' if n == 'Shared_SupplyCentersStashes' else n for n in choices]
        return {'any': [{'item': n} for n in choices]} if choices else {'unresolved': 'No AP permission: ' + name}
    def requirements(name, seen=()):
        if name not in blocks or name in seen: return {'unresolved': 'Missing/cyclic native prerequisite: ' + name}
        body = object_text(name, blocks)
        result = [unlock(name)]
        for _, prereq in sections(body, 'Prerequisites'):
            for entry in values(prereq, 'Object'):
                result.append({'any': [requirements(n, (*seen, name)) for n in entry.split()]})
            for entry in values(prereq, 'Science'):
                result.append({'any': [{'science': n} for n in entry.split()]})
        return {'all': result}
    source = importlib.import_module('_foundry_offline.foundry_source')
    producers = []
    for producer in sorted(blocks):
        obj = object_text(producer, blocks)
        # Later CommandSetUpgrade menus are not initial research permissions.
        # Parse modules once per object, not once per upgrade/field.
        direct = obj
        for _, module in sections(obj, 'Behavior'):
            direct = direct.replace(module, '')
        side, sets = values(direct, 'Side'), values(direct, 'CommandSet')
        if len(side) == 1 and side[0] in SIDES and len(sets) == 1:
            producers.append((producer, obj, side[0], sets[0]))
    output = []
    for name in sorted(names):
        definition = definitions.get(('Upgrade', name))
        if not definition:
            output.append({'upgrade': name, 'paths': [], 'gaps': ['No native Upgrade definition']})
            continue
        body = definition['body']
        kind = (values(body, 'Type') or ['PLAYER'])[-1]  # Native UpgradeTemplate constructor defaults to PLAYER.
        buttons = {key: d for (k,key),d in definitions.items() if k == 'CommandButton'
                   and values(d['body'], 'Upgrade') == [name]
                   and values(d['body'], 'Command') == [kind + '_UPGRADE']}
        paths = []
        for producer, obj, side, command_set_name in producers:
            if kind == 'PLAYER' and 'STRUCTURE' not in ' '.join(values(obj, 'KindOf')).split(): continue
            command_set = definitions.get(('CommandSet', command_set_name), {})
            commands = [line.partition(';')[0].partition('=')[2].strip()
                        for line in command_set.get('body', '').splitlines() if '=' in line.partition(';')[0]]
            for command in sorted(set(commands) & buttons.keys()):
                button = buttons[command]
                terms = [unlock(name), requirements(producer)]
                for line in values(button['body'], 'Science'):
                    terms.append({'any': [{'science': n} for n in line.split()]})
                for line in values(button['body'], 'NeededUpgrade'):
                    terms.append({'unresolved': 'Additional research required: ' + line})
                requirement = {'all': terms}
                faction, general = SIDES[side]
                available = source.build_expression_met(requirement, lambda item, _: item in item_bindings,
                    1, source.Route(faction, general, native_science_has=lambda _: True), set())
                paths.append({'faction': faction, 'general': general, 'producer': producer, 'commandSet': command_set_name,
                    'command': command, 'requirements': requirement, 'startingItemIds': [],
                    'deliverySupported': available,
                    'sourceRefs': sorted({definition['source'], button['source'], command_set.get('source', '')})})
        groups_for_upgrade = sorted(membership.get(name) or [])
        gaps = []
        if not groups_for_upgrade: gaps.append('No AP unlock group contains this exact upgrade')
        elif not any(g in item_bindings for g in groups_for_upgrade): gaps.append('AP group has no supported delivery binding: ' + ', '.join(groups_for_upgrade))
        if not paths: gaps.append('No exact native research menu path observed')
        if paths and not any(p['deliverySupported'] for p in paths): gaps.append('No fully supported AP permission/building prerequisite path')
        output.append({'upgrade': name, 'type': kind, 'nativeCost': (values(body, 'BuildCost') or [None])[-1],
                       'permissionGroups': groups_for_upgrade, 'paths': paths, 'gaps': gaps})
    return {'schemaVersion': 1, 'kind': 'generalsap_research_availability_audit', 'research': output,
            'counterAdmission': False, 'researchGranted': False, 'combatQualified': False,
            'limits': ['Menu paths are not evidence that an upgrade affects a specific combat configuration.',
                       'Permissions do not grant completed research or prove its cost fits a recorded army budget.',
                       'Salvage and special orders require separate acquisition/evidence rules.']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source-tools', 'runtime', 'out'): parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists(): raise ValueError('Refusing to replace any previous report')
    # These existing pure loaders read the lab source layers; no main/install function is called.
    sys.path.insert(0, str(args.source_tools.resolve()))
    from archipelago_resolve_combat_attackers import definitions
    from archipelago_audit_combat_identities import load_runtime_blocks
    from combat_lab_source_rules import object_text, sections, values
    compiler = load_compiler()
    loadouts = importlib.import_module('_foundry_offline.foundry_loadouts')
    blocks, _ = load_runtime_blocks(args.runtime)
    report = audit(blocks, definitions(args.runtime), parse_archipelago_ini(REPO / 'Data/INI/Archipelago.ini'),
        read(args.source_tools.parent / 'Data/Archipelago/always_unlocked.json'), compiler.ITEM_BINDINGS,
        object_text=object_text, sections=sections, values=values, names=loadouts.UPGRADES)
    inputs = [args.runtime / 'INIZH.big', REPO / 'Data/INI/Archipelago.ini',
              args.source_tools.parent / 'Data/Archipelago/always_unlocked.json',
              REPO / 'GeneralsMD/Code/GameEngine/Source/Common/System/Upgrade.cpp',
              *[args.source_tools / n for n in ('archipelago_resolve_combat_attackers.py',
                  'archipelago_audit_combat_identities.py', 'combat_lab_source_rules.py')]]
    inputs += sorted((args.runtime / 'Data/INI').rglob('*.ini'))
    report['inputHashes'] = {str(p.resolve()): hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}
    report['sourceLayers'] = 'Existing lab source loaders: INIZH.big plus loose definitions; not a retail PatchINI requalification.'
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / 'research-audit.json').write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
    lines = ['Native menu/AP permission audit only. No counter accepted and no research granted.']
    lines += [r['upgrade'] + ': ' + ('; '.join(r['gaps']) or 'Observed supported permission path; combat qualification still required.') for r in report['research']]
    (args.out / 'report.txt').write_text('\n'.join(lines) + '\n')
    print('\n'.join(lines))


if __name__ == '__main__': main()
