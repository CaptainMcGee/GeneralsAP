"""Prepare/inspect the offline Tank proposal. No launch, server or GUI entry point."""
import argparse
from copy import deepcopy
import importlib
import json
import math
from pathlib import Path
import re

from archipelago_build_foundry import load_compiler, read, REPO
from archipelago_integration_snapshot import sha
from archipelago_prepare_placement_audit import parse_geometry, resolve_geometry
from archipelago_verify_offline_path import write_new
from wnd_workbench import parse_big_index

MEDIUM = 'rocket_tank_hold_medium'
EASY = 'tank_red_guard_easy'
HARD = 'tank_emperor_helix_hard'
SPECS = (
    (EASY, 'Red Guard Position', 'easy', 'none', ['anti_rifle_infantry'], [('spawn_ChinaInfantryRedguard', 8)]),
    (HARD, 'Emperor Air Reserve', 'hard', 'mission_win', ['anti_elite', 'anti_air'],
     [('spawn_Tank_ChinaTankEmperor', 4), ('spawn_ChinaVehicleHelix', 4)]),
)


def proposal(component):
    c = load_compiler()
    c.validate_bundle(component)
    if (len(component['camps']) != 1 or component['camps'][0]['clusterId'] != MEDIUM
            or len(component['camps'][0]['units']) != 6 or component['counters']):
        raise ValueError('Expected unchanged six-root Tank component without counter evidence')
    source = deepcopy(component['authoredSource'])
    if len(source['clusters']) != 1 or source['clusters'][0]['id'] != MEDIUM:
        raise ValueError('Expected the explicit Tank component, not the whole authored catalog')
    enemy_index = c.unique_index(source['enemySpawnableUnits'], 'id')
    for cid, label, tier, gate, tags, enemies in SPECS:
        members = []
        for eid, count in enemies:
            enemy = enemy_index[eid]
            if tier not in enemy['spawnPools']:
                raise ValueError('Enemy is not approved for this tier: ' + eid)
            members.append({'enemyUnitId': eid, 'count': count, 'role': 'core',
                            'engineTemplateIds': list(enemy['engineTemplateIds'])})
        cluster = deepcopy(source['clusters'][0])
        cluster.update(id=cid, label=label, tier=tier, gate=gate, regionId='placement_proposal_pending',
            enemyUnits=[{k: v for k, v in m.items() if k != 'engineTemplateIds'} for m in members],
            missionConditionIds=[], reviewState='needs_review', derivedWeaknesses=[],
            sourceOfTruthWeaknessTagIds=list(tags), designNotes='Untested Tank progression proposal; not approved combat evidence.')
        cluster['authoredRequirements'] = {'sourceOfTruth': 'authored', 'requiredWeaknessTagIds': list(tags),
            'overrideHistory': [], 'rationale': 'User-approved proposal composition; counters remain unqualified.'}
        rule = deepcopy(source['clusterAccessRules'][0])
        rule.update(clusterId=cid, label=label, tier=tier, gate=gate, enemyUnits=members,
                    authoredWeaknessTagIds=list(tags), missionConditionIds=[])
        rule['apRule'] = {'derivedWeaknessesAreMetadataOnly': True,
            'clusterLocalRule': 'Exact qualified counters on one usable general; optional powers never satisfy required logic.',
            'missionGateRule': 'None' if gate == 'none' else 'Independent mission Win on the same usable general.'}
        source['clusters'].append(cluster)
        source['clusterAccessRules'].append(rule)
    c.validate_logic_foundry_source(source)
    mission = next(m for m in source['missions'] if m['id'] == 'tank')
    roster = []
    registry = deepcopy(component['identityRegistry'])
    for rule in sorted(source['clusterAccessRules'], key=lambda r: r['clusterId']):
        roots = {}
        for enemy in rule['enemyUnits']:
            template = c.defender_template(source, mission, rule, enemy)
            for ordinal in range(1, enemy['count'] + 1):
                roots[enemy['enemyUnitId'] + '#' + str(ordinal)] = template
        identity = c.allocate(registry, rule['clusterId'], 'tank', roots)
        roster.append({'id': rule['clusterId'], 'label': rule['label'], 'tier': rule['tier'],
            'index': identity['index'], 'rootCount': len(roots),
            'roots': [{'rootId': key, 'template': template, 'unitIndex': identity['roots'][key]}
                      for key, template in sorted(roots.items(), key=lambda kv: identity['roots'][kv[0]])],
            'requirements': rule['authoredWeaknessTagIds'], 'gate': rule['gate'], 'reviewed': False})
    if sum(r['rootCount'] for r in roster) != 22:
        raise ValueError('Tank proposal must have exactly 22 roots')
    if registry['camps'][MEDIUM] != component['identityRegistry']['camps'][MEDIUM]:
        raise ValueError('Existing Medium identities changed')
    return source, roster, registry


def footprint_facts(retail, roster):
    database, pins, nonblocking = {}, {}, {}
    for name in ('INIZH.big', 'PatchINI.big'):
        archive = retail / name
        pins[str(archive.resolve())] = sha(archive)
        with archive.open('rb') as stream:
            for member, offset, length in parse_big_index(archive):
                key = member.replace('\\', '/').lower()
                if key.startswith('data/ini/object/') and key.endswith('.ini'):
                    stream.seek(offset)
                    text = stream.read(length).decode('latin1')
                    parse_geometry(text, name + ':' + member, database)
                    for match in re.finditer(r'^Object[ \t]+(\w+)[^\r\n]*\r?\n(.*?)^End[ \t]*\r?$', text, re.M | re.S):
                        obj, body = match.groups()
                        clean = '\n'.join(line.split(';', 1)[0] for line in body.splitlines())
                        if (re.search(r'^\s*EditorSorting\s*=\s*AUDIO\s*$', clean, re.M)
                                and re.search(r'^\s*SoundAmbient\s*=\s*\w+', clean, re.M)
                                and re.search(r'^\s*KindOf\s*=\s*IMMOBILE\s*$', clean, re.M)
                                and not re.search(r'^\s*(?:Geometry\w*|AdditionalGeometry|Behavior)\s*=', clean, re.M)):
                            nonblocking[obj] = {'reason': 'Native audio marker: no geometry or behavior, IMMOBILE only',
                                                'source': name + ':' + member}
                        elif obj in nonblocking:
                            del nonblocking[obj]
    result = {}
    for template in {r['template'] for camp in roster for r in camp['roots']}:
        fields = resolve_geometry(database, template)
        if not fields or fields.get('AdditionalGeometry'):
            raise ValueError('Unresolved full spawn footprint: ' + template)
        major = float(fields['GeometryMajorRadius'])
        minor = float(fields.get('GeometryMinorRadius', major))
        circle = math.hypot(major, minor) if fields['Geometry'].upper() == 'BOX' else major
        result[template] = {'fields': fields, 'radius': max(28, circle * .75, max(major, minor) * .9),
                            'nativeVerified': False, 'sources': database[template]['sources']}
    return result, pins, nonblocking


def prepare(component_path, geometry_path, retail, out):
    if out.exists() or not out.is_relative_to((REPO / 'build/archipelago').resolve()):
        raise ValueError('Preparation requires a NEW directory inside integration build/archipelago')
    component = read(component_path)
    source, roster, registry = proposal(component)
    footprints, pins, nonblocking = footprint_facts(retail, roster)
    geometry = read(geometry_path)
    if geometry['mapId'] != 'GC_TankGeneral':
        raise ValueError('Wrong map geometry')
    pins.update({str(p.resolve()): sha(p) for p in (component_path, geometry_path, Path(__file__))})
    for path, expected in geometry['inputHashes'].items():
        if sha(Path(path)) != expected:
            raise ValueError('Placement source changed: ' + path)
        pins[path] = expected
    out.mkdir(parents=True, exist_ok=False)
    for name, value in (('source.proposed.json', source), ('identity-registry.proposed.json', registry),
                        ('roster.json', roster), ('footprints.json', footprints), ('geometry.json', geometry),
                        ('nonblocking-markers.json', nonblocking)):
        write_new(out / name, value)
    write_new(out / 'manifest.json', {'schemaVersion': 1, 'kind': 'generalsap_tank_slice_proposal',
        'rootCount': 22, 'campCount': 3, 'existingMedium': component['camps'][0],
        'combatProfileHash': component['combatProfileHash'], 'combatProfile': component['combatProfile'],
        'inputHashes': pins, 'fixtureOnly': True, 'authoredLogicChanged': False,
        'launchAuthorized': False, 'productionSeedReady': False, 'placementReviewed': False,
        'files': {p.name: sha(p) for p in out.iterdir() if p.is_file()}})
    print('Prepared three proposed Tank camps, 22 stable roots; no evidence or launch permission granted.')


def compile_proposal(directory, *, reward_policy=None):
    c = load_compiler()
    manifest = verify(directory)
    survey = read(directory / 'placement-survey.json')
    if survey.get('completeStaticProposal') is not True:
        raise ValueError('Three statically suitable placement recommendations are not available')
    for path, expected in survey['inputHashes'].items():
        if sha(Path(path)) != expected:
            raise ValueError('Placement survey source changed: ' + path)
    roster = {camp['id']: camp for camp in read(directory / 'roster.json')}
    selected = {camp['id']: camp for camp in survey['selected']}
    if (set(selected) != set(roster) or len(survey['selected']) != 3
            or set(survey['placements']['camps']) != set(roster)):
        raise ValueError('Placement survey is incomplete or contains duplicate/unknown camps')
    for cid, camp in selected.items():
        placement = survey['placements']['camps'][cid]
        if (not all(camp.get(flag) is True for flag in ('sourceChecksPassed', 'sampledConnection', 'separated', 'bounds', 'nativeCenter'))
                or len(camp['desiredRoots']) != roster[cid]['rootCount']
                or any(not root['locallyStable'] or root['collisions'] for root in camp['desiredRoots'])
                or [{k: root[k] for k in ('rootId', 'template', 'unitIndex')} for root in camp['desiredRoots']] != roster[cid]['roots']
                or placement != {'mapKey': 'tank', 'center': {**camp['center'], 'radius': 225},
                                 'defendRadius': 375, 'maxChaseRadius': 500}):
            raise ValueError('Survey root geometry or unchanged camp boundaries failed: ' + cid)
    evidence_manifest = {'schemaVersion': 2, 'kind': 'combat_lab_experiment', 'fileHashes': {},
                         'settings': {'purpose': 'offline_component_no_fights'}}
    evidence_manifest['experimentId'] = c.digest(evidence_manifest)
    evidence = {'schemaVersion': 2, 'kind': 'combat_lab_evidence', 'manifest': evidence_manifest, 'recommendations': []}
    bundle, report = c.compile_content(read(directory / 'source.proposed.json'), evidence,
        survey['placements'], manifest['combatProfile'], read(directory / 'identity-registry.proposed.json'))
    if report['errors'] or report['rootCount'] != 22 or bundle['counters']:
        raise ValueError('Proposed component did not compile exactly: ' + str(report))
    if next(camp for camp in bundle['camps'] if camp['clusterId'] == MEDIUM) != manifest['existingMedium']:
        raise ValueError('Medium camp was modified')
    optional = importlib.import_module('_foundry_offline.optional_promotions')
    slot = c.build_seed_data(bundle, 'OFFLINE-TANK-SLICE-NOT-A-GENERATED-SEED', 'TankSliceReview',
        'tank-slice-not-live', starter_generals=(0, 3, 6), promotion_policy=optional.POLICY,
        upgrade_policy={'schemaVersion': 3, 'delivery': 'free'}, reward_policy=reward_policy)
    slot.update(fixtureOnly=True, runtimeCheckOnly=True, notForAPGeneration=True,
                placementReviewRequired=True, launchAuthorized=False)
    write_new(directory / 'content.proposed.json', bundle)
    write_new(directory / 'Seed-Slot-Data.fixture.json', slot)
    write_new(directory / 'compile-report.json', report)
    print('Compiled 22 proposed roots with the frozen profile; generation and gameplay remain unqualified.')


def verify(directory):
    manifest = read(directory / 'manifest.json')
    for path, expected in manifest['inputHashes'].items():
        if sha(Path(path)) != expected:
            raise ValueError('Protected slice input changed: ' + path)
    for name, expected in manifest['files'].items():
        if sha(directory / name) != expected:
            raise ValueError('Proposal file changed: ' + name)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('inspect', 'prepare', 'compile', 'verify', 'build', 'package'), nargs='?', default='inspect')
    parser.add_argument('--component', type=Path)
    parser.add_argument('--geometry', type=Path)
    parser.add_argument('--retail', type=Path)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--sdk', type=Path)
    parser.add_argument('--dependencies', type=Path)
    parser.add_argument('--checks', type=Path)
    parser.add_argument('--toolchain', type=Path)
    parser.add_argument('--candidate', type=Path)
    parser.add_argument('--bridge', type=Path)
    parser.add_argument('--proposal', type=Path)
    args = parser.parse_args()
    if args.action == 'inspect':
        load_compiler()
        optional = importlib.import_module('_foundry_offline.optional_promotions')
        print(json.dumps({'campCounts': [8, 6, 8], 'roots': 22, 'promotionFamilies': len(optional.PROMOTIONS),
            'mode': optional.MODE, 'launchAuthorized': False, 'productionSeedReady': False}))
    elif args.action == 'prepare':
        if not all((args.component, args.geometry, args.retail, args.out)):
            parser.error('prepare requires --component, --geometry, --retail and --out')
        prepare(args.component.resolve(), args.geometry.resolve(), args.retail.resolve(), args.out.resolve())
    elif args.out is None:
        parser.error('An explicit --out directory is required')
    elif args.action == 'compile':
        compile_proposal(args.out.resolve())
    elif args.action == 'build':
        if not args.sdk or not args.dependencies or not args.checks or not args.toolchain:
            parser.error('build requires --sdk, --dependencies, qualified --checks and --toolchain')
        from archipelago_tank_slice_build import build
        build(args.out.resolve(), args.sdk.resolve(), args.dependencies.resolve(), args.checks.resolve(), args.toolchain.resolve())
    elif args.action == 'package':
        if not all((args.candidate, args.bridge, args.proposal, args.retail)):
            parser.error('package requires --candidate, --bridge, --proposal and --retail')
        from archipelago_tank_slice_build import package
        package(args.out.resolve(), args.candidate.resolve(), args.bridge.resolve(), args.proposal.resolve(), args.retail.resolve())
    else:
        verify(args.out.resolve())
        print('Protected inputs and proposal files match; no gameplay acceptance is implied.')


if __name__ == '__main__':
    main()
