"""Pure-Python unit tests for 2-slot multiworld support in ap_seed_playthrough.py."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import ap_seed_playthrough as asp  # noqa: E402


class Multiworld2SlotYamlTests(unittest.TestCase):
    def test_generates_complementary_distinct_player_yamls(self) -> None:
        yamls = asp.build_multiworld_2slot_player_yamls("combat_lab_v2")
        self.assertEqual(set(yamls.keys()), {asp.SLOT_PLAYER1, asp.SLOT_PLAYER2})

        p1 = yamls[asp.SLOT_PLAYER1]
        p2 = yamls[asp.SLOT_PLAYER2]
        self.assertEqual(p1["name"], "Player1")
        self.assertEqual(p2["name"], "Player2")
        self.assertEqual(p1["game"], asp.GAME_NAME)
        self.assertEqual(p2["game"], asp.GAME_NAME)

        o1 = p1[asp.GAME_NAME]
        o2 = p2[asp.GAME_NAME]
        self.assertEqual(o1["content_mode"], "combat_lab_v2")
        self.assertEqual(o2["content_mode"], "combat_lab_v2")
        self.assertNotEqual(o1["starting_generals_usa"], o2["starting_generals_usa"])
        self.assertNotEqual(o1["starting_generals_china"], o2["starting_generals_china"])
        self.assertNotEqual(o1["starting_generals_gla"], o2["starting_generals_gla"])
        self.assertNotEqual(o1["initial_cash"], o2["initial_cash"])

        # Rendered YAML quotes the game key containing ':' and preserves booleans/ints
        rendered = asp.render_player_yaml_text(p1)
        self.assertIn("name: Player1", rendered)
        self.assertIn(f'"{asp.GAME_NAME}":', rendered)
        self.assertIn("pair_specific_camps: false", rendered)
        self.assertIn("tech_building_capture_checks: true", rendered)
        self.assertIn("initial_cash: 5000", rendered)

    def test_rejects_duplicate_player_names(self) -> None:
        with self.assertRaises(ValueError):
            asp.build_multiworld_2slot_player_yamls(p1_name="Same", p2_name="Same")

    def test_overrides_apply_per_player_without_mutation(self) -> None:
        yamls = asp.build_multiworld_2slot_player_yamls(
            p1_overrides={"initial_cash": 4000},
            p2_overrides={"medals_required_for_boss": 6},
        )
        self.assertEqual(yamls["Player1"][asp.GAME_NAME]["initial_cash"], 4000)
        self.assertEqual(yamls["Player2"][asp.GAME_NAME]["initial_cash"], 7500)
        self.assertEqual(yamls["Player1"][asp.GAME_NAME]["medals_required_for_boss"], 4)
        self.assertEqual(yamls["Player2"][asp.GAME_NAME]["medals_required_for_boss"], 6)
        self.assertEqual(asp.DEFAULT_MULTIWORLD_2SLOT_PLAYERS["Player1"]["initial_cash"], 5000)


class SlotDataIsolationTests(unittest.TestCase):
    def _base_slots(self) -> tuple[dict, dict]:
        return (
            {
                "slotName": "Player1",
                "seedId": "seed-123",
                "sessionNonce": "nonce-p1",
                "starterGenerals": [0, 3, 6],
            },
            {
                "slotName": "Player2",
                "seedId": "seed-123",
                "sessionNonce": "nonce-p2",
                "starterGenerals": [1, 5, 8],
            },
        )

    def test_accepts_isolated_slots(self) -> None:
        sd1, sd2 = self._base_slots()
        res = asp.verify_slot_data_isolation(sd1, sd2)
        self.assertEqual(res["player1Slot"], "Player1")
        self.assertEqual(res["player2Slot"], "Player2")
        self.assertTrue(res["distinctNonces"])
        self.assertEqual(res["player1Starters"], [0, 3, 6])
        self.assertEqual(res["player2Starters"], [1, 5, 8])

    def test_rejects_shared_nonce_seed_mismatch_and_identical_starters(self) -> None:
        sd1, sd2 = self._base_slots()
        sd2["sessionNonce"] = "nonce-p1"
        with self.assertRaises(AssertionError):
            asp.verify_slot_data_isolation(sd1, sd2)

        sd1, sd2 = self._base_slots()
        sd2["seedId"] = "other-seed"
        with self.assertRaises(AssertionError):
            asp.verify_slot_data_isolation(sd1, sd2)

        sd1, sd2 = self._base_slots()
        sd2["starterGenerals"] = [0, 3, 6]
        with self.assertRaises(AssertionError):
            asp.verify_slot_data_isolation(sd1, sd2)

        sd1, sd2 = self._base_slots()
        sd2["slotName"] = "Player1"
        with self.assertRaises(AssertionError):
            asp.verify_slot_data_isolation(sd1, sd2)


class CrossSlotTransferHelperTests(unittest.TestCase):
    def test_extract_cross_slot_targets_from_spoiler(self) -> None:
        spoiler = (
            "Locations:\n"
            "Air Force Camp 1 (Player1): Shared Tanks (Player2)\n"
            "Air Force Camp 2 (Player1): Shared Barracks (Player1)\n"
            "Laser Oil Derrick (Player2): Air Force General Medal (Player1)\n"
            "Playthrough:\n"
            "0: {\n"
        )
        p1_to_p2 = asp.extract_cross_slot_targets_from_spoiler(
            spoiler, sender_slot="Player1", receiver_slot="Player2",
        )
        p2_to_p1 = asp.extract_cross_slot_targets_from_spoiler(
            spoiler, sender_slot="Player2", receiver_slot="Player1",
        )
        self.assertEqual(len(p1_to_p2), 1)
        self.assertEqual(p1_to_p2[0]["locationName"], "Air Force Camp 1")
        self.assertEqual(p1_to_p2[0]["itemName"], "Shared Tanks")
        self.assertEqual(len(p2_to_p1), 1)
        self.assertEqual(p2_to_p1[0]["locationName"], "Laser Oil Derrick")
        self.assertEqual(p2_to_p1[0]["itemName"], "Air Force General Medal")

    def test_verifies_cross_slot_delivery_and_rejects_missing_or_duplicate(self) -> None:
        before = [{"sequence": 1, "apItemId": 270101002, "kind": "item", "name": "Shared Barracks"}]
        after = [
            *before,
            {
                "sequence": 2,
                "apItemId": 270101013,
                "kind": "item",
                "name": "Shared Tanks",
                "sourceLocationId": 270010101,
            },
        ]
        res = asp.verify_cross_slot_item_transfer(
            before,
            after,
            sender_slot="Player1",
            receiver_slot="Player2",
            expected_location_id=270010101,
            expected_item_name="Shared Tanks",
        )
        self.assertEqual(res["newItemCount"], 1)

        with self.assertRaises(AssertionError):
            asp.verify_cross_slot_item_transfer(
                before, before, sender_slot="Player1", receiver_slot="Player2",
            )

        with self.assertRaises(AssertionError):
            asp.verify_cross_slot_item_transfer(
                before,
                [*after, dict(after[1])],
                sender_slot="Player1",
                receiver_slot="Player2",
            )

        with self.assertRaises(AssertionError):
            asp.verify_cross_slot_item_transfer(
                before,
                after,
                sender_slot="Player1",
                receiver_slot="Player2",
                expected_item_name="Wrong Item",
            )


class ReconnectRecoveryAssertionTests(unittest.TestCase):
    def test_accepts_preserved_state_and_rejects_loss_or_duplication(self) -> None:
        pre_locs = {270010101, 270010102}
        post_locs = {270010101, 270010102, 270090001}
        pre_items = [
            {"sequence": 1, "apItemId": 270101002, "kind": "item"},
            {"sequence": 2, "apItemId": 270101013, "kind": "item"},
        ]
        post_items = [
            *pre_items,
            {"sequence": 3, "apItemId": 270100100, "kind": "medal"},
        ]
        res = asp.verify_reconnect_recovery(
            pre_locs, post_locs, pre_items, post_items, slot_name="Player1",
        )
        self.assertEqual(res["preservedChecks"], 2)
        self.assertEqual(res["newChecksAfterReconnect"], 1)
        self.assertEqual(res["preservedItems"], 2)
        self.assertEqual(res["newItemsAfterReconnect"], 1)
        self.assertEqual(res["duplicateItemKeys"], 0)

        # Lost check
        with self.assertRaises(AssertionError):
            asp.verify_reconnect_recovery(
                pre_locs, {270010101}, pre_items, pre_items, slot_name="Player1",
            )

        # Duplicate item after reconnect
        with self.assertRaises(AssertionError):
            asp.verify_reconnect_recovery(
                pre_locs,
                pre_locs,
                pre_items,
                [*pre_items, dict(pre_items[0])],
                slot_name="Player1",
            )

        # Prefix drift / reordered items
        with self.assertRaises(AssertionError):
            asp.verify_reconnect_recovery(
                pre_locs,
                pre_locs,
                pre_items,
                [pre_items[1], pre_items[0]],
                slot_name="Player1",
            )


if __name__ == "__main__":
    unittest.main()
