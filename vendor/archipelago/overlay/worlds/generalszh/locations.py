from __future__ import annotations

from typing import TYPE_CHECKING

from BaseClasses import ItemClassification, Location

from . import items
from .constants import (
    GENERAL_KEYS,
    GAME_NAME,
    MAIN_MAP_KEYS,
    MAP_SLOTS,
    captured_building_location_id,
    captured_building_location_name,
    cluster_clear_location_id,
    cluster_clear_location_name,
    cluster_location_name,
    cluster_unit_location_id,
    mission_location_name,
    mission_victory_location_id,
    pair_cluster_clear_location_id,
    pair_cluster_clear_location_name,
    pair_cluster_unit_location_id,
    pair_cluster_unit_location_name,
    per_general_victory_location_id,
    per_general_victory_location_name,
)
from .native_mission_routes import native_general_can_enter
from .testing_catalog import all_testing_clusters, selected_testing_clusters
from .foundry_package import PACKAGED_CONTENT, reserved_locations

if TYPE_CHECKING:
    from .world import GeneralsZHWorld

MISSION_LOCATION_NAME_TO_ID: dict[str, int] = {
    mission_location_name(map_key): mission_victory_location_id(map_key)
    for map_key in MAIN_MAP_KEYS
}

PER_GENERAL_VICTORY_LOCATION_NAME_TO_ID: dict[str, int] = {
    per_general_victory_location_name(map_key, gen_key): per_general_victory_location_id(map_key, gen_idx)
    for map_key in MAIN_MAP_KEYS
    for gen_idx, gen_key in enumerate(GENERAL_KEYS)
    if native_general_can_enter(map_key, gen_key)
}

CAPTURED_BUILDING_LOCATION_NAME_TO_ID: dict[str, int] = {
    captured_building_location_name(map_key, b_idx): captured_building_location_id(map_key, b_idx)
    for map_key in MAP_SLOTS
    for b_idx in range(1, 21)
}

CLUSTER_LOCATION_NAME_TO_ID: dict[str, int] = {
    cluster_location_name(map_key, int(cluster["clusterIndex"]), int(unit["unitIndex"])): cluster_unit_location_id(
        map_key,
        int(cluster["clusterIndex"]),
        int(unit["unitIndex"]),
    )
    for map_key, clusters in all_testing_clusters().items()
    for cluster in clusters
    for unit in cluster["units"]
}

LOCATION_NAME_TO_ID: dict[str, int] = {
    **MISSION_LOCATION_NAME_TO_ID,
    **PER_GENERAL_VICTORY_LOCATION_NAME_TO_ID,
    **CAPTURED_BUILDING_LOCATION_NAME_TO_ID,
    **CLUSTER_LOCATION_NAME_TO_ID,
    **reserved_locations(PACKAGED_CONTENT),
}


def pair_specific_camps_enabled(world: GeneralsZHWorld) -> bool:
    opts = getattr(world, "options", None)
    return bool(getattr(getattr(opts, "pair_specific_camps", None), "value", 0))


def resolved_camp_check_granularity(world: GeneralsZHWorld) -> str:
    opts = getattr(world, "options", None)
    val = getattr(getattr(opts, "camp_check_granularity", None), "value", 0)
    if val == 1 or val == "per_unit":
        return "per_unit"
    if val == 2 or val == "per_camp":
        return "per_camp"
    if val not in (0, "auto"):
        raise ValueError(f"Unknown camp_check_granularity value: {val!r}")
    return "per_camp" if pair_specific_camps_enabled(world) else "per_unit"


def tech_building_checks_enabled(world: GeneralsZHWorld) -> bool:
    opts = getattr(world, "options", None)
    return bool(getattr(getattr(opts, "tech_building_capture_checks", None), "value", 1))


def per_general_victories_enabled(world: GeneralsZHWorld) -> bool:
    opts = getattr(world, "options", None)
    return bool(getattr(getattr(opts, "per_general_victories", None), "value", 0))


def _tech_building_index(tb: dict) -> int:
    if "buildingIndex" in tb:
        return int(tb["buildingIndex"])
    if "buildingKey" in tb:
        return int(str(tb["buildingKey"]).removeprefix("b"))
    raise ValueError(f"Tech building entry missing buildingIndex/buildingKey: {tb!r}")


class GeneralsZHLocation(Location):
    game = GAME_NAME


def create_mission_locations(world: GeneralsZHWorld) -> None:
    per_gen = getattr(world, "uses_foundry", False) and per_general_victories_enabled(world)
    starters = world.require_supported_starters() if per_gen else ()
    for map_key in MAP_SLOTS:
        region = world.get_region(region_name_for_map(map_key))
        name = mission_location_name(map_key)
        if map_key == "boss":
            location = GeneralsZHLocation(world.player, name, None, region)
            location.place_locked_item(
                items.GeneralsZHItem("Victory", ItemClassification.progression, None, world.player)
            )
            region.locations.append(location)
        else:
            region.add_locations({name: MISSION_LOCATION_NAME_TO_ID[name]}, GeneralsZHLocation)
            if per_gen:
                for gen_idx in starters:
                    gen_key = GENERAL_KEYS[gen_idx]
                    if not native_general_can_enter(map_key, gen_key):
                        continue
                    pg_name = per_general_victory_location_name(map_key, gen_key)
                    pg_id = per_general_victory_location_id(map_key, gen_idx)
                    if LOCATION_NAME_TO_ID.get(pg_name) != pg_id:
                        raise ValueError("Per-general victory was not registered before AP loaded: " + pg_name)
                    region.add_locations({pg_name: pg_id}, GeneralsZHLocation)


def create_cluster_locations(world: GeneralsZHWorld) -> None:
    from .options import unlock_preset_name

    if world.uses_foundry:
        bundle = world.require_foundry_content()
        granularity = resolved_camp_check_granularity(world)
        pair_specific = pair_specific_camps_enabled(world)
        starters = world.require_supported_starters() if pair_specific else ()
        for camp in bundle["camps"]:
            map_key = camp["mapKey"]
            c_idx = int(camp["clusterKey"][1:])
            region = world.get_region(region_name_for_map(map_key))
            if pair_specific and map_key != "boss":
                for gen_idx in starters:
                    gen_key = GENERAL_KEYS[gen_idx]
                    if not native_general_can_enter(map_key, gen_key):
                        continue
                    if granularity == "per_camp":
                        name = pair_cluster_clear_location_name(gen_key, map_key, c_idx)
                        loc_id = pair_cluster_clear_location_id(gen_idx, map_key, c_idx)
                        if LOCATION_NAME_TO_ID.get(name) != loc_id:
                            raise ValueError("Foundry pair-camp clear was not registered before AP loaded: " + name)
                        region.add_locations({name: loc_id}, GeneralsZHLocation)
                    else:
                        for root in camp["units"]:
                            u_idx = int(root["unitKey"][1:])
                            name = pair_cluster_unit_location_name(gen_key, map_key, c_idx, u_idx)
                            loc_id = pair_cluster_unit_location_id(gen_idx, map_key, c_idx, u_idx)
                            if LOCATION_NAME_TO_ID.get(name) != loc_id:
                                raise ValueError("Foundry pair-unit was not registered before AP loaded: " + name)
                            region.add_locations({name: loc_id}, GeneralsZHLocation)
            else:
                if granularity == "per_camp":
                    name = cluster_clear_location_name(map_key, c_idx)
                    loc_id = cluster_clear_location_id(map_key, c_idx)
                    if LOCATION_NAME_TO_ID.get(name) != loc_id:
                        raise ValueError("Foundry camp clear was not registered before AP loaded: " + name)
                    region.add_locations({name: loc_id}, GeneralsZHLocation)
                else:
                    for root in camp["units"]:
                        name = cluster_location_name(map_key, c_idx, int(root["unitKey"][1:]))
                        if LOCATION_NAME_TO_ID.get(name) != root["apLocationId"]:
                            raise ValueError("Foundry root was not registered before AP loaded: " + name)
                        region.add_locations({name: root["apLocationId"]}, GeneralsZHLocation)
        if tech_building_checks_enabled(world):
            for tb in bundle.get("techBuildings", ()):
                map_key = tb["mapKey"]
                if map_key == "boss":
                    continue
                b_idx = _tech_building_index(tb)
                name = captured_building_location_name(map_key, b_idx)
                loc_id = captured_building_location_id(map_key, b_idx)
                if LOCATION_NAME_TO_ID.get(name) != loc_id:
                    raise ValueError("Tech building check was not registered before AP loaded: " + name)
                world.get_region(region_name_for_map(map_key)).add_locations({name: loc_id}, GeneralsZHLocation)
        return
    preset = unlock_preset_name(world.options.unlock_preset)
    for map_key, clusters in selected_testing_clusters(preset).items():
        region = world.get_region(region_name_for_map(map_key))
        for cluster in clusters:
            for unit in cluster["units"]:
                name = cluster_location_name(map_key, int(cluster["clusterIndex"]), int(unit["unitIndex"]))
                region.add_locations({name: LOCATION_NAME_TO_ID[name]}, GeneralsZHLocation)


def create_mission_events(world: GeneralsZHWorld) -> None:
    # Main challenge medals are shuffled AP items. Boss mission victory owns the locked final Victory item.
    return None


def region_name_for_map(map_key: str) -> str:
    return f"GeneralsZH {map_key}"


def enabled_location_count_for_preset(unlock_preset: str) -> int:
    cluster_units = sum(
        len(cluster["units"])
        for clusters in selected_testing_clusters(unlock_preset).values()
        for cluster in clusters
    )
    fillable_mission_locations = len(MAP_SLOTS) - 1  # Boss mission victory has a locked Victory item.
    return fillable_mission_locations + cluster_units


def selected_cluster_location_names(unlock_preset: str) -> list[str]:
    names: list[str] = []
    for map_key, clusters in selected_testing_clusters(unlock_preset).items():
        for cluster in clusters:
            for unit in cluster["units"]:
                names.append(cluster_location_name(map_key, int(cluster["clusterIndex"]), int(unit["unitIndex"])))
    return names
