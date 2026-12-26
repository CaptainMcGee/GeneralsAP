import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from argparse import Namespace
from copy import deepcopy
from pathlib import Path
import json
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from archipelago_tank_mission import campaign_mission, persona, resolve_teams, launch_review
from archipelago_prepare_tank_check import compile_test_content, player_fixture, prepare
from archipelago_verify_offline_path import component_bundle
from archipelago_verify_tank_setup import inspect_packet
from archipelago_integration_snapshot import sha
from test_offline_path import component_inputs


def test_inputs():
    document, profile, audit = component_inputs()
    source, _, prior, _ = component_bundle(document, profile, audit)
    proposal = {'reviewed': False, 'selected': {'center': {'x': 1370, 'y': 731},
        'approximateSourceChecksPassed': True, 'sampledGroundConnection': True, 'nativePlacementVerified': False},
        'radii': {'spread': 225, 'defend': 375, 'chase': 500}}
    return source, profile, prior, proposal


class TankPreparationTests(unittest.TestCase):
    def test_campaign_map_and_persona_must_match(self):
        text = 'Campaign CHALLENGE_0\nIsChallengeCampaign yes\nMission Mission04\nMap Maps\\GC_TankGeneral\\GC_TankGeneral.map\nEnd\nEnd\n'
        value = campaign_mission(text, 'CHALLENGE_0', 'GC_TankGeneral')
        self.assertEqual(value['mission'], 'Mission04')
        with self.assertRaises(ValueError): campaign_mission(text, 'CHALLENGE_3', 'GC_TankGeneral')
        with self.assertRaises(ValueError): campaign_mission(text.replace('yes', 'no'), 'CHALLENGE_0', 'GC_TankGeneral')
        info = persona('GeneralPersona0\n PlayerTemplate = FactionAmericaAirForceGeneral\n Campaign = CHALLENGE_0\nEND\n', 'FactionAmericaAirForceGeneral')
        self.assertEqual(info['campaign'], 'CHALLENGE_0')

    def test_team_owner_comes_from_mutual_enemy_side_not_teamplayer1(self):
        data = {'sides': [{'properties': {'playerName': 'ThePlayer', 'playerFaction': 'FactionChina', 'playerEnemies': 'AIOpponent'}},
                          {'properties': {'playerName': 'AIOpponent', 'playerFaction': 'FactionChinaTankGeneral', 'playerEnemies': 'ThePlayer'}}],
                'teams': [{'teamName': 'teamAIOpponent', 'teamOwner': 'AIOpponent'}]}
        self.assertEqual(resolve_teams(data)['enemyMapName'], 'AIOpponent')
        data['sides'][1]['properties']['playerEnemies'] = ''
        with self.assertRaises(ValueError): resolve_teams(data)

    def test_launch_review_never_authorizes_or_creates_flags(self):
        mission = {'isChallengeCampaign': True, 'map': 'Maps\\GC_TankGeneral\\GC_TankGeneral.map'}
        review = launch_review(0, (0, 3, 6), mission)
        self.assertFalse(review['authorized'])
        self.assertFalse(review['flagFilesCreated'])
        self.assertIn('-apSmokeChallenge', review['proposedArguments'])
        self.assertEqual(review['proposedArguments'][review['proposedArguments'].index('-file') + 1], mission['map'])
        self.assertIn('Runtime-Smoke-Complete.json', review['forbiddenFiles'])
        with self.assertRaises(ValueError): launch_review(3, (0, 3, 6), mission)
        with self.assertRaises(ValueError): launch_review(0, (2, 3, 6), mission)

    def test_only_separate_center_changes_and_ids_hold_profile_remain(self):
        args = test_inputs()
        before = deepcopy(args)
        bundle, slot, _ = compile_test_content(*args)
        self.assertEqual(args, before)
        self.assertEqual(bundle['camps'][0]['units'], args[2]['camps'][0]['units'])
        self.assertEqual(slot['maps']['tank']['clusters'][0]['requiredMissionGate'], 'hold')
        self.assertEqual(bundle['counters'], [])
        self.assertTrue(slot['placementReviewRequired'])
        self.assertFalse(slot['launchAuthorized'])

    def test_bad_placement_and_changed_radii_do_not_get_promoted(self):
        for change in ({'selected': None}, {'reviewed': True}, {'radii': {'spread': 100, 'defend': 375, 'chase': 500}}):
            args = list(test_inputs())
            args[3].update(change)
            with self.assertRaises(ValueError): compile_test_content(*args)

    def test_minimal_player_fixture_no_money_or_progress(self):
        source, _, _, _ = test_inputs()
        unit = deepcopy(source['unitBuildRules'][0])
        unit.update(unitId='airforce_md', gameCodeLabels=['AirF_AmericaInfantryMissileDefender'], faction='USA', general='Air Force',
                    allRequiredItemIds=['Shared_RocketInfantry', 'Shared_Barracks', 'Shared_CommandCenters'])
        unit['sourceBuildFacts'].update(engineLabel='AirF_AmericaInfantryMissileDefender',
            startingItemIds=['Shared_Barracks', 'Shared_CommandCenters'],
            paths=[{'general': 'Air Force', 'producer': 'AirF_AmericaBarracks', 'requirements': {'all': [{'item': 'Shared_RocketInfantry'}]}}])
        source['unitBuildRules'].append(unit)
        slot = {'seedId': 'TEST', 'slotName': 'Test', 'sessionNonce': 'Test', 'starterGenerals': [0, 3, 6]}
        session, setup = player_fixture(source, slot)
        self.assertEqual(session['receivedItems'], [{'sequence': 0, 'kind': 'unlock_group', 'groupId': 'Shared_RocketInfantry'}])
        self.assertEqual(session['completedChecks'], [])
        self.assertEqual(session['completedLocations'], [])
        self.assertEqual(session['sessionOptions']['startingCashBonus'], 0)
        self.assertEqual(session['sessionOptions']['productionMultiplier'], 1)
        self.assertTrue(setup['physicalBarracksMustBeBuilt'])
        self.assertFalse(setup['promotionGranted'])

    def test_existing_packet_is_never_replaced(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            sentinel = out / 'previous.json'
            sentinel.write_bytes(b'unchanged')
            with self.assertRaises(ValueError): prepare(Namespace(out=out))
            self.assertEqual(sentinel.read_bytes(), b'unchanged')

    def make_packet(self, folder):
        package = Path(folder)
        challenge = package / 'Game/Data/INI/ChallengeMode/ChallengeMode.ini'
        challenge.parent.mkdir(parents=True)
        challenge.write_bytes(b'retail challenge fixture')
        inspection = package / 'Inspection/mission-source.json'
        inspection.parent.mkdir()
        inspection.write_text(json.dumps({'challengeModeSha256': sha(challenge)}))
        manifest = {'kind': 'generalsap_inert_tank_camp_check', 'runtimeReady': False,
                    'launchAuthorized': False, 'launched': False,
                    'files': {p.relative_to(package).as_posix(): sha(p) for p in (challenge, inspection)}}
        (package / 'package.json').write_text(json.dumps(manifest))
        return package, manifest

    def test_packet_hash_and_file_list_are_enforced(self):
        with tempfile.TemporaryDirectory() as folder:
            package, manifest = self.make_packet(folder)
            self.assertEqual(inspect_packet(package), manifest)
            stray = package / 'unlisted.txt'
            stray.write_bytes(b'stray')
            with self.assertRaisesRegex(ValueError, 'unlisted'): inspect_packet(package)
            stray.unlink()
            challenge = package / 'Game/Data/INI/ChallengeMode/ChallengeMode.ini'
            challenge.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'changed or escaped'): inspect_packet(package)

    def test_even_listed_active_files_are_rejected_case_insensitively(self):
        for name in ('Enable-Runtime-Smoke.FLAG', 'RUNTIME-SMOKE-COMPLETE.JSON',
                     'CombatLab.INI', 'UnlockableChecksDemo.ini', 'Options.INI'):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as folder:
                package, manifest = self.make_packet(folder)
                active = package / 'Game' / name
                active.write_bytes(b'active')
                manifest['files'][active.relative_to(package).as_posix()] = sha(active)
                (package / 'package.json').write_text(json.dumps(manifest))
                with self.assertRaisesRegex(ValueError, 'active userdata'): inspect_packet(package)

    def test_empty_active_userdata_folder_is_also_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            package, _ = self.make_packet(folder)
            (package / 'Game/UserData').mkdir()
            with self.assertRaisesRegex(ValueError, 'active userdata'): inspect_packet(package)

    def test_manifest_cannot_escape_packet(self):
        with tempfile.TemporaryDirectory() as folder:
            package, manifest = self.make_packet(str(Path(folder) / 'packet'))
            outside = Path(folder) / 'outside.txt'
            outside.write_bytes(b'not a packet input')
            manifest['files']['../outside.txt'] = sha(outside)
            (package / 'package.json').write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, 'changed or escaped'): inspect_packet(package)


if __name__ == '__main__':
    unittest.main()
