"""Synthetic mission proofs exercise rules; none qualify a real mission."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
import copy
import importlib
from types import SimpleNamespace
from unittest.mock import patch
import unittest

from test_foundry_ap_state import CollectionState, Location, MultiWorld
from test_foundry_content import c, fixtures, Route

mission = importlib.import_module('_foundry_offline.foundry_missions')
rules = importlib.import_module('_foundry_offline.rules')
readiness = importlib.import_module('_foundry_offline.foundry_readiness')
promotions = importlib.import_module('_foundry_offline.promotions')
constants = importlib.import_module('_foundry_offline.constants')


def make_bundle(tier='medium', general='Tank'):
    args = fixtures()
    source, evidence, _, profile, _ = args
    unit = source['unitBuildRules'][0]
    unit['general'] = general
    unit['sourceBuildFacts']['paths'][0]['general'] = general
    # The synthetic counter remains bound to its exact verified engine label.
    unit['allRequiredItemIds'] = ['Shared_RocketInfantry', 'Shared_WarFactoriesArmsDealers']
    unit['sourceBuildFacts']['paths'][0]['requirements'] = {'all': [
        {'item': 'Shared_RocketInfantry'}, {'item': 'Shared_WarFactoriesArmsDealers'}]}
    for row in (source['clusters'][0], source['clusterAccessRules'][0]):
        row.update(tier=tier, gate={'easy': 'none', 'medium': 'mission_hold', 'hard': 'mission_win'}[tier])
    tags = ['anti_rifle_infantry'] + (['anti_tank'] if tier == 'hard' else [])
    source['clusterWeaknessTags'] = [{'id': tag} for tag in tags]
    source['clusters'][0]['authoredRequirements']['requiredWeaknessTagIds'] = tags
    source['clusterAccessRules'][0]['authoredWeaknessTagIds'] = tags
    source['enemySpawnableUnits'][0].update(spawnPools=[tier], clusterWeaknessTagIds=tags)
    evidence['recommendations'][0]['tier'] = tier
    profile['scaling']['gameDifficulty']['medium'][tier] = copy.deepcopy(
        profile['scaling']['gameDifficulty']['medium']['easy'])
    bundle, report = c.compile_content(*args)
    assert not report['errors'], report
    return bundle


def alt(stage, general='tank', *, map_key='air_force', sciences=()):
    return mission.MissionAlternative(map_key, stage, general, 'synthetic-only', ('attacker',), sciences)


def make_world(bundle, starters=(0, 3, 6), mode=0):
    locations = {f'Cluster Unit - Air Force General c00 u{n:02d}': Location(1, address=270010000+n)
                 for n in range(1, 7)}
    locations.update({constants.mission_location_name(key): Location(1)
                      for key in constants.MAP_SLOTS})
    entrance = SimpleNamespace(access_rule=lambda state: True)
    multi = MultiWorld(1)
    world = SimpleNamespace(player=1, game=c.GAME_NAME, starter_generals=starters,
        options=SimpleNamespace(general_promotions=SimpleNamespace(value=mode)),
        uses_foundry=True, multiworld=multi, get_location=locations.__getitem__,
        get_entrance=lambda name: entrance, require_foundry_content=lambda: bundle,
        require_supported_starters=lambda: starters)
    multi.worlds[1] = world
    return world, locations, entrance, CollectionState(multi)


class MissionDefaultsTests(unittest.TestCase):
    def test_permanent_individual_rules_apply_to_both_camp_and_mission(self):
        from _foundry_offline.individual_unit_catalog import UNITS
        bundle=make_bundle('medium')
        world,locations,_,state=make_world(bundle)
        world.options.reward_mode=SimpleNamespace(value=1)
        world.options.unit_unlock_mode=SimpleNamespace(value=2)
        hold,win=alt('hold'),alt('win')
        with patch.object(mission,'PROVEN_MISSION_ALTERNATIVES',(hold,win)):
            rules.set_rules(world)
            for name in ('Shared Rocket Infantry','Shared War Factories and Arms Dealers'):
                state.prog_items[1][name]=1
            root=locations['Cluster Unit - Air Force General c00 u01']
            victory=locations[constants.mission_location_name('air_force')]
            self.assertFalse(root.access_rule(state));self.assertFalse(victory.access_rule(state))
            exact=next(row[4] for row in UNITS if row[2]=='Tank_ChinaInfantryTankHunter')
            state.prog_items[1][exact]=1
            self.assertTrue(root.access_rule(state));self.assertTrue(victory.access_rule(state))
            state.prog_items[1]['Shared War Factories and Arms Dealers']=0
            self.assertFalse(root.access_rule(state));self.assertFalse(victory.access_rule(state))

    def setUp(self):
        # This allowlist exists only inside the test; source production data is empty.
        qualifier = patch.object(mission, 'QUALIFIED_EVIDENCE_REFS', frozenset({'synthetic-only'}))
        qualifier.start()
        self.addCleanup(qualifier.stop)
        # These ownership truth tables use invented mission routes, not native
        # evidence. The real admission boundary has its own integration tests.
        admission = patch.object(mission, 'validate_route_evidence', lambda *args: None)
        admission.start()
        self.addCleanup(admission.stop)

    def test_no_real_alternatives_keeps_every_mission_unproved(self):
        self.assertEqual(mission.PROVEN_MISSION_ALTERNATIVES, ())
        bundle = make_bundle()
        report = readiness.seed_readiness(bundle, (0, 3, 6), 'shuffled')
        self.assertEqual(len(report['missionRuleGaps']), 16)
        world, locations, entrance, state = make_world(bundle, mode=1)
        rules.set_rules(world)
        for medal in constants.VICTORY_MEDAL_ITEM_NAMES.values():
            state.prog_items[1][medal] += 1
        self.assertTrue(entrance.access_rule(state))
        self.assertFalse(locations[constants.mission_location_name('boss')].access_rule(state))
        self.assertFalse(world.multiworld.completion_condition[1](state))
        state.prog_items[1]['Victory'] += 1
        self.assertTrue(world.multiworld.completion_condition[1](state))

    def test_easy_is_independent_medium_needs_hold_hard_needs_win(self):
        for tier in ('easy', 'medium', 'hard'):
            bundle = make_bundle(tier)
            world, locations, _, state = make_world(bundle)
            state.prog_items[1]['Shared Rocket Infantry'] += 1
            state.prog_items[1]['Shared War Factories and Arms Dealers'] += 1
            root = locations['Cluster Unit - Air Force General c00 u01']
            with patch.object(mission, 'PROVEN_MISSION_ALTERNATIVES', ()):
                rules.install_foundry_camp_rules(world, bundle)
                self.assertEqual(root.access_rule(state), tier == 'easy')
            with patch.object(mission, 'PROVEN_MISSION_ALTERNATIVES', (alt('hold'),)):
                rules.install_foundry_camp_rules(world, bundle)
                self.assertEqual(root.access_rule(state), tier in ('easy', 'medium'))
            with patch.object(mission, 'PROVEN_MISSION_ALTERNATIVES', (alt('hold'), alt('win'))):
                rules.install_foundry_camp_rules(world, bundle)
                # Single-unit trials never establish the Hard Anti-Elite combo.
                self.assertEqual(root.access_rule(state), tier != 'hard')

    def test_hold_win_and_counter_use_actual_unit_and_its_factory(self):
        bundle = make_bundle('hard')
        with patch.object(mission, 'PROVEN_MISSION_ALTERNATIVES', (alt('hold'), alt('win'))):
            world, locations, _, state = make_world(bundle)
            rules.set_rules(world)
            root = locations['Cluster Unit - Air Force General c00 u01']
            win = locations[constants.mission_location_name('air_force')]
            state.prog_items[1]['Shared Rocket Infantry'] += 1
            self.assertFalse(root.access_rule(state))
            self.assertFalse(win.access_rule(state))
            state.prog_items[1]['Shared War Factories and Arms Dealers'] += 1
            self.assertFalse(root.access_rule(state))  # Anti-Elite combination remains unproved.
            self.assertTrue(win.access_rule(state))
            # Neither a money item nor another general replaces the required factory.
            state.prog_items[1]['Shared War Factories and Arms Dealers'] -= 1
            state.prog_items[1]['Progressive Starting Money'] += 10
            self.assertFalse(win.access_rule(state))
            world.starter_generals = (0, 4, 6)
            self.assertFalse(win.access_rule(state))

    def test_win_needs_hold_and_win_on_same_general(self):
        bundle = make_bundle('hard')
        route = Route('China', 'Tank')
        has_all = lambda *args: True
        self.assertTrue(mission.mission_access(bundle, 'air_force', 'hold', route, has_all, 1, (alt('hold'),)))
        self.assertFalse(mission.mission_access(bundle, 'air_force', 'win', route, has_all, 1, (alt('win'),)))
        # Wrong-general proof cannot supply Hold or Win for the selected route.
        with self.assertRaises(ValueError):
            mission.mission_access(bundle, 'air_force', 'win', route, has_all, 1, (alt('hold'), alt('win', 'nuke')))
        self.assertFalse(mission.mission_access(bundle, 'laser', 'hold', route, has_all, 1, (alt('hold'),)))

    def test_real_alternatives_on_different_generals_cannot_be_combined(self):
        args = fixtures()
        unit = copy.deepcopy(args[0]['unitBuildRules'][0])
        unit.update(unitId='gla_attacker', faction='GLA', general='Toxin',
                    gameCodeLabels=['Chem_GLAInfantryRebel'])
        unit['sourceBuildFacts']['engineLabel'] = 'Chem_GLAInfantryRebel'
        unit['sourceBuildFacts']['paths'][0]['general'] = 'Toxin'
        args[0]['unitBuildRules'].append(unit)
        bundle, report = c.compile_content(*args)
        self.assertFalse(report['errors'])
        candidates = (alt('hold'), mission.MissionAlternative(
            'air_force', 'win', 'toxin', 'synthetic-only', ('gla_attacker',)))
        self.assertTrue(mission.mission_access(bundle, 'air_force', 'hold', Route('China', 'Tank'),
                                               lambda *a: True, 1, candidates))
        for route in (Route('China', 'Tank'), Route('GLA', 'Toxin')):
            self.assertFalse(mission.mission_access(bundle, 'air_force', 'win', route,
                                                   lambda *a: True, 1, candidates))

    def test_ambush_remains_a_pending_option_not_a_mandatory_gate(self):
        lead = mission.PENDING_SPECIAL_ROUTES[0]
        self.assertEqual((lead['mapKey'], lead['faction'], lead['science'], lead['qualified']),
                         ('superweapon', 'GLA', 'SCIENCE_RebelAmbush1', False))
        bundle = make_bundle()
        candidates = (alt('hold', map_key='superweapon'), alt('win', map_key='superweapon'))
        self.assertTrue(mission.mission_access(bundle, 'superweapon', 'win', Route('China', 'Tank'),
                                               lambda *a: True, 1, candidates))

    def test_shuffled_promotion_remains_separate_and_added_to_pool(self):
        bundle = make_bundle('medium', general='Infantry')
        hold = alt('hold', 'infantry', sciences=('SCIENCE_NukeLauncher',))
        win = alt('win', 'infantry')
        with patch.object(mission, 'PROVEN_MISSION_ALTERNATIVES', (hold, win)):
            world, locations, _, state = make_world(bundle, starters=(0, 4, 6), mode=1)
            rules.set_rules(world)
            state.prog_items[1]['Shared Rocket Infantry'] += 1
            state.prog_items[1]['Shared War Factories and Arms Dealers'] += 1
            rule = locations[constants.mission_location_name('air_force')].access_rule
            self.assertFalse(rule(state))
            name = promotions.promotion_item('infantry', 'SCIENCE_NukeLauncher')
            self.assertIn(name, promotions.referenced_promotion_items(bundle, world.starter_generals))
            state.prog_items[1][name] += 1
            self.assertTrue(rule(state))
            world.options.general_promotions.value = 0
            self.assertFalse(rule(state))  # Earned rank and points remain unproved.

    def test_missing_evidence_invalid_route_and_unsupported_power_rejected(self):
        bundle = make_bundle()
        bad = (mission.MissionAlternative('air_force', 'hold', 'tank', '', ('attacker',)),
               mission.MissionAlternative('air_force', 'hold', 'nuke', 'test', ('attacker',)),
               mission.MissionAlternative('air_force', 'hold', 'tank', 'test', ()),
               mission.MissionAlternative('superweapon', 'win', 'toxin', 'test', ('attacker',), ('SCIENCE_RebelAmbush1',)))
        for candidate in bad:
            with self.assertRaises(ValueError):
                mission.validate_alternatives((candidate,), bundle)
        with self.assertRaises(ValueError):
            mission.validate_alternatives((alt('hold'), alt('hold')), bundle)
        with patch.object(mission, 'QUALIFIED_EVIDENCE_REFS', frozenset()):
            with self.assertRaises(ValueError):
                mission.validate_alternatives((alt('hold'),), bundle)

    def test_readiness_uses_real_route_requirements_not_blanket_promotions(self):
        bundle = make_bundle()
        with patch.object(mission, 'PROVEN_MISSION_ALTERNATIVES', (alt('hold'), alt('win'))):
            report = readiness.seed_readiness(bundle, (0, 3, 6), 'shuffled')
            self.assertNotIn(('air_force', 'hold'), {(g['mapKey'], g['stage']) for g in report['missionRuleGaps']})
            self.assertNotIn(('air_force', 'win'), {(g['mapKey'], g['stage']) for g in report['missionRuleGaps']})
            self.assertEqual(len(report['missionRuleGaps']), 14)
            self.assertFalse(report['readyForGeneration'])


if __name__ == '__main__':
    unittest.main()
