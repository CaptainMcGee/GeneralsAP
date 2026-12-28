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
        # Button is placed 2nd from top (taking OPTIONS's slot) and shifts OPTIONS/RESTART/EXIT/RETURN down.
        ensure = _func_body(self.quit, "static void ensureAPLogicMapButton(")
        self.assertIn("optX, optY, optW, optH", ensure)
        self.assertIn("buttonOptionsWin->winSetPosition( optX, optY + step );", ensure)
        self.assertIn("buttonRestartWin->winSetPosition( rstX, rstY + step );", ensure)
        self.assertIn("buttonExitWin->winSetPosition( exitX, exitY + step );", ensure)
        self.assertIn("buttonReturnWin->winSetPosition( retX, retY + step );", ensure)
        self.assertIn("parent->winSetPosition( parX, (parY > step + 8) ? (parY - step) : 8 );", ensure)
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
        # Verify QuitFull cascades SAVE/LOAD -> AP LOGIC MAP -> OPTIONS -> RESTART -> EXIT -> RETURN.
        qf = ini[ini.index("WindowTransition QuitFull\n") : ini.index("WindowTransition QuitFullBack")]
        order = [
            "ButtonSaveLoad",
            "ButtonAPLogicMap",
            "ButtonOptions",
            "ButtonRestart",
            "ButtonExit",
            "ButtonReturn",
        ]
        positions = [qf.index(f"QuitMenu.wnd:{name}") for name in order]
        self.assertEqual(positions, sorted(positions))

    def test_retail_transition_injection_and_destroy_cleanup(self) -> None:
        cpp = _read(TRANSITIONS_CPP)
        self.assertIn('"QuitFull"', cpp)
        self.assertIn('"QuitFullBack"', cpp)
        self.assertIn('ensureWindowAfter("QuitMenu.wnd:ButtonSaveLoad"', cpp)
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
        tok = _func_body(self.view, "static Int drawToken(")
        self.assertIn("drawFaceHatch", tok)
        # White enamel rim must be drawn AFTER fillTierShape(halo) so the black halo never clips/breaks the rim.
        self.assertLess(tok.index("fillTierShape(cx, cy, rr + halo"), tok.index("outlineTierShape(cx, cy, static_cast<Real>(rr + halo)"))
        tech = _func_body(self.view, "static void drawTechBuildingMarker(")
        self.assertLess(tech.index("fillTierShape(cx, cy, tbHalo"), tech.index("outlineTierShape(cx, cy, static_cast<Real>(tbHalo)"))
        self.assertIn('"Defenders"', self.view)
        for label in ("In Logic", "Hard Logic", "Locked", "Done", "Easy", "Med", "Hard", "Base"):
            self.assertIn(f'"{label}"', self.view)

    def test_boss_and_tech_building_markers_untouched(self) -> None:
        self.assertIn("drawTechBuildingMarker(", self.view)
        self.assertIn("drawHQMarker(", self.view)

    def test_inspector_formation_header_is_per_camp_aware(self) -> None:
        self.assertIn("CHECK%s CLEARED", self.view)
        self.assertIn("activeUnits.size()", self.view)

    def test_map_strip_omits_boss_tab_and_keeps_campaign_boss_gate(self) -> None:
        self.assertIn("constexpr Int kMapBarCount = 7;", self.view)
        self.assertIn("China Boss Gate", self.view)
        self.assertIn("FINAL GOAL & COMBAT READINESS", self.view)
        self.assertIn("drawBossGateHex(", self.view)

    def test_display_string_clipping_and_map_rect_strip_clamp(self) -> None:
        clip_body = _func_body(self.view, "static void setClip(")
        clear_body = _func_body(self.view, "static void clearClip(")
        self.assertIn("g_view.scratchString->setClipRegion(&clip)", clip_body)
        self.assertIn("g_view.scratchString->setClipRegion(&full)", clear_body)
        map_tab = _func_body(self.view, "static void drawMapIntelTab(")
        self.assertIn("const Int clampB = (std::min)(vp.y + vp.h, mapR.y + mapR.h);", map_tab)
        self.assertIn("overlapsNeighborCamp", map_tab)
        dossier = _func_body(self.view, "static void drawUniversalInspectorDossier(")
        self.assertIn("rowInsideClip", dossier)
        self.assertIn("hintReserve", dossier)
        items_tab = _func_body(self.view, "static void drawItemsTab(")
        self.assertIn("ty >= scrollBox.y && ty + tileH <= scrollBox.y + scrollBox.h", items_tab)
        self.assertIn("cExtraTotal", items_tab)

    def test_inspector_no_redundant_as_button_and_compact_hover_bar(self) -> None:
        card = _func_body(self.view, "static void drawInteractiveReadinessCard(")
        self.assertNotIn('"AS: "', card)
        self.assertNotIn("HIT_TOGGLE_GENERAL_PICKER", card)
        dossier = _func_body(self.view, "static void drawUniversalInspectorDossier(")
        self.assertIn("GameMakeColor(4, 8, 16, 100)", dossier)
        self.assertIn("sc(34, 24)", dossier)
        self.assertNotIn("x%d = %d check", self.view)


if __name__ == "__main__":
    unittest.main()
