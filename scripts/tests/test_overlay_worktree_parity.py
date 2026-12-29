"""Build-time / test-time parity guard between AP overlay and AP worktree."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import sync_ap_overlay_to_worktree as parity  # noqa: E402


class OverlayWorktreeParityHelperTests(unittest.TestCase):
    def test_detects_missing_extra_mismatch_and_ignores_pycache(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ap_parity_") as tmp:
            root = Path(tmp)
            ov = root / "overlay"
            wt = root / "worktree"
            (ov / "data").mkdir(parents=True)
            (wt / "data").mkdir(parents=True)
            (ov / "__pycache__").mkdir(parents=True)
            (wt / "__pycache__").mkdir(parents=True)

            # Matching file
            (ov / "same.py").write_text("VALUE = 1\n", encoding="utf-8")
            (wt / "same.py").write_text("VALUE = 1\n", encoding="utf-8")
            # Mismatched file
            (ov / "data" / "foundry-content.json").write_text('{"v": 2}\n', encoding="utf-8")
            (wt / "data" / "foundry-content.json").write_text('{"v": 1}\n', encoding="utf-8")
            # Missing in worktree
            (ov / "missing.py").write_text("NEW = True\n", encoding="utf-8")
            # Extra in worktree
            (wt / "stale.py").write_text("OLD = True\n", encoding="utf-8")
            # Ignored __pycache__ and non-.py/.json
            (ov / "__pycache__" / "same.py").write_text("IGNORED = 1\n", encoding="utf-8")
            (wt / "__pycache__" / "other.py").write_text("IGNORED = 2\n", encoding="utf-8")
            (ov / "notes.md").write_text("ignore\n", encoding="utf-8")

            report = parity.compute_parity_report(ov, wt)
            self.assertFalse(report.is_clean)
            self.assertEqual(report.checked_count, 3)
            self.assertEqual(report.missing_in_worktree, ["missing.py"])
            self.assertEqual(report.extra_in_worktree, ["stale.py"])
            self.assertEqual(len(report.mismatched), 1)
            self.assertEqual(report.mismatched[0][0], "data/foundry-content.json")

            msg = parity.format_parity_report(report)
            self.assertIn("missing.py", msg)
            self.assertIn("stale.py", msg)
            self.assertIn("data/foundry-content.json", msg)
            self.assertIn("python scripts/sync_ap_overlay_to_worktree.py --apply", msg)

            # Apply without prune copies missing + mismatched, leaves extra reported
            copied, removed = parity.sync_overlay_to_worktree(ov, wt, prune_extra=False)
            self.assertEqual(copied, ["data/foundry-content.json", "missing.py"])
            self.assertEqual(removed, [])
            after = parity.compute_parity_report(ov, wt)
            self.assertEqual(after.missing_in_worktree, [])
            self.assertEqual(after.mismatched, [])
            self.assertEqual(after.extra_in_worktree, ["stale.py"])

            # Apply with prune removes extra and reaches full parity
            copied2, removed2 = parity.sync_overlay_to_worktree(ov, wt, prune_extra=True)
            self.assertEqual(copied2, [])
            self.assertEqual(removed2, ["stale.py"])
            final = parity.compute_parity_report(ov, wt)
            self.assertTrue(final.is_clean)


class LiveOverlayWorktreeParityTests(unittest.TestCase):
    def test_overlay_matches_archipelago_worktree(self) -> None:
        if not parity.DEFAULT_WORKTREE_ROOT.is_dir():
            self.skipTest(
                f"AP worktree not present on this checkout: {parity.DEFAULT_WORKTREE_ROOT}"
            )
        report = parity.compute_parity_report(
            parity.DEFAULT_OVERLAY_DIR,
            parity.DEFAULT_WORKTREE_DIR,
        )
        self.assertTrue(report.is_clean, msg=parity.format_parity_report(report))


if __name__ == "__main__":
    unittest.main()
