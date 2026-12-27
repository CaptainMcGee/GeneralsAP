"""Static regression guards for the AP Logic Map marker polish + ESC pause-menu entry point.

These are source-level (headless) checks: the engine cannot be unit-run here, so we pin the contracts
that were verified visually / by the Phase 2 capture so they cannot silently regress.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ENGINE = REPO / "GeneralsMD" / "Code" / "GameEngine"
VIEW = ENGINE / "Source/GameClient/GUI/GUICallbacks/Menus/APLogicMapView.cpp"
QUIT = ENGINE / "Source/GameClient/GUI/GUICallbacks/Menus/QuitMenu.cpp"
HDR = ENGINE / "Include/GameClient/APLogicMapView.h"
TRANSITIONS = REPO / "Data/INI/WindowTransitions.ini"
TRANSITIONS_CPP = REPO / "Core/GameEngine/Source/GameClient/GUI/GameWindowTransitions.cpp"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8", errors="replace")


def _func_body(src: str, signature: str) -> str:
    start = src.index(signature)
    brace = src.index("{", start)
    depth = 0
    for i in range(brace, len(src)):
        if src[i] == "{":
            depth += 1
        elif src[i] == "}":
            depth -= 1
            if depth == 0:
                return src[brace : i + 1]
    raise AssertionError(f"unterminated {signature}")


class PauseMenuApLogicMapButton(unittest.TestCase):
    def setUp(self) -> None:
        self.quit = _read(QUIT)
        self.view = _read(VIEW)

    def test_button_created_for_full_single_player_menu_only(self) -> None:
        self.assertIn('"QuitMenu.wnd:ButtonAPLogicMap"', self.quit)
        self.assertIn('L"AP LOGIC MAP"', self.quit)
        full = _func_body(self.quit, "static void initGadgetsFullQuit()")
        self.assertIn("ensureAPLogicMapButton", full)
        nosave = _func_body(self.quit, "static void initGadgetsNoSaveQuit()")
        self.assertIn("buttonAPLogicMap = NAMEKEY_INVALID", nosave)
        self.assertNotIn("ensureAPLogicMapButton", nosave)

    def test_click_handler_is_single_player_only(self) -> None:
        m = re.search(r"controlID == buttonAPLogicMap \)\s*\{(.*?)\}", self.quit, re.S)
        self.assertIsNotNone(m, "AP Logic Map click handler missing")
        self.assertIn("!TheGameLogic->isInMultiplayerGame()", m.group(1))
        self.assertIn("OpenAPLogicMapOverlayFromPauseMenu()", m.group(1))

    def test_pause_menu_closes_overlay_it_owns(self) -> None:
        hide = _func_body(self.quit, "void HideQuitMenu()")
        self.assertIn("CloseAPLogicMapOverlay()", hide)
        toggle = _func_body(self.quit, "void ToggleQuitMenu()")
        # ESC with overlay up closes the overlay first (back to pause menu) instead of unpausing.
        self.assertLess(toggle.index("IsAPLogicMapOverlayVisible()"), toggle.index("setGamePaused(FALSE)"))

    def test_overlay_from_pause_menu_never_owns_the_pause(self) -> None:
        body = _func_body(self.view, "void OpenAPLogicMapOverlayFromPauseMenu()")
        self.assertIn("isInMultiplayerGame()", body)
        self.assertIn("g_view.overlayPausedGame = FALSE", body)
        close = _func_body(self.view, "void CloseAPLogicMapOverlay()")
        self.assertIn("if (g_view.overlayPausedGame", close)  # only unpause what the overlay itself paused
        self.assertIn("void OpenAPLogicMapOverlayFromPauseMenu();", _read(HDR))

    def test_f9_still_autopauses_and_resume_label_preserved(self) -> None:
        toggle = _func_body(self.view, "void ToggleAPLogicMapOverlay()")
        self.assertIn("setGamePaused(TRUE)", toggle)
        self.assertIn("g_view.overlayPausedGame = TRUE", toggle)
        self.assertIn('"RESUME"', self.view)
        self.assertIn('"PAUSE MENU"', self.view)

    def test_transition_groups_include_button(self) -> None:
        ini = _read(TRANSITIONS)
        self.assertEqual(ini.count("WinName = QuitMenu.wnd:ButtonAPLogicMap"), 2)

    def test_retail_transition_injection_and_destroy_cleanup(self) -> None:
        cpp = _read(TRANSITIONS_CPP)
        self.assertIn('"QuitFull"', cpp)
        self.assertIn('"QuitFullBack"', cpp)
        self.assertIn('ensureWindowAfter("QuitMenu.wnd:ButtonExit"', cpp)
        self.assertIn('"QuitMenu.wnd:ButtonAPLogicMap"', cpp)
        destroy = _func_body(self.quit, "void destroyQuitMenu()")
        self.assertIn("buttonAPLogicMapWin = nullptr", destroy)


class CampMarkerGrammar(unittest.TestCase):
    def setUp(self) -> None:
        self.view = _read(VIEW)

    def test_per_camp_no_longer_collapses_to_one_pip(self) -> None:
        self.assertNotIn('showN = (cd.checkMode == "per_camp") ? 1', self.view)
        self.assertNotIn("getCampFormationSlot(ui, showN", self.view)

    def test_per_camp_strip_is_visual_and_uses_real_defender_count(self) -> None:
        self.assertIn("drawCountStrip(stripCx, stripTop, defN, tot, conf", self.view)
        self.assertIn("activeUnits.size()", self.view)
        self.assertNotIn('"x%d = %d check%s"', self.view)  # no text chip

    def test_strip_is_multi_row_grid_with_fused_per_camp_branch(self) -> None:
        body = _func_body(self.view, "static Int drawCountStrip")
        self.assertIn("countStripGrid(defenders, cells, cols, rows)", body)
        self.assertIn("if (perCamp)", body)
        self.assertIn("outRows", _func_body(self.view, "static void countStripGrid"))
        self.assertNotIn("drawText", body)

    def test_hard_logic_has_pattern_cue_and_legend_matches(self) -> None:
        self.assertIn("drawFaceHatch", _func_body(self.view, "static Int drawToken("))
        self.assertIn('"Defenders"', self.view)
        for label in ("In Logic", "Hard Logic", "Locked", "Done", "Easy", "Med", "Hard", "Base"):
            self.assertIn(f'"{label}"', self.view)

    def test_boss_and_tech_building_markers_untouched(self) -> None:
        self.assertIn("drawTechBuildingMarker(", self.view)
        self.assertIn("drawHQMarker(", self.view)

    def test_inspector_formation_header_is_per_camp_aware(self) -> None:
        self.assertIn("CHECK%s CLEARED", self.view)
        self.assertIn("activeUnits.size()", self.view)


if __name__ == "__main__":
    unittest.main()
