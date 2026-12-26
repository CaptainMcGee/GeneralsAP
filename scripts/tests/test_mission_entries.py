"""Entry permissions on real AP states. Synthetic camps do not prove gameplay."""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import sys
from types import SimpleNamespace
import random
import unittest

_THIS_DIR = str(Path(__file__).resolve().parent)
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from test_foundry_ap_state import MultiWorld, CollectionState, Location, ensure_real_ap_autoworld
from test_foundry_content import c, fixtures
from _foundry_offline import mission_entries as e
from _foundry_offline.production import GENERAL_KEYS
from _foundry_offline.rules import foundry_routes, install_foundry_camp_rules
from _foundry_offline.items import ITEM_NAME_TO_ID, DEFAULT_ITEM_CLASSIFICATIONS
from _foundry_offline.permanent_rewards import RewardPolicy, PoolMismatch
from _foundry_offline.reward_pool import plan_pool


class MissionEntryTests(unittest.TestCase):
    def setUp(self) -> None:
        ensure_real_ap_autoworld()
    def policy(self, mode='shared', roster=(0, 3, 6)):
        return e.validate(dict(schemaVersion=1, mode=mode, startingGeneral=3,
                               startingOpponent='air_force', enabledGenerals=list(roster)))

    def state(self):
        multi = MultiWorld(1)
        multi.worlds[1] = SimpleNamespace(game=c.GAME_NAME)
        return CollectionState(multi)

    def give(self, state, *names):
        for name in names:
            state.prog_items[1][name] += 1

    def test_catalog_is_disjoint_and_complete(self):
        self.assertEqual(len(e.ITEM_IDS), 9 + 7 + 56)
        self.assertEqual(len(ITEM_NAME_TO_ID.values()), len(set(ITEM_NAME_TO_ID.values())))
        self.assertTrue(all(DEFAULT_ITEM_CLASSIFICATIONS[n].name == 'progression' for n in e.ITEM_IDS))
        self.assertNotIn('Mission Entry: boss', e.ITEM_IDS)

    def test_shared_receipts_order_repeat_and_reconnect(self):
        policy = self.policy(roster=tuple(range(9)))
        a, b = self.state(), self.state()
        self.give(a, e.general_item('tank'))
        self.assertFalse(e.can_enter(policy, a, 1, 'tank', 'air_force'))
        self.give(a, e.entry_item('air_force'))
        self.give(b, e.entry_item('air_force'), e.general_item('tank'))
        for state in (a, b, a.copy()):
            self.assertTrue(e.can_enter(policy, state, 1, 'tank', 'air_force'))
            self.assertFalse(e.can_enter(policy, state, 1, 'toxin', 'air_force'))
            self.assertFalse(e.can_enter(policy, state, 1, 'tank', 'laser'))
            self.give(state, e.general_item('toxin'), e.general_item('tank'))
            self.assertTrue(e.can_enter(policy, state, 1, 'toxin', 'air_force'))
            self.give(state, e.entry_item('tank'))
            self.assertFalse(e.can_enter(policy, state, 1, 'tank', 'tank'))
            self.assertTrue(e.can_enter(policy, state, 1, 'toxin', 'tank'))

    def test_pair_mode_never_shares_opponent_permission(self):
        policy = self.policy('pair_specific')
        state = self.state()
        self.give(state, *e.starting_items(policy), e.general_item('toxin'))
        self.assertTrue(e.can_enter(policy, state, 1, 'tank', 'air_force'))
        self.assertFalse(e.can_enter(policy, state, 1, 'toxin', 'air_force'))
        self.give(state, e.entry_item('air_force', 'toxin'))
        self.assertTrue(e.can_enter(policy, state, 1, 'toxin', 'air_force'))

    def test_seven_medals_admit_boss_without_victory(self):
        state = self.state(); policy = self.policy()
        self.give(state, e.general_item('tank'))
        medals = list(e.VICTORY_MEDAL_ITEM_NAMES.values())
        self.give(state, *medals[:6])
        self.assertFalse(e.can_enter(policy, state, 1, 'tank', 'boss'))
        self.give(state, medals[6])
        self.assertTrue(e.can_enter(policy, state, 1, 'tank', 'boss'))
        self.assertFalse(state.has('Victory', 1))
        self.assertFalse(e.can_enter(policy, state, 1, 'toxin', 'boss'))

    def test_seeded_start_and_pool_budget_do_not_drop_rewards(self):
        for mode in ('shared', 'pair_specific'):
            a = e.make_policy(mode, tuple(range(9)), random.Random(42))
            self.assertEqual(a, e.make_policy(mode, tuple(range(9)), random.Random(42)))
            self.assertEqual(len(e.pool_items(a)), 16 if mode == 'shared' else 65)
            self.assertEqual(len(e.starting_items(a)), 2)
        bundle, _ = c.compile_content(*fixtures())
        policy = replace(RewardPolicy(), initial_cash=5000)
        reports = []
        for entry in (None, self.policy(), self.policy('pair_specific')):
            before = Counter(e.starting_items(entry)) if entry else {}
            with self.assertRaises(PoolMismatch) as error:
                plan_pool(bundle, policy, (0, 3, 6), precollected=before, entry_policy=entry)
            reports.append(error.exception.report)
        self.assertEqual(reports[1]['itemCount'] - reports[0]['itemCount'], 8)
        self.assertEqual(reports[2]['itemCount'] - reports[0]['itemCount'], 19)

    def test_camp_counter_and_entry_must_use_same_owned_general(self):
        bundle, _ = c.compile_content(*fixtures())
        locations = {f'Cluster Unit - Air Force General c00 u{n:02d}': Location(1, address=270010000+n)
                     for n in range(1, 7)}
        world = SimpleNamespace(player=1, starter_generals=(0, 3, 6),
            _mission_entry_policy=self.policy('pair_specific'), get_location=locations.__getitem__)
        install_foundry_camp_rules(world, bundle)
        rule = next(iter(locations.values())).access_rule
        state = self.state()
        self.give(state, 'Shared Rocket Infantry', e.general_item('tank'),
                  e.general_item('toxin'), e.entry_item('air_force', 'toxin'))
        self.assertFalse(rule(state))
        self.give(state, e.entry_item('air_force', 'tank'))
        self.assertTrue(rule(state))
        self.assertEqual([r.general for r in foundry_routes(world, state, map_key='air_force')], ['Tank', 'Toxin'])
        # Unmarked historical fixture continues using its recorded three generals.
        del world._mission_entry_policy
        self.assertEqual(len(foundry_routes(world, self.state())), 3)
        legacy = self.state(); self.give(legacy, 'Shared Rocket Infantry')
        self.assertTrue(rule(legacy))

    def test_slot_serialization_is_versioned_and_copied(self):
        bundle, _ = c.compile_content(*fixtures())
        policy = self.policy()
        payload = c.build_seed_data(bundle, 'offline', 'tester', 'nonce', starter_generals=(0, 3, 6),
            upgrade_policy={'schemaVersion': 3, 'delivery': 'free'},
            reward_policy=RewardPolicy().to_dict(), entry_policy=policy)
        self.assertEqual(payload['logicModel'], 'generalszh-foundry-mission-entry-v1')
        self.assertEqual(payload['missionEntryPolicy'], policy)
        payload['missionEntryPolicy']['enabledGenerals'].append(8)
        self.assertEqual(policy['enabledGenerals'], [0, 3, 6])
        legacy = c.build_seed_data(bundle, 'offline', 'tester', 'nonce', starter_generals=(0, 3, 6))
        self.assertNotIn('missionEntryPolicy', legacy)

    def test_single_player_first_opportunity_and_external_world_boundary(self):
        from BaseClasses import Region
        multi = MultiWorld(1)
        multi.worlds[1] = SimpleNamespace(game=c.GAME_NAME)
        region = Region('Menu', 1, multi)
        multi.worlds[1].origin_region_name = 'Menu'
        multi.worlds[1].explicit_indirect_conditions = False
        multi.worlds[1].get_region = lambda name: region
        multi.regions.append(region)
        location = Location(1, 'real check', 270000000, region)
        region.locations.append(location)
        location.access_rule = lambda state: state.has('Shared Rocket Infantry', 1)
        world = SimpleNamespace(multiworld=multi, player=1)
        with self.assertRaisesRegex(ValueError, 'no reachable first check'):
            e.validate_start_opportunity(world)
        location.access_rule = lambda state: True
        e.validate_start_opportunity(world)
        location.access_rule = lambda state: False
        multi.players = 2
        e.validate_start_opportunity(world)

    def test_labelled_full_seed_refuses_partial_content(self):
        bundle, _ = c.compile_content(*fixtures())
        world = SimpleNamespace(starter_generals=(0,3,6), _mission_entry_policy=self.policy(),
            options=SimpleNamespace(reward_mode=SimpleNamespace(value=1)), uses_foundry=True,
            require_foundry_content=lambda:bundle)
        with self.assertRaisesRegex(ValueError, 'all eight maps'):
            e.validate_estimate_content(world)

    def test_actual_world_selects_one_pair_and_keeps_exact_pool(self):
        from unittest.mock import patch
        from _foundry_offline.world import GeneralsZHWorld
        from _foundry_offline import options
        from test_foundry_registered_world import synthetic_bundle
        from test_reward_registered_world import package_bundle
        legacy = package_bundle()
        count = sum(len(camp['units']) for camp in legacy['camps']) + 7
        bundle = synthetic_bundle(root_count=count,
            source_transform=lambda source: source['unitBuildRules'][0].update(sourceUnlockGroupIds=['Shared_RocketInfantry']))
        multi = MultiWorld(1); multi.set_seed(42)
        world = GeneralsZHWorld(multi, 1); multi.worlds[1] = world
        multi.state = CollectionState(multi)
        world.options = SimpleNamespace(**{name: cls.from_any(cls.default)
            for name, cls in GeneralsZHWorld.options_dataclass.type_hints.items()})
        world.options.reward_mode = options.RewardMode.from_any('permanent')
        # The synthetic camp has no priced opening. Exercise map-entry selection at native cash.
        world.options.initial_cash = GeneralsZHWorld.options_dataclass.type_hints['initial_cash'].from_any('native')
        world.options.start_inventory.value = {'Shared Rocket Infantry': 1}
        multi.push_precollected(world.create_item('Shared Rocket Infantry'))
        world.require_foundry_content = lambda: bundle
        world.configure_starter_generals((0, 3, 6))
        # Only the independent evidence preflight is stubbed on synthetic data;
        # selection, AP precollection, pool planning and creation are production hooks.
        with patch('_foundry_offline.world.progression_gaps', return_value=[]):
            world.generate_early()
        policy = e.selected(world)
        self.assertEqual(Counter(item.name for item in multi.precollected_items[1]),
                         Counter((*e.starting_items(policy), 'Shared Rocket Infantry')))
        self.assertEqual((policy['startingGeneral'], policy['startingOpponent']), (3, 'air_force'))
        world.create_items()
        self.assertEqual(len(multi.itempool), 7 + count)
        self.assertFalse(set(e.starting_items(policy)) & {item.name for item in multi.itempool})
        self.assertTrue(all(item.advancement for item in multi.itempool if item.name in e.ITEM_IDS))
        world.options.mission_entry_mode = options.MissionEntryMode.from_any('pair_specific')
        with self.assertRaisesRegex(ValueError, 'changed after generation'):
            world.generate_early()

    def test_reachable_filter_has_one_seeded_draw_and_never_rerolls(self):
        class OneDraw:
            calls = 0
            def choice(self, choices):
                self.calls += 1
                self.choices = list(choices)
                return choices[-1]
        rng = OneDraw()
        policy = e.make_policy('shared', tuple(range(9)), rng,
            reachable=lambda g, m: (g, m) in ((0, 'tank'), (6, 'laser')))
        self.assertEqual(rng.calls, 1)
        self.assertEqual(rng.choices, [(0, 'tank'), (6, 'laser')])
        self.assertEqual((policy['startingGeneral'], policy['startingOpponent']), (6, 'laser'))
        blocked = OneDraw()
        with self.assertRaisesRegex(ValueError, 'No legal starting pair'):
            e.make_policy('shared', (0,3,6), blocked, reachable=lambda *_: False)
        self.assertEqual(blocked.calls, 0)
        e.make_policy('shared', (0,3,6), blocked, reachable=lambda *_: False, allow_external_start=True)
        self.assertEqual(blocked.calls, 1)

    def test_predicate_uses_authored_map_and_actual_starting_permissions(self):
        from _foundry_offline.mission_entries import start_predicate
        import json
        for opponent in ('air_force', 'laser'):
            args = fixtures()
            if opponent == 'laser':
                args = json.loads(json.dumps(args).replace('AirF_AmericaInfantryRanger', 'Lazr_AmericaInfantryRanger'))
                args[0]['unitBuildRules'][1]['general'] = 'Laser'
                args[0]['unitBuildRules'][1]['sourceBuildFacts']['paths'][0]['general'] = 'Laser'
            args[0]['missions'][0].update(id=opponent, mapKey=opponent)
            args[0]['clusterAccessRules'][0]['missionId'] = opponent
            args[2]['camps']['test_camp']['mapKey'] = opponent
            bundle, _ = c.compile_content(*args)
            multi = MultiWorld(1)
            world = SimpleNamespace(player=1, starter_generals=(0,3,6), options=SimpleNamespace(
                start_inventory=SimpleNamespace(value={})), multiworld=multi,
                require_foundry_content=lambda:bundle)
            multi.worlds[1] = SimpleNamespace(game=c.GAME_NAME)
            predicate = start_predicate(world)
            self.assertFalse(predicate(3, opponent))
            world.options.start_inventory.value = {'Shared Rocket Infantry':1}
            predicate = start_predicate(world)
            self.assertTrue(predicate(3, opponent), (opponent, bundle['validation'], bundle['camps']))
            self.assertFalse(predicate(6, opponent))
            policy = e.make_policy('shared', (0,3,6), random.Random(8), reachable=predicate)
            self.assertEqual((policy['startingGeneral'], policy['startingOpponent']), (3, opponent))

    def test_existing_reward_default_reaches_original_evidence_boundary(self):
        from unittest.mock import patch
        from _foundry_offline.world import GeneralsZHWorld
        bundle, _ = c.compile_content(*fixtures())
        multi = MultiWorld(1); multi.set_seed(42)
        world = GeneralsZHWorld(multi, 1); multi.worlds[1] = world
        world.options = SimpleNamespace(**{name: cls.from_any(cls.default)
            for name, cls in GeneralsZHWorld.options_dataclass.type_hints.items()})
        world.require_foundry_content = lambda: bundle
        world.configure_starter_generals((0,3,6))
        with patch('_foundry_offline.world.progression_gaps', return_value=['ORIGINAL EVIDENCE GATE']):
            with self.assertRaisesRegex(ValueError, 'ORIGINAL EVIDENCE GATE'):
                world.generate_early()
        self.assertIsNone(e.selected(world))

    def _topology_world(self, mode):
        """Existing AP regions/catalog only; explicitly isolate entry from combat."""
        from unittest.mock import patch
        from _foundry_offline.world import GeneralsZHWorld
        from _foundry_offline import options, regions, locations, rules
        multi = MultiWorld(1); multi.set_seed(91)
        world = GeneralsZHWorld(multi, 1); multi.worlds[1] = world
        multi.state = CollectionState(multi)
        world.options = SimpleNamespace(**{name: cls.from_any(cls.default)
            for name, cls in GeneralsZHWorld.options_dataclass.type_hints.items()})
        world._starter_generals = (0,3,6)
        world._mission_entry_policy = self.policy(mode)
        world.require_supported_starters = lambda: (0,3,6)
        world.require_foundry_content = lambda: c.compile_content(*fixtures())[0]
        regions.create_regions(world)
        locations.create_mission_locations(world)
        # Reuse registered historical Boss camp checks as disposable graph
        # destinations. No camp is authored, added to content, or shipped.
        world.options.content_mode = options.ContentMode.from_any('development_fixture')
        locations.create_cluster_locations(world)
        world.options.content_mode = options.ContentMode.from_any('foundry')
        with patch('_foundry_offline.rules.install_foundry_camp_rules'):
            rules.set_rules(world)
        for location in multi.get_locations(1):
            location.access_rule = lambda state: True  # Explicit controlled combat pass.
        for name in e.starting_items(world._mission_entry_policy):
            multi.push_precollected(world.create_item(name))
        return multi, world

    def test_mutual_entry_lock_and_reachable_starter_source_use_real_spheres(self):
        from _foundry_offline.constants import mission_location_name
        for mode in ('shared', 'pair_specific'):
            for reachable in (False, True):
                with self.subTest(mode=mode, reachable=reachable):
                    multi, world = self._topology_world(mode)
                    entry = lambda opponent: e.entry_item(opponent, 'tank' if mode == 'pair_specific' else None)
                    laser = world.get_location(mission_location_name('laser'))
                    nuke = world.get_location(mission_location_name('nuke'))
                    starter = world.get_location(mission_location_name('air_force'))
                    (starter if reachable else nuke).place_locked_item(world.create_item(entry('laser')))
                    laser.place_locked_item(world.create_item(entry('nuke')))
                    spheres = []
                    for sphere in multi.get_spheres():
                        if not sphere:
                            break
                        spheres.append({location.name for location in sphere})
                    state = CollectionState(multi); state.sweep_for_advancements()
                    if reachable:
                        self.assertEqual(spheres, [{starter.name}, {laser.name}])
                        self.assertTrue(nuke.can_reach(state))
                        self.assertTrue(state.has(entry('laser'), 1))
                        self.assertTrue(state.has(entry('nuke'), 1))
                    else:
                        self.assertEqual(spheres, [])
                        self.assertFalse(laser.can_reach(state))
                        self.assertFalse(nuke.can_reach(state))
                        self.assertFalse(state.has(entry('laser'), 1))
                        self.assertFalse(state.has(entry('nuke'), 1))
                    self.assertFalse(state.has('Victory', 1))

    def test_seventh_medal_behind_boss_or_reachable_and_victory_sweeps_once(self):
        from _foundry_offline.constants import mission_location_name
        for mode in ('shared', 'pair_specific'):
            for reachable in (False, True):
                with self.subTest(mode=mode, reachable=reachable):
                    multi, world = self._topology_world(mode)
                    medals = list(e.VICTORY_MEDAL_ITEM_NAMES.values())
                    for name in medals[:6]:
                        multi.push_precollected(world.create_item(name))
                    boss_region = world.get_region('GeneralsZH boss')
                    boss_camp = next(location for location in boss_region.locations if location.address is not None)
                    starter = world.get_location(mission_location_name('air_force'))
                    victory = world.get_location(mission_location_name('boss'))
                    (starter if reachable else boss_camp).place_locked_item(world.create_item(medals[6]))
                    spheres = []
                    for sphere in multi.get_spheres():
                        if not sphere:
                            break
                        spheres.append({location.name for location in sphere})
                    state = CollectionState(multi)
                    self.assertFalse(victory.can_reach(state))
                    state.sweep_for_advancements()
                    state.sweep_for_advancements()
                    self.assertEqual(state.count('Victory', 1), 1 if reachable else 0)
                    self.assertEqual(victory.can_reach(state), reachable)
                    if reachable:
                        self.assertEqual(spheres, [{starter.name}, {victory.name}])
                        self.assertEqual(state.count(medals[6], 1), 1)
                    else:
                        self.assertEqual(spheres, [])
                        self.assertFalse(boss_camp.can_reach(state))
                        # A legal external/reconnect receipt resolves the same cycle.
                        state.collect(world.create_item(medals[6]), prevent_sweep=True)
                        state.sweep_for_advancements(); state.sweep_for_advancements()
                        self.assertEqual(state.count('Victory', 1), 1)

    def test_required_counter_behind_only_camp_cannot_unlock_itself(self):
        from _foundry_offline.constants import mission_location_name, cluster_location_name
        for mode in ('shared', 'pair_specific'):
            for reachable in (False, True):
                with self.subTest(mode=mode, reachable=reachable):
                    multi, world = self._topology_world(mode)
                    args = fixtures()
                    # The existing development catalog has two roots at this
                    # stable camp identity; keep the disposable fixture bounded
                    # to those registered locations instead of adding checks.
                    args[0]['clusters'][0]['enemyUnits'][0]['count'] = 2
                    args[0]['clusterAccessRules'][0]['enemyUnits'][0]['count'] = 2
                    bundle, _ = c.compile_content(*args)
                    install_foundry_camp_rules(world, bundle)
                    camp_check = world.get_location(cluster_location_name('air_force', 0, 1))
                    starter = world.get_location(mission_location_name('air_force'))
                    (starter if reachable else camp_check).place_locked_item(world.create_item('Shared Rocket Infantry'))
                    state = CollectionState(multi)
                    self.assertFalse(camp_check.can_reach(state))
                    spheres = []
                    for sphere in multi.get_spheres():
                        if not sphere:
                            break
                        spheres.append({location.name for location in sphere})
                    state.sweep_for_advancements()
                    self.assertEqual(state.has('Shared Rocket Infantry', 1), reachable)
                    self.assertEqual(camp_check.can_reach(state), reachable)
                    self.assertEqual(spheres, [{starter.name}] if reachable else [])

    def test_v2_pair_specific_camps_multi_pair_starters_and_medals_required(self):
        p_all9 = e.make_policy('pair_specific', tuple(range(9)), random.Random(7), pair_specific_camps=True)
        self.assertEqual(p_all9['schemaVersion'], 2)
        self.assertEqual(len(p_all9['startingPairs']), 3)
        self.assertEqual({p['general'] // 3 for p in p_all9['startingPairs']}, {0, 1, 2})
        self.assertEqual(e.validate(p_all9, tuple(range(9))), p_all9)
        self.assertEqual(len(e.starting_items(p_all9)), 6)

        p_3gen = e.make_policy('pair_specific', (0, 3, 6), random.Random(11), pair_specific_camps=True)
        self.assertEqual(p_3gen['schemaVersion'], 2)
        self.assertTrue(2 <= len(p_3gen['startingPairs']) <= 3)

        state = self.state()
        self.give(state, e.general_item('tank'))
        medals = list(e.VICTORY_MEDAL_ITEM_NAMES.values())
        self.give(state, *medals[:4])
        self.assertTrue(e.can_enter(p_3gen, state, 1, 'tank', 'boss', medals_required=4))
        self.assertFalse(e.can_enter(p_3gen, state, 1, 'tank', 'boss', medals_required=5))

    def test_world_requires_pair_specific_camps_for_per_general_modes(self):
        from _foundry_offline.world import GeneralsZHWorld
        from _foundry_offline import options
        for field, val in (('unit_unlock_mode', 'grouped_per_general'), ('unit_unlock_mode', 'individual_general'),
                           ('upgrade_unlock_mode', 'per_general'), ('mission_entry_mode', 'pair_specific')):
            multi = MultiWorld(1); multi.set_seed(55)
            world = GeneralsZHWorld(multi, 1); multi.worlds[1] = world
            world.options = SimpleNamespace(**{name: cls.from_any(cls.default)
                for name, cls in GeneralsZHWorld.options_dataclass.type_hints.items()})
            world.options.content_mode = options.ContentMode.from_any('combat_lab_v2')
            world.options.reward_mode = options.RewardMode.from_any('permanent')
            world.options.pair_specific_camps = options.PairSpecificCamps.from_any(0)
            setattr(world.options, field, GeneralsZHWorld.options_dataclass.type_hints[field].from_any(val))
            with self.assertRaisesRegex(ValueError, 'pair_specific_camps'):
                world.generate_early()


if __name__ == '__main__':
    unittest.main()
