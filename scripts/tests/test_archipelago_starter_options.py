#!/usr/bin/env python3
"""Real AP YAML, seeded starter selection, full generation and multidata contracts."""
from __future__ import annotations

import copy
import argparse
import json
import logging
import os
import random
import sys
import tempfile
import warnings
import zipfile
import zlib
from argparse import Namespace
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
AP_ROOT = REPO / "build/archipelago/archipelago-worktree"
OUTPUT_ROOT = REPO / "build/archipelago/production-admission"


def main() -> int:
    global AP_ROOT, OUTPUT_ROOT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ap-root', type=Path, default=AP_ROOT)
    parser.add_argument('--output-root', type=Path, default=OUTPUT_ROOT)
    parsed = parser.parse_args()
    AP_ROOT = parsed.ap_root.resolve()
    OUTPUT_ROOT = parsed.output_root.resolve()
    if not AP_ROOT.is_dir():
        raise RuntimeError("Materialize AP and run with the AP smoke venv first")
    os.environ["SKIP_REQUIREMENTS_UPDATE"] = "1"
    os.chdir(AP_ROOT)
    sys.path.insert(0, str(AP_ROOT))
    warnings.filterwarnings("ignore", message="_speedups not available.*")
    logging.basicConfig(level=logging.CRITICAL)
    import yaml
    import Generate
    import Main
    from BaseClasses import MultiWorld, PlandoOptions
    from Utils import restricted_loads
    from worlds.generalszh import options, production
    from worlds.generalszh.constants import GAME_NAME

    names = ("starting_generals_usa", "starting_generals_china", "starting_generals_gla")
    classes = (options.StartingGeneralUSA, options.StartingGeneralChina, options.StartingGeneralGLA)
    prefixes = (("AirF_", "Lazr_", "SupW_"), ("Tank_", "Infa_", "Nuke_"), ("Chem_", "Demo_", "Slth_"))
    for faction, option in enumerate(classes):
        for offset, prefix in enumerate(prefixes[faction]):
            runtime_id = faction * 3 + offset
            parsed = option.from_any(prefix)
            assert parsed.value == runtime_id
            assert production.GENERAL_WITNESS_ITEMS[production.GENERAL_KEYS[runtime_id]][0] == prefix
            assert option.from_any(production.GENERAL_KEYS[runtime_id]).value == runtime_id
        for invalid in ("Toxin_", "unknown", True, 99, (faction * 3 + 3) % 9):
            try:
                option.from_any(invalid)
            except (KeyError, ValueError):
                pass
            else:
                raise AssertionError(f"Invalid/cross-faction starter accepted: {option.__name__} {invalid!r}")
        before = random.getstate()
        assert option.from_any("random").value == -1
        assert option.from_any(option.default).value == -1
        assert before == random.getstate(), "Parsing consumed global RNG"

    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    run_root = Path(tempfile.mkdtemp(prefix="yaml-starters-", dir=OUTPUT_ROOT))

    def yaml_args(label, seed, preset="default", selections=None):
        folder = run_root / label
        players = folder / "players"
        players.mkdir(parents=True)
        game_options = {"unlock_preset": preset, "content_mode": "development_fixture"}
        if selections is not None:
            game_options.update(zip(names, selections))
        (players / "Tester.yaml").write_text(yaml.safe_dump({
            "name": "Tester", "game": GAME_NAME, GAME_NAME: game_options,
        }), encoding="utf-8")
        args = Namespace(
            seed=seed, race=False, weights_file_path="", meta_file_path="",
            player_files_path=str(players), sameoptions=False, multi=1,
            plando=PlandoOptions(0), outputpath=str(folder / "output"),
            spoiler=0, csv_output=False, skip_output=False, spoiler_only=False,
            skip_prog_balancing=False,
        )
        return Generate.main(args)

    def make_world(args, seed):
        multiworld = MultiWorld(1)
        multiworld.set_seed(seed, False, str(args.outputname))
        multiworld.game = args.game.copy()
        multiworld.player_name = args.name.copy()
        multiworld.set_options(copy.deepcopy(args))
        return multiworld.worlds[1]

    def resolve(world):
        try:
            world.generate_early()
            return True
        except ValueError as exc:
            assert "Selected generals cannot satisfy" in str(exc), str(exc)
            assert "boss cluster 0" in str(exc), str(exc)
            return False

    def check_selection(args, seed):
        world = make_world(args, seed)
        before = world.random.getstate()
        predicted_rng = random.Random()
        predicted_rng.setstate(before)
        predicted = options.select_starter_generals(world.options, predicted_rng)
        valid = resolve(world)
        assert world.starter_generals == predicted
        assert world.random.getstate() == predicted_rng.getstate(), "Selection rerolled or consumed extra RNG"
        assert all(index // 3 == faction for faction, index in enumerate(predicted))
        after = world.random.getstate()
        assert resolve(world) == valid
        assert world.starter_generals == predicted and world.random.getstate() == after
        try:
            world.configure_starter_generals((2, 5, 6))
        except ValueError:
            pass
        else:
            raise AssertionError("Resolved selection can be replaced")
        if valid:
            for _ in range(2):
                assert world.fill_slot_data()["starterGenerals"] == list(predicted)
        else:
            for hook in (world.set_rules, world.fill_slot_data):
                try:
                    hook()
                except ValueError as exc:
                    assert "Selected generals cannot satisfy" in str(exc)
                else:
                    raise AssertionError("Rejected selection reached rules/export")
        assert world.random.getstate() == after, "Export consumed starter RNG"
        # A second world must reproduce selection despite unrelated global RNG calls.
        random.seed(999)
        for _ in range(19):
            random.random()
        second = make_world(args, seed)
        assert resolve(second) == valid
        assert second.starter_generals == predicted
        return predicted, valid

    def generate(label, args, seed, expected, valid):
        try:
            multiworld = Main.main(args, seed, baked_server_options={"hint_cost": 10})
        except ValueError as exc:
            assert not valid and "Selected generals cannot satisfy" in str(exc), str(exc)
            assert not list(Path(args.outputpath).glob("*.zip")), "Rejected generation emitted a seed archive"
            print(f"PASS: real YAML/Main generation {label} refused {expected}: {exc}")
            return None
        assert valid, "Unsupported selection survived full generation"
        assert multiworld.can_beat_game()
        assert multiworld.worlds[1].starter_generals == expected
        archives = list(Path(args.outputpath).glob("*.zip"))
        assert len(archives) == 1, archives
        with zipfile.ZipFile(archives[0]) as archive:
            filenames = [name for name in archive.namelist() if name.endswith(".archipelago")]
            assert len(filenames) == 1
            packed = archive.read(filenames[0])
        assert packed[0] == 3
        data = restricted_loads(zlib.decompress(packed[1:]))
        # AP's multidata serializer converts sequences to tuples; network JSON
        # restores arrays, which is the bridge's actual input representation.
        payload = json.loads(json.dumps(data["slot_data"][1]))
        assert payload["starterGenerals"] == list(expected)
        assert payload == multiworld.worlds[1].fill_slot_data()
        destination = OUTPUT_ROOT / f"yaml-{label}-SlotData.json"
        destination.write_text(json.dumps(payload, sort_keys=True), encoding="utf-8")
        print(f"PASS: real YAML/Main generation/export {label}: {expected}")
        return payload

    for seed in (3, 12345, 54321):
        args, rolled_seed = yaml_args(f"default-{seed}", seed)
        assert all(getattr(args, name)[1].value == -1 for name in names)
        expected, valid = check_selection(args, rolled_seed)
        if seed == 3:
            assert expected == (1, 4, 8) and not valid, "Random-failure regression case changed"
        generate(f"default-{seed}", args, rolled_seed, expected, valid)

    args, seed = yaml_args("explicit", 12345, selections=("SupW_", "Nuke_", "Chem_"))
    expected, valid = check_selection(args, seed)
    assert expected == (2, 5, 6) and valid
    generate("explicit", args, seed, expected, valid)

    args, seed = yaml_args("invalid", 12345, selections=("superweapon", "infantry", "stealth"))
    expected, valid = check_selection(args, seed)
    assert expected == (2, 4, 8) and not valid
    generate("invalid", args, seed, expected, valid)

    args, seed = yaml_args("minimal", 12345, preset="minimal")
    expected, valid = check_selection(args, seed)
    assert valid
    generate("minimal", args, seed, expected, valid)

    # Mixed explicit/random uses RNG only for the random faction.
    args, seed = yaml_args("mixed", 54321, selections=("laser", "random", "toxin"))
    expected, valid = check_selection(args, seed)
    assert expected[0] == 1 and expected[2] == 6 and valid

    # R2-R4 option classes validate expected defaults/ranges/aliases cleanly.
    assert options.PairSpecificCamps.from_any(False).value == 0
    assert options.PairSpecificCamps.from_any(True).value == 1
    assert options.MedalsRequiredForBoss.from_any(4).value == 4
    assert options.MedalsRequiredForBoss.from_any(7).value == 7
    assert options.CampCheckGranularity.from_any("auto").value == 0
    assert options.CampCheckGranularity.from_any("per_unit").value == 1
    assert options.CampCheckGranularity.from_any("per_camp").value == 2
    assert options.TechBuildingCaptureChecks.from_any(True).value == 1
    assert options.PerGeneralVictories.from_any(False).value == 0
    assert options.CampsPerMission.from_any("auto").value == 0
    print("PASS: all nine aliases/IDs, per-world RNG, mixed choices, no reroll, immutable export")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
