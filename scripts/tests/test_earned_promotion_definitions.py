"""Source facts and arithmetic only; these are not mission or gameplay proofs."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from archipelago_audit_promotion_definitions import read_blocks, science_facts, numerically_affordable, report


class EarnedDefinitionTests(unittest.TestCase):
    def test_current_source_rank_costs_and_ambush(self):
        result = report()
        self.assertFalse(result['verifiedMissionEarning'])
        self.assertFalse(result['verifiedRuntimeLoadOrder'])
        self.assertFalse(result['verifiedPowerDelivery'])
        self.assertEqual(result['rankDefinitions']['1'], {'xp': 0, 'pointsGranted': 1})
        self.assertEqual(result['rankDefinitions']['3'], {'xp': 1500, 'pointsGranted': 1})
        facts = result['scienceDefinitions']
        for name in ('SCIENCE_MarauderTank', 'SCIENCE_ScudLauncher'):
            self.assertEqual(facts[name], {'pointCost': 1, 'prerequisiteSciences': ['SCIENCE_GLA', 'SCIENCE_Rank1']})
        self.assertIn('SCIENCE_Rank3', facts['SCIENCE_Pathfinder']['prerequisiteSciences'])
        self.assertIn('SCIENCE_Rank3', facts['SCIENCE_RebelAmbush1']['prerequisiteSciences'])

    def test_two_rank_one_promotions_compete_for_the_same_point(self):
        facts = report()['scienceDefinitions']
        known = {'SCIENCE_GLA', 'SCIENCE_Rank1'}
        self.assertTrue(numerically_affordable(['SCIENCE_MarauderTank'], facts, known, 1))
        self.assertFalse(numerically_affordable(['SCIENCE_MarauderTank', 'SCIENCE_ScudLauncher'], facts, known, 1))
        self.assertTrue(numerically_affordable(['SCIENCE_MarauderTank', 'SCIENCE_ScudLauncher'], facts, known, 2))
        self.assertFalse(numerically_affordable(['SCIENCE_Pathfinder'], facts, {'SCIENCE_AMERICA', 'SCIENCE_Rank1'}, 5))
        self.assertFalse(numerically_affordable(['SCIENCE_RebelAmbush1'], facts, known, 5))

    def test_numeric_check_does_not_invent_promotion_or_points(self):
        facts = report()['scienceDefinitions']
        for points in (None, True, -1):
            self.assertFalse(numerically_affordable(['SCIENCE_MarauderTank'], facts, {'SCIENCE_GLA', 'SCIENCE_Rank1'}, points))
        self.assertFalse(numerically_affordable(['SCIENCE_Unknown'], facts, {'SCIENCE_GLA', 'SCIENCE_Rank1'}, 1))
        self.assertFalse(numerically_affordable(['SCIENCE_MarauderTank'], facts, {'SCIENCE_Rank1'}, 1))

    def test_duplicate_missing_and_nonpurchasable_definitions_are_rejected(self):
        with self.assertRaises(ValueError): read_blocks('Science X\n A = 1\nEnd\nScience X\n A = 2\nEnd\n', 'Science')
        with self.assertRaises(ValueError): science_facts('', ['SCIENCE_X'])
        with self.assertRaises(ValueError):
            science_facts('Science SCIENCE_X\n PrerequisiteSciences = SCIENCE_GLA\n SciencePurchasePointCost = 0\n IsGrantable = Yes\nEnd\n', ['SCIENCE_X'])

    def test_malformed_costs_are_not_counted_as_affordable(self):
        for cost in (-1, 0, True, '1'):
            fact = {'SCIENCE_X': {'pointCost': cost, 'prerequisiteSciences': ['SCIENCE_GLA']}}
            self.assertFalse(numerically_affordable(['SCIENCE_X'], fact, {'SCIENCE_GLA'}, 5))


if __name__ == '__main__':
    unittest.main()
