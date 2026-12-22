"""Prepare an inert Tank camp check. No game/browser/server, deployment or permits."""
import argparse
from copy import deepcopy
import importlib
import json
from pathlib import Path
import shutil

from archipelago_build_foundry import load_compiler, read, REPO
from archipelago_bridge_local import canonicalize_session
from archipelago_integration_snapshot import sha
from archipelago_prepare_easy_check import read_receipt
from archipelago_prepare_placement_audit import parse_geometry, resolve_geometry
from archipelago_tank_mission import inspect_mission
from archipelago_verify_offline_path import write_new
from wnd_workbench import parse_big_index


def compile_test_content(source, profile, prior_bundle, proposal):
    c = load_compiler()
    c.validate_bundle(prior_bundle)
    if c.digest(source) != prior_bundle['sourceHash'] or profile['profile'] != prior_bundle['combatProfile']:
        raise ValueError('Source or frozen profile differs from the verified component')
    chosen = proposal.get('selected')
    if (proposal.get('reviewed') is not False or not chosen or not chosen.get('approximateSourceChecksPassed')
            or not chosen.get('sampledGroundConnection') or chosen.get('nativePlacementVerified') is not False):
        raise ValueError('Expected a separate, sampled-only placement proposal')
    if proposal.get('radii') != {'spread': 225, 'defend': 375, 'chase': 500}:
        raise ValueError('Do not change the preserved camp radii')
    if len(prior_bundle['camps']) != 1 or len(prior_bundle['camps'][0]['units']) != 6:
        raise ValueError('Expected the existing six-root Tank camp')
    manifest = {'schemaVersion': 2, 'kind': 'combat_lab_experiment',
                'settings': {'purpose': 'offline_tank_check_preparation_no_fights'}, 'fileHashes': {}}
    manifest['experimentId'] = c.digest(manifest)
    evidence = {'schemaVersion': 2, 'kind': 'combat_lab_evidence', 'manifest': manifest, 'recommendations': []}
    placements = {'schemaVersion': 1, 'camps': {'rocket_tank_hold_medium': {'mapKey': 'tank',
        'center': {**chosen['center'], 'radius': 225}, 'defendRadius': 375, 'maxChaseRadius': 500}}}
    bundle, report = c.compile_content(source, evidence, placements, profile['profile'], deepcopy(prior_bundle['identityRegistry']))
    if report['errors'] or report['rootCount'] != 6 or bundle['counters']:
        raise ValueError('Inert Tank content cannot be compiled: ' + str(report))
    old, new = prior_bundle['camps'][0], bundle['camps'][0]
    if {k: v for k, v in old.items() if k != 'center'} != {k: v for k, v in new.items() if k != 'center'}:
        raise ValueError('Test preparation changed something besides the separate center proposal')
    slot = c.build_seed_data(bundle, 'OFFLINE-TANK-CAMP-CHECK-20261024', 'TankCampReview',
                             'tank-check-prepared-not-live', starter_generals=(0, 3, 6))
    slot.update(fixtureOnly=True, runtimeCheckOnly=True, notForAPGeneration=True,
                placementReviewRequired=True, launchAuthorized=False)
    return bundle, slot, placements


def player_fixture(source, slot):
    load_compiler()
    logic = importlib.import_module('_foundry_offline.foundry_source')
    units = [u for u in source['unitBuildRules'] if u['gameCodeLabels'] == ['AirF_AmericaInfantryMissileDefender']]
    if len(units) != 1:
        raise ValueError('Air Force Missile Defender rule is missing or ambiguous')
    unit = units[0]
    owned = {'Shared_RocketInfantry'}
    if not logic.unit_buildable(lambda item, _: item in owned, 1, unit, logic.Route('USA', 'Air Force')):
        raise ValueError('Minimal test unlock does not allow this usable route')
    if logic.unit_buildable(lambda item, _: False, 1, unit, logic.Route('USA', 'Air Force')):
        raise ValueError('Missing Rocket Infantry unexpectedly allows Missile Defenders')
    if logic.unit_buildable(lambda item, _: item in owned, 1, unit, logic.Route('China', 'Tank')):
        raise ValueError('Unrelated faction unexpectedly allows the player unit')
    session = canonicalize_session({'seedId': slot['seedId'], 'slotName': slot['slotName'], 'sessionNonce': slot['sessionNonce'],
        'startingGenerals': slot['starterGenerals'], 'unlockedGenerals': slot['starterGenerals'],
        'receivedItems': [{'sequence': 0, 'kind': 'unlock_group', 'groupId': 'Shared_RocketInfantry'}],
        'sessionOptions': {'startingCashBonus': 0, 'productionMultiplier': 1.0,
                           'disableZoomLimit': False, 'starterGenerals': slot['starterGenerals']},
        'notes': ['Isolated test fixture, not AP item placement or accepted counter evidence.',
                  'Only Rocket Infantry is granted. Build baseline Rangers, Barracks and Missile Defenders manually.',
                  'No mission gate, medal, cash/production buff, power, army or promotion is granted.']})
    return session, {'route': 'Air Force', 'playerGeneralApIndex': 0, 'engineTemplate': unit['gameCodeLabels'][0],
        'testGrant': 'Shared_RocketInfantry', 'apItemName': 'Shared Rocket Infantry',
        'requirements': unit['allRequiredItemIds'], 'baselineItemIds': unit['sourceBuildFacts']['startingItemIds'],
        'producer': 'AirF_AmericaBarracks', 'physicalBarracksMustBeBuilt': True,
        'promotionGranted': False, 'combatStatsChanged': False,
        'missingUnlockRejected': True, 'wrongGeneralRejected': True, 'nativeUsabilityVerified': False}


def root_footprints(repo, donor, templates):
    database = {}
    for file in sorted((repo / 'Data/INI/Object').glob('*.ini')):
        parse_geometry(file.read_text(encoding='utf-8', errors='replace'), str(file.relative_to(repo)), database)
    retail = donor / 'build/win32-vcpkg-playtest/GeneralsMD/Release'
    for name in ('INIZH.big', 'PatchINI.big'):
        archive = retail / name
        with archive.open('rb') as stream:
            for member, offset, size in parse_big_index(archive):
                if member.lower().startswith('data/ini/object/') and member.lower().endswith('.ini'):
                    stream.seek(offset)
                    parse_geometry(stream.read(size).decode('latin1'), name + ':' + member, database)
    result = {}
    for template in templates:
        fields = resolve_geometry(database, template)
        if not fields or fields.get('AdditionalGeometry'):
            raise ValueError('Root footprint remains unresolved: ' + template)
        major = float(fields['GeometryMajorRadius'])
        minor = float(fields.get('GeometryMinorRadius', major))
        circle = (major ** 2 + minor ** 2) ** .5 if fields['Geometry'].upper() == 'BOX' else major
        radius = max(28, circle * .75, max(major, minor) * .90)
        if radius > 28:
            raise ValueError('Placement preview must be revised for this larger root: ' + template)
        result[template] = {'fields': fields, 'nativeFootprintRadius': radius, 'nativeTerrainSampleRadius': max(20, radius * .85)}
    return result


def plan_for(slot, mission, player, proposal):
    camp = slot['maps']['tank']['clusters'][0]
    return {'schemaVersion': 1, 'kind': 'generalsap_tank_camp_check_plan', 'launchAuthorized': False,
        'offlineSetupPrepared': True, 'runtimeReady': False, 'productionReady': False, 'balanceEvidence': False,
        'mission': mission['mission'], 'teams': {'human': 'ThePlayer', 'enemy': 'AIOpponent',
            'enemyFaction': 'FactionChinaTankGeneral', 'campTeam': 'ArchipelagoCluster_' + camp['clusterKey'],
            'ordinaryEnemyTeamsMustRemainUnmodified': True, 'runtimeOwnershipVerified': False},
        'playerSetup': player, 'launchReview': mission['launchReview'],
        'camp': deepcopy(camp), 'desiredRootPreview': proposal['selected']['desiredRoots'],
        'combatProfileHash': slot['combatProfileHash'], 'sourceHash': slot['sourceHash'],
        'checks': [
            {'id': 'mission_entry', 'status': 'not_run', 'verify': 'Air Force human against Tank AI in CHALLENGE_0 Mission04; not raw-file/skirmish setup or a Tank self-match.'},
            {'id': 'starting_setup', 'status': 'not_run', 'verify': 'Native Command Center/Dozer and baseline buildings; manually build Barracks and combat force. Confirm native funds; no test cash, production, power or army orders.'},
            {'id': 'camp_setup', 'status': 'not_run', 'verify': 'Six exact roots, expected owner/camp team, ranks/upgrades/profile and tier HP applied once. Actual positions must remain legal; no demo fallback or silent center relocation.'},
            {'id': 'assistance_return', 'status': 'not_run', 'verify': 'Attack one root naturally, observe shared help and authored defend/chase return; stop on oscillation, stalls, or mission scripts commandeering roots.'},
            {'id': 'medium_crush', 'status': 'not_run', 'verify': 'Medium camp vehicles retain approved crush behavior, without the Easy-only pause. Do not manufacture crushes or score this as a counter trial.'},
            {'id': 'natural_kill', 'status': 'not_run', 'verify': 'One natural root death sends only its expected check once. Observe actual bridge submission separately; synthetic file tests do not prove a kill or AP acknowledgment.'},
            {'id': 'save_reload', 'status': 'not_run', 'verify': 'Save/reload with surviving roots; preserve setup, monotonic checks and one Rocket Infantry receipt without replay grants or doubled stats.'}],
        'stopOn': ['Wrong mission/faction/team/profile/count or unwanted ordinary-army changes.',
                   'Missing initial resources, unavailable expected player build option, invalid or unreachable camp placement.',
                   'Wrong/duplicate completion, script interference, lost assistance or unsafe leash return.',
                   'Unexpected focus/input/audio impact; foreground permission does not mean a qualified hidden/headless launch.'],
        'remaining': ['Actual native placement, script/mission startup and player ownership checks remain live-only.',
                      'Native starting money is not proven by the PlayerTemplate StartMoney=0 field; verify the normal mission startup.',
                      'Retail assets are referenced, not copied into a full installation; isolated assembly and fresh foreground approval are still required.',
                      'Independent Hold/Win, counter evidence, promotions and full seed generation remain unresolved; no gate is precompleted.']}


def prepare(args):
    out = args.out.resolve()
    if out.exists() or not out.is_relative_to((REPO / 'build/archipelago').resolve()):
        raise ValueError('Use a NEW isolated preparation directory inside this checkout build/archipelago')
    source = read(args.component / 'component-source.json')
    prior = read(args.component / 'content.json')
    profile, proposal = read(args.profile), read(args.placement)
    candidate = read_receipt(args.candidate_receipt)
    exe = Path(candidate['executable'])
    if candidate['installed'] or candidate['launched'] or sha(exe) != candidate['sha256']:
        raise ValueError('Expected unchanged separate candidate')
    for path, digest in proposal['inputHashes'].items():
        if sha(Path(path)) != digest:
            raise ValueError('Placement input changed: ' + path)
    mission, challenge = inspect_mission(REPO, args.donor, args.map)
    bundle, slot, placement = compile_test_content(source, profile, prior, proposal)
    session, player = player_fixture(source, slot)
    footprints = root_footprints(REPO, args.donor, {u['defenderTemplate'] for u in slot['maps']['tank']['clusters'][0]['units']})
    c = load_compiler()
    correction = importlib.import_module('_foundry_offline.foundry_loadouts').materialize_correction(profile['profile'])
    copies = {'Game/generalszh.exe': exe, 'Game/zlib1.dll': exe.parent / 'zlib1.dll',
              'Game/Maps/GC_TankGeneral/GC_TankGeneral.map': args.map,
              'Game/Data/INI/Archipelago.ini': REPO / 'Data/INI/Archipelago.ini'}
    for name in ('GeneralsAPBridge.exe', 'GeneralsAPBridge.dll', 'GeneralsAPBridge.deps.json', 'GeneralsAPBridge.runtimeconfig.json'):
        copies['Bridge/' + name] = args.component / 'Bridge' / name
    inputs = [args.component / 'component-source.json', args.component / 'content.json', args.profile, args.placement,
              args.candidate_receipt, Path(__file__), REPO / 'scripts/archipelago_tank_mission.py',
              args.donor / 'build/win32-vcpkg-playtest/GeneralsMD/Release/PatchINI.big',
              *sorted((REPO / 'Data/INI/Object').glob('*.ini')), *copies.values()]
    before = {**mission['inputHashes'], **proposal['inputHashes'], **{str(p.resolve()): sha(p) for p in inputs}}
    out.mkdir(parents=True, exist_ok=False)
    for name, source_path in copies.items():
        destination = out / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source_path, destination)
    (out / 'Game/Data/APCampMarauder.ini').write_bytes(correction)
    directory = out / 'Game/Data/INI/ChallengeMode'
    directory.mkdir()
    (directory / 'ChallengeMode.ini').write_bytes(challenge)
    for name, value in (('Inputs/Seed-Slot-Data.fixture.json', slot), ('Inputs/LocalBridgeSession.fixture.json', session),
        ('Inspection/content.json', bundle), ('Inspection/placement-proposal.json', placement),
        ('Inspection/mission-source.json', mission), ('Inspection/root-footprints.json', footprints),
        ('Inspection/protected-inputs.json', before), ('check-plan.json', plan_for(slot, mission, player, proposal))):
        write_new(out / name, value)
    if any(sha(Path(p)) != digest for p, digest in before.items()):
        raise ValueError('Protected preparation input changed')
    manifest = {'schemaVersion': 1, 'kind': 'generalsap_inert_tank_camp_check',
        'installed': False, 'launched': False, 'runtimeReady': False, 'productionReady': False,
        'launchAuthorized': False, 'authoredDataChanged': False, 'balanceEvidence': False,
        'candidateSha256': candidate['sha256'], 'combatProfileHash': slot['combatProfileHash'],
        'rootCount': 6, 'counterCount': 0, 'map': 'GC_TankGeneral', 'playerGeneral': 0,
        'activeGameUserDataCreated': False, 'smokeFlagsCreated': False, 'retailArchivesCopied': False,
        'files': {str(p.relative_to(out)).replace('\\', '/'): sha(p) for p in sorted(out.rglob('*')) if p.is_file()}}
    write_new(out / 'package.json', manifest)
    print(f'Prepared inert Tank check: {len(manifest["files"])} files, Air Force vs Tank, six roots; no active userdata, flags, launch or install.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('component', 'profile', 'placement', 'candidate-receipt', 'donor', 'map', 'out'):
        parser.add_argument('--' + name, required=True, type=Path)
    prepare(parser.parse_args())
