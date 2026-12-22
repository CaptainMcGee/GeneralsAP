"""Compile a Foundry mission edit against its existing identities and placements.

Only writes a NEW inspection package. Never runs a game, browser, server, installs
an AP world, edits a save/profile, or qualifies authored claims as combat evidence.
"""
import argparse
from copy import deepcopy
import importlib
import json
import hashlib
from pathlib import Path
import shutil

from archipelago_build_foundry import load_compiler, read
from archipelago_package_foundry import stage, validate_combat_contract


APPROVED_TANK_CANDIDATE = 'tank-eight-roots-20261108'
TANK_CANDIDATE_PENDING = 'Approved eight-root Tank proposal has no qualified combat trials for this profile'


def comparison_source_hash(source, digest):
    """Compare authored content through the editor's advisory refresh."""
    result = {**source, 'clusters': [
        {key: value for key, value in cluster.items() if key != 'derivedWeaknesses'}
        for cluster in source['clusters']
    ]}
    if isinstance(source.get('validationIssues'), list):
        result['validationIssues'] = sorted(source['validationIssues'], key=digest)
    return digest(result)


def candidate_profile(reference):
    """Return the single approved balance delta, without editing shared inputs."""
    profile = deepcopy(reference['combatProfile'])
    tiers = profile['scaling']['gameDifficulty']['medium']
    if tiers != {'easy': {'hpMult': 2.0, 'dmgMult': .8, 'veterancyRank': 1},
                 'medium': {'hpMult': 3.5, 'dmgMult': 1.5, 'veterancyRank': 2},
                 'hard': {'hpMult': 5.0, 'dmgMult': 2.0, 'veterancyRank': 3}}:
        raise ValueError('Approved Tank candidate needs the reviewed original tier profile')
    tiers['easy']['hpMult'] = 2.5
    data = (json.dumps(profile['scaling'], indent=2, sort_keys=True, allow_nan=False) + '\n').encode('utf-8')
    profile['inputHashes']['Data/Archipelago/cluster_tier_scaling.json'] = hashlib.sha256(data).hexdigest()
    return profile


def revise(reference, source, *, candidate_mode=None, combat_profile=None):
    c = load_compiler()
    c.validate_bundle(reference)
    c.validate_logic_foundry_source(source)
    old = reference['authoredSource']
    if candidate_mode not in (None, APPROVED_TANK_CANDIDATE):
        raise ValueError('Unknown explicit camp candidate mode')
    candidate = candidate_mode == APPROVED_TANK_CANDIDATE
    if candidate:
        if combat_profile != candidate_profile(reference):
            raise ValueError('Approved Tank candidate must change only Easy HP to 2.5')
    elif combat_profile is not None:
        raise ValueError('A combat profile change requires explicit camp candidate mode')
    if not candidate and comparison_source_hash(source, c.digest) == comparison_source_hash(old, c.digest):
        source = old
    # This delivery edits capability logic, not the tested native catalog, map,
    # composition or balance. Those changes need their own placement review.
    for name in ('missions', 'productionFacilities', 'enemySpawnableUnits', 'clusterWeaknessTags',
                 'missionConditionTags', 'routeModes', 'worldGoal', 'apImportItemIds'):
        if source.get(name) != old.get(name):
            raise ValueError('This mission revision must preserve ' + name)
    fields = ('unitId', 'faction', 'general', 'gameCodeLabels', 'sourceUnlockGroupIds',
              'productionFacilityIds', 'requiredItemIds', 'allRequiredItemIds', 'sourceBuildFacts')
    signature = lambda rows: {u['unitId']: {key: u.get(key) for key in fields} for u in rows}
    if signature(source['unitBuildRules']) != signature(old['unitBuildRules']):
        raise ValueError('Native unit/production requirements changed; regenerate/review the catalog separately')
    old_camps = c.unique_index(old['clusterAccessRules'], 'clusterId')
    camps = c.unique_index(source['clusterAccessRules'], 'clusterId')
    if set(camps) != set(old_camps):
        raise ValueError('Preserve the selected mission camp identities')
    for cid, camp in camps.items():
        for key in ('missionId', 'mapId', 'tier', 'gate', 'enemyUnits'):
            expected = deepcopy(old_camps[cid].get(key))
            if candidate and cid == 'rocket_tank_hold_medium' and key == 'enemyUnits':
                battlemaster = [row for row in expected if row['enemyUnitId'] == 'spawn_ChinaTankBattleMaster']
                if len(battlemaster) != 1 or battlemaster[0]['count'] != 2:
                    raise ValueError('Approved candidate requires the original two Medium Battlemasters')
                battlemaster[0]['count'] = 4
            if camp.get(key) != expected:
                raise ValueError('Preserve camp placement/composition/gate: ' + cid + '/' + key)
    if candidate:
        expected_rosters = {'tank_red_guard_easy': {'Tank_ChinaInfantryRedguard': 8},
            'rocket_tank_hold_medium': {'Tank_ChinaInfantryTankHunter': 4, 'Tank_ChinaTankBattleMaster': 2},
            'tank_emperor_helix_hard': {'Tank_ChinaTankEmperor': 4, 'Tank_ChinaVehicleHelix': 4}}
        from collections import Counter
        if {camp['clusterId']: dict(Counter(u['defenderTemplate'] for u in camp['units']))
                for camp in reference['camps']} != expected_rosters:
            raise ValueError('Approved candidate requires the reviewed original Tank roster')
    placements = {'schemaVersion': 1, 'camps': {camp['clusterId']: {
        key: deepcopy(camp[key]) for key in ('mapKey', 'center', 'defendRadius', 'maxChaseRadius')
    } for camp in reference['camps']}}
    manifest = {'schemaVersion': 2, 'kind': 'combat_lab_experiment', 'fileHashes': {},
                'settings': {'purpose': 'authoring_revision_no_new_fights'}}
    manifest['experimentId'] = c.digest(manifest)
    evidence = {'schemaVersion': 2, 'kind': 'combat_lab_evidence', 'manifest': manifest, 'recommendations': []}
    bundle, report = c.compile_content(source, evidence, placements,
        combat_profile if candidate else reference['combatProfile'], reference['identityRegistry'])
    if report['errors']:
        raise ValueError('Invalid authored revision: ' + str(report['errors']))
    # The old, validated counters stay byte-for-byte evidence, not new claims.
    # camp_access still checks their exact defender/loadout, authored membership,
    # route and items. Mission evidence binds source hashes independently.
    bundle['counters'] = [] if candidate else deepcopy(reference['counters'])
    report['counterCount'] = len(bundle['counters'])
    if not candidate:
        report['evidenceIssues'] = deepcopy(reference['validation']['evidenceIssues'])
        report['counterRouteIssues'] = deepcopy(reference['validation'].get('counterRouteIssues', []))
    else:
        report['pending'].append(TANK_CANDIDATE_PENDING)
    before = {camp['clusterId']: camp for camp in reference['camps']}
    for camp in bundle['camps']:
        previous = before[camp['clusterId']]['units']
        existing = {unit['rootId']: unit for unit in camp['units']}
        if any(existing.get(unit['rootId']) != unit for unit in previous):
            raise ValueError('Revision changed a root identity or loadout')
        extra = [unit for unit in camp['units'] if unit['rootId'] not in {u['rootId'] for u in previous}]
        if candidate and camp['clusterId'] == 'rocket_tank_hold_medium':
            if [unit['rootId'] for unit in extra] != ['spawn_ChinaTankBattleMaster#3', 'spawn_ChinaTankBattleMaster#4']:
                raise ValueError('Approved candidate must add exactly two registered Medium Battlemasters')
        elif extra:
            raise ValueError('Revision added an unauthorized root')
    if 'playtestPoolVersion' in reference:
        bundle['playtestPoolVersion'] = reference['playtestPoolVersion']
    if not candidate and bundle['combatProfileHash'] == reference['combatProfileHash']:
        unchanged_review = (bundle['sourceHash'] == reference['sourceHash']
                            and bundle['camps'] == reference['camps'])
        if unchanged_review and 'missionRules' in reference:
            bundle['missionRules'] = deepcopy(reference['missionRules'])
        pending = reference['validation'].get('pending', [])
        if not unchanged_review:
            # This note follows the frozen combat profile and roster.
            pending = [note for note in pending if note == TANK_CANDIDATE_PENDING]
        report['pending'] = list(dict.fromkeys(report['pending'] + pending))
    bundle['bundleHash'] = c.digest({key: value for key, value in bundle.items() if key != 'bundleHash'})
    c.validate_bundle(bundle)
    return bundle


def prepare(reference, source, slot, policy, output, *, candidate_contract=None):
    c = load_compiler()
    bundle = revise(reference, source)
    # Reconstruct the old immutable slot before trusting its options or identity.
    kwargs = dict(starter_generals=slot['starterGenerals'], promotion_policy=slot.get('promotionPolicy'),
                  upgrade_policy=slot.get('upgradePolicy'), reward_policy=policy)
    previous = c.build_seed_data(reference, slot['seedId'], slot['slotName'], slot['sessionNonce'], **kwargs)
    inspection_flags = {'fixtureOnly', 'runtimeCheckOnly', 'notForAPGeneration', 'placementReviewRequired', 'launchAuthorized'}
    if previous != {key: value for key, value in slot.items() if key not in inspection_flags}:
        raise ValueError('Reference slot does not match this content and policy')
    if output.exists():
        raise ValueError('A new output directory is required')
    validate_combat_contract(bundle, candidate_contract)
    # Review slots always use their own identity.
    candidate = c.build_seed_data(bundle, 'AUTHORING-REVIEW-' + bundle['sourceHash'][:16],
                                  'TankAuthoringReview', 'offline-no-launch', **kwargs)
    candidate.update(fixtureOnly=True, runtimeCheckOnly=True, notForAPGeneration=True,
                     placementReviewRequired=True, launchAuthorized=False)
    reward_policy = importlib.import_module('_foundry_offline.permanent_rewards').RewardPolicy.from_dict(policy)
    readiness = importlib.import_module('_foundry_offline.foundry_readiness').seed_readiness(
        bundle, slot['starterGenerals'], slot.get('promotionPolicy', {}).get('mode', 'earned'), reward_policy=reward_policy)
    output.mkdir(parents=True, exist_ok=False)
    def write(name, value):
        with (output / name).open('x', encoding='utf-8') as stream:
            json.dump(value, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write('\n')
    write('authored-source.json', bundle['authoredSource'])
    write('content.json', bundle)
    write('Seed-Slot-Data.candidate.json', candidate)
    write('readiness.json', readiness)
    stage(bundle, output / 'APWorld', allow_blocked=True, candidate_contract=candidate_contract)
    write('revision.json', {'kind': 'generalsap_authored_mission_revision', 'schemaVersion': 1,
        'previousSourceHash': reference['sourceHash'], 'sourceHash': bundle['sourceHash'],
        'combatProfileHash': bundle['combatProfileHash'], 'rootsPreserved': sum(len(camp['units']) for camp in bundle['camps']),
        'productionReady': False, 'launchAuthorized': False, 'gameplayTested': False,
        'remaining': readiness['blockers']})
    return bundle, candidate


def bind_runtime(output, reference_package, native_candidate, accepted_delivery, launch_target):
    """Pair the authored contract with unchanged native bytes, without a launch.

    Keep native-build provenance separate from current Python/authoring source.
    Never rewrite a historical candidate receipt to pretend it built newer AP code.
    """
    from archipelago_build_foundry import REPO
    c = load_compiler()
    sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    bundle = read(output / 'content.json')
    c.validate_bundle(bundle)
    slot = read(output / 'Seed-Slot-Data.candidate.json')
    if slot['sourceHash'] != bundle['sourceHash']:
        raise ValueError('Runtime review slot/source mismatch')
    original = read(reference_package / 'package.json')
    receipt = read(native_candidate / 'candidate.json')
    lock = read(native_candidate / 'source-lock.json')
    accepted = read(accepted_delivery)['sourceChanges']
    if (original.get('kind') != 'generalsap_inert_tank_slice_overlay'
            or receipt.get('linked') is not True or receipt.get('launched') is not False
            or receipt.get('installed') is not False or original['candidateSha256'] != receipt['sha256']
            or sha(Path(receipt['executable'])) != receipt['sha256']
            or sha(native_candidate / 'source-lock.json') != receipt['sourceLockSha256']):
        raise ValueError('Native candidate provenance changed')
    if original['combatProfileHash'] != bundle['combatProfileHash']:
        raise ValueError('Native overlay and authored combat profile differ')
    for name, expected in original['files'].items():
        path = (reference_package / name).resolve()
        if not path.is_relative_to(reference_package.resolve()) or sha(path) != expected:
            raise ValueError('Reference overlay changed: ' + name)
    changed = []
    for name, expected in lock.items():
        path = Path(name)
        if not path.is_file(): raise ValueError('Native build input disappeared: ' + name)
        actual = sha(path)
        if actual == expected: continue
        relative = path.resolve().relative_to(REPO).as_posix()
        known = accepted.get(relative)
        if (relative.startswith(('Core/', 'GeneralsMD/', 'Dependencies/', 'cmake/', 'tools/bridge/'))
                or not known or known['before'] != expected or known['after'] != actual):
            raise ValueError('Unreviewed drift needs a new native/bridge build: ' + relative)
        changed.append({'path': relative, 'compiledAt': expected, 'current': actual})
    if launch_target.exists() or not launch_target.resolve().is_relative_to((REPO / 'build/archipelago').resolve()):
        raise ValueError('The prospective launch target must be unused and inside the implementation build tree')
    destination = output / 'runtime-review'
    destination.mkdir(exist_ok=False)
    overlay = destination / 'Overlay'
    for name in original['files']:
        if name.startswith(('Game/', 'Bridge/', 'Inspection/')):
            target = overlay / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(reference_package / name, target)
    shutil.copytree(output / 'APWorld', overlay / 'APWorld')
    (overlay / 'Inputs').mkdir()
    shutil.copyfile(output / 'Seed-Slot-Data.candidate.json', overlay / 'Inputs/Seed-Slot-Data.candidate.json')
    shutil.copyfile(output / 'content.json', overlay / 'Inputs/foundry-content.json')
    runtime = launch_target / 'runtime'
    private = launch_target / 'player-case/Profile/UserData'
    from archipelago_tank_once import arguments
    mission = read(reference_package / 'Inspection/mission-source.json')['mission']
    plan = {'kind': 'generalsap_tank_progression_launch_review', 'schemaVersion': 1,
        'launchAuthorized': False, 'launchable': False, 'materialized': False,
        'targetDirectory': str(launch_target), 'executable': str(runtime / 'Game/generalszh.exe'),
        'workingDirectory': str(runtime / 'Game'), 'userData': str(private),
        'arguments': arguments(runtime, private), 'mission': mission, 'playerGeneral': 'air_force',
        'candidateSha256': receipt['sha256'], 'sourceHash': bundle['sourceHash'],
        'combatProfileHash': bundle['combatProfileHash'], 'slotSha256': sha(output / 'Seed-Slot-Data.candidate.json'),
        'originalBuildSourceLockSha256': receipt['sourceLockSha256'], 'reviewedNonNativeDrift': changed,
        'nativePermitCreated': False, 'reservationCreated': False, 'automaticRetryAllowed': False,
        'openingRecorderEnabled': False, 'reuseConsumedRecorderCase': False,
        'incompatibleExistingEntryPoint': 'archipelago_tank_once.py currently validates a Rocket-Infantry-only file-bridge case; it is not a complete AP progression launcher.',
        'remainingLaunchWork': ['Fresh explicit foreground request and review',
            'Materialize independent runtime and unused profile only after that scope is granted',
            'Bind a valid actual AP seed/room and reviewed bridge lifetime; this inspection seed cannot substitute',
            'Review a progression-capable launch plan without weakening the current pre-reservation refusal'],
        'retailArchivesCopied': False, 'settingsChanged': False}
    (destination / 'proposed-launch.json').write_text(json.dumps(plan, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    files = {path.relative_to(overlay).as_posix(): sha(path) for path in overlay.rglob('*') if path.is_file()}
    bound = {'schemaVersion': 1, 'kind': 'generalsap_inert_authored_tank_overlay',
        'files': files, 'sourceHash': bundle['sourceHash'], 'combatProfileHash': bundle['combatProfileHash'],
        'nativeCandidateSha256': receipt['sha256'], 'nativeBuildReused': True,
        'originalBuildReceiptSha256': sha(native_candidate / 'candidate.json'),
        'currentAuthoredPackageSha256': sha(output / 'APWorld/generalszh.apworld'),
        'reviewedNonNativeDrift': changed, 'launchAuthorized': False, 'installed': False,
        'runtimeMaterialized': False, 'profileActivated': False, 'gameplayAccepted': False,
        'retailArchiveReferences': 'Overlay/Inspection/retail-assets.json; verify exact archive bytes during later materialization'}
    (destination / 'binding.json').write_text(json.dumps(bound, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    return plan, bound


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('reference', 'source', 'slot', 'policy', 'out'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--candidate-contract', type=Path, help='Reviewed combat profile contract for this candidate')
    for name in ('reference-package', 'native-candidate', 'accepted-delivery', 'launch-target'):
        parser.add_argument('--' + name, type=Path)
    args = parser.parse_args()
    optional = (args.reference_package, args.native_candidate, args.accepted_delivery, args.launch_target)
    if any(optional) and not all(optional): parser.error('Runtime binding requires all four explicit native review inputs')
    bundle, _ = prepare(read(args.reference), read(args.source), read(args.slot), read(args.policy), args.out,
                        candidate_contract=args.candidate_contract)
    if all(optional): bind_runtime(args.out, *optional)
    print(f"Authored revision packaged: {len(bundle['camps'])} camps; identities/profile/options preserved. Gameplay and generation remain pending.")


if __name__ == '__main__':
    main()
