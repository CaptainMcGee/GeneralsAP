from __future__ import annotations

from typing import TYPE_CHECKING

from BaseClasses import Item, ItemClassification

from .constants import GAME_NAME, ITEM_NAMESPACE_BASE, MAIN_MAP_KEYS, MAP_SLOTS, VICTORY_MEDAL_ITEM_NAMES
from .content_framework import ECONOMY_ITEM_EFFECTS
from .production import FACTORY_ITEM, STRATEGY_ITEM, DEFENSE_ITEM, FACILITY_ITEMS
from .item_groups import ITEM_BINDINGS, FOUNDRY_EXTRA_GROUPS, MISSION_BUILDING_GROUPS, foundry_extra_item_names
from .promotions import PROMOTIONS, BY_ITEM, promotion_mode, referenced_promotion_items
from .free_upgrades import UPGRADES, BY_ITEM as UPGRADE_BY_ITEM, selected_items as selected_upgrade_items
from .optional_promotions import PROMOTIONS as OPTIONAL_PROMOTIONS, BY_ITEM as OPTIONAL_BY_ITEM, selected_items as optional_items
from .permanent_rewards import REWARD_ITEMS, TRAP_ITEMS
from .expanded_rewards import EXPANDED_REWARD_ITEMS
from .filler_rewards import FILLER_ITEMS
from .individual_unit_catalog import UNITS
from .shared_unit_catalog import UNITS as SHARED_UNITS
from .roster_catalog import CATALOG as ROSTER_CATALOG
from .reinforcements import ROWS as REINFORCEMENTS
from .mission_entries import ITEM_IDS as ENTRY_ITEM_IDS

if TYPE_CHECKING:
    from .world import GeneralsZHWorld

ITEM_ID_BASE = ITEM_NAMESPACE_BASE
VICTORY_MEDAL_ITEM_ID_OFFSET = 100

VICTORY_MEDAL_ITEM_POOL: tuple[str, ...] = tuple(
    VICTORY_MEDAL_ITEM_NAMES[map_key] for map_key in MAIN_MAP_KEYS
)

ITEM_NAME_TO_ID: dict[str, int] = {
    **ENTRY_ITEM_IDS,
    **{r['name']:r['id'] for r in REINFORCEMENTS},
    **{r['name']:r['id'] for r in (*ROSTER_CATALOG['categories'],*ROSTER_CATALOG['upgrades'])},
    "Shared Rocket Infantry": ITEM_ID_BASE + 1,
    "Shared Tanks": ITEM_ID_BASE + 2,
    "Shared Machine Gun Vehicles": ITEM_ID_BASE + 3,
    "Shared Artillery": ITEM_ID_BASE + 4,
    "Upgrade Radar": ITEM_ID_BASE + 5,
    "Progressive Starting Money": ITEM_ID_BASE + 6,
    "Progressive Production": ITEM_ID_BASE + 7,
    "Supply Cache": ITEM_ID_BASE + 8,
    **{name: ident for name, ident in (*REWARD_ITEMS.values(), *EXPANDED_REWARD_ITEMS.values(), *TRAP_ITEMS.values(), *FILLER_ITEMS.values())},
    **{row[4]: row[1] for row in UNITS},
    **{row[2]: row[1] for row in SHARED_UNITS},
    FACTORY_ITEM: ITEM_ID_BASE + 9,
    STRATEGY_ITEM: ITEM_ID_BASE + 10,
    DEFENSE_ITEM: ITEM_ID_BASE + 11,
    **{ITEM_BINDINGS[group][0]: ITEM_BINDINGS[group][1] for group in (*FOUNDRY_EXTRA_GROUPS, *MISSION_BUILDING_GROUPS)},
    **{row.item_name: row.id for row in PROMOTIONS},
    **{row.item_name: row.id for row in OPTIONAL_PROMOTIONS},
    **{row.item_name: row.id for row in UPGRADES},
    **{
        VICTORY_MEDAL_ITEM_NAMES[map_key]: ITEM_ID_BASE + VICTORY_MEDAL_ITEM_ID_OFFSET + MAP_SLOTS[map_key]
        for map_key in MAIN_MAP_KEYS
    },
}

DEFAULT_ITEM_CLASSIFICATIONS: dict[str, ItemClassification] = {
    **{name: ItemClassification.progression for name in ENTRY_ITEM_IDS},
    **{r['name']:ItemClassification.useful for r in REINFORCEMENTS},
    **{r['name']:ItemClassification.progression for r in ROSTER_CATALOG['categories']},
    **{r['name']:ItemClassification.useful for r in ROSTER_CATALOG['upgrades']},
    "Shared Rocket Infantry": ItemClassification.progression,
    "Shared Tanks": ItemClassification.progression,
    "Shared Machine Gun Vehicles": ItemClassification.progression,
    "Shared Artillery": ItemClassification.progression,
    "Upgrade Radar": ItemClassification.progression,
    "Progressive Starting Money": ItemClassification.useful,
    "Progressive Production": ItemClassification.useful,
    "Supply Cache": ItemClassification.filler,
    **{name: ItemClassification.useful for name,_ in (*REWARD_ITEMS.values(), *EXPANDED_REWARD_ITEMS.values())},
    **{name: ItemClassification.filler for name,_ in FILLER_ITEMS.values()},
    **{name: ItemClassification.trap for name,_ in TRAP_ITEMS.values()},
    **{row[4]: ItemClassification.progression for row in UNITS},
    **{row[2]: ItemClassification.progression for row in SHARED_UNITS},
    **{name: ItemClassification.progression for name in FACILITY_ITEMS},
    **{name: ItemClassification.progression for name in VICTORY_MEDAL_ITEM_POOL},
    **{ITEM_BINDINGS[group][0]: ItemClassification.progression for group in (*FOUNDRY_EXTRA_GROUPS, *MISSION_BUILDING_GROUPS)},
    **{row.item_name: ItemClassification.progression for row in PROMOTIONS},
    **{row.item_name: ItemClassification.useful for row in OPTIONAL_PROMOTIONS if not row.legacy},
    **{row.item_name: ItemClassification.useful for row in UPGRADES},
}

SKELETON_ITEM_POOL: tuple[str, ...] = (
    *VICTORY_MEDAL_ITEM_POOL,
    "Shared Rocket Infantry",
    "Shared Tanks",
    "Shared Machine Gun Vehicles",
    "Shared Artillery",
    "Upgrade Radar",
    *FACILITY_ITEMS,
    "Progressive Starting Money",
    "Progressive Production",
    "Supply Cache",
)


class GeneralsZHItem(Item):
    game = GAME_NAME


def create_item(world: GeneralsZHWorld, name: str) -> GeneralsZHItem:
    from .reward_pool import selected_policy
    policy = selected_policy(world)
    class_map = {
        'progression': ItemClassification.progression,
        'progression_deprioritized_skip_balancing': getattr(
            ItemClassification,
            'progression_deprioritized_skip_balancing',
            ItemClassification.progression,
        ),
        'useful': ItemClassification.useful,
        'trap': ItemClassification.trap,
        'filler': ItemClassification.filler,
    }
    if getattr(world, 'uses_ap_logic_v2', False):
        if name in ENTRY_ITEM_IDS:
            classification = ItemClassification.progression
        elif policy is not None:
            report = (world.planned_reward_pool_report() if hasattr(world, 'planned_reward_pool_report')
                      else world.require_reward_pool()[1])
            label = report['classifications'].get(name)
            classification = class_map[label] if label is not None else DEFAULT_ITEM_CLASSIFICATIONS[name]
        else:
            from .ap_logic_v2 import PROGRESSION_UPGRADE_NAMES
            classification = (ItemClassification.progression if name in PROGRESSION_UPGRADE_NAMES
                              else ItemClassification.useful if promotion_mode(world) == 'shuffled_optional' and name in OPTIONAL_BY_ITEM
                              else DEFAULT_ITEM_CLASSIFICATIONS[name])
        return GeneralsZHItem(name, classification, ITEM_NAME_TO_ID[name], world.player)
    classification = (ItemClassification.useful if promotion_mode(world) == 'shuffled_optional' and name in OPTIONAL_BY_ITEM
                      else DEFAULT_ITEM_CLASSIFICATIONS[name])
    if name not in ENTRY_ITEM_IDS and (hasattr(world,'scope_policy') and world.scope_policy()
            or getattr(getattr(getattr(world,'options',None),'starting_reinforcements',None),'value',0)):
        report = (world.planned_reward_pool_report() if hasattr(world, 'planned_reward_pool_report')
                  else world.require_reward_pool()[1])
        label = report['classifications'].get(name)
        classification = class_map[label] if label is not None else DEFAULT_ITEM_CLASSIFICATIONS[name]
    if policy is not None and name in {v[0] for v in REWARD_ITEMS.values()}:
        from .reward_openings import progression_families
        families = progression_families(world.require_foundry_content(), policy, world.require_supported_starters())
        if any(name == REWARD_ITEMS[key][0] for key in families):
            classification = ItemClassification.progression
    return GeneralsZHItem(
        name,
        classification,
        ITEM_NAME_TO_ID[name],
        world.player,
    )


def create_all_items(world: GeneralsZHWorld) -> None:
    from .locations import enabled_location_count_for_preset
    from .options import unlock_preset_name
    from .reward_pool import selected_policy
    if selected_policy(world) is not None:
        pool, report = world.require_reward_pool()
        prog_limits = dict(report.get('progressionCounts', {}))
        emitted_prog: dict[str, int] = {}
        created = []
        for name in pool:
            item = world.create_item(name)
            if name in prog_limits and bool(item.classification & ItemClassification.progression):
                used = emitted_prog.get(name, 0)
                if used >= prog_limits[name]:
                    item.classification = ItemClassification.useful
                else:
                    emitted_prog[name] = used + 1
            created.append(item)
        world.multiworld.itempool += created
        return

    preset = unlock_preset_name(world.options.unlock_preset)
    count = (len(MAIN_MAP_KEYS) + sum(len(c['units']) for c in world.require_foundry_content()['camps'])
             if world.uses_foundry else enabled_location_count_for_preset(preset))
    extras = foundry_extra_item_names(world.require_foundry_content()) if world.uses_foundry else ()
    mode = promotion_mode(world)
    promotions = (optional_items(world.require_supported_starters()) if world.uses_foundry and mode == 'shuffled_optional'
                  else referenced_promotion_items(world.require_foundry_content(), world.require_supported_starters())
                  if world.uses_foundry and mode == 'shuffled' else ())
    upgrades = selected_upgrade_items(world.require_supported_starters(), world.require_foundry_content()['authoredSource']) if world.uses_foundry else ()
    pool = item_pool_for_location_count(count, extras, promotions, upgrades)
    world.multiworld.itempool += [world.create_item(name) for name in pool]


def item_pool_for_location_count(location_count: int, extra_items=(), promotion_items=(), upgrade_items=()) -> list[str]:
    if type(location_count) is not int or location_count < 0:
        raise ValueError("location_count must be a non-negative integer")
    extras = list(extra_items)
    allowed = {ITEM_BINDINGS[key][0] for key in FOUNDRY_EXTRA_GROUPS}
    if len(extras) != len(set(extras)) or any(name not in allowed for name in extras):
        raise ValueError('Unknown or duplicate Foundry extra item')
    promotion_names = list(promotion_items)
    if (any(name not in OPTIONAL_BY_ITEM for name in promotion_names)
            or any(promotion_names.count(name) > len(OPTIONAL_BY_ITEM[name].sciences) for name in set(promotion_names))):
        raise ValueError('Unknown or duplicate separate promotion item')
    upgrade_names = list(upgrade_items)
    if len(upgrade_names) != len(set(upgrade_names)) or any(name not in UPGRADE_BY_ITEM for name in upgrade_names):
        raise ValueError('Unknown or duplicate free upgrade item')
    # No upgraded attacker evidence has been admitted; no new progression proof.
    pool = [*SKELETON_ITEM_POOL, *extras, *promotion_names, *upgrade_names]
    if len(pool) > location_count:
        raise ValueError(
            f"GeneralsZH needs at least {len(pool)} fillable locations for its configured "
            f"item pool; got {location_count}. Required items cannot be truncated."
        )
    pool.extend(["Supply Cache"] * (location_count - len(pool)))
    return pool


def get_filler_item_name(world: GeneralsZHWorld) -> str:
    from .reward_pool import selected_policy
    if getattr(world, 'uses_ap_logic_v2', False):
        choices = tuple(name for name, _ in FILLER_ITEMS.values())
        rng = getattr(world, 'random', None)
        return rng.choice(choices) if rng is not None else choices[0]
    if selected_policy(world) is not None:
        raise ValueError('Permanent rewards have no unbounded filler; Supply Cache is retired')
    return "Supply Cache"


def validate_item_classification_policy() -> None:
    for item_name, effect in ECONOMY_ITEM_EFFECTS.items():
        if item_name not in DEFAULT_ITEM_CLASSIFICATIONS:
            continue
        if effect.default_classification == "useful_until_mission_logic_uses_it":
            expected = ItemClassification.useful
        elif effect.default_classification == "filler":
            expected = ItemClassification.filler
        else:
            raise ValueError(f"unknown economy classification policy for {item_name}: {effect.default_classification}")
        actual = DEFAULT_ITEM_CLASSIFICATIONS[item_name]
        if actual != expected:
            raise ValueError(f"{item_name} classification drift: expected {expected}, got {actual}")
