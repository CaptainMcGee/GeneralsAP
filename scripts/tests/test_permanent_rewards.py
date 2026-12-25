"""Policy/count/opening checks only; synthetic thresholds are not mission proof."""
from dataclasses import replace
import importlib
from pathlib import Path
import sys
import unittest

_THIS_DIR = str(Path(__file__).resolve().parent)
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

_REPO_ROOT = Path(__file__).resolve().parents[2]
for _ap_cand in (
    _REPO_ROOT / "vendor" / "archipelago" / "upstream",
    _REPO_ROOT / "build" / "archipelago" / "archipelago-worktree",
):
    if (_ap_cand / "BaseClasses.py").is_file() and str(_ap_cand) not in sys.path:
        sys.path.insert(0, str(_ap_cand))


def _ensure_real_ap_baseclasses() -> None:
    bc = sys.modules.get("BaseClasses")
    if bc is not None and not hasattr(bc, "MultiWorld"):
        for k in [
            m for m in list(sys.modules.keys())
            if m in ("BaseClasses", "Options", "test_foundry_ap_state")
            or m == "worlds"
            or m.startswith("worlds.")
        ]:
            sys.modules.pop(k, None)


_ensure_real_ap_baseclasses()

from test_foundry_content import c, fixtures

r = importlib.import_module('_foundry_offline.permanent_rewards')


class PermanentRewardTests(unittest.TestCase):
    def setUp(self) -> None:
        _ensure_real_ap_baseclasses()

    def test_defaults_caps_and_roundtrip(self):
        p = r.RewardPolicy()
        self.assertEqual(r.RewardPolicy.from_dict(p.to_dict()), p)
        self.assertEqual([p.copy_count(k) for k in r.REWARD_ITEMS], [8, 4, 5, 2, 2, 2, 4, 0, 0])
        self.assertEqual(p.benefit('starting_money', 100), 4000)
        self.assertEqual(p.benefit('production', 100), 100)
        self.assertEqual(replace(p, capture_enabled=False).copy_count('capture'), 0)
        odd = replace(p, starting_money_step=750, starting_money_cap=2000)
        self.assertEqual(odd.copy_count('starting_money'), 3)
        self.assertEqual(odd.benefit('starting_money', 3) - odd.benefit('starting_money', 2), 500)

    def test_world_defaults_cross_normal_cash_and_preserve_explicit_options(self):
        from types import SimpleNamespace
        from test_foundry_ap_state import MultiWorld
        o = importlib.import_module('_foundry_offline.reward_options')
        options = SimpleNamespace(initial_cash=o.InitialCash.from_any(o.InitialCash.default),
            starting_money_cap=o.StartingMoneyCap.from_any(o.StartingMoneyCap.default))
        full = o.policy_from_options(options, full_world=True)
        self.assertEqual(r.RewardPolicy.from_dict(full.to_dict()), full)
        self.assertEqual(full.copy_count('starting_money'), 20)
        self.assertEqual([full.initial_cash + full.benefit('starting_money', n) for n in (0, 16, 19, 20, 30)],
                         [5000, 13000, 14500, 15000, 15000])
        archived = o.policy_from_options(options)
        self.assertEqual((archived.initial_cash, archived.starting_money_cap), (-1, 4000))
        self.assertNotIn('supply_economy_enabled', archived.to_dict())
        with self.assertRaises(ValueError):
            r.RewardPolicy.from_dict({**archived.to_dict(), 'starting_money_cap': 8500})
        for initial, maximum in ((1000,14000),(5000,10000),(10000,5000),('native',2000)):
            options.initial_cash = o.InitialCash.from_any(initial)
            options.starting_money_cap = o.StartingMoneyCap.from_any('world_default')
            custom = o.policy_from_options(options, full_world=True)
            self.assertEqual(custom.starting_money_cap, maximum)
            self.assertEqual(r.RewardPolicy.from_dict(custom.to_dict()), custom)
            options.starting_money_cap = o.StartingMoneyCap.from_any(2000)
            self.assertEqual(o.policy_from_options(options, full_world=True).copy_count('starting_money'),4)
            if maximum < 14000:
                options.starting_money_cap = o.StartingMoneyCap.from_any(maximum+1)
                with self.assertRaisesRegex(ValueError,'15,000 total'):
                    o.policy_from_options(options, full_world=True)
        self.assertEqual(r.money_policy(custom)['openingCeiling'],15000)
        archived_v2=replace(full, starting_money_cap=30000)
        self.assertEqual(r.RewardPolicy.from_dict(archived_v2.to_dict()).copy_count('starting_money'),60)

    def test_yaml_supply_steps_caps_and_exact_useful_copies(self):
        import yaml
        from types import SimpleNamespace
        from test_foundry_ap_state import MultiWorld
        o = importlib.import_module('_foundry_offline.reward_options')
        def from_yaml(body):
            values = {key: o.RewardOptions.__annotations__[key].from_any(value)
                      for key, value in yaml.safe_load(body).items()}
            return o.policy_from_options(SimpleNamespace(**values), full_world=True)
        custom = from_yaml('supply_yield_step: 10\nsupply_yield_cap: 25\nsupply_reserve_step: 24\nsupply_reserve_cap: 50')
        self.assertEqual([custom.benefit('supply_yield', n) for n in range(5)], [0, 10, 20, 25, 25])
        self.assertEqual([custom.benefit('supply_reserve', n) for n in range(5)], [0, 24, 48, 50, 50])
        self.assertEqual(r.delivery_fields(custom)['supplyEconomyPolicy']['id'], 'supply-economy-v2:10:25:24:50')
        total = sum(custom.copy_count(k) for k in r.REWARD_ITEMS if k not in r.RETIRED_REWARD_FAMILIES)
        pool, _ = r.reward_pool(custom, total-1, precollected={'Progressive Supply Income': 1})
        self.assertEqual((pool.count('Progressive Supply Income'), pool.count('Progressive Supply Reserve')), (2, 3))
        off = from_yaml('supply_yield_cap: 0\nsupply_reserve_cap: 0')
        self.assertEqual((off.copy_count('supply_yield'), off.copy_count('supply_reserve')), (0, 0))
        for setting in ('supply_yield_step: 4','supply_yield_step: 20','supply_yield_cap: 13','supply_yield_cap: 35',
                        'supply_reserve_step: 19','supply_reserve_step: 81','supply_reserve_cap: -1',
                        'supply_reserve_cap: 161','starting_money_cap: 30001'):
            with self.subTest(setting=setting), self.assertRaisesRegex(Exception, 'Could not find option|lower than minimum|higher than maximum'):
                from_yaml(setting)

    def test_fixed_supply_policy_roundtrips_with_original_limits_and_delivery_shape(self):
        fixed = replace(r.RewardPolicy(), supply_economy_enabled=True, initial_cash=5000, starting_money_cap=8500)
        saved = fixed.to_dict()
        self.assertNotIn('supply_economy_version', saved)
        self.assertEqual(r.RewardPolicy.from_dict(saved), fixed)
        self.assertEqual(r.current_world_economy(fixed).copy_count('supply_yield'), 2)
        self.assertEqual([fixed.benefit('supply_yield', n) for n in range(4)], [0, 10, 20, 20])
        fields = r.delivery_fields(fixed)
        self.assertEqual(fields['logicModel'], 'generalszh-foundry-supply-economy-v1')
        self.assertEqual(fields['supplyEconomyPolicy'], r.SUPPLY_ECONOMY)
        with self.assertRaises(ValueError):
            replace(fixed, starting_money_cap=12001)
        modern = r.current_world_economy(r.RewardPolicy()).to_dict()
        for key in ('supply_reserve_cap', 'supply_economy_enabled'):
            with self.assertRaises(ValueError):
                r.RewardPolicy.from_dict({k:v for k,v in modern.items() if k!=key})

    def test_types_extremes_unknown_fields_and_delays(self):
        for change in ({'schema_version': True}, {'starting_money_step': 249}, {'production_cap': 151},
                       {'initial_cash': 0}, {'initial_cash': True}, {'production_enabled': 1},
                       {'repairs_step': float('nan')}, {'capture_step': 5.0},
                       {'trap_delay_min_minutes': 15, 'trap_delay_max_minutes': 5},
                       {'trap_percent': 1, 'trap_types': ()}, {'trap_types': ('radar_interference',) * 2},
                       {'unit_unlock_mode': 'guess'}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                replace(r.RewardPolicy(), **change)
        for change in ({'unknown': 0}, {'schema_version': 2}):
            with self.assertRaises(ValueError):
                r.RewardPolicy.from_dict({**r.RewardPolicy().to_dict(), **change})
        with self.assertRaises(ValueError):r.RewardPolicy().benefit('production', True)
        with self.assertRaises(ValueError):r.RewardPolicy().benefit('fake', 1)

    def test_exact_pool_and_precollected_counts_without_filler(self):
        p = r.RewardPolicy()
        pool, report = r.reward_pool(p, 24, ['Unit'], ['Upgrade'])
        self.assertEqual(len(pool), 24)
        self.assertEqual(pool.count('Progressive Starting Money'), 8)
        self.assertEqual(report['difference'], 0)
        self.assertNotIn('Supply Cache', pool)
        self.assertNotIn('Building Repairs', pool)
        self.assertEqual(report['retiredRewardFamilies'], ['repairs'])
        pool, report = r.reward_pool(p, 21, ['Unit'], ['Upgrade'],
            {'Unit': 1, 'Progressive Starting Money': 2})
        self.assertNotIn('Unit', pool)
        self.assertEqual(pool.count('Progressive Starting Money'), 6)
        self.assertEqual(report['requiredCount'], 0)
        for count in (0, 23, 25, 10000):
            with self.assertRaises(r.PoolMismatch) as err:r.reward_pool(p, count, ['Unit'], ['Upgrade'])
            self.assertEqual(err.exception.report['difference'], count - 24)

    def test_retirement_keeps_legacy_policy_effects_not_future_copies(self):
        p=r.RewardPolicy()
        encoded=p.to_dict()
        self.assertTrue(encoded['repairs_enabled'])
        self.assertEqual(r.RewardPolicy.from_dict(encoded).benefit('repairs',2),20)
        self.assertEqual(r.REWARD_ITEMS['repairs'],('Building Repairs',270100400))
        self.assertNotIn('Building Repairs',r.reward_pool(p,22)[0])
        self.assertEqual(p.to_dict(),encoded)
        with self.assertRaises(ValueError):
            r.reward_pool(p,21,precollected={'Building Repairs':1})

    def test_pool_rejects_legacy_cash_invented_rewards_and_dead_copies(self):
        for name in ('Supply Cache', 'Building Repairs', 'Production Delay Trap', ''):
            with self.assertRaises(ValueError):r.reward_pool(r.RewardPolicy(), 30, [name])
        with self.assertRaises(ValueError):
            r.reward_pool(r.RewardPolicy(), 30, precollected={'Progressive Starting Money': 9})
        with self.assertRaises(ValueError):
            r.reward_pool(r.RewardPolicy(), 30, precollected={'Progressive Starting Money': True})
        for inventory in (['Unit'], {'Supply Cache': 1}, {'Radar Interference Trap': 1}):
            with self.assertRaises(ValueError):
                r.reward_pool(r.RewardPolicy(), 30, precollected=inventory)
        with self.assertRaises(ValueError):r.reward_pool(r.RewardPolicy(), 30, 'Unit')

    def test_traps_never_replace_required_rewards_or_force_fill(self):
        self.assertEqual(r.reward_pool(replace(r.RewardPolicy(), trap_types=()), 24,
                                     ['Unit'], ['Upgrade'])[1]['trapCount'], 0)
        p = replace(r.RewardPolicy(), trap_percent=10)
        pool, report = r.reward_pool(p, 26, ['Unit'], ['Upgrade'])
        self.assertEqual(report['trapCount'], 2)
        self.assertEqual(pool.count('Production Delay Trap'), 1)
        self.assertEqual(pool.count('Radar Interference Trap'), 1)
        self.assertIn('Unit', pool)
        with self.assertRaises(r.PoolMismatch):r.reward_pool(p, 100, ['Unit'], ['Upgrade'])

    def test_delivery_contract_composition_preserves_versioned_settings(self):
        r.require_runtime(r.RewardPolicy())
        self.assertEqual(r.delivery_fields(replace(r.RewardPolicy(), initial_cash=2500))['startingMoneyPolicy']['initialCash'],2500)
        self.assertEqual(r.delivery_fields(replace(r.RewardPolicy(), unit_unlock_mode='individual_shared'))['unitUnlockPolicy']['mode'],'individual_shared')
        bundle, _ = c.compile_content(*fixtures())
        with self.assertRaisesRegex(ValueError, 'upgrade catalog'):
            c.build_seed_data(bundle, 'seed', 'slot', 'nonce', starter_generals=(0, 3, 6),
                              reward_policy=r.RewardPolicy().to_dict())
        result=c.build_seed_data(bundle,'seed','slot','nonce',starter_generals=(0,3,6),
            reward_policy=r.RewardPolicy().to_dict(),upgrade_policy={'schemaVersion':3,'delivery':'free'})
        self.assertEqual(result['logicModel'],'generalszh-foundry-unit-support-v1')
        self.assertTrue(result['candidateOnly'])
        self.assertIn('startingMoneyPolicy',result)
        self.assertEqual(c.build_seed_data(bundle, 'seed', 'slot', 'nonce',
            starter_generals=(0, 3, 6))['logicModel'], 'generalszh-foundry-v1')

    def test_boundary_values_keep_every_copy_useful_and_never_exceed_caps(self):
        for step, cap in ((250, 2000), (1000, 6000), (750, 2251)):
            p = replace(r.RewardPolicy(), starting_money_step=step, starting_money_cap=cap)
            previous = 0
            for n in range(1, p.copy_count('starting_money') + 1):
                current = p.benefit('starting_money', n)
                self.assertGreater(current, previous)
                self.assertLessEqual(current, cap)
                previous = current
            self.assertEqual(previous, cap)
        ids = [row[1] for row in (*r.REWARD_ITEMS.values(), *r.TRAP_ITEMS.values())]
        self.assertEqual(len(set(ids)), len(ids))
        from test_foundry_ap_state import MultiWorld
        items = importlib.import_module('_foundry_offline.items')
        old = {ident: name for name, ident in items.ITEM_NAME_TO_ID.items()}
        for name, ident in (*r.REWARD_ITEMS.values(), *r.TRAP_ITEMS.values()):
            if ident in old:self.assertEqual(old[ident], name)

    def test_opening_money_is_progression_only_with_trusted_exact_route(self):
        p = replace(r.RewardPolicy(), initial_cash=2500)
        opening = {'qualification': 'qualified', 'evidenceRef': 'SYNTHETIC-ONLY',
                   'mapKey': 'tank', 'general': 'air_force', 'sourceHash': 'synthetic-hash',
                   'nativeInitialCash': 10000, 'cashBeforeIncome': 4000,
                   'requiredItems': ['Supply Center']}
        owned = {'Progressive Starting Money': 2, 'Supply Center': 1}
        count = lambda name, player: owned.get(name, 0)
        context = dict(qualified_refs=frozenset({'SYNTHETIC-ONLY'}), map_key='tank',
                       general='air_force', source_hash='synthetic-hash')
        self.assertFalse(r.opening_access(p, opening, count, 1, **context))
        owned['Progressive Starting Money'] = 3
        self.assertTrue(r.opening_access(p, opening, count, 1, **context))
        self.assertTrue(r.opening_access(r.RewardPolicy(), opening, count, 1, **context))
        self.assertFalse(r.opening_access(p, opening, count, 1)) # Self-declared qualification is insufficient.
        for key, value in (('general', 'tank'), ('map_key', 'boss'), ('source_hash', 'wrong'),
                           ('qualified_refs', frozenset())):
            self.assertFalse(r.opening_access(p, opening, count, 1, **{**context, key: value}))
        owned['Supply Center'] = 0
        self.assertFalse(r.opening_access(p, opening, count, 1, **context))

    def test_real_ap_options_match_policy_and_reject_bad_yaml(self):
        from test_foundry_ap_state import MultiWorld
        from types import SimpleNamespace
        o = importlib.import_module('_foundry_offline.reward_options')
        self.assertEqual(o.InitialCash.from_text('native').value, -1)
        self.assertEqual(o.UnitUnlockMode.from_text('individual_general').value, 2)
        for cls, value in ((o.StartingMoneyStep, 249), (o.ProductionCap, 151),
                           (o.InitialCash, 0), (o.TrapPercent, 11)):
            with self.assertRaises(Exception): cls.from_any(value)
        values = SimpleNamespace(unit_unlock_mode=o.UnitUnlockMode.from_text('individual_shared'),
            initial_cash=o.InitialCash.from_any(2500), starting_money_enabled=o.StartingMoneyEnabled(0))
        p = o.policy_from_options(values)
        self.assertEqual(p.unit_unlock_mode, 'individual_shared')
        self.assertEqual(p.initial_cash, 2500)
        self.assertFalse(p.starting_money_enabled)
        values.trap_delay_min_minutes=o.TrapDelayMin(15)
        values.trap_delay_max_minutes=o.TrapDelayMax(5)
        with self.assertRaises(ValueError):o.policy_from_options(values)


if __name__ == '__main__':unittest.main()
