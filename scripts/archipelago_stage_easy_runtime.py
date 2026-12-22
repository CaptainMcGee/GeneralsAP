"""Stage an inert, private Easy-camp runtime-check overlay. Never launch or install."""
import argparse
from copy import deepcopy
import importlib
import json
from pathlib import Path
import shutil

from archipelago_build_foundry import load_compiler, read, REPO
from archipelago_prepare_easy_check import read_receipt
from archipelago_integration_snapshot import sha


def build_fixture(plan, source, profile, survey):
    c = load_compiler()
    if (plan.get('launchAuthorized') is not False or plan.get('balanceEvidence') is not False
            or plan.get('status') != 'offline_prepared_not_runtime_ready'):
        raise ValueError('Expected non-launchable Easy plan')
    source = source.get('proposedSource', source)
    if c.digest(source) != plan['sourceHash'] or c.digest(profile['profile']) != plan['combatProfileHash']:
        raise ValueError('Plan source/profile changed')
    if survey.get('reviewed') is not False or not survey.get('recommendations'):
        raise ValueError('Expected unreviewed placement recommendations')
    chosen = survey['recommendations'][0]
    source = deepcopy(source)
    cid = plan['camp']['clusterId']
    source['clusters'] = [row for row in source['clusters'] if row['id'] == cid]
    source['clusterAccessRules'] = [row for row in source['clusterAccessRules'] if row['clusterId'] == cid]
    radii = survey['proposedRadii']
    if any(radii[k] != v for k, v in {'spread': 225, 'defendRadius': 375, 'maxChaseRadius': 500}.items()):
        raise ValueError('Proposed radii drifted from the documented baseline')
    placement = {'schemaVersion': 1, 'camps': {cid: {'mapKey': 'toxin',
        'center': {'x': chosen['x'], 'y': chosen['y'], 'radius': radii['spread']},
        'defendRadius': radii['defendRadius'], 'maxChaseRadius': radii['maxChaseRadius']}}}
    # No trial, counter or AP access claim is invented for an ingestion-only fixture.
    manifest = {'schemaVersion': 2, 'kind': 'combat_lab_experiment',
                'settings': {'purpose': 'offline_runtime_fixture_no_fights'}, 'fileHashes': {}}
    manifest['experimentId'] = c.digest(manifest)
    evidence = {'schemaVersion': 2, 'kind': 'combat_lab_evidence', 'manifest': manifest, 'recommendations': []}
    bundle, report = c.compile_content(source, evidence, placement, profile['profile'], deepcopy(plan['testOnlyRegistry']))
    if report['errors'] or report['campCount'] != 1 or report['rootCount'] != 3 or report['counterCount']:
        raise ValueError('Single-camp compilation failed: ' + str(report))
    slot = c.build_seed_data(bundle, 'OFFLINE-EASY-CHECK-NOT-AN-AP-SEED', 'OfflineEasyCheck',
                             'easy-check-isolated-not-server', starter_generals=(0, 3, 6))
    slot.update(fixtureOnly=True, runtimeCheckOnly=True, notForAPGeneration=True,
                placementReviewRequired=True, launchAuthorized=False)
    actual = slot['maps']['toxin']['clusters'][0]
    if actual['tierScaling'] != plan['expectedTierScaling']:
        raise ValueError('Frozen scaling changed')
    if [(r['runtimeKey'], r['apLocationId'], r['defenderTemplate']) for r in actual['units']] != [
            (r['runtimeKey'], r['apLocationId'], r['template']) for r in plan['expectedRootChecks']]:
        raise ValueError('Test-only root identities changed')
    return slot, bundle, placement


def stage(plan_path, source_path, profile_path, survey_path, candidate_receipt, bridge_dir, out):
    if out.exists() or not out.resolve().is_relative_to((REPO / 'build/archipelago').resolve()):
        raise ValueError('Use a NEW isolated directory under this checkout build/archipelago')
    plan, source, profile, survey = map(read, (plan_path, source_path, profile_path, survey_path))
    candidate = read_receipt(candidate_receipt)
    exe = Path(candidate['executable'])
    if candidate['sha256'] != plan['candidateSha256'] or sha(exe) != plan['candidateSha256']:
        raise ValueError('Candidate changed')
    if candidate.get('installed') or candidate.get('launched'):
        raise ValueError('Expected uninstalled/unlaunched candidate')
    map_path = Path(survey['sourceMap'])
    for filename, digest in survey['inputHashes'].items():
        if sha(Path(filename)) != digest:
            raise ValueError('Survey input changed: ' + filename)
    slot, bundle, placement = build_fixture(plan, source, profile, survey)
    copies = {'Game/generalszh.exe': exe, 'Game/zlib1.dll': exe.parent / 'zlib1.dll',
              'Game/Data/INI/Archipelago.ini': REPO / 'Data/INI/Archipelago.ini',
              'Game/Maps/GC_ToxinGeneral/GC_ToxinGeneral.map': map_path}
    for name in ('GeneralsAPBridge.exe', 'GeneralsAPBridge.dll', 'GeneralsAPBridge.deps.json', 'GeneralsAPBridge.runtimeconfig.json'):
        copies['Bridge/' + name] = bridge_dir / name
    inputs = [plan_path, source_path, profile_path, survey_path, candidate_receipt, *copies.values()]
    inputs += [Path(p) for p in survey['inputHashes']]
    before = {str(p.resolve()): sha(p) for p in inputs}
    out.mkdir(parents=True, exist_ok=False)
    for name, path in copies.items():
        target = out / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)  # New independent bytes, never hardlink mutable settings.
    c = load_compiler()
    correction = importlib.import_module('_foundry_offline.foundry_loadouts').materialize_correction(profile['profile'])
    (out / 'Game/Data/APCampMarauder.ini').write_bytes(correction)
    # Inputs stay outside Game/UserData: no live profile, smoke flag or inbound gets activated.
    for name, value in (('Inputs/Seed-Slot-Data.fixture.json', slot), ('Inspection/content.json', bundle),
                        ('Inspection/placement-proposal.json', placement), ('Inspection/map-survey.json', survey),
                        ('Inspection/protected-inputs.json', before)):
        target = out / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    receipt = {'schemaVersion': 1, 'kind': 'generalsap_inert_runtime_check_overlay',
               'installed': False, 'launched': False, 'launchAuthorized': False, 'productionReady': False,
               'runtimeReady': False, 'includesRetailArchives': False,
               'sourceHash': bundle['sourceHash'], 'combatProfileHash': bundle['combatProfileHash'],
               'candidateSha256': plan['candidateSha256'], 'rootCount': 3, 'counterCount': 0,
               'mapAlias': {'source': map_path.name, 'testLeaf': 'GC_ToxinGeneral',
                            'bytesUnmodified': True, 'normalChallengeMenuVerified': False},
               'remaining': ['Placement/terrain/mission-script and flags review; survey is not approval.',
                             'Retail dependencies intentionally absent; no complete playable install or deployment made.',
                             'Resolve normal challenge-menu map-name discrepancy before claiming real mission integration.',
                             'Player item/production setup and isolated live session still need review.',
                             'Fresh explicit foreground authorization and reviewed launch path; native policy remains blocked.'],
               'files': {str(p.relative_to(out)).replace('\\', '/'): sha(p) for p in sorted(out.rglob('*')) if p.is_file()}}
    changed = [p for p, h in before.items() if sha(Path(p)) != h]
    if changed:
        raise ValueError('Protected inputs changed: ' + str(changed))
    (out / 'package.json').write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('plan', 'source', 'profile', 'survey', 'candidate-receipt', 'bridge-dir', 'out'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    result = stage(args.plan, args.source, args.profile, args.survey, args.candidate_receipt, args.bridge_dir, args.out)
    print(f'Inert private overlay staged: {len(result["files"])} files, three roots, zero counters; runtimeReady=false')


if __name__ == '__main__':
    main()
