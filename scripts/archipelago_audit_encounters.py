"""Export every Camp and Challenge roster pair as offline, directional diagnostics."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
import csv
from dataclasses import dataclass
from functools import cache
from hashlib import sha256
from io import TextIOWrapper
import json
from pathlib import Path
import re
import runpy
import sqlite3
from zipfile import ZIP_DEFLATED, ZipFile

from archipelago_audit_opening_money import field
from archipelago_build_foundry import REPO, load_compiler, read
from archipelago_generate_shared_units import blocks
from test_archipelago_general_sources import ARCHIVE_HASHES
from wnd_workbench import parse_big_index


def records(body, name, columns):
    return re.findall(r'^[ \t]*'+name+r'[ \t]*=[ \t]*'+r'[ \t]+'.join([r'(\w+)']*columns), body, re.M | re.I)


def digest_file(path):
    return sha256(path.read_bytes()).hexdigest()


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


OBJECT = re.compile(r'^(ObjectReskin|Object)[ \t]+(\w+)(?:[ \t]+(\w+))?[^\n]*\n(.*?)^End[ \t]*(?:;[^\n]*)?$', re.M | re.S | re.I)
WEAPON_SET = re.compile(r'^([ \t]*)WeaponSet[ \t]*\n(.*?)^\1End[ \t]*$', re.M | re.S | re.I)
ARMOR_SET = re.compile(r'^([ \t]*)ArmorSet[ \t]*\n(.*?)^\1End[ \t]*$', re.M | re.S | re.I)
ARMOR_MODIFIER = re.compile(r'Armor\s*=\s*(\w+)\s+(-?\d+(?:\.\d+)?)%', re.I)
COMMAND_BUTTON = re.compile(r'^[ \t]*\d+[ \t]*=[ \t]*(\w+)', re.M)
DOMAINS = {
    'ground': 'AntiGround', 'air_vehicle': 'AntiAirborneVehicle',
    'air_infantry': 'AntiAirborneInfantry', 'parachute': 'AntiParachute',
    'projectile': 'AntiProjectile', 'missile': 'AntiSmallMissile',
    'ballistic': 'AntiBallisticMissile', 'mine': 'AntiMine',
}
# ActiveBody handles these through status, subdual, heal or occupant paths.
NON_HITPOINT_DAMAGE = {'STATUS', 'SUBDUAL_MISSILE', 'SUBDUAL_VEHICLE', 'SUBDUAL_BUILDING',
                       'SUBDUAL_UNRESISTABLE', 'HEALING', 'DEPLOY', 'KILL_PILOT', 'KILLPILOT', 'KILL_GARRISONED',
                       'DISARM', 'SURRENDER', 'HACK', 'HAZARD_CLEANUP'}


@dataclass(frozen=True)
class WeaponSlot:
    name: str
    conditions: str
    sources: tuple[str, ...]


class Definitions:
    def __init__(self, root, arena=None):
        self.pins = {}
        self.objects = {}
        self.weapon = {}
        self.armor = {}
        self.menus = {}
        self.buttons = {}
        texts = {}
        for filename, expected in ARCHIVE_HASHES.items():
            path = root / filename
            raw = path.read_bytes()
            self.pins[filename] = sha256(raw).hexdigest()
            if self.pins[filename] != expected:
                raise ValueError('Unqualified retail archive: '+filename)
            for name, offset, size in parse_big_index(path):
                key = name.lower().replace('\\', '/')
                if key.endswith('.ini') and ('/object/' in key or Path(key).name in
                        ('weapon.ini', 'armor.ini', 'commandset.ini', 'commandbutton.ini')):
                    texts[key] = raw[offset:offset+size].decode('cp1252').replace('\r', '')
        loose = list((root/'Data/INI/Object').rglob('*.ini'))
        loose.extend(root/'Data/INI'/name for name in ('Weapon.ini', 'Armor.ini', 'CommandSet.ini', 'CommandButton.ini'))
        for path in sorted(p for p in loose if p.is_file()):
            rel = path.relative_to(root).as_posix()
            self.pins[rel] = digest_file(path)
            texts[rel.lower()] = path.read_text(encoding='cp1252').replace('\r', '')
        for key, body in texts.items():
            name = Path(key).name
            if '/object/' in key:
                self.merge_objects(body, key)
            elif name == 'weapon.ini':
                self.weapon.update(blocks(body, 'Weapon'))
            elif name == 'armor.ini':
                self.armor.update({name.lower(): data for name, data in blocks(body, 'Armor').items()})
            elif name == 'commandset.ini':
                self.menus.update(blocks(body, 'CommandSet'))
            elif name == 'commandbutton.ini':
                self.buttons.update(blocks(body, 'CommandButton'))
        if arena is not None:
            self.pins['arenaMapIni'] = digest_file(arena)
            self.merge_objects(arena.read_text(encoding='cp1252'), 'arena map.ini')
        self.weapons_lower = {name.lower(): name for name in self.weapon}

    def merge_objects(self, text, origin):
        for kind, name, parent, body in OBJECT.findall(text):
            layers = self.objects.setdefault(name.lower(), [])
            layers.append((name, parent if kind.lower() == 'objectreskin' else '', body, origin))

    @cache
    def object(self, label):
        # Track inheritance explicitly and retain layers that may affect weapons.
        key = label.lower()
        layers = self.objects.get(key, [])
        bodies, lineage, origins = [], [], []
        while layers and key not in lineage:
            lineage.append(key)
            bodies[:0] = [row[2] for row in layers]
            origins[:0] = [row[3] for row in layers]
            key = next((row[1].lower() for row in reversed(layers) if row[1]), '')
            layers = self.objects.get(key, [])
        return '\n'.join(bodies), lineage, origins, bool(key)

    @cache
    def facts(self, label):
        body, lineage, origins, unresolved = self.object(label)
        body = '\n'.join(line.partition(';')[0].rstrip() for line in body.splitlines())
        kind = set((field(body, 'KindOf') or '').split())
        domains = {'ground'}
        for flag, domain in (('SMALL_MISSILE', 'missile'), ('BALLISTIC_MISSILE', 'ballistic'),
                             ('PROJECTILE', 'projectile'), ('PARACHUTE', 'parachute')):
            if flag in kind:
                domains = {domain}
                break
        if kind.intersection(('MINE', 'DEMOTRAP')):
            domains.add('mine')
        if 'AIRCRAFT' in kind:
            domains.add('air_infantry' if 'INFANTRY' in kind else 'air_vehicle')
        features = set()
        for feature, pattern in {
            'stealth_or_disguise': r'\b(?:StealthUpdate|DISGUISER)\b',
            'passengers_or_garrison': r'\b(?:OpenContain|GarrisonContain|AssaultTransportContain|BattleBusContain|AllowInsideKindOf|PassengersAllowedToFire)\b',
            'children_or_spawned_weapons': r'\b(?:SpawnBehavior|SPAWNS_ARE_THE_WEAPONS|\w*SlavedUpdate|ObjectCreationUpgrade)\b',
            'special_power_or_indirect_weapon': r'\b(?:SpecialPower|SpecialAbility|SpecialAbilityUpdate|FireWeapon\w*|Demolish\w*)\b',
            'point_defense': r'\bPointDefenseLaserUpdate\b',
            'weapon_turret_or_pitch': r'\b(?:TurretTurnRate|ControlledWeaponSlots|AttackPitch)\b',
            'capture_disable_or_support': r'\b(?:CaptureBuildingUpdate|PowerPlantUpdate|HordeUpdate|EMCPulseUpdate|PropagandaTowerBehavior|RepairUpdate|ProductionUpdate)\b',
        }.items():
            if re.search(pattern, body, re.I):
                features.add(feature)
        slots, seen_conditions = [], set()
        repeated_condition = False
        for _, weapon_set in WEAPON_SET.findall(body):
            condition = (field(weapon_set, 'Conditions') or 'None').upper()
            repeated_condition = repeated_condition or condition in seen_conditions
            seen_conditions.add(condition)
            sources = {m[1]: tuple(m[2].upper().split()) for m in re.finditer(
                r'^[ \t]*AutoChooseSources[ \t]*=[ \t]*(\w+)[ \t]+([^;\n]+)', weapon_set, re.M | re.I)}
            for slot, name in records(weapon_set, 'Weapon', 2):
                if name.upper() != 'NONE':
                    slots.append(WeaponSlot(name, condition, sources.get(slot, ('FROM_PLAYER', 'FROM_SCRIPT', 'FROM_AI'))))
        if repeated_condition:
            features.add('unresolved_duplicate_weaponset_condition')
        armor_sets = [dict(armor=field(armor_set, 'Armor'), conditions=(field(armor_set, 'Conditions') or 'None').upper())
                      for _, armor_set in ARMOR_SET.findall(body)]
        return dict(origins=origins, lineage=lineage, kind=sorted(kind), domains=sorted(domains), slots=slots,
                    locomotors=sorted({name for _, name in records(body, 'Locomotor', 2)}),
                    armorSets=armor_sets,
                    autoAcquire=field(body, 'AutoAcquireEnemiesWhenIdle'),
                    features=sorted(features), unresolved=not kind or unresolved,
                    tags={'unattackable': 'UNATTACKABLE' in kind, 'immobile': 'IMMOBILE' in kind})

    @cache
    def weapon_facts(self, name):
        canonical = self.weapons_lower.get(name.lower())
        if canonical is None:
            return None
        body = self.weapon[canonical]
        damage = field(body, 'PrimaryDamage')
        amount = float(damage) if re.fullmatch(r'\d+(?:\.\d+)?', damage or '') else 0
        secondary = field(body, 'SecondaryDamage')
        damage_type = (field(body, 'DamageType') or 'EXPLOSION').upper()
        effect = damage_type.lower() if damage_type in NON_HITPOINT_DAMAGE else None
        if 'dummy' in canonical.lower():
            effect = 'dummy_weapon'
        if effect is None and amount == 0 and re.fullmatch(r'\d+(?:\.\d+)?', secondary or '') and float(secondary) > 0:
            effect = 'secondary_only_area_damage'
        projectile = field(body, 'ProjectileObject')
        if projectile and projectile.upper() == 'NONE':
            projectile = None
        return dict(domains=sorted(domain for domain, flag in DOMAINS.items()
                                   if (field(body, flag) or ('Yes' if domain == 'ground' else 'No')).upper() == 'YES'),
                    primaryDamage=damage, secondaryDamage=secondary, damageType=damage_type, indirectEffect=effect,
                    nominalDirectDamage=amount > 0 and effect is None,
                    projectile=projectile, attackRange=field(body, 'AttackRange'),
                    minimumRange=field(body, 'MinimumAttackRange'))

    @cache
    def armor_modifier(self, armor, damage_type):
        # Armor.cpp starts with 100% for every damage type. A DEFAULT line
        # replaces the entire coefficient table at its position in the block.
        body = self.armor.get(armor.lower())
        if body is None:
            return None
        modifier = 100.0
        for raw in body.splitlines():
            line = raw.partition(';')[0].strip()
            if not line:
                continue
            match = ARMOR_MODIFIER.fullmatch(line)
            if match is None:
                return None
            if match[1].upper() in ('DEFAULT', damage_type):
                modifier = float(match[2])
        return modifier

    @cache
    def target_armor(self, label, damage_type):
        if damage_type == 'UNRESISTABLE':
            return 'bypasses_armor', []
        sets = self.facts(label)['armorSets']
        conditions = {row['conditions'] for row in sets}
        if 'NONE' not in conditions or len(conditions) != len(sets) or any(not row['armor'] for row in sets):
            return 'unresolved_armor', sets
        modifiers = [{**row, 'modifierPercent': self.armor_modifier(row['armor'], damage_type)} for row in sets]
        values = {row['modifierPercent'] for row in modifiers}
        if None in values or min(values) < 0:
            return 'unresolved_armor', modifiers
        if values == {0}:
            return 'explicit_zero_percent', modifiers
        if 0 in values:
            return 'conditional_armor', modifiers
        return 'positive_armor_modifier', modifiers


def direction(definitions, attacker, target, command_sources, overrides):
    a, b = definitions.facts(attacker), definitions.facts(target)
    issues = set(a['features'])
    if a['autoAcquire'] and a['autoAcquire'].upper() not in ('YES', 'TRUE'):
        issues.add('idle_acquisition_restricted_or_disabled')
    if 'stealth_or_disguise' in b['features']:
        issues.add('target_visibility_or_detection')
    if a['tags']['immobile']:
        issues.add('immobile_firing_position')
    if len(b['domains']) > 1:
        issues.add('target_runtime_state_changes_domain')
    object_overrides = set(overrides.get('object', ())) | set(overrides.get('objectreskin', ()))
    weapon_overrides = set(overrides.get('weapon', ()))
    if object_overrides.intersection(a['lineage'] + b['lineage']):
        issues.add('map_ini_object_override')
    if any(slot.name.lower() in weapon_overrides for slot in a['slots']):
        issues.add('map_ini_weapon_override')
    if any(name.lower() in overrides.get('locomotor', ()) for name in a['locomotors'] + b['locomotors']):
        issues.add('map_ini_locomotor_override')
    if any(row['armor'] and row['armor'].lower() in overrides.get('armor', ()) for row in b['armorSets']):
        issues.add('map_ini_armor_override')
    matches, unknown_weapons, effects, blocked_by_armor = [], [], [], []
    available_domains = set()
    for slot in a['slots']:
        weapon = definitions.weapon_facts(slot.name)
        if weapon is None:
            unknown_weapons.append(slot.name)
            continue
        applicable = sorted(set(weapon['domains']).intersection(b['domains']))
        if weapon['projectile'] and weapon['projectile'].lower() in object_overrides:
            issues.add('map_ini_projectile_override')
        if weapon['nominalDirectDamage']:
            available_domains.update(weapon['domains'])
        if applicable and weapon['indirectEffect']:
            effects.append(dict(weapon=slot.name, effect=weapon['indirectEffect'], domains=applicable))
        if not applicable or not weapon['nominalDirectDamage']:
            continue
        armor_state, armor_sets = definitions.target_armor(target, weapon['damageType'])
        if b['unresolved'] or 'unresolved_duplicate_weaponset_condition' in a['features'] or any(
                issue.startswith('map_ini_') for issue in issues):
            armor_state = 'unresolved_armor'
        if armor_state == 'explicit_zero_percent':
            issues.add('explicit_armor_immunity_to_listed_weapon')
            blocked_by_armor.append(dict(weapon=slot.name, damageType=weapon['damageType'], armorModifiers=armor_sets))
            continue
        if armor_state in ('unresolved_armor', 'conditional_armor'):
            issues.add('target_armor_damage_unresolved')
        choose = sorted(set(slot.sources).intersection(command_sources))
        matches.append(dict(weapon=slot.name, weaponSet=slot.conditions, autoChoose=choose, domains=applicable,
                            attackRange=weapon['attackRange'], minimumRange=weapon['minimumRange'],
                            armorState=armor_state, armorModifiers=armor_sets))
        if not choose:
            issues.add('weapon_not_auto_selected_for_role')
        if set(applicable) != set(b['domains']):
            issues.add('direct_weapon_matches_only_some_target_states')
        if slot.conditions != 'NONE':
            issues.add('weapon_requires_runtime_condition')
        if weapon['minimumRange']:
            issues.add('minimum_weapon_range')
        if weapon['projectile']:
            issues.add('projectile_delivery_unverified')
            if 'point_defense' in b['features']:
                issues.add('target_point_defense')
    if unknown_weapons:
        issues.add('unresolved_weapon_definition')
    if available_domains and available_domains.isdisjoint(b['domains']):
        issues.add('direct_weapon_target_domain_mismatch')
    if effects:
        issues.add('indirect_weapon_effect')
    if a['unresolved'] or b['unresolved']:
        issues.add('unresolved_object_definition')
    direct = any(row['weaponSet'] == 'NONE' and row['autoChoose'] and set(row['domains']) == set(b['domains'])
                 and row['armorState'] in ('positive_armor_modifier', 'bypasses_armor')
                 for row in matches)
    unresolved = unknown_weapons or any(tag.startswith(('unresolved_', 'map_ini_')) for tag in issues)
    if unresolved:
        status = 'unresolved_source'
    elif b['tags']['unattackable']:
        status = 'untargetable'
        issues.add('target_kindof_unattackable')
    elif direct:
        status = 'direct_weapon_candidate'
    elif matches and all(row['armorState'] == 'unresolved_armor' for row in matches):
        status = 'unresolved_source'
    elif matches:
        status = 'conditional_weapon_candidate'
    elif effects or set(a['features']).intersection(('passengers_or_garrison', 'children_or_spawned_weapons',
                                          'special_power_or_indirect_weapon', 'point_defense', 'capture_disable_or_support')):
        status = 'indirect_or_support_unresolved'
    elif not a['slots']:
        status = 'no_direct_weapon_defined'
    elif blocked_by_armor:
        status = 'listed_direct_weapons_blocked_by_armor'
    else:
        status = 'no_matching_direct_weapon'
    return status, dict(issues=sorted(issues), matches=matches, indirectWeapons=effects, armorBlockedWeapons=blocked_by_armor,
                        unknownWeapons=sorted(set(unknown_weapons)))


def range_issue(status, details, other_status, other_details):
    def ground_range(rows):
        return max((float(row['attackRange']) for row in rows if row['weaponSet'] == 'NONE'
                    and row['autoChoose'] and 'ground' in row['domains']
                    and row['armorState'] in ('positive_armor_modifier', 'bypasses_armor')
                    and re.fullmatch(r'\d+(?:\.\d+)?', row['attackRange'] or '')), default=None)

    if status == other_status == 'direct_weapon_candidate':
        own, other = ground_range(details['matches']), ground_range(other_details['matches'])
        if own is not None and other is not None and own < other:
            details['issues'].append('shorter_nominal_ground_range')


def native_context(enemy):
    sources = enemy.get('sources', [])
    source_types = sorted({row['source'] for row in sources})
    if source_types == ['possible-native-purchase']:
        return 'native_purchase_candidate'
    placements = [row for row in sources if row['source'] == 'placed']
    if placements and len(placements) == len(sources) and all(row.get('neutralOrUnresolved') for row in placements):
        return 'neutral_environment_or_objective'
    if placements and any(not row.get('neutralOrUnresolved') and row.get('enabled', True) for row in placements):
        return 'includes_enabled_enemy_placement'
    return 'script_or_team_context_conditional'


def player_roster(definitions):
    load_compiler()
    from _foundry_offline.economy_openings import STARTS
    from _foundry_offline.individual_unit_catalog import UNITS
    from _foundry_offline.production import GENERAL_KEYS

    by_general = {}
    for index, general in enumerate(GENERAL_KEYS):
        start, = (row for row in STARTS if row.general == general)
        roster = defaultdict(set)
        for label in (start.command_center, start.builder, start.supply, start.free_collector, start.power):
            if label:
                roster[label].add('reviewed_start_or_economy')
        for _, _, label, unit_general, *_ in UNITS:
            if unit_general == index:
                roster[label].add('exact_ap_unit_catalog')
        pending, scanned = list(roster), set()
        while pending:
            label = pending.pop()
            if label in scanned:
                continue
            scanned.add(label)
            body, *_ = definitions.object(label)
            for menu in set(records(body, '(?:CommandSet|CommandSetUpgrade)', 1)):
                for button in COMMAND_BUTTON.findall(definitions.menus.get(menu, '')):
                    button_body = definitions.buttons.get(button, '')
                    child = field(button_body, 'Object')
                    if child and field(button_body, 'Command') in ('DOZER_CONSTRUCT', 'UNIT_BUILD'):
                        roster[child].add('native_production_menu')
                        pending.append(child)
        by_general[general] = {key: sorted(roles) for key, roles in sorted(roster.items())}
    return by_general


SCHEMA = '''
CREATE TABLE roster (scope TEXT, role TEXT, id TEXT, template TEXT, metadata TEXT, PRIMARY KEY(scope, role, id));
CREATE TABLE encounter (
    scope TEXT, map_key TEXT, player_general TEXT, player_id TEXT, defender_id TEXT,
    encounter_context TEXT, planner_matchup_id TEXT, planner_skip TEXT,
    player_to_defender TEXT, defender_to_player TEXT, player_details TEXT, defender_details TEXT,
    PRIMARY KEY(scope, map_key, player_general, player_id, defender_id)
);
CREATE INDEX by_pair ON encounter (scope, player_id, defender_id);
CREATE INDEX by_direction ON encounter (scope, player_to_defender, defender_to_player);
'''


def populate(db, lab, skip_reason, lab_definitions, challenge, native_definitions):
    from _foundry_offline.native_mission_routes import native_general_can_enter

    db.executescript(SCHEMA)
    coverage = []

    def register(scope, role, identity, template, metadata, definitions):
        facts = definitions.facts(template)
        stored_facts = {**facts, 'slots': [{'weapon': slot.name, 'conditions': slot.conditions,
            'autoChooseSources': slot.sources, 'definition': definitions.weapon_facts(slot.name)} for slot in facts['slots']]}
        db.execute('INSERT INTO roster VALUES (?,?,?,?,?)', (scope, role, identity, template, encode({**metadata, 'facts': stored_facts})))

    def add(scope, map_key, general, player_id, defender_id, player, defender, definitions, overrides, context,
            planned=None, skipped=None, variant=False):
        sources = ('FROM_AI', 'FROM_SCRIPT') if scope == 'authored_camp' else ('FROM_PLAYER', 'FROM_AI')
        forward, fd = direction(definitions, player, defender, sources, overrides)
        reverse, rd = direction(definitions, defender, player, ('FROM_AI', 'FROM_SCRIPT'), overrides)
        range_issue(forward, fd, reverse, rd)
        range_issue(reverse, rd, forward, fd)
        if variant:
            for detail in (fd, rd):
                detail['issues'].append('camp_variant_loadout_activation_unverified')
        db.execute('INSERT INTO encounter VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
            (scope, map_key, general, player_id, defender_id, context, planned, skipped, forward, reverse, encode(fd), encode(rd)))

    attackers, defenders = lab['attackerUnitRows'], lab['enemyDefenderRows']
    plan = {(row['attackerUnitId'], row['enemyDefenderId']): row['id'] for row in lab['matchups']}
    if len(plan) != len(lab['matchups']) or not attackers or not defenders or any(not r['spawnTier'] for r in defenders):
        raise ValueError('Expected a complete authored-camp plan')
    skipped_counts = Counter()
    for a in attackers:
        register('authored_camp', 'player', a['id'], a['combatLabSpawnTemplate'], a, lab_definitions)
    for b in defenders:
        register('authored_camp', 'defender', b['id'], b['combatLabSpawnTemplate'], b, lab_definitions)
    for a in attackers:
        for b in defenders:
            reasons = skip_reason(a, b)
            key = a['id'], b['id']
            if bool(reasons) == (key in plan):
                raise ValueError(f'Planner coverage or inclusion drift at {key}')
            if reasons:
                skipped_counts[reasons] += 1
            variant = bool(a.get('combatLabUpgrade') or b.get('combatLabUpgrade') or b.get('combatLabUpgrades'))
            add('authored_camp', b['mapKey'], '', *key, a['combatLabSpawnTemplate'], b['combatLabSpawnTemplate'],
                lab_definitions, {}, 'authored_'+b['spawnTier']+'_camp', plan.get(key), reasons, variant)
    if skipped_counts != lab['skippedMatchupCounts']:
        raise ValueError('Planner exclusion reasons differ from its frozen receipt')
    coverage.append(dict(scope='authored_camp', playerSize=len(attackers), defenderSize=len(defenders),
                         pairs=len(attackers)*len(defenders), plannerIncluded=len(plan), plannerSkipped=dict(skipped_counts)))

    player_by_general = player_roster(native_definitions)
    for general, roster in player_by_general.items():
        for label, roles in roster.items():
            register('challenge', 'player', general+'/'+label, label, {'general': general, 'sources': roles}, native_definitions)
    excluded_routes = []
    for map_key, map_data in sorted(challenge['maps'].items()):
        roster = sorted(map_data['templates'], key=lambda row: row['template'])
        if not roster:
            raise ValueError('Missing Challenge roster: '+map_key)
        map_ini = map_data.get('mapIni') or {}
        overrides = {kind.lower(): [label.lower() for label in labels]
                     for kind, labels in (map_ini.get('overrides') or {}).items()}
        for enemy in roster:
            label = enemy['template']
            register('challenge', 'defender', map_key+'/'+label, label, enemy, native_definitions)
        for general, roster_by_general in player_by_general.items():
            if not native_general_can_enter(map_key, general):
                excluded_routes.append(dict(mapKey=map_key, playerGeneral=general))
                continue
            for player in roster_by_general:
                for enemy in roster:
                    label = enemy['template']
                    add('challenge', map_key, general, general+'/'+player, map_key+'/'+label, player, label,
                        native_definitions, overrides, native_context(enemy))
            coverage.append(dict(scope='challenge', mapKey=map_key, playerGeneral=general,
                                 playerSize=len(roster_by_general), defenderSize=len(roster), pairs=len(roster_by_general)*len(roster)))
    return coverage, excluded_routes


def verify(db, coverage):
    expected = Counter()
    for row in coverage:
        expected[(row['scope'], row.get('mapKey', ''), row.get('playerGeneral', ''))] += row['pairs']
    actual = {(scope, map_key, general): count for scope, map_key, general, count in db.execute('''
        SELECT scope, CASE WHEN scope='challenge' THEN map_key ELSE '' END, player_general, COUNT(*) FROM encounter
        GROUP BY 1,2,3''')}
    if actual != expected or len([row for row in coverage if row['scope'] == 'challenge']) != 65:
        raise ValueError('Encounter table does not cover the exact roster product for all 65 legal routes')
    for row in coverage:
        scope, map_key, general = row['scope'], row.get('mapKey', ''), row.get('playerGeneral', '')
        missing = db.execute('''SELECT COUNT(*) FROM roster p CROSS JOIN roster d
            LEFT JOIN encounter e ON e.scope=p.scope AND e.player_id=p.id AND e.defender_id=d.id
              AND e.map_key=COALESCE(json_extract(d.metadata,'$.mapKey'),?) AND e.player_general=?
            WHERE p.role='player' AND d.role='defender' AND p.scope=? AND d.scope=?
              AND (p.scope='authored_camp' OR (p.id LIKE ? AND d.id LIKE ?)) AND e.player_id IS NULL''',
            (map_key, general, scope, scope, general+'/%', map_key+'/%')).fetchone()[0]
        if missing:
            raise ValueError(f'{missing} exact roster pairs missing for {scope}/{map_key}/{general}')
    results = {}
    for scope in ('authored_camp', 'challenge'):
        results[scope] = dict(pairs=sum(count for key,count in actual.items() if key[0] == scope), directions={})
        for column in ('player_to_defender','defender_to_player'):
            results[scope]['directions'][column] = dict(db.execute(f'''SELECT {column}, COUNT(*) FROM encounter
                WHERE scope=? GROUP BY {column}''', (scope,)))
        results[scope]['differentDirectionalStatuses'] = db.execute('''SELECT COUNT(*) FROM encounter
            WHERE scope=? AND player_to_defender<>defender_to_player''', (scope,)).fetchone()[0]
        if not results[scope]['differentDirectionalStatuses']:
            raise ValueError('Directional targeting asymmetry has disappeared: '+scope)
    return results


def export_csv(db, path):
    query = '''SELECT e.scope, e.map_key, e.player_general, e.encounter_context,
        p.template, d.template, e.player_id, e.defender_id, e.planner_matchup_id, e.planner_skip,
        e.player_to_defender, e.defender_to_player, e.player_details, e.defender_details
        FROM encounter e JOIN roster p ON p.scope=e.scope AND p.role='player' AND p.id=e.player_id
        JOIN roster d ON d.scope=e.scope AND d.role='defender' AND d.id=e.defender_id
        ORDER BY e.scope, e.map_key, e.player_general, e.player_id, e.defender_id'''
    with ZipFile(path, 'x', compression=ZIP_DEFLATED) as archive:
        with archive.open('encounters.csv', 'w') as raw, TextIOWrapper(raw, encoding='utf-8', newline='') as output:
            rows = csv.writer(output)
            rows.writerow(('scope', 'map', 'player_general', 'context', 'player_template', 'defender_template',
                'player_id', 'defender_id', 'camp_plan_id', 'camp_plan_skip', 'player_to_defender', 'defender_to_player',
                'player_issues', 'defender_issues', 'player_candidate_weapons', 'defender_candidate_weapons'))
            for *columns, player, defender in db.execute(query):
                details = [json.loads(player), json.loads(defender)]
                rows.writerow((*columns, *('|'.join(value['issues']) for value in details),
                    *('|'.join(dict.fromkeys(row['weapon'] for row in value['matches'])) for value in details)))


def readme(result):
    camp = result['coverage'][0]
    native = result['results']['challenge']
    total = camp['pairs'] + native['pairs']
    return f'''# GeneralsAP encounter audit

{total:,} pairs and {total*2:,} directional checks. These are offline source diagnostics.

- **Authored camps**: {camp['playerSize']} frozen attacker identities × {camp['defenderSize']} camp defender variants = {camp['pairs']:,} pairs. Includes {camp['plannerIncluded']:,} planner-selected pairs and {sum(camp['plannerSkipped'].values()):,} planner skips. The plan is separate from the trial ledger. A skipped row remains visible and carries the planner's reason.
- **Challenge**: {native['pairs']:,} pairs across 65 legal Normal player-general and map routes. The player roster combines exact AP unit IDs, reviewed starts and native production-menu candidates. The map roster includes native teams, placements, script creations, conditional civilians and production candidates. Team and build-list declarations can include entries whose Normal activation remains unproved.

`encounters.csv.zip` includes every pair, both directions, and flagged issues. The ZIP contains one CSV with exact template and roster IDs. `encounters.sqlite3` adds provenance, context and weapon diagnostics. `summary.json` contains exact products, source hashes, exclusions and status counts. The archive contains source diagnostics only. No combat outcomes or playable Hold/Win proofs were generated.

## Status and issues

- `direct_weapon_candidate` means a base weapon has positive nominal damage, an eligible command source, a compatible configured target domain and a positive modifier in every parsed target armor state. Runtime acquisition, starting positions, pathing, weapon timing, scripted orders and survival remain open.
- `conditional_weapon_candidate` means the matching weapon may require a selected mode, a manual command, an upgrade or a particular target state. Inspect `matches` for the conditions and domains.
- `indirect_or_support_unresolved` includes passenger and garrison weapons, spawned children, point defense, status effects, subdual, secondary-only area effects, dummy weapons, repairs and special powers. `no_direct_weapon_defined` and `no_matching_direct_weapon` describe the inspected gun configuration only. `untargetable` records the target template flag.
- `listed_direct_weapons_blocked_by_armor` records positive-primary-damage weapon slots that match the target domain but have a 0% modifier in every listed target armor state. `armorBlockedWeapons` gives the exact weapon, damage type and modifiers. Mixed or unresolved armor gets an issue instead of a zero-percent finding. This does not cover other damage sources or live abilities.
- `unresolved_source` covers missing object or weapon data, ambiguous definitions and affected map INI overrides. `encounter_context` distinguishes enabled enemy placements, conditional script or team contexts, neutral environmental objects and purchase candidates. These labels describe origins, with no implied hostile target or dispatch.
- Direction issues expose minimum range, smaller nominal ground range, projectile delivery, stealth and detection, restricted idle acquisition, turret/pitch, conditional loadouts and specific override dependencies. A range difference is a property of the named weapons, with no inference about kiting or outcome.

## Look up Tank versus the Boss Rocket Buggy

Run in SQLite against `encounters.sqlite3`. The two JSON columns show the listed weapons, ranges, matching domains and issues.

```sql
SELECT player_id, defender_id, encounter_context, player_to_defender, defender_to_player,
       player_details, defender_details
FROM encounter
WHERE scope = 'challenge' AND map_key = 'boss' AND player_general = 'tank'
  AND player_id = 'tank/Tank_ChinaTankBattleMaster'
  AND defender_id = 'boss/Boss_VehicleRocketBuggy';
```

Join `roster` on `scope` and `id`, selecting `role='player'` or `role='defender'` to inspect a template. Its `metadata` holds the exact sources, weapon definitions and, for camps, the general aliases, loadouts and tier. Find rows that need further source review with `player_to_defender='unresolved_source' OR defender_to_player='unresolved_source'`.
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('lab-plan', 'lab-root', 'challenge-context', 'challenge-root', 'out'):
        parser.add_argument('--'+name, required=True, type=Path)
    args = parser.parse_args()
    lab, challenge = read(args.lab_plan), read(args.challenge_context)
    if lab['schemaVersion'] != 6 or lab.get('generatedBy') != 'scripts/archipelago_plan_combat_lab.py':
        raise ValueError('Expected a version-6 Combat Lab authored-camp plan')
    if set(challenge['maps']) != {'air_force', 'laser', 'superweapon', 'tank', 'nuke', 'toxin', 'stealth', 'boss'}:
        raise ValueError('Expected the exact eight Challenge map contexts')
    if challenge['definitionHashes'] != ARCHIVE_HASHES:
        raise ValueError('Challenge context was extracted from different retail definitions')
    planner = args.lab_plan.resolve().parents[2] / lab['generatedBy']
    skip_reason = runpy.run_path(str(planner))['skip_matchup_reason']
    lab_defs = Definitions(args.lab_root, args.lab_root/'Maps/CombatLabArena/map.ini')
    native_defs = Definitions(args.challenge_root)
    load_compiler()
    args.out.mkdir(exist_ok=False)
    with closing(sqlite3.connect(args.out/'encounters.sqlite3')) as db, db:
        coverage, excluded = populate(db, lab, skip_reason, lab_defs, challenge, native_defs)
        scope_results = verify(db, coverage)
        export_csv(db, args.out/'encounters.csv.zip')
    result = dict(schemaVersion=1, gameplayQualified=False, holdWinQualified=False,
                  sources=dict(labPlan=digest_file(args.lab_plan), labPlanner=digest_file(planner),
                               challengeContext=digest_file(args.challenge_context), campLoadedData=lab_defs.pins,
                               challengeLoadedData=native_defs.pins), coverage=coverage, results=scope_results,
                  excludedNativeRoutes=excluded, campRosterExclusions=lab['excludedUnitLabels'],
                  rejectedCampDefenderVariants=lab['rejectedEnemyVariants'],
                  pendingCampUpgradeVariants=lab['defenderUpgradeVariantRequests'],
                  limitations=['Static weapon-domain and source checks. A candidate is neither an attack nor an outcome.',
                               'Live acquisition, orders, stance, geometry, changed armor state, firing chains, strike arrival, pathing, damage, mods and survival are unverified.',
                               'Challenge rows join native map-side contexts to possible starts and menus, pending AP permissions and production.',
                               'Camp rows preserve planner tiers, variants, local arena overrides and skips. They supply no Challenge outcomes.'])
    (args.out/'summary.json').write_text(json.dumps(result, indent=2, sort_keys=True)+'\n', encoding='utf-8')
    (args.out/'README.md').write_text(readme(result), encoding='utf-8')
    print(json.dumps(scope_results, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
