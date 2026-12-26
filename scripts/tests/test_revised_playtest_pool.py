"""Explicit future pool revision: real items, unchanged checks and historical data."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from copy import deepcopy
import unittest

from test_foundry_content import c
from _foundry_offline.reward_pool import plan_pool
from _foundry_offline.permanent_rewards import RewardPolicy, PoolMismatch
from _foundry_offline import authoring_playtest as p
from _foundry_offline.item_groups import ITEM_BINDINGS


class RevisedPlaytestPoolTests(unittest.TestCase):
    def content(self):
        from archipelago_build_foundry import REPO, read
        path=REPO/'build/archipelago/medium-placement-tank-check-20261108-a/candidate/content.json'
        if not path.is_file():self.skipTest('Preserved local content required')
        bundle=read(path);bundle.pop('missionRules',None);bundle['playtestPoolVersion']=2
        bundle['bundleHash']=c.digest({k:v for k,v in bundle.items() if k!='bundleHash'})
        return bundle

    def test_current_revision_is_exact_and_preserves_legacy_tuple(self):
        bundle=self.content();before=deepcopy(bundle)
        pool,report=plan_pool(bundle,RewardPolicy(),(0,3,6),'shuffled_optional',authoring_playtest=True)
        self.assertEqual(len(pool),31);self.assertEqual(report['coreCount'],24)
        self.assertEqual(report['difference'],0);self.assertEqual(report['playtestPoolVersion'],2)
        self.assertEqual(len(report['explicitOptionalItems']),7)
        self.assertNotIn('Building Repairs',pool)
        for name in ('Income Buildings','Superweapon Buildings'):
            self.assertEqual(pool.count(name),1);self.assertEqual(report['classifications'][name],'progression')
        self.assertEqual(p.OPTIONAL_ITEMS.count('Building Repairs'),2)
        self.assertEqual(bundle,before)
        self.assertEqual(p.declaration(report)['playtestPoolVersion'],2)

    def test_unknown_or_implicit_revisions_do_not_rewrite_the_pool(self):
        for version in (0,3,True,'2'):
            bundle=self.content();bundle['playtestPoolVersion']=version
            bundle['bundleHash']=c.digest({k:v for k,v in bundle.items() if k!='bundleHash'})
            with self.assertRaises(ValueError):c.validate_bundle(bundle)
        bundle=self.content();del bundle['playtestPoolVersion']
        bundle['bundleHash']=c.digest({k:v for k,v in bundle.items() if k!='bundleHash'})
        with self.assertRaisesRegex(PoolMismatch,'Historical 31-check'):
            plan_pool(bundle,RewardPolicy(),(0,3,6),'shuffled_optional',authoring_playtest=True)

    def test_new_ids_are_reserved_without_changing_existing_bindings(self):
        self.assertEqual(ITEM_BINDINGS['Shared_AltMoneyBuildings'],('Income Buildings',270100019))
        self.assertEqual(ITEM_BINDINGS['Shared_Superweapons'],('Superweapon Buildings',270100020))
        self.assertEqual(ITEM_BINDINGS['Upgrade_Vehicles'][1],270100018)
        from _foundry_offline.items import ITEM_NAME_TO_ID
        self.assertEqual(len(ITEM_NAME_TO_ID),len(set(ITEM_NAME_TO_ID.values())))

    def reviewed_bundle(self):
        from archipelago_build_foundry import REPO, read
        path = REPO / 'build/archipelago/mission-world-readiness-20261116-a/proposals-e/content.provisional.json'
        if not path.is_file():
            self.skipTest('Preserved v4 mission proposal required')
        return read(path)

    def plan_with(self, bundle, plans):
        rules = dict(bundle['missionRules'], plans=plans)
        rules['rulesHash'] = c.digest({k: v for k, v in rules.items() if k != 'rulesHash'})
        candidate = dict(bundle, missionRules=rules)
        candidate['bundleHash'] = c.digest({k: v for k, v in candidate.items() if k != 'bundleHash'})
        return plan_pool(candidate, RewardPolicy(), (0, 3, 6), 'shuffled_optional', authoring_playtest=True)

    def test_paid_tank_plan_survives_independent_unoffered_alternatives_in_either_order(self):
        bundle = self.reviewed_bundle()
        tank = [p for p in bundle['missionRules']['plans'] if p['mapKey'] == 'tank']
        paid = next(p for p in tank if not p['startingReinforcements'])
        expected_pool, expected_report = self.plan_with(bundle, [paid])
        self.assertEqual(len(expected_pool), 31)
        for alternatives in (tank, list(reversed(tank))):
            pool, report = self.plan_with(bundle, alternatives)
            self.assertEqual(pool, expected_pool)
            self.assertEqual(report['classifications'], expected_report['classifications'])
        with self.assertRaisesRegex(ValueError, 'tank opening/hold/win .*Starting'):
            self.plan_with(bundle, [p for p in tank if p is not paid])

    def test_opening_or_another_generals_plan_cannot_cover_a_missing_win(self):
        bundle = self.reviewed_bundle()
        paid = deepcopy(next(p for p in bundle['missionRules']['plans'] if not p['startingReinforcements']))
        unsupported = deepcopy(paid)
        unsupported['id'] += '-unsupported-win'
        next(a for a in unsupported['actions'] if a.get('stage') == 'win')['items'] = ['Building Repairs']
        opening_only = dict(paid, assessments={'opening': paid['assessments']['opening']})
        wrong_general = dict(paid, id='not-selected', general='laser')
        self_map = dict(paid, id='cannot-enter-tank', general='tank')
        with self.assertRaisesRegex(ValueError, r'No offered mission alternative for tank win .*Building Repairs'):
            self.plan_with(bundle, [opening_only, wrong_general, self_map, unsupported])

    def test_full_preset_reports_only_the_maps_that_still_lack_an_offered_alternative(self):
        bundle = self.reviewed_bundle()
        with self.assertRaises(ValueError) as caught:
            self.plan_with(bundle, bundle['missionRules']['plans'])
        reason = str(caught.exception)
        self.assertNotRegex(reason, r'\btank (?:opening|hold|win)')
        for mission in ('air_force', 'laser', 'nuke', 'stealth', 'superweapon', 'boss', 'toxin'):
            self.assertIn(mission + ' opening', reason)
        for mission in ('superweapon', 'boss'):
            self.assertIn(mission + ' opening (', reason)


if __name__=='__main__':unittest.main()
