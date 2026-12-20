"""Bounded in-process Python contracts only; no builds, game, socket or GUI."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
MODULES=(
    'test_optional_promotions','test_tank_slice_proposal','test_tank_slice_build','test_private_msvc',
    'test_archipelago_promotions','test_ap_addon_choice','test_foundry_content',
    'test_foundry_ap_state','test_foundry_mission_defaults','test_ap_free_upgrades',
    'test_offline_path',
)
if __name__=='__main__':
    suite=unittest.defaultTestLoader.loadTestsFromNames(MODULES)
    result=unittest.TextTestRunner(verbosity=1).run(suite)
    raise SystemExit(not result.wasSuccessful())
