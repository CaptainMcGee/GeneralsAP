"""Combat evidence must name the engine unit whose production facts were proved."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
import copy
import importlib
import unittest

from test_foundry_content import c, fixtures, Route
from archipelago_prepare_foundry_followup import item_connections

readiness = importlib.import_module('_foundry_offline.foundry_readiness')


def toxin_fixture():
    args = fixtures()
    unit = args[0]['unitBuildRules'][0]
    unit.update(gameCodeLabels=['Toxin_GLAInfantryTunnelDefender'], faction='GLA', general='Toxin')
    facts = unit['sourceBuildFacts']
    facts['engineLabel'] = 'Chem_GLAInfantryTunnelDefender'
    facts['paths'][0]['general'] = 'Toxin'
    row = args[1]['recommendations'][0]
    row['attackerVariants'] = ['Chem_GLAInfantryTunnelDefender']
    for trial in row['trials']:
        trial['attackerTemplate'] = 'Chem_GLAInfantryTunnelDefender'
    return args


class CounterIdentityTests(unittest.TestCase):
    def test_verified_engine_label_not_stale_display_alias_selects_evidence(self):
        args = toxin_fixture()
        before = copy.deepcopy(args)
        bundle, report = c.compile_content(*args)
        self.assertEqual(report['errors'], [])
        self.assertTrue(c.camp_access(bundle, bundle['camps'][0], lambda *a: True, 1, [Route('GLA', 'Toxin')]))
        self.assertFalse(c.camp_access(bundle, bundle['camps'][0], lambda *a: False, 1, [Route('GLA', 'Toxin')]))
        self.assertFalse(c.camp_access(bundle, bundle['camps'][0], lambda *a: True, 1, [Route('China', 'Tank')]))
        self.assertEqual(args, before)

    def test_unproved_metadata_label_cannot_borrow_another_units_build_path(self):
        args = fixtures()
        args[0]['unitBuildRules'][0]['sourceBuildFacts']['engineLabel'] = 'UNTESTED_OTHER_UNIT'
        bundle, report = c.compile_content(*args)
        self.assertTrue(report['errors'])
        self.assertFalse(c.camp_access(bundle, bundle['camps'][0], lambda *a: True, 1, [Route('China', 'Tank')]))
        self.assertEqual(len(bundle['counters']), 1)  # Preserve the fight, not its false unit association.

    def test_additional_metadata_labels_do_not_extend_native_proof(self):
        args = fixtures()
        unit = args[0]['unitBuildRules'][0]
        original = unit['gameCodeLabels'][0]
        unit['gameCodeLabels'].append('UNTESTED_OTHER_UNIT')
        row = args[1]['recommendations'][0]
        row['attackerVariants'] = ['UNTESTED_OTHER_UNIT']
        for trial in row['trials']:
            trial['attackerTemplate'] = 'UNTESTED_OTHER_UNIT'
        bundle, report = c.compile_content(*args)
        self.assertEqual(unit['sourceBuildFacts']['engineLabel'], original)
        self.assertTrue(report['errors'])
        self.assertFalse(c.camp_access(bundle, bundle['camps'][0], lambda *a: True, 1, [Route('China', 'Tank')]))

    def test_unavailable_or_missing_engine_proof_never_establishes_a_route(self):
        for change in ('unavailable', 'missing', 'empty', 'nonstring'):
            with self.subTest(change=change):
                args = fixtures()
                facts = args[0]['unitBuildRules'][0]['sourceBuildFacts']
                if change == 'unavailable':
                    facts.update(status='unavailable', paths=[])
                elif change == 'missing':
                    facts.pop('engineLabel')
                else:
                    facts['engineLabel'] = '' if change == 'empty' else 123
                bundle, report = c.compile_content(*args)
                self.assertTrue(report['errors'])
                self.assertFalse(c.camp_access(bundle, bundle['camps'][0], lambda *a: True, 1, [Route('China', 'Tank')]))

    def test_established_equivalents_still_need_each_generals_own_requirements(self):
        args = fixtures()
        source, evidence = args[:2]
        tank = source['unitBuildRules'][0]
        nuke = copy.deepcopy(tank)
        nuke.update(unitId='nuke-attacker', general='Nuke', gameCodeLabels=['Nuke_ChinaInfantryTankHunter'])
        nuke['allRequiredItemIds'].append('Shared_WarFactoriesArmsDealers')
        facts = nuke['sourceBuildFacts']
        facts['engineLabel'] = nuke['gameCodeLabels'][0]
        facts['paths'][0].update(general='Nuke', requirements={'all': [
            {'item': item} for item in nuke['allRequiredItemIds']] + [{'science': 'SCIENCE_Separate'}]})
        source['unitBuildRules'].append(nuke)
        source['playerUnitGroups'][0]['unitIds'].append('nuke-attacker')
        evidence['recommendations'][0]['attackerVariants'].append(facts['engineLabel'])
        bundle, report = c.compile_content(*args)
        self.assertEqual(report['errors'], [])
        camp = bundle['camps'][0]
        owned = {'Shared_RocketInfantry'}
        has = lambda item, player: item in owned
        self.assertTrue(c.camp_access(bundle, camp, has, 1, [Route('China', 'Tank')]))
        self.assertFalse(c.camp_access(bundle, camp, has, 1, [Route('China', 'Nuke')]))
        owned.add('Shared_WarFactoriesArmsDealers')
        self.assertFalse(c.camp_access(bundle, camp, has, 1, [Route('China', 'Nuke')]))
        self.assertTrue(c.camp_access(bundle, camp, has, 1, [Route('China', 'Nuke', native_science_has=lambda _: True)]))

    def test_item_audit_uses_same_exact_native_identity_as_access_rule(self):
        bundle, _ = c.compile_content(*toxin_fixture())
        before = copy.deepcopy(bundle)
        audit = item_connections(bundle)
        row = next(row for row in audit['units'] if row['unitId'] == 'attacker')
        self.assertEqual(row['engineLabels'], ['Toxin_GLAInfantryTunnelDefender'])
        self.assertTrue(row['hasCompatibleCounterEvidence'])
        self.assertEqual(row['eligibleCounterIds'], ['evidence'])
        self.assertEqual(bundle, before)

    def test_readiness_promotion_report_uses_native_identity_without_granting_it(self):
        args = toxin_fixture()
        args[0]['unitBuildRules'][0]['sourceBuildFacts']['paths'][0]['requirements'] = {
            'all': [{'item': 'Shared_RocketInfantry'}, {'science': 'SCIENCE_Separate'}]}
        bundle, _ = c.compile_content(*args)
        before = copy.deepcopy(bundle)
        report = readiness.seed_readiness(bundle, (0, 3, 6))
        self.assertEqual(report['nativePromotionReferences'], [
            {'unitId': 'attacker', 'general': 'Toxin', 'science': 'SCIENCE_Separate'}])
        availability = report['counterAvailability'][0]
        self.assertEqual(availability['generalsWithCounter'], [])
        self.assertEqual(availability['generalsIfPromotionsBecomeAvailable'], ['toxin'])
        self.assertFalse(report['readyForGeneration'])
        self.assertEqual(len(report['missionRuleGaps']), 16)
        self.assertEqual(bundle, before)


if __name__ == '__main__':
    unittest.main()
