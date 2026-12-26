"""Use real AP CollectionState/Location with the new rule installer, offline."""
import importlib
from pathlib import Path
import sys
import types
import unittest

_THIS_DIR = str(Path(__file__).resolve().parent)
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

ROOT = Path(__file__).resolve().parents[2]
_AP_WORKTREE = ROOT / 'build/archipelago/archipelago-worktree'
_AP_UPSTREAM = ROOT / 'vendor/archipelago/upstream'
AP_ROOT = _AP_WORKTREE if (_AP_WORKTREE / 'BaseClasses.py').is_file() else _AP_UPSTREAM
if str(AP_ROOT) not in sys.path:
    sys.path.insert(0, str(AP_ROOT))


def ensure_real_ap_autoworld() -> None:
    bc = sys.modules.get('BaseClasses')
    opt = sys.modules.get('Options')
    aw = sys.modules.get('worlds.AutoWorld')
    stale = (
        (bc is not None and not hasattr(bc, 'MultiWorld'))
        or (opt is not None and not hasattr(getattr(opt, 'Choice', None), 'from_any'))
        or (aw is not None and not hasattr(getattr(aw, 'World', None), 'get_region'))
    )
    if stale:
        for k in [
            m for m in list(sys.modules.keys())
            if m in ('BaseClasses', 'Options') or m == 'worlds' or m.startswith('worlds.')
        ]:
            sys.modules.pop(k, None)
    if str(AP_ROOT) not in sys.path:
        sys.path.insert(0, str(AP_ROOT))
    import BaseClasses as _bc  # noqa: F401
    import Options as _opt  # noqa: F401
    wmod = sys.modules.get('worlds')
    ap_worlds_dir = str(AP_ROOT / 'worlds')
    if wmod is None or ap_worlds_dir not in [str(p) for p in getattr(wmod, '__path__', [])]:
        pkg = types.ModuleType('worlds')
        pkg.__path__ = [ap_worlds_dir]
        sys.modules['worlds'] = pkg
    real_aw = importlib.import_module('worlds.AutoWorld')
    importlib.import_module('worlds.generic.Rules')
    game_name = 'Command & Conquer Generals: Zero Hour'
    fo_world = sys.modules.get('_foundry_offline.world')
    if fo_world is None or not issubclass(fo_world.GeneralsZHWorld, real_aw.World):
        prev_reg = real_aw.AutoWorldRegister.world_types.pop(game_name, None)
        try:
            if fo_world is None:
                scripts_dir = str(ROOT / 'scripts')
                if scripts_dir not in sys.path:
                    sys.path.insert(0, scripts_dir)
                import archipelago_build_foundry
                if '_foundry_offline' not in sys.modules:
                    archipelago_build_foundry.load_compiler()
                fo_world = importlib.import_module('_foundry_offline.world')
            else:
                fo_world = importlib.reload(fo_world)
        finally:
            if prev_reg is not None and 'worlds.generalszh' in sys.modules:
                real_aw.AutoWorldRegister.world_types[game_name] = prev_reg
            else:
                real_aw.AutoWorldRegister.world_types.pop(game_name, None)


ensure_real_ap_autoworld()
from BaseClasses import MultiWorld, CollectionState, Location
from test_foundry_content import fixtures, c
from _foundry_offline.rules import install_foundry_camp_rules


class APStateTests(unittest.TestCase):
    def setUp(self) -> None:
        ensure_real_ap_autoworld()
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
