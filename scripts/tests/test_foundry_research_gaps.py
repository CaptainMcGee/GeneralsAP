"""Focused synthetic research/bundle regressions; not new combat observations."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
import copy
import importlib
import re
import unittest

from test_foundry_content import c, fixtures, Route
from archipelago_audit_research import audit

research = importlib.import_module('_foundry_offline.foundry_research')


def values(body, key):
    return re.findall(r'^\s*' + re.escape(key) + r'\s*=\s*([^;\r\n]+)', body, re.M)


def sections(body, kind):
    return [(kind, part) for part in re.findall(
        r'^\s*' + re.escape(kind) + r'[^\n]*\n(.*?)^\s*End', body, re.M | re.S)]


def menu_fixture(command='PLAYER_UPGRADE', upgrade='Upgrade_ChinaBlackNapalm'):
    blocks = {'Tank_Factory': 'Side = ChinaTankGeneral\nKindOf = STRUCTURE\nCommandSet = Tank_Menu\nPrerequisites\n Object = Tank_Tech\nEnd',
              'Tank_Tech': 'Side = ChinaTankGeneral\nKindOf = STRUCTURE'}
    defs = {('Upgrade', upgrade): {'body': 'BuildCost = 2000', 'source': 'native/upgrade.ini'},
            ('CommandButton', 'Research'): {'body': f'Command = {command}\nUpgrade = {upgrade}', 'source': 'native/commandbutton.ini'},
            ('CommandSet', 'Tank_Menu'): {'body': ' 1 = Research\n ; 2 = Disabled', 'source': 'native/commandset.ini'}}
    groups = [{'name': 'Upgrade_Vehicles', 'templates': [upgrade]},
              {'name': 'Shared_WarFactoriesArmsDealers', 'templates': ['Tank_Factory']},
              {'name': 'Shared_StrategyBuildings', 'templates': ['Tank_Tech']}]
    return blocks, defs, groups, {'units': [], 'buildings': []}


def inspect(args, names=('Upgrade_ChinaBlackNapalm',)):
    return audit(*args, c.ITEM_BINDINGS, object_text=lambda name, blocks: blocks[name],
                 values=values, sections=sections, names=names)


def legacy_entry(command='PLAYER_UPGRADE', science=False):
    # Exercise the old purchase diagnostic without colliding with today's
    # separate free-upgrade catalog. This is not a new supported AP upgrade.
    args=menu_fixture(command=command,upgrade='Upgrade_SyntheticResearch')
    if science:args[1][('CommandButton','Research')]['body']+='\nScience = SCIENCE_Separate'
    if command=='OBJECT_UPGRADE':args[1][('Upgrade','Upgrade_SyntheticResearch')]['body']+='\nType = OBJECT'
    return inspect(args,names=('Upgrade_SyntheticResearch',))['research'][0]


class ResearchGapTests(unittest.TestCase):
    def test_compiler_explains_each_unsupported_configuration(self):
        for field, value, reason in [('attackerUpgrades', ['Upgrade_ChinaBlackNapalm'], 'not qualified'),
                                     ('attackerWeaponSetFlags', ['CRATEUPGRADE_TWO'], 'salvage'),
                                     ('attackerMicro', 'laser_lock', 'special orders')]:
            args = fixtures()
            for trial in args[1]['recommendations'][0]['trials']: trial[field] = value
            counters, issues = c.evidence_counters(args[1], args[3])
            self.assertEqual(counters, [])
            self.assertIn(reason, issues[0]['reason'])

    def test_imported_bundle_cannot_relabel_upgraded_evidence_as_base(self):
        for field, value in [('attackerUpgrades', ['Upgrade_ChinaBlackNapalm']),
                             ('attackerWeaponSetFlags', ['CRATEUPGRADE_TWO']),
                             ('attackerMicro', 'laser_lock'), ('attackerUpgrades', 'Upgrade_ChinaBlackNapalm'),
                             ('attackerUpgrades', None)]:
            bundle, _ = c.compile_content(*fixtures())
            bundle['counters'][0][field] = value
            bundle['bundleHash'] = c.digest({k:v for k,v in bundle.items() if k != 'bundleHash'})
            with self.assertRaisesRegex(ValueError, '[Aa]ttacker'):
                c.validate_bundle(bundle)
            self.assertFalse(c.camp_access(bundle, bundle['camps'][0], lambda *a: True, 1, [Route('China', 'Tank')]))

    def test_legacy_base_counter_still_works_without_new_fields(self):
        bundle, _ = c.compile_content(*fixtures())
        c.validate_bundle(bundle)
        self.assertTrue(c.camp_access(bundle, bundle['camps'][0], lambda *a: True, 1, [Route('China', 'Tank')]))
        self.assertNotIn('attackerUpgrades', bundle['counters'][0])

    def test_native_menu_is_not_itself_combat_or_research_grant(self):
        args = menu_fixture()
        before = copy.deepcopy(args)
        report = inspect(args)
        self.assertEqual(args, before)
        self.assertEqual(report, inspect(args))
        self.assertFalse(report['combatQualified'])
        self.assertFalse(report['counterAdmission'])
        self.assertFalse(report['researchGranted'])
        entry = report['research'][0]
        self.assertEqual(entry['nativeCost'], '2000')
        self.assertEqual(entry['paths'][0]['producer'], 'Tank_Factory')
        self.assertTrue(entry['paths'][0]['deliverySupported'])

    def test_research_requires_unit_facility_technology_and_permission(self):
        entry = legacy_entry()
        unit = fixtures()[0]['unitBuildRules'][0]
        route = Route('China', 'Tank')
        for missing in ('Shared_RocketInfantry', 'Shared_WarFactoriesArmsDealers',
                        'Shared_StrategyBuildings', 'Upgrade_Vehicles'):
            self.assertFalse(research.research_available(entry, unit, route, lambda name, _: name != missing, 1), missing)
        self.assertTrue(research.research_available(entry, unit, route, lambda *a: True, 1))

    def test_wrong_general_cannot_borrow_research_menu(self):
        entry = inspect(menu_fixture())['research'][0]
        unit = fixtures()[0]['unitBuildRules'][0]
        self.assertFalse(research.research_available(entry, unit, Route('China', 'Nuke'), lambda *a: True, 1))
        self.assertFalse(research.research_available(entry, unit, Route('USA', 'Tank'), lambda *a: True, 1))
        unit['sourceBuildFacts']['paths'][0]['general'] = 'Nuke'
        self.assertFalse(research.research_available(entry, unit, Route('China', 'Nuke'), lambda *a: True, 1))

    def test_separate_promotion_is_not_assumed_owned(self):
        entry = legacy_entry(science=True)
        unit = fixtures()[0]['unitBuildRules'][0]
        self.assertFalse(research.research_available(entry, unit, Route('China', 'Tank'), lambda *a: True, 1))
        route = Route('China', 'Tank', native_science_has=lambda name: name == 'SCIENCE_Separate')
        self.assertTrue(research.research_available(entry, unit, route, lambda *a: True, 1))

    def test_unknown_group_or_additional_research_stays_blocked(self):
        for mutation in ('missing', 'unsupported', 'needed_upgrade', 'cycle'):
            args = menu_fixture()
            if mutation == 'missing': args[2][0]['templates'] = []
            if mutation == 'unsupported': args[2][0]['name'] = 'Upgrade_Unsupported'
            if mutation == 'needed_upgrade': args[1][('CommandButton', 'Research')]['body'] += '\nNeededUpgrade = Upgrade_Unproved'
            if mutation == 'cycle': args[0]['Tank_Tech'] += '\nPrerequisites\n Object = Tank_Factory\nEnd'
            entry = inspect(args)['research'][0]
            self.assertTrue(entry['gaps'])
            self.assertFalse(entry['paths'][0]['deliverySupported'])
            self.assertFalse(research.research_available(entry, fixtures()[0]['unitBuildRules'][0],
                Route('China', 'Tank'), lambda *a: True, 1))

    def test_object_addon_requires_exact_chassis(self):
        entry = legacy_entry(command='OBJECT_UPGRADE')
        unit = fixtures()[0]['unitBuildRules'][0]
        self.assertFalse(research.research_available(entry, unit, Route('China', 'Tank'), lambda *a: True, 1))
        unit['sourceBuildFacts']['engineLabel'] = 'Tank_Factory'
        self.assertTrue(research.research_available(entry, unit, Route('China', 'Tank'), lambda *a: True, 1))

    def test_disabled_or_absent_native_research_cannot_be_invented(self):
        args = menu_fixture()
        args[1][('CommandSet', 'Tank_Menu')]['body'] = '; 1 = Research'
        self.assertFalse(inspect(args)['research'][0]['paths'])
        args[1].pop(('Upgrade', 'Upgrade_ChinaBlackNapalm'))
        self.assertEqual(inspect(args)['research'][0]['gaps'], ['No native Upgrade definition'])

    def test_default_menu_is_not_confused_with_nested_future_menu(self):
        args = menu_fixture()
        args[0]['Tank_Factory'] += '\nBehavior = CommandSetUpgrade ModuleTag_Menu\n CommandSet = UpgradedMenu\nEnd'
        entry = inspect(args)['research'][0]
        self.assertEqual(entry['paths'][0]['commandSet'], 'Tank_Menu')
        self.assertTrue(entry['paths'][0]['deliverySupported'])

    def test_research_only_in_future_menu_is_not_initially_available(self):
        args = menu_fixture()
        args[0]['Tank_Factory'] = args[0]['Tank_Factory'].replace('CommandSet = Tank_Menu', 'CommandSet = EmptyMenu')
        args[0]['Tank_Factory'] += '\nBehavior = CommandSetUpgrade ModuleTag_Menu\n CommandSet = Tank_Menu\nEnd'
        self.assertFalse(inspect(args)['research'][0]['paths'])

    def test_malformed_research_type_is_never_an_available_permission(self):
        entry = inspect(menu_fixture())['research'][0]
        entry['type'] = 'INVENTED'
        self.assertFalse(research.research_available(entry, fixtures()[0]['unitBuildRules'][0],
            Route('China', 'Tank'), lambda *a: True, 1))


if __name__ == '__main__': unittest.main()
