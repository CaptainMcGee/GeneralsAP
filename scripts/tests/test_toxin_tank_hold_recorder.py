"""Synthetic recorder contract and data joins. These tests establish no gameplay."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from archipelago_inspect_toxin_tank_hold import room_receipt, status_receipt
from _foundry_offline import mission_recorder as recorder


SCORPION, QUAD = recorder.DEFENDERS
RUN_ID = 'f' * 32
IDENTITY = dict(seedId='synthetic-room', slotName='synthetic-slot', sessionNonce='synthetic-nonce',
    sourceHash='a' * 64, combatProfileHash='b' * 64)
PINS = {key: '1' * 64 for key in recorder.RUNTIME_PINS}
PLAYER = 1


def context():
    units = [{'apLocationId': address, 'runtimeKey': f'cluster.tank.c00.u{index:02}',
              'rootId': f'synthetic-root-{index}', 'defenderTemplate': ('Tank_ChinaInfantryTankHunter'
              if index < 5 else 'Tank_ChinaTankBattleMaster')}
             for index, address in enumerate(range(270040001, 270040009), 1)]
    history = {'schemaVersion': 1, 'kind': 'generalsap_received_item_history', **IDENTITY, 'items': [
        dict(sequence=index, sourcePlayer=PLAYER, apItemId=item, sourceLocationId=location)
        for index, (location, item) in enumerate(recorder.EARNED_ITEMS.items())]}
    slot = {'version': 3, **IDENTITY, 'startingMoneyPolicy': {'initialCash': 5000},
        'missionEntryPolicy': {'schemaVersion': 1, 'mode': 'pair_specific', 'startingGeneral': 6,
                               'startingOpponent': 'tank', 'enabledGenerals': [6]},
        'maps': {'tank': {'mapSlot': 3, 'clusters': [
            {'tier': 'medium', 'requiredMissionGate': 'hold',
             'requiredWeaknesses': ['anti_tank', 'anti_rocket_infantry'], 'units': units}]}}}
    return slot, history


def as_bytes(value):
    return json.dumps(value).encode()


def native_object(id, template, x=100, y=100, usable=True):
    return dict(id=id, template=template, x=x, y=y, usable=usable)


def trace(binding, medium=False):
    rows = []
    dock = native_object(1, 'Chem_GLASupplyStash')
    dealer = native_object(2, 'Chem_GLAArmsDealer')
    worker = native_object(3, 'GLAInfantryWorker')
    defenders = [native_object(10 + index, template) for index, template in enumerate(
        (SCORPION, SCORPION, QUAD, SCORPION))]
    tank = native_object(22, 'Tank_ChinaTankBattleMaster')
    basic_survivors = [dealer, worker]

    def row(event, frame, **data):
        rows.append(dict(schemaVersion=1, kind='tank_hold_observation', runId=RUN_ID, sequence=len(rows),
            receiptSequence=7, event=event, frame=frame, **data))

    def action(event, frame, subject, other, *, amount=0, order=0, template='', dock_obj=None, **data):
        row(event, frame, amount=amount, order=order, product=template, subject=subject,
            other=other, dock=dock_obj, cash=600, **data)

    row('opening', 1, **IDENTITY, slotDataHash=binding['slotDataHash'], groups=sorted(recorder.EARNED_GROUPS),
        cash=5000, playerTemplate='FactionGLAToxinGeneral', campaign='CHALLENGE_1', mission='Mission03',
        mapPath=r'Maps\GC_TankGeneral\GC_TankGeneral.map', script='Give_Player $_NORM', dockRadius=150,
        entryKey='toxin:tank', entryMode='pair_specific', survivors=[worker],
        mediumRoots=[{key: value for key, value in root.items() if key != 'template'}
            for root in binding['mediumRoots']])
    for frame, structure, cost in ((2, dock, 1500), (3, dealer, 2500)):
        action('paid_build_order', frame, worker, {**structure, 'usable': False},
            amount=cost, template=structure['template'])
    for i, unit in enumerate(defenders, 1):
        if i == 3:
            action('dock_deposit', 49, dock, worker, amount=75, dock_obj=dock, survivors=basic_survivors)
            action('first_dock_damage', 50, worker, tank, amount=5, dock_obj=dock, survivors=basic_survivors)
            action('dock_deposit', 51, dock, worker, amount=75, dock_obj=dock, survivors=basic_survivors)
        frame = i * 20
        action('paid_queue', frame, dealer, dealer, amount=600, order=i, template=unit['template'])
        action('paid_completion', frame + 8, dealer, unit, amount=600, order=i, template=unit['template'])
        row('dock_arrival', frame + 9, subject=unit, dock=dock, survivors=[*basic_survivors, unit])
    if medium:
        target = binding['mediumRoots'][6]
        victim = native_object(100, target['template'], 1000, usable=False)
        attacker = native_object(101, SCORPION, 990)
        scout = native_object(102, QUAD, 995)
        action('medium_root', 90, attacker, victim, survivors=[*basic_survivors, defenders[-1]],
            expedition=[attacker, scout], **{key: target[key] for key in ('location', 'runtimeKey', 'root')})
    row('application_quit_requested', 92)
    row('game_data_clear_begin', 92, dock=dock, survivors=basic_survivors)
    row('ap_reset_after_clear', 0)
    row('engine_execute_returned', 0)
    return rows


def serialize(rows):
    return b''.join(as_bytes({**row, 'sequence': sequence}) + b'\n' for sequence, row in enumerate(rows))


class ToxinTankRecorderTests(unittest.TestCase):
    def setUp(self):
        self.slot, self.history = context()
        self.binding = self.bind()
        self.rows = trace(self.binding)

    def bind(self):
        return recorder.prepare_toxin_tank_binding(as_bytes(self.slot), self.history, PINS, RUN_ID, PLAYER)

    def check(self, rows=None, *, raw=None, settlement=None, pins=PINS, **evidence):
        data = raw if raw is not None else serialize(rows if rows is not None else self.rows)
        return recorder.inspect_toxin_tank_visit(data, self.binding, pins, {
            'runId': RUN_ID, 'exitCode': 0, 'forcedCleanup': False, 'executableSha256': PINS['executableSha256'],
            'observationSha256': hashlib.sha256(data).hexdigest(), **(settlement or {})}, **evidence)

    def test_eligible_exact_earned_inventory_and_entry_stay_separate_from_admission(self):
        result = self.check()
        self.assertTrue(result['holdChecksMatched'])
        self.assertEqual(result['firstHostileDamage']['frame'], 50)
        self.assertEqual(result['firstDepositAfterContact']['frame'], 51)
        self.assertEqual(result['recovery']['replacementIds'], [13])
        self.assertFalse(result['admissionAllowed'])
        self.assertFalse(result['apReachabilityEstablished'])
        self.assertEqual(result['mediumAcknowledgements'], [])

        self.slot['missionEntryPolicy'].update(startingGeneral=0, enabledGenerals=[0, 6])
        with self.assertRaisesRegex(ValueError, 'No earned or starting Toxin'):
            self.bind()
        self.history['items'].append(dict(sequence=8, sourcePlayer=PLAYER,
            apItemId=270190006, sourceLocationId=270000003))
        with self.assertRaisesRegex(ValueError, 'Tank entry'):
            self.bind()
        self.history['items'].append(dict(sequence=9, sourcePlayer=PLAYER,
            apItemId=270190251, sourceLocationId=270000004))
        self.assertEqual(self.bind()['receiptSequence'], 9)

    def test_exchanged_reward_and_wrong_cost_refuse_binding(self):
        self.history['items'][0]['apItemId'] = 270100001
        with self.assertRaisesRegex(ValueError, 'placements or inventory differ'):
            self.bind()
        self.history = context()[1]
        self.slot['startingMoneyPolicy']['initialCash'] = 3000
        with self.assertRaisesRegex(ValueError, '5,000 slot'):
            self.bind()

    def test_incomplete_saturated_or_mismatched_rows_fail_closed(self):
        rows = self.rows
        data = serialize(rows)
        padded = rows[:1] + [copy.deepcopy(rows[1]) for _ in range(511)]
        changed = [{**rows[0], 'slotDataHash': '0' * 64}, *rows[1:]]
        wrong_inventory = [{**rows[0], 'receiptSequence': 8}, *rows[1:]]
        wrong_nonce = [{**rows[0], 'sessionNonce': 'other'}, *rows[1:]]
        for label, raw in [('truncated', data[:-1]), ('saturated', serialize(padded)),
                           ('wrong identity', serialize(changed)), ('wrong inventory', serialize(wrong_inventory)),
                           ('wrong nonce', serialize(wrong_nonce)), ('duplicate', data.replace(
                            b'"sequence": 0', b'"sequence": 0, "sequence": 0', 1)),
                           ('no engine return', serialize(rows[:-1]))]:
            with self.subTest(label=label), self.assertRaises(ValueError):
                self.check(raw=raw)
        with self.assertRaisesRegex(ValueError, 'changed'):
            self.check(pins={**PINS, 'mapSha256': '2' * 64})
        with self.assertRaisesRegex(ValueError, 'settlement'):
            self.check(settlement={'forcedCleanup': True})

    def test_no_recovery_without_paid_arrival_deposit_and_surviving_builder(self):
        arrival = [row for row in self.rows if row['event'] == 'dock_arrival'][-1]
        lost_builder = [row if row is not arrival else {**row, 'survivors': row['survivors'][::2]} for row in self.rows]
        early_deposits = [row for row in self.rows if not (row['event'] == 'dock_deposit' and row['frame'] > 50)]
        lost_defender = [row for row in self.rows if row is not arrival]
        extra_receipt = [row if row['frame'] < 51 else {**row, 'receiptSequence': 8} for row in self.rows]
        barracks = {**self.rows[2], 'product': 'Chem_GLABarracks',
            'other': {**self.rows[2]['other'], 'id': 88, 'template': 'Chem_GLABarracks'}}
        barracks_first = [*self.rows[:2], barracks, *self.rows[2:]]
        for variant in (lost_builder, early_deposits, lost_defender, extra_receipt, barracks_first):
            report = self.check(variant)
            self.assertFalse(report['holdChecksMatched'])
            self.assertFalse(report['admissionAllowed'])
        completion = next(row for row in self.rows if row['event'] == 'paid_completion')
        mismatched = [row if row is not completion else {**row, 'order': 0} for row in self.rows]
        with self.assertRaisesRegex(ValueError, 'does not match an earlier paid order'):
            self.check(mismatched)

    def test_medium_root_and_server_acknowledgement_remain_distinct(self):
        rows = trace(self.binding, medium=True)
        outbound = {**IDENTITY, 'completedChecks': ['cluster.tank.c00.u07']}
        inbound = {**outbound, 'slotDataHash': self.binding['slotDataHash'], 'completedLocations': [270040007]}
        server = {**IDENTITY, 'runId': RUN_ID, 'roomSeedSha256': PINS['roomSeedSha256'], 'player': PLAYER,
            'sourceSha256': '6' * 64, 'source': 'authenticated-ap-packets', 'checkedBefore': list(recorder.EARNED_ITEMS),
            'submitted': [270040007], 'acknowledged': [270040007]}
        good = self.check(rows, native_outbound=outbound, bridge_inbound=inbound, server=server)
        self.assertEqual(good['mediumAcknowledgements'][0]['serverLocationId'], 270040007)
        self.assertEqual(good['mediumAcknowledgements'][0]['nativeRuntimeKey'], 'cluster.tank.c00.u07')
        self.assertEqual(good['mediumIssues'], ())
        lost_ack = self.check(rows, native_outbound=outbound, bridge_inbound=inbound,
            server={**server, 'acknowledged': [270040008]})
        self.assertTrue(lost_ack['holdChecksMatched'])
        self.assertEqual(lost_ack['mediumAcknowledgements'], [])
        self.assertIn('medium_acknowledgements_incomplete', lost_ack['mediumIssues'])
        root = next(row for row in rows if row['event'] == 'medium_root')
        root['expedition'].pop()
        no_separate_party = self.check(rows, native_outbound=outbound, bridge_inbound=inbound, server=server)
        self.assertIn('medium_separate_party_unestablished:270040007', no_separate_party['mediumIssues'])
        root['runtimeKey'] = 'cluster.tank.c00.u08'
        with self.assertRaisesRegex(ValueError, 'does not match the selected root'):
            self.check(rows, native_outbound=outbound, bridge_inbound=inbound, server=server)

    def test_original_server_trace_counts_only_ack_after_submission(self):
        connected = {'direction': 'received', 'packet': {'cmd': 'Connected', 'slot': PLAYER,
            'slot_data': IDENTITY, 'checked_locations': list(recorder.EARNED_ITEMS)}}
        submit = {'direction': 'sent', 'packet': {'cmd': 'LocationChecks', 'locations': [270040007, 270040008]}}
        premature = {'direction': 'received', 'packet': {'cmd': 'RoomUpdate', 'checked_locations': [270040008]}}
        ack = {'direction': 'received', 'packet': {'cmd': 'RoomUpdate', 'checked_locations': [270040007]}}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'synthetic-packets.ndjson'
            path.write_bytes(b'\n'.join(map(as_bytes, (connected, premature, submit, ack))) + b'\n')
            self.assertEqual(room_receipt(path, self.binding)['acknowledged'], [270040007])
            connected['packet']['slot'] = 2
            path.write_bytes(as_bytes(connected) + b'\n')
            with self.assertRaisesRegex(ValueError, 'crosses authenticated slots'):
                room_receipt(path, self.binding)

    def test_private_status_acknowledgements_require_same_authenticated_instance(self):
        before = {'schemaVersion': 2, 'kind': 'generalsap_bridge_status', 'state': 'connected',
            'transportOpen': True, 'authenticated': True, 'itemHistorySynced': True, **IDENTITY,
            'bridgeInstanceId': 'one-private-instance', 'updatedAtUnixSeconds': 40,
            'acknowledgedLocations': list(recorder.EARNED_ITEMS)}
        after = {**before, 'updatedAtUnixSeconds': 50,
            'acknowledgedLocations': [*recorder.EARNED_ITEMS, 270040007]}
        with tempfile.TemporaryDirectory() as directory:
            earlier = Path(directory) / 'before.json'
            later = Path(directory) / 'after.json'
            earlier.write_bytes(as_bytes(before))
            later.write_bytes(as_bytes(after))
            receipt = status_receipt(earlier, later, self.binding)
            self.assertEqual(receipt['acknowledged'], [270040007])
            self.assertIsNone(receipt['submitted'])
            rows = trace(self.binding, medium=True)
            outbound = {**IDENTITY, 'completedChecks': ['cluster.tank.c00.u07']}
            inbound = {**outbound, 'slotDataHash': self.binding['slotDataHash'], 'completedLocations': [270040007]}
            result = self.check(rows, native_outbound=outbound, bridge_inbound=inbound, server=receipt)
            self.assertEqual(result['mediumAcknowledgements'][0]['serverLocationId'], 270040007)
            self.assertEqual(result['serverEvidenceSource'], 'private-bridge-server-status')
            for change in ({'bridgeInstanceId': 'other'}, {'updatedAtUnixSeconds': 39},
                           {'sessionNonce': 'other'}, {'authenticated': False},
                           {'acknowledgedLocations': [270040007]}):
                later.write_bytes(as_bytes({**after, **change}))
                with self.subTest(change=change), self.assertRaises(ValueError):
                    status_receipt(earlier, later, self.binding)

    def test_passing_toxin_fixture_cannot_register_a_hold_alternative(self):
        from test_mission_evidence_admission import admitted, context as proof_context, make_bundle, mission, proof
        from unittest.mock import patch

        bundle = make_bundle('medium')
        route = mission.MissionAlternative('tank', 'hold', 'toxin', 'synthetic-toxin-hold', ('attacker',))
        current = {**proof_context(), 'observationContractId': recorder.TOXIN_TANK_CONTRACT}
        data = serialize(self.rows)
        record = dict(schemaVersion=1, kind='generalsap_mission_evidence', evidenceId=route.evidence_ref,
            route=proof.route_identity(route), runId=RUN_ID, sourceHash=bundle['sourceHash'],
            combatProfileHash=bundle['combatProfileHash'], context=current, observation=data.decode(),
            observationSha256=hashlib.sha256(data).hexdigest())
        self.assertTrue(self.check()['holdChecksMatched'])
        with admitted([record]), patch.dict(proof.CURRENT_MISSION_CONTEXTS, {('tank', 'toxin'): current}, clear=True):
            with self.assertRaisesRegex(ValueError, 'No qualified native observer'):
                proof.validate_route_evidence(route, bundle)
        self.assertEqual(proof.OBSERVATION_VERIFIERS, {})


if __name__ == '__main__':
    unittest.main()
