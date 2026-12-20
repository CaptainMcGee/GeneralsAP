#!/usr/bin/env python3
"""Read-only qualification of production witnesses against installed retail INIs.

No archive extraction, game execution, or raw retail content is written.
"""

import argparse
import hashlib
import importlib.util
import re
import sys
from pathlib import Path

from wnd_workbench import parse_big_index

REPO = Path(__file__).resolve().parents[1]
ARCHIVE_HASHES = {
    "INIZH.big": "1a6d41a7a2cb31e67ad2f868aca9264ad069c275e0074f8a0d970a336071e9a0",
    "PatchINI.big": "16028d315c8c4d279beed15f1836a8998ff5c9a4d0d621d4a3d37213a0d9fe62",
}


def verify(game_root: Path) -> int:
    path = REPO / "vendor/archipelago/overlay/worlds/generalszh/production.py"
    spec = importlib.util.spec_from_file_location("general_production_under_test", path)
    production = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = production
    spec.loader.exec_module(production)
    texts = {}
    for filename, digest in ARCHIVE_HASHES.items():
        archive = game_root / filename
        raw = archive.read_bytes()
        assert hashlib.sha256(raw).hexdigest() == digest, f"Unqualified retail archive: {archive}"
        for name, offset, size in parse_big_index(archive):
            if "/object/" in name.lower() or name.lower() in ("data/ini/commandset.ini", "data/ini/commandbutton.ini"):
                texts[name.lower()] = raw[offset:offset + size].decode("cp1252")
    objects = {}
    for path, text in texts.items():
        if "/object/" not in path:
            continue
        for match in re.finditer(r"^(Object|ObjectReskin)\s+(\w+)([^\n]*)\n(.*?)^End\s*$", text, re.M | re.S):
            objects[match[2]] = (match[1], match[4])
    sets = dict(re.findall(r"^CommandSet\s+(\w+)\s*\n(.*?)^End\s*$", texts["data/ini/commandset.ini"], re.M | re.S))
    buttons = dict(re.findall(r"^CommandButton\s+(\w+)\s*\n(.*?)^End\s*$", texts["data/ini/commandbutton.ini"], re.M | re.S))
    count = 0
    for routes in production.ITEM_PRODUCTION_ROUTES.values():
        for route in routes:
            if route.general is None:
                continue
            kind, body = objects[route.template]
            assert kind == "Object", f"Inherited witness needs explicit qualification: {route.template}"
            prereq = re.search(r"^\s*Prerequisites\s*\n(.*?)^\s*End\s*$", body, re.M | re.S)
            prereq_body = prereq[1] if prereq else ""
            required = re.findall(r"^\s*Object\s*=\s*(\w+)", prereq_body, re.M)
            assert set(required) | {route.facilities[0]} == set(route.facilities), route.template
            assert not re.search(r"^\s*Science\s*=", prereq_body, re.M), route.template
            producer = objects[route.facilities[0]][1]
            command_set = re.search(r"^  CommandSet\s*=\s*(\w+)", producer, re.M)[1]
            commands = re.findall(r"^\s*\d+\s*=\s*(\w+)", sets[command_set], re.M)
            buildable = set()
            for command in commands:
                button = buttons.get(command, "")
                target = re.search(r"^\s*Object\s*=\s*(\w+)", button, re.M)
                if target and re.search(r"^\s*Command\s*=\s*UNIT_BUILD\s*$", button, re.M):
                    buildable.add(target[1])
            assert route.template in buildable, (route.template, command_set)
            count += 1
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-root", type=Path, required=True)
    args = parser.parse_args()
    count = verify(args.game_root)
    print(f"PASS: {count} general-specific witnesses; pinned retail menus and prerequisites; no game launch")
