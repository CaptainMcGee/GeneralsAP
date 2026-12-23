from __future__ import annotations

from dataclasses import dataclass

from Options import Choice, DefaultOnToggle, NamedRange, PerGameCommonOptions, Range, Toggle
from .reward_options import RewardOptions


class RewardMode(Choice):
    """Existing rewards preserve older seeds; permanent rewards use bounded lasting items.

    Incomplete content or an item-count mismatch is an error, not extra cash filler.
    """
    display_name = 'Rewards'
    option_existing = 0
    option_permanent = 1
    default = 0


class MissionEntryMode(Choice):
    """Full Foundry worlds start with one playable general and compatible entry.

    Pair-specific entries need an exact meaningful item/check budget. Historical
    authored playtests and development fixtures retain their recorded semantics.
    Existing reward mode retains its old unmarked entry behavior. Permanent
    full worlds choose once among authored starts reachable with actual starting
    inventory; they never add combat items or reroll a rejected start.
    """
    display_name = 'Mission Entry Unlocks'
    option_legacy = 0
    option_shared = 1
    option_pair_specific = 2
    default = option_shared


class ContentMode(Choice):
    """Foundry uses the packaged camps. Development fixture uses the old test catalog only."""

    display_name = "Content Source"
    option_foundry = 0
    option_development_fixture = 1
    option_authored_playtest = 2
    option_entry_aware_estimate = 3
    option_combat_lab_v2 = 4
    alias_v2 = 4
    default = option_foundry


class LogicComfort(Choice):
    """Comfort margin for combat_lab_v2 tiered Hold/Win cash floors and defenses."""

    display_name = "Logic Comfort"
    option_standard = 0
    option_tight = 1
    option_comfortable = 2
    default = option_standard


class UnlockPreset(Choice):
    """Grouped alpha item preset."""

    display_name = "Unlock Preset"
    option_default = 0
    option_minimal = 1
    default = option_default


class GeneralPromotions(Choice):
    """Earn promotions normally, or receive separate promotion items from Archipelago.

    Unit unlocks never include a promotion. Earned promotion requirements stay
    unavailable to seed logic until their native rank/points can be proved.
    """

    display_name = "General's Promotions"
    option_earned = 0
    option_shuffled = 1
    option_shuffled_optional = 2
    default = option_earned


class StartingGeneral(Choice):
    """One starter for this faction. Random resolves once using the world's seeded RNG."""

    # AP reserves option_random and normally rolls its text using global RNG.
    # Keep a sentinel until generate_early can use this world's RNG instead.
    option_seeded_random = -1
    default = option_seeded_random

    @classmethod
    def from_text(cls, text: str):
        if text.lower() == "random":
            return cls(cls.option_seeded_random)
        return super().from_text(text)


class StartingGeneralUSA(StartingGeneral):
    """USA starter: Air Force, Laser, or Superweapons. Random draws once; no rerolls."""

    display_name = "Starting General (USA)"
    option_air_force = 0
    option_laser = 1
    option_superweapon = 2
    alias_airf_ = 0
    alias_lazr_ = 1
    alias_supw_ = 2


class StartingGeneralChina(StartingGeneral):
    """China starter: Tank, Infantry, or Nuke. Random draws once; no rerolls."""

    display_name = "Starting General (China)"
    option_tank = 3
    option_infantry = 4
    option_nuke = 5
    alias_tank_ = 3
    alias_infa_ = 4
    alias_nuke_ = 5


class StartingGeneralGLA(StartingGeneral):
    """GLA starter: Toxin, Demolition, or Stealth. Random draws once; no rerolls."""

    display_name = "Starting General (GLA)"
    option_toxin = 6
    option_demolition = 7
    option_stealth = 8
    alias_chem_ = 6
    alias_demo_ = 7
    alias_slth_ = 8


class GeneralRoster(Choice):
    """Play the existing one-per-faction selection, or all nine generals."""
    display_name='Playable Generals'
    option_one_per_faction=0
    option_all_nine=1
    default=0


class UpgradeUnlockMode(Choice):
    """Research unlocks shared by eligible generals, or separate for each general."""
    display_name='Research Unlocks'
    option_shared=0
    option_per_general=1
    default=0


class CampsPerMission(NamedRange):
    """Choose 6-9 placed camps per mission. Auto resolves 7 (3E/2M/2H) and scales up to 9 by budget."""
    display_name='Camps Per Mission'
    range_start=6
    range_end=9
    special_range_names={'auto':0,'authored':0}
    default=0


class PairSpecificCamps(Toggle):
    """Make non-Boss camp checks separate per playable general and opponent pairing."""
    display_name = 'Pair-Specific Camps'
    default = 0


class MedalsRequiredForBoss(Range):
    """Number of Challenge General Victory Medals required to unlock the Boss General map."""
    display_name = 'Victory Medals Required for Boss'
    range_start = 4
    range_end = 7
    default = 7


class CampCheckGranularity(Choice):
    """Whether camp checks trigger per defeated unit or once on full camp clear."""
    display_name = 'Camp Check Granularity'
    option_auto = 0
    option_per_unit = 1
    option_per_camp = 2
    default = option_auto


class TechBuildingCaptureChecks(DefaultOnToggle):
    """Include shared neutral Tech Building capture checks on each map."""
    display_name = 'Tech Building Capture Checks'
    default = 1


class PerGeneralVictories(Toggle):
    """Add additive per-general victory checks for every legal non-mirror matchup (Boss excluded)."""
    display_name = 'Per-General Mission Victories'
    default = 0


class StartingReinforcements(Choice):
    """Permanent named starting units for each selected general. Never unit unlocks.

    Native permissions and separate promotions still apply. Existing seeds are unchanged.
    """
    display_name = 'Starting Reinforcements'
    option_off = 0
    option_per_general = 1
    default = 0


class ReinforcementItemCount(NamedRange):
    """Explicit number of reinforcement rewards, within the selected roster's limits.

    All uses the full bounded catalog. This never changes itself to fit locations.
    """
    display_name = 'Reinforcement Items'
    range_start = 1
    range_end = 155
    special_range_names = {'all': 0}
    default = 0


@dataclass
class GeneralsZHOptions(RewardOptions, PerGameCommonOptions):
    mission_entry_mode: MissionEntryMode
    pair_specific_camps: PairSpecificCamps
    medals_required_for_boss: MedalsRequiredForBoss
    camp_check_granularity: CampCheckGranularity
    tech_building_capture_checks: TechBuildingCaptureChecks
    per_general_victories: PerGeneralVictories
    starting_reinforcements: StartingReinforcements
    reinforcement_item_count: ReinforcementItemCount
    general_roster: GeneralRoster
    upgrade_unlock_mode: UpgradeUnlockMode
    camps_per_mission: CampsPerMission
    reward_mode: RewardMode
    content_mode: ContentMode
    logic_comfort: LogicComfort
    unlock_preset: UnlockPreset
    general_promotions: GeneralPromotions
    starting_generals_usa: StartingGeneralUSA
    starting_generals_china: StartingGeneralChina
    starting_generals_gla: StartingGeneralGLA


def select_starter_generals(options: GeneralsZHOptions, rng, *, scope=None) -> tuple[int, ...]:
    if scope is None:
        from .roster_scope import from_options
        scope=from_options(options)
    if scope and scope['roster']=='all_nine':return tuple(range(9))
    selected = []
    for name, valid_ids in (
        ("starting_generals_usa", (0, 1, 2)),
        ("starting_generals_china", (3, 4, 5)),
        ("starting_generals_gla", (6, 7, 8)),
    ):
        value = getattr(options, name).value
        if type(value) is not int or value not in (-1, *valid_ids):
            raise ValueError(f"{name} requires a general from its own faction or random")
        selected.append(rng.choice(valid_ids) if value == -1 else value)
    return tuple(selected)


def unlock_preset_name(option: UnlockPreset) -> str:
    return option.current_key if hasattr(option, "current_key") else "default"
