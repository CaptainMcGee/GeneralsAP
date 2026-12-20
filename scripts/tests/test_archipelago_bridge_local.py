"""Headless unit tests for scripts/archipelago_bridge_local.py (CRIT-05, CRIT-06, HIGH-08, HIGH-09, MED-10)."""

from __future__ import annotations

import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import archipelago_bridge_local as bridge


class LocalBridgeHardeningTests(unittest.TestCase):
    def test_stale_session_nonce_rejected_in_merge(self) -> None:
        session = bridge.default_session()
        session["sessionNonce"] = "nonce-fresh"
        stale_outbound = {
            "sessionNonce": "nonce-old",
            "seedId": session["seedId"],
            "slotName": session["slotName"],
            "completedChecks": ["cluster.tank.c01.u01"],
            "unlockedGroupIds": ["Shared_Tanks"],
            "lastAppliedReceivedItemSequence": 5,
        }
        merged, changes = bridge.merge_outbound_into_session(session, stale_outbound)
        self.assertEqual(changes, {})
        self.assertEqual(merged["completedChecks"], [])
        self.assertEqual(merged["lastAppliedReceivedItemSequence"], -1)

        empty_nonce_outbound = dict(stale_outbound, sessionNonce="")
        merged_empty, changes_empty = bridge.merge_outbound_into_session(session, empty_nonce_outbound)
        self.assertEqual(changes_empty, {})
        self.assertEqual(merged_empty["completedChecks"], [])

        matching_outbound = dict(stale_outbound, sessionNonce="nonce-fresh")
        merged_ok, changes_ok = bridge.merge_outbound_into_session(session, matching_outbound)
        self.assertIn("completedChecks", changes_ok)
        self.assertEqual(merged_ok["completedChecks"], ["cluster.tank.c01.u01"])
        self.assertEqual(merged_ok["lastAppliedReceivedItemSequence"], 5)

    def test_mismatched_seed_or_slot_rejected_in_merge(self) -> None:
        session = bridge.default_session()
        session["sessionNonce"] = "nonce-1"
        session["seedId"] = "seed-a"
        session["slotName"] = "slot-a"
        bad_seed = {
            "sessionNonce": "nonce-1",
            "seedId": "seed-b",
            "slotName": "slot-a",
            "completedChecks": ["cluster.tank.c01.u01"],
        }
        merged, changes = bridge.merge_outbound_into_session(session, bad_seed)
        self.assertEqual(changes, {})
        self.assertEqual(merged["completedChecks"], [])

    def test_preserve_session_keeps_options_when_cli_defaults_are_none(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            session_path = root / "LocalBridgeSession.json"
            inbound_path = root / "Bridge-Inbound.json"
            outbound_path = root / "Bridge-Outbound.json"
            events_path = root / "Bridge-Events.jsonl"

            bridge.run_cycle(
                root,
                session_path,
                inbound_path,
                outbound_path,
                events_path,
                reset_session=True,
                starting_cash_bonus=4000,
                production_multiplier=2.5,
                disable_zoom_limit=True,
                emit_slot_data=False,
            )
            resumed = bridge.run_cycle(
                root,
                session_path,
                inbound_path,
                outbound_path,
                events_path,
                preserve_session=True,
                emit_slot_data=False,
            )
            opts = resumed["session"]["sessionOptions"]
            self.assertEqual(opts["startingCashBonus"], 4000)
            self.assertAlmostEqual(opts["productionMultiplier"], 2.5)
            self.assertTrue(opts["disableZoomLimit"])

    def test_preserve_session_refuses_silent_reseed_when_progress_exists(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            session_path = root / "LocalBridgeSession.json"
            events_path = root / "Bridge-Events.jsonl"
            existing = bridge.default_session()
            existing["seedId"] = "seed-original"
            existing["slotName"] = "PlayerOne"
            existing["completedChecks"] = ["cluster.tank.c01.u01"]
            bridge.atomic_write_json(session_path, existing)

            with self.assertRaises(ValueError):
                bridge.initialize_session(
                    session_path,
                    events_path,
                    fixture_session={"seedId": "seed-different", "slotName": "PlayerOne"},
                    preserve_session=True,
                )

    def test_partial_outbound_json_and_permission_error_do_not_crash_cycle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            session_path = root / "LocalBridgeSession.json"
            inbound_path = root / "Bridge-Inbound.json"
            outbound_path = root / "Bridge-Outbound.json"
            events_path = root / "Bridge-Events.jsonl"

            outbound_path.write_text('{"sessionNonce": "truncated', encoding="utf-8")
            status = bridge.run_cycle(
                root,
                session_path,
                inbound_path,
                outbound_path,
                events_path,
                reset_session=False,
                emit_slot_data=False,
            )
            self.assertFalse(status["merged"])
            events = [json.loads(line) for line in events_path.read_text(encoding="utf-8").splitlines() if line.strip()]
            self.assertTrue(any(e["event"] == "outbound_read_skipped" for e in events))
            written = [e for e in events if e["event"] == "inbound_written"]
            self.assertTrue(written)
            self.assertTrue(str(written[0]["payload"]["hash"]).startswith("sha256:"))

            with patch.object(bridge, "load_json", side_effect=PermissionError("locked")):
                data, err = bridge.load_json_tolerant(outbound_path, retries=2, delay_seconds=0.001)
                self.assertIsNone(data)
                self.assertIn("PermissionError", err or "")

    def test_input_coercion_guards_reject_bool_nan_and_bad_sequence(self) -> None:
        self.assertEqual(bridge.normalize_int_list([True, False, 3, "4", "bad"]), [3, 4])
        opts = bridge.canonicalize_session_options(
            {"startingCashBonus": True, "productionMultiplier": float("nan"), "disableZoomLimit": False}
        )
        self.assertEqual(opts["startingCashBonus"], 0)
        self.assertEqual(opts["productionMultiplier"], 1.0)
        opts_inf = bridge.canonicalize_session_options({"productionMultiplier": math.inf})
        self.assertEqual(opts_inf["productionMultiplier"], 1.0)

        session = bridge.default_session()
        session["sessionNonce"] = "n1"
        merged, changes = bridge.merge_outbound_into_session(
            session,
            {"sessionNonce": "n1", "lastAppliedReceivedItemSequence": "not-an-int"},
        )
        self.assertEqual(changes, {})
        self.assertEqual(merged["lastAppliedReceivedItemSequence"], -1)


if __name__ == "__main__":
    unittest.main()
