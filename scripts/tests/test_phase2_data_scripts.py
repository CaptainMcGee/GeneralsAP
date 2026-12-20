"""Headless unit tests for Phase 2C script & data fixes (CRIT-08, CRIT-09, CRIT-13, HIGH-11, HIGH-12)."""

from __future__ import annotations

import importlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import archipelago_data_helpers as helpers
import archipelago_generate_challenge_unit_protection as prot
import archipelago_generate_ini as gen_ini
import archipelago_validate_ini as val_ini


class Phase2DataScriptTests(unittest.TestCase):
    def test_crit08_diamond_include_and_cycle_return_4_tuple(self) -> None:
        groups = {
            "Leaf": {"units": ["AmericaTankCrusader"], "buildings": ["AmericaWarFactory"], "upgrades": ["Upgrade_A"], "commands": ["Command_A"]},
            "Left": {"include": ["Leaf"], "units": ["ChinaTankBattleMaster"]},
            "Right": {"include": ["Leaf"], "units": ["GLATankScorpion"]},
            "Top": {"include": ["Left", "Right"]},
            "CycleA": {"include": ["CycleB"], "units": ["AmericaInfantryRanger"]},
            "CycleB": {"include": ["CycleA"], "units": ["ChinaInfantryRedguard"]},
        }
        units, buildings, upgrades, commands = gen_ini.resolve_group_templates(groups, "Top", {}, building_names={"AmericaWarFactory"})
        self.assertEqual(units, ["ChinaTankBattleMaster", "AmericaTankCrusader", "GLATankScorpion"])
        self.assertEqual(buildings, ["AmericaWarFactory"])
        self.assertEqual(upgrades, ["Upgrade_A"])
        self.assertEqual(commands, ["Command_A"])

        cu, cb, cup, ccmd = gen_ini.resolve_group_templates(groups, "CycleA", {}, building_names=set())
        self.assertEqual(set(cu), {"AmericaInfantryRanger", "ChinaInfantryRedguard"})
        self.assertEqual(cb, [])
        self.assertEqual(cup, [])
        self.assertEqual(ccmd, [])

    def test_crit09_extract_template_display_names_imports_cleanly(self) -> None:
        mod = importlib.import_module("archipelago_extract_template_display_names")
        self.assertTrue(hasattr(mod, "main"))

    def test_crit13_bucket_multiplier_parity_validation(self) -> None:
        prot.validate_bucket_effect_parity("reduced_damage_90_fighters", "damage_multiplier", 0.10, 0)
        prot.validate_bucket_effect_parity("reduced_damage_90_artillery", "damage_multiplier", 0.10, 0)
        prot.validate_bucket_effect_parity("zero_damage", "damage_multiplier", 0.0, 0)
        prot.validate_bucket_effect_parity("immunities", "immunity", None, 0)

        with self.assertRaises(prot.ValidationError):
            prot.validate_bucket_effect_parity("reduced_damage_95_fighters", "damage_multiplier", 0.10, 0)
        with self.assertRaises(prot.ValidationError):
            prot.parse_effect("damage_multiplier:nan")

    def test_high11_decompose_group_routes_upgrades_and_strips_prefixes(self) -> None:
        group = {
            "name": "TestUpgrades",
            "faction": "Shared",
            "display_name": "Test Upgrades",
            "item_pool": True,
            "base_units": ["AirF_AmericaJetRaptor"],
            "base_buildings": [],
            "base_upgrades": ["Upgrade_AmericaCompositeArmor"],
            "base_commands": ["Command_CombatDrop"],
        }
        out = gen_ini.decompose_group(
            group,
            unit_gran=gen_ini.GRANULARITY_PER_GENERAL,
            building_gran=gen_ini.GRANULARITY_CATEGORIZED,
            upgrade_gran=gen_ini.GRANULARITY_INDIVIDUAL,
            family_overrides={},
            ingame_names={},
            denylist=set(),
        )
        upgrade_groups = [g for g in out if g["expanded_upgrades"]]
        self.assertTrue(upgrade_groups)
        self.assertEqual(upgrade_groups[0]["expanded_units"], [])
        all_unit_tokens = [u for g in out for u in g["expanded_units"]]
        self.assertFalse(any(u.startswith("AirF_AirF_") for u in all_unit_tokens), all_unit_tokens)
        self.assertTrue(any(g["name"].startswith("Gen_Base_TestUpgrades_") for g in out))

        with self.assertRaises(ValueError):
            gen_ini.decompose_group(group, unit_gran="invalid_mode", building_gran="categorized", upgrade_gran="categorized", family_overrides={}, ingame_names={}, denylist=set())

    def test_high12_missing_denylist_and_cross_faction_prefix_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing_non_spawnable.json"
            with self.assertRaises(FileNotFoundError):
                helpers.load_non_spawnable_templates(missing)

        valid_bases = {"ChinaTankOverlord", "AmericaTankCrusader"}
        self.assertTrue(val_ini.is_template_valid("Tank_ChinaTankOverlord", valid_bases))
        self.assertFalse(val_ini.is_template_valid("AirF_ChinaTankOverlord", valid_bases))
        self.assertFalse(val_ini.is_template_valid("Chem_AmericaTankCrusader", valid_bases))


if __name__ == "__main__":
    unittest.main()
