"""Offline Foundry compiler. No browser, server, game or file writes are used here."""
from __future__ import annotations

from copy import deepcopy
import math

from .constants import (
    GAME_NAME,
    GENERAL_KEYS,
    MAIN_MAP_KEYS,
    MAP_SLOTS,
    build_slot_data_shell,
    captured_building_location_id,
    captured_building_runtime_key,
    cluster_clear_location_id,
    cluster_clear_runtime_key,
    cluster_runtime_key,
    cluster_unit_location_id,
    pair_cluster_clear_location_id,
    pair_cluster_clear_runtime_key,
    pair_cluster_unit_location_id,
    pair_cluster_unit_runtime_key,
    per_general_victory_location_id,
    per_general_victory_runtime_key,
)
from .foundry_evidence import build_evidence, classify, digest, valid_record
from .foundry_source import (validate_logic_foundry_source, defender_template,
                             unit_buildable, unit_rules_by_id)
from .foundry_loadouts import validate_loadout, materialize_correction
from .item_groups import ITEM_BINDINGS

MODEL = 'generalszh-foundry-v1'
VERSION = 3
GATES = {'none': 'none', 'mission_hold': 'hold', 'mission_win': 'win', 'mission_defeat': 'win'}


def bind_cases(evidence, case_document, case_file_hash):
    """Rebuild exported advice from the manifest-bound case metadata and trials."""
    manifest = evidence.get('manifest', {})
    if case_file_hash not in manifest.get('fileHashes', {}).values():
        raise ValueError('Case file was not frozen into this experiment')
    cases = case_document['cases']
    unique_index(cases, 'caseId')
    records = [t for row in evidence.get('recommendations', []) for t in row.get('trials', [])]
    records += evidence.get('diagnosticAttempts', [])
    for conflict in evidence.get('conflictingAttempts', []):
        records += conflict.get('attempts', [])
    # Keep suspect flags from the exported records; this does not rerun the game
    # or promote an interrupted/suspect fight by rebuilding its recommendation.
    rebuilt = build_evidence(manifest, cases, records)
    by_id = {case['caseId']: case for case in cases}
    for row in rebuilt['recommendations']:
        for trial in row['trials']:
            case = by_id[trial['caseId']]
            for field in ('attackerUpgrades', 'attackerWeaponSetFlags', 'attackerMicro',
                          'defenderUpgrades', 'defenderWeaponSetFlags'):
                trial[field] = deepcopy(case.get(field, 'none' if field == 'attackerMicro' else []))
    return rebuilt


def unique_index(rows, key):
    result = {}
    for row in rows:
        value = row[key]
        if not isinstance(value, str) or not value or value in result:
            raise ValueError(f'Duplicate or empty {key}: {value!r}')
        result[value] = row
    return result


def number(value, name, minimum=0):
    if type(value) not in (int, float) or not math.isfinite(value) or value < minimum:
        raise ValueError(f'Invalid {name}: {value!r}')
    return value


def validate_registry(registry):
    if registry.get('schemaVersion') != 1 or not isinstance(registry.get('camps'), dict):
        raise ValueError('Unsupported identity registry')
    slots = set()
    for cid, camp in registry['camps'].items():
        slot = (camp['mapKey'], camp['index'])
        if slot[0] not in MAP_SLOTS or type(slot[1]) is not int or not 0 <= slot[1] <= 99 or slot in slots:
            raise ValueError(f'Invalid or duplicate camp slot: {cid}')
        slots.add(slot)
        roots = list(camp['roots'].values())
        if any(type(i) is not int or not 1 <= i <= 99 for i in roots) or len(roots) != len(set(roots)):
            raise ValueError(f'Invalid or duplicate root slot: {cid}')


def allocate(registry, cid, map_key, root_keys):
    camps = registry['camps']
    if cid not in camps:
        used = {v['index'] for v in camps.values() if v['mapKey'] == map_key}
        index = next((n for n in range(100) if n not in used), None)
        if index is None:
            raise ValueError(f'Camp ID range exhausted: {map_key}')
        camps[cid] = {'mapKey': map_key, 'index': index, 'roots': {}}
    camp = camps[cid]
    if camp['mapKey'] != map_key:
        raise ValueError(f'Moving camp {cid} requires an explicit identity migration')
    for key in sorted(root_keys):
        if key not in camp['roots']:
            used = set(camp['roots'].values())
            index = next((n for n in range(1, 100) if n not in used), None)
            if index is None:
                raise ValueError(f'Root ID range exhausted: {cid}')
            camp['roots'][key] = index
    return camp


def runtime_aliases(profile):
    """Only the correction installed by APCampSetup may translate a lab label."""
    if not profile.get('nativeObjectCorrections'):
        return {}
    data = materialize_correction(profile)
    if b'ObjectReskin CombatLab_GLATankMarauder GLATankMarauder' not in data.splitlines():
        return {}
    return {'GLATankMarauder': 'CombatLab_GLATankMarauder'}


def defender_loadout(trials, variants):
    """A trial series must measure one supported configuration, not an upgrade mix."""
    configurations = []
    for trial in trials:
        upgrades, flags = trial.get('defenderUpgrades', []), trial.get('defenderWeaponSetFlags', [])
        for template in [trial.get('defenderTemplate', ''), *variants]:
            if not isinstance(template, str) or not template:
                raise ValueError('Missing defender template in combat evidence')
            validate_loadout(template, upgrades, flags)
        configurations.append((tuple(sorted(upgrades)), tuple(sorted(flags))))
    if not configurations or len(set(configurations)) != 1:
        raise ValueError('Trials mix different defender upgrades or salvage levels')
    upgrades, flags = configurations[0]
    return {'defenderUpgrades': list(upgrades), 'defenderWeaponSetFlags': list(flags)}


def attacker_configuration_problem(record):
    """Research, salvage and micro need their own qualified ownership contracts."""
    for field, label in (('attackerUpgrades', 'research'),
                         ('attackerWeaponSetFlags', 'salvage/weapon-set')):
        value = record.get(field, [])
        if value != []:
            if field == 'attackerUpgrades' and isinstance(value, list):
                from .free_upgrades import BY_NATIVE
                if value and all(isinstance(name, str) and name in BY_NATIVE for name in value):
                    return 'Upgraded attacker combat-evidence identity is not qualified; free item ownership alone is not a tested counter.'
            return f'Attacker {label} configuration lacks a qualified acquisition and combat-evidence contract.'
    if record.get('attackerMicro', 'none') != 'none':
        return 'Attacker special orders are not qualified as base-unit combat evidence.'
    return None


def evidence_counters(evidence, profile):
    """Recompute answers; never trust the recommendation's displayed answer."""
    counters, issues = [], []
    manifest = evidence.get('manifest', {})
    unsigned = {k: v for k, v in manifest.items() if k != 'experimentId'}
    if (evidence.get('schemaVersion') != 2 or evidence.get('kind') != 'combat_lab_evidence'
            or manifest.get('experimentId') != digest(unsigned)):
        raise ValueError('Invalid combat evidence manifest')
    # A matching data file alone does not establish identical targeting behavior.
    hashes = manifest.get('fileHashes', {})
    compatible = all(any(path.replace('\\', '/').endswith('/' + relative) and actual == expected
                         for path, actual in hashes.items())
                     for relative, expected in profile['inputHashes'].items())
    correction = profile.get('nativeObjectCorrections')
    if correction:
        compatible = compatible and correction.get('sha256') in hashes.values()
    aliases = runtime_aliases(profile)
    seen = set()
    configurations = set()
    for row in evidence.get('recommendations', []):
        rid = row['id']
        if rid in seen:
            raise ValueError('Duplicate evidence recommendation: ' + rid)
        seen.add(rid)
        trials = row.get('trials', [])
        configuration_problem = next((problem for t in trials
                                      if (problem := attacker_configuration_problem(t))), None)
        if configuration_problem:
            issues.append({'evidenceId': rid, 'reason': configuration_problem})
            continue
        answer, reason = classify(trials)
        key = (row['attackerId'], row['defenderId'], row['tier'])
        try:
            loadout = defender_loadout(trials, row.get('defenderVariants', []))
        except (TypeError, ValueError) as exc:
            issues.append({'evidenceId': rid, 'reason': str(exc)})
            continue
        clean = (compatible and row.get('size') == 'current' and row.get('sizingApproved') is True
                 and row.get('purpose', 'calibration') == 'calibration'
                 and all(valid_record(t, manifest['experimentId']) for t in trials)
                 and len({(t.get('attackerTemplate'), t.get('defenderTemplate')) for t in trials}) == 1
                 and all(t.get('experimentId') == manifest['experimentId']
                         and t.get('attackerId') == key[0] and t.get('defenderId') == key[1]
                         and t.get('defenderTier', row['tier']) == row['tier']
                         and t.get('attackerCount') == row.get('attackerCount')
                         and t.get('defenderCount') == row.get('defenderCount') for t in trials)
                 and len({t.get('caseId') for t in trials}) == 3
                 and all(any(t['attackerTemplate'] == aliases.get(v, v) for v in row.get('attackerVariants', []))
                         and any(t['defenderTemplate'] == aliases.get(v, v) for v in row.get('defenderVariants', [])) for t in trials)
                 and all(t['attackerAlive'] <= t['attackerCount'] and t['defenderAlive'] <= t['defenderCount']
                         and (t['defenderAlive'] != 0 or t['defenderHealthPct'] <= .01)
                         and (t['attackerAlive'] != 0 or t['attackerHealthPct'] <= .01) for t in trials)
                 and not row.get('untestedAttackerVariants') and not row.get('untestedDefenderVariants'))
        if clean:
            configuration = (*key, tuple(loadout['defenderUpgrades']), tuple(loadout['defenderWeaponSetFlags']))
            if configuration in configurations:
                raise ValueError('Multiple evidence sets for the same configuration require explicit experiment selection')
            configurations.add(configuration)
        if clean and answer in ('clears', 'partial'):
            counters.append({k: deepcopy(row.get(k, [])) for k in (
                'attackerId', 'defenderId', 'tier', 'attackerVariants', 'defenderVariants',
                'defenderFoundryIds', 'attackerCount', 'defenderCount')}
                | loadout | {'answer': answer, 'evidenceId': rid, 'experimentId': manifest['experimentId'],
                   'attackerRuntimeTemplates': sorted({t['attackerTemplate'] for t in trials}),
                   'defenderRuntimeTemplates': sorted({t['defenderTemplate'] for t in trials}),
                   'trialCaseIds': sorted(t['caseId'] for t in trials),
                   'reason': reason, 'replacementTroopsAssumed': answer == 'partial'})
        else:
            issues.append({'evidenceId': rid, 'reason': reason if clean else 'Evidence is incomplete, incompatible, or unapproved.'})
    return sorted(counters, key=lambda r: (r['tier'], r['defenderId'], r['attackerId'],
                                          r['defenderUpgrades'], r['defenderWeaponSetFlags'])), issues


def unit_matches_counter(unit, counter):
    """Bind evidence to the native unit whose build path was actually verified."""
    facts = unit.get('sourceBuildFacts', {})
    label = facts.get('engineLabel')
    # Saved labels can be legacy aliases (Toxin_ versus Chem_) or extra display
    # references. They cannot extend a single native build proof to another unit.
    return (facts.get('status') == 'verified' and isinstance(label, str) and bool(label)
            and label in counter['attackerVariants'])


def unit_delivery_issues(unit):
    """Check native alternatives as well as the exported prerequisite summary."""
    from .foundry_source import Route, build_expression_met
    facts = unit.get('sourceBuildFacts', {})
    starting = set(facts.get('startingItemIds', []))
    required = set(unit['allRequiredItemIds'])
    if facts.get('alwaysUnlocked'):
        required -= set(unit.get('sourceUnlockGroupIds', []))
    unknown = sorted(required - starting - ITEM_BINDINGS.keys())
    if unknown:
        return ['Unsupported item effect ' + name for name in unknown]
    # This proves delivery support only, NOT ownership or promotion availability.
    # Real access still evaluates every requirement against CollectionState.
    if facts.get('status') == 'verified' and any(build_expression_met(
            path['requirements'], lambda item, _: item in ITEM_BINDINGS, 1,
            Route(unit['faction'], path['general'], native_science_has=lambda _: True), starting)
            for path in facts.get('paths', [])):
        return []
    return ['No supported native production path (missing item effect or unresolved prerequisite)']


def validate_authored_projection(camp, original):
    if (original['authoredRequirements']['requiredWeaknessTagIds'] != camp['authoredWeaknessTagIds']
            or original['tier'] != camp['tier'] or original['gate'] != camp['gate']
            or [(e['enemyUnitId'], e['count']) for e in original['enemyUnits']]
               != [(e['enemyUnitId'], e['count']) for e in camp['enemyUnits']]
            or [(e.get('upgrades', []), e.get('weaponSetFlags', [])) for e in original['enemyUnits']]
               != [(e.get('upgrades', []), e.get('weaponSetFlags', [])) for e in camp['enemyUnits']]):
        raise ValueError('Authored camp and access projection disagree: ' + camp['clusterId'])


def camp_requirements(camp, tags):
    tier, required = camp['tier'], camp['authoredWeaknessTagIds']
    gate = GATES.get(camp['gate'])
    if (tier not in ('easy', 'medium', 'hard') or not isinstance(required, list)
            or any(not isinstance(tag, str) or tag not in tags for tag in required)
            or len(required) != len(set(required))
            or len(required) not in {'easy': (1,), 'medium': (1, 2), 'hard': (2,)}[tier]
            or gate not in {'easy': ('none',), 'medium': ('hold',), 'hard': ('win',)}[tier]):
        raise ValueError('Invalid authored tier requirements or mission gate')
    return tier, required, gate


def compile_content(source, evidence, placements, profile, registry):
    validate_logic_foundry_source(source)
    validate_registry(registry)
    if placements.get('schemaVersion') != 1 or not isinstance(placements.get('camps'), dict):
        raise ValueError('Unsupported placement input')
    if profile.get('schemaVersion') != 1 or not profile.get('inputHashes'):
        raise ValueError('Missing frozen combat profile')
    registry = deepcopy(registry)
    counters, evidence_issues = evidence_counters(evidence, profile)
    missions = unique_index(source.get('missions', []), 'id')
    camps = unique_index(source.get('clusterAccessRules', []), 'clusterId')
    authored = unique_index(source.get('clusters', []), 'id')
    if set(authored) != set(camps):
        raise ValueError('Authored camps and exported access rules differ')
    for cid, rule in camps.items():
        validate_authored_projection(rule, authored[cid])
    units = unique_index(source.get('unitBuildRules', []), 'unitId')
    tags = unique_index(source.get('clusterWeaknessTags', []), 'id')
    errors, output = [], []
    def error(cid, message):
        errors.append({'campId': cid, 'message': message})
    for cid, camp in sorted(camps.items()):
        try:
            mission = missions[camp['missionId']]
            map_key = mission.get('mapKey', mission['id'])
            if map_key not in MAP_SLOTS:
                raise ValueError('Unknown map slot: ' + map_key)
            tier, required, gate = camp_requirements(camp, tags)
            # Resolve every enemy before placement so roster errors remain visible.
            roots = {}
            for enemy in camp['enemyUnits']:
                count = enemy['count']
                if type(count) is not int or not 1 <= count <= 99:
                    raise ValueError('Enemy count must be 1..99 roots')
                template = defender_template(source, mission, camp, enemy)
                upgrades = enemy.get('upgrades', [])
                flags = enemy.get('weaponSetFlags', [])
                validate_loadout(template, upgrades, flags)
                signature = enemy.get('spawnEntryId', enemy['enemyUnitId'])
                if any(k.startswith(signature + '#') for k in roots):
                    raise ValueError('Repeated enemy entries need distinct stable spawnEntryId values')
                for n in range(1, count + 1):
                    roots[f'{signature}#{n}'] = {'enemyUnitId': enemy['enemyUnitId'],
                                               'defenderTemplate': template, 'upgrades': list(upgrades), 'weaponSetFlags': list(flags)}
            if not roots:
                raise ValueError('Camp has no roots')
            place = placements['camps'].get(cid)
            if not place:
                raise ValueError('Missing reviewed map placement')
            if place.get('mapKey') != map_key:
                raise ValueError('Placement map differs from authored mission')
            center = {k: number(place['center'][k], 'center.' + k) for k in ('x', 'y')}
            center['radius'] = number(place['center']['radius'], 'radius', 1)
            defend = number(place['defendRadius'], 'defendRadius', 1)
            chase = number(place['maxChaseRadius'], 'maxChaseRadius', defend)
            entry = allocate(registry, cid, map_key, roots)
            records = []
            for key, root in sorted(roots.items(), key=lambda kv: entry['roots'][kv[0]]):
                index = entry['roots'][key]
                records.append(root | {'rootId': key, 'unitKey': f'u{index:02d}',
                    'runtimeKey': cluster_runtime_key(map_key, entry['index'], index),
                    'apLocationId': cluster_unit_location_id(map_key, entry['index'], index)})
            output.append({'clusterId': cid, 'mapKey': map_key, 'clusterKey': f"c{entry['index']:02d}",
                'label': camp.get('label', cid), 'tier': tier, 'requiredWeaknesses': required,
                'clusterClass': required[0], 'primaryRequirement': required[0],
                'requiredMissionGate': gate, 'center': center, 'defendRadius': defend,
                'maxChaseRadius': chase, 'units': records,
                'tierScaling': deepcopy(profile['scaling']['gameDifficulty']['medium'][tier])})
        except (KeyError, ValueError, TypeError) as exc:
            error(cid, str(exc))
    # A shared combat identity can have different production paths per general.
    # One unusable alias must not erase a supported route, or make that alias usable.
    route_issues = []
    for counter in counters:
        matches = [u for u in units.values() if unit_matches_counter(u, counter)]
        if not matches:
            error('', 'No Foundry player unit with verified native identity for evidence ' + counter['evidenceId'])
        usable = False
        for unit in matches:
            issues = unit_delivery_issues(unit)
            usable |= not issues
            route_issues.extend({'evidenceId': counter['evidenceId'], 'unitId': unit['unitId'],
                                 'message': issue} for issue in issues)
        if matches and not usable:
            for issue in route_issues:
                if issue['evidenceId'] == counter['evidenceId']:
                    error('', issue['message'] + ' required by ' + issue['unitId'])
    bundle = {'schemaVersion': 1, 'kind': 'generalsap_foundry_content', 'logicModel': MODEL,
              'game': GAME_NAME, 'sourceHash': digest(source), 'combatProfileHash': digest(profile),
              'authoredSource': deepcopy(source), 'combatProfile': deepcopy(profile),
              'itemBindings': {k: {'name': v[0], 'id': v[1]} for k, v in ITEM_BINDINGS.items()},
              'camps': output, 'counters': counters, 'identityRegistry': registry}
    report = {'schemaVersion': 1, 'errors': errors, 'evidenceIssues': evidence_issues,
              'counterRouteIssues': route_issues,
              'campCount': len(output), 'rootCount': sum(len(c['units']) for c in output),
              'counterCount': len(counters), 'productionReady': False,
              'pending': ['Live qualification of the combined candidate, including camp leashes',
                          'Separate Hold/Win and native-promotion availability rules',
                          'Complete approved camp placements and item delivery coverage']}
    bundle['validation'] = report
    bundle['bundleHash'] = digest(bundle)
    return bundle, report


def validate_bundle(bundle):
    if (bundle.get('schemaVersion') != 1 or bundle.get('kind') != 'generalsap_foundry_content'
            or bundle.get('logicModel') != MODEL or bundle.get('game') != GAME_NAME
            or bundle.get('bundleHash') != digest({k: v for k, v in bundle.items() if k != 'bundleHash'})
            or bundle.get('sourceHash') != digest(bundle.get('authoredSource'))
            or bundle.get('combatProfileHash') != digest(bundle.get('combatProfile'))):
        raise ValueError('Foundry bundle identity or contents changed')
    source = bundle['authoredSource']
    validate_logic_foundry_source(source)
    if 'playtestPoolVersion' in bundle:
        from .authoring_playtest import pool_version
        pool_version(bundle)
    if 'missionRules' in bundle:
        from .mission_readiness import validate_rules
        validate_rules(bundle['missionRules'], bundle['sourceHash'])
    authored = unique_index(source['clusters'], 'id')
    rules = unique_index(source['clusterAccessRules'], 'clusterId')
    missions = unique_index(source['missions'], 'id')
    tags = unique_index(source['clusterWeaknessTags'], 'id')
    if set(authored) != set(rules):
        raise ValueError('Authored camps and exported access rules differ')
    for cid, rule in rules.items():
        validate_authored_projection(rule, authored[cid])
    validate_registry(bundle['identityRegistry'])
    unique_index(bundle['camps'], 'clusterId')
    seen_ids = set()
    for camp in bundle['camps']:
        rule = rules.get(camp['clusterId'])
        if rule is None:
            raise ValueError('Compiled camp has no authored rule: ' + camp['clusterId'])
        tier, required, gate = camp_requirements(rule, tags)
        mission = missions.get(rule['missionId'])
        # Hashes detect byte changes, not an internally inconsistent projection.
        # Recheck the authored contract before any AP location rules are installed.
        if (mission is None or camp['mapKey'] != mission.get('mapKey', mission['id'])
                or camp['tier'] != tier or camp['requiredWeaknesses'] != required
                or camp['requiredMissionGate'] != gate):
            raise ValueError('Compiled camp differs from its authored requirements: ' + camp['clusterId'])
        entry = bundle['identityRegistry']['camps'].get(camp['clusterId'])
        if (not entry or entry['mapKey'] != camp['mapKey']
                or camp['clusterKey'] != f"c{entry['index']:02d}"):
            raise ValueError('Foundry camp differs from its identity registry')
        unique_index(camp['units'], 'rootId')
        for root in camp['units']:
            index = entry['roots'].get(root['rootId'])
            if (index is None or root['unitKey'] != f'u{index:02d}'
                    or root['apLocationId'] != cluster_unit_location_id(camp['mapKey'], entry['index'], index)
                    or root['runtimeKey'] != cluster_runtime_key(camp['mapKey'], entry['index'], index)
                    or root['apLocationId'] in seen_ids):
                raise ValueError('Foundry root differs from its reserved AP identity')
            seen_ids.add(root['apLocationId'])
            validate_loadout(root['defenderTemplate'], root['upgrades'], root['weaponSetFlags'])
    if (bundle['validation']['rootCount'] != len(seen_ids)
            or bundle['validation']['campCount'] != len(bundle['camps'])):
        raise ValueError('Foundry validation counts differ from active content')
    for counter in bundle['counters']:
        problem = attacker_configuration_problem(counter)
        if problem:
            raise ValueError(problem)
        for template in counter['defenderVariants']:
            validate_loadout(template, counter.get('defenderUpgrades', []), counter.get('defenderWeaponSetFlags', []))
    if 'techBuildings' in bundle:
        tech_list = bundle['techBuildings']
        if not isinstance(tech_list, list):
            raise ValueError('Foundry techBuildings must be a list')
        seen_tb = set()
        for tb in tech_list:
            if not isinstance(tb, dict) or tb.get('mapKey') not in MAP_SLOTS:
                raise ValueError('Invalid techBuilding entry mapKey')
            mk = tb['mapKey']
            b_idx = int(tb['buildingIndex']) if 'buildingIndex' in tb else int(str(tb.get('buildingKey', '')).removeprefix('b'))
            captured_building_location_id(mk, b_idx)
            if (mk, b_idx) in seen_tb:
                raise ValueError(f'Duplicate techBuilding entry: {mk}.b{b_idx:03d}')
            seen_tb.add((mk, b_idx))
            if not isinstance(tb.get('label'), str) or not tb['label'].strip():
                raise ValueError(f'Missing techBuilding label on {mk}.b{b_idx:03d}')
            if not isinstance(tb.get('template'), str) or not tb['template'].strip():
                raise ValueError(f'Missing techBuilding template on {mk}.b{b_idx:03d}')
            pos = tb.get('position', tb)
            number(pos.get('x'), 'techBuilding.x')
            number(pos.get('y'), 'techBuilding.y')
            tier_tb = str(tb.get('safetyTier', 'Opening')).strip().lower()
            if tier_tb not in ('opening', 'hold', 'win'):
                raise ValueError(f'Invalid techBuilding safetyTier: {tb.get("safetyTier")!r}')


def camp_access(bundle, camp, state_has, player, routes, mission_gate=None, *, unit_access=None, opening_gate=None):
    """Exact evidence first; authored group claims cannot bypass missing trials."""
    source = bundle['authoredSource']
    units = unit_rules_by_id(source)
    enemies = {e['id']: e for e in source['enemySpawnableUnits']}
    # A broad tag is supported only against every approved enemy of that tag/tier.
    for route in routes:
        if opening_gate is not None and not opening_gate(camp['mapKey'], route):
            continue
        def covered(tag):
            authored_units = {uid for group in source.get('playerUnitGroups', [])
                              if tag in group.get('coveredWeaknessTagIds', [])
                              for uid in group.get('unitIds', [])}
            if tag == 'anti_elite':
                return False  # Single-unit trials cannot establish combo rules.
            relevant = [e for e in enemies.values() if camp['tier'] in e.get('spawnPools', [])
                        and tag in e.get('clusterWeaknessTagIds', [])]
            return bool(relevant) and all(any(
                not attacker_configuration_problem(c)
                and c['tier'] == camp['tier'] and e['id'] in c['defenderFoundryIds']
                and c['defenderCount'] >= sum(root['enemyUnitId'] == e['id'] for root in camp['units'])
                and set(root['defenderTemplate'] for root in camp['units'] if root['enemyUnitId'] == e['id']) <= set(c['defenderVariants'])
                and matching_defender_loadout(c, e, camp)
                and all(v in c['defenderVariants'] for v in e.get('engineTemplateIds', []))
                and any(u['unitId'] in authored_units and unit_matches_counter(u, c)
                        and (unit_access or unit_buildable)(state_has, player, u, route)
                        for u in units.values()) for c in bundle['counters']) for e in relevant)
        if all(covered(tag) for tag in camp['requiredWeaknesses']):
            if camp['requiredMissionGate'] == 'none':
                return True
            if mission_gate and mission_gate(camp['mapKey'], camp['requiredMissionGate'], route):
                return True
    return False


def matching_defender_loadout(counter, enemy, camp):
    roots = [root for root in camp['units'] if root['enemyUnitId'] == enemy['id']]
    # A broad-tag witness for a different family is its base configuration;
    # upgraded evidence cannot silently substitute for untested base evidence.
    expected = [(root['upgrades'], root['weaponSetFlags']) for root in roots] or [([], [])]
    return all(sorted(upgrades) == sorted(counter.get('defenderUpgrades', []))
               and sorted(flags) == sorted(counter.get('defenderWeaponSetFlags', [])) for upgrades, flags in expected)


def build_seed_data(bundle, seed_id, slot_name, nonce, *, starter_generals=None, promotion_policy=None, upgrade_policy=None,
                    reward_policy=None, scope_policy=None, reinforcement_policy=None, entry_policy=None,
                    skip_camp_context_review=False, expanded_rewards_policy=None, filler_policy=None,
                    medals_required_for_boss=None, camp_check_granularity=None, pair_specific_camps=None,
                    tech_building_checks_enabled=None, per_general_victories_enabled=None, warnings=None):
    """Build the v3 candidate; callers must not publish an incomplete bundle."""
    reward_fields = None
    if reward_policy is not None:
        from .permanent_rewards import RewardPolicy, delivery_fields
        if reward_policy.get('unit_unlock_mode')=='grouped_per_general' and not scope_policy:
            raise ValueError('General-specific categories require the new roster contract')
        if upgrade_policy != {'schemaVersion': 3, 'delivery': 'free'} and not scope_policy:
            raise ValueError('Permanent rewards require the current free-upgrade catalog')
        reward_fields = delivery_fields(RewardPolicy.from_dict(reward_policy))
    validate_bundle(bundle)
    from .production import validate_starter_generals
    if starter_generals is None:
        raise ValueError('Foundry seed data requires the resolved seed starter selection')
    selected = validate_starter_generals(starter_generals)
    if scope_policy:
        from .roster_scope import validate,upgrade_policy as scoped_upgrades,validate_active_camps
        validate(scope_policy,selected)
        if skip_camp_context_review:
            for mk in MAP_SLOTS:
                mk_count = sum(r['mapKey'] == mk for r in bundle['camps'])
                if mk == 'boss' and mk_count == 0:
                    continue
                if mk_count != scope_policy['campsPerMission']:
                    raise ValueError(f"{mk}: active camp count differs from requested {scope_policy['campsPerMission']}")
        else:
            validate_active_camps(bundle,scope_policy)
        if upgrade_policy!=scoped_upgrades(scope_policy):raise ValueError('Research policy differs from roster scope')
        if reward_policy is None or reward_policy['unit_unlock_mode']!=scope_policy['units']:
            raise ValueError('New scopes require a matching permanent-reward unit mode')
    elif len(selected) != 3 or len({index // 3 for index in selected}) != 3:
        raise ValueError('Foundry seed data requires one resolved starting general per faction')
    if bundle['validation']['errors']:
        raise ValueError('Foundry content has unresolved blockers')
    result = build_slot_data_shell(seed_id, slot_name, nonce)
    result.update(version=VERSION, logicModel=MODEL, sourceHash=bundle['sourceHash'],
                  combatProfileHash=bundle['combatProfileHash'], combatProfile=bundle['combatProfile'],
                  candidateOnly=True)
    result['starterGenerals'] = list(selected)
    if promotion_policy is not None:
        from .promotions import SHUFFLED_MODEL, validate_policy
        mode = validate_policy(promotion_policy)
        if mode == 'shuffled_optional':
            from .optional_promotions import MODEL as OPTIONAL_MODEL
            if upgrade_policy != {'schemaVersion': 3, 'delivery': 'free'} and not scope_policy:
                raise ValueError('Optional promotions require the current free-upgrade catalog')
            result['logicModel'] = OPTIONAL_MODEL
        elif mode == 'shuffled':
            result['logicModel'] = SHUFFLED_MODEL  # Old readers must reject new permission semantics.
        result['promotionPolicy'] = deepcopy(promotion_policy)
    if upgrade_policy is not None:
        from .free_upgrades import policy_model
        result['upgradePolicy'] = deepcopy(upgrade_policy)
        if not scope_policy:result['logicModel'] = policy_model(upgrade_policy, result.get('promotionPolicy', {}).get('mode', 'earned'))
    if reward_fields is not None:
        result.update(reward_fields)
    if scope_policy:
        from .roster_scope import MODEL as SCOPED_MODEL
        result.update(logicModel=SCOPED_MODEL,rosterScopePolicy=deepcopy(scope_policy))
    if reinforcement_policy is not None:
        from .reinforcements import validate as validate_reinforcements, MODEL as REINFORCEMENT_MODEL
        validate_reinforcements(reinforcement_policy,selected)
        if reward_fields is None:raise ValueError('Reinforcements require permanent reward delivery')
        result.update(logicModel=REINFORCEMENT_MODEL,reinforcementPolicy=deepcopy(reinforcement_policy))
    if entry_policy is not None:
        from .mission_entries import validate as validate_entries
        validate_entries(entry_policy, selected)
        if reward_fields is None:
            raise ValueError('Mission entries require permanent reward delivery')
        result.update(logicModel='generalszh-foundry-mission-entry-v1', missionEntryPolicy=deepcopy(entry_policy))
    if reward_fields and 'supplyEconomyPolicy' in reward_fields:
        result['logicModel'] = reward_fields['logicModel']

    use_expanded_v2 = False
    if expanded_rewards_policy is not None:
        from .expanded_rewards import validate_policy as validate_expanded
        validate_expanded(expanded_rewards_policy)
        result['expandedRewardsPolicy'] = deepcopy(expanded_rewards_policy)
        use_expanded_v2 = True
    if filler_policy is not None:
        from .filler_rewards import validate_policy as validate_filler
        validate_filler(filler_policy)
        result['fillerPolicy'] = deepcopy(filler_policy)
        use_expanded_v2 = True
    if medals_required_for_boss is not None:
        if type(medals_required_for_boss) is not int or not 4 <= medals_required_for_boss <= 7:
            raise ValueError(f'medalsRequiredForBoss must be 4..7, got {medals_required_for_boss!r}')
        result['medalsRequiredForBoss'] = medals_required_for_boss
        if medals_required_for_boss != 7:
            use_expanded_v2 = True
    if camp_check_granularity is not None:
        if camp_check_granularity not in ('per_unit', 'per_camp'):
            raise ValueError(f'campCheckGranularity must be per_unit or per_camp, got {camp_check_granularity!r}')
        result['campCheckGranularity'] = camp_check_granularity
        if camp_check_granularity == 'per_camp':
            use_expanded_v2 = True
    if pair_specific_camps is not None:
        result['pairSpecificCamps'] = bool(pair_specific_camps)
        if pair_specific_camps:
            use_expanded_v2 = True
    if tech_building_checks_enabled is not None:
        result['techBuildingChecksEnabled'] = bool(tech_building_checks_enabled)
        if tech_building_checks_enabled:
            use_expanded_v2 = True
    if per_general_victories_enabled is not None:
        result['perGeneralVictoriesEnabled'] = bool(per_general_victories_enabled)
        if per_general_victories_enabled:
            use_expanded_v2 = True
    if warnings:
        result['warnings'] = [str(w) for w in warnings]
    if use_expanded_v2:
        result['logicModel'] = 'generalszh-foundry-v2-expanded-v1'

    from .native_mission_routes import native_general_can_enter
    pair_camps = bool(pair_specific_camps)
    granularity = camp_check_granularity

    for camp in bundle['camps']:
        mk = camp['mapKey']
        camp_out = deepcopy(camp)
        if granularity is not None:
            camp_out['checkMode'] = granularity
            c_idx = int(camp_out['clusterKey'][1:])
            if not pair_camps or mk == 'boss':
                if granularity == 'per_camp':
                    camp_out['clearRuntimeKey'] = cluster_clear_runtime_key(mk, c_idx)
                    camp_out['clearApLocationId'] = cluster_clear_location_id(mk, c_idx)
            else:
                pair_checks = {}
                for gen_idx in selected:
                    gen_key = GENERAL_KEYS[gen_idx]
                    if not native_general_can_enter(mk, gen_key):
                        continue
                    if granularity == 'per_camp':
                        pair_checks[gen_key] = {
                            'general': gen_idx,
                            'generalKey': gen_key,
                            'clearRuntimeKey': pair_cluster_clear_runtime_key(gen_key, mk, c_idx),
                            'clearApLocationId': pair_cluster_clear_location_id(gen_idx, mk, c_idx),
                        }
                    else:
                        pair_checks[gen_key] = {
                            'general': gen_idx,
                            'generalKey': gen_key,
                            'units': [
                                {
                                    'unitKey': u['unitKey'],
                                    'runtimeKey': pair_cluster_unit_runtime_key(gen_key, mk, c_idx, int(u['unitKey'][1:])),
                                    'apLocationId': pair_cluster_unit_location_id(gen_idx, mk, c_idx, int(u['unitKey'][1:])),
                                }
                                for u in camp_out['units']
                            ],
                        }
                camp_out['pairChecks'] = pair_checks
        result['maps'][mk]['clusters'].append(camp_out)

    if tech_building_checks_enabled:
        by_map_tb = {}
        for tb in bundle.get('techBuildings', ()):
            mk = tb['mapKey']
            if mk == 'boss':
                continue
            b_idx = int(tb['buildingIndex']) if 'buildingIndex' in tb else int(str(tb['buildingKey']).removeprefix('b'))
            pos = tb.get('position', tb)
            by_map_tb.setdefault(mk, []).append({
                'buildingKey': f'b{b_idx:03d}',
                'runtimeKey': captured_building_runtime_key(mk, b_idx),
                'apLocationId': captured_building_location_id(mk, b_idx),
                'label': tb['label'],
                'template': tb['template'],
                'position': {'x': float(pos['x']), 'y': float(pos['y'])},
                'safetyTier': tb.get('safetyTier', 'Opening'),
                'islandRestricted': bool(tb.get('islandRestricted', False)),
                'authorStatus': tb.get('authorStatus', 'authored'),
            })
        for mk, rows in by_map_tb.items():
            rows.sort(key=lambda r: r['apLocationId'])
            result['maps'][mk]['capturedBuildings'] = rows

    if per_general_victories_enabled is not None:
        for mk in MAP_SLOTS:
            if not per_general_victories_enabled or mk == 'boss':
                result['maps'][mk]['perGeneralVictories'] = []
            else:
                pgv = []
                for gen_idx in selected:
                    gen_key = GENERAL_KEYS[gen_idx]
                    if not native_general_can_enter(mk, gen_key):
                        continue
                    pgv.append({
                        'general': gen_idx,
                        'generalKey': gen_key,
                        'runtimeKey': per_general_victory_runtime_key(mk, gen_key),
                        'apLocationId': per_general_victory_location_id(mk, gen_idx),
                    })
                result['maps'][mk]['perGeneralVictories'] = pgv

    return result
