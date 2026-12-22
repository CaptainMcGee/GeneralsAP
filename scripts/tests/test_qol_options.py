#!/usr/bin/env python3
"""Black-box acceptance tests for Milestone 3 native GenTool-equivalent QoL options.

Strictly headless / zero focus steal:
- Verifies C++ option parsing, precedence, windowing, zoom math, audio, FPS/1%-low,
  and cursor defaults across Core/, GeneralsMD/, and Generals/.
- Executes package_generalsap_alpha.ps1 (-EnableQoLLaunchFlags and default) in an
  isolated temp directory to verify native launch flags with zero d3d8.dll dependency.
- Runs a bounded headless CLI smoke test against staged generalszh.exe when present,
  verifying clean exit with observedTopLevelWindows == 0 and non-clobbered Options.ini.
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import ap_headless_fixture as runner  # noqa: E402


def _read_repo_text(rel_path: str) -> str:
    path = REPO_ROOT / rel_path
    if not path.is_file():
        raise AssertionError(f"Expected file missing: {path}")
    return path.read_text(encoding="utf-8", errors="replace")


def _extract_function_block(source: str, signature_pattern: str) -> str:
    match = re.search(signature_pattern, source, flags=re.MULTILINE)
    if not match:
        raise AssertionError(f"Could not locate function matching {signature_pattern!r}")
    brace_start = source.find("{", match.end())
    if brace_start < 0:
        raise AssertionError(f"Opening brace not found after {signature_pattern!r}")
    depth = 0
    for idx in range(brace_start, len(source)):
        ch = source[idx]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return source[match.start() : idx + 1]
    raise AssertionError(f"Unbalanced braces for {signature_pattern!r}")


def _extract_table_block(source: str, table_name: str) -> str:
    return _extract_function_block(source, rf"static\s+CommandLineParam\s+{re.escape(table_name)}\s*\[\s*\]\s*=")


def _clamp_max_camera_height(requested: float | str, min_height: float = 100.0) -> float:
    """Reference model matching OptionPreferences::getMaxCameraHeight and parseMaxCameraHeight."""
    if isinstance(requested, str):
        text = requested.strip()
        if not text:
            return 0.0
        try:
            value = float(text)
        except ValueError:
            return 0.0
    else:
        value = float(requested)

    if not math.isfinite(value) or value <= 0.0:
        return 0.0
    return max(min_height, min(value, 5000.0))


class QoLOptionsContractTests(unittest.TestCase):
    def test_global_data_parity_between_zerohour_and_generals(self) -> None:
        required_fields = (
            "Bool m_borderlessWindow;",
            "Bool m_borderlessWindowCliOverride;",
            "Bool m_disableZoomLimit;",
            "Bool m_disableZoomLimitCliOverride;",
            "Bool m_maxCameraHeightCliOverride;",
            "Int m_playAudioInBackgroundOverride;",
            "Bool m_winCursors;",
        )
        required_defaults = (
            "m_borderlessWindow = FALSE;",
            "m_borderlessWindowCliOverride = FALSE;",
            "m_disableZoomLimit = FALSE;",
            "m_disableZoomLimitCliOverride = FALSE;",
            "m_maxCameraHeightCliOverride = FALSE;",
            "m_playAudioInBackgroundOverride = -1;",
            "m_winCursors = TRUE;",
        )

        for variant in ("GeneralsMD", "Generals"):
            hdr = _read_repo_text(f"{variant}/Code/GameEngine/Include/Common/GlobalData.h")
            src = _read_repo_text(f"{variant}/Code/GameEngine/Source/Common/GlobalData.cpp")
            for field in required_fields:
                self.assertIn(field, hdr, f"{variant} GlobalData.h missing {field}")
            ctor = _extract_function_block(src, r"GlobalData::GlobalData\s*\(\s*\)")
            for default_stmt in required_defaults:
                self.assertIn(default_stmt, ctor, f"{variant} GlobalData::GlobalData() missing {default_stmt}")

            for fn_sig in (
                r"void\s+GlobalData::init\s*\(\s*\)",
                r"void\s+GlobalData::parseGameDataDefinition\s*\(",
                r"void\s+GlobalData::parseCustomDefinition\s*\(\s*\)",
            ):
                fn_body = _extract_function_block(src, fn_sig)
                self.assertIn("m_borderlessWindowCliOverride", fn_body, f"{variant} {fn_sig}")
                self.assertIn("getBorderlessWindowEnabled()", fn_body, f"{variant} {fn_sig}")
                self.assertIn("m_disableZoomLimitCliOverride", fn_body, f"{variant} {fn_sig}")
                self.assertIn("getZoomLimitDisabled()", fn_body, f"{variant} {fn_sig}")

            for fn_sig in (
                r"void\s+GlobalData::parseGameDataDefinition\s*\(",
                r"void\s+GlobalData::parseCustomDefinition\s*\(\s*\)",
            ):
                fn_body = _extract_function_block(src, fn_sig)
                self.assertIn("m_maxCameraHeightCliOverride", fn_body, f"{variant} {fn_sig}")
                self.assertIn("getMaxCameraHeight()", fn_body, f"{variant} {fn_sig}")

    def test_option_preferences_parsing_and_null_safety(self) -> None:
        hdr = _read_repo_text("Core/GameEngine/Include/Common/OptionPreferences.h")
        cpp = _read_repo_text("Core/GameEngine/Source/Common/OptionPreferences.cpp")

        for decl in (
            "Bool getBorderlessWindowEnabled() const;",
            "Bool getZoomLimitDisabled() const;",
            "Real getMaxCameraHeight() const;",
            "Bool getPlayAudioInBackground() const;",
            "Int getRenderFpsFontSize();",
        ):
            self.assertIn(decl, hdr)

        load_fn = _extract_function_block(cpp, r"Bool\s+OptionPreferences::loadFromIniFile\s*\(\s*\)")
        self.assertIn("rts::ClientInstance::isInitialized()", load_fn)

        borderless_fn = _extract_function_block(cpp, r"Bool\s+OptionPreferences::getBorderlessWindowEnabled\s*\(\s*\)\s*const")
        self.assertIn('"BorderlessWindow"', borderless_fn)
        self.assertIn("return FALSE;", borderless_fn)

        zoom_fn = _extract_function_block(cpp, r"Bool\s+OptionPreferences::getZoomLimitDisabled\s*\(\s*\)\s*const")
        self.assertIn('"DisableZoomLimit"', zoom_fn)
        self.assertIn("return FALSE;", zoom_fn)

        height_fn = _extract_function_block(cpp, r"Real\s+OptionPreferences::getMaxCameraHeight\s*\(\s*\)\s*const")
        self.assertIn('"MaxCameraHeight"', height_fn)
        self.assertIn("std::strtod(str, &endptr)", height_fn)
        self.assertIn("if (endptr == str)", height_fn)
        self.assertIn("if (*endptr != '\\0' || !std::isfinite(parsed) || parsed <= 0.0)", height_fn)
        self.assertIn("return 0.0f;", height_fn)
        self.assertIn("clamp(minHeight, static_cast<Real>(parsed), 5000.0f)", height_fn)

        audio_fn = _extract_function_block(cpp, r"Bool\s+OptionPreferences::getPlayAudioInBackground\s*\(\s*\)\s*const")
        self.assertIn('"PlayAudioInBackground"', audio_fn)
        self.assertIn("TheAudio ? TheAudio->getAudioSettings()->m_playAudioInBackground : FALSE", audio_fn)

        fps_fn = _extract_function_block(cpp, r"Int\s+OptionPreferences::getRenderFpsFontSize\s*\(\s*\)")
        self.assertIn('"RenderFpsFontSize"', fps_fn)
        self.assertIn("return 8;", fps_fn)

    def test_command_line_release_flags_and_precedence(self) -> None:
        cmd_cpp = _read_repo_text("Core/GameEngine/Source/Common/CommandLine.cpp")
        startup_table = _extract_table_block(cmd_cpp, "paramsForStartup")
        engine_table = _extract_table_block(cmd_cpp, "paramsForEngineInit")

        # Strip #if defined(RTS_DEBUG) .. #endif inside paramsForEngineInit to verify Release availability.
        debug_idx = engine_table.find("#if defined(RTS_DEBUG)")
        release_engine_table = engine_table[:debug_idx] if debug_idx >= 0 else engine_table

        self.assertIn('"-borderless"', startup_table)
        self.assertIn('"-fullscreen"', startup_table)
        for flag in (
            '"-borderless"',
            '"-noZoomLimit"',
            '"-maxCameraHeight"',
            '"-playAudioInBackground"',
            '"-noAudioInBackground"',
            '"-winCursors"',
            '"-headless"',
            '"-noFPSLimit"',
            '"-quickstart"',
        ):
            self.assertIn(flag, release_engine_table, f"{flag} must be enabled in Release paramsForEngineInit")

        parse_borderless = _extract_function_block(cmd_cpp, r"Int\s+parseBorderless\s*\(")
        self.assertIn("m_windowed = TRUE;", parse_borderless)
        self.assertIn("m_borderlessWindow = TRUE;", parse_borderless)
        self.assertIn("m_borderlessWindowCliOverride = TRUE;", parse_borderless)
        self.assertIn("DX8Wrapper_IsBorderless = true;", parse_borderless)

        parse_nowin = _extract_function_block(cmd_cpp, r"Int\s+parseNoWin\s*\(")
        self.assertIn("m_borderlessWindow = FALSE;", parse_nowin)
        self.assertIn("m_borderlessWindowCliOverride = TRUE;", parse_nowin)
        self.assertIn("DX8Wrapper_IsBorderless = false;", parse_nowin)

        parse_headless = _extract_function_block(cmd_cpp, r"Int\s+parseHeadless\s*\(")
        self.assertIn("m_headless = TRUE;", parse_headless)
        self.assertIn("DX8Wrapper_IsWindowed = false;", parse_headless)
        self.assertIn("DX8Wrapper_IsBorderless = false;", parse_headless)

        parse_nozoom = _extract_function_block(cmd_cpp, r"Int\s+parseNoZoomLimit\s*\(")
        self.assertIn("m_disableZoomLimit = TRUE;", parse_nozoom)
        self.assertIn("m_disableZoomLimitCliOverride = TRUE;", parse_nozoom)

        parse_helper = _extract_function_block(cmd_cpp, r"static\s+Bool\s+tryParsePositiveFiniteReal\s*\(")
        self.assertIn("std::strtod(text, &endptr)", parse_helper)
        self.assertIn("if (endptr == text)", parse_helper)
        self.assertIn("if (*endptr != '\\0' || !std::isfinite(parsed) || parsed <= 0.0)", parse_helper)

        parse_maxh = _extract_function_block(cmd_cpp, r"Int\s+parseMaxCameraHeight\s*\(")
        self.assertIn("if (tryParsePositiveFiniteReal(args[1], requestedHeight))", parse_maxh)
        self.assertIn("clamp(minHeight, static_cast<Real>(requestedHeight), 5000.0f)", parse_maxh)
        self.assertIn("m_maxCameraHeightCliOverride = TRUE;", parse_maxh)
        # Ensure m_maxCameraHeightCliOverride is only set inside the tryParsePositiveFiniteReal guard.
        guarded_block = _extract_function_block(parse_maxh, r"if\s*\(\s*tryParsePositiveFiniteReal")
        self.assertIn("m_maxCameraHeightCliOverride = TRUE;", guarded_block)
        self.assertEqual(parse_maxh.count("m_maxCameraHeightCliOverride = TRUE;"), 1)

        parse_bg_on = _extract_function_block(cmd_cpp, r"Int\s+parsePlayAudioInBackground\s*\(")
        self.assertIn("m_playAudioInBackgroundOverride = 1;", parse_bg_on)
        parse_bg_off = _extract_function_block(cmd_cpp, r"Int\s+parseNoAudioInBackground\s*\(")
        self.assertIn("m_playAudioInBackgroundOverride = 0;", parse_bg_off)

    def test_borderless_window_lifecycle_and_edge_scroll_contracts(self) -> None:
        winmain = _read_repo_text("GeneralsMD/Code/Main/WinMain.cpp")
        init_win = _extract_function_block(winmain, r"static\s+Bool\s+initializeAppWindows\s*\(")
        self.assertIn("isBorderlessWindowed = runWindowed && TheGlobalData && TheGlobalData->m_borderlessWindow;", init_win)
        self.assertIn("WS_POPUP|WS_VISIBLE", init_win)
        self.assertIn("if (!isBorderlessWindowed)", init_win)
        self.assertIn("MonitorFromPoint(pt, MONITOR_DEFAULTTOPRIMARY)", init_win)
        self.assertIn("mi.rcMonitor.left", init_win)
        self.assertIn("mi.rcMonitor.right - mi.rcMonitor.left", init_win)
        self.assertIn("mi.rcMonitor.bottom - mi.rcMonitor.top", init_win)

        winmain_entry = _extract_function_block(winmain, r"Int\s+APIENTRY\s+WinMain\s*\(")
        pref_pos = winmain_entry.find("!TheGlobalData->m_headless && !TheGlobalData->m_borderlessWindowCliOverride")
        init_pos = winmain_entry.find("!TheGlobalData->m_headless && initializeAppWindows(")
        self.assertGreater(pref_pos, 0, "WinMain must read BorderlessWindow before initializeAppWindows")
        self.assertGreater(init_pos, pref_pos, "BorderlessWindow preference load must precede initializeAppWindows")
        self.assertIn("optionPref.getBorderlessWindowEnabled()", winmain_entry[pref_pos:init_pos])

        dx8 = _read_repo_text("Core/Libraries/Source/WWVegas/WW3D2/dx8wrapper.cpp")
        self.assertIn("bool DX8Wrapper_IsBorderless = false;", dx8)
        reset_fn = _extract_function_block(dx8, r"bool\s+DX8Wrapper::Reset_Device\s*\(")
        self.assertIn("if (IsWindowed && DX8Wrapper_IsBorderless)", reset_fn)
        self.assertIn("Resize_And_Position_Window();", reset_fn)

        sync_fn = _extract_function_block(dx8, r"static\s+void\s+Sync_Borderless_Window_Style\s*\(")
        self.assertIn("WS_CAPTION | WS_DLGFRAME | WS_MINIMIZEBOX | WS_SYSMENU | WS_THICKFRAME", sync_fn)
        self.assertIn("WS_POPUP | WS_VISIBLE", sync_fn)

        resize_fn = _extract_function_block(dx8, r"void\s+DX8Wrapper::Resize_And_Position_Window\s*\(")
        self.assertIn("Sync_Borderless_Window_Style(_Hwnd, IsWindowed, DX8Wrapper_IsBorderless);", resize_fn)
        self.assertIn("if (IsWindowed && (dwstyle & WS_CAPTION) == 0)", resize_fn)
        self.assertIn("MonitorFromWindow(_Hwnd, MONITOR_DEFAULTTOPRIMARY)", resize_fn)
        self.assertIn("if (ResolutionWidth != monitorW || ResolutionHeight != monitorH)", resize_fn)
        self.assertIn("MoveRectIntoOtherRect(rectClient, mi.rcMonitor, &left, &top);", resize_fn)

        lookat = _read_repo_text("Core/GameEngine/Source/GameClient/MessageStream/LookAtXlat.cpp")
        edge_fn = _extract_function_block(lookat, r"Bool\s+LookAtTranslator::canScrollAtScreenEdge\s*\(\s*\)\s*const")
        self.assertIn("if (TheDisplay->getWindowed() && !(TheGlobalData && TheGlobalData->m_borderlessWindow))", edge_fn)
        self.assertIn("ScreenEdgeScrollMode_EnabledInFullscreenApp", edge_fn)

    def test_zoom_limit_camera_math_letterbox_and_core_guards(self) -> None:
        # Parameterized pure math & invalid-input contract checks for MaxCameraHeight parsing/clamping.
        clamp_cases = [
            (0.0, 100.0, 0.0),
            (-50.0, 100.0, 0.0),
            (float("nan"), 100.0, 0.0),
            (float("inf"), 100.0, 0.0),
            (float("-inf"), 100.0, 0.0),
            ("nan", 100.0, 0.0),
            ("inf", 100.0, 0.0),
            ("invalid", 100.0, 0.0),
            ("1200abc", 100.0, 0.0),
            ("", 100.0, 0.0),
            (50.0, 100.0, 100.0),
            (120.0, 150.0, 150.0),
            ("1200", 100.0, 1200.0),
            (5000.0, 100.0, 5000.0),
            (9999.0, 100.0, 5000.0),
        ]
        for requested, min_h, expected in clamp_cases:
            with self.subTest(requested=requested, min_h=min_h):
                self.assertEqual(_clamp_max_camera_height(requested, min_h), expected)

        w3d_display = _read_repo_text("Core/GameEngineDevice/Source/W3DDevice/GameClient/W3DDisplay.cpp")
        w3d_view = _read_repo_text("Core/GameEngineDevice/Source/W3DDevice/GameClient/W3DView.cpp")
        view_cpp = _read_repo_text("Core/GameEngine/Source/GameClient/View.cpp")
        ap_state = _read_repo_text("GeneralsMD/Code/GameEngine/Source/GameLogic/ArchipelagoState.cpp")

        # Core/ files must guard RTS_ZEROHOUR around ArchipelagoState usage.
        self.assertRegex(
            w3d_view,
            r"#if\s+defined\(RTS_ZEROHOUR\)\s*[\r\n]+\s*#include\s+\"GameLogic/ArchipelagoState\.h\"\s*[\r\n]+\s*#endif",
        )
        for label, src in (("W3DDisplay.cpp", w3d_display), ("W3DView.cpp", w3d_view)):
            eff_fn = _extract_function_block(src, r"static\s+Bool\s+isEffectiveZoomLimitDisabled\s*\(\s*\)")
            self.assertIn("#if defined(RTS_ZEROHOUR)", eff_fn, label)
            self.assertIn("TheArchipelagoState->isZoomLimitDisabled()", eff_fn, label)
            self.assertIn("TheGlobalData->m_disableZoomLimit", eff_fn, label)

        # W3DDisplay letterbox + update + draw + init checks.
        disp_init = _extract_function_block(w3d_display, r"void\s+W3DDisplay::init\s*\(\s*\)")
        self.assertIn("DX8Wrapper_IsBorderless = (TheGlobalData->m_windowed && TheGlobalData->m_borderlessWindow);", disp_init)
        self.assertIn("WS_POPUP | WS_VISIBLE", disp_init)

        for fn_sig in (
            r"void\s+W3DDisplay::update\s*\(\s*\)",
            r"void\s+W3DDisplay::draw\s*\(\s*\)",
            r"void\s+W3DDisplay::toggleLetterBox\s*\(\s*\)",
        ):
            fn_body = _extract_function_block(w3d_display, fn_sig)
            self.assertIn("isEffectiveZoomLimitDisabled()", fn_body, fn_sig)
            self.assertIn("TheTacticalView->setZoomLimited(!m_letterBoxEnabled && !effectiveDisableZoomLimit);", fn_body, fn_sig)

        enable_lb = _extract_function_block(w3d_display, r"void\s+W3DDisplay::enableLetterBox\s*\(")
        self.assertIn("TheTacticalView->setZoomLimited( FALSE );", enable_lb)
        self.assertIn("TheTacticalView->setZoomLimited(!m_letterBoxEnabled && !effectiveDisableZoomLimit);", enable_lb)

        ap_update = _extract_function_block(ap_state, r"void\s+ArchipelagoState::update\s*\(\s*void\s*\)")
        self.assertIn("TheGlobalData->m_disableZoomLimit) || m_disableZoomLimit", ap_update)
        self.assertIn("TheTacticalView->setZoomLimited(FALSE);", ap_update)

        # View::setHeightAboveGround preserves m_minHeightAboveGround floor even when !m_zoomLimited.
        set_h = _extract_function_block(view_cpp, r"void\s+View::setHeightAboveGround\s*\(")
        self.assertIn("std::max(z, m_minHeightAboveGround)", set_h)

        # W3DView::init, reset, and setDefaultView map scaling.
        view_init = _extract_function_block(w3d_view, r"void\s+W3DView::init\s*\(\s*\)")
        self.assertIn("setZoomLimited(!isEffectiveZoomLimitDisabled());", view_init)

        view_reset = _extract_function_block(w3d_view, r"void\s+W3DView::reset\s*\(\s*\)")
        self.assertIn("setZoomLimited(!isEffectiveZoomLimitDisabled());", view_reset)
        self.assertIn("m_maxHeightAboveGround = TheGlobalData->m_maxCameraHeight;", view_reset)
        self.assertLess(
            view_reset.find("m_maxHeightAboveGround = TheGlobalData->m_maxCameraHeight;"),
            view_reset.find("setZoomToDefault();"),
        )

        set_default = _extract_function_block(w3d_view, r"void\s+W3DView::setDefaultView\s*\(")
        self.assertIn("m_maxHeightAboveGround = TheGlobalData->m_maxCameraHeight*maxHeight;", set_default)
        self.assertIn("if (m_minHeightAboveGround > m_maxHeightAboveGround)", set_default)

    def test_audio_in_background_and_options_menu_preservation(self) -> None:
        game_audio = _read_repo_text("Core/GameEngine/Source/Common/Audio/GameAudio.cpp")
        parse_audio = _extract_function_block(game_audio, r"void\s+INI::parseAudioSettingsDefinition\s*\(")
        self.assertIn("prefs.getPlayAudioInBackground()", parse_audio)
        self.assertIn("if (TheGlobalData->m_headless)", parse_audio)
        self.assertIn("playAudioInBackground = FALSE;", parse_audio)
        self.assertIn("else if (TheGlobalData->m_playAudioInBackgroundOverride >= 0)", parse_audio)
        self.assertIn("TheAudio->friend_getAudioSettings()->m_playAudioInBackground = playAudioInBackground;", parse_audio)

        options_menu = _read_repo_text("GeneralsMD/Code/GameEngine/Source/GameClient/GUI/GUICallbacks/Menus/OptionsMenu.cpp")
        save_opts = _extract_function_block(options_menu, r"static\s+void\s+saveOptions\s*\(\s*\)")
        play_audio_guard = _extract_function_block(save_opts, r'if\s*\(\s*pref->find\("PlayAudioInBackground"\)\s*!=\s*pref->end\(\)\s*\)')
        self.assertIn('(*pref)["PlayAudioInBackground"] = enabled ? "yes" : "no";', play_audio_guard)
        self.assertEqual(save_opts.count('(*pref)["PlayAudioInBackground"]'), 1)
        self.assertIn("TheGlobalData->m_playAudioInBackgroundOverride >= 0", save_opts)
        self.assertIn("if (TheAudio)", save_opts)
        self.assertIn("TheAudio->friend_getAudioSettings()->m_playAudioInBackground = enabled;", save_opts)
        self.assertIn('pref->find("BorderlessWindow") != pref->end()', save_opts)
        self.assertIn('pref->find("DisableZoomLimit") != pref->end()', save_opts)
        self.assertIn('pref->find("MaxCameraHeight") != pref->end()', save_opts)
        self.assertIn("!TheGlobalData->m_disableZoomLimitCliOverride", save_opts)
        self.assertIn("!TheGlobalData->m_maxCameraHeightCliOverride", save_opts)

    def test_fps_low1percent_and_cursor_defaults(self) -> None:
        w3d_display = _read_repo_text("Core/GameEngineDevice/Source/W3DDevice/GameClient/W3DDisplay.cpp")
        self.assertIn("calculateLow1PercentFPS(3.0f)", w3d_display)
        ingame_ui = _read_repo_text("GeneralsMD/Code/GameEngine/Source/GameClient/InGameUI.cpp")
        self.assertIn("TheDisplay->getLow1PercentFPS()", ingame_ui)

        mouse_h = _read_repo_text("Core/GameEngine/Include/GameClient/Mouse.h")
        self.assertRegex(
            mouse_h,
            r"CursorCaptureMode_Default\s*=\s*"
            r"CursorCaptureMode_EnabledInWindowedGame\s*\|\s*"
            r"CursorCaptureMode_EnabledInFullscreenGame\s*\|\s*"
            r"CursorCaptureMode_EnabledInFullscreenMenu",
        )

        lookat_h = _read_repo_text("Core/GameEngine/Include/GameClient/LookAtXlat.h")
        self.assertIn("ScreenEdgeScrollMode_Default = ScreenEdgeScrollMode_EnabledInFullscreenApp", lookat_h)

    def test_packager_qol_launch_flags_and_zero_d3d8_dependency(self) -> None:
        ps1 = REPO_ROOT / "scripts" / "package_generalsap_alpha.ps1"
        self.assertTrue(ps1.is_file())

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            runtime_dir = tmp_path / "Runtime"
            (runtime_dir / "Data" / "INI").mkdir(parents=True, exist_ok=True)
            (runtime_dir / "MappedImages" / "HandCreated").mkdir(parents=True, exist_ok=True)
            (runtime_dir / "generalszh.exe").write_bytes(b"MZ_FIXTURE_EXE")
            (runtime_dir / "zlib1.dll").write_bytes(b"MZ_FIXTURE_ZLIB")
            for ini_name in (
                "Archipelago.ini",
                "ArchipelagoChallengeUnitProtection.ini",
                "UnlockableChecksDemo.ini",
            ):
                (runtime_dir / "Data" / "INI" / ini_name).write_text("; fixture\n", encoding="utf-8")
            (runtime_dir / "MappedImages" / "HandCreated" / "zz_ArchipelagoLock.ini").write_text("; fixture\n", encoding="utf-8")

            cases = [
                ("with_qol", True, "-win -borderless -quickstart -winCursors -userDataDir"),
                ("default_flags", False, '-win -userDataDir ".\\UserData\\"'),
            ]
            for label, enable_qol, expected_cmd_fragment in cases:
                with self.subTest(case=label):
                    out_dir = tmp_path / f"Out_{label}"
                    cmd = [
                        "powershell.exe",
                        "-NoProfile",
                        "-ExecutionPolicy",
                        "Bypass",
                        "-File",
                        str(ps1),
                        "-RuntimeDir",
                        str(runtime_dir),
                        "-OutputDir",
                        str(out_dir),
                        "-NoZip",
                    ]
                    if enable_qol:
                        cmd.append("-EnableQoLLaunchFlags")
                    res = subprocess.run(
                        cmd,
                        cwd=str(REPO_ROOT),
                        capture_output=True,
                        text=True,
                        timeout=60,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
                    self.assertEqual(res.returncode, 0, f"packager failed ({label}):\n{res.stdout}\n{res.stderr}")

                    pkg_root = out_dir / "GeneralsAP-0.1.0-alpha"
                    run_cmd_text = (pkg_root / "payload" / "Game" / "Run-GeneralsAP.cmd").read_text(encoding="utf-8")
                    self.assertIn(expected_cmd_fragment, run_cmd_text)
                    self.assertFalse((pkg_root / "payload" / "Game" / "d3d8.dll").exists())

                    readme_text = (pkg_root / "README-PACKAGE.txt").read_text(encoding="utf-8")
                    self.assertIn("No external d3d8.dll wrapper is bundled", readme_text)
                    for token in (
                        "BorderlessWindow",
                        "DisableZoomLimit",
                        "MaxCameraHeight",
                        "PlayAudioInBackground",
                        "-noZoomLimit",
                        "-maxCameraHeight",
                        "-playAudioInBackground",
                    ):
                        self.assertIn(token, readme_text)

                    manifest = json.loads((pkg_root / "GeneralsAP-Release-Manifest.json").read_text(encoding="utf-8-sig"))
                    self.assertNotIn("d3d8.dll", manifest["payload"]["gameOverlayFiles"])

    def _run_headless_cli_smoke(
        self,
        extra_flags: list[str],
        initial_options: str,
        case_name: str,
    ) -> None:
        exe = runner.DEFAULT_RUNTIME_DIR / "generalszh.exe"
        if not exe.is_file():
            self.skipTest("Staged headless generalszh.exe not present; run 'python scripts/ap_headless_fixture.py stage'")

        scenario = REPO_ROOT / "scripts" / "fixtures" / "headless_v1" / "05b_boss_victory_fallback.json"
        self.assertTrue(scenario.is_file())

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / case_name
            user_data_dir = out_dir / "UserData"
            (user_data_dir / "Save").mkdir(parents=True, exist_ok=True)
            (user_data_dir / "Archipelago").mkdir(parents=True, exist_ok=True)

            options_ini = user_data_dir / "Options.ini"
            options_ini.write_text(initial_options, encoding="utf-8")

            cmd = [
                str(exe),
                "-headless",
                "-noFPSLimit",
                *extra_flags,
                "-userDataDir",
                str(user_data_dir),
                "-apTestFixture",
                str(scenario),
                "-apTestOutputDir",
                str(out_dir),
            ]
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            startupinfo = None
            if os.name == "nt":
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                startupinfo.wShowWindow = 0

            observed_windows: list[dict[str, object]] = []
            seen_hwnds: set[int] = set()
            t0 = time.monotonic()
            with (out_dir / "process-stdout.log").open("wb") as out_f, (out_dir / "process-stderr.log").open("wb") as err_f:
                proc = subprocess.Popen(
                    cmd,
                    cwd=str(runner.DEFAULT_RUNTIME_DIR),
                    stdin=subprocess.DEVNULL,
                    stdout=out_f,
                    stderr=err_f,
                    creationflags=creationflags,
                    startupinfo=startupinfo,
                )
                try:
                    while True:
                        for win in runner.count_top_level_windows_for_pid(proc.pid):
                            if win["hwnd"] not in seen_hwnds:
                                seen_hwnds.add(win["hwnd"])
                                observed_windows.append(win)
                        rc = proc.poll()
                        if rc is not None:
                            break
                        if (time.monotonic() - t0) > 60.0:
                            proc.kill()
                            proc.wait(timeout=10)
                            self.fail(f"Headless QoL CLI smoke ({case_name}) timed out")
                        time.sleep(0.05)
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait(timeout=5)

            self.assertEqual(proc.returncode, 0, f"Unexpected exit code {proc.returncode} ({case_name})")
            self.assertEqual(len(observed_windows), 0, f"Observed unexpected windows ({case_name}): {observed_windows}")

            summary = runner.loads_strict_unique_keys((out_dir / "summary.json").read_text(encoding="utf-8"))
            self.assertTrue(summary.get("passed"), summary.get("failureReason"))
            self.assertEqual(summary.get("headless"), True)
            self.assertEqual(options_ini.read_text(encoding="utf-8"), initial_options)

    def test_headless_engine_cli_smoke_with_qol_flags_and_options_ini(self) -> None:
        initial_options = (
            "BorderlessWindow = yes\n"
            "DisableZoomLimit = yes\n"
            "MaxCameraHeight = 1400\n"
            "PlayAudioInBackground = yes\n"
            "RenderFpsFontSize = 8\n"
        )
        cases = [
            (
                "valid_qol_flags",
                ["-borderless", "-noZoomLimit", "-maxCameraHeight", "1200", "-playAudioInBackground"],
                initial_options,
            ),
            (
                "invalid_max_camera_height_flags",
                ["-maxCameraHeight", "nan", "-maxCameraHeight", "invalid"],
                "MaxCameraHeight = nan\n",
            ),
        ]
        for case_name, extra_flags, ini_text in cases:
            with self.subTest(case=case_name):
                self._run_headless_cli_smoke(extra_flags, ini_text, case_name)


if __name__ == "__main__":
    unittest.main()
