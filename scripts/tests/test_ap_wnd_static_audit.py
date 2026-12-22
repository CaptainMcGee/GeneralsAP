"""Unit tests for the headless static .wnd structural UI auditor."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import ap_wnd_static_audit as auditor  # noqa: E402


class TestApWndStaticAudit(unittest.TestCase):
    def test_real_five_custom_wnds_pass_static_audit(self) -> None:
        result = auditor.run_wnd_static_audit()
        self.assertEqual(result["screenCount"], 5)
        self.assertTrue(
            result["passedStatic"],
            f"Unexpected WND hard failures: {[s['hardFailures'] for s in result['screens'] if s['hardFailures']]}",
        )
        self.assertGreater(result["phase2VisualCheckCount"], 0)

    def test_catches_zero_oob_overlap_missing_key_duplicate_and_overflow(self) -> None:
        wnd_text = """FILE_VERSION = 2;
WINDOW
  WINDOWTYPE = USER;
  NAME = "Demo.wnd:Root";
  SCREENRECT = UPPERLEFT: 0 0,
               BOTTOMRIGHT: 800 600,
               CREATIONRESOLUTION: 800 600;
  CHILD
  WINDOW
    WINDOWTYPE = PUSHBUTTON;
    NAME = "Demo.wnd:ZeroBtn";
    STATUS = ENABLED;
    SCREENRECT = UPPERLEFT: 10 10,
                 BOTTOMRIGHT: 10 40,
                 CREATIONRESOLUTION: 800 600;
  END
  CHILD
  WINDOW
    WINDOWTYPE = PUSHBUTTON;
    NAME = "Demo.wnd:OobBtn";
    STATUS = ENABLED;
    SCREENRECT = UPPERLEFT: 780 10,
                 BOTTOMRIGHT: 850 40,
                 CREATIONRESOLUTION: 800 600;
    TEXT = "GUI:MissingKeyDoesNotExist";
  END
  CHILD
  WINDOW
    WINDOWTYPE = PUSHBUTTON;
    NAME = "Demo.wnd:DupBtn";
    STATUS = ENABLED;
    SCREENRECT = UPPERLEFT: 20 80,
                 BOTTOMRIGHT: 100 110,
                 CREATIONRESOLUTION: 800 600;
    FONT = NAME: "Arial", SIZE: 14, BOLD: 1;
    TEXT = "GUI:VeryLongOverflowText";
  END
  CHILD
  WINDOW
    WINDOWTYPE = PUSHBUTTON;
    NAME = "Demo.wnd:DupBtn";
    STATUS = ENABLED;
    SCREENRECT = UPPERLEFT: 60 90,
                 BOTTOMRIGHT: 150 120,
                 CREATIONRESOLUTION: 800 600;
  END
  ENDALLCHILDREN
END
"""
        entry = auditor.audit_single_wnd_text(
            wnd_name="Demo.wnd",
            text=wnd_text,
            required_controls={"Demo.wnd:MissingRequired"},
            ap_strings={"GUI:VeryLongOverflowText": "This Button Label Will Definitely Overflow"},
            csf_strings={},
        )
        self.assertFalse(entry["passedStatic"])
        kinds = {f["kind"] for f in entry["hardFailures"]}
        self.assertIn("zero_or_negative_rect", kinds)
        self.assertIn("out_of_bounds_rect", kinds)
        self.assertIn("missing_string_key", kinds)
        self.assertIn("duplicate_control_id", kinds)
        self.assertIn("missing_required_control", kinds)
        self.assertIn("overlapping_interactive_widgets", kinds)
        warn_kinds = {w["kind"] for w in entry["warnings"]}
        self.assertIn("text_width_overflow_risk", warn_kinds)


if __name__ == "__main__":
    unittest.main()
