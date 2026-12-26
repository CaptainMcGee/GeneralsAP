"""Isolated fixture assembly cannot approve real placements or counter evidence."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from archipelago_stage_easy_runtime import build_fixture, stage
import test_easy_integration_check as plan_tests


class RuntimePacketTests(unittest.TestCase):
    def setUp(self):
        base = plan_tests.EasyCheckTests()
        base.setUp()
        self.source, self.profile, self.plan = base.source, base.profile, base.make()
        self.survey = {'reviewed': False, 'recommendations': [{'x': 1500, 'y': 2100}],
                       'proposedRadii': {'spread': 225, 'defendRadius': 375, 'maxChaseRadius': 500}}

    def build(self):
        return build_fixture(self.plan, self.source, self.profile, self.survey)

    def test_only_one_exact_camp_no_false_evidence(self):
        slot, bundle, placement = self.build()
        self.assertEqual(sum(len(m['clusters']) for m in slot['maps'].values()), 1)
        self.assertEqual(len(slot['maps']['toxin']['clusters'][0]['units']), 3)
        self.assertEqual(bundle['counters'], [])
        self.assertEqual(bundle['validation']['counterCount'], 0)
        self.assertTrue(slot['notForAPGeneration'])
        self.assertTrue(slot['placementReviewRequired'])
        self.assertFalse(slot['launchAuthorized'])
        self.assertEqual(placement['camps']['technical_screen_easy']['center']['radius'], 225)

    def test_deterministic_and_inputs_preserved(self):
        before = deepcopy((self.plan, self.source, self.profile, self.survey))
        self.assertEqual(self.build(), self.build())
        self.assertEqual((self.plan, self.source, self.profile, self.survey), before)

    def test_source_or_profile_change_refused(self):
        self.plan['sourceHash'] = 'bad'
        with self.assertRaisesRegex(ValueError, 'source/profile'):
            self.build()

    def test_changed_radii_or_empty_recommendations_refused(self):
        self.survey['proposedRadii']['maxChaseRadius'] = 999
        with self.assertRaisesRegex(ValueError, 'radii drifted'):
            self.build()
        self.survey['recommendations'] = []
        with self.assertRaisesRegex(ValueError, 'unreviewed placement'):
            self.build()

    def test_existing_output_is_not_replaced(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            sentinel = out / 'previous'
            sentinel.write_bytes(b'old')
            with self.assertRaisesRegex(ValueError, 'NEW isolated'):
                stage(None, None, None, None, None, None, out)
            self.assertEqual(sentinel.read_bytes(), b'old')


if __name__ == '__main__':
    unittest.main()
