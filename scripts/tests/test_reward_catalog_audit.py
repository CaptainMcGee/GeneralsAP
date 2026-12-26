"""Native-menu audit and capacity math only; no seed generation or game launch."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
import copy
from pathlib import Path
import unittest
from unittest.mock import patch

from test_foundry_content import c
from archipelago_build_foundry import REPO, read
import archipelago_audit_reward_catalog as audit
from _foundry_offline.constants import MAP_SLOTS, cluster_unit_location_id
from _foundry_offline.permanent_rewards import RewardPolicy, PoolMismatch
from _foundry_offline.reward_pool import plan_pool


class CampCapacityTests(unittest.TestCase):
    def test_six_to_nine_camps_have_distinct_stable_root_ids(self):
        for camps,expected in ((6,391),(7,455),(8,519),(9,583)):
            roots={cluster_unit_location_id(m,c,u) for m in MAP_SLOTS
                   for c in range(camps) for u in range(1,9)}
            self.assertEqual(len(roots)+7,expected)
            self.assertEqual(audit.camp_checks(camps),expected)
        for bad in (True,0,101,6.0,'6'):
            with self.assertRaises(ValueError):audit.camp_checks(bad)
        for bad in (True,0,100):
            with self.assertRaises(ValueError):audit.camp_checks(6,bad)

    def test_family_decisions_preserve_variant_effects_and_native_operations(self):
        self.assertEqual(audit.FAMILIES['Upgrade_Fanaticism'],'Upgrade_Nationalism')
        self.assertEqual(audit.FAMILIES['Upgrade_Infa_ChinaHelixBattleBunker'],'Upgrade_ChinaHelixBattleBunker')
        self.assertEqual(audit.FAMILIES['Upgrade_ChinaSatelliteHackTwo'],'Upgrade_ChinaSatelliteHackOne')
        self.assertEqual(len(audit.INTERNAL),7)
        self.assertNotIn('Upgrade_GLAToxinShells',audit.FAMILIES)
        self.assertIn('innate',audit.REVIEW_NOTES['Chem_Upgrade_GLAAnthraxGamma'])


class PinnedNativeAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder=REPO/'build/archipelago/medium-placement-tank-check-20261108-a'
        cls.root=cls.folder/'Runtime/Game'
        if not (cls.root/'INIZH.big').is_file():
            raise unittest.SkipTest('Pinned retail audit input unavailable')
        cls.bundle=read(cls.folder/'candidate/content.json')
        cls.before=copy.deepcopy(cls.bundle)
        cls.result=audit.audit(cls.root,cls.bundle)

    def test_every_native_purchase_is_accounted_for_without_phantom_items(self):
        result=self.result
        self.assertEqual(result['unresolved'],[])
        self.assertEqual((result['nativePurchaseLabels'],result['meaningfulFamilies'],result['meaningfulCopies']),(68,55,56))
        labels={r['nativeUpgrade'] for r in result['rows']}
        self.assertEqual(len(labels),68)
        self.assertTrue(all(r['nativeDefinitionHash'] and r['paths'] for r in result['rows']))
        families={f['id']:f for f in result['families']}
        self.assertFalse(audit.INTERNAL & set(families))
        self.assertFalse({'Upgrade_ChinaRadar','Upgrade_GLARadarVanScan'} & set(families))
        self.assertEqual(families['Upgrade_ChinaSatelliteHackOne']['copies'],2)
        self.assertIn('Chem_Upgrade_GLAAnthraxGamma',families)
        self.assertEqual(self.bundle,self.before)
        self.assertFalse(result['generatedSeed']);self.assertFalse(result['launchedGame'])

    def test_all_27_selections_count_only_their_generals_and_show_the_shortage(self):
        from _foundry_offline.individual_units import selected_items
        rows=self.result['selections']
        self.assertEqual(len(rows),27)
        self.assertEqual(len({tuple(r['generals']) for r in rows}),27)
        for row in rows:
            indices=tuple(audit_name for audit_name in range(9)
                          if self.result['generals'][audit_name]['general'] in row['generals'])
            for mode in ('individual_general','individual_shared'):
                items=selected_items(indices,mode)
                self.assertEqual(len(items),len({r[0] for r in items}))
                self.assertEqual(len(items),len({r[1] for r in items}))
            self.assertEqual(len(row['generals']),3)
            self.assertEqual(sum(row['unitItemsByGeneral'].values()),row['individualUnitItems'])
            self.assertEqual(row['currentItems']['individual_general'],row['currentItems']['individual_shared'])
            self.assertGreaterEqual(row['proposedItemCeilings']['grouped'],row['currentItems']['grouped'])
            delta=row['proposedGeneralSpecificCategories']-row['currentGroupedCategories']
            self.assertEqual(row['proposedGroupedUnitsPerGeneralCeiling'],row['proposedItemCeilings']['grouped']+delta)
            self.assertTrue(all(g['current']['grouped']>0 and g['auditedCeiling']['grouped']>0 for g in row['gaps']))
        selected=rows[0]
        self.assertEqual(selected['generals'],['air_force','tank','toxin'])
        self.assertEqual(selected['currentItems']['grouped'],116)
        self.assertEqual(selected['currentItems']['individual_general'],146)
        self.assertEqual(selected['proposedGroupedUnitsPerGeneralCeiling'],150)
        self.assertNotIn('Shared_Tanks',selected['groupedUnitCategories']['air_force'])
        self.assertNotIn('Shared_PlaneTypeAircraft',selected['groupedUnitCategories']['toxin'])
        self.assertNotIn('Shared_Artillery',selected['groupedUnitCategories']['tank'])

    def test_old_31_preset_reports_two_missing_rewards_and_keeps_saved_data(self):
        with self.assertRaisesRegex(PoolMismatch,'retired Building Repairs') as caught:
            plan_pool(self.bundle,RewardPolicy(),(0,3,6),'shuffled_optional',authoring_playtest=True)
        report=caught.exception.report
        self.assertEqual((report['locationCount'],report['itemCount'],report['difference']),(31,29,2))
        self.assertNotIn('Building Repairs',report['counts'])
        self.assertEqual(self.bundle,self.before)
        from _foundry_offline.authoring_playtest import pool, OPTIONAL_ITEMS
        self.assertEqual(OPTIONAL_ITEMS.count('Building Repairs'),2)
        # The historical reader/helper remains intact; only new construction stops.
        core=['legacy-core-'+str(n) for n in range(22)]
        old,_=pool(core,['Flashbangs','TOW Missiles','Countermeasures'],RewardPolicy(),31,{})
        self.assertEqual(len(old),31);self.assertEqual(old.count('Building Repairs'),2)

    def test_missing_native_buttons_are_not_silently_ignored(self):
        sources=audit.inspect(self.root)
        button=self.result['rows'][0]['paths'][0]['button']
        del sources[2][button]
        with patch.object(audit,'inspect',return_value=sources):
            result=audit.audit(self.root,self.bundle)
        self.assertTrue(any(r.get('button')==button for r in result['unresolved']))

    def test_deterministic_read_only_audit(self):
        self.assertEqual(audit.audit(self.root,self.bundle),self.result)


if __name__=='__main__':unittest.main()
