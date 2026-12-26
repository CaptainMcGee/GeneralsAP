import json
import importlib
import sys
import unittest
from copy import deepcopy
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
from archipelago_prepare_tank_pathfinder_fixture import GROUPS, UNITS, make_fixture

ROOT = SCRIPTS.parent
CONTENT = ROOT / 'build/archipelago/tank-combined-prep-20261025-a/packet/Inspection/content.json'


@unittest.skipUnless(CONTENT.is_file(), 'Archived 20261025 Tank inspection packet not present')
class TankPathfinderFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle = json.loads(CONTENT.read_text(encoding='utf-8'))

    def test_fixture_uses_exact_items_and_no_earned_progress(self):
        slot, session, inventory = make_fixture(self.bundle)
        self.assertEqual(slot['promotionPolicy'], {'schemaVersion': 1, 'mode': 'earned'})
        self.assertEqual(slot['upgradePolicy'], {'schemaVersion': 3, 'delivery': 'free'})
        self.assertEqual(slot['starterGenerals'], [0, 3, 6])
        self.assertTrue(slot['fixtureOnly'])
        self.assertFalse(slot['launchAuthorized'])
        self.assertEqual(session['receivedItems'], [
            {'sequence': i, 'kind': 'unlock_group', 'groupId': group} for i, group in enumerate(GROUPS)])
        self.assertEqual(session['completedChecks'], [])
        self.assertEqual(session['completedLocations'], [])
        self.assertEqual(session['lastAppliedReceivedItemSequence'], -1)
        self.assertEqual(session['sessionOptions']['startingCashBonus'], 0)
        self.assertEqual(session['sessionOptions']['productionMultiplier'], 1.0)
        self.assertFalse(inventory['promotionGranted'])
        self.assertFalse(inventory['nativeUsabilityVerified'])
        self.assertEqual(inventory['promotion'], 'SCIENCE_Pathfinder')

    def test_corrupt_component_is_rejected(self):
        changed = deepcopy(self.bundle)
        changed['camps'][0]['units'].pop()
        with self.assertRaises(ValueError):
            make_fixture(changed)

    def test_each_receipt_has_a_real_required_unit_path(self):
        make_fixture(self.bundle)
        logic = importlib.import_module('_foundry_offline.foundry_source')
        units = {u['gameCodeLabels'][0]: u for u in self.bundle['authoredSource']['unitBuildRules']
                 if len(u['gameCodeLabels']) == 1 and u['gameCodeLabels'][0] in UNITS}
        route = logic.Route('USA', 'Air Force', native_science_has=lambda s: s == 'SCIENCE_Pathfinder')
        affected = (UNITS[0], UNITS[1], UNITS[1], UNITS[2], UNITS[2], UNITS[3])
        for group, label in zip(GROUPS, affected):
            owned = set(GROUPS) - {group}
            with self.subTest(group=group, unit=label):
                self.assertFalse(logic.unit_buildable(lambda item, _: item in owned, 1, units[label], route))


if __name__ == '__main__':
    unittest.main()
