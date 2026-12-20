#!/usr/bin/env python3
"""Optional real-Archipelago generation smoke for the materialized GeneralsZH world."""

from __future__ import annotations

import textwrap
import argparse
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
AP_WORKTREE = REPO / "build" / "archipelago" / "archipelago-worktree"


def main() -> int:
    global AP_WORKTREE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preset", choices=("default", "minimal"), default="default")
    parser.add_argument("--seed", type=int, default=12345)
    parser.add_argument("--required", action="store_true", help="Fail instead of skipping when AP is unavailable")
    parser.add_argument("--ap-root", type=Path, default=AP_WORKTREE)
    parser.add_argument("--starters", help="Explicit comma-separated runtime IDs; omitted tests export before starter resolution")
    parser.add_argument("--expect-invalid-starters", action="store_true", help="Assert generation rejects an unsupported explicit selection")
    smoke_args = parser.parse_args()
    AP_WORKTREE = smoke_args.ap_root.resolve()
    selected_starters = None if smoke_args.starters is None else tuple(int(value) for value in smoke_args.starters.split(","))
    if not AP_WORKTREE.exists():
        print(f"SKIP: materialized Archipelago worktree missing: {AP_WORKTREE}")
        return 1 if smoke_args.required else 0

    code = f"""
import logging
import random
import sys
import warnings
from argparse import Namespace
from pathlib import Path

root = Path({str(AP_WORKTREE)!r})
seed_starters = {selected_starters!r}
sys.path.insert(0, str(root))
logging.basicConfig(level=logging.CRITICAL)
warnings.filterwarnings("ignore", message="_speedups not available.*")

try:
    import schema  # noqa: F401
except ModuleNotFoundError as exc:
    print(f"SKIP: optional Archipelago dependency missing: {{exc}}")
    raise SystemExit({1 if smoke_args.required else 0})

try:
    from BaseClasses import CollectionState, MultiWorld
    from Fill import distribute_items_restrictive
    from worlds.AutoWorld import AutoWorldRegister, call_all
    from worlds.generalszh import constants, items
    from worlds.generalszh.regions import MAIN_TO_BOSS_ENTRANCE
except ModuleNotFoundError as exc:
    print(f"SKIP: optional Archipelago dependency missing: {{exc}}")
    raise SystemExit({1 if smoke_args.required else 0})
except Exception as exc:
    print(f"FAIL: GeneralsZH real Archipelago import failed: {{exc}}")
    raise SystemExit(1)

try:
    game = constants.GAME_NAME
    world_type = AutoWorldRegister.world_types[game]
    multiworld = MultiWorld(1)
    multiworld.game[1] = game
    multiworld.player_name = {{1: "Tester"}}
    multiworld.set_seed({smoke_args.seed})
    random.seed(multiworld.seed)
    multiworld.seed_name = "GeneralsAPSmoke{smoke_args.seed}"

    args = Namespace()
    for name, option in world_type.options_dataclass.type_hints.items():
        setattr(args, name, {{1: option.from_any(option.default)}})
    args.unlock_preset[1] = world_type.options_dataclass.type_hints["unlock_preset"].from_any({smoke_args.preset!r})
    args.content_mode[1] = world_type.options_dataclass.type_hints["content_mode"].from_any("development_fixture")
    multiworld.set_options(args)
    if seed_starters is not None:
        multiworld.worlds[1].configure_starter_generals(seed_starters)
    multiworld.state = CollectionState(multiworld)

    # Exercise the registered production hooks, including export without prior
    # generation. Historical aggregate payloads have a separate existing helper.
    if seed_starters is None or {smoke_args.expect_invalid_starters!r}:
        world = multiworld.worlds[1]
        diagnostic = ""
        hooks = (world.set_rules, world.fill_slot_data) if seed_starters is None else (world.generate_early, world.set_rules, world.fill_slot_data)
        for hook in hooks:
            try:
                hook()
            except ValueError as exc:
                diagnostic = str(exc)
                if seed_starters is None:
                    assert "requires an explicitly supported starter set" in str(exc), str(exc)
                    assert "generate_early must resolve" in str(exc), str(exc)
                else:
                    assert "Selected generals cannot satisfy boss cluster 0" in str(exc), str(exc)
                    assert "frontline_units" in str(exc), str(exc)
            else:
                raise AssertionError(f"Production {{hook.__name__}} accepted unsupported starters {{seed_starters}}")
        assert not multiworld.regions and not multiworld.itempool
        assert not world._rules_configured
        from worlds.generalszh.slot_data import build_testing_slot_data
        legacy = build_testing_slot_data("fixture", "Tester", "fixture", {smoke_args.preset!r})
        assert "starterGenerals" not in legacy, "Legacy helper acquired invented starters"
        print(f"PASS: production admission refused unresolved/unsupported starters={{seed_starters}}; legacy helper preserved: {{diagnostic}}")
        raise SystemExit(0)

    for step in ("generate_early", "create_regions", "create_items", "set_rules", "connect_entrances", "generate_basic", "pre_fill"):
        call_all(multiworld, step)

    medals = tuple(constants.VICTORY_MEDAL_ITEM_NAMES.values())
    medal_counts = {{name: sum(1 for item in multiworld.itempool if item.name == name) for name in medals}}
    assert all(count == 1 for count in medal_counts.values()), medal_counts
    assert "Boss General Medal" not in items.ITEM_NAME_TO_ID
    assert not any(name.endswith(" Defeated") for name in items.ITEM_NAME_TO_ID), items.ITEM_NAME_TO_ID
    assert len(multiworld.itempool) == len([loc for loc in multiworld.get_locations() if loc.item is None]), (
        len(multiworld.itempool),
        len([loc for loc in multiworld.get_locations() if loc.item is None]),
    )

    boss_location = multiworld.get_location(constants.mission_location_name("boss"), 1)
    assert boss_location.address is None
    assert boss_location.item is not None
    assert boss_location.item.name == "Victory"
    assert boss_location.item.code is None
    assert boss_location.item not in multiworld.itempool

    entrance = multiworld.get_entrance(MAIN_TO_BOSS_ENTRANCE, 1)
    empty_state = CollectionState(multiworld)
    assert not entrance.can_reach(empty_state)

    six_medal_state = CollectionState(multiworld)
    for item in [item for item in multiworld.itempool if item.name in medals[:-1]]:
        six_medal_state.collect(item, True)
    assert not entrance.can_reach(six_medal_state)

    all_medal_state = CollectionState(multiworld)
    for item in [item for item in multiworld.itempool if item.name in medals]:
        all_medal_state.collect(item, True)
    assert entrance.can_reach(all_medal_state)
    assert all_medal_state.count("Victory", 1) == 0
    assert not multiworld.completion_condition[1](all_medal_state)

    from worlds.generalszh import rules, slot_data, production
    from unittest.mock import patch
    payload = multiworld.worlds[1].fill_slot_data()
    assert payload["starterGenerals"] == sorted(seed_starters)
    try:
        multiworld.worlds[1].configure_starter_generals((8,))
    except ValueError:
        pass
    else:
        raise AssertionError("Starter scope changed after rules were installed")

    def state_with(*names):
        state = CollectionState(multiworld)
        for name in names:
            state.collect(multiworld.worlds[1].create_item(name), True)
        return state

    for name in production.FACILITY_ITEMS:
        assert sum(item.name == name for item in multiworld.itempool) == 1
        assert multiworld.worlds[1].create_item(name).advancement
    assert "Example Barracks Item" not in items.ITEM_NAME_TO_ID

    easy = multiworld.get_location(constants.cluster_location_name("tank", 0, 1), 1)
    medium = multiworld.get_location(constants.cluster_location_name("tank", 1, 1), 1)
    assert not easy.can_reach(state_with("Shared Machine Gun Vehicles")), "Vehicle item bypassed factory"
    assert not easy.can_reach(state_with(production.FACTORY_ITEM)), "Factory bypassed unit item"
    assert not easy.can_reach(state_with("Shared Machine Gun Vehicles", production.STRATEGY_ITEM)), "Wrong facility substituted for factory"
    assert easy.can_reach(state_with("Shared Machine Gun Vehicles", production.FACTORY_ITEM))
    assert medium.can_reach(state_with("Shared Rocket Infantry")), "Baseline barracks need no synthetic AP item"
    assert not medium.can_reach(state_with("Shared Tanks"))
    assert medium.can_reach(state_with("Shared Tanks", production.FACTORY_ITEM))

    # Execute the same rule on real AP locations/CollectionState, constrained to
    # one verified base-faction route. General variants are not inferred.
    original = medium.access_rule
    for faction, correct_tech, wrong_tech in (
        ("usa", production.STRATEGY_ITEM, production.DEFENSE_ITEM),
        ("china", production.DEFENSE_ITEM, production.STRATEGY_ITEM),
        ("gla", production.STRATEGY_ITEM, production.DEFENSE_ITEM),
    ):
        medium.access_rule = rules._cluster_access_rule(("siege_units",), 1, (faction,))
        assert not medium.can_reach(state_with("Shared Artillery", production.FACTORY_ITEM))
        assert not medium.can_reach(state_with("Shared Artillery", production.FACTORY_ITEM, wrong_tech)), faction
        assert medium.can_reach(state_with("Shared Artillery", production.FACTORY_ITEM, correct_tech)), faction
        medium.access_rule = rules._cluster_access_rule(("anti_vehicle",), 1, (faction,))
        assert medium.can_reach(state_with("Shared Rocket Infantry")), faction
    medium.access_rule = rules._cluster_access_rule(("anti_infantry",), 1, ("usa",))
    assert not medium.can_reach(state_with("Shared Machine Gun Vehicles", production.FACTORY_ITEM)), "USA borrowed another faction's MG vehicle"
    for general in ("unknown",):
        medium.access_rule = rules._cluster_access_rule(("anti_vehicle",), 1, production.BASE_FACTIONS, general)
        assert not medium.can_reach(state_with("Shared Rocket Infantry", "Shared Tanks", production.FACTORY_ITEM)), "Unverified general inherited base-faction proof"
    all_facilities = tuple(production.FACILITY_ITEMS)
    for starters, requirement, unit, expected in (
        ((2,), "anti_infantry", "Shared Machine Gun Vehicles", False),
        ((6,), "anti_infantry", "Shared Machine Gun Vehicles", True),
        ((8,), "frontline_units", "Shared Tanks", False),
        ((3,), "siege_units", "Shared Artillery", False),
        ((1,), "siege_units", "Shared Artillery", False),
        ((5,), "siege_units", "Shared Artillery", True),
        ((6,), "frontline_units", "Shared Tanks", True),
    ):
        medium.access_rule = rules._selected_general_access_rule((requirement,), 1, starters)
        assert medium.can_reach(state_with(unit, *all_facilities)) == expected, (starters, requirement)
    medium.access_rule = rules._selected_general_access_rule(("frontline_units", "siege_units"), 1, (2, 3))
    assert not medium.can_reach(state_with("Shared Tanks", "Shared Artillery", *all_facilities)), "Superweapons artillery borrowed Tank General's tanks"
    medium.access_rule = rules._selected_general_access_rule(("frontline_units", "siege_units"), 1, (6,))
    assert medium.can_reach(state_with("Shared Tanks", "Shared Artillery", *all_facilities))

    # Even if individual weaknesses are each available, one compatible route
    # must cover both. Restrict to verified subsets, not invented new coverage.
    with patch.dict(production.ITEM_PRODUCTION_ROUTES, {{
        "Shared Artillery": tuple(route for route in production.ITEM_PRODUCTION_ROUTES["Shared Artillery"] if route.faction == "usa"),
        "Shared Machine Gun Vehicles": tuple(route for route in production.ITEM_PRODUCTION_ROUTES["Shared Machine Gun Vehicles"] if route.faction == "china"),
    }}):
        mixed = state_with("Shared Artillery", "Shared Machine Gun Vehicles", production.FACTORY_ITEM, production.STRATEGY_ITEM)
        assert rules._cluster_access_rule(("siege_units",), 1)(mixed)
        assert rules._cluster_access_rule(("anti_infantry",), 1)(mixed)
        medium.access_rule = rules._cluster_access_rule(("siege_units", "anti_infantry"), 1)
        assert not medium.can_reach(mixed), "Cluster borrowed across incompatible routes"
    medium.access_rule = original
    for bad_requirements in ((), ("anti_vehicle", "anti_vehicle"), ("not_a_weakness",)):
        try:
            rules._cluster_access_rule(bad_requirements, 1)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Invalid rule accepted: {{bad_requirements}}")
    broken_catalog = rules.selected_testing_clusters({smoke_args.preset!r})
    broken_catalog["tank"][1]["requiredWeaknesses"] = ["anti_vehicle", "anti_vehicle"]
    with patch.object(rules, "selected_testing_clusters", return_value=broken_catalog):
        try:
            multiworld.worlds[1].set_rules()
        except ValueError:
            pass
        else:
            raise AssertionError("World installed duplicate cluster requirements")
    multiworld.worlds[1].set_rules()

    if {smoke_args.preset!r} == "default":
        import copy
        broken_payload = copy.deepcopy(payload)
        broken_payload["maps"]["tank"]["clusters"][2]["requiredWeaknesses"] = ["anti_vehicle", "anti_vehicle"]
        try:
            slot_data.validate_slot_data(broken_payload)
        except slot_data.SlotDataValidationError as exc:
            assert "duplicate weaknesses" in str(exc)
        else:
            raise AssertionError("Hard cluster accepted one weakness twice")

        targets = [multiworld.get_location(constants.cluster_location_name("tank", 2, index), 1) for index in (1, 2)]
        for first, second in (("Shared Tanks", "Shared Artillery"), ("Shared Artillery", "Shared Rocket Infantry")):
            state = CollectionState(multiworld)
            assert all(not location.can_reach(state) for location in targets)
            for facility in (production.FACTORY_ITEM, production.STRATEGY_ITEM):
                state.collect(multiworld.worlds[1].create_item(facility), True)
            state.collect(multiworld.worlds[1].create_item(first), True)
            state.collect(multiworld.worlds[1].create_item(first), True)
            for buff in ("Progressive Starting Money", "Progressive Production"):
                state.collect(multiworld.worlds[1].create_item(buff), True)
            assert all(not location.can_reach(state) for location in targets), "Duplicates/buffs replaced missing weakness"
            state.collect(multiworld.worlds[1].create_item(second), True)
            assert all(location.can_reach(state) for location in targets)
            state.collect(multiworld.worlds[1].create_item("Supply Cache"), True)
            assert all(location.can_reach(state) for location in targets), "Adding an item revoked reachability"
            replay = state.copy()
            assert all(location.can_reach(replay) for location in targets)

    all_medal_state.collect(boss_location.item, True, boss_location)
    assert multiworld.completion_condition[1](all_medal_state)

    distribute_items_restrictive(multiworld)
    call_all(multiworld, "post_fill")
    call_all(multiworld, "finalize_multiworld")
    assert multiworld.can_beat_game(), "Restrictive fill produced an unbeatable seed"
    all_items_state = multiworld.get_all_state(False)
    assert all(location.can_reach(all_items_state) for location in multiworld.get_locations()), "Unreachable location with all items"
    import json
    export_path = root.parent / "production-admission" / "{smoke_args.preset}-{smoke_args.seed}-SlotData.json"
    export_path.parent.mkdir(parents=True, exist_ok=True)
    export_path.write_text(json.dumps(multiworld.worlds[1].fill_slot_data(), sort_keys=True), encoding="utf-8")

    # Small pools used to silently drop combat unlocks. Every undersized pool must fail.
    required_count = len(items.SKELETON_ITEM_POOL)
    for count in range(required_count):
        try:
            items.item_pool_for_location_count(count)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Undersized pool silently accepted: {{count}}")
    for count in (-1, True, 15.0, "15"):
        try:
            items.item_pool_for_location_count(count)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Invalid location count accepted: {{count!r}}")
    from collections import Counter
    baseline = Counter(items.SKELETON_ITEM_POOL)
    for count in (required_count, required_count + 5):
        pool = items.item_pool_for_location_count(count)
        assert len(pool) == count
        assert Counter(pool) == baseline + Counter({{"Supply Cache": count - required_count}})
        assert pool == items.item_pool_for_location_count(count), "Pool construction is not repeatable"

    # Extra copies of one medal cannot replace a missing distinct victory prerequisite.
    for missing in medals:
        state = CollectionState(multiworld)
        for medal in medals:
            if medal != missing:
                state.collect(multiworld.worlds[1].create_item(medal), True)
                state.collect(multiworld.worlds[1].create_item(medal), True)
        assert not entrance.can_reach(state), missing
        state.collect(multiworld.worlds[1].create_item(missing), True)
        assert entrance.can_reach(state)
except Exception as exc:
    print(f"FAIL: GeneralsZH real Archipelago generation smoke failed: {{exc}}")
    raise SystemExit(1)

print("PASS: GeneralsZH {smoke_args.preset} seed {smoke_args.seed} starters={selected_starters!r}: restrictive fill, facility/tech reachability, faction/general isolation, starter serialization, pool capacity, distinct medals/weaknesses")
"""
    return subprocess.run([sys.executable, "-c", textwrap.dedent(code)], cwd=str(AP_WORKTREE)).returncode


if __name__ == "__main__":
    raise SystemExit(main())
