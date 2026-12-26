#!/usr/bin/env python3
"""Unit, source-contract, and headless runtime verification for Camera Zoom QoL Decoupling.

Strictly headless / zero focus steal (`observedTopLevelWindows == 0`):
- Verifies retail `Data/INI/GameData.ini` camera constants (`CameraHeight = 232.0`,
  `MaxCameraHeight = 310.0`, `MinCameraHeight = 120.0`).
- Verifies `GlobalData::m_defaultMaxCameraHeight` decoupling from `-maxCameraHeight`,
  `Options.ini` `MaxCameraHeight`, and `OptionsMenu.cpp`, plus the `!m_maxCameraHeightCliOverride`
  guard inside `parseMaxCameraHeightFromINI` across both `GeneralsMD` and `Generals`.
- Verifies `View` (`ViewDummy`) and `W3DView` default/max camera height math, scripted camera
  isolation (`!m_isUserControlled` under `PRESERVE_RETAIL_SCRIPTED_CAMERA`), manual zoom-out
  up to `m_maxHeightAboveGround`, and `ViewLocation` (`getLocation` / `setLocation`) bookmark
  round-tripping without snapping back to `310.0`.
- Verifies `APTestFixture.cpp` telemetry/action extensions and `scripts/ap_feature_matrix.py`
  wiring for `08l_camera_zoom_qol_decouple` and `08m_boss_zero_camps_and_tech_checks`.
- Executes live headless `08l_camera_zoom_qol_decouple` automatically when the staged
  `generalszh.exe` binary has been rebuilt with Wave 3 camera zoom telemetry (and skips cleanly
  if Stage 2b rebuild has not run yet).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import re
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import ap_feature_matrix as feature_matrix  # noqa: E402
import ap_headless_fixture as runner  # noqa: E402
from fixtures.headless_v2 import builders as b  # noqa: E402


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


class _CameraZoomReferenceModel:
    """Pure Python reference model of View + W3DView decoupled default/max camera zoom math."""

    def __init__(
        self,
        *,
        camera_height: float = 232.0,
        default_max_camera_height: float = 310.0,
        max_camera_height: float = 600.0,
        min_camera_height: float = 120.0,
        zoom_limited: bool = True,
        max_height_scale: float = 1.0,
        pos_z: float = 0.0,
        initial_ground_level: float = 10.0,
    ) -> None:
        self.camera_height = camera_height
        self.default_max_camera_height = default_max_camera_height
        self.max_camera_height = max_camera_height
        self.min_height_above_ground = min_camera_height
        self.zoom_limited = zoom_limited
        self.max_height_scale = max(0.0, max_height_scale) if math.isfinite(max_height_scale) else 1.0
        self.pos_z = pos_z
        self.initial_ground_level = initial_ground_level
        self.is_user_controlled = True
        self.max_height_above_ground = 0.0
        self.default_height_above_ground = 0.0
        self.height_above_ground = 0.0
        self.zoom = 1.0
        self.refresh_limits()
        self.set_zoom_to_default()

    def retail_default_height_above_ground(self) -> float:
        return max(self.min_height_above_ground, self.default_max_camera_height * self.max_height_scale)

    def refresh_limits(self) -> None:
        self.max_height_above_ground = max(
            self.min_height_above_ground,
            self.max_camera_height * self.max_height_scale,
        )
        retail_h = self.retail_default_height_above_ground()
        if self.zoom_limited and self.max_height_above_ground < retail_h:
            self.default_height_above_ground = self.max_height_above_ground
        else:
            self.default_height_above_ground = retail_h

    def get_camera_offset_z(self) -> float:
        if not self.is_user_controlled:
            return self.initial_ground_level + self.camera_height
        return self.pos_z + self.max_camera_height

    def get_desired_height(self, terrain_h: float = 0.0) -> float:
        if not self.is_user_controlled:
            return terrain_h + self.height_above_ground
        return self.pos_z + self.height_above_ground

    def get_default_height(self, terrain_h: float = 0.0) -> float:
        if not self.is_user_controlled:
            return terrain_h + self.retail_default_height_above_ground()
        return self.pos_z + self.default_height_above_ground

    def get_desired_zoom(self, terrain_h: float = 0.0) -> float:
        return self.get_desired_height(terrain_h) / self.get_camera_offset_z()

    def get_default_zoom(self, terrain_h: float = 0.0) -> float:
        return self.get_default_height(terrain_h) / self.get_camera_offset_z()

    def set_zoom_to_default(self) -> None:
        self.refresh_limits()
        self.is_user_controlled = True
        self.height_above_ground = self.default_height_above_ground
        self.zoom = self.get_default_zoom(self.pos_z)

    def user_zoom(self, delta: float) -> None:
        self.is_user_controlled = True
        target = self.height_above_ground + delta
        if self.zoom_limited:
            self.height_above_ground = max(
                self.min_height_above_ground,
                min(target, self.max_height_above_ground),
            )
        else:
            self.height_above_ground = max(target, self.min_height_above_ground)
        self.zoom = self.get_desired_zoom(self.pos_z)

    def get_location_zoom(self) -> float:
        return self.zoom

    def set_location_zoom(self, saved_zoom: float) -> None:
        self.is_user_controlled = True
        self.height_above_ground = self.max_height_above_ground * saved_zoom
        self.zoom = self.get_desired_zoom(self.pos_z)


class CameraZoomQoLDecoupleTests(unittest.TestCase):
    def test_gamedata_ini_retail_camera_constants(self) -> None:
        ini_text = _read_repo_text("Data/INI/GameData.ini")
        self.assertRegex(ini_text, re.compile(r"^\s*CameraHeight\s*=\s*232\.0\b", re.MULTILINE))
        self.assertRegex(ini_text, re.compile(r"^\s*MaxCameraHeight\s*=\s*310\.0\b", re.MULTILINE))
        self.assertRegex(ini_text, re.compile(r"^\s*MinCameraHeight\s*=\s*120\.0\b", re.MULTILINE))

    def test_global_data_default_max_camera_height_decoupling_and_cli_guard(self) -> None:
        for variant in ("GeneralsMD", "Generals"):
            hdr = _read_repo_text(f"{variant}/Code/GameEngine/Include/Common/GlobalData.h")
            cpp = _read_repo_text(f"{variant}/Code/GameEngine/Source/Common/GlobalData.cpp")
            self.assertIn("Real m_defaultMaxCameraHeight;", hdr, f"{variant} GlobalData.h")

            ctor = _extract_function_block(cpp, r"GlobalData::GlobalData\s*\(\s*\)")
            self.assertIn("m_defaultMaxCameraHeight = 300.0f;", ctor, f"{variant} GlobalData ctor")

            ini_fn = _extract_function_block(cpp, r"static\s+void\s+parseMaxCameraHeightFromINI\s*\(")
            self.assertIn("INI::parseReal", ini_fn)
            self.assertIn("globalData->m_defaultMaxCameraHeight = parsedHeight;", ini_fn)
            self.assertIn("if ( !globalData->m_maxCameraHeightCliOverride )", ini_fn)
            self.assertIn("globalData->m_maxCameraHeight = parsedHeight;", ini_fn)

            self.assertRegex(
                cpp,
                r'\{\s*"MaxCameraHeight"\s*,\s*parseMaxCameraHeightFromINI\s*,',
                f"{variant} FieldParse table must route MaxCameraHeight through parseMaxCameraHeightFromINI",
            )

            for fn_sig in (
                r"void\s+GlobalData::parseGameDataDefinition\s*\(",
                r"void\s+GlobalData::parseCustomDefinition\s*\(\s*\)",
            ):
                fn_body = _extract_function_block(cpp, fn_sig)
                self.assertNotIn("m_defaultMaxCameraHeight", fn_body, f"{variant} {fn_sig} must not clobber retail default")

        cmd_cpp = _read_repo_text("Core/GameEngine/Source/Common/CommandLine.cpp")
        parse_maxh = _extract_function_block(cmd_cpp, r"Int\s+parseMaxCameraHeight\s*\(")
        self.assertNotIn("m_defaultMaxCameraHeight", parse_maxh)

        opts_menu = _read_repo_text("GeneralsMD/Code/GameEngine/Source/GameClient/GUI/GUICallbacks/Menus/OptionsMenu.cpp")
        save_opts = _extract_function_block(opts_menu, r"static\s+void\s+saveOptions\s*\(\s*\)")
        self.assertNotIn("m_defaultMaxCameraHeight", save_opts)

        engine_cpp = _read_repo_text("GeneralsMD/Code/GameEngine/Source/Common/GameEngine.cpp")
        init_engine = _extract_function_block(engine_cpp, r"void\s+GameEngine::init\s*\(\s*\)")
        gd_pos = init_engine.find('"Data\\\\INI\\\\GameData"')
        custom_pos = init_engine.find("TheWritableGlobalData->parseCustomDefinition()")
        cli_pos = init_engine.find("CommandLine::parseCommandLineForEngineInit()")
        self.assertGreater(gd_pos, 0)
        self.assertGreater(custom_pos, gd_pos)
        self.assertGreater(cli_pos, custom_pos)

    def test_view_base_and_headless_viewdummy_contracts(self) -> None:
        view_h = _read_repo_text("Core/GameEngine/Include/GameClient/View.h")
        view_cpp = _read_repo_text("Core/GameEngine/Source/GameClient/View.cpp")

        for decl in (
            "virtual Real getDefaultHeightAboveGround() const { return m_defaultHeightAboveGround; }",
            "virtual Real getMaxHeightAboveGround() const { return m_maxHeightAboveGround; }",
            "Real m_defaultHeightAboveGround;",
            "Real m_maxHeightScale;",
            "Real getRetailDefaultHeightAboveGround() const;",
            "void refreshCameraHeightLimits();",
        ):
            self.assertIn(decl, view_h)

        dummy_block = _extract_function_block(view_h, r"class\s+ViewDummy\s*:\s*public\s+View")
        self.assertIn("View::setHeightAboveGround(z);", dummy_block)
        self.assertIn("m_zoom = m_heightAboveGround / m_maxHeightAboveGround;", dummy_block)

        retail_fn = _extract_function_block(view_cpp, r"Real\s+View::getRetailDefaultHeightAboveGround\s*\(\s*\)\s*const")
        self.assertIn("TheGlobalData->m_defaultMaxCameraHeight", retail_fn)
        self.assertIn("baseDefaultHeight * m_maxHeightScale", retail_fn)

        refresh_fn = _extract_function_block(view_cpp, r"void\s+View::refreshCameraHeightLimits\s*\(\s*\)")
        self.assertIn("std::max(m_minHeightAboveGround, TheGlobalData->m_maxCameraHeight * m_maxHeightScale)", refresh_fn)
        self.assertIn("if (m_zoomLimited && m_maxHeightAboveGround < retailHeight)", refresh_fn)

        set_def_fn = _extract_function_block(view_cpp, r"void\s+View::setDefaultView\s*\(")
        self.assertIn("setDefaultPitch(pitch);", set_def_fn)
        self.assertIn("m_maxHeightScale =", set_def_fn)
        self.assertIn("refreshCameraHeightLimits();", set_def_fn)

        zoom_def_fn = _extract_function_block(view_cpp, r"void\s+View::setZoomToDefault\s*\(\s*\)")
        self.assertIn("m_heightAboveGround = m_defaultHeightAboveGround;", zoom_def_fn)

        # Reference math verification across all camera zoom decoupling regimes.
        qol_cam = _CameraZoomReferenceModel(default_max_camera_height=310.0, max_camera_height=600.0)
        self.assertAlmostEqual(qol_cam.default_height_above_ground, 310.0)
        self.assertAlmostEqual(qol_cam.height_above_ground, 310.0)
        self.assertAlmostEqual(qol_cam.max_height_above_ground, 600.0)

        qol_cam.user_zoom(240.0)
        self.assertAlmostEqual(qol_cam.height_above_ground, 550.0)
        saved_zoom = qol_cam.get_location_zoom()

        qol_cam.user_zoom(250.0)
        self.assertAlmostEqual(qol_cam.height_above_ground, 600.0)

        qol_cam.set_zoom_to_default()
        self.assertAlmostEqual(qol_cam.height_above_ground, 310.0)

        qol_cam.set_location_zoom(saved_zoom)
        self.assertAlmostEqual(qol_cam.height_above_ground, 550.0)

        scaled_cam = _CameraZoomReferenceModel(
            default_max_camera_height=310.0,
            max_camera_height=600.0,
            max_height_scale=1.5,
        )
        self.assertAlmostEqual(scaled_cam.default_height_above_ground, 465.0)
        self.assertAlmostEqual(scaled_cam.max_height_above_ground, 900.0)

        low_limited = _CameraZoomReferenceModel(
            default_max_camera_height=310.0,
            max_camera_height=200.0,
            zoom_limited=True,
        )
        self.assertAlmostEqual(low_limited.default_height_above_ground, 200.0)
        self.assertAlmostEqual(low_limited.max_height_above_ground, 200.0)

        low_unlimited = _CameraZoomReferenceModel(
            default_max_camera_height=310.0,
            max_camera_height=200.0,
            zoom_limited=False,
        )
        self.assertAlmostEqual(low_unlimited.default_height_above_ground, 310.0)

    def test_w3dview_scripted_and_user_camera_decoupling(self) -> None:
        w3d_h = _read_repo_text("Core/GameEngineDevice/Include/W3DDevice/GameClient/W3DView.h")
        w3d_cpp = _read_repo_text("Core/GameEngineDevice/Source/W3DDevice/GameClient/W3DView.cpp")

        self.assertIn("Real getDefaultHeight(Real x, Real y) const;", w3d_h)
        self.assertIn("Real getDefaultZoom(Real x, Real y) const;", w3d_h)

        def_h_fn = _extract_function_block(w3d_cpp, r"Real\s+W3DView::getDefaultHeight\s*\(")
        self.assertIn("#if PRESERVE_RETAIL_SCRIPTED_CAMERA", def_h_fn)
        self.assertIn("if (!m_isUserControlled)", def_h_fn)
        self.assertIn("getHeightAroundPos(x, y) + getRetailDefaultHeightAboveGround()", def_h_fn)
        self.assertIn("return m_pos.z + m_defaultHeightAboveGround;", def_h_fn)

        def_z_fn = _extract_function_block(w3d_cpp, r"Real\s+W3DView::getDefaultZoom\s*\(")
        self.assertIn("return getDefaultHeight(x, y) / getCameraOffsetZ();", def_z_fn)

        set_z_def = _extract_function_block(w3d_cpp, r"void\s+W3DView::setZoomToDefault\s*\(\s*\)")
        self.assertIn("m_heightAboveGround = m_defaultHeightAboveGround;", set_z_def)
        self.assertIn("m_zoom = getDefaultZoom(m_pos.x, m_pos.y);", set_z_def)
        self.assertNotIn("getMaxZoom", set_z_def)

        mod_zoom = _extract_function_block(w3d_cpp, r"void\s+W3DView::cameraModFinalZoom\s*\(")
        self.assertEqual(mod_zoom.count("getDefaultZoom("), 2)
        self.assertNotIn("getMaxZoom", mod_zoom)

        reset_cam = _extract_function_block(w3d_cpp, r"void\s+W3DView::resetCamera\s*\(")
        self.assertIn("getDefaultZoom(location->x, location->y)", reset_cam)
        self.assertNotIn("getMaxZoom", reset_cam)

        constraints_fn = _extract_function_block(w3d_cpp, r"Bool\s+W3DView::isWithinCameraHeightConstraints\s*\(\s*\)\s*const")
        self.assertIn("m_currentHeightAboveGround <= m_maxHeightAboveGround", constraints_fn)

        set_zoom_fn = _extract_function_block(w3d_cpp, r"void\s+W3DView::setZoom\s*\(")
        self.assertIn("m_heightAboveGround = m_maxHeightAboveGround * z;", set_zoom_fn)

        # Prove scripted camera (!m_isUserControlled) zoom is invariant across arbitrary -maxCameraHeight values.
        expected_scripted_zoom: float | None = None
        for cli_max_h in (200.0, 310.0, 600.0, 1400.0, 5000.0):
            cam = _CameraZoomReferenceModel(
                camera_height=232.0,
                default_max_camera_height=310.0,
                max_camera_height=cli_max_h,
                initial_ground_level=45.0,
            )
            cam.is_user_controlled = False
            z_scripted = cam.get_default_zoom(terrain_h=55.0)
            if expected_scripted_zoom is None:
                expected_scripted_zoom = z_scripted
            else:
                self.assertAlmostEqual(z_scripted, expected_scripted_zoom, places=6)

    def test_ap_test_fixture_and_feature_matrix_08l_08m_wiring(self) -> None:
        fixture_cpp = _read_repo_text("GeneralsMD/Code/GameEngine/Source/GameLogic/APTestFixture.cpp")
        for token in (
            '\\"defaultMaxCameraHeight\\":',
            '\\"viewDefaultHeightAboveGround\\":',
            '\\"viewHeightAboveGround\\":',
            '\\"viewMaxHeightAboveGround\\":',
            'verb == "camera_zoom"',
            'verb == "camera_reset_zoom"',
            'verb == "reset_camera"',
            'verb == "camera_bookmark_save"',
            'verb == "camera_bookmark_restore"',
            '"defaultMaxCameraHeightEquals"',
            '"viewDefaultHeightAboveGroundEquals"',
            '"viewHeightAboveGroundEquals"',
            '"viewMaxHeightAboveGroundEquals"',
        ):
            self.assertIn(token, fixture_cpp)

        matrix_py = _read_repo_text("scripts/ap_feature_matrix.py")
        self.assertIn('"08l_camera_zoom_qol_decouple"', matrix_py)
        self.assertIn('"08m_boss_zero_camps_and_tech_checks"', matrix_py)
        self.assertTrue(callable(getattr(feature_matrix, "run_08l_camera_zoom_qol_decouple", None)))
        self.assertTrue(callable(getattr(feature_matrix, "run_08m_boss_zero_camps_and_tech_checks", None)))

        # Verify 08m Boss v3 slot-data artifact shape directly (0 clusters on boss, 9 capturedBuildings).
        tb_map = b.load_candidate_tech_buildings_by_map()
        self.assertEqual(len(tb_map["boss"]), 9)
        _, prof_obj = runner._load_compiled_foundry_combat_profile()
        easy_sc = prof_obj["scaling"]["gameDifficulty"]["medium"]["easy"]
        w_imp = b._import_worlds()
        clusters_by_map = {
            mk: ([] if mk == "boss" else b._make_six_easy_camps(w_imp, mk, easy_sc))
            for mk in b.MAP_SLOTS
        }
        artifacts = b.build_foundry_v3_artifacts(
            seed_id="unit-08m-contract",
            nonce="unit-08m",
            starter_generals=[0, 3, 6],
            upgrade_version=3,
            tech_building_checks_enabled=True,
            captured_buildings_by_map=tb_map,
            custom_clusters_by_map=clusters_by_map,
            received_medals=list(b.ALL_NON_BOSS_MEDALS),
        )
        slot_doc = json.loads(artifacts["slotBytes"].decode("utf-8"))
        boss_map = slot_doc["maps"]["boss"]
        self.assertEqual(boss_map["clusters"], [])
        self.assertEqual(len(boss_map["capturedBuildings"]), 9)
        self.assertEqual(
            [row["runtimeKey"] for row in boss_map["capturedBuildings"]],
            [f"capture.boss.b{i:03d}" for i in range(1, 10)],
        )

    def test_live_headless_camera_zoom_qol_when_rebuilt(self) -> None:
        exe = runner.DEFAULT_RUNTIME_DIR / "generalszh.exe"
        if not exe.is_file():
            self.skipTest("Staged headless generalszh.exe not present")
        if b"viewDefaultHeightAboveGround" not in exe.read_bytes():
            self.skipTest(
                "Staged headless generalszh.exe has not yet been rebuilt with Wave 3 camera zoom telemetry (Stage 2b pending)"
            )

        with tempfile.TemporaryDirectory() as tmp:
            work_dir = Path(tmp) / "scenarios"
            work_dir.mkdir(parents=True, exist_ok=True)
            passed, detail, evidence = feature_matrix.run_08l_camera_zoom_qol_decouple(
                work_dir=work_dir,
                runtime_dir=runner.DEFAULT_RUNTIME_DIR,
                timeout_sec=90.0,
            )
            self.assertEqual(evidence.get("observedTopLevelWindows"), 0)
            self.assertTrue(passed, f"08l live headless check failed: {detail} | {evidence}")


if __name__ == "__main__":
    unittest.main()
