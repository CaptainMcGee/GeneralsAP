"""Unit tests for the offline All-AP-Item Hold Impact Analyzer & sweep reinforcement injection."""

from __future__ import annotations

import pathlib
import sys
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


class TestAnalyzeApHoldItems(unittest.TestCase):
    def test_inventory_covers_all_eight_families(self) -> None:
        import analyze_ap_hold_items as mod

        upg_costs, obj_costs = mod.load_retail_costs()
        inv = mod.build_item_inventory(upg_costs, obj_costs)
        self.assertEqual(inv["unitGroups"]["count"], 17)
        self.assertEqual(inv["permanentRewards"]["count"], 9)
        self.assertEqual(inv["freeUpgrades"]["count"], 30)
        self.assertEqual(inv["freeUpgrades"]["groupEffectsCount"], 2)
        self.assertEqual(inv["startingReinforcements"]["rowCount"], 82)
        self.assertGreater(inv["scopedIndividualUnits"]["count"], 0)
        self.assertGreater(inv["promotions"]["optionalCount"], 0)
        self.assertEqual(inv["missionEntries"]["victoryMedalCount"], 7)
        self.assertEqual(inv["sequentialTraps"]["count"], 2)

        perm_by_key = {x["key"]: x for x in inv["permanentRewards"]["items"]}
        self.assertEqual(perm_by_key["vehicle_discount"]["status"], "active")
        self.assertEqual(perm_by_key["production"]["status"], "active")
        self.assertEqual(perm_by_key["repairs"]["status"], "retired")
        self.assertEqual(perm_by_key["supply_yield"]["status"], "active")

    def test_reinforcement_and_extra_groups_payload(self) -> None:
        import ap_balance_sweep as sweep

        slot, inbound = sweep.build_bridge_payloads(
            gen_prof=sweep.GENERAL_PROFILES["infantry"],
            map_key="tank",
            seed_id="reinf-test",
            nonce="reinf-nonce",
            unlocked_groups=["Shared_BaseDefenses", "Shared_WarFactoriesArmsDealers", "Shared_RocketInfantry"],
            initial_cash=5000,
            reinforcement_keys=[
                "reinforcement.Infa_ChinaInfantryTankHunter",
                "reinforcement.Infa_ChinaTankDragon",
            ],
        )
        self.assertEqual(slot["logicModel"], "generalszh-foundry-starting-reinforcements-v1")
        self.assertIn("reinforcementPolicy", slot)
        self.assertEqual(inbound["reinforcementPolicy"], slot["reinforcementPolicy"])
        reinf_items = [r for r in inbound["receivedItems"] if r["kind"] == "grant_reinforcement"]
        self.assertEqual(len(reinf_items), 2)
        self.assertEqual(
            {r["groupId"] for r in reinf_items},
            {"reinforcement.Infa_ChinaInfantryTankHunter", "reinforcement.Infa_ChinaTankDragon"},
        )


if __name__ == "__main__":
    unittest.main()
