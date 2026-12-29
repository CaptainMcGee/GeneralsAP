"""Static contract tests for distinct AP item / filler crate / trap feedback cues."""
from __future__ import annotations

from pathlib import Path
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
INGAME_H = REPO_ROOT / "GeneralsMD/Code/GameEngine/Include/GameClient/InGameUI.h"
INGAME_CPP = REPO_ROOT / "GeneralsMD/Code/GameEngine/Source/GameClient/InGameUI.cpp"
STATE_H = REPO_ROOT / "GeneralsMD/Code/GameEngine/Include/GameLogic/ArchipelagoState.h"
STATE_CPP = REPO_ROOT / "GeneralsMD/Code/GameEngine/Source/GameLogic/ArchipelagoState.cpp"


class APFeedbackCuesTests(unittest.TestCase):
    def test_dedicated_toast_stack_avoids_hud_message_log(self) -> None:
        h_text = INGAME_H.read_text(encoding="utf-8")
        cpp_text = INGAME_CPP.read_text(encoding="utf-8")
        for tok in (
            "AP_TOAST_ITEM",
            "AP_TOAST_MEDAL",
            "AP_TOAST_FILLER_CASH",
            "AP_TOAST_FILLER_XP",
            "AP_TOAST_TRAP_PROD",
            "AP_TOAST_TRAP_RADAR",
            "AP_TOAST_BOSS_UNLOCK",
            "AP_TOAST_BOSS_SEAL_BROKEN",
            "AP_TOAST_BOSS_REBUILD",
            "AP_TOAST_BOSS_SEAL_RESTORED",
            "MAX_AP_TOASTS = 3",
            "void showAPToast(",
        ):
            self.assertIn(tok, h_text)
        self.assertIn("drawAPToasts();", cpp_text)
        self.assertNotIn("drawBossSealStrip", cpp_text)
        self.assertIn("clearAPToasts();", cpp_text)
        # Ensure allocated DisplayStrings are freed on clear/evict/expiry
        self.assertGreaterEqual(cpp_text.count("freeDisplayString(it->tagString)"), 1)
        self.assertGreaterEqual(cpp_text.count("freeDisplayString(entry.tagString)"), 1)

    def test_categorized_unlock_filler_trap_radar_and_eva_hooks(self) -> None:
        state_h = STATE_H.read_text(encoding="utf-8")
        state_cpp = STATE_CPP.read_text(encoding="utf-8")
        self.assertIn("notifyFillerCrate(", state_h)
        self.assertIn("notifyTrapActivated(", state_h)
        self.assertIn("pingLocalBaseRadar(", state_h)
        self.assertIn("playAPEvacue(", state_h)
        # Incoming notifications must NOT spam the 6-line HUD log via messageNoFormat
        unlock_idx = state_cpp.index("void ArchipelagoState::notifyUnlock(")
        unlock_block = state_cpp[unlock_idx:unlock_idx + 2200]
        self.assertNotIn("messageNoFormat", unlock_block)
        self.assertIn("AP_TOAST_MEDAL", unlock_block)
        self.assertIn("AP_TOAST_ITEM", unlock_block)
        self.assertIn("AP_TOAST_FILLER_CASH", unlock_block)
        self.assertIn("AP_TOAST_FILLER_XP", unlock_block)
        self.assertIn("AP_TOAST_TRAP_PROD", unlock_block)
        self.assertIn("AP_TOAST_TRAP_RADAR", unlock_block)
        self.assertIn("RADAR_EVENT_UPGRADE", unlock_block)
        self.assertIn("RADAR_EVENT_INFORMATION", unlock_block)
        self.assertIn("RADAR_EVENT_INFILTRATION", unlock_block)
        self.assertIn("EVA_UpgradeComplete", unlock_block)
        self.assertIn("EVA_GeneralLevelUp", unlock_block)
        self.assertIn("EVA_BeaconDetected", unlock_block)
        self.assertIn("EVA_BuildingSabotaged", unlock_block)
        # Optional EVA preference toggle
        self.assertIn('"ArchipelagoEvaCues"', state_cpp)
        # Filler & trap receipts skipped from immediate generic unlock announcement
        self.assertIn('if (kind == "filler" || kind == "trap") continue;', state_cpp)


if __name__ == "__main__":
    unittest.main()
