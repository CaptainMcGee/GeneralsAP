"""Package-bound content, loaded before AP freezes its location ID dictionary."""
from __future__ import annotations

import json
from pkgutil import get_data

from .constants import (
    GENERAL_KEYS,
    MAIN_MAP_KEYS,
    captured_building_location_id,
    captured_building_location_name,
    cluster_clear_location_id,
    cluster_clear_location_name,
    cluster_location_name,
    cluster_unit_location_id,
    pair_cluster_clear_location_id,
    pair_cluster_clear_location_name,
    pair_cluster_unit_location_id,
    pair_cluster_unit_location_name,
    per_general_victory_location_id,
    per_general_victory_location_name,
)
from .foundry_content import validate_bundle
from .native_mission_routes import native_general_can_enter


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


def _iter_bundle_tech_buildings(bundle):
    for tb in bundle.get('techBuildings', ()):
        if isinstance(tb, dict) and 'mapKey' in tb:
            yield tb
    maps = bundle.get('maps')
    if isinstance(maps, dict):
        for map_key, map_obj in maps.items():
            if not isinstance(map_obj, dict):
                continue
            for field in ('techBuildings', 'capturedBuildings'):
                for tb in map_obj.get(field, ()):
                    if isinstance(tb, dict):
                        yield {'mapKey': map_key, **tb}


def reserved_locations(bundle):
    if bundle is None:
        return {}
    # Retired roots stay registered but do not become enabled locations.
    result = {}
    for camp in bundle['identityRegistry']['camps'].values():
        map_key = camp['mapKey']
        cluster_idx = camp['index']
        result[cluster_clear_location_name(map_key, cluster_idx)] = cluster_clear_location_id(map_key, cluster_idx)
        for index in camp['roots'].values():
            result[cluster_location_name(map_key, cluster_idx, index)] = cluster_unit_location_id(map_key, cluster_idx, index)
        if map_key != 'boss':
            for gen_idx, gen_key in enumerate(GENERAL_KEYS):
                if not native_general_can_enter(map_key, gen_key):
                    continue
                result[pair_cluster_clear_location_name(gen_key, map_key, cluster_idx)] = pair_cluster_clear_location_id(
                    gen_idx, map_key, cluster_idx
                )
                for index in camp['roots'].values():
                    result[pair_cluster_unit_location_name(gen_key, map_key, cluster_idx, index)] = (
                        pair_cluster_unit_location_id(gen_idx, map_key, cluster_idx, index)
                    )
    for tb in _iter_bundle_tech_buildings(bundle):
        map_key = tb['mapKey']
        if 'buildingIndex' in tb:
            b_idx = int(tb['buildingIndex'])
        elif 'buildingKey' in tb:
            b_idx = int(str(tb['buildingKey']).removeprefix('b'))
        else:
            continue
        result[captured_building_location_name(map_key, b_idx)] = captured_building_location_id(map_key, b_idx)
    for map_key in MAIN_MAP_KEYS:
        for gen_idx, gen_key in enumerate(GENERAL_KEYS):
            if native_general_can_enter(map_key, gen_key):
                result[per_general_victory_location_name(map_key, gen_key)] = per_general_victory_location_id(
                    map_key, gen_idx
                )
    return result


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
