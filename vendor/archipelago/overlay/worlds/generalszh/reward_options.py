"""Actual AP options for the permanent-reward policy; no runtime fallbacks."""
from dataclasses import dataclass, fields
from Options import Choice, DefaultOnToggle, NamedRange, OptionSet, Range
from .permanent_rewards import RewardPolicy, MAX_OPENING_CASH, NORMAL_NATIVE_OPENING


class UnitUnlockMode(Choice):
    """Unlock categories, individual equivalent units, or individual units per general.

    Buildings, technology, upgrades and separate native promotions still apply.
    """
    display_name = 'Unit Unlocks'
    option_grouped = 0
    option_individual_shared = 1
    option_individual_general = 2
    option_grouped_per_general = 3
    default = 0


class InitialCash(NamedRange):
    """Money at a fresh mission start, before Starting Money rewards.

    Native keeps the mission's normal start. A lower custom start needs a
    supported opening or enough required money rewards; it is not free income.
    """
    display_name = 'Initial Mission Money'
    range_start = 1000
    range_end = 10000
    special_range_names = {'native': -1, 'world_default': -2}
    default = -2


class StartingMoneyEnabled(DefaultOnToggle):
    """Include permanent Starting Money rewards, including their immediate increase."""
    display_name = 'Starting Money Rewards'


class ProductionEnabled(DefaultOnToggle):
    """Used by fixed historical playtests. New full-world seeds pause production-speed rewards."""
    display_name = 'Production Rewards'


class RepairsEnabled(DefaultOnToggle):
    """Legacy setting retained for old policies. New pools never place Building Repairs."""
    display_name = 'Building Repair Rewards'


class DiscountEnabled(DefaultOnToggle):
    """Include this category's combat-unit discounts. Buildings and collectors are unchanged."""
    display_name = 'Unit Discount Rewards'


class InfantryDiscountEnabled(DiscountEnabled):
    display_name = 'Infantry Discount Rewards'


class VehicleDiscountEnabled(DiscountEnabled):
    """Used by fixed historical playtests. New full-world seeds use native vehicle prices."""
    display_name = 'Vehicle Discount Rewards'


class AircraftDiscountEnabled(DiscountEnabled):
    display_name = 'Aircraft Discount Rewards'


class CaptureEnabled(DefaultOnToggle):
    """Include shorter ordinary infantry captures; Capture Building is still needed."""
    display_name = 'Capture Training Rewards'


def bounded(name, label, low, high, default, description):
    return type(name, (Range,), {'__module__': __name__, '__doc__': description,
                'display_name': label, 'range_start': low, 'range_end': high, 'default': default})


StartingMoneyStep = bounded('StartingMoneyStep', 'Money Per Starting Money Item', 250, 1000, 500,
    'Permanent extra starting money per item; each received increase also pays once in the current mission.')
class StartingMoneyCap(NamedRange):
    """Maximum bonus above starting cash. The full-world default fills the gap to $15,000 total.

    At a $5,000 opening, up to $10,000 in bonuses fits. Normal native starts at $13,000.
    """
    display_name = 'Maximum Extra Starting Money'
    range_start = 2000
    range_end = MAX_OPENING_CASH - InitialCash.range_start
    special_range_names = {'world_default': -1}
    default = -1


class SupplyYieldStep(Choice):
    """Extra percent on ordinary delivered cargo per income item."""
    display_name = 'Supply Income Percent Per Item'
    option_5 = 5
    option_10 = 10
    option_15 = 15
    default = 5


class SupplyYieldCap(Choice):
    """Maximum extra supply income. Zero removes Supply Income items from this seed."""
    display_name = 'Maximum Extra Supply Income Percent'
    option_0 = 0
    option_5 = 5
    option_10 = 10
    option_15 = 15
    option_20 = 20
    option_25 = 25
    option_30 = 30
    default = 30


SupplyReserveStep = bounded('SupplyReserveStep', 'Home Supply Boxes Per Reserve Item', 20, 80, 40,
    'Boxes added to the designated home pile per item. Each collected box is worth $75 before bonuses.')
SupplyReserveCap = bounded('SupplyReserveCap', 'Maximum Extra Home Supply Boxes', 0, 160, 80,
    'Total additional home stock. Zero removes Supply Reserve items. The last item adds only the remaining boxes.')


ProductionStep = bounded('ProductionStep', 'Production Bonus Per Item (%)', 10, 25, 25,
    'Additive production speed bonus per item; +25% means 1.25x speed, not 25% shorter time.')
ProductionCap = bounded('ProductionCap', 'Maximum Production Bonus (%)', 50, 150, 100,
    'Total AP speed bonus; +100% means 2x. Native factory, general and power effects remain.')
RepairsStep = bounded('RepairsStep', 'Repair Speed Bonus Per Item (%)', 5, 10, 10,
    'Extra building repair speed per item while a normal builder repairs it.')
RepairsCap = bounded('RepairsCap', 'Maximum Repair Speed Bonus (%)', 25, 50, 50,
    'Maximum additive repair bonus; +50% means 1.5x normal builder repair speed.')
DiscountStep = bounded('DiscountStep', 'Unit Discount Per Item (%)', 2, 5, 5,
    'Percentage points off the native general price, separately for each enabled combat-unit category.')
DiscountCap = bounded('DiscountCap', 'Maximum Unit Discount (%)', 5, 10, 10,
    'Maximum discount within each category. Passengers, addons, buildings and collectors receive no extra discount.')
CaptureStep = bounded('CaptureStep', 'Capture Time Reduction Per Item (%)', 5, 10, 5,
    'Percentage points removed from ordinary infantry capture preparation time.')
CaptureCap = bounded('CaptureCap', 'Maximum Capture Time Reduction (%)', 20, 25, 20,
    'Maximum time reduction. Does not affect Black Lotus, Laser Lock or other abilities.')
TrapPercent = bounded('TrapPercent', 'Traps (%)', 0, 10, 0,
    'Share of reward slots left after required items. Never replaces required rewards; zero disables traps.')
TrapDelayMin = bounded('TrapDelayMin', 'Shortest Trap Delay (Minutes)', 5, 15, 5,
    'Shortest active-gameplay wait before each trap. Pauses, menus and loading do not count.')
TrapDelayMax = bounded('TrapDelayMax', 'Longest Trap Delay (Minutes)', 5, 15, 15,
    'Longest active-gameplay wait; cannot be less than the shortest delay.')
TrapDuration = bounded('TrapDuration', 'Trap Duration (Seconds)', 15, 45, 30,
    'Active gameplay duration of one temporary effect. Effects never overlap.')
ProductionTrapSlowdown = bounded('ProductionTrapSlowdown', 'Production Trap Slowdown (%)', 10, 25, 25,
    'Temporary production speed reduction; production continues and paid queues are not canceled.')


class TrapTypes(OptionSet):
    """Temporary Production Delay and/or Radar Interference; no army destruction or lost unlocks."""
    display_name = 'Trap Types'
    valid_keys = {'production_delay', 'radar_interference'}
    default = frozenset(valid_keys)


class ExtraStartingBuilderCap(Range):
    """Maximum extra starting Dozer/Worker copies (+1 builder per copy, cap +2)."""
    display_name = 'Extra Starting Dozer / Worker Cap'
    range_start = 0
    range_end = 2
    default = 2


class SecondaryIncomeBoostCap(Choice):
    """Maximum bonus percent to Oil Derrick, Drop Zone, Hacker, and Black Market income (+10% per item)."""
    display_name = 'Secondary Income Boost Cap (%)'
    option_0 = 0
    option_10 = 10
    option_20 = 20
    option_30 = 30
    default = 30


class CooldownReductionCap(Choice):
    """Maximum Superweapon & General Power cooldown reduction (-5% per item)."""
    display_name = 'Superweapon & Power Cooldown Reduction Cap (%)'
    option_0 = 0
    option_5 = 5
    option_10 = 10
    option_15 = 15
    option_20 = 20
    default = 20


@dataclass
class RewardOptions:
    unit_unlock_mode: UnitUnlockMode
    initial_cash: InitialCash
    starting_money_enabled: StartingMoneyEnabled
    starting_money_step: StartingMoneyStep
    starting_money_cap: StartingMoneyCap
    supply_yield_step: SupplyYieldStep
    supply_yield_cap: SupplyYieldCap
    supply_reserve_step: SupplyReserveStep
    supply_reserve_cap: SupplyReserveCap
    production_enabled: ProductionEnabled
    production_step: ProductionStep
    production_cap: ProductionCap
    repairs_enabled: RepairsEnabled
    repairs_step: RepairsStep
    repairs_cap: RepairsCap
    infantry_discount_enabled: InfantryDiscountEnabled
    vehicle_discount_enabled: VehicleDiscountEnabled
    aircraft_discount_enabled: AircraftDiscountEnabled
    discount_step: DiscountStep
    discount_cap: DiscountCap
    capture_enabled: CaptureEnabled
    capture_step: CaptureStep
    capture_cap: CaptureCap
    extra_starting_builder_cap: ExtraStartingBuilderCap
    secondary_income_boost_cap: SecondaryIncomeBoostCap
    cooldown_reduction_cap: CooldownReductionCap
    trap_percent: TrapPercent
    trap_delay_min_minutes: TrapDelayMin
    trap_delay_max_minutes: TrapDelayMax
    trap_duration_seconds: TrapDuration
    production_trap_slowdown: ProductionTrapSlowdown
    trap_types: TrapTypes


_EXPANDED_OPTION_FIELDS = frozenset({
    'extra_starting_builder_cap',
    'secondary_income_boost_cap',
    'cooldown_reduction_cap',
})


def policy_from_options(options, *, full_world=False):
    defaults = RewardPolicy()
    values = {}
    for field in fields(RewardOptions):
        if field.name in _EXPANDED_OPTION_FIELDS:
            continue
        option = getattr(options, field.name, None)
        value = getattr(option, 'value', getattr(defaults, field.name))
        if field.name == 'starting_money_cap' and value == -1:
            if not full_world:
                value = defaults.starting_money_cap
        elif field.name == 'initial_cash' and value == -2:
            value = 5000 if full_world else defaults.initial_cash
        elif field.name == 'unit_unlock_mode':
            value = {0: 'grouped', 1: 'individual_shared', 2: 'individual_general',3:'grouped_per_general'}.get(value, value)
        elif field.name.endswith('_enabled'):
            if type(value) is int and value in (0, 1):
                value = bool(value)
        elif field.name == 'trap_types':
            value = tuple(sorted(value))
        values[field.name] = value
    native = full_world and values['initial_cash'] == -1
    if full_world:
        base = NORMAL_NATIVE_OPENING if native else values['initial_cash']
        room = MAX_OPENING_CASH - base
        if values['starting_money_cap'] == -1 or not hasattr(options, 'starting_money_cap'):
            values['starting_money_cap'] = room
        elif values['starting_money_cap'] > room:
            raise ValueError(f'Starting money is capped at ${MAX_OPENING_CASH:,} total. '
                             f'With a ${base:,} opening, starting_money_cap must be at most ${room:,}.')
    return RewardPolicy(**values, supply_economy_enabled=full_world, supply_economy_version=2 if full_world else 1,
                        capped_native_opening=native)
