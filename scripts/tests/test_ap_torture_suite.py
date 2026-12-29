"""Fast unittest wrapper for scripts/ap_torture_suite.py.

Exercises:
- Complete Save-v14 migration torture suite (v5..v13 -> v14 + v14 -> v14, all 3 v7 unit modes,
  v12 entry v1/v2, v13 supply v1/v2, repeatable filler sequences, expanded permanent rewards,
  cross-category sequence collision rejection, monotonic commitSave cursor invariants, and
  3-pass byte-identical round-trip idempotency).
- All 24 invalid-YAML / retired-item negative controls failing closed cleanly.
- Fast deterministic 12-seed anchor subset covering auto/6..9 camps, pair_specific_camps,
  per_unit/per_camp/auto granularity, tech_building_capture_checks, per_general_victories,
  medals_required_for_boss 4..7, one_per_faction + all_nine, all 4 unit unlock modes,
  shared/per_general upgrades, shared/pair_specific/legacy mission entry, tight/standard/comfortable,
  earned/shuffled/shuffled_optional promotions, expanded rewards, traps, and poolOverflowWarning.
"""
from __future__ import annotations

import copy
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import ap_torture_suite as torture  # noqa: E402


class TestApTortureSuite(unittest.TestCase):
    def test_300_seed_spec_matrix_coverage(self) -> None:
        specs = torture.build_300_seed_specs(300)
        self.assertEqual(len(specs), 300)

        trios_seen = set()
        camps_seen = set()
        medals_seen = set()
        umodes_seen = set()
        comforts_seen = set()
        overflow_count = 0
        for sp in specs:
            opts = sp["options"]
            if opts.get("general_roster") == "one_per_faction" and all(
                k in opts for k in ("starting_generals_usa", "starting_generals_china", "starting_generals_gla")
            ):
                trios_seen.add(
                    (
                        opts["starting_generals_usa"],
                        opts["starting_generals_china"],
                        opts["starting_generals_gla"],
                    )
                )
            if "camps_per_mission" in opts:
                camps_seen.add(str(opts["camps_per_mission"]))
            if "medals_required_for_boss" in opts:
                medals_seen.add(int(opts["medals_required_for_boss"]))
            if "unit_unlock_mode" in opts:
                umodes_seen.add(str(opts["unit_unlock_mode"]))
            if "logic_comfort" in opts:
                comforts_seen.add(str(opts["logic_comfort"]))
            if sp["expectOverflow"]:
                overflow_count += 1

        self.assertEqual(len(trios_seen), 27)
        self.assertEqual(camps_seen, {"auto", "6", "7", "8", "9"})
        self.assertEqual(medals_seen, {4, 5, 6, 7})
        self.assertEqual(umodes_seen, {"grouped", "individual_shared", "grouped_per_general", "individual_general"})
        self.assertEqual(comforts_seen, {"tight", "standard", "comfortable"})
        self.assertGreaterEqual(overflow_count, 12)

    def test_save_v14_migration_and_three_pass_idempotency(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="test_save_v14_"))
        try:
            res = torture.run_save_v14_migration_torture(tmp, bridge_dll=None)
            self.assertTrue(res["passed"])
            self.assertEqual(res["pythonLegacyVariantsMigrated"], 14)
            self.assertEqual(res["pythonConflictGuardsVerified"], 13)

            v5 = torture.build_legacy_save_fixture(5)
            v14 = torture.migrate_save_to_v14(
                v5,
                inbound_items=[
                    {"sequence": 50, "kind": "grant_filler", "groupId": "cash_crate", "apItemId": 270100412},
                    {"sequence": 51, "kind": "grant_filler", "groupId": "xp_crate", "apItemId": 270100413},
                    {"sequence": 52, "kind": "grant_expanded", "groupId": "extra_starting_builder", "apItemId": 270100409},
                ],
            )
            self.assertEqual(v14["version"], 14)
            self.assertEqual(v14["completedLocations"], sorted(v5["completedLocations"]))
            self.assertEqual(v14["startingGenerals"], sorted(v5["startingGenerals"]))
            self.assertEqual(v14["receivedFillerRewards"]["cash_crate"], [50])
            self.assertEqual(v14["receivedFillerRewards"]["xp_crate"], [51])
            self.assertEqual(v14["receivedExpandedRewards"]["extra_starting_builder"], [52])
            self.assertEqual(v14["lastAppliedReceivedItemSequence"], 52)

            with self.assertRaises(ValueError):
                bad = copy.deepcopy(v14)
                torture.migrate_save_to_v14(
                    bad,
                    inbound_items=[
                        {"sequence": 50, "kind": "grant_filler", "groupId": "xp_crate", "apItemId": 270100413},
                    ],
                )
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_negative_controls_fail_closed(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="test_torture_neg_"))
        try:
            neg = torture.run_negative_controls(tmp)
            self.assertEqual(len(neg), 24)
            self.assertTrue(all(r["passed"] for r in neg))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_fast_deterministic_12_seed_anchor_subset(self) -> None:
        b8 = torture._get_bundle_8map()
        self.assertEqual(len(b8["camps"]), 82)
        self.assertEqual(sum(1 for c in b8["camps"] if c["mapKey"] == "boss"), 0)
        self.assertEqual(len(b8.get("techBuildings", ())), 37)
        self.assertEqual(sum(1 for tb in b8.get("techBuildings", ()) if tb["mapKey"] == "boss"), 0)

        res = torture.run_torture_suite(
            seeds=12,
            skip_bridge=True,
            skip_negative_controls=True,
        )
        self.assertTrue(res["passed"])
        self.assertEqual(res["yamlSeedsPassed"], 12)
        self.assertGreaterEqual(res["overflowSeedsVerified"], 2)


if __name__ == "__main__":
    unittest.main()
