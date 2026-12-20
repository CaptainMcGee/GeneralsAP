"""Connect the existing recorder to admission without qualifying unobserved missions."""
from dataclasses import dataclass
import json
import hashlib
import math
from pathlib import PureWindowsPath
import re

from .tank_observation import inspect

CONTRACT_ID = 'tank-pathfinder-observation-v3-unqualified'
TOXIN_TANK_CONTRACT = 'tank-toxin-paid-hold-v1'
MAX_ROWS = 512
MAX_ROW_BYTES = 8192
DOCK_RADIUS = 150
RUNTIME_PINS = frozenset(('packageSha256', 'apWorldSha256', 'executableSha256',
    'mapSha256', 'loadedDataSha256', 'bridgeSha256', 'roomSeedSha256'))
SESSION_FIELDS = ('seedId', 'slotName', 'sessionNonce')
SLOT_FIELDS = (*SESSION_FIELDS, 'sourceHash', 'combatProfileHash')
EARNED_ITEMS = dict(zip(range(270040201, 270040209),
    (270100105, 270100002, 270100101, 270100014, 270100104, 270100003, 270100009, 270100016)))
EARNED_GROUPS = frozenset(('Shared_AirFields', 'Shared_Barracks', 'Shared_CommandCenters',
    'Shared_MachineGunVehicles', 'Shared_MiscVehicles', 'Shared_RifleInfantry',
    'Shared_SupplyCenters', 'Shared_Tanks', 'Shared_WarFactoriesArmsDealers'))
SCORPION = 'Chem_GLATankScorpion'
QUAD = 'Chem_GLAVehicleQuadCannon'
DEFENDERS = (SCORPION, QUAD)
BASE_FIELDS = {'schemaVersion', 'kind', 'runId', 'sequence', 'event', 'frame', 'receiptSequence'}
LIFECYCLE = {'mission_quit_requested', 'application_quit_requested', 'game_data_clear_begin',
    'ap_reset_after_clear', 'engine_execute_returned'}
GAMEPLAY_FIELDS = {'subject', 'other', 'dock', 'amount', 'order', 'product', 'cash'}
EVENT_FIELDS = {
    'opening': set(SLOT_FIELDS) | {'slotDataHash', 'cash', 'entryKey', 'entryMode', 'mapPath',
        'campaign', 'mission', 'playerTemplate', 'script', 'groups', 'mediumRoots', 'dockRadius', 'survivors'},
    'paid_build_order': GAMEPLAY_FIELDS,
    'paid_queue': GAMEPLAY_FIELDS,
    'paid_completion': GAMEPLAY_FIELDS,
    'dock_deposit': GAMEPLAY_FIELDS | {'survivors'},
    'first_dock_damage': GAMEPLAY_FIELDS | {'survivors'},
    'medium_root': GAMEPLAY_FIELDS | {'location', 'root', 'runtimeKey', 'survivors', 'expedition'},
    'dock_arrival': {'subject', 'dock', 'survivors'},
    'game_data_clear_begin': {'dock', 'survivors'},
    **{event: set() for event in LIFECYCLE - {'game_data_clear_begin'}},
}


@dataclass(frozen=True)
class TankMissionDiagnostics:
    identity_matches: bool
    stream_lifecycle_closed: bool
    victory_action_observed: bool
    issues: tuple[str, ...]


def inspect_mission_observations(data, expected):
    """Inspect native bytes; all positive diagnostics remain non-qualifying.

    The native engine-return callback precedes engine destruction. It proves
    neither normal process settlement nor the ownership required by an AP route.
    """
    summary = inspect(data, expected['runId'])
    route, context = expected['route'], summary['nativeContext']
    identity = (summary['observationVersion'] == 3 and context is not None
        and context['sourceHash'] == expected['sourceHash']
        and context['combatProfileHash'] == expected['combatProfileHash']
        and expected['context'].get('observationContractId') == CONTRACT_ID
        and route.get('mapKey') == 'tank' and route.get('general') == 'air_force'
        and route.get('stage') in ('hold', 'win'))
    rows = [json.loads(line) for line in data.splitlines()]
    lifecycle = [(i,r['event']) for i,r in enumerate(rows) if r['kind']=='tank_pathfinder_lifecycle']
    names = [event for _,event in lifecycle]
    # Match the observed clear -> reset -> return boundary, with an optional
    # application-quit request before or after the clear/reset pair. Other
    # reset/quit sequences remain diagnostic, never silently normalized.
    valid_names = (
        ['game_data_clear_begin','ap_reset_after_clear','engine_execute_returned'],
        ['application_quit_requested','game_data_clear_begin','ap_reset_after_clear','engine_execute_returned'],
        ['game_data_clear_begin','ap_reset_after_clear','application_quit_requested','engine_execute_returned'])
    clears = [i for i,r in enumerate(rows) if r['event']=='game_data_clear_begin']
    preclear = [i for i,r in enumerate(rows) if r['event']=='pre_clear_state']
    closed = (names in valid_names and len(clears)==1 and preclear==[clears[0]-1]
        and rows[-1]['event']=='engine_execute_returned' and len(rows)<512
        and not summary['pendingPurchase'] and not summary['pendingKill'])
    issues = []
    if not identity:
        issues.append('recording_identity_mismatch')
    if not closed:
        issues.append('recording_lifecycle_incomplete_or_saturated')
    actions = summary['missionActions']
    victory = actions == ['script_victory_action']
    if route.get('stage')=='win' and not victory:
        issues.append('natural_win_not_established')
    if route.get('stage')=='hold':
        issues.append('hold_criteria_unqualified')
    # These facts are not present in v3, even when every existing field matches.
    issues.extend(('native_runtime_hashes_not_recorded', 'exact_route_inventory_not_recorded',
                   'normal_process_settlement_not_recorded', 'mission_stage_unqualified'))
    return TankMissionDiagnostics(bool(identity),bool(closed),victory,tuple(issues))


def _json(raw):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('Duplicate observation key: ' + key)
            result[key] = value
        return result

    def nonfinite(value):
        raise ValueError('Non-finite observation number: ' + value)

    return json.loads(raw, object_pairs_hook=unique, parse_constant=nonfinite)


def _require(condition, problem):
    if not condition:
        raise ValueError(problem)


def _hex(value, size=64):
    return isinstance(value, str) and re.fullmatch('[0-9a-f]{%d}' % size, value) is not None


def _same_session(row, identity):
    return all(row.get(key) == identity[key] for key in SESSION_FIELDS)


def prepare_toxin_tank_binding(slot_data, history, runtime_pins, run_id, player):
    """Describe one eligible visit from matched bytes. This does not grant entry."""
    _require(_hex(run_id, 32) and type(player) is int and player > 0, 'Invalid run ID or AP player')
    _require(set(runtime_pins) == RUNTIME_PINS and all(map(_hex, runtime_pins.values())),
        'Missing exact release, runtime or room pins')
    slot = _json(slot_data)
    identity = {key: slot[key] for key in SLOT_FIELDS}
    _require(all(isinstance(identity[key], str) and identity[key] for key in SESSION_FIELDS)
        and all(_hex(identity[key]) for key in ('sourceHash', 'combatProfileHash')),
        'Missing verified seed, slot, source or combat profile')
    _require(slot.get('version') == 3
        and type(slot.get('startingMoneyPolicy', {}).get('initialCash')) is int
        and slot['startingMoneyPolicy']['initialCash'] == 5000, 'Expected a version-three $5,000 slot')
    policy = slot['missionEntryPolicy']
    mode = policy.get('mode')
    _require(policy.get('schemaVersion') == 1 and mode in ('shared', 'pair_specific')
        and 6 in policy['enabledGenerals'], 'Toxin must be enabled by the mission entry policy')
    entry = 'tank' if mode == 'shared' else 'toxin:tank'
    entry_item = 270190103 if mode == 'shared' else 270190251
    _require(history.get('schemaVersion') == 1 and history.get('kind') == 'generalsap_received_item_history'
        and _same_session(history, identity), 'Received-Items.json belongs to another slot or session')
    receipts = history['items']
    groups = {}
    access_items = set()
    for sequence, receipt in enumerate(receipts):
        _require(type(receipt['sequence']) is int and receipt['sequence'] == sequence
            and type(receipt['apItemId']) is int and type(receipt['sourceLocationId']) is int
            and type(receipt['sourcePlayer']) is int, 'Invalid AP receipt sequence or IDs')
        item, location = receipt['apItemId'], receipt['sourceLocationId']
        if item in (270190006, entry_item):
            _require(item not in access_items and location not in EARNED_ITEMS, 'Duplicate or exchanged entry item')
            access_items.add(item)
        else:
            _require(location in EARNED_ITEMS and item == EARNED_ITEMS[location]
                and location not in groups and receipt['sourcePlayer'] == player, 'Historical Easy placements or inventory differ')
            groups[location] = item
    _require(groups == EARNED_ITEMS, 'Missing one or more of the eight earned Tank Easy rewards')
    _require(policy['startingGeneral'] == 6 or 270190006 in access_items, 'No earned or starting Toxin permission')
    starting_entry = policy['startingOpponent'] == 'tank' and (mode == 'shared' or policy['startingGeneral'] == 6)
    _require(starting_entry or entry_item in access_items, 'No earned or starting Tank entry for this general')
    tank = slot['maps']['tank']
    _require(tank['mapSlot'] == 3, 'Mismatch in selected Tank map')
    camps = [camp for camp in tank['clusters'] if camp['tier'] == 'medium']
    _require(len(camps) == 1 and camps[0]['requiredMissionGate'] == 'hold'
        and set(camps[0]['requiredWeaknesses']) == {'anti_tank', 'anti_rocket_infantry'},
        'Expected the reviewed Medium Tank camp and both authored counters')
    roots = [{'location': root['apLocationId'], 'runtimeKey': root['runtimeKey'], 'root': root['rootId'],
              'template': root['defenderTemplate'], 'completed': False} for root in camps[0]['units']]
    _require([root['location'] for root in roots] == list(range(270040001, 270040009))
        and len({root['runtimeKey'] for root in roots}) == len(roots)
        and all(root['template'] == ('Tank_ChinaInfantryTankHunter' if i < 4 else 'Tank_ChinaTankBattleMaster')
                and root['runtimeKey'] == f'cluster.tank.c00.u{i+1:02}' and root['root']
                for i, root in enumerate(roots)), 'Medium roots differ from the reviewed placement')
    slot_hash = hashlib.sha256(slot_data).hexdigest()
    return {
        'kind': TOXIN_TANK_CONTRACT, 'runId': run_id, 'identity': identity, 'slotDataHash': slot_hash,
        'runtimePins': dict(runtime_pins), 'receiptSequence': len(receipts) - 1,
        'entryMode': mode, 'entryKey': entry, 'apPlayer': player, 'mediumRoots': roots,
        'configuration': {'schemaVersion': 1, 'enabled': True, 'runId': run_id,
                          'caseId': TOXIN_TANK_CONTRACT, 'slotDataHash': slot_hash},
    }


def _is_nonnegative_int(value):
    return type(value) is int and value >= 0


def _number(value):
    return type(value) in (int, float) and -1e9 < value < 1e9


def _object(value):
    return (isinstance(value, dict) and set(value) == {'id', 'template', 'x', 'y', 'usable'}
        and _is_nonnegative_int(value['id']) and value['id'] > 0
        and isinstance(value['template'], str) and bool(value['template'])
        and _number(value['x']) and _number(value['y']) and type(value['usable']) is bool)


def _read_hold_rows(data, run_id):
    _require(isinstance(data, bytes) and data.endswith(b'\n')
        and len(data) < MAX_ROWS * MAX_ROW_BYTES, 'Incomplete or saturated native stream')
    lines = data[:-1].split(b'\n')
    _require(len(lines) < MAX_ROWS, 'Saturated native stream')
    frames = []
    for sequence, line in enumerate(lines):
        _require(1 <= len(line) < MAX_ROW_BYTES, 'Oversized or blank native observation row')
        row = _json(line.decode('utf-8'))
        _require(isinstance(row, dict), 'Invalid native observation row')
        event = row.get('event')
        _require(isinstance(event, str) and event in EVENT_FIELDS
            and set(row) == BASE_FIELDS | EVENT_FIELDS[event]
            and row['kind'] == 'tank_hold_observation' and type(row['schemaVersion']) is int and row['schemaVersion'] == 1
            and row['runId'] == run_id and type(row['sequence']) is int and row['sequence'] == sequence
            and _is_nonnegative_int(row['frame']) and _is_nonnegative_int(row['receiptSequence']),
            'Native observation row shape, version, order or run mismatch')
        for key in ('subject', 'other', 'dock'):
            if key in row:
                _require(_object(row[key]) or key == 'dock' and row[key] is None, 'Invalid native object identity')
        for key in ('survivors', 'expedition'):
            if key in row:
                objects = row[key]
                _require(isinstance(objects, list) and all(_object(obj) and obj['usable'] for obj in objects)
                    and len({obj['id'] for obj in objects}) == len(objects), 'Invalid native object snapshot')
        if 'amount' in row:
            _require(_number(row['amount']) and row['amount'] >= 0 and _is_nonnegative_int(row['order'])
                and _is_nonnegative_int(row['cash']) and isinstance(row['product'], str),
                'Invalid native payment, health damage or production order')
        frames.append(row)
    return frames


def _is_vehicle(obj):
    return obj and obj['template'] in DEFENDERS


def _base(obj, template):
    return obj and obj['template'] in {template, 'Chem_' + template}


def _at_dock(obj, dock):
    return (obj and dock and dock['usable']
        and math.hypot(obj['x'] - dock['x'], obj['y'] - dock['y']) <= DOCK_RADIUS + 0.01)


def _tank_hold_opening(rows, binding):
    first = rows[0]
    native_roots = [{key: value for key, value in root.items() if key != 'template'}
                    for root in binding['mediumRoots']]
    _require(first['event'] == 'opening' and all(first.get(key) == value for key, value in binding['identity'].items())
        and all(first[key] == binding[key] for key in ('slotDataHash', 'entryMode', 'entryKey', 'receiptSequence'))
        and first['cash'] == 5000 and first['dockRadius'] == DOCK_RADIUS
        and first['script'] == 'Give_Player $_NORM' and first['campaign'].casefold() == 'challenge_1'
        and first['mission'] and PureWindowsPath(first['mapPath']).stem.casefold() == 'gc_tankgeneral'
        and first['playerTemplate'] == 'FactionGLAToxinGeneral'
        and sorted(first['groups']) == sorted(EARNED_GROUPS) and first['mediumRoots'] == native_roots,
        'Native opening, inventory, entry or exact Medium roots differ')
    split = next((i for i, row in enumerate(rows) if row['event'] in LIFECYCLE), len(rows))
    gameplay, lifecycle = rows[1:split], [row['event'] for row in rows[split:]]
    legal_lifecycle = (
        ['game_data_clear_begin', 'ap_reset_after_clear', 'engine_execute_returned'],
        ['application_quit_requested', 'game_data_clear_begin', 'ap_reset_after_clear', 'engine_execute_returned'],
        ['game_data_clear_begin', 'ap_reset_after_clear', 'application_quit_requested', 'engine_execute_returned'],
        ['mission_quit_requested', 'game_data_clear_begin', 'ap_reset_after_clear',
         'application_quit_requested', 'engine_execute_returned'],
    )
    _require(lifecycle in legal_lifecycle and all(row['event'] != 'opening' for row in gameplay),
        'Incomplete lifecycle, repeated opening, or recording continued after exit')
    _require(all(a['frame'] <= b['frame'] and a['receiptSequence'] <= b['receiptSequence']
        for a, b in zip(rows[:split], rows[1:split])), 'Active mission clock or AP receipt sequence moved backwards')
    return first, gameplay


def _inspect_paid_hold(opening, rows):
    structures, queued, completed, arrivals = {}, {}, {}, {}
    contact = deposit_after = recovery = None
    roots = []
    for row in rows:
        event = row['event']
        subject, other, dock = row.get('subject'), row.get('other'), row.get('dock')
        if event == 'paid_build_order':
            _require(_base(subject, 'GLAInfantryWorker') and subject['usable']
                and row['product'] == other['template'] and row['amount'] > 0, 'Invalid paid construction event')
            structures.setdefault(other['template'].removeprefix('Chem_'), row)
        elif event == 'paid_queue':
            key = (subject['id'], row['order'])
            _require(_base(subject, 'GLAArmsDealer') and subject['usable'] and key not in queued
                and row['product'] in DEFENDERS and row['amount'] > 0, 'Invalid or duplicate paid Dealer order')
            queued[key] = row
        elif event == 'paid_completion':
            key = (subject['id'], row['order'])
            purchase = queued.pop(key, None)
            _require(purchase and purchase['product'] == row['product'] == other['template']
                and purchase['amount'] == row['amount'] and other['id'] not in completed
                and _base(subject, 'GLAArmsDealer') and subject['usable'] and other['usable'],
                'Paid completion does not match an earlier paid order and producer')
            completed[other['id']] = (purchase, row)
        elif event in ('dock_arrival', 'first_dock_damage', 'dock_deposit'):
            stash = structures.get('GLASupplyStash')
            _require(stash and dock and dock['id'] == stash['other']['id'] and _base(dock, 'GLASupplyStash')
                and dock['usable'], 'Dock event does not match the working paid Supply Stash')
            if event == 'first_dock_damage':
                _require(contact is None and _at_dock(subject, dock) and row['amount'] > 0,
                    'Invalid first hostile health damage at the dock')
                contact = row
            elif event == 'dock_deposit':
                _require(subject == dock and _base(other, 'GLAInfantryWorker') and other['usable']
                    and row['amount'] > 0, 'Invalid Worker deposit at the dock')
                if contact is not None and deposit_after is None:
                    deposit_after = row
            else:
                _require(subject['id'] in completed and subject['id'] not in arrivals and _is_vehicle(subject)
                    and completed[subject['id']][1]['other']['template'] == subject['template']
                    and subject['usable'] and _at_dock(subject, dock), 'Arrival does not match a paid local defender')
                arrivals[subject['id']] = row
            if recovery is not None or deposit_after is None:
                continue
            dealer = structures.get('GLAArmsDealer')
            barracks = structures.get('GLABarracks')
            if not dealer or (barracks and dealer['sequence'] > barracks['sequence']):
                continue
            producer = dealer['other']['id']
            remaining = {obj['id'] for obj in row['survivors']}
            builders = {obj['id'] for obj in opening['survivors'] if _base(obj, 'GLAInfantryWorker')}
            builders.update(build['subject']['id'] for build in structures.values())
            if producer not in remaining or not remaining & builders:
                continue
            paid_dock = sorted((buy['sequence'], buy['product'], unit) for unit, (buy, _) in completed.items()
                               if buy['subject']['id'] == producer and unit in arrivals)
            screen = [name for _, name, _ in paid_dock[:3]]
            later = [unit for order, _, unit in paid_dock[3:] if order > deposit_after['sequence']
                     and unit in remaining]
            if screen == [SCORPION, SCORPION, QUAD] and later:
                recovery = {'sequence': row['sequence'], 'frame': row['frame'], 'dockId': dock['id'],
                    'producerId': producer, 'builderIds': sorted(remaining & builders),
                    'defenderIds': sorted(unit for unit in remaining if unit in arrivals),
                    'replacementIds': sorted(later)}
        elif event == 'medium_root':
            roots.append(row)
    if any(row['receiptSequence'] != opening['receiptSequence'] for row in rows
           if recovery is None or row['sequence'] <= recovery['sequence']):
        return contact, deposit_after, None, roots, ('inventory_changed_during_hold',)
    issues = () if recovery else ('paid_dock_recovery_not_established',)
    return contact, deposit_after, recovery, roots, issues


def _inspect_medium(roots, recovery, binding, native_outbound, bridge_inbound, server):
    if not roots:
        return [], ('medium_roots_not_observed',)
    if not recovery:
        return [], ('medium_attempt_without_successful_hold',)
    identity = binding['identity']
    _require(_same_session(native_outbound, identity) and _same_session(bridge_inbound, identity)
        and bridge_inbound.get('slotDataHash') == binding['slotDataHash'], 'Native/managed bridge session mismatch')
    _require(_same_session(server, identity) and server.get('runId') == binding['runId']
        and server.get('roomSeedSha256') == binding['runtimePins']['roomSeedSha256']
        and server.get('player') == binding['apPlayer'] and _hex(server.get('sourceSha256'))
        and server.get('source') in ('authenticated-ap-packets', 'private-bridge-server-status')
        and (server['submitted'] is not None or server['source'] == 'private-bridge-server-status'),
        'Server acknowledgement receipt does not bind the same room and player')
    expected = {root['location']: root for root in binding['mediumRoots']}
    joined, issues = [], []
    for row in roots:
        address = row['location']
        entry = expected.pop(address, None)
        _require(entry and all(row[key] == entry[key] for key in ('root', 'runtimeKey'))
            and row['other']['template'] == entry['template'] and not row['other']['usable'],
            'Medium kill does not match the selected root or was duplicated')
        builders = {obj['id'] for obj in row['survivors'] if _base(obj, 'GLAInfantryWorker')}
        producers = {obj['id'] for obj in row['survivors'] if _base(obj, 'GLAArmsDealer')}
        home = {obj['id'] for obj in row['survivors'] if _is_vehicle(obj)}
        expedition = {obj['id']: obj['template'] for obj in row['expedition']}
        separate_party = (row['sequence'] > recovery['sequence'] and row['subject']['id'] in expedition
            and not home.intersection(expedition) and set(expedition.values()) == set(DEFENDERS)
            and recovery['producerId'] in producers and builders.intersection(recovery['builderIds'])
            and home.intersection(recovery['defenderIds']))
        if not separate_party:
            issues.append(f'medium_separate_party_unestablished:{address}')
        if (row['runtimeKey'] in native_outbound['completedChecks']
                and row['runtimeKey'] in bridge_inbound['completedChecks']
                and address in bridge_inbound['completedLocations']
                and address not in server['checkedBefore']
                and (server['submitted'] is None or address in server['submitted'])
                and address in server['acknowledged']):
            joined.append({'nativeObjectId': row['other']['id'], 'killerObjectId': row['subject']['id'],
                'root': row['root'], 'nativeRuntimeKey': row['runtimeKey'],
                'bridgeLocationId': address, 'serverLocationId': address, 'frame': row['frame']})
    if len(joined) != len(roots):
        issues.append('medium_acknowledgements_incomplete')
    return joined, tuple(issues)


def inspect_toxin_tank_visit(data, binding, post_runtime_pins, settlement,
                            native_outbound=None, bridge_inbound=None, server=None):
    """Check evidence consistency. Admission and an AP reachability replay stay independent."""
    _require(binding['kind'] == TOXIN_TANK_CONTRACT and binding['runtimePins'] == post_runtime_pins,
        'Runtime, release or room changed during the visit')
    _require(settlement.get('runId') == binding['runId'] and type(settlement.get('exitCode')) is int
        and settlement['exitCode'] == 0 and settlement.get('forcedCleanup') is False
        and settlement.get('executableSha256') == post_runtime_pins['executableSha256']
        and settlement.get('observationSha256') == hashlib.sha256(data).hexdigest(),
        'No matching outer receipt for normal process settlement')
    rows = _read_hold_rows(data, binding['runId'])
    opening, gameplay = _tank_hold_opening(rows, binding)
    contact, deposit, recovery, roots, issues = _inspect_paid_hold(opening, gameplay)
    if all(value is not None for value in (native_outbound, bridge_inbound, server)):
        joined, medium_issues = _inspect_medium(roots, recovery, binding, native_outbound, bridge_inbound, server)
    else:
        joined, medium_issues = [], ('no_joined_medium_receipts',)
    stop = recovery['sequence'] if recovery else rows[-1]['sequence']
    money_and_arrival = [row for row in gameplay if row['sequence'] <= stop and row['event'] in {
        'paid_build_order', 'paid_queue', 'paid_completion', 'dock_arrival', 'dock_deposit'}]
    preclear = next(row for row in rows if row['event'] == 'game_data_clear_begin')
    return {'contract': TOXIN_TANK_CONTRACT, 'runId': binding['runId'], 'identityMatches': True,
        'closedStream': True, 'holdChecksMatched': recovery is not None,
        'firstHostileDamage': contact, 'firstDepositAfterContact': deposit,
        'paidOpeningAndDockTimeline': money_and_arrival, 'recovery': recovery, 'preClear': preclear, 'issues': issues,
        'mediumNativeRootCount': len(roots), 'mediumAcknowledgements': joined, 'mediumIssues': medium_issues,
        'serverEvidenceSource': server['source'] if server else None,
        'admissionAllowed': False, 'apReachabilityEstablished': False}
