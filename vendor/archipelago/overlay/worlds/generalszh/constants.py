from __future__ import annotations

from copy import deepcopy

GAME_NAME = "Command & Conquer Generals: Zero Hour"
LOGIC_MODEL = "generalszh-alpha-grouped-v1"
SLOT_DATA_VERSION = 2
LOCATION_NAMESPACE_BASE = 270000000
MISSION_VICTORY_BASE = 270000000
PER_GENERAL_VICTORY_BASE = 270001000
CLUSTER_UNIT_BASE = 270010000
CAPTURED_BUILDING_BASE = 270090000
SUPPLY_PILE_BASE = 270095000
ITEM_NAMESPACE_BASE = 270100000
PAIR_CLUSTER_BASE = 270200000

CAPTURED_BUILDING_STRIDE = 500
SUPPLY_PILE_STRIDE = 500

GENERAL_KEYS: tuple[str, ...] = (
    "air_force",
    "laser",
    "superweapon",
    "tank",
    "infantry",
    "nuke",
    "toxin",
    "demolition",
    "stealth",
)

MAP_SLOTS: dict[str, int] = {
    "air_force": 0,
    "laser": 1,
    "superweapon": 2,
    "tank": 3,
    "nuke": 4,
    "stealth": 5,
    "toxin": 6,
    "boss": 7,
}

MAIN_MAP_KEYS: tuple[str, ...] = tuple(key for key in MAP_SLOTS if key != "boss")

MAP_DISPLAY_NAMES: dict[str, str] = {
    "air_force": "Air Force General",
    "laser": "Laser General",
    "superweapon": "Superweapons General",
    "tank": "Tank General",
    "nuke": "Nuke General",
    "stealth": "Stealth General",
    "toxin": "Toxin General",
    "boss": "Boss General",
}

GENERAL_DISPLAY_NAMES: dict[str, str] = {
    **{key: MAP_DISPLAY_NAMES[key] for key in MAIN_MAP_KEYS},
    "infantry": "Infantry General",
    "demolition": "Demolition General",
}

VICTORY_MEDAL_ITEM_NAMES: dict[str, str] = {
    key: f"{MAP_DISPLAY_NAMES[key]} Medal" for key in MAIN_MAP_KEYS
}


def validate_map_key(map_key: str) -> None:
    if map_key not in MAP_SLOTS:
        raise ValueError(f"Unknown GeneralsZH map key: {map_key!r}")


def validate_general_key(gen_key: str) -> int:
    if gen_key not in GENERAL_KEYS:
        raise ValueError(f"Unknown GeneralsZH general key: {gen_key!r}")
    return GENERAL_KEYS.index(gen_key)


def validate_general_index(gen_idx: int) -> str:
    if type(gen_idx) is not int or not 0 <= gen_idx < len(GENERAL_KEYS):
        raise ValueError(f"gen_idx must be 0..{len(GENERAL_KEYS) - 1}, got {gen_idx!r}")
    return GENERAL_KEYS[gen_idx]


def victory_medal_item_name(map_key: str) -> str:
    validate_map_key(map_key)
    if map_key == "boss":
        raise ValueError("Boss victory is the final goal event, not a shuffled medal item")
    return VICTORY_MEDAL_ITEM_NAMES[map_key]


def mission_victory_location_id(map_key: str) -> int:
    validate_map_key(map_key)
    return MISSION_VICTORY_BASE + MAP_SLOTS[map_key]


def per_general_victory_location_id(map_key: str, gen_idx: int) -> int:
    validate_map_key(map_key)
    if map_key == "boss":
        raise ValueError("Boss victory is shared, not per-general")
    validate_general_index(gen_idx)
    return PER_GENERAL_VICTORY_BASE + (MAP_SLOTS[map_key] * 10) + gen_idx


def per_general_victory_runtime_key(map_key: str, gen_key: str) -> str:
    validate_map_key(map_key)
    if map_key == "boss":
        raise ValueError("Boss victory is shared, not per-general")
    validate_general_key(gen_key)
    return f"mission.{map_key}.g{gen_key}.victory"


def per_general_victory_location_name(map_key: str, gen_key: str) -> str:
    validate_map_key(map_key)
    if map_key == "boss":
        raise ValueError("Boss victory is shared, not per-general")
    validate_general_key(gen_key)
    return f"Mission Victory - {MAP_DISPLAY_NAMES[map_key]} ({GENERAL_DISPLAY_NAMES[gen_key]})"


def cluster_unit_location_id(map_key: str, cluster_index: int, unit_index: int) -> int:
    validate_map_key(map_key)
    if not 0 <= cluster_index <= 99:
        raise ValueError(f"cluster_index must be 0..99, got {cluster_index!r}")
    if not 1 <= unit_index <= 99:
        raise ValueError(f"unit_index must be 1..99, got {unit_index!r}")
    return CLUSTER_UNIT_BASE + (MAP_SLOTS[map_key] * 10000) + (cluster_index * 100) + unit_index


def cluster_clear_location_id(map_key: str, cluster_index: int) -> int:
    validate_map_key(map_key)
    if type(cluster_index) is not int or not 0 <= cluster_index <= 99:
        raise ValueError(f"cluster_index must be 0..99, got {cluster_index!r}")
    return CLUSTER_UNIT_BASE + (MAP_SLOTS[map_key] * 10000) + (cluster_index * 100)


def pair_cluster_unit_location_id(gen_idx: int, map_key: str, cluster_index: int, unit_index: int) -> int:
    validate_map_key(map_key)
    if map_key == "boss":
        raise ValueError("Boss camps stay shared, not pair-specific")
    validate_general_index(gen_idx)
    if type(cluster_index) is not int or not 0 <= cluster_index <= 99:
        raise ValueError(f"cluster_index must be 0..99, got {cluster_index!r}")
    if type(unit_index) is not int or not 1 <= unit_index <= 99:
        raise ValueError(f"unit_index must be 1..99, got {unit_index!r}")
    return PAIR_CLUSTER_BASE + (gen_idx * 100000) + (MAP_SLOTS[map_key] * 10000) + (cluster_index * 100) + unit_index


def pair_cluster_clear_location_id(gen_idx: int, map_key: str, cluster_index: int) -> int:
    validate_map_key(map_key)
    if map_key == "boss":
        raise ValueError("Boss camps stay shared, not pair-specific")
    validate_general_index(gen_idx)
    if type(cluster_index) is not int or not 0 <= cluster_index <= 99:
        raise ValueError(f"cluster_index must be 0..99, got {cluster_index!r}")
    return PAIR_CLUSTER_BASE + (gen_idx * 100000) + (MAP_SLOTS[map_key] * 10000) + (cluster_index * 100)


def captured_building_location_id(map_key: str, building_index: int) -> int:
    validate_map_key(map_key)
    if not 1 <= building_index <= CAPTURED_BUILDING_STRIDE - 1:
        raise ValueError(f"building_index must be 1..{CAPTURED_BUILDING_STRIDE - 1}, got {building_index!r}")
    return CAPTURED_BUILDING_BASE + (MAP_SLOTS[map_key] * CAPTURED_BUILDING_STRIDE) + building_index


def supply_pile_location_id(map_key: str, pile_index: int, threshold_index: int) -> int:
    validate_map_key(map_key)
    if not 1 <= pile_index <= 49:
        raise ValueError(f"pile_index must be 1..49, got {pile_index!r}")
    if not 1 <= threshold_index <= 9:
        raise ValueError(f"threshold_index must be 1..9, got {threshold_index!r}")
    return SUPPLY_PILE_BASE + (MAP_SLOTS[map_key] * SUPPLY_PILE_STRIDE) + (pile_index * 10) + threshold_index


def mission_runtime_key(map_key: str) -> str:
    validate_map_key(map_key)
    return f"mission.{map_key}.victory"


def cluster_runtime_key(map_key: str, cluster_index: int, unit_index: int) -> str:
    validate_map_key(map_key)
    if not 0 <= cluster_index <= 99:
        raise ValueError(f"cluster_index must be 0..99, got {cluster_index!r}")
    if not 1 <= unit_index <= 99:
        raise ValueError(f"unit_index must be 1..99, got {unit_index!r}")
    return f"cluster.{map_key}.c{cluster_index:02d}.u{unit_index:02d}"


def cluster_clear_runtime_key(map_key: str, cluster_index: int) -> str:
    validate_map_key(map_key)
    if type(cluster_index) is not int or not 0 <= cluster_index <= 99:
        raise ValueError(f"cluster_index must be 0..99, got {cluster_index!r}")
    return f"cluster.{map_key}.c{cluster_index:02d}.clear"


def pair_cluster_unit_runtime_key(gen_key: str, map_key: str, cluster_index: int, unit_index: int) -> str:
    validate_map_key(map_key)
    if map_key == "boss":
        raise ValueError("Boss camps stay shared, not pair-specific")
    validate_general_key(gen_key)
    if type(cluster_index) is not int or not 0 <= cluster_index <= 99:
        raise ValueError(f"cluster_index must be 0..99, got {cluster_index!r}")
    if type(unit_index) is not int or not 1 <= unit_index <= 99:
        raise ValueError(f"unit_index must be 1..99, got {unit_index!r}")
    return f"cluster.{map_key}.g{gen_key}.c{cluster_index:02d}.u{unit_index:02d}"


def pair_cluster_clear_runtime_key(gen_key: str, map_key: str, cluster_index: int) -> str:
    validate_map_key(map_key)
    if map_key == "boss":
        raise ValueError("Boss camps stay shared, not pair-specific")
    validate_general_key(gen_key)
    if type(cluster_index) is not int or not 0 <= cluster_index <= 99:
        raise ValueError(f"cluster_index must be 0..99, got {cluster_index!r}")
    return f"cluster.{map_key}.g{gen_key}.c{cluster_index:02d}.clear"


def captured_building_runtime_key(map_key: str, building_index: int) -> str:
    validate_map_key(map_key)
    if not 1 <= building_index <= CAPTURED_BUILDING_STRIDE - 1:
        raise ValueError(f"building_index must be 1..{CAPTURED_BUILDING_STRIDE - 1}, got {building_index!r}")
    return f"capture.{map_key}.b{building_index:03d}"


def supply_pile_runtime_key(map_key: str, pile_index: int, threshold_index: int) -> str:
    validate_map_key(map_key)
    if not 1 <= pile_index <= 49:
        raise ValueError(f"pile_index must be 1..49, got {pile_index!r}")
    if not 1 <= threshold_index <= 9:
        raise ValueError(f"threshold_index must be 1..9, got {threshold_index!r}")
    return f"supply.{map_key}.p{pile_index:02d}.t{threshold_index:02d}"


def cluster_location_name(map_key: str, cluster_index: int, unit_index: int) -> str:
    validate_map_key(map_key)
    if not 0 <= cluster_index <= 99:
        raise ValueError(f"cluster_index must be 0..99, got {cluster_index!r}")
    if not 1 <= unit_index <= 99:
        raise ValueError(f"unit_index must be 1..99, got {unit_index!r}")
    return f"Cluster Unit - {MAP_DISPLAY_NAMES[map_key]} c{cluster_index:02d} u{unit_index:02d}"


def cluster_clear_location_name(map_key: str, cluster_index: int) -> str:
    validate_map_key(map_key)
    if type(cluster_index) is not int or not 0 <= cluster_index <= 99:
        raise ValueError(f"cluster_index must be 0..99, got {cluster_index!r}")
    return f"Cluster Clear - {MAP_DISPLAY_NAMES[map_key]} c{cluster_index:02d}"


def pair_cluster_unit_location_name(gen_key: str, map_key: str, cluster_index: int, unit_index: int) -> str:
    validate_map_key(map_key)
    if map_key == "boss":
        raise ValueError("Boss camps stay shared, not pair-specific")
    validate_general_key(gen_key)
    if type(cluster_index) is not int or not 0 <= cluster_index <= 99:
        raise ValueError(f"cluster_index must be 0..99, got {cluster_index!r}")
    if type(unit_index) is not int or not 1 <= unit_index <= 99:
        raise ValueError(f"unit_index must be 1..99, got {unit_index!r}")
    return f"Cluster Unit - {MAP_DISPLAY_NAMES[map_key]} ({GENERAL_DISPLAY_NAMES[gen_key]}) c{cluster_index:02d} u{unit_index:02d}"


def pair_cluster_clear_location_name(gen_key: str, map_key: str, cluster_index: int) -> str:
    validate_map_key(map_key)
    if map_key == "boss":
        raise ValueError("Boss camps stay shared, not pair-specific")
    validate_general_key(gen_key)
    if type(cluster_index) is not int or not 0 <= cluster_index <= 99:
        raise ValueError(f"cluster_index must be 0..99, got {cluster_index!r}")
    return f"Cluster Clear - {MAP_DISPLAY_NAMES[map_key]} ({GENERAL_DISPLAY_NAMES[gen_key]}) c{cluster_index:02d}"


def captured_building_location_name(map_key: str, building_index: int) -> str:
    validate_map_key(map_key)
    if not 1 <= building_index <= CAPTURED_BUILDING_STRIDE - 1:
        raise ValueError(f"building_index must be 1..{CAPTURED_BUILDING_STRIDE - 1}, got {building_index!r}")
    return f"Captured Building - {MAP_DISPLAY_NAMES[map_key]} b{building_index:03d}"


def supply_pile_location_name(map_key: str, pile_index: int, threshold_index: int) -> str:
    validate_map_key(map_key)
    if not 1 <= pile_index <= 49:
        raise ValueError(f"pile_index must be 1..49, got {pile_index!r}")
    if not 1 <= threshold_index <= 9:
        raise ValueError(f"threshold_index must be 1..9, got {threshold_index!r}")
    return f"Supply Pile - {MAP_DISPLAY_NAMES[map_key]} p{pile_index:02d} t{threshold_index:02d}"


def mission_location_name(map_key: str) -> str:
    validate_map_key(map_key)
    return f"Mission Victory - {MAP_DISPLAY_NAMES[map_key]}"


def build_empty_mission_gate() -> dict[str, object]:
    gate = {
        "statusModel": "hold_win_v1",
        "hold": {
            "requirements": [],
            "startingMoneyFloor": "none",
            "productionFloor": "none",
        },
        "win": {
            "requirements": [],
            "startingMoneyFloor": "none",
            "productionFloor": "none",
        },
    }
    return deepcopy(gate)


def build_slot_data_shell(
    seed_id: str,
    slot_name: str,
    session_nonce: str,
    unlock_preset: str = "default",
) -> dict[str, object]:
    maps: dict[str, object] = {}
    for map_key, map_slot in MAP_SLOTS.items():
        maps[map_key] = {
            "mapSlot": map_slot,
            "missionVictory": {
                "runtimeKey": mission_runtime_key(map_key),
                "apLocationId": mission_victory_location_id(map_key),
            },
            "missionGate": build_empty_mission_gate(),
            "clusters": [],
            "capturedBuildings": [],
            "supplyPileThresholds": [],
        }

    return {
        "version": SLOT_DATA_VERSION,
        "logicModel": LOGIC_MODEL,
        "seedId": seed_id,
        "slotName": slot_name,
        "sessionNonce": session_nonce,
        "unlockPreset": unlock_preset,
        "locationNamespaceBase": LOCATION_NAMESPACE_BASE,
        "maps": maps,
    }
