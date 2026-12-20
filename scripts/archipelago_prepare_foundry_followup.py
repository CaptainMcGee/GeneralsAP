"""Prepare approved camp substitutions and an item/counter audit without editing inputs."""
from copy import deepcopy
import argparse
import importlib
import json
from pathlib import Path

from archipelago_build_foundry import load_compiler, read


def propose_camps(source):
    compiler = load_compiler()
    compiler.validate_logic_foundry_source(source)
    proposed = deepcopy(source)
    camps = compiler.unique_index(proposed['clusters'], 'id')
    rules = compiler.unique_index(proposed['clusterAccessRules'], 'clusterId')
    enemies = compiler.unique_index(proposed['enemySpawnableUnits'], 'id')
    changes = []
    substitutions = (
        ('gla_rebel_yard_easy', 'spawn_GLAInfantryRebel', 'spawn_Toxin_GLAInfantryRebel',
         'Chem_GLAInfantryRebel', 'Toxin Rebels remain distinct; no health/damage nerf is applied.'),
        ('elite_air_hard', 'spawn_AmericaTankPaladin', 'spawn_Lazr_AmericaTankCrusader',
         'Lazr_AmericaTankCrusader', 'Laser Tanks are not ordinary Crusaders or Paladins.'),
    )
    for cid, old, new, template, note in substitutions:
        if cid not in camps or cid not in rules:
            raise ValueError('Expected example camp is missing: ' + cid)
        if new not in enemies:
            if new != 'spawn_Lazr_AmericaTankCrusader':
                raise ValueError('Expected distinct Toxin Rebel entry is missing')
            enemies[new] = {
                'id': new, 'label': 'Laser Tank', 'faction': 'USA', 'general': 'Laser',
                'engineTemplateIds': [template], 'variantPolicy': 'exception_variant',
                'variantNotes': note, 'spawnPools': ['hard'], 'defaultRole': 'core',
                'clusterWeaknessTagIds': ['anti_tank'], 'traits': ['tank_medium'],
                'sourceMetadata': 'Verified native Laser General build path in saved unitBuildRules.',
                'sourceRefs': ['unit_Lazr_AmericaTankCrusader'], 'schemaVersion': 2,
                'designNotes': 'Proposed camp substitution; existing camp weakness review is still required.',
            }
            proposed['enemySpawnableUnits'].append(enemies[new])
        changed = []
        for rows in (camps[cid]['enemyUnits'], rules[cid]['enemyUnits']):
            matches = [row for row in rows if row['enemyUnitId'] == old]
            if len(matches) != 1 or any(row['enemyUnitId'] == new for row in rows):
                raise ValueError('Ambiguous/already changed substitution in ' + cid)
            row = matches[0]
            # Keep the previous root keys reserved for the same camp positions.
            row['spawnEntryId'] = row.get('spawnEntryId', old)
            row['enemyUnitId'] = new
            if 'engineTemplateIds' in row:
                row['engineTemplateIds'] = [template]
            changed.append(row)
        if changed[0]['count'] != changed[1]['count']:
            raise ValueError('Authored count differs from access projection: ' + cid)
        camps[cid]['reviewState'] = 'needs_review'
        mission = next(m for m in proposed['missions'] if m['id'] == rules[cid]['missionId'])
        resolved = compiler.defender_template(proposed, mission, rules[cid], changed[1])
        if resolved != template:
            raise ValueError('Substitution did not resolve the exact approved unit: ' + cid)
        changes.append({'campId': cid, 'oldEnemyId': old, 'newEnemyId': new,
                        'engineTemplate': resolved, 'rootCount': changed[0]['count'],
                        'stableSpawnEntryId': changed[0]['spawnEntryId'], 'note': note,
                        'weaknessReviewRequired': True})
    compiler.validate_logic_foundry_source(proposed)
    return {
        'schemaVersion': 1, 'kind': 'generalsap_camp_proposal', 'status': 'draft_not_for_generation',
        'originalSourceHash': compiler.digest(source), 'proposedSourceHash': compiler.digest(proposed),
        'changes': changes, 'proposedSource': proposed,
        'remaining': ['Review old camp weakness claims after the substitutions',
                      'Choose positions with the separate cluster editor',
                      'Connect approved independent mission rules and promotion delivery',
                      'Collect only the missing compatible combat evidence after live authorization'],
    }


def item_connections(bundle, runtime_groups=None):
    compiler = load_compiler()
    compiler.validate_bundle(bundle)
    readiness = importlib.import_module('_foundry_offline.foundry_readiness')
    source = bundle['authoredSource']
    units = compiler.unique_index(source['unitBuildRules'], 'unitId')
    rows = []
    for unit in units.values():
        facts = unit['sourceBuildFacts']
        starting = set(facts['startingItemIds'])
        required = set(unit['allRequiredItemIds']) - starting
        if facts['alwaysUnlocked']:
            required -= set(unit.get('sourceUnlockGroupIds', []))
        alternatives = []
        for path in facts['paths']:
            atoms = list(readiness.requirement_atoms(path['requirements']))
            alternatives.append({
                'general': path['general'], 'producer': path['producer'],
                'requirements': deepcopy(path['requirements']),
                'separatePromotions': sorted({v for k, v in atoms if k == 'science'}),
                'unsupportedItems': sorted({v for k, v in atoms
                                            if k == 'item' and v not in starting and v not in compiler.ITEM_BINDINGS}),
                'unresolved': sorted({v for k, v in atoms if k == 'unresolved'}),
            })
        matches = [c for c in bundle['counters'] if compiler.unit_matches_counter(unit, c)]
        issues = compiler.unit_delivery_issues(unit)
        rows.append({'unitId': unit['unitId'], 'label': unit.get('displayName', unit['unitId']),
                     'general': unit.get('general'), 'engineLabels': unit['gameCodeLabels'],
                     'nativeBuildStatus': facts['status'], 'startingItemIds': sorted(starting),
                     'requiredItemBindings': [{'runtimeGroup': key, 'apName': compiler.ITEM_BINDINGS[key][0],
                                              'apId': compiler.ITEM_BINDINGS[key][1]}
                                             for key in sorted(required & compiler.ITEM_BINDINGS.keys())],
                     'unsupportedRequiredItems': sorted(required - compiler.ITEM_BINDINGS.keys()),
                     'nativeAlternatives': alternatives, 'deliveryIssues': issues,
                     'eligibleCounterIds': sorted(c['evidenceId'] for c in matches),
                     'hasCompatibleCounterEvidence': bool(matches),
                     'promotionAvailabilityStillRequired': any(a['separatePromotions'] for a in alternatives)})
    promotions = {}
    for row in rows:
        for path in row['nativeAlternatives']:
            for science in path['separatePromotions']:
                promotions.setdefault((units[row['unitId']]['faction'], path['general'], science), []).append(row['unitId'])
    return {'schemaVersion': 1, 'kind': 'generalsap_counter_item_audit', 'bundleHash': bundle['bundleHash'],
            'sourceHash': bundle['sourceHash'], 'unitCount': len(rows),
            'eligibleCounterCount': len(bundle['counters']), 'units': rows,
            'policy': 'Availability still needs real AP ownership on one usable general; this report grants nothing.',
            'unsupportedItemGroups': sorted({key for row in rows for key in row['unsupportedRequiredItems']}
                                             | {key for row in rows for path in row['nativeAlternatives']
                                                for key in path['unsupportedItems']}),
            'runtimeGroupInventory': [{'runtimeGroup': key, 'label': value.get('display_name', key),
                                       'hasAPBinding': key in compiler.ITEM_BINDINGS,
                                       'apBinding': list(compiler.ITEM_BINDINGS[key]) if key in compiler.ITEM_BINDINGS else None,
                                       'referencedUnitIds': sorted(row['unitId'] for row in rows
                                                                   if key in units[row['unitId']]['allRequiredItemIds']),
                                       'note': 'Unbound groups may be starting facts, helpers or future items; no ownership is inferred.'}
                                      for key, value in sorted((runtime_groups or {}).items())],
            'nativePromotionCatalog': [{'faction': faction, 'general': general, 'science': science,
                                        'referencedUnitIds': sorted(set(unit_ids)),
                                        'earnedAvailabilityImplemented': False,
                                        'shuffledDeliveryImplemented': False}
                                       for (faction, general, science), unit_ids in sorted(promotions.items())],
            'mutatedInputs': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True, type=Path)
    parser.add_argument('--bundle', required=True, type=Path)
    parser.add_argument('--groups', type=Path, help='Optional native groups.json for the complete runtime-group inventory')
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    source, bundle = read(args.source), read(args.bundle)
    compiler = load_compiler()
    if compiler.digest(source) != bundle.get('sourceHash'):
        raise ValueError('The bundle must refer to this exact saved source')
    proposal = propose_camps(source)
    connections = item_connections(bundle, read(args.groups) if args.groups else None)
    args.out.mkdir(parents=True, exist_ok=False)
    for name, value in (('camp-proposal.json', proposal), ('counter-item-connections.json', connections)):
        (args.out / name).write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + '\n', encoding='utf-8')
    lines = [f"{len(proposal['changes'])} approved substitutions prepared in a separate draft.",
             f"{connections['unitCount']} unit entries checked; {connections['eligibleCounterCount']} eligible counters in this bundle.",
             'No camp positions, mission requirements, item effects or combat answers have been invented.',
             'Unsupported groups: ' + ', '.join(connections['unsupportedItemGroups'])]
    (args.out / 'report.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
