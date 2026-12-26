import json
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
from archipelago_inspect_tank_pathfinder_observation import inspect, REQUIRED_GROUPS

RUN = '387d63e1e39244949dcdbf8075f72053'


def row(sequence, event='state', science='', result=-1):
    return {'schemaVersion': 1, 'kind': 'tank_pathfinder_observation',
        'caseId': 'tank-pathfinder-evidence-v1', 'runId': RUN, 'sequence': sequence,
        'frame': 100 + sequence, 'event': event, 'playerIndex': 1, 'rank': 3,
        'xp': 1500, 'points': 1, 'money': 1000, 'pathfinderCost': 1,
        'pathfinderOwned': False, 'pathfinderPurchasable': True, 'unitUnlocked': True,
        'unitBuildable': False, 'purchaseResult': result, 'purchasedScience': science,
        'unlockedGroups': sorted(REQUIRED_GROUPS | {'Shared_Barracks'})}


def encode(*rows):
    return b''.join((json.dumps(item) + '\n').encode() for item in rows)


def scored(sequence, event, victim_id=42):
    value = row(sequence, event)
    value['schemaVersion'] = 2
    value['kill'] = {'killerId': 19, 'victimId': victim_id, 'victimOwner': 3,
                     'victimUnderConstruction': False, 'registeredSpawn': False, 'victimCheckId': '',
                     'killerTemplate': 'AirF_AmericaInfantryMissileDefender',
                     'victimTemplate': 'Tank_ChinaTankBattleMaster'}
    return value


def current(value):
    value.update(schemaVersion=3, kill=value.get('kill'), change=None,
        pathfinderPrerequisitesMet=True, pathfinderHidden=False, pathfinderDisabled=False,
        context={'seedId': 'OFFLINE-TANK-PATHFINDER-20261026', 'slotName': 'TankPathfinderReview',
                 'sessionNonce': 'tank-pathfinder-prepared-not-live', 'sourceHash': 'a' * 64,
                 'combatProfileHash': 'b' * 64, 'mapPath': r'Maps\GC_TankGeneral\GC_TankGeneral.map',
                 'campaign': 'CHALLENGE_0', 'mission': 'Mission04', 'saveMapPath': '',
                 'playerTemplate': 'FactionAmericaAirForceGeneral', 'saveReloadVerified': False})
    return value


def boundary(sequence, event):
    return {'schemaVersion': 1, 'kind': 'tank_pathfinder_lifecycle',
        'caseId': 'tank-pathfinder-evidence-v1', 'runId': RUN, 'sequence': sequence, 'event': event}


class PathfinderObservationTests(unittest.TestCase):
    def test_paired_purchase_is_never_qualified_evidence(self):
        result = inspect(encode(row(0), row(1, 'purchase_before', 'SCIENCE_Pathfinder'),
                                row(2, 'purchase_after', 'SCIENCE_Pathfinder', 1)), RUN)
        self.assertEqual(result['pathfinderPurchaseAttempts'], 1)
        self.assertFalse(result['pendingPurchase'])
        self.assertFalse(result['evidenceQualified'])
        self.assertFalse(result['completeRunVerified'])

    def test_interrupted_purchase_is_retained_as_incomplete(self):
        result = inspect(encode(row(0, 'purchase_before', 'SCIENCE_Pathfinder')), RUN)
        self.assertTrue(result['pendingPurchase'])
        self.assertFalse(result['evidenceQualified'])

    def test_corrupt_and_cross_case_records_fail(self):
        valid = encode(row(0))
        with self.assertRaises(ValueError): inspect(valid[:-1], RUN)
        with self.assertRaises(ValueError): inspect(valid, '0' * 32)
        with self.assertRaises(ValueError): inspect(encode(row(1)), RUN)
        with self.assertRaises(ValueError): inspect(encode(row(0, 'purchase_after', 'SCIENCE_Pathfinder', 1)), RUN)
        with self.assertRaises(ValueError): inspect(valid.replace(b'"rank": 3', b'"rank": 3, "rank": 4'), RUN)
        bad = row(0); bad['xp'] = True
        with self.assertRaises(ValueError): inspect(encode(bad), RUN)

    def test_scored_kill_and_mission_action_are_not_completion_proof(self):
        action = row(2, 'script_victory_action')
        action.update(schemaVersion=2, kill=None)
        result = inspect(encode(scored(0, 'kill_before'), scored(1, 'kill_after'), action), RUN)
        self.assertEqual(result['scoredKillPairs'], 1)
        self.assertEqual(result['missionActions'], ['script_victory_action'])
        self.assertFalse(result['killAttributionVerified'])
        self.assertFalse(result['completeRunVerified'])
        self.assertFalse(result['evidenceQualified'])

    def test_kill_pair_rejects_different_victim_and_reports_interruption(self):
        with self.assertRaises(ValueError):
            inspect(encode(scored(0, 'kill_before'), scored(1, 'kill_after', 43)), RUN)
        self.assertTrue(inspect(encode(scored(0, 'kill_before')), RUN)['pendingKill'])

    def test_script_action_and_kill_schema_are_strict(self):
        bad = scored(0, 'kill_before'); bad['kill']['victimOwner'] = False
        with self.assertRaises(ValueError): inspect(encode(bad), RUN)
        bad = row(0, 'script_defeat_action'); bad.update(schemaVersion=2, kill={'victimId': 2})
        with self.assertRaises(ValueError): inspect(encode(bad), RUN)
        bad = row(0, 'script_defeat_action')
        with self.assertRaises(ValueError): inspect(encode(bad), RUN)

    def test_real_change_events_can_occur_inside_scored_kill(self):
        before = current(scored(0, 'kill_before'))
        changed = current(row(1, 'xp_changed'))
        changed['change'] = {'requested': 40, 'before': 1460, 'after': 1500}
        after = current(scored(2, 'kill_after'))
        result = inspect(encode(before, changed, after), RUN)
        self.assertEqual(result['scoredKillPairs'], 1)
        self.assertEqual(result['nativeChangeEvents'], 1)
        self.assertEqual(result['xpChangesWithoutScoredKillContext'], 0)
        self.assertFalse(result['evidenceQualified'])

    def test_clear_and_engine_return_observe_exit_without_proving_victory(self):
        rows = (current(row(0)), current(row(1, 'pre_clear_state')),
                boundary(2, 'game_data_clear_begin'), boundary(3, 'ap_reset_after_clear'),
                boundary(4, 'application_quit_requested'), boundary(5, 'engine_execute_returned'))
        result = inspect(encode(*rows), RUN)
        self.assertTrue(result['engineReturnObserved'])
        self.assertTrue(result['gameDataClearObserved'])
        self.assertFalse(result['completeRunVerified'])
        self.assertEqual(result['missionActions'], [])
        with self.assertRaises(ValueError): inspect(encode(*rows, current(row(6))), RUN)

    def test_native_context_changes_and_incorrect_deltas_fail(self):
        bad = current(row(1)); bad['context']['mapPath'] = 'GC_LaserGeneral.map'
        with self.assertRaises(ValueError): inspect(encode(current(row(0)), bad), RUN)
        bad = current(row(0, 'points_changed')); bad['change'] = {'requested': -1, 'before': 2, 'after': 7}
        with self.assertRaises(ValueError): inspect(encode(bad), RUN)
        bad = current(row(0)); bad['context']['saveReloadVerified'] = True
        with self.assertRaises(ValueError): inspect(encode(bad), RUN)
        with self.assertRaises(ValueError): inspect(encode(boundary(0, 'engine_execute_returned')), RUN)

    def test_unknown_xp_sources_stay_visible(self):
        changed = current(row(0, 'xp_changed'))
        changed['change'] = {'requested': 40, 'before': 1460, 'after': 1500}
        result = inspect(encode(changed), RUN)
        self.assertEqual(result['xpChangesWithoutScoredKillContext'], 1)
        self.assertFalse(result['killAttributionVerified'])

    def test_expected_native_row_fits_record_limit(self):
        value = current(scored(0, 'kill_after'))
        value['unlockedGroups'] = sorted(REQUIRED_GROUPS | {'Shared_Barracks', 'Shared_CommandCenters',
                                                          'Shared_RifleInfantry', 'Shared_SupplyCenters'})
        value['context']['mapPath'] = (r'C:\Users\Matt\.codex\worktrees\19f6\GeneralsAP\build\archipelago'
            r'\tank-mission-xp-20261026-a\runtime\Game\Maps\GC_TankGeneral\GC_TankGeneral.map')
        self.assertLessEqual(len((json.dumps(value, separators=(',', ':')) + '\n').encode()), 2048)

    def test_recording_contract_is_passive_and_bounded(self):
        root = SCRIPTS.parent / 'GeneralsMD/Code/GameEngine'
        header = (root / 'Include/GameLogic/TankPathfinderObservation.h').read_text()
        state = (root / 'Source/GameLogic/ArchipelagoState.cpp').read_text()
        core_dispatch = SCRIPTS.parent / 'Core/GameEngine/Source/GameLogic/System/GameLogicDispatch.cpp'
        dispatch = (core_dispatch if core_dispatch.is_file() else (root / 'Source/GameLogic/System/GameLogicDispatch.cpp')).read_text()
        self.assertIn('_O_CREAT | _O_EXCL', header)
        self.assertIn('m_sequence >= 512', header)
        self.assertIn('m_lineBytes = slotHash.empty() ? 2048 : 8192', header)
        self.assertIn('line.size() + 1 > m_lineBytes', header)
        self.assertIn('std::fflush(m_file)', header)
        self.assertIn('line.find(\'\\n\')', header)
        start = state.index('void ArchipelagoState::observeTankPathfinder(')
        end = state.index('\nBool ArchipelagoState::', start)
        observer = state[start:end]
        for forbidden in ('addScience(', 'addSkillPoints(', 'attemptToPurchaseScience(', 'deposit('):
            self.assertNotIn(forbidden, observer)
        self.assertIn('m_promotionMode == "earned"', observer)
        self.assertIn('FactionAmericaAirForceGeneral', observer)
        self.assertIn('SCIENCE_Pathfinder', observer)
        self.assertIn('AirF_AmericaInfantryPathfinder', observer)
        player_var = 'msgPlayer' if 'observeTankPathfinder(msgPlayer, 1, science, -1)' in dispatch else 'thisPlayer'
        before = dispatch.index(f'observeTankPathfinder({player_var}, 1, science, -1)')
        purchase = dispatch.index(f'{player_var}->attemptToPurchaseScience(science)', before)
        after = dispatch.index(f'observeTankPathfinder({player_var}, 2, science,', purchase)
        self.assertLess(before, purchase)
        self.assertLess(purchase, after)
        obj = (root / 'Source/GameLogic/Object/Object.cpp').read_text()
        start = obj.index('void Object::scoreTheKill(')
        before = obj.index('observeTankPathfinder(controller, 3,', start)
        award = obj.index('controller->addSkillPointsForKill(this, victim)', before)
        after = obj.index('observeTankPathfinder(controller, 4,', award)
        self.assertLess(before, award)
        self.assertLess(award, after)
        actions = (root / 'Source/GameLogic/ScriptEngine/ScriptActions.cpp').read_text()
        for kind, callback in (('VICTORY', 5), ('DEFEAT', 6), ('QUICKVICTORY', 7)):
            start = actions.index('case ScriptAction::' + kind + ':')
            end = actions.index('return;', start)
            self.assertIn('observeTankPathfinder(NULL, ' + str(callback), actions[start:end])
        player = (root / 'Source/Common/RTS/Player.cpp').read_text()
        for event in (8, 9, 10, 11, 12, 14):
            self.assertIn('observeTankPathfinder(this, ' + str(event), player)
        main = (root / 'Source/Common/GameMain.cpp').read_text()
        self.assertLess(main.index('TheGameEngine->execute();'), main.index('observeTankPathfinderBoundary(1)'))
        clear = dispatch.index('void GameLogic::clearGameData(')
        self.assertLess(dispatch.index('observeTankPathfinderBoundary(0)', clear),
                        dispatch.index('setClearingGameData( TRUE )', clear))


if __name__ == '__main__':
    unittest.main()
