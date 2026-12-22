"""Synthetic file evidence only; no processes, game services or real save mutation."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import archipelago_tank_followup as tool
from archipelago_verify_offline_path import write_new


class TankFollowupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=tool.REPO/'build/archipelago', prefix='tank-followup-unit-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.assertTrue(self.root.is_relative_to(tool.REPO/'build/archipelago'))
        self.slot = {'seedId': 'test-seed'}
        write_new(self.root/'slot-template.json', self.slot)
        self.slot_bytes = (self.root/'slot-template.json').read_bytes()
        self.digest = hashlib.sha256(self.slot_bytes).hexdigest()
        profile = self.root/'case/player-case/Profile/UserData'
        self.packet = {'schemaVersion': 1, 'caseId': 'test-case', 'seedId': 'test-seed', 'slotName': 'test-player',
            'sessionNonce': 'test-nonce', 'slotSha256': self.digest, 'futureCase': str(self.root/'case'),
            'futureUserData': str(profile), 'easyRoots': ['cluster.tank.c02.u01', 'cluster.tank.c02.u02'],
            'roots': {'cluster.tank.c02.u01': {'locationId': 11}, 'cluster.tank.c02.u02': {'locationId': 12}},
            'receivedItems': [{'sequence': 0, 'kind': 'unlock_group', 'groupId': 'Shared_RocketInfantry'}],
            'sessionOptions': {'startingCashBonus': 0, 'productionMultiplier': 1, 'starterGenerals': [0, 3, 6]}}
        write_new(self.root/'packet.json', self.packet)
        shared = {'seedId': 'test-seed', 'slotName': 'test-player', 'sessionOptions': self.packet['sessionOptions'],
            'completedChecks': [], 'completedLocations': [], 'lastAppliedReceivedItemSequence': 0}
        save = {**deepcopy(shared), 'version': 5, 'lastImportedSessionNonce': 'test-nonce',
            'receivedVictoryMedals': [], 'receivedPromotions': [], 'receivedUpgrades': [],
            'localFallbackConsumedCount': 0, 'promotionMode': 'shuffled_optional', 'upgradeMode': 'free-v3',
            'unlockedUnits': ['AirF_AmericaInfantryMissileDefender'], 'unlockedGroupIds': ['Shared_RocketInfantry'],
            'unlockedBuildings': [], 'startingGenerals': [0, 3, 6], 'unlockedGenerals': [0, 3, 6]}
        outbound = {**deepcopy(shared), 'bridgeVersion': 1, 'stateVersion': 5, 'sessionNonce': 'test-nonce',
            'runtimeSpawnSource': 'Seed-Slot-Data.json sha256:'+self.digest}
        session = {**deepcopy(shared), 'sessionNonce': 'test-nonce', 'receivedItems': self.packet['receivedItems'],
            'promotionMode': 'shuffled_optional', 'upgradeMode': 'free-v3'}
        self.docs = {'save': save, 'outbound': outbound, 'session': session, 'slot': self.slot}

    def inspect(self, docs=None):
        return tool.inspect_state(self.packet, docs or self.docs, self.digest)

    def write_profile(self, docs):
        profile = Path(self.packet['futureUserData'])
        for key, name in tool.FILES.items():
            path = profile/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(self.slot_bytes if key == 'slot' else json.dumps(docs[key]).encode())
        log = self.root/'case/runtime/Game/DebugLogFile.txt'
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text('\n'.join(f'[Archipelago] Runtime check complete: {key} source=spawned-kill'
                                 for key in docs['save']['completedChecks']))
        return profile

    def series(self, *, multiple=False, mutate=None):
        folders = []
        for phase in tool.PHASES:
            docs = deepcopy(self.docs)
            checks = [] if phase == 'before_fight' else self.packet['easyRoots'][:2 if multiple else 1]
            docs['save']['completedChecks'] = checks[:]
            docs['outbound']['completedChecks'] = checks[:]
            if phase == 'after_bridge_replay':
                docs['session']['completedChecks'] = checks[:]
                docs['session']['completedLocations'] = [self.packet['roots'][k]['locationId'] for k in checks]
            if mutate:mutate(phase, docs)
            self.write_profile(docs)
            folder = self.root/phase
            tool.capture(self.root/'packet.json', phase, folder)
            folders.append(folder)
        return folders

    def test_real_shape_optional_session_arrays_can_be_absent(self):
        self.assertEqual(self.inspect()['completedChecks'], [])

    def test_reject_wrong_session_policy_settings_and_receipt(self):
        cases = [('save', 'seedId', 'wrong'), ('outbound', 'sessionNonce', 'wrong'),
                 ('session', 'upgradeMode', 'earned'), ('save', 'lastAppliedReceivedItemSequence', 1),
                 ('save', 'receivedVictoryMedals', [3]), ('save', 'localFallbackConsumedCount', 1),
                 ('session', 'receivedItems', []), ('outbound', 'sessionOptions', {})]
        for key, field, value in cases:
            with self.subTest(field=field):
                docs = deepcopy(self.docs);docs[key][field] = value
                with self.assertRaises(ValueError):self.inspect(docs)

    def test_reject_wrong_slot_and_spawn_source(self):
        with self.assertRaises(ValueError):tool.inspect_state(self.packet, self.docs, 'wrong')
        self.docs['outbound']['runtimeSpawnSource'] = 'legacy-demo'
        with self.assertRaises(ValueError):self.inspect()

    def test_reject_duplicates_unknown_roots_children_and_mission_checks(self):
        for checks in (['cluster.tank.c02.u01']*2, ['mission.tank.victory'], ['child.1'], ['cluster.tank.c00.u01']):
            with self.subTest(checks=checks):
                docs = deepcopy(self.docs)
                for kind in ('save', 'outbound'):docs[kind]['completedChecks'] = checks[:]
                with self.assertRaises(ValueError):self.inspect(docs)

    def test_reject_unsettled_save_and_wrong_location(self):
        self.docs['save']['completedChecks'] = ['cluster.tank.c02.u01']
        with self.assertRaises(ValueError):self.inspect()
        self.docs['outbound']['completedChecks'] = ['cluster.tank.c02.u01']
        self.docs['outbound']['completedLocations'] = [999]
        with self.assertRaises(ValueError):self.inspect()

    def test_capture_is_read_only_and_refuses_replacement(self):
        profile = self.write_profile(self.docs)
        before = {str(p): p.read_bytes() for p in profile.rglob('*') if p.is_file()}
        output = self.root/'capture'
        tool.capture(self.root/'packet.json', 'before_fight', output)
        self.assertEqual(before, {str(p): p.read_bytes() for p in profile.rglob('*') if p.is_file()})
        with self.assertRaises(ValueError):tool.capture(self.root/'packet.json', 'before_fight', output)

    def test_capture_rejects_smoke_flags_and_profile_output(self):
        profile = self.write_profile(self.docs)
        with self.assertRaises(ValueError):tool.capture(self.root/'packet.json', 'before_fight', profile/'evidence')
        (profile/'Archipelago/Enable-Runtime-Smoke.flag').write_bytes(b'')
        with self.assertRaises(ValueError):tool.capture(self.root/'packet.json', 'before_fight', self.root/'blocked')

    def test_valid_series_maps_any_easy_root_without_accepting_gameplay(self):
        # The killed root need not be u01.
        self.packet['easyRoots'].reverse()
        (self.root/'packet.json').write_text(json.dumps(self.packet))
        report = tool.compare(self.root/'packet.json', self.series())
        self.assertEqual(report['mappedLocationIds'], [12])
        self.assertFalse(report['gameplayAccepted']);self.assertFalse(report['serverAcknowledged'])

    def test_multiple_real_kills_are_counted_individually(self):
        result = tool.compare(self.root/'packet.json', self.series(multiple=True))
        self.assertEqual(result['mappedLocationIds'], [11, 12])

    def test_missing_trial_order_and_tampered_checkpoint_rejected(self):
        folders = self.series()
        with self.assertRaises(ValueError):tool.compare(self.root/'packet.json', folders[:3])
        with self.assertRaises(ValueError):tool.compare(self.root/'packet.json', list(reversed(folders)))
        (folders[1]/'save.json').write_text('{}')
        with self.assertRaises(ValueError):tool.compare(self.root/'packet.json', folders)

    def test_no_kill_cannot_be_a_pass(self):
        folders=[]
        for phase in tool.PHASES:
            self.write_profile(self.docs);folder=self.root/phase
            tool.capture(self.root/'packet.json', phase, folder);folders.append(folder)
        with self.assertRaisesRegex(ValueError, 'No natural kill'):tool.compare(self.root/'packet.json', folders)

    def test_reload_cannot_lose_progress(self):
        def lose(phase, docs):
            if phase == 'after_reload':
                docs['save']['completedChecks']=[];docs['outbound']['completedChecks']=[]
        folders=self.series(mutate=lose)
        with self.assertRaisesRegex(ValueError, 'Progress changed'):tool.compare(self.root/'packet.json', folders)

    def test_reload_cannot_add_an_unlock(self):
        def add(phase, docs):
            if phase == 'after_reload':docs['save']['unlockedUnits'].append('UnreceivedTank')
        folders=self.series(mutate=add)
        with self.assertRaisesRegex(ValueError, 'permissions'):tool.compare(self.root/'packet.json', folders)

    def test_missing_kill_trace_and_bad_bridge_mapping_rejected(self):
        docs=deepcopy(self.docs)
        for kind in ('save','outbound'):docs[kind]['completedChecks']=['cluster.tank.c02.u01']
        self.write_profile(docs)
        (self.root/'case/runtime/Game/DebugLogFile.txt').write_text('source=runtime-smoke')
        with self.assertRaisesRegex(ValueError, 'kill trace'):
            tool.capture(self.root/'packet.json','after_kill',self.root/'missing-trace')
        def wrong(phase, value):
            if phase=='after_bridge_replay':value['session']['completedLocations']=[]
        folders=self.series(mutate=wrong)
        with self.assertRaisesRegex(ValueError, 'map exactly'):tool.compare(self.root/'packet.json',folders)

    def test_bridge_replay_cannot_rewind_or_invent_receipts(self):
        docs=deepcopy(self.docs);docs['session']['lastAppliedReceivedItemSequence']=99
        with self.assertRaisesRegex(ValueError, 'cursor'):self.inspect(docs)
        def rewind(phase, value):
            if phase=='after_bridge_replay':value['session']['lastAppliedReceivedItemSequence']=-1
        folders=self.series(mutate=rewind)
        with self.assertRaisesRegex(ValueError, 'receipt metadata'):tool.compare(self.root/'packet.json',folders)

    def test_bridge_placeholder_can_stay_unapplied_while_native_receipt_is_committed(self):
        self.docs['session']['lastAppliedReceivedItemSequence']=-1
        result=tool.compare(self.root/'packet.json',self.series())
        self.assertTrue(result['fileProgressConsistent'])
        self.assertFalse(result['gameplayAccepted'])

    def test_prepare_refuses_existing_output_before_reading_inputs(self):
        with self.assertRaisesRegex(ValueError, 'NEW output'):
            tool.prepare(Path('missing'),Path('missing'),Path('missing'),self.root)


if __name__ == '__main__':unittest.main()
