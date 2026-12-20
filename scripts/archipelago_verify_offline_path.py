"""Exercise saved Tank content through actual AP export hooks; never generate a seed or launch."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import shutil
import sys
import types

from archipelago_build_foundry import load_compiler, read, REPO
from archipelago_integration_snapshot import sha
from archipelago_package_foundry import stage
from archipelago_prepare_easy_check import read_receipt


def write_new(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write('\n')


def component_bundle(document, profile, audit):
    c = load_compiler()
    source = deepcopy(document.get('proposedSource', document))
    c.validate_logic_foundry_source(source)
    if c.digest(profile['profile']) != profile['combatProfileHash']:
        raise ValueError('Frozen profile changed')
    cid = 'rocket_tank_hold_medium'
    rule = c.unique_index(source['clusterAccessRules'], 'clusterId')[cid]
    if rule['tier'] != 'medium' or rule['gate'] != 'mission_hold' or sum(e['count'] for e in rule['enemyUnits']) != 6:
        raise ValueError('The saved six-root Tank camp changed; review rather than invent content')
    if audit['mapId'] != 'GC_TankGeneral' or audit.get('authoredPlacementsChanged') is not False:
        raise ValueError('Expected a source-only Tank audit')
    center = audit['mediumIntegrationReview']
    if center['id'] != 'rocket_tank_hold_medium_placement_review' or center['rootCount'] != 6:
        raise ValueError('Expected the six-root current-radius placement review')
    if center['status'] != 'needs_native_and_script_review' or center['reviewed'] is not False:
        raise ValueError('Tank site did not pass the bounded sampled checks')
    source['clusters'] = [row for row in source['clusters'] if row['id'] == cid]
    source['clusterAccessRules'] = [rule]
    placement = {'schemaVersion': 1, 'camps': {cid: {'mapKey': 'tank',
        'center': {'x': center['x'], 'y': center['y'], 'radius': center['spread']},
        'defendRadius': center['defendRadius'], 'maxChaseRadius': center['maxChaseRadius']}}}
    manifest = {'schemaVersion': 2, 'kind': 'combat_lab_experiment',
                'settings': {'purpose': 'offline_ingestion_only_no_fights'}, 'fileHashes': {}}
    manifest['experimentId'] = c.digest(manifest)
    evidence = {'schemaVersion': 2, 'kind': 'combat_lab_evidence', 'manifest': manifest, 'recommendations': []}
    bundle, report = c.compile_content(source, evidence, placement, profile['profile'], {'schemaVersion': 1, 'camps': {}})
    if report['errors'] or report['rootCount'] != 6 or report['counterCount'] != 0:
        raise ValueError('Component compile failed: ' + str(report))
    camp = bundle['camps'][0]
    if sorted(u['defenderTemplate'] for u in camp['units']) != sorted(['Tank_ChinaInfantryTankHunter'] * 4 + ['Tank_ChinaTankBattleMaster'] * 2):
        raise ValueError('Exact Tank variants were not preserved')
    return source, placement, bundle, report


def prepare(args):
    out = args.out.resolve()
    if out.exists() or not out.is_relative_to((REPO / 'build/archipelago').resolve()):
        raise ValueError('Use a NEW isolated output inside this integration checkout build/archipelago')
    receipt = read_receipt(args.candidate_receipt)
    exe = Path(receipt['executable'])
    if receipt.get('installed') or receipt.get('launched') or sha(exe) != receipt['sha256']:
        raise ValueError('Candidate is not the unchanged separate unlaunched build')
    files = [args.source, args.profile, args.audit, args.candidate_receipt, exe]
    before = {str(p.resolve()): sha(p) for p in files}
    document, profile, audit = map(read, (args.source, args.profile, args.audit))
    for file, digest in audit['inputHashes'].items():
        if sha(Path(file)) != digest:
            raise ValueError('Placement audit input changed: ' + file)
    source, placement, bundle, report = component_bundle(document, profile, audit)
    out.mkdir(parents=True, exist_ok=False)
    for name, value in (('component-source.json', source), ('placement-proposal.json', placement),
                        ('content.json', bundle), ('compile-report.json', report)):
        write_new(out / name, value)
    stage(bundle, out / 'ap-world')
    bridge = out / 'Bridge'
    bridge.mkdir()
    for name in ('GeneralsAPBridge.exe', 'GeneralsAPBridge.dll', 'GeneralsAPBridge.deps.json', 'GeneralsAPBridge.runtimeconfig.json'):
        path = args.bridge_dir / name
        before[str(path.resolve())] = sha(path)
        shutil.copyfile(path, bridge / name)
    if any(sha(Path(p)) != digest for p, digest in before.items()):
        raise ValueError('Protected path input changed')
    write_new(out / 'input-hashes.json', before)
    write_new(out / 'scope.json', {'kind': 'generalsap_offline_data_path_component',
        'candidateSha256': receipt['sha256'], 'sourceSubsetCamp': 'rocket_tank_hold_medium',
        'originalDocumentSha256': before[str(args.source.resolve())], 'fixtureOnly': True,
        'testOnlyRegistry': True, 'placementReviewRequired': True, 'balanceEvidence': False,
        'productionReady': False, 'gameLaunched': False, 'installed': False, 'serverConnected': False,
        'note': 'Saved six-root Medium Tank camp, not a replacement for the earlier Easy Toxin check; no counter trials invented.'})
    print('Prepared existing Medium Tank camp: six exact roots, no counters, separate unreviewed placement.')


def export_component(package_path, out):
    # Restrict AP imports to the existing local checkout and this staged package.
    ap_root = REPO / 'build/archipelago/archipelago-worktree'
    sys.path.insert(0, str(ap_root))
    package = types.ModuleType('worlds')
    package.__path__ = [str(package_path.resolve()), str(ap_root / 'worlds')]
    sys.modules['worlds'] = package
    from BaseClasses import MultiWorld
    from worlds.generalszh import GeneralsZHWorld
    from worlds.generalszh.constants import GAME_NAME
    from worlds.generalszh.foundry_package import PACKAGED_CONTENT
    from argparse import Namespace
    multi = MultiWorld(1)
    multi.game[1] = GAME_NAME
    multi.player_name = {1: 'OfflineComponentOnly'}
    multi.set_seed(241024)
    multi.seed_name = 'OFFLINE-TANK-COMPONENT-NOT-A-GENERATED-SEED'
    options = Namespace()
    for name, option in GeneralsZHWorld.options_dataclass.type_hints.items():
        setattr(options, name, {1: option.from_any(option.default)})
    multi.set_options(options)
    world = multi.worlds[1]
    world.configure_starter_generals((0, 3, 6))
    try:
        world.generate_early()
    except ValueError as error:
        blocker = str(error)
        if 'Independent mission Hold/Win' not in blocker:
            raise
    else:
        raise ValueError('Incomplete mission logic unexpectedly admitted generation')
    # Explicitly exercise this exporter component after confirming generation is
    # blocked. No fill/generation, all-item precollection, server or access bypass.
    payload = dict(world.fill_slot_data())
    camps = [c for m in payload['maps'].values() for c in m['clusters']]
    if len(camps) != 1 or camps[0] != PACKAGED_CONTENT['camps'][0] or len(camps[0]['units']) != 6:
        raise ValueError('Actual registered exporter changed the camp')
    if camps[0]['requiredMissionGate'] != 'hold' or PACKAGED_CONTENT['counters']:
        raise ValueError('Mission gate/counter separation changed')
    payload.update(fixtureOnly=True, runtimeCheckOnly=True, notForAPGeneration=True,
                   placementReviewRequired=True, launchAuthorized=False)
    write_new(out / 'Inputs/Seed-Slot-Data.fixture.json', payload)
    write_new(out / 'export-verification.json', {'actualWorldExporter': True, 'rootCount': 6,
        'generationCorrectlyBlocked': blocker, 'seedGenerated': False,
        'sourceHash': payload['sourceHash'], 'combatProfileHash': payload['combatProfileHash'],
        'upgradesPreserved': [u['upgrades'] for u in camps[0]['units']],
        'placement': camps[0]['center'], 'syntheticCompletionsOnly': True})
    print('Actual AP fill_slot_data preserved all six roots and Hold gate; full seed generation remains blocked.')


if __name__ == '__main__':
    if len(sys.argv) == 4 and sys.argv[1] == '--export-component':
        export_component(Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        for name in ('source', 'profile', 'audit', 'candidate-receipt', 'bridge-dir', 'out'):
            parser.add_argument('--' + name, required=True, type=Path)
        prepare(parser.parse_args())
