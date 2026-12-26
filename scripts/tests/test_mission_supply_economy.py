"""Save-independent supply accounting; no combat or native launch claims."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from copy import deepcopy
from dataclasses import replace
import unittest

from test_mission_readiness import seal
import test_mission_readiness_v4 as v4
from test_mission_readiness_v3 import fixture as sustain_fixture
from _foundry_offline import mission_readiness as m
from _foundry_offline.permanent_rewards import RewardPolicy, REWARD_ITEMS


def evaluate(pack, plan, copies=1, modern=True, extra=None):
    policy = replace(RewardPolicy(), initial_cash=3000, supply_economy_enabled=modern)
    inventory = {REWARD_ITEMS[k][0]: copies for k in ('supply_yield', 'supply_reserve')}
    inventory['Income Buildings'] = 1
    inventory.update(extra or {})
    return m.evaluate_plan(pack, plan, policy, lambda n: inventory.get(n, 0),
                           lambda _: True, lambda _: False, stage='opening')


class SupplyEconomyTests(unittest.TestCase):
    def scenario(self, amount=75, stock=150, stop=1000):
        pack, plan = v4.InterruptedSupplyTests().scenario(stop=stop)
        plan['actions'].pop(2)  # retain both crews
        sources = pack['mechanics']['incomeSources']
        for source in sources.values():
            source.update(amount=amount, stock=stock, stockId='air_force-home')
        pack['mechanics']['supplyStocks'] = {'air_force-home': dict(amount=stock*2,
            mapKey='air_force', sourceRef=m.HOME_SUPPLY_REFS['air_force'])}
        return seal(pack), plan

    def test_reserve_is_one_shared_stock_and_yield_is_wallet_only(self):
        pack, plan = self.scenario()
        for copies, raw, payout in ((0, 300, 300), (1, 3300, 3630), (2, 6300, 7560), (3, 6300, 7560)):
            with self.subTest(copies=copies):
                quotas=m.supply_reserve_quotas(pack,plan,min(copies,2)*40)
                self.assertEqual(sum(quotas.values()),raw-300)
                result=evaluate(pack,plan,copies)
                self.assertEqual(result['status'],'supported',result)
                self.assertEqual(result['stages']['opening']['income'],payout)
                self.assertEqual(result['stages']['opening']['bank'],3000+payout)

    def test_global_fraction_carry_across_collectors_and_no_old_policy_effect(self):
        pack,plan=self.scenario(amount=3,stock=3,stop=20000)
        self.assertEqual(evaluate(pack,plan,2)['stages']['opening']['income'],7207)
        self.assertEqual(evaluate(pack,plan,2,False)['stages']['opening']['income'],6)

    def test_other_dock_and_ambiguous_home_do_not_gain_reserve(self):
        pack,plan=self.scenario()
        pack['mechanics']['supplyStocks']['air_force-home']['sourceRef']='GC_AirGeneral:SupplyDock 999'
        self.assertEqual(m.supply_reserve_quotas(pack,plan,40),{})
        self.assertEqual(evaluate(pack,plan)['stages']['opening']['income'],330)
        pack,plan=self.scenario()
        pack['mechanics']['supplyStocks']['duplicate']=deepcopy(pack['mechanics']['supplyStocks']['air_force-home'])
        self.assertEqual(m.supply_reserve_quotas(pack,plan,40),{})

    def test_missed_trip_never_pays_a_yield_bonus(self):
        pack,plan=v4.InterruptedSupplyTests().scenario()
        self.assertEqual(evaluate(pack,plan)['stages']['opening']['income'],770)

    def test_native_deposits_do_not_receive_either_supply_reward(self):
        pack,plan=v4.native_fixture()
        plan['actions']=[dict(id='income',kind='income',source='native'),
            dict(id='wait',kind='wait',durationFrames=40),
            dict(id='opening',kind='checkpoint',stage='opening',defense={'builder':1})]
        self.assertEqual(evaluate(pack,plan,2)['stages']['opening']['income'],200)

    def test_sustain_keeps_native_stock_separate_from_wallet_payout(self):
        pack,plan=sustain_fixture()
        policy=replace(RewardPolicy(),initial_cash=3000,supply_economy_enabled=True)
        result=m.evaluate_plan(pack,plan,policy,
            lambda n: 1 if n==REWARD_ITEMS['supply_yield'][0] else 0,
            lambda _:True,lambda _:False)
        self.assertEqual(result['status'],'supported',result)
        for row in result['sustainChecks']:
            self.assertEqual(row['remainingProtectedPayout'],row['remainingProtectedSupply']*110//100)
            self.assertGreater(row['remainingProtectedPayout'],row['remainingProtectedSupply'])

    def test_effect_classification_requires_actual_supply_route(self):
        pack,plan=self.scenario()
        self.assertTrue({'supply_yield','supply_reserve'}<=m.used_effects(pack))
        pack,plan=v4.native_fixture()
        pack['plans']=[deepcopy(plan)]
        pack['plans'][0]['actions']=[dict(id='native',kind='income',source='native')]
        self.assertNotIn('supply_yield',m.used_effects(pack))
        self.assertNotIn('supply_reserve',m.used_effects(pack))

    def test_owned_worker_upgrade_is_not_multiplied_by_ap_yield(self):
        pack,plan=self.scenario()
        # A non-home synthetic stock isolates per-load payout from reserve.
        pack['mechanics']['supplyStocks']['air_force-home']['sourceRef']='other dock'
        pack['mechanics']['templates']['collector']['sourceModules']=[
            dict(kind='WorkerAIUpdate',body='MaxBoxes = 1\nUpgradedSupplyBoost = 8')]
        plan['general']='toxin'
        pack['mechanics']['starts']['toxin']=pack['mechanics']['starts']['tank']
        self.assertEqual(evaluate(pack,plan,2)['stages']['opening']['income'],360)
        self.assertEqual(evaluate(pack,plan,2,extra={'Worker Shoes':1})['stages']['opening']['income'],392)
        self.assertEqual(evaluate(pack,plan,2,False,{'Worker Shoes':1})['stages']['opening']['income'],300)

    def test_collector_bonus_uses_scope_adapter_and_matching_general(self):
        from _foundry_offline.roster_scope import item_name
        from _foundry_offline.production import GENERAL_KEYS
        facts={'chinook':dict(sourceModules=[dict(kind='ChinookAIUpdate',
            body='MaxBoxes = 8\nUpgradedSupplyBoost = 60')])}
        source=dict(collectors={'chinook':1})
        inventory={'Supply Lines (Air Force General)':1}
        scope=dict(upgrades='per_general',units='grouped')
        def scoped(general):
            return lambda name:inventory.get(item_name(name,scope,GENERAL_KEYS.index(general)),0)
        self.assertEqual(m.native_supply_bonus(facts,source,'air_force',scoped('air_force')),60)
        self.assertEqual(m.native_supply_bonus(facts,source,'laser',scoped('laser')),0)
        self.assertEqual(m.native_supply_bonus(facts,source,'air_force',lambda name:inventory.get(name,0)),0)
        source['collectors']['chinook']=2
        self.assertEqual(m.native_supply_bonus(facts,source,'air_force',scoped('air_force')),0)


if __name__ == '__main__':
    unittest.main()
