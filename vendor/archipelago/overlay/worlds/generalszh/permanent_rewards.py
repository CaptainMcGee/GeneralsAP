"""Bounded new-seed rewards, kept separate from legacy cash/filler semantics."""
from dataclasses import asdict, dataclass, fields, replace
from collections import Counter
from typing import Mapping

MODEL = 'generalszh-foundry-permanent-rewards-v1'
SCHEMA_VERSION = 1
MAX_OPENING_CASH = 15000
STANDARD_STARTING_MONEY_CAP = MAX_OPENING_CASH - 5000
NORMAL_NATIVE_OPENING = 13000
SUPPLY_ECONOMY_MODEL = 'generalszh-foundry-supply-economy-v1'
SUPPLY_ECONOMY = {'schemaVersion': 1, 'id': 'supply-economy-v1',
                  'yieldStepPercent': 10, 'yieldCopies': 2, 'reserveBoxes': 40, 'reserveCopies': 2}
SUPPLY_TUNING = ('supply_yield_step', 'supply_yield_cap', 'supply_reserve_step', 'supply_reserve_cap')
REWARD_ITEMS = {
    'starting_money': ('Progressive Starting Money', 270100006),
    'production': ('Progressive Production', 270100007),
    'repairs': ('Building Repairs', 270100400),
    'infantry_discount': ('Infantry Discount', 270100401),
    'vehicle_discount': ('Vehicle Discount', 270100402),
    'aircraft_discount': ('Aircraft Discount', 270100403),
    'capture': ('Capture Training', 270100404),
    'supply_yield': ('Progressive Supply Income', 270100407),
    'supply_reserve': ('Progressive Supply Reserve', 270100408),
}
# Old policies/receipts still decode and apply; only new pool construction retires these.
RETIRED_REWARD_FAMILIES = frozenset({'repairs'})
PAUSED_REWARD_FAMILIES = ('production', 'vehicle_discount')
TRAP_ITEMS = {'production_delay': ('Production Delay Trap', 270100405),
              'radar_interference': ('Radar Interference Trap', 270100406)}


@dataclass(frozen=True)
class RewardPolicy:
    schema_version: int = SCHEMA_VERSION
    unit_unlock_mode: str = 'grouped'
    initial_cash: int = -1  # -1 means the verified native mission opening.
    starting_money_enabled: bool = True
    starting_money_step: int = 500
    starting_money_cap: int = 4000
    production_enabled: bool = True
    production_step: int = 25
    production_cap: int = 100  # Bonus percent: 100 means 2x final speed.
    repairs_enabled: bool = True
    repairs_step: int = 10
    repairs_cap: int = 50
    infantry_discount_enabled: bool = True
    vehicle_discount_enabled: bool = True
    aircraft_discount_enabled: bool = True
    discount_step: int = 5
    discount_cap: int = 10
    capture_enabled: bool = True
    capture_step: int = 5
    capture_cap: int = 20  # Time reduction, not a speed multiplier.
    trap_percent: int = 0
    trap_delay_min_minutes: int = 5
    trap_delay_max_minutes: int = 15
    trap_duration_seconds: int = 30
    production_trap_slowdown: int = 25
    trap_types: tuple[str, ...] = ('production_delay', 'radar_interference')
    supply_economy_enabled: bool = False
    supply_economy_version: int = 1
    supply_yield_step: int = 5
    supply_yield_cap: int = 30
    supply_reserve_step: int = 40
    supply_reserve_cap: int = 80
    capped_native_opening: bool = False

    def __post_init__(self):
        for name in ('starting_money_enabled', 'production_enabled', 'repairs_enabled',
                     'infantry_discount_enabled', 'vehicle_discount_enabled',
                     'aircraft_discount_enabled', 'capture_enabled', 'supply_economy_enabled', 'capped_native_opening'):
            if type(getattr(self, name)) is not bool:
                raise ValueError(f'{name} must be a boolean')
        integer(self.supply_economy_version, 'supply_economy_version', 1, 2)
        if self.supply_economy_version == 2:
            if not self.supply_economy_enabled:
                raise ValueError('Configurable supply economy requires the version 2 policy')
            integer(self.supply_yield_step, 'supply_yield_step', 5, 15)
            integer(self.supply_yield_cap, 'supply_yield_cap', 0, 30)
            if self.supply_yield_step % 5 or self.supply_yield_cap % 5:
                raise ValueError('Supply income step and cap must be multiples of 5 percent')
            integer(self.supply_reserve_step, 'supply_reserve_step', 20, 80)
            integer(self.supply_reserve_cap, 'supply_reserve_cap', 0, 160)
        elif any(type(getattr(self, key)) is not int or getattr(self, key) != getattr(type(self), key)
                 for key in SUPPLY_TUNING):
            raise ValueError('Custom supply settings require a version 2 supply economy')
        if self.capped_native_opening and (self.supply_economy_version != 2 or self.initial_cash != -1
                                          or self.starting_money_cap > MAX_OPENING_CASH - NORMAL_NATIVE_OPENING):
            raise ValueError('Capped native opening requires a native base and at most $2,000 of rewards')
        # Previously exported policies may have a larger bonus. New seed limits
        # are applied when resolving the YAML base and cap together.
        money_limit = 30000 if self.supply_economy_version == 2 else (12000 if self.supply_economy_enabled else 6000)
        for name, low, high in (
            ('schema_version', 1, 1), ('starting_money_step', 250, 1000),
            ('starting_money_cap', 2000, money_limit), ('production_step', 10, 25),
            ('production_cap', 50, 150), ('repairs_step', 5, 10), ('repairs_cap', 25, 50),
            ('discount_step', 2, 5), ('discount_cap', 5, 10), ('capture_step', 5, 10),
            ('capture_cap', 20, 25), ('trap_percent', 0, 10),
            ('trap_delay_min_minutes', 5, 15), ('trap_delay_max_minutes', 5, 15),
            ('trap_duration_seconds', 15, 45), ('production_trap_slowdown', 10, 25)):
            integer(getattr(self, name), name, low, high)
        if self.initial_cash != -1:
            integer(self.initial_cash, 'initial_cash', 1000, 10000)
        elif type(self.initial_cash) is not int:
            raise ValueError('initial_cash must be native (-1) or an integer')
        if self.unit_unlock_mode not in ('grouped', 'individual_shared', 'individual_general','grouped_per_general'):
            raise ValueError('Unknown unit unlock mode')
        if self.trap_delay_min_minutes > self.trap_delay_max_minutes:
            raise ValueError('Minimum trap delay exceeds maximum')
        if (not isinstance(self.trap_types, tuple) or self.trap_percent > 0 and not self.trap_types
                or any(not isinstance(name, str) for name in self.trap_types)
                or len(set(self.trap_types)) != len(self.trap_types)
                or any(name not in TRAP_ITEMS for name in self.trap_types)):
            raise ValueError('Unknown, empty or duplicate trap types')

    def to_dict(self):
        result = {**asdict(self), 'trap_types': list(self.trap_types)}
        if not self.capped_native_opening:
            del result['capped_native_opening']
        if self.supply_economy_version == 1:
            for key in ('supply_economy_version', *SUPPLY_TUNING):
                del result[key]
        if not self.supply_economy_enabled:
            del result['supply_economy_enabled']
        return result

    @classmethod
    def from_dict(cls, value):
        all_fields = {f.name for f in fields(cls)} - {'capped_native_opening'}
        archived = all_fields.difference(SUPPLY_TUNING, {'supply_economy_version'})
        if not isinstance(value, dict) or set(value) not in (all_fields, all_fields | {'capped_native_opening'},
                                                            archived, archived - {'supply_economy_enabled'}):
            raise ValueError('Reward policy has missing or unknown fields')
        if all_fields <= set(value) and value['supply_economy_version'] != 2:
            raise ValueError('Version 2 is required for configurable supply economics')
        if not isinstance(value['trap_types'], list):
            raise ValueError('trap_types must be a list')
        return cls(**{**value, 'trap_types': tuple(value['trap_types'])})

    def family(self, key):
        if key in ('supply_yield', 'supply_reserve'):
            if self.supply_economy_version == 2:
                return True, getattr(self, key + '_step'), getattr(self, key + '_cap')
            step, copies = (('yieldStepPercent', 'yieldCopies') if key == 'supply_yield'
                            else ('reserveBoxes', 'reserveCopies'))
            return self.supply_economy_enabled, SUPPLY_ECONOMY[step], SUPPLY_ECONOMY[step] * SUPPLY_ECONOMY[copies]
        if key not in REWARD_ITEMS:
            raise ValueError('Unknown permanent reward family')
        prefix = 'discount' if key.endswith('_discount') else key
        return (getattr(self, key + '_enabled'), getattr(self, prefix + '_step'),
                getattr(self, prefix + '_cap'))

    def benefit(self, key, copies):
        integer(copies, 'copies', 0, 1000000)
        enabled, step, cap = self.family(key)
        return min(copies * step, cap) if enabled else 0

    def copy_count(self, key):
        enabled, step, cap = self.family(key)
        return (cap + step - 1) // step if enabled else 0


def current_world_economy(policy):
    """Enable supply receipts in new full worlds at ordinary vehicle prices and production."""
    version = policy.supply_economy_version if policy.supply_economy_enabled else 2
    return replace(policy, supply_economy_enabled=True, supply_economy_version=version,
                   **{family + '_enabled': False for family in PAUSED_REWARD_FAMILIES})


def integer(value, name, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'{name} must be an integer in {low}..{high}')
    return value


def reward_pool(policy, location_count, required_items=(), optional_items=(), precollected=None):
    """Return an exact pool/report or explain the mismatch; never invent filler."""
    integer(location_count, 'location_count', 0, 1000000)
    if not isinstance(policy, RewardPolicy):
        raise ValueError('A validated reward policy is required')
    if precollected is not None and not isinstance(precollected, Mapping):
        raise ValueError('Starting inventory must map item names to counts')
    if not isinstance(required_items, (list, tuple)) or not isinstance(optional_items, (list, tuple)):
        raise ValueError('Required and optional items must be explicit lists')
    before = Counter(precollected or {})
    for name, count in before.items():
        if not isinstance(name, str) or not name:
            raise ValueError('Invalid precollected item name')
        integer(count, 'precollected count', 0, 1000000)
        if count and (name == 'Supply Cache' or name in {v[0] for v in TRAP_ITEMS.values()}):
            raise ValueError('Legacy cash and precollected traps are unsupported by this reward pool')
    required, optional = list(required_items), list(optional_items)
    reserved = {v[0] for v in (*REWARD_ITEMS.values(), *TRAP_ITEMS.values())} | {'Supply Cache'}
    if any(not isinstance(n, str) or not n or n in reserved for n in required + optional):
        raise ValueError('Core pool contains a reward, trap, Supply Cache or invalid item')
    # Required/optional core entries already account for legitimate progressive copies.
    core = []
    for name in required + optional:
        if before[name]:
            before[name] -= 1
        else:
            core.append(name)
    rewards = []
    for key, (name, _) in REWARD_ITEMS.items():
        count = 0 if key in RETIRED_REWARD_FAMILIES else policy.copy_count(key)
        collected = (precollected or {}).get(name, 0)
        if collected > count:
            raise ValueError(f'{name}: starting inventory exceeds the useful cap')
        rewards.extend([name] * (count - collected))
    required_remaining = sum(max(0, count - (precollected or {}).get(name, 0))
                             for name, count in Counter(required).items())
    spare = max(0, location_count - required_remaining)
    trap_count = spare * policy.trap_percent // 100
    traps = [TRAP_ITEMS[policy.trap_types[i % len(policy.trap_types)]][0] for i in range(trap_count)]
    pool = core + rewards + traps
    report = {'locationCount': location_count, 'requiredCount': required_remaining,
              'coreCount': len(core), 'permanentRewardCount': len(rewards),
              'trapCount': trap_count, 'itemCount': len(pool),
              'difference': location_count - len(pool), 'counts': dict(sorted(Counter(pool).items())),
              'retiredRewardFamilies': sorted(RETIRED_REWARD_FAMILIES)}
    if report['difference']:
        direction = 'more meaningful rewards' if report['difference'] > 0 else 'more locations or fewer configured rewards'
        raise PoolMismatch(f"Reward pool needs {abs(report['difference'])} {direction}; caps and checks were not changed", report)
    return pool, report


class PoolMismatch(ValueError):
    def __init__(self, message, report):
        super().__init__(message)
        self.report = report


def opening_access(policy, opening, state_count, player, *, qualified_refs=frozenset(),
                   map_key=None, general=None, source_hash=None):
    """A verified opening is not Hold/Win or proof of a full camp army."""
    if (not isinstance(opening, Mapping) or opening.get('qualification') != 'qualified'
            or not isinstance(opening.get('evidenceRef'), str)
            or opening['evidenceRef'] not in qualified_refs
            or not map_key or not general or not source_hash
            or (opening.get('mapKey'), opening.get('general'), opening.get('sourceHash'))
            != (map_key, general, source_hash)):
        return False
    required = opening.get('requiredItems')
    if (not isinstance(required, list) or any(not isinstance(n, str) or not n for n in required)
            or len(required) != len(set(required))):
        raise ValueError('Opening needs explicit required item names')
    if not all(state_count(name, player) > 0 for name in required):
        return False
    native = integer(opening.get('nativeInitialCash'), 'nativeInitialCash', 0, 1000000)
    needed = integer(opening.get('cashBeforeIncome'), 'cashBeforeIncome', 0, 1000000)
    base = native if policy.initial_cash == -1 else policy.initial_cash
    count = state_count(REWARD_ITEMS['starting_money'][0], player)
    return base + policy.benefit('starting_money', count) >= needed


def require_runtime(policy):
    if not isinstance(policy, RewardPolicy):
        raise ValueError('A validated reward policy is required')


def money_policy(policy):
    if policy.capped_native_opening:
        step, cap = policy.starting_money_step, policy.starting_money_cap
        return {'schemaVersion': 3, 'step': step, 'cap': cap, 'openingCeiling': MAX_OPENING_CASH,
                'rewardsEnabled': policy.starting_money_enabled,
                'id': f'starting-money-v3:{step}:{cap}:{MAX_OPENING_CASH}:{int(policy.starting_money_enabled)}'}
    if not policy.starting_money_enabled and policy.initial_cash == -1:
        return None
    step, cap = policy.starting_money_step, policy.starting_money_cap
    if policy.initial_cash == -1:
        return {'schemaVersion': 1, 'step': step, 'cap': cap, 'id': f'starting-money-v1:{step}:{cap}'}
    return {'schemaVersion': 2, 'step': step, 'cap': cap, 'initialCash': policy.initial_cash,
        'rewardsEnabled': policy.starting_money_enabled,
        'id': f'starting-money-v2:{step}:{cap}:{policy.initial_cash}:{int(policy.starting_money_enabled)}'}


def delivery_fields(policy):
    """Compose only the component contracts actually accepted by bridge/native."""
    require_runtime(policy)
    from .work_rewards import policy as work_policy
    from .unit_support_rewards import policy as support_policy, MODEL as SUPPORT_MODEL
    from .sequential_traps import policy as trap_policy, MODEL as TRAP_MODEL
    result = {'workRewardPolicy': work_policy(policy), 'unitSupportPolicy': support_policy(policy),
              'logicModel': SUPPORT_MODEL}
    money = money_policy(policy)
    if money is not None: result['startingMoneyPolicy'] = money
    if policy.unit_unlock_mode != 'grouped':
        from .individual_units import policy as unit_policy
        result['unitUnlockPolicy'] = unit_policy(policy.unit_unlock_mode)
    traps = trap_policy(policy)
    if traps is not None:
        result.update(trapPolicy=traps, logicModel=TRAP_MODEL)
    if policy.initial_cash != -1 or policy.unit_unlock_mode == 'individual_shared':
        result['logicModel'] = 'generalszh-foundry-shared-cash-v1'
    if policy.supply_economy_version == 2:
        step, cap, boxes, stock = (getattr(policy, key) for key in SUPPLY_TUNING)
        result.update(supplyEconomyPolicy={
            'schemaVersion': 2, 'id': f'supply-economy-v2:{step}:{cap}:{boxes}:{stock}',
            'yieldStepPercent': step, 'yieldCapPercent': cap, 'reserveBoxes': boxes, 'reserveCapBoxes': stock,
        }, logicModel='generalszh-foundry-supply-economy-v2')
    elif policy.supply_economy_enabled:
        result.update(supplyEconomyPolicy=dict(SUPPLY_ECONOMY), logicModel=SUPPLY_ECONOMY_MODEL)
    return result
