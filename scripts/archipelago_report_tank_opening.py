"""Read passive Tank observations. Never launch, deliver items or qualify AP rules."""
import argparse
import json
from pathlib import Path, PureWindowsPath

EVENTS = {'opening_money', 'supply_delivery', 'before_save', 'save_complete',
          'before_load', 'load_complete', 'load_failed'}
OPENING_SCRIPTS = {'Give_Player $_EASY', 'Give_Player $_NORM', 'Give_Player $_HARD'}
SIDECAR_LIMIT = 64 * 1024


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON key: ' + key)
        result[key] = value
    return result


def invalid_constant(value):
    raise ValueError('Non-JSON numeric constant: ' + value)


def read_json(path):
    with path.open('rb') as stream:
        raw = stream.read(SIDECAR_LIMIT + 1)
    if len(raw) > SIDECAR_LIMIT:
        raise ValueError('Oversized status or attempt record')
    return json.loads(raw, object_pairs_hook=unique_keys, parse_constant=invalid_constant)


def integer(value):
    return type(value) is int and value >= 0


def hex_hash(value):
    return isinstance(value, str) and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


def snapshot(row):
    return (row['money'], sorted((u['id'], u['template']) for u in row['units']),
            sorted(row['unlockedGroups']), row['lastReceiptSequence'])


def analyze(raw, status, attempt):
    report = {'schemaVersion': 1, 'kind': 'tank_opening_check_report',
              'result': 'Needs review', 'checks': {}, 'problems': [],
              'gameplayQualificationAdded': False}
    problems = report['problems']
    try:
        if not raw or len(raw) > 4 * 1024 * 1024 or not raw.endswith(b'\n'):
            raise ValueError('Missing, oversized or interrupted recording')
        lines = raw.splitlines()
        if len(lines) > 256 or any(len(line) > 16384 for line in lines):
            raise ValueError('Recording exceeds its bounds')
        rows = [json.loads(line, object_pairs_hook=unique_keys, parse_constant=invalid_constant) for line in lines]
        first = rows[0]
        run = first['runId']; case = first['caseId']; context = first['context']
        if (not isinstance(run, str) or len(run) != 32 or any(c not in '0123456789abcdef' for c in run)
                or not isinstance(case, str) or not case
                or not isinstance(context, dict) or set(context) != {'seedId', 'slotName', 'sessionNonce', 'sourceHash', 'combatProfileHash'}
                or any(not isinstance(v, str) or not v for v in context.values())):
            raise ValueError('Missing run or seed identity')
        if (not context['seedId'].startswith('OFFLINE-TANK-MISSION04-')
                or context['slotName'] != 'TankSliceReview'
                or context['sessionNonce'] != case + '-not-live'
                or not hex_hash(context['sourceHash']) or not hex_hash(context['combatProfileHash'])):
            raise ValueError('Recording is outside the private Tank check context')
        for i, row in enumerate(rows):
            if (row['schemaVersion'] != 1 or type(row['schemaVersion']) is not int
                    or row['kind'] != 'tank_opening_observation' or row['runId'] != run
                    or row['caseId'] != case or row['context'] != context
                    or not integer(row['sequence']) or row['sequence'] != i
                    or row['event'] not in EVENTS or not integer(row['frame'])
                    or not integer(row['money']) or not integer(row['amount'])
                    or type(row['initialCash']) is not int or row['initialCash'] != first['initialCash']
                    or type(row['lastReceiptSequence']) is not int or row['lastReceiptSequence'] < -1
                    or not isinstance(row['detail'], str)
                    or not isinstance(row['units'], list) or len(row['units']) > 128
                    or not isinstance(row['unlockedGroups'], list)):
                raise ValueError('Invalid or mixed observation records')
            units = row['units']; groups = row['unlockedGroups']
            if (any(not isinstance(u, dict) or not integer(u.get('id'))
                    or not isinstance(u.get('template'), str) or not u['template'] for u in units)
                    or len({u['id'] for u in units}) != len(units)
                    or any(not isinstance(g, str) or not g for g in groups)
                    or len(set(groups)) != len(groups)):
                raise ValueError('Invalid unit or permission snapshot')
            if i and row['frame'] < rows[i - 1]['frame'] and row['event'] != 'load_complete':
                raise ValueError('Logical frames went backward outside a completed load')
        report.update(caseId=case, runId=run, recordCount=len(rows))
        if (not isinstance(status, dict) or status.get('schemaVersion') != 1
                or type(status.get('schemaVersion')) is not int or status.get('runId') != run
                or status.get('caseId') != case or status.get('closed') is not True
                or status.get('failed') is not False or not integer(status.get('records'))
                or status['records'] != len(rows)):
            problems.append('Recorder did not finish cleanly, or its final record count differs')
        if (not isinstance(attempt, dict) or attempt.get('caseId') != case
                or attempt.get('status') != 'exited' or type(attempt.get('exitCode')) is not int
                or attempt['exitCode'] != 0 or attempt.get('timedOut') is not False
                or attempt.get('descendantsTerminated') is not False):
            problems.append('Matching normal game-exit record is missing')
        openings = [r for r in rows if r['event'] == 'opening_money']
        start_ok = (len(openings) == 1 and first['event'] == 'opening_money'
                    and first['detail'] in OPENING_SCRIPTS and first['initialCash'] == 3000
                    and openings[0]['money'] == openings[0]['amount'] == first['initialCash'])
        report['checks']['startingMoney'] = 'Passed' if start_ok else 'Needs review'
        if not start_ok: problems.append('Expected one recorded assignment of the configured starting money')
        supplies = [r for r in rows if r['event'] == 'supply_delivery' and r['amount'] > 0]
        report['checks']['supplyIncome'] = 'Passed' if len(supplies) >= 2 else 'Needs review'
        report['supplyDeliveries'] = [{'frame': r['frame'], 'amount': r['amount'], 'balance': r['money']} for r in supplies]
        if len(supplies) < 2: problems.append('Fewer than two positive supply deliveries were recorded')
        saves = {}; pending_save = None; pending_load = None; restored = 0
        last_restored_sequence = None
        for row in rows:
            event = row['event']; name = PureWindowsPath(row['detail']).name.casefold()
            if event in {'before_save', 'save_complete', 'before_load', 'load_complete', 'load_failed'}:
                if (not name or name in {'.', '..'} or row['detail'] != PureWindowsPath(row['detail']).name
                        or ':' in name):
                    raise ValueError('Save/load filename must be a nonempty local save name')
            if event == 'before_save':
                if pending_save is not None: problems.append('Previous save did not complete')
                pending_save = (name, row)
                saves.pop(name, None)
            elif event == 'save_complete':
                if (not name or pending_save is None or pending_save[0] != name
                        or snapshot(pending_save[1]) != snapshot(row) or not row['units']
                        or pending_save[1]['frame'] != row['frame']):
                    problems.append('Save completion has no matching stable, nonempty snapshot')
                else: saves[name] = pending_save[1]
                pending_save = None
            elif event == 'before_load':
                if pending_load is not None: problems.append('Previous load did not complete')
                pending_load = name
            elif event == 'load_complete':
                if (not name or pending_load != name or name not in saves
                        or snapshot(row) != snapshot(saves[name]) or row['frame'] != saves[name]['frame']):
                    problems.append('Loaded money, units, permissions or receipt state differs from the saved snapshot')
                else:
                    restored += 1
                    last_restored_sequence = row['sequence']
                pending_load = None
            elif event == 'load_failed':
                problems.append('Game reported a failed load'); pending_load = None
        if pending_save is not None or pending_load is not None:
            problems.append('Save or load was interrupted')
        if restored == 0: problems.append('No matching save and restore pair was recorded')
        report['checks']['saveReload'] = 'Passed' if restored and not any(
            word in p.lower() for p in problems for word in ('save', 'load', 'restore')) else 'Needs review'
        resumed = last_restored_sequence is not None and any(
            row['sequence'] > last_restored_sequence for row in supplies)
        report['checks']['supplyAfterReload'] = 'Passed' if resumed else 'Needs review'
        if not resumed: problems.append('No positive supply delivery followed the last matching restore')
        if not problems: report['result'] = 'Passed'
    except (ValueError, KeyError, TypeError, UnicodeError, IndexError, RecursionError) as error:
        problems.append('Unreadable or invalid evidence: ' + str(error))
    report['limits'] = ['No purchase classification, visual, audio, pathing, mission survival or camp-balance proof.',
                        'Receipt changes across saving/loading require separate review; no automatic AP qualification.']
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--recording', required=True, type=Path)
    parser.add_argument('--status', required=True, type=Path)
    parser.add_argument('--attempt', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    if args.out.exists(): parser.error('Use a new report path; existing evidence is never replaced')
    try:
        with args.recording.open('rb') as stream:
            raw = stream.read(4 * 1024 * 1024 + 1)
        status = read_json(args.status)
        attempt = read_json(args.attempt)
        report = analyze(raw, status, attempt)
    except (OSError, ValueError, RecursionError) as error:
        report = {'schemaVersion': 1, 'result': 'Needs review', 'problems': [str(error)], 'gameplayQualificationAdded': False}
    with args.out.open('x', encoding='utf-8') as stream: json.dump(report, stream, indent=2)
    print(report['result'])
    return 0 if report['result'] == 'Passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
