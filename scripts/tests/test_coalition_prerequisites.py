#!/usr/bin/env python3
"""Regression test: every Coalition buildable's unit/building prerequisites are satisfied.

Parses retail INIZH.big + generated Coalition INIs + ProductionPrerequisite.cpp
and asserts:
1. Zero unmapped unit/building prerequisite tokens across all AP_Coalition* CommandSets.
2. All 6 previously blocked Coalition buildings from the live Boss sweep pass:
   AmericaSupplyCenter, ChinaSupplyCenter, ChinaGattlingCannon,
   Lazr_AmericaPatriotBattery, SupW_AmericaParticleCannonUplink,
   Nuke_ChinaNuclearMissileLauncher.
3. Fake* decoy buildings never match Coalition equivalence prefixes.
4. Retail faction gating remains guarded by isCoalitionPlayer(player).
"""

from __future__ import annotations

import pathlib
import re
import struct
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
INIZH_BIG = REPO_ROOT / "build" / "headless-fixture" / "runtime" / "INIZH.big"
INI_ROOT = (
    REPO_ROOT
    / "Data"
    / "Archipelago"
    / "runtime_profiles"
    / "archipelago-current"
    / "Data"
    / "INI"
)
PREREQ_CPP = (
    REPO_ROOT
    / "GeneralsMD"
    / "Code"
    / "GameEngine"
    / "Source"
    / "Common"
    / "RTS"
    / "ProductionPrerequisite.cpp"
)

PREVIOUSLY_BLOCKED_BUILDINGS = (
    "AmericaSupplyCenter",
    "ChinaSupplyCenter",
    "ChinaGattlingCannon",
    "Lazr_AmericaPatriotBattery",
    "SupW_AmericaParticleCannonUplink",
    "Nuke_ChinaNuclearMissileLauncher",
)


def _read_big_entries(big_path: pathlib.Path) -> tuple[dict[str, tuple[int, int]], bytes]:
    data = big_path.read_bytes()
    if data[:4] not in (b"BIGF", b"BIG4"):
        raise ValueError(f"Unexpected BIG magic in {big_path}: {data[:4]!r}")
    _, num_files, _ = struct.unpack(">III", data[4:16])
    entries: dict[str, tuple[int, int]] = {}
    pos = 16
    for _ in range(num_files):
        off, sz = struct.unpack(">II", data[pos : pos + 8])
        pos += 8
        end = data.index(b"\x00", pos)
        name = data[pos:end].decode("latin1").lower()
        pos = end + 1
        entries[name] = (off, sz)
    return entries, data


def _decode_big_entry(data: bytes, entries: dict[str, tuple[int, int]], key: str) -> str:
    off, sz = entries[key.lower()]
    return data[off : off + sz].decode("latin1").replace("\r\n", "\n").replace("\r", "\n")


def _parse_cpp_equivalences(src: str) -> tuple[list[str], dict[str, list[str]]]:
    pm = re.search(r"kPrefixes\[\]\s*=\s*\{(.*?)\};", src, re.S)
    assert pm, "kPrefixes array not found in ProductionPrerequisite.cpp"
    prefixes = re.findall(r'"([^"]+)"', pm.group(1))

    arrays: dict[str, list[str]] = {}
    for am in re.finditer(r"static const char\* const (k[A-Za-z0-9_]+)\[\]\s*=\s*\{(.*?)\};", src, re.S):
        arrays[am.group(1)] = re.findall(r'"([^"]+)"', am.group(2))

    fm = re.search(r"kCoalitionFamilies\[\]\s*=\s*\{(.*?)\};", src, re.S)
    assert fm, "kCoalitionFamilies array not found in ProductionPrerequisite.cpp"
    families: dict[str, list[str]] = {}
    for em in re.finditer(r'\{\s*"([^"]+)"\s*,\s*(k[A-Za-z0-9_]+)\s*\}', fm.group(1)):
        base, arr_name = em.group(1), em.group(2)
        assert arr_name in arrays, f"Missing equivalent array {arr_name} for {base}"
        families[base] = arrays[arr_name]
    return prefixes, families


def _matches_family(token: str, base: str, prefixes: list[str]) -> bool:
    tl = token.lower()
    bl = base.lower()
    if tl == bl:
        return True
    return any(tl == (p.lower() + bl) for p in prefixes)


class TestCoalitionPrerequisites(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not INIZH_BIG.is_file():
            raise unittest.SkipTest(f"Missing retail INIZH.big at {INIZH_BIG}")
        cls.prereq_src = PREREQ_CPP.read_text(encoding="utf-8")
        cls.prefixes, cls.families = _parse_cpp_equivalences(cls.prereq_src)

        entries, raw = _read_big_entries(INIZH_BIG)
        cb_text = _decode_big_entry(raw, entries, r"Data\INI\CommandButton.ini")
        cb_text += "\n" + (INI_ROOT / "CommandButton" / "zz_APCoalitionCommandButtons.ini").read_text(encoding="utf-8")
        cs_text = (INI_ROOT / "CommandSet" / "zz_APCoalitionCommandSets.ini").read_text(encoding="utf-8")
        obj_texts = [
            _decode_big_entry(raw, entries, k)
            for k in sorted(entries)
            if k.startswith("data\\ini\\object\\") and k.endswith(".ini")
        ]
        obj_texts.append((INI_ROOT / "Object" / "zz_APCoalitionObjects.ini").read_text(encoding="utf-8"))

        cb_obj: dict[str, str] = {}
        for m in re.finditer(r"^\s*CommandButton\s+([A-Za-z0-9_]+)\s*$(.*?)^\s*End\b", cb_text, re.M | re.S | re.I):
            om = re.search(r"^\s*Object\s*=\s*([A-Za-z0-9_]+)", m.group(2), re.M | re.I)
            if om:
                cb_obj[m.group(1).lower()] = om.group(1)

        cls.built_objs: set[str] = set()
        for m in re.finditer(r"^\s*CommandSet\s+(AP_Coalition[A-Za-z0-9_]*)\s*$(.*?)^\s*End\b", cs_text, re.M | re.S | re.I):
            for bm in re.finditer(r"^\s*\d+\s*=\s*([A-Za-z0-9_]+)", m.group(2), re.M):
                target = cb_obj.get(bm.group(1).lower())
                if target:
                    cls.built_objs.add(target)

        cls.built_lower = {x.lower() for x in cls.built_objs}
        cls.obj_info: dict[str, tuple[str, list[str], str]] = {}
        for text in obj_texts:
            for m in re.finditer(r"^Object\s+([A-Za-z0-9_]+)(?:\s|;|$)(.*?)^End\b", text, re.M | re.S | re.I):
                name, body = m.group(1), m.group(2)
                prereqs: list[str] = []
                for pm in re.finditer(r"^\s*Prerequisites\s*$(.*?)^\s*End\b", body, re.M | re.S | re.I):
                    for om in re.finditer(r"^\s*Object\s*=\s*([^\n;]+)", pm.group(1), re.M | re.I):
                        prereqs.append(om.group(1).strip())
                km = re.search(r"^\s*KindOf\s*=\s*([^\n;]+)", body, re.M | re.I)
                cls.obj_info[name.lower()] = (name, prereqs, km.group(1).strip() if km else "")

    def _is_token_satisfied(self, token: str) -> bool:
        if token.lower() in self.built_lower:
            return True
        _, _, kindof = self.obj_info.get(token.lower(), ("", [], ""))
        if "COMMANDCENTER" in kindof.upper():
            return True
        for base, eqs in self.families.items():
            if _matches_family(token, base, self.prefixes):
                return any(eq.lower() in self.built_lower for eq in eqs)
        return False

    def test_gated_strictly_to_coalition_player(self) -> None:
        self.assertIn("TheArchipelagoState->isCoalitionPlayer(player)", self.prereq_src)

    def test_fake_decoy_prefixes_never_match(self) -> None:
        for base in self.families:
            self.assertFalse(_matches_family("Fake" + base, base, self.prefixes))
            self.assertFalse(_matches_family("Fake_" + base, base, self.prefixes))

    def test_all_coalition_buildables_have_covered_prerequisites(self) -> None:
        self.assertGreaterEqual(len(self.built_objs), 90)
        uncovered: list[tuple[str, str]] = []
        for obj in sorted(self.built_objs):
            self.assertIn(obj.lower(), self.obj_info, f"Missing object definition for {obj}")
            _, prereqs, _ = self.obj_info[obj.lower()]
            for group in prereqs:
                tokens = [t for t in group.split() if t.upper() != "OR"]
                if not all(self._is_token_satisfied(tok) for tok in tokens):
                    for tok in tokens:
                        if not self._is_token_satisfied(tok):
                            uncovered.append((obj, tok))
        self.assertEqual(uncovered, [], f"Uncovered Coalition prerequisites: {uncovered}")

    def test_all_six_previously_blocked_buildings_pass(self) -> None:
        for bldg in PREVIOUSLY_BLOCKED_BUILDINGS:
            self.assertIn(bldg.lower(), self.obj_info, f"Missing {bldg}")
            _, prereqs, _ = self.obj_info[bldg.lower()]
            for group in prereqs:
                tokens = [t for t in group.split() if t.upper() != "OR"]
                self.assertTrue(
                    all(self._is_token_satisfied(tok) for tok in tokens),
                    f"{bldg} still blocked by prerequisite group: {group}",
                )


if __name__ == "__main__":
    unittest.main()
