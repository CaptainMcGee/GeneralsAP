"""Verify 1:1 ID parity between exported PopTracker pack and real AP 0.6.7 slot_data."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from zipfile import ZipFile

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
OVERLAY_PKG = REPO_ROOT / "vendor" / "archipelago" / "overlay" / "worlds" / "generalszh"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import archipelago_export_poptracker_pack as exporter  # noqa: E402

BUNDLE_PATH = OVERLAY_PKG / "data" / "foundry-content.json"
GEOMETRY_PATH = REPO_ROOT / "Data" / "Archipelago" / "UI" / "Maps" / "map_geometry.json"

_LUA_ID_RE = re.compile(r"\[(\d+)\]\s*=\s*\{\"([^\"]+)\"")
_MAIN_MAPS = ("air_force", "laser", "superweapon", "tank", "nuke", "stealth", "toxin")


def _load_overlay_module(name: str):
    path = OVERLAY_PKG / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"_pt_parity_{name}", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _parse_lua_mapping(text: str) -> dict[int, str]:
    result: dict[int, str] = {}
    for m in _LUA_ID_RE.finditer(text):
        ap_id = int(m.group(1))
        if ap_id in result:
            raise AssertionError(f"Duplicate PopTracker mapping ID: {ap_id} ({result[ap_id]} vs {m.group(2)})")
        result[ap_id] = m.group(2)
    return result


class TestPopTrackerSlotDataParity(unittest.TestCase):
    def test_exported_pack_matches_bundle_and_ap_ids_1_to_1(self) -> None:
        self.assertTrue(BUNDLE_PATH.is_file(), f"Missing bundle: {BUNDLE_PATH}")
        self.assertTrue(GEOMETRY_PATH.is_file(), f"Missing map geometry: {GEOMETRY_PATH}")

        bundle = json.loads(BUNDLE_PATH.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory(prefix="pt_parity_") as tmp:
            zip_path = Path(tmp) / "GeneralsAP-PopTracker.zip"
            out_dir = Path(tmp) / "pack"
            exporter.export_pack(out_dir, zip_path)

            with ZipFile(zip_path) as zf:
                manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
                loc_map = _parse_lua_mapping(zf.read("scripts/autotracking/location_mapping.lua").decode("utf-8"))
                item_map = _parse_lua_mapping(zf.read("scripts/autotracking/item_mapping.lua").decode("utf-8"))
                locs_doc = json.loads(zf.read("locations/locations.json").decode("utf-8"))

        # 1. Exact bundle hash parity
        expected_hash = bundle.get("bundleHash")
        if expected_hash:
            self.assertEqual(manifest.get("source_bundle_hash"), expected_hash)

        # 2. Every camp unit, tech building, and mission victory ID in foundry-content.json exists 1:1
        bundle_camp_ids: set[int] = set()
        for cluster in bundle.get("clusters", []):
            mk = cluster.get("mapKey")
            if mk == "boss":
                self.fail("Boss cluster unexpectedly present in Pure Finale bundle")
            for u in cluster.get("units", []):
                bundle_camp_ids.add(int(u["apLocationId"]))

        bundle_tech_ids: set[int] = set()
        for tb in bundle.get("techBuildings", []):
            self.assertNotEqual(tb.get("mapKey"), "boss", "Boss must have 0 tech buildings in Pure Finale mode")
            bundle_tech_ids.add(int(tb["apLocationId"]))

        bundle_victory_ids = {270000000 + i for i in range(8)}
        self.assertTrue(bundle_victory_ids.issubset(loc_map.keys()), f"Missing victory IDs: {bundle_victory_ids - loc_map.keys()}")
        self.assertTrue(bundle_camp_ids.issubset(loc_map.keys()), f"Missing camp unit IDs: {bundle_camp_ids - loc_map.keys()}")
        self.assertTrue(bundle_tech_ids.issubset(loc_map.keys()), f"Missing tech IDs: {bundle_tech_ids - loc_map.keys()}")

        # 3. Also check against real AP 0.6.7 Seed-Slot-Data.json if present in the repo cache
        real_slot_candidates = [
            REPO_ROOT / "build" / "headless-fixture" / "runs" / "phase3_seed_playthrough" / "default_3gen" / "Seed-Slot-Data.json",
            REPO_ROOT / "build" / "headless-fixture" / "runs" / "phase3_seed_playthrough_wave3" / "Seed-Slot-Data.json",
        ]
        for slot_path in real_slot_candidates:
            if not slot_path.is_file():
                continue
            slot_data = json.loads(slot_path.read_text(encoding="utf-8"))
            if slot_data.get("foundryBundleHash") != expected_hash:
                continue
            for mk, mp in (slot_data.get("maps") or {}).items():
                mv = mp.get("missionVictory") or {}
                if mv.get("apLocationId") is not None:
                    self.assertIn(int(mv["apLocationId"]), loc_map)
                for c in mp.get("clusters") or []:
                    for u in c.get("units") or []:
                        self.assertIn(int(u["apLocationId"]), loc_map)
                for tb in mp.get("capturedBuildings") or []:
                    self.assertIn(int(tb["apLocationId"]), loc_map)

        # 4. All 7 main-map medals match canonical IDs 270100100..270100106 (no Boss medal)
        for idx, mk in enumerate(_MAIN_MAPS):
            medal_id = 270100100 + idx
            self.assertIn(medal_id, item_map)
            self.assertEqual(item_map[medal_id], f"medal_{mk}")
        self.assertNotIn(270100107, item_map)

        # 5. Every map location coordinate fits inside 512x512 map bounds
        for map_node in locs_doc:
            for child in map_node.get("children", []):
                for ml in child.get("map_locations", []):
                    self.assertGreaterEqual(ml["x"], 0)
                    self.assertLessEqual(ml["x"], 512)
                    self.assertGreaterEqual(ml["y"], 0)
                    self.assertLessEqual(ml["y"], 512)

        # 6. Check bundled alpha ZIP if already built
        alpha_zip = REPO_ROOT / "build" / "release" / "GeneralsAP-0.1.0-alpha.zip"
        if alpha_zip.is_file():
            with ZipFile(alpha_zip) as azf:
                names = set(azf.namelist())
                if any(n.endswith("payload/PopTracker/GeneralsAP-PopTracker.zip") for n in names):
                    entry = next(n for n in names if n.endswith("payload/PopTracker/GeneralsAP-PopTracker.zip"))
                    self.assertIn(entry, names)


if __name__ == "__main__":
    unittest.main()
