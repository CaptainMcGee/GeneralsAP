#!/usr/bin/env python3
"""
Validate that all templates in Archipelago.ini exist in game INI files.

Exits 0 if valid, 1 if any template is missing or denylisted. Used in CI to catch typos,
stale references, and non-spawnable templates before they cause runtime issues.

Sources (in order of precedence):
- DUMP_FILE (Data/Archipelago/reference/ArchipelagoThingFactoryTemplates_filtered.txt): Full list from
  game dump (run DEMO_AP_DUMP_TEMPLATES in-game). Includes retail templates.
- FactionUnit.ini, FactionBuilding.ini: Object and ObjectReskin names
- Upgrade.ini: Upgrade definitions
- CommandButton.ini: CommandButton definitions (for Command_* names)

General-prefixed names (AirF_, Lazr_, Slth_, etc.) are accepted if the
base name exists, since variants may come from retail INIZH.big.

Usage: python archipelago_validate_ini.py [--warn-non-spawnable]
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))
from archipelago_data_helpers import default_game_asset_path, is_denied_template, load_non_spawnable_templates, strip_known_general_prefix

DATA_INI = REPO_ROOT / "Data" / "INI"
FACTION_UNIT = default_game_asset_path(Path("Data") / "INI" / "Object" / "FactionUnit.ini")
FACTION_BUILDING = default_game_asset_path(Path("Data") / "INI" / "Object" / "FactionBuilding.ini")
UPGRADE_INI = default_game_asset_path(Path("Data") / "INI" / "Upgrade.ini")
COMMAND_BUTTON_INI = default_game_asset_path(Path("Data") / "INI" / "CommandButton.ini")
ARCHIPELAGO_INI = DATA_INI / "Archipelago.ini"
DUMP_FILE = REPO_ROOT / "Data" / "Archipelago" / "reference" / "ArchipelagoThingFactoryTemplates_filtered.txt"
ALLOWLIST_FILE = Path(__file__).resolve().parent / "archipelago_validate_allowlist.txt"

def collect_object_names(filepath: Path) -> set[str]:
    """Extract Object and ObjectReskin names from INI."""
    names: set[str] = set()
    content = filepath.read_text(encoding="utf-8", errors="replace")
    for m in re.finditer(r"^Object\s+(\w+)\s*\n", content, re.MULTILINE):
        names.add(m.group(1))
    for m in re.finditer(r"^ObjectReskin\s+(\w+)\s+\w+\s*\n", content, re.MULTILINE):
        names.add(m.group(1))
    return names



def collect_upgrade_names(filepath: Path) -> set[str]:
    """Extract Upgrade names from INI."""
    names: set[str] = set()
    content = filepath.read_text(encoding="utf-8", errors="replace")
    for m in re.finditer(r"^Upgrade\s+(\w+)\s*\n", content, re.MULTILINE):
        names.add(m.group(1))
    return names



def collect_command_names(filepath: Path) -> set[str]:
    """Extract CommandButton names from INI."""
    names: set[str] = set()
    content = filepath.read_text(encoding="utf-8", errors="replace")
    for m in re.finditer(r"^CommandButton\s+(\w+)\s*\n", content, re.MULTILINE):
        names.add(m.group(1))
    return names



def collect_allowlist(filepath: Path) -> set[str]:
    """Read allowlist of known-good templates (one per line, # = comment)."""
    names: set[str] = set()
    for line in filepath.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip().split("#")[0].strip()
        if line:
            names.add(line)
    return names



def collect_dump_templates(filepath: Path) -> set[str]:
    """Extract template names from ThingFactory dump (name\tunit|building)."""
    names: set[str] = set()
    for line in filepath.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if parts:
            names.add(parts[0].strip())
    return names



def collect_all_valid_templates() -> set[str]:
    """Collect all template names from INI files and optional dump (union of all)."""
    valid: set[str] = set()
    if UPGRADE_INI.exists():
        valid |= collect_upgrade_names(UPGRADE_INI)
    if COMMAND_BUTTON_INI.exists():
        valid |= collect_command_names(COMMAND_BUTTON_INI)
    if FACTION_UNIT.exists():
        valid |= collect_object_names(FACTION_UNIT)
    if FACTION_BUILDING.exists():
        valid |= collect_object_names(FACTION_BUILDING)
    if DUMP_FILE.exists():
        valid |= collect_dump_templates(DUMP_FILE)
    if ALLOWLIST_FILE.exists():
        valid |= collect_allowlist(ALLOWLIST_FILE)
    return valid



def parse_archipelago_templates(filepath: Path) -> set[str]:
    """Extract all template names from Archipelago.ini member lines."""
    templates: set[str] = set()
    content = filepath.read_text(encoding="utf-8", errors="replace")
    for m in re.finditer(r"^\s*(Units|Buildings|Upgrades|Commands)\s*=\s*(.+)$", content, re.MULTILINE):
        val = m.group(2).split(";")[0].strip()
        for token in re.split(r"[\s,]+", val):
            if token:
                templates.add(token)
    return templates



PREFIX_TO_FACTION = {
    "AirF": "America",
    "Lazr": "America",
    "SupW": "America",
    "Tank": "China",
    "Infa": "China",
    "Nuke": "China",
    "Chem": "GLA",
    "Toxin": "GLA",
    "Demo": "GLA",
    "Slth": "GLA",
    "AP": "APCoalition",
}


def is_template_valid(template: str, valid_bases: set[str]) -> bool:
    """Check if template exists or is a valid faction-matched general-prefixed variant (HIGH-12)."""
    if template in valid_bases:
        return True
    base, prefix = strip_known_general_prefix(template)
    if prefix and base in valid_bases:
        expected_faction = PREFIX_TO_FACTION.get(prefix.rstrip("_"))
        if expected_faction is not None and not base.startswith(expected_faction):
            return False
        return True
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Archipelago.ini templates")
    parser.add_argument(
        "--ini",
        type=Path,
        default=ARCHIPELAGO_INI,
        help="Path to Archipelago.ini to validate.",
    )
    parser.add_argument(
        "--warn-non-spawnable",
        action="store_true",
        help="Reserved for future soft warnings; denylisted templates are always errors.",
    )
    args = parser.parse_args()
    ini_path = args.ini

    if not ini_path.exists():
        print(f"ERROR: {ini_path} not found", file=sys.stderr)
        return 1

    valid = collect_all_valid_templates()
    if not valid:
        print("ERROR: No valid source template definitions could be loaded (retail INI/dump/allowlist missing).", file=sys.stderr)
        return 1
    archipelago = parse_archipelago_templates(ini_path)
    denylist = load_non_spawnable_templates()

    missing = sorted(t for t in archipelago if not is_template_valid(t, valid))
    if missing:
        print("ERROR: The following templates in Archipelago.ini are not defined in game INI files:", file=sys.stderr)
        for name in missing:
            print(f"  - {name}", file=sys.stderr)
        print("\nCheck for typos or ensure the template exists in FactionUnit.ini, FactionBuilding.ini, Upgrade.ini, or CommandButton.ini.", file=sys.stderr)
        return 1

    denylisted = sorted(t for t in archipelago if is_denied_template(t, denylist))
    if denylisted:
        print("ERROR: The following templates in Archipelago.ini are denylisted as non-spawnable or unusable:", file=sys.stderr)
        for name in denylisted:
            print(f"  - {name}", file=sys.stderr)
        print("\nRemove them from Data/Archipelago/groups.json or the display-name expansion that produced them.", file=sys.stderr)
        return 1

    print(f"OK: All {len(archipelago)} Archipelago.ini templates are defined and allowed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

