"""Ordinary-base affordability, not proof of harvesting or mission survival.

Retail 1.04 witnesses are checked by archipelago_audit_opening_money.py. The
Command Center and builder come from PlayerTemplate; supply buildings spawn a
collector free. No combat-test budget or future income is part of these costs.
"""
from dataclasses import dataclass
from .permanent_rewards import integer, require_runtime


@dataclass(frozen=True)
class EconomyStart:
    general: str
    player_template: str
    command_center: str
    builder: str
    power: str | None
    power_cost: int
    supply: str
    supply_cost: int
    free_collector: str

    @property
    def minimum_cash(self):
        return self.power_cost + self.supply_cost


SCHEMA_VERSION = 1
# Exact route prices, NOT the cheapest price among equivalent combat units.
STARTS = (
    EconomyStart('air_force', 'FactionAmericaAirForceGeneral', 'AirF_AmericaCommandCenter',
        'AirF_AmericaVehicleDozer', 'AirF_AmericaPowerPlant', 800,
        'AirF_AmericaSupplyCenter', 2000, 'AFG_AmericaVehicleChinook'),
    EconomyStart('laser', 'FactionAmericaLaserGeneral', 'Lazr_AmericaCommandCenter',
        'Lazr_AmericaVehicleDozer', 'Lazr_AmericaPowerPlant', 700,
        'Lazr_AmericaSupplyCenter', 2000, 'Lazr_AmericaVehicleChinook'),
    EconomyStart('superweapon', 'FactionAmericaSuperWeaponGeneral', 'SupW_AmericaCommandCenter',
        'SupW_AmericaVehicleDozer', 'SupW_AmericaPowerPlant', 900,
        'SupW_AmericaSupplyCenter', 2000, 'SupW_AmericaVehicleChinook'),
    EconomyStart('tank', 'FactionChinaTankGeneral', 'Tank_ChinaCommandCenter',
        'Tank_ChinaVehicleDozer', 'Tank_ChinaPowerPlant', 1000,
        'Tank_ChinaSupplyCenter', 1500, 'Tank_ChinaVehicleSupplyTruck'),
    EconomyStart('infantry', 'FactionChinaInfantryGeneral', 'Infa_ChinaCommandCenter',
        'Infa_ChinaVehicleDozer', 'Infa_ChinaPowerPlant', 1000,
        'Infa_ChinaSupplyCenter', 1500, 'Infa_ChinaVehicleSupplyTruck'),
    EconomyStart('nuke', 'FactionChinaNukeGeneral', 'Nuke_ChinaCommandCenter',
        'Nuke_ChinaVehicleDozer', 'Nuke_ChinaPowerPlant', 1200,
        'Nuke_ChinaSupplyCenter', 1500, 'Nuke_ChinaVehicleSupplyTruck'),
    EconomyStart('toxin', 'FactionGLAToxinGeneral', 'Chem_GLACommandCenter',
        'Chem_GLAInfantryWorker', None, 0, 'Chem_GLASupplyStash', 1500, 'Chem_GLAInfantryWorker'),
    EconomyStart('demolition', 'FactionGLADemolitionGeneral', 'Demo_GLACommandCenter',
        'Demo_GLAInfantryWorker', None, 0, 'Demo_GLASupplyStash', 1500, 'Demo_GLAInfantryWorker'),
    EconomyStart('stealth', 'FactionGLAStealthGeneral', 'Slth_GLACommandCenter',
        'Slth_GLAInfantryWorker', None, 0, 'Slth_GLASupplyStash', 1500, 'Slth_GLAInfantryWorker'),
)
BY_GENERAL = {row.general: row for row in STARTS}


def minimum_cash(general):
    if not isinstance(general, str) or general not in BY_GENERAL:
        raise ValueError('No checked economy start for this general')
    return BY_GENERAL[general].minimum_cash


def money_status(policy, general, *, copies=0, native_initial_cash=None, required_cash=None):
    """Count permanent money only; never assume earnings, purchases or survival.

    For native money the caller must supply the mission's checked starting cash.
    None stays unknown rather than silently becoming a generous default.
    """
    require_runtime(policy)
    floor = minimum_cash(general)
    integer(copies, 'copies', 0, 1000000)
    required = floor if required_cash is None else max(floor,
        integer(required_cash, 'required_cash', 0, 1000000))
    base = policy.initial_cash
    if base == -1:
        base = (None if native_initial_cash is None else
            integer(native_initial_cash, 'native_initial_cash', 0, 1000000))
    bonus = policy.benefit('starting_money', copies)
    maximum = policy.benefit('starting_money', policy.copy_count('starting_money'))
    missing = None if base is None else max(0, required - base - bonus)
    # Count additional useful copies, with the final partial increment capped.
    needed = None
    if missing == 0:
        needed = 0
    elif missing is not None and base + maximum >= required:
        needed = max(0, (required - base + policy.starting_money_step - 1)
            // policy.starting_money_step - copies)
    return {'general': general, 'minimumEconomyCash': floor, 'requiredCash': required,
        'initialCash': base, 'moneyBonus': bonus,
        'availableCash': None if base is None else base + bonus,
        'shortfall': missing, 'additionalMoneyItems': needed,
        'reachableWithConfiguredMoney': None if base is None else base + maximum >= required,
        'affordable': None if base is None else missing == 0,
        'missionOpeningProved': False}
