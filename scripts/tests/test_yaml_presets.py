"""Unit tests for GeneralsAPBridge curated YAML presets & poolOverflowWarning checker."""
from __future__ import annotations

import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
BRIDGE_DLL = REPO_ROOT / "tools" / "bridge" / "GeneralsAPBridge" / "bin" / "Release" / "net8.0" / "GeneralsAPBridge.dll"
DOTNET_EXE = Path(r"C:\Program Files\dotnet\dotnet.exe")
BUNDLE_PATH = REPO_ROOT / "vendor" / "archipelago" / "overlay" / "worlds" / "generalszh" / "data" / "foundry-content.json"

sys.path.insert(0, str(REPO_ROOT / "scripts"))


def _run_bridge(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(DOTNET_EXE), str(BRIDGE_DLL), *args],
        capture_output=True,
        text=True,
        timeout=30,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


@unittest.skipUnless(BRIDGE_DLL.is_file() and DOTNET_EXE.is_file(), "Built GeneralsAPBridge.dll and dotnet required")
class YamlPresetsTests(unittest.TestCase):
    def test_list_presets_json_and_zero_overflow(self) -> None:
        res = _run_bridge("--list-presets", "--json")
        self.assertEqual(res.returncode, 0, res.stderr)
        presets = json.loads(res.stdout)
        ids = [p["id"] for p in presets]
        self.assertEqual(ids, ["casual-3gen", "standard-7camp", "all9-pair-chaos", "boss-rush"])
        for p in presets:
            self.assertIs(p["estimate"]["poolOverflowWarning"], False, f"Preset {p['id']} unexpectedly overflows: {p['estimate']}")

    def test_generate_and_check_all_presets_plus_overflow_detection(self) -> None:
        with tempfile.TemporaryDirectory(prefix="generalsap_yaml_") as tmp:
            root = Path(tmp)
            for pid in ("casual-3gen", "standard-7camp", "all9-pair-chaos", "boss-rush"):
                ypath = root / f"{pid}.yaml"
                gen = _run_bridge("--generate-yaml", pid, "--player", "TestPlayer", "--out", str(ypath))
                self.assertEqual(gen.returncode, 0, gen.stdout + gen.stderr)
                chk = _run_bridge("--check-yaml", str(ypath))
                self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)
                self.assertIn("OK:", chk.stdout)

                # Validate against Python ap_logic_v2.plan_pool_v2 in an isolated subprocess
                # so BaseClasses stubs never pollute sibling tests during unittest discover.
                probe = subprocess.run(
                    [
                        sys.executable,
                        "-c",
                        (
                            "import json, random, sys; from pathlib import Path; "
                            f"sys.path.insert(0, {str(REPO_ROOT / 'scripts')!r}); "
                            "import ap_headless_fixture as f; f._install_archipelago_import_stubs(); "
                            "from worlds.generalszh import ap_logic_v2 as lv2, roster_scope; "
                            "from worlds.generalszh.expanded_rewards import ExpandedRewardPolicy; "
                            "from worlds.generalszh.permanent_rewards import RewardPolicy; "
                            "from worlds.generalszh.roster_catalog import CATALOG; "
                            f"bundle = json.loads(Path({str(BUNDLE_PATH)!r}).read_text(encoding='utf-8')); "
                            "opts = {}; "
                            f"lines = Path({str(ypath)!r}).read_text(encoding='utf-8').splitlines();\n"
                            "for line in lines:\n"
                            "    if line.startswith('  ') and ':' in line:\n"
                            "        k, v = line.strip().split(':', 1)\n"
                            "        opts[k.strip()] = v.strip()\n"
                            "starters = tuple(range(9)) if opts['general_roster'] == 'all_nine' else (0, 3, 6)\n"
                            "init_cash = 5000 if opts['initial_cash'] == 'world_default' else int(opts['initial_cash'])\n"
                            "camps = int(opts['camps_per_mission'])\n"
                            "pair = opts['pair_specific_camps'] == 'true'\n"
                            "pgv = opts['per_general_victories'] == 'true'\n"
                            "sc = roster_scope.validate(dict(schemaVersion=1, roster=opts['general_roster'], "
                            "units=opts['unit_unlock_mode'], upgrades=opts['upgrade_unlock_mode'], "
                            "campsPerMission=camps, catalogHash=CATALOG['catalogHash']))\n"
                            "pol = RewardPolicy(unit_unlock_mode=opts['unit_unlock_mode'], initial_cash=init_cash, trap_percent=int(opts['trap_percent']))\n"
                            "entry_pol = {'schemaVersion': 1, 'mode': opts['mission_entry_mode'], 'startingGeneral': 0, 'startingOpponent': 'laser', 'enabledGenerals': list(starters)}\n"
                            "scaled = lv2.scale_bundle_to_pool_v2(bundle, pol, starters, opts['general_promotions'], "
                            "scope_policy=sc, entry_policy=entry_pol, comfort=opts['logic_comfort'], expanded_policy=ExpandedRewardPolicy(), "
                            "camps_per_mission=camps, camp_check_granularity=opts['camp_check_granularity'], pair_specific_camps=pair, "
                            "tech_building_checks_enabled=True, per_general_victories_enabled=pgv, rng=random.Random(42))\n"
                            "_, rep = lv2.plan_pool_v2(scaled, pol, starters, opts['general_promotions'], "
                            "scope_policy=sc, entry_policy=entry_pol, comfort=opts['logic_comfort'], expanded_policy=ExpandedRewardPolicy(), "
                            "camp_check_granularity=opts['camp_check_granularity'], pair_specific_camps=pair, "
                            "tech_building_checks_enabled=True, per_general_victories_enabled=pgv, rng=random.Random(42))\n"
                            "print(json.dumps({'overflow': rep['poolOverflowWarning'], 'warnings': rep['warnings']}))\n"
                        ),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=30,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                self.assertEqual(probe.returncode, 0, probe.stdout + probe.stderr)
                parsed = json.loads(probe.stdout.strip().splitlines()[-1])
                self.assertIs(parsed["overflow"], False, f"Python plan_pool_v2 overflowed on {pid}: {parsed['warnings']}")

            # Negative control: intentionally overflowing YAML must exit 2 and report poolOverflowWarning
            bad_yaml = root / "overflow.yaml"
            bad_yaml.write_text(
                'name: OverflowTest\n'
                'game: "Command & Conquer Generals: Zero Hour"\n'
                'Command & Conquer Generals: Zero Hour:\n'
                '  content_mode: combat_lab_v2\n'
                '  reward_mode: permanent\n'
                '  general_roster: all_nine\n'
                '  camps_per_mission: 6\n'
                '  camp_check_granularity: per_camp\n'
                '  tech_building_capture_checks: false\n'
                '  pair_specific_camps: false\n'
                '  per_general_victories: false\n'
                '  mission_entry_mode: pair_specific\n'
                '  unit_unlock_mode: individual_general\n'
                '  upgrade_unlock_mode: per_general\n'
                '  general_promotions: shuffled_optional\n'
                '  initial_cash: 3000\n'
                '  trap_percent: 10\n',
                encoding="utf-8",
            )
            bad = _run_bridge("--check-yaml", str(bad_yaml))
            self.assertEqual(bad.returncode, 2, bad.stdout + bad.stderr)
            self.assertIn("poolOverflowWarning", bad.stdout)


if __name__ == "__main__":
    unittest.main()
