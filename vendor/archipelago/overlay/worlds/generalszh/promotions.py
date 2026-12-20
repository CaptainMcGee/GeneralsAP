"""Separate, route-specific General's Promotions; never part of a unit unlock."""
from dataclasses import dataclass

from .production import GENERAL_KEYS, validate_starter_generals


@dataclass(frozen=True)
class Promotion:
    id: int
    general: str
    science: str
    label: str
    side: str

    @property
    def item_name(self):
        return self.label + " Promotion"

    @property
    def key(self):
        return self.general + ':' + self.science


# Reserved independent range; do not derive IDs from row order or unit aliases.
PROMOTIONS = (
    Promotion(270100200, 'air_force', 'SCIENCE_Pathfinder', 'Pathfinder (Air Force)', 'AmericaAirForceGeneral'),
    Promotion(270100201, 'laser', 'SCIENCE_Pathfinder', 'Pathfinder (Laser)', 'AmericaLaserGeneral'),
    Promotion(270100202, 'superweapon', 'SCIENCE_Pathfinder', 'Pathfinder (Superweapons)', 'AmericaSuperWeaponGeneral'),
    Promotion(270100203, 'infantry', 'SCIENCE_NukeLauncher', 'Nuke Cannon (Infantry)', 'ChinaInfantryGeneral'),
    Promotion(270100204, 'toxin', 'SCIENCE_MarauderTank', 'Marauder (Toxin)', 'GLAToxinGeneral'),
    Promotion(270100205, 'toxin', 'SCIENCE_ScudLauncher', 'SCUD Launcher (Toxin)', 'GLAToxinGeneral'),
    Promotion(270100206, 'demolition', 'SCIENCE_MarauderTank', 'Marauder (Demolition)', 'GLADemolitionGeneral'),
    Promotion(270100207, 'demolition', 'SCIENCE_ScudLauncher', 'SCUD Launcher (Demolition)', 'GLADemolitionGeneral'),
    Promotion(270100208, 'laser', 'SCIENCE_StealthFighter', 'Stealth Fighter (Laser)', 'AmericaLaserGeneral'),
    Promotion(270100209, 'superweapon', 'SCIENCE_StealthFighter', 'Stealth Fighter (Superweapons)', 'AmericaSuperWeaponGeneral'),
)
BY_GENERAL_SCIENCE = {(row.general, row.science): row for row in PROMOTIONS}
BY_ITEM = {row.item_name: row for row in PROMOTIONS}
SHUFFLED_MODEL = 'generalszh-foundry-promotions-v1'


def promotion_mode(world):
    value = getattr(getattr(getattr(world, 'options', None), 'general_promotions', None), 'value', 0)
    if type(value) is not int or value not in (0, 1, 2):
        raise ValueError("Unknown General's Promotions setting")
    return ('earned', 'shuffled', 'shuffled_optional')[value]


def validate_policy(policy):
    if (not isinstance(policy, dict) or set(policy) != {'schemaVersion', 'mode'}
            or type(policy['schemaVersion']) is not int
            or (policy['schemaVersion'], policy['mode']) not in (
                (1, 'earned'), (1, 'shuffled'), (2, 'shuffled_optional'))):
        raise ValueError('Unsupported promotion policy')
    return policy['mode']


def promotion_item(general, science):
    row = BY_GENERAL_SCIENCE.get((general, science))
    return row.item_name if row else None


def can_use_science(state, player, general, science, mode):
    if mode not in ('earned', 'shuffled', 'shuffled_optional'):
        raise ValueError('Unsupported promotion mode')
    # Native earned ranks/competing point costs still need independent proof.
    # No unit item, medal or cash value may stand in for that proof.
    item = promotion_item(general, science)
    return bool(mode == 'shuffled' and item and state.has(item, player))


def referenced_promotion_items(bundle, starters):
    from .foundry_source import GENERAL_ROUTES, general_key
    from .foundry_missions import selected_alternatives
    selected = {GENERAL_KEYS[n] for n in validate_starter_generals(starters)}
    names = set()
    for unit in bundle['authoredSource']['unitBuildRules']:
        facts = unit['sourceBuildFacts']
        if facts['status'] != 'verified':
            continue
        for path in facts['paths']:
            key = next((key for key in selected if GENERAL_ROUTES[key][0] == unit['faction']
                        and general_key(GENERAL_ROUTES[key][1]) == general_key(path['general'])), None)
            if key is None:
                continue
            pending = [path['requirements']]
            while pending:
                node = pending.pop()
                if 'all' in node or 'any' in node:
                    pending.extend(node.get('all', node.get('any', [])))
                elif 'science' in node:
                    name = promotion_item(key, node['science'])
                    if name is None:
                        raise ValueError('Unsupported separate promotion: ' + key + '/' + node['science'])
                    names.add(name)
    for alternative in selected_alternatives(selected, bundle=bundle):
        names.update(promotion_item(alternative.general, science) for science in alternative.sciences)
    return [row.item_name for row in PROMOTIONS if row.item_name in names]
