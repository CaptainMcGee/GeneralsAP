import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('tank_report', ROOT / 'scripts/archipelago_report_tank_opening.py')
reporter = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(reporter)


def fixture():
    base = {'schemaVersion': 1, 'kind': 'tank_opening_observation', 'runId': 'a' * 32,
            'caseId': 'fresh-tank', 'context': dict(seedId='OFFLINE-TANK-MISSION04-test', slotName='TankSliceReview',
            sessionNonce='fresh-tank-not-live', sourceHash='b' * 64, combatProfileHash='c' * 64),
            'initialCash': 3000, 'lastReceiptSequence': 2,
            'units': [{'id': 1, 'template': 'AirF_AmericaCommandCenter'},
                      {'id': 2, 'template': 'AirF_AmericaVehicleDozer'}],
            'unlockedGroups': ['Shared_Dozer'], 'amount': 0, 'money': 3000}
    events = [('opening_money', 10, 'Give_Player $_NORM', 3000, 3000),
              ('supply_delivery', 100, 'SupplyCenter', 300, 3300),
              ('before_save', 110, 'first.sav', 0, 3300),
              ('save_complete', 110, 'first.sav', 0, 3300),
              ('before_load', 150, 'first.sav', 0, 3300),
              ('load_complete', 110, 'first.sav', 0, 3300),
              ('supply_delivery', 180, 'SupplyCenter', 300, 3600)]
    rows = []
    for i, (event, frame, detail, amount, money) in enumerate(events):
        row = copy.deepcopy(base)
        row.update(sequence=i, event=event, frame=frame, detail=detail, amount=amount, money=money)
        rows.append(row)
    status = dict(schemaVersion=1, runId=base['runId'], caseId=base['caseId'],
                  closed=True, failed=False, records=len(rows))
    attempt = dict(caseId=base['caseId'], status='exited', exitCode=0,
                   timedOut=False, descendantsTerminated=False)
    return rows, status, attempt


def encoded(rows):
    return b''.join(json.dumps(row).encode() + b'\n' for row in rows)


class TankOpeningReportTests(unittest.TestCase):
    def setUp(self):
        self.rows, self.status, self.attempt = fixture()

    def result(self):
        return reporter.analyze(encoded(self.rows), self.status, self.attempt)

    def assert_review(self):
        result = self.result()
        self.assertEqual(result['result'], 'Needs review', result)
        self.assertTrue(result['problems'])
        self.assertFalse(result['gameplayQualificationAdded'])

    def test_pass_observed_opening_supply_exact_restore_and_resumed_supply(self):
        result = self.result()
        self.assertEqual(result['result'], 'Passed', result)
        self.assertEqual(result['checks'], dict(startingMoney='Passed', supplyIncome='Passed',
                          saveReload='Passed', supplyAfterReload='Passed'))
        self.assertFalse(result['gameplayQualificationAdded'])

    def test_only_reviewed_opening_scripts(self):
        for script in reporter.OPENING_SCRIPTS:
            self.rows[0]['detail'] = script
            self.assertEqual(self.result()['result'], 'Passed')
        self.rows[0]['detail'] = 'Later story cash reset'
        self.assert_review()

    def test_late_opening_not_accepted(self):
        self.rows[0]['event'], self.rows[1]['event'] = 'supply_delivery', 'opening_money'
        self.rows[1].update(detail='Give_Player $_NORM', money=3000, amount=3000)
        self.assert_review()

    def test_wrong_starting_cash_not_accepted(self):
        for row in self.rows:
            row['initialCash'] = 13000
        self.rows[0].update(money=13000, amount=13000)
        self.assert_review()

    def test_supply_only_before_reload_not_enough(self):
        self.rows[6]['event'] = 'before_save'
        self.rows[6]['detail'] = 'later.sav'
        self.assertEqual(self.result()['checks']['supplyAfterReload'], 'Needs review')
        self.assert_review()

    def test_nonpositive_deposit_not_income(self):
        self.rows[-1]['amount'] = 0
        self.assert_review()

    def test_count_alone_does_not_prove_unit_restore(self):
        self.rows[5]['units'][1]['id'] = 3
        self.assert_review()

    def test_same_id_wrong_template_rejected(self):
        self.rows[5]['units'][1]['template'] = 'WrongUnit'
        self.assert_review()

    def test_saved_money_permissions_and_receipts_must_match(self):
        for field, value in [('money', 3400), ('unlockedGroups', ['ExtraPermission']),
                             ('lastReceiptSequence', 3), ('frame', 111)]:
            with self.subTest(field=field):
                self.rows, self.status, self.attempt = fixture()
                self.rows[5][field] = value
                self.assert_review()

    def test_changed_during_save_rejected(self):
        self.rows[3]['money'] += 1
        self.assert_review()

    def test_failed_overwrite_invalidates_old_baseline(self):
        repeat = copy.deepcopy(self.rows[2])
        repeat['frame'] = 140
        self.rows.insert(4, repeat)
        for i, row in enumerate(self.rows): row['sequence'] = i
        self.status['records'] = len(self.rows)
        self.assert_review()

    def test_unmatched_load_not_accepted(self):
        self.rows[4]['detail'] = 'other.sav'
        self.assert_review()

    def test_save_path_cannot_alias_another_directory(self):
        for i in (2, 3, 4, 5): self.rows[i]['detail'] = 'elsewhere/first.sav'
        self.assert_review()

    def test_failed_load_not_accepted(self):
        self.rows[5].update(event='load_failed', frame=150)
        self.assert_review()

    def test_backwards_frame_outside_restore_rejected(self):
        self.rows[-1]['frame'] = 100
        self.assert_review()

    def test_clean_prefix_is_not_a_finished_run(self):
        self.status['records'] += 1
        self.assert_review()

    def test_missing_status_or_exit_not_accepted(self):
        for which in ('status', 'attempt'):
            with self.subTest(which=which):
                self.rows, self.status, self.attempt = fixture()
                setattr(self, which, None)
                self.assert_review()

    def test_bad_exit_and_writer_failure_rejected(self):
        for field, value in [('exitCode', 1), ('timedOut', True), ('descendantsTerminated', True)]:
            with self.subTest(field=field):
                self.rows, self.status, self.attempt = fixture()
                self.attempt[field] = value
                self.assert_review()
        self.rows, self.status, self.attempt = fixture()
        self.status['failed'] = True
        self.assert_review()

    def test_duplicate_keys_and_partial_line_rejected(self):
        raw = encoded(self.rows)
        for invalid in (raw[:-1], raw.replace(b'"schemaVersion": 1', b'"schemaVersion": 1, "schemaVersion": 1', 1)):
            self.assertEqual(reporter.analyze(invalid, self.status, self.attempt)['result'], 'Needs review')

    def test_oversized_deep_or_non_json_records_do_not_crash(self):
        for raw in (b'x' * (4 * 1024 * 1024 + 1), b'[' * 1500 + b']' * 1500 + b'\n',
                    encoded(self.rows).replace(b'"amount": 3000', b'"amount": NaN', 1)):
            self.assertEqual(reporter.analyze(raw, self.status, self.attempt)['result'], 'Needs review')

    def test_mixed_identity_and_duplicate_sequence_rejected(self):
        for field, value in [('runId', 'b' * 32), ('caseId', 'other'), ('sequence', 0)]:
            with self.subTest(field=field):
                self.rows, self.status, self.attempt = fixture()
                self.rows[5][field] = value
                self.assert_review()

    def test_other_seed_scope_or_unpinned_source_rejected(self):
        for field, value in [('seedId', 'ordinary-seed'), ('slotName', 'other'),
                             ('sessionNonce', 'other-not-live'), ('sourceHash', 'source'),
                             ('combatProfileHash', 'x' * 64)]:
            with self.subTest(field=field):
                self.rows, self.status, self.attempt = fixture()
                for row in self.rows: row['context'][field] = value
                self.assert_review()

    def test_sidecar_read_is_bounded_and_rejects_duplicate_keys(self):
        with tempfile.TemporaryDirectory(prefix='tank-report-test-') as folder:
            path = Path(folder) / 'status.json'
            path.write_bytes(b' ' * (reporter.SIDECAR_LIMIT + 1))
            with self.assertRaisesRegex(ValueError, 'Oversized'): reporter.read_json(path)
            path.write_text('{"closed":true,"closed":false}', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'Duplicate'): reporter.read_json(path)

    def test_console_report_and_no_overwrite(self):
        with tempfile.TemporaryDirectory(prefix='tank-report-cli-') as folder:
            root = Path(folder)
            recording, status, attempt, output = [root / name for name in (
                'observation.ndjson', 'status.json', 'attempt.json', 'report.json')]
            recording.write_bytes(encoded(self.rows))
            status.write_text(json.dumps(self.status), encoding='utf-8')
            attempt.write_text(json.dumps(self.attempt), encoding='utf-8')
            command = [sys.executable, '-I', '-B', str(ROOT / 'scripts/archipelago_report_tank_opening.py'),
                       '--recording', str(recording), '--status', str(status), '--attempt', str(attempt),
                       '--out', str(output)]
            result = subprocess.run(command, capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(output.read_text())['result'], 'Passed')
            original = output.read_bytes()
            repeated = subprocess.run(command, capture_output=True, text=True, timeout=5)
            self.assertNotEqual(repeated.returncode, 0)
            self.assertEqual(output.read_bytes(), original)
            status.write_bytes(b' ' * (reporter.SIDECAR_LIMIT + 1))
            command[-1] = str(root / 'invalid-report.json')
            invalid = subprocess.run(command, capture_output=True, text=True, timeout=5)
            self.assertEqual(invalid.returncode, 1, invalid.stderr)
            self.assertEqual(json.loads((root / 'invalid-report.json').read_text())['result'], 'Needs review')


class OriginalTankReportRegressionTests(unittest.TestCase):
    # Keep the original seven review scenarios alongside the expanded boundary tests.
    def test_complete_actual_event_story(self):
        rows, status, attempt = fixture()
        value = reporter.analyze(encoded(rows), status, attempt)
        self.assertEqual(value['result'], 'Passed')
        self.assertEqual(value['checks'], dict(startingMoney='Passed', supplyIncome='Passed',
                                              saveReload='Passed', supplyAfterReload='Passed'))
        self.assertFalse(value['gameplayQualificationAdded'])

    def test_wrong_start_or_weak_income(self):
        for change in ('start', 'delivery'):
            rows, status, attempt = fixture()
            rows[0 if change == 'start' else 1]['amount'] = 0
            self.assertEqual(reporter.analyze(encoded(rows), status, attempt)['result'], 'Needs review')

    def test_exact_restore_not_counts(self):
        for field, value in (('money', 3000), ('units', [{'id': 2, 'template': 'CommandCenter'}]),
                             ('units', [{'id': 1, 'template': 'Dozer'}]), ('unlockedGroups', []),
                             ('lastReceiptSequence', 1)):
            rows, status, attempt = fixture()
            rows[5][field] = value
            with self.subTest(field=field):
                self.assertEqual(reporter.analyze(encoded(rows), status, attempt)['result'], 'Needs review')

    def test_missing_corrupt_and_mixed_records(self):
        for field, value in (('sequence', True), ('sequence', 2), ('runId', 'b' * 32), ('caseId', 'other'),
                             ('context', {}), ('units', [{'id': True, 'template': 'x'}]),
                             ('money', -1), ('event', 'made_up')):
            rows, status, attempt = fixture()
            rows[-1][field] = value
            with self.subTest(field=field):
                self.assertEqual(reporter.analyze(encoded(rows), status, attempt)['result'], 'Needs review')
        for raw in (b'', b'{', b'{}\n', b'[]\n', b'null\n', b'false\n'):
            self.assertEqual(reporter.analyze(raw, {}, {})['result'], 'Needs review')

    def test_incomplete_failed_or_unmatched_lifecycle(self):
        for event in ('before_load', 'load_failed', 'save_complete'):
            rows, status, attempt = fixture()
            rows[5]['event'] = event
            self.assertEqual(reporter.analyze(encoded(rows), status, attempt)['result'], 'Needs review')
        rows, status, attempt = fixture()
        rows[5]['detail'] = 'different.sav'
        self.assertEqual(reporter.analyze(encoded(rows), status, attempt)['result'], 'Needs review')

    def test_prefix_never_proves_normal_completion(self):
        for field, value in (('failed', True), ('closed', False), ('records', True),
                             ('records', 6), ('runId', 'b' * 32), ('caseId', 'other')):
            rows, status, attempt = fixture()
            status[field] = value
            self.assertEqual(reporter.analyze(encoded(rows), status, attempt)['result'], 'Needs review')
        for field, value in (('exitCode', True), ('exitCode', 1), ('timedOut', True),
                             ('descendantsTerminated', True), ('caseId', 'other')):
            rows, status, attempt = fixture()
            attempt[field] = value
            self.assertEqual(reporter.analyze(encoded(rows), status, attempt)['result'], 'Needs review')

    def test_frame_rewind_is_expected_on_restore(self):
        rows, status, attempt = fixture()
        rows[4]['frame'] = 300
        self.assertEqual(rows[5]['frame'], rows[2]['frame'])
        self.assertLess(rows[5]['frame'], rows[4]['frame'])
        self.assertEqual(reporter.analyze(encoded(rows), status, attempt)['result'], 'Passed')


if __name__ == '__main__':
    unittest.main()
