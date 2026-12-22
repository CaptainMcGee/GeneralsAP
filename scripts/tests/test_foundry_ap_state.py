"""Use real AP CollectionState/Location with the new rule installer, offline."""
from pathlib import Path
import sys
import types
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'build/archipelago/archipelago-worktree'))
from BaseClasses import MultiWorld, CollectionState, Location
# Load actual generic rule code without discovering unrelated games and their
# optional dependencies. CollectionState and Location remain the real AP types.
package = types.ModuleType('worlds')
package.__path__ = [str(ROOT / 'build/archipelago/archipelago-worktree/worlds')]
sys.modules['worlds'] = package
from test_foundry_content import fixtures, c
from _foundry_offline.rules import install_foundry_camp_rules


class APStateTests(unittest.TestCase):
    def test_stateful_facilities_technology_promotions_and_mission_gate(self):
        args = fixtures()
        unit = args[0]['unitBuildRules'][0]
        required = ['Shared_RocketInfantry', 'Shared_WarFactoriesArmsDealers', 'Shared_StrategyBuildings']
        unit['allRequiredItemIds'] = required
        unit['sourceBuildFacts']['paths'][0]['requirements'] = {'all': [
            *({'item': item} for item in required), {'science': 'SCIENCE_TestSeparatePromotion'}]}
        # Use the already tested independent callback contract on this synthetic camp.
        args[0]['clusters'][0].update(tier='medium', gate='mission_hold')
        args[0]['clusterAccessRules'][0].update(tier='medium', gate='mission_hold')
        args[0]['enemySpawnableUnits'][0]['spawnPools'] = ['medium']
        args[1]['recommendations'][0]['tier'] = 'medium'
        args[3]['scaling']['gameDifficulty']['medium']['medium'] = dict(
            args[3]['scaling']['gameDifficulty']['medium']['easy'])
        bundle, _ = c.compile_content(*args)
        locations = {f'Cluster Unit - Air Force General c00 u{n:02d}': Location(1, address=270010000+n)
                     for n in range(1, 7)}
        class Harness:
            player = 1
            game = c.GAME_NAME
            starter_generals = (0, 3, 6)
            def get_location(self, name): return locations[name]
        world = Harness()
        multi = MultiWorld(1)
        multi.worlds[1] = world
        state = CollectionState(multi)
        other_state = CollectionState(multi)
        # These names are test signals, NOT new AP items or shipped availability rules.
        promotion = lambda state, general, science: (general == 'tank' and science == 'SCIENCE_TestSeparatePromotion'
                                                     and state.has('TEST_PROMOTION', 1))
        gate = lambda state, map_key, kind, route: (map_key == 'air_force' and kind == 'hold'
                                                   and route.general == 'Tank' and state.has('TEST_HOLD', 1))
        install_foundry_camp_rules(world, bundle, native_science=promotion, mission_gate=gate)
        rule = next(iter(locations.values())).access_rule
        for name in ('Shared Rocket Infantry', 'Shared War Factories and Arms Dealers', 'Shared Strategy Buildings'):
            self.assertFalse(rule(state))
            state.prog_items[1][name] += 1
        self.assertFalse(rule(state))
        state.prog_items[1]['TEST_PROMOTION'] += 1
        self.assertFalse(rule(state))
        state.prog_items[1]['TEST_HOLD'] += 1
        self.assertTrue(rule(state))
        self.assertFalse(rule(other_state))
        install_foundry_camp_rules(world, bundle, mission_gate=gate)
        self.assertFalse(next(iter(locations.values())).access_rule(state))

    def test_real_state_and_atomic_installation(self):
        bundle, _ = c.compile_content(*fixtures())
        locations = {f'Cluster Unit - Air Force General c00 u{n:02d}': Location(1, address=270010000+n)
                     for n in range(1, 7)}
        class Harness:
            player = 1
            game = c.GAME_NAME
            starter_generals = (0, 3, 6)
            def get_location(self, name): return locations[name]
        world = Harness()
        multiworld = MultiWorld(1)
        multiworld.worlds[1] = world
        state = CollectionState(multiworld)
        install_foundry_camp_rules(world, bundle)
        self.assertFalse(next(iter(locations.values())).access_rule(state))
        state.prog_items[1]['Shared Rocket Infantry'] += 1
        self.assertTrue(all(loc.access_rule(state) for loc in locations.values()))
        previous = [loc.access_rule for loc in locations.values()]
        locations['Cluster Unit - Air Force General c00 u06'].address = 999
        with self.assertRaises(ValueError): install_foundry_camp_rules(world, bundle)
        self.assertEqual(previous, [loc.access_rule for loc in locations.values()])


if __name__ == '__main__':
    unittest.main()
