"""Optional native permissions. Never witnesses for required AP access rules."""
from dataclasses import dataclass

from .optional_promotion_catalog import CATALOG
from .production import GENERAL_KEYS, validate_starter_generals

MODE = 'shuffled_optional'
POLICY = {'schemaVersion': 2, 'mode': MODE}
MODEL = 'generalszh-foundry-optional-promotions-v1'


@dataclass(frozen=True)
class OptionalPromotion:
    id: int
    general: str
    side: str
    item_name: str
    sciences: tuple[str, ...]
    legacy: bool

    @property
    def key(self):
        return self.general + ':' + self.sciences[0]


PROMOTIONS = tuple(OptionalPromotion(r['id'], r['general'], r['side'], r['itemName'],
                                    tuple(r['sciences']), r['legacy']) for r in CATALOG['families'])
BY_ITEM = {r.item_name: r for r in PROMOTIONS}
BY_ID = {r.id: r for r in PROMOTIONS}
BY_PERMISSION = {r.general + ':' + science: (r, index + 1)
                 for r in PROMOTIONS for index, science in enumerate(r.sciences)}
if (len(BY_ITEM) != len(PROMOTIONS) or len(BY_ID) != len(PROMOTIONS)
        or len(BY_PERMISSION) != sum(len(r.sciences) for r in PROMOTIONS)):
    raise ValueError('Duplicate optional promotion identity')


def selected_items(starters):
    selected = {GENERAL_KEYS[n] for n in validate_starter_generals(starters)}
    return [row.item_name for row in PROMOTIONS if row.general in selected for _ in row.sciences]


def science_receipts(history, starters):
    """Reference translation for distinct, monotonically ordered AP item indices."""
    selected = {GENERAL_KEYS[n] for n in validate_starter_generals(starters)}
    counts, result, last = {}, [], -1
    for sequence, item_id in history:
        if type(sequence) is not int or sequence <= last or type(item_id) is not int:
            raise ValueError('Invalid or duplicate AP item sequence')
        last = sequence
        row = BY_ID.get(item_id)
        if row is None:
            continue
        if row.general not in selected:
            raise ValueError('Promotion belongs to an unselected general')
        count = counts.get(row.id, 0) + 1
        counts[row.id] = count
        # Excess legitimate copies remain in AP history but add no permissions.
        if count <= len(row.sciences):
            result.append({'sequence': sequence, 'kind': 'grant_promotion',
                           'groupId': row.general + ':' + row.sciences[count - 1]})
    return result
