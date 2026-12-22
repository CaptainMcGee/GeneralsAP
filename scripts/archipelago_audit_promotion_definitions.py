"""Read native science/rank definitions; never assert mission earning or change a seed."""
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def read_blocks(text, kind):
    blocks = {}
    pattern = re.compile(r'^\s*' + re.escape(kind) + r'\s+(\S+)\s*\n(.*?)^\s*End\s*$', re.M | re.S | re.I)
    for match in pattern.finditer(text):
        name, body = match.groups()
        if name in blocks:
            raise ValueError('Duplicate ' + kind + ' definition: ' + name)
        fields = {}
        for raw in body.splitlines():
            line = raw.split(';', 1)[0].strip()
            if not line or '=' not in line:
                continue
            key, _, value = line.partition('=')
            key, value = key.strip(), value.strip()
            if key in fields:
                raise ValueError('Duplicate native definition field: ' + name + '/' + key)
            fields[key] = value
        blocks[name] = fields
    return blocks


def science_facts(text, names):
    blocks = read_blocks(text, 'Science')
    facts = {}
    for name in sorted(set(names)):
        fields = blocks.get(name)
        if fields is None:
            raise ValueError('Missing science definition: ' + name)
        try:
            cost = int(fields['SciencePurchasePointCost'])
            prerequisites = fields['PrerequisiteSciences'].split()
        except (KeyError, ValueError) as exc:
            raise ValueError('Missing or invalid science cost/prerequisites: ' + name) from exc
        if cost < 1 or not prerequisites or fields.get('IsGrantable', '').lower() != 'yes':
            raise ValueError('Science is not a supported purchasable grant: ' + name)
        facts[name] = {'pointCost': cost, 'prerequisiteSciences': prerequisites}
    return facts


def numerically_affordable(names, facts, known_sciences, available_points):
    """Arithmetic only. Callers must independently prove rank, ownership and points."""
    if type(available_points) is not int or available_points < 0:
        return False
    names, known = set(names), set(known_sciences)
    if any(name not in facts for name in names):
        return False
    if any(type(facts[name].get('pointCost')) is not int or facts[name]['pointCost'] < 1
           or not isinstance(facts[name].get('prerequisiteSciences'), list)
           or not all(isinstance(value, str) and value for value in facts[name]['prerequisiteSciences'])
           for name in names):
        return False
    # Previously owned sciences cost no more; unowned prerequisites cannot be
    # assumed merely because another purchase appears in this same request.
    missing = names - known
    return (all(set(facts[name]['prerequisiteSciences']) <= known for name in missing)
            and sum(facts[name]['pointCost'] for name in missing) <= available_points)


def report():
    from archipelago_build_foundry import load_compiler
    import importlib
    load_compiler()
    registry = importlib.import_module('_foundry_offline.promotions').PROMOTIONS
    science, rank = ROOT / 'Data/INI/Science.ini', ROOT / 'Data/INI/Rank.ini'
    science_text, rank_text = science.read_text(encoding='utf-8'), rank.read_text(encoding='utf-8')
    facts = science_facts(science_text, [row.science for row in registry] + ['SCIENCE_RebelAmbush1'])
    ranks = read_blocks(rank_text, 'Rank')
    return {'schemaVersion': 1, 'kind': 'native_promotion_definition_audit',
        'sourceSha256': {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                         for path in (science, rank)},
        'scienceDefinitions': facts,
        'rankDefinitions': {name: {'xp': int(row['SkillPointsNeeded']),
            'pointsGranted': int(row['SciencePurchasePointsGranted'])} for name, row in ranks.items()},
        'verifiedMissionEarning': False, 'verifiedRuntimeLoadOrder': False,
        'verifiedPowerDelivery': False, 'promotionsGranted': False}


if __name__ == '__main__':
    print(json.dumps(report(), indent=2, sort_keys=True))
