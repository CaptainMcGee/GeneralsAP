"""Map-name fixes preserve schema identities and agree with editor map assets."""
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from archipelago_import_camp_positions import EDITOR_MAPS
from archipelago_audit_map_names import compare_names


class MapNameTests(unittest.TestCase):
    def setUp(self):
        self.header = (ROOT / 'GeneralsMD/Code/GameEngine/Include/GameLogic/APMapNames.h').read_text()
        self.source = (ROOT / 'GeneralsMD/Code/GameEngine/Source/GameLogic/ArchipelagoSlotData.cpp').read_text()
        self.rows = re.findall(r'\{"([a-z_]+)", "([A-Za-z0-9_]+)", "([A-Za-z0-9_]+)"\}', self.header)

    def test_all_eight_retail_names_match_existing_editor_map_ids(self):
        self.assertEqual(len(self.rows), 8)
        self.assertEqual({retail: key for key, retail, _ in self.rows}, EDITOR_MAPS)
        for _, leaf, _ in self.rows:
            self.assertTrue((ROOT / 'tools/cluster-editor/public/maps' / (leaf + '.map')).is_file())

    def test_legacy_leaf_spellings_remain_explicit_not_fuzzy(self):
        aliases = {key: old for key, _, old in self.rows}
        self.assertEqual(aliases['toxin'], 'GC_ToxinGeneral')
        self.assertEqual(aliases['air_force'], 'GC_AirForceGeneral')
        self.assertEqual(aliases['superweapon'], 'GC_SuperweaponGeneral')
        self.assertEqual(aliases['stealth'], 'GC_StealthGeneral')
        self.assertEqual(aliases['boss'], 'GC_BossGeneral')
        self.assertNotIn('strstr', self.header)

    def test_actual_native_mapping_and_lookup_use_shared_table(self):
        self.assertIn('APMapNames::retailLeaf( mapKey.str() )', self.source)
        self.assertIn('APMapNames::matches( m_maps[i].mapKey.str(), mapLeafName.str() )', self.source)

    def test_compiled_regression_has_cross_mission_and_unknown_negative_controls(self):
        source = (ROOT / 'scripts/tests/foundry_native/EasyPacketTests.cpp').read_text()
        self.assertIn('Cross-mission alias', source)
        self.assertIn('GC_ChemGeneralExtra', source)
        self.assertIn('"unknown", "GC_ChemGeneral"', source)

    def test_campaign_comparison_refuses_missing_or_wrong_leaf(self):
        campaign = '\n'.join(f'Map Maps\\{retail}\\{retail}.map' for _, retail, _ in self.rows)
        self.assertTrue(compare_names(campaign, self.rows)['passed'])
        self.assertFalse(compare_names(campaign.replace('GC_ChemGeneral', 'GC_ToxinGeneral'), self.rows)['passed'])
        self.assertFalse(compare_names('', self.rows)['passed'])


if __name__ == '__main__':
    unittest.main()
