"""Package-bound content, loaded before AP freezes its location ID dictionary."""
from __future__ import annotations

import json
from pkgutil import get_data

from .constants import cluster_location_name, cluster_unit_location_id
from .foundry_content import validate_bundle


def read_content(text):
    def pairs(values):
        result = {}
        for key, value in values:
            if key in result:
                raise ValueError('Duplicate Foundry JSON key: ' + key)
            result[key] = value
        return result
    def invalid(value):
        raise ValueError('Non-finite Foundry JSON value: ' + value)
    bundle = json.loads(text, object_pairs_hook=pairs, parse_constant=invalid)
    if not isinstance(bundle, dict):
        raise ValueError('Foundry content must be a JSON object')
    validate_bundle(bundle)
    return bundle


def _load():
    try:
        data = get_data(__name__, 'data/foundry-content.json')
    except FileNotFoundError:
        return None
    return read_content(data.decode('utf-8')) if data is not None else None


PACKAGED_CONTENT = _load()


def reserved_locations(bundle):
    if bundle is None:
        return {}
    # Retired roots stay registered but do not become enabled locations.
    return {
        cluster_location_name(camp['mapKey'], camp['index'], index):
            cluster_unit_location_id(camp['mapKey'], camp['index'], index)
        for camp in bundle['identityRegistry']['camps'].values()
        for index in camp['roots'].values()
    }


def require_content(bundle):
    if bundle is None:
        raise ValueError('Foundry content is not packaged. Build an explicit content package; no test catalog was substituted.')
    validate_bundle(bundle)
    errors = bundle['validation']['errors']
    if errors:
        raise ValueError('Foundry content has unresolved blockers: ' + '; '.join(e['message'] for e in errors))
    if not bundle['camps']:
        raise ValueError('Foundry content has no placed camps')
    return bundle


def progression_gaps(bundle, starters=None, promotion_mode='earned', *, reward_policy=None,scope_policy=None):
    from .foundry_readiness import seed_readiness
    report = seed_readiness(bundle, starters, promotion_mode, reward_policy=reward_policy,scope_policy=scope_policy)
    gaps = ['Independent mission Hold/Win rules are not authored, including Boss victory'] if report['missionRuleGaps'] else []
    gaps.extend(r['message'] for r in report['blockers'] if r['kind'] not in ('mission_rule', 'camp_content'))
    return gaps
