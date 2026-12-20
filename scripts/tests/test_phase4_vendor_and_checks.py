"""Headless unit tests for Phase 4 fixes (HIGH-10, HIGH-14, HIGH-15, HIGH-19, MED-07, MED-08)."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import archipelago_vendor_capture as vendor_capture
import archipelago_vendor_helpers as vendor_helpers


class Phase4HardeningTests(unittest.TestCase):
    def test_high10_refresh_overlay_is_atomic_on_copy_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            upstream = root / "upstream"
            overlay = root / "overlay"
            worktree = root / "worktree"
            upstream.mkdir()
            overlay.mkdir()
            worktree.mkdir()

            (overlay / "README.md").write_text("keep readme\n", encoding="utf-8")
            (overlay / "existing.txt").write_text("precious overlay data\n", encoding="utf-8")
            (worktree / "a.txt").write_text("new a\n", encoding="utf-8")
            (worktree / "b.txt").write_text("new b\n", encoding="utf-8")

            real_copy2 = vendor_capture.shutil.copy2

            def failing_copy2(src, dst, *args, **kwargs):
                if Path(src).name == "b.txt":
                    raise OSError("simulated mid-copy failure")
                return real_copy2(src, dst, *args, **kwargs)

            with (
                patch.object(vendor_capture, "VENDOR_UPSTREAM", upstream),
                patch.object(vendor_capture, "VENDOR_OVERLAY", overlay),
                patch.object(vendor_capture.shutil, "copy2", side_effect=failing_copy2),
            ):
                with self.assertRaises(OSError):
                    vendor_capture.refresh_overlay(worktree)

            # Existing overlay files must survive untouched when staging fails.
            self.assertEqual((overlay / "existing.txt").read_text(encoding="utf-8"), "precious overlay data\n")
            self.assertEqual((overlay / "README.md").read_text(encoding="utf-8"), "keep readme\n")

    def test_high10_build_patch_preserves_lf_and_trailing_newline(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            upstream = root / "upstream"
            worktree = root / "worktree"
            patches = root / "patches"
            upstream.mkdir()
            worktree.mkdir()
            patches.mkdir()

            (upstream / "sample.py").write_bytes(b"line1\nline2\n")
            (upstream / "__pycache__").mkdir()
            (upstream / "__pycache__" / "sample.cpython-312.pyc").write_bytes(b"\x00\x01")
            (worktree / "sample.py").write_bytes(b"line1\nline2_changed\n")

            patch_path = patches / "0001-generalsap.patch"
            with (
                patch.object(vendor_capture, "VENDOR_UPSTREAM", upstream),
                patch.object(vendor_capture, "VENDOR_PATCHES", patches),
            ):
                written = vendor_capture.build_patch_from_worktree(worktree, patch_path)

            self.assertTrue(written)
            raw_bytes = patch_path.read_bytes()
            self.assertNotIn(b"\r\n", raw_bytes)
            self.assertTrue(raw_bytes.endswith(b"\n"))

    def test_med08_materialize_excludes_pycache(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            upstream = root / "upstream"
            overlay = root / "overlay"
            patches = root / "patches"
            output = root / "out"
            (upstream / "__pycache__").mkdir(parents=True)
            (upstream / "__pycache__" / "foo.pyc").write_bytes(b"abc")
            (upstream / "real.py").write_text("x = 1\n", encoding="utf-8")
            (overlay / "__pycache__").mkdir(parents=True)
            (overlay / "__pycache__" / "bar.pyc").write_bytes(b"def")
            (overlay / "custom.py").write_text("y = 2\n", encoding="utf-8")
            patches.mkdir()

            with (
                patch.object(vendor_helpers, "VENDOR_UPSTREAM", upstream),
                patch.object(vendor_helpers, "VENDOR_OVERLAY", overlay),
                patch.object(vendor_helpers, "VENDOR_PATCHES", patches),
                patch.object(vendor_helpers, "VENDOR_METADATA", root / "vendor.json"),
            ):
                vendor_helpers.materialize_vendor_worktree(output, clean=True)

            self.assertTrue((output / "real.py").is_file())
            self.assertTrue((output / "custom.py").is_file())
            self.assertFalse((output / "__pycache__").exists())

    def test_high14_upstream_sync_workflow_stages_all_outputs_and_uses_env(self) -> None:
        wf = (REPO_ROOT / ".github" / "workflows" / "sync-superhackers-upstream.yml").read_text(encoding="utf-8")
        for expected in (
            "Data/Archipelago/ingame_names.json",
            "Data/Archipelago/template_ingame_names.json",
            "Data/Archipelago/generated_challenge_unit_protection_report.txt",
            "Data/Archipelago/generated_unit_matchup_graph.json",
            "Data/Archipelago/generated_unit_matchup_graph.csv",
            "Data/Archipelago/generated_unit_matchup_graph_readable.txt",
            "Data/INI/Archipelago.ini",
            "Data/INI/ArchipelagoChallengeUnitProtection.ini",
        ):
            self.assertIn(f"git add {expected}", wf)
        # Ensure zero inline ${{ ... }} expressions inside run: blocks.
        in_run = False
        run_indent = 0
        for line in wf.splitlines():
            stripped = line.lstrip()
            indent = len(line) - len(stripped)
            if stripped.startswith("run:"):
                in_run = True
                run_indent = indent
                self.assertNotIn("${{", stripped)
                continue
            if in_run:
                if stripped and indent <= run_indent:
                    in_run = False
                else:
                    self.assertNotIn("${{", line)

    def test_high15_med07_cmake_and_run_checks_flag(self) -> None:
        cmake = (REPO_ROOT / "GeneralsMD" / "Code" / "Main" / "CMakeLists.txt").read_text(encoding="utf-8")
        self.assertIn("option(ARCHIPELAGO_REGENERATE_DATA", cmake)
        self.assertNotRegex(cmake, r"PROPERTY STRINGS[^\n]*\bchaos\b")
        self.assertIn("${CMAKE_BINARY_DIR}/Data/Archipelago/generated_challenge_unit_protection_report.txt", cmake)

        proc = subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts" / "archipelago_run_checks.py"), "--help"],
            cwd=str(REPO_ROOT),
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn("--check", proc.stdout)

    def test_high19_bridge_fixtures_labeled_and_v2_example_present(self) -> None:
        fixtures_dir = REPO_ROOT / "Data" / "Archipelago" / "bridge_fixtures"
        for name in (
            "minimal_progression.json",
            "mixed_progression.json",
            "almost_exhausted_pool.json",
            "post_exhaustion_pool.json",
        ):
            payload = json.loads((fixtures_dir / name).read_text(encoding="utf-8"))
            self.assertEqual(payload.get("schemaStatus"), "legacy-v1-demo-fixture")
        v2 = json.loads((fixtures_dir / "canonical_v2_inbound_example.json").read_text(encoding="utf-8"))
        self.assertEqual(v2["slotDataVersion"], 2)
        self.assertEqual(v2["lastAppliedReceivedItemSequence"], 1)
        self.assertEqual(v2["completedChecks"], ["mission.tank.victory"])


if __name__ == "__main__":
    unittest.main()
