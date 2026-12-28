"""Unit tests for the auto-generated GeneralsAP PopTracker pack exporter."""
from __future__ import annotations

import json
from pathlib import Path
import re
import struct
import sys
import tempfile
import unittest
from zipfile import ZipFile

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import archipelago_export_poptracker_pack as exporter  # noqa: E402


class PopTrackerExporterTests(unittest.TestCase):
    def test_exports_valid_deterministic_pack_dir_and_zip(self) -> None:
        with tempfile.TemporaryDirectory(prefix="generalsap_poptracker_") as tmp:
            root = Path(tmp)
            out_dir = root / "pack"
            zip_a = root / "pack_a.zip"
            zip_b = root / "pack_b.zip"

            stats_a = exporter.export_pack(out_dir, zip_a)
            stats_b = exporter.export_pack(None, zip_b)
            self.assertEqual(stats_a, stats_b)
            self.assertEqual(zip_a.read_bytes(), zip_b.read_bytes(), "PopTracker zip must be deterministic")

            manifest = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["package_uid"], "generalsap_zh")
            self.assertEqual(manifest["game_name"], "Command & Conquer Generals: Zero Hour")
            self.assertIn("standard", manifest["variants"])

            maps = json.loads((out_dir / "maps/maps.json").read_text(encoding="utf-8"))
            self.assertEqual(len(maps), 8)
            for m in maps:
                png = out_dir / m["img"]
                self.assertTrue(png.is_file(), f"Missing map PNG {png}")
                data = png.read_bytes()
                self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
                w, h = struct.unpack(">II", data[16:24])
                self.assertEqual((w, h), (512, 512))

            locs = json.loads((out_dir / "locations/locations.json").read_text(encoding="utf-8"))
            self.assertEqual(len(locs), 8)
            victory_count = 0
            camp_count = 0
            tech_count = 0
            for map_node in locs:
                for child in map_node["children"]:
                    name = child["name"]
                    if name.startswith("Mission Victory"):
                        victory_count += 1
                    elif name.startswith("[TECH]"):
                        tech_count += 1
                    else:
                        camp_count += 1
                    for ml in child["map_locations"]:
                        self.assertGreaterEqual(ml["x"], 0)
                        self.assertLessEqual(ml["x"], 512)
                        self.assertGreaterEqual(ml["y"], 0)
                        self.assertLessEqual(ml["y"], 512)
            self.assertEqual(victory_count, 8)
            self.assertEqual(camp_count, 82)
            self.assertEqual(tech_count, 46)

            # Verify zero duplicate location IDs in Lua mapping
            loc_lua = (out_dir / "scripts/autotracking/location_mapping.lua").read_text(encoding="utf-8")
            loc_ids = [int(x) for x in re.findall(r"\[(\d+)\]\s*=", loc_lua)]
            self.assertEqual(len(loc_ids), len(set(loc_ids)))
            self.assertGreater(len(loc_ids), 500)

            items = json.loads((out_dir / "items/items.json").read_text(encoding="utf-8"))
            self.assertGreaterEqual(len(items), 27)
            item_lua = (out_dir / "scripts/autotracking/item_mapping.lua").read_text(encoding="utf-8")
            item_ids = [int(x) for x in re.findall(r"\[(\d+)\]\s*=", item_lua)]
            self.assertEqual(len(item_ids), len(set(item_ids)))

            with ZipFile(zip_a) as zf:
                names = set(zf.namelist())
                self.assertIn("manifest.json", names)
                self.assertIn("scripts/init.lua", names)
                self.assertIn("scripts/autotracking/archipelago.lua", names)
                self.assertIn("layouts/tracker.json", names)
                self.assertIn("layouts/items.json", names)


if __name__ == "__main__":
    unittest.main()
