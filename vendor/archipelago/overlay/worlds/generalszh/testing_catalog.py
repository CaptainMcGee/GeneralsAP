from __future__ import annotations

"""Temporary alpha fixture catalog for AP plumbing tests.

This module is intentionally not the final weakness/capability model. It keeps
current seeds logically fillable while Logic Foundry and the Weakness App are
still contract-only. Future production logic should replace this seam with
author-edited capability-source and mission-gate data.
"""

from copy import deepcopy
from typing import Any

from .constants import MAP_SLOTS

ClusterDef = dict[str, Any]

TIER_SCALING: dict[str, dict[str, float | int]] = {
    "easy": {"hpMult": 1.0, "dmgMult": 1.0, "veterancyRank": 1},
    "medium": {"hpMult": 2.0, "dmgMult": 1.25, "veterancyRank": 2},
    "hard": {"hpMult": 3.0, "dmgMult": 1.5, "veterancyRank": 3},
}

WEAKNESS_TO_ITEMS: dict[str, tuple[str, ...]] = {
    "anti_infantry": ("Shared Machine Gun Vehicles",),
    "anti_vehicle": ("Shared Rocket Infantry", "Shared Tanks"),
    "siege_units": ("Shared Artillery",),
    "frontline_units": ("Shared Tanks",),
    "detectors": ("Upgrade Radar",),
    "anti_air": ("Shared Rocket Infantry", "Shared Machine Gun Vehicles"),
}

ALLOWED_WEAKNESSES: tuple[str, ...] = tuple(WEAKNESS_TO_ITEMS)
ALLOWED_TIERS: tuple[str, ...] = ("easy", "medium", "hard")
ALLOWED_CLUSTER_CLASSES: tuple[str, ...] = (
    "infantry_swarm",
    "vehicle_pack",
    "armor",
    "fort",
    "artillery",
)
ALLOWED_MISSION_GATES: tuple[str, ...] = ("none", "hold", "win")


def _unit(unit_index: int, template: str, display_name: str) -> dict[str, Any]:
    return {
        "unitIndex": unit_index,
        "defenderTemplate": template,
        "displayName": display_name,
    }


def _cluster(
    cluster_index: int,
    label: str,
    tier: str,
    cluster_class: str,
    requirements: tuple[str, ...],
    yellow_requirement: str | None,
    required_mission_gate: str,
    x: float,
    y: float,
    radius: float,
    units: tuple[dict[str, Any], ...],
) -> ClusterDef:
    return {
        "clusterIndex": cluster_index,
        "label": label,
        "tier": tier,
        "clusterClass": cluster_class,
        "requiredWeaknesses": list(requirements),
        "yellowRequirement": yellow_requirement,
        "requiredMissionGate": required_mission_gate,
        "center": {"x": x, "y": y, "radius": radius},
        "units": [deepcopy(unit) for unit in units],
    }


MAP_CLUSTER_CENTERS: dict[str, tuple[tuple[float, float, float], ...]] = {
    # Terrain-audited dry-land, cliff-free centers from scripts/ap_logic_v2/generate_8map_placements.mjs
    # (radii <= SPAWN_RADIUS=157.5 except verified superweapon c02).
    "air_force": (
        (1898.0, 418.0, 150.0),   # af_ranger_patrol_e1
        (1098.0, 1138.0, 150.0),  # af_md_humvee_m1
        (1738.0, 1058.0, 155.0),  # af_comanche_avenger_h1
    ),
    "laser": (
        (1418.0, 418.0, 150.0),   # lz_ranger_post_e1
        (1860.0, 340.0, 150.0),   # lz_crusader_column_m1 (mid-map dry land, north of Patriot wall)
        (2338.0, 1018.0, 155.0),  # lz_crusader_drone_h1
    ),
    # Terrain-audited dry-land, cliff-free centers on GC_SuperWeaponsGeneral (2490x2990, waterBarrierY=1340).
    "superweapon": (
        (1600.0, 1200.0, 150.0),  # sw_ranger_guard_e1
        (2100.0, 820.0, 150.0),   # sw_md_checkpoint_e2 (medium slot)
        (1080.0, 1485.0, 160.0),  # verified dry-land island ridge across waterBarrierY=1340
    ),
    # Preserved authored Tank placements in (easy, medium, hard) order.
    "tank": (
        (820.0, 1360.0, 150.0),   # tank_red_guard_easy
        (1380.6, 791.4, 150.0),   # rocket_tank_hold_medium
        (2000.0, 2100.0, 155.0),  # tank_emperor_helix_hard
    ),
    "nuke": (
        (298.0, 1738.0, 150.0),   # nk_redguard_post_e1
        (258.0, 2378.0, 150.0),   # nk_battlemaster_m1
        (738.0, 3218.0, 155.0),   # nk_overlord_helix_h1
    ),
    "stealth": (
        (2658.0, 1898.0, 150.0),  # st_rebel_ambush_e1
        (1938.0, 1378.0, 150.0),  # st_quad_rpg_m1
        (1738.0, 1858.0, 155.0),  # st_buggy_quad_h1
    ),
    "toxin": (
        (178.0, 1258.0, 150.0),   # tx_rebel_patrol_e1
        (1180.0, 380.0, 150.0),   # tx_scorpion_rocket_m1 (mid-map dry land, west of canyon/Arms Dealer)
        (738.0, 1378.0, 155.0),   # tx_marauder_anthrax_h1
    ),
    # Single default-catalog Boss cluster (preserves 51 default / 35 minimal location contract).
    "boss": (
        (418.0, 1938.0, 155.0),   # bs_paladin_helix_h1 (x <= 1900 dry land)
    ),
}


def _main_map_clusters(map_key: str, map_slot: int) -> list[ClusterDef]:
    x_offset = float(map_slot * 90)
    y_offset = float(map_slot * 55)
    centers = MAP_CLUSTER_CENTERS.get(
        map_key,
        (
            (900.0 + x_offset, 1200.0 + y_offset, 150.0),
            (1400.0 + x_offset, 1600.0 + y_offset, 175.0),
            (1900.0 + x_offset, 2100.0 + y_offset, 210.0),
        ),
    )
    return [
        _cluster(
            0,
            "Infantry Screen",
            "easy",
            "infantry_swarm",
            ("anti_infantry",),
            "frontline_units",
            "none",
            centers[0][0],
            centers[0][1],
            centers[0][2],
            (
                _unit(1, "GLAInfantryAngryMobNexus", "Angry Mob"),
                _unit(2, "GLAInfantryWorker", "Worker"),
            ),
        ),
        _cluster(
            1,
            "Armor Pocket",
            "medium",
            "armor",
            ("anti_vehicle",),
            "frontline_units",
            "hold",
            centers[1][0],
            centers[1][1],
            centers[1][2],
            (
                _unit(1, "GLATankScorpion", "Scorpion"),
                _unit(2, "GLAVehicleQuadCannon", "Quad Cannon"),
            ),
        ),
        _cluster(
            2,
            "Fortified Push",
            "hard",
            "fort",
            ("anti_vehicle", "siege_units"),
            None,
            "win",
            centers[2][0],
            centers[2][1],
            centers[2][2],
            (
                _unit(1, "ChinaTankOverlord", "Overlord"),
                _unit(2, "AmericaVehicleTomahawk", "Tomahawk"),
            ),
        ),
    ]


def _boss_clusters() -> list[ClusterDef]:
    center = MAP_CLUSTER_CENTERS["boss"][0]
    return [
        _cluster(
            0,
            "Boss Perimeter",
            "hard",
            "fort",
            ("frontline_units", "siege_units"),
            None,
            "win",
            center[0],
            center[1],
            center[2],
            (
                _unit(1, "AmericaTankPaladin", "Paladin"),
                _unit(2, "ChinaVehicleNukeLauncher", "Nuke Cannon"),
            ),
        )
    ]


def all_testing_clusters() -> dict[str, list[ClusterDef]]:
    catalog: dict[str, list[ClusterDef]] = {}
    for map_key, map_slot in MAP_SLOTS.items():
        catalog[map_key] = _boss_clusters() if map_key == "boss" else _main_map_clusters(map_key, map_slot)
    return catalog


def selected_testing_clusters(unlock_preset: str = "default") -> dict[str, list[ClusterDef]]:
    allowed_tiers = {"easy", "medium"} if unlock_preset == "minimal" else {"easy", "medium", "hard"}
    selected: dict[str, list[ClusterDef]] = {}
    for map_key, clusters in all_testing_clusters().items():
        selected[map_key] = [
            deepcopy(cluster)
            for cluster in clusters
            if cluster["tier"] in allowed_tiers
        ]
    return selected
