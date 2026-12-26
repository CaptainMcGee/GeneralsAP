"""Versioned Win cash beyond retained home replacements; never item quotas."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from dataclasses import replace
import unittest

from test_mission_readiness import seal
from test_mission_readiness_v3 import fixture
from _foundry_offline import mission_readiness as m
from _foundry_offline.permanent_rewards import RewardPolicy, REWARD_ITEMS


def scenario():
    pack,plan=fixture();pack['schemaVersion']=4
    pack['mechanics']['starts']['tank']['assets']=dict(builder=1,supply=1,collector=1,factory=1,tank=3)
    pack['mechanics']['incomeSources']['near'].update(amount=75,stock=3000,
        periodFrames=100,firstDelayFrames=200,ratePercent=100)
    plan['actions']=[dict(id='income',kind='income',source='near'),
        dict(id='opening',kind='checkpoint',stage='opening',defense={'tank':3}),
        dict(id='hold',kind='checkpoint',stage='hold',defense={'tank':3}),
        dict(id='sortie',kind='assign',template='tank',count=1,to='attack'),
        dict(id='base',kind='objective',objective='base',force={'tank':1},homeDefense={'tank':2},
             method='Synthetic objective',sourceRef='synthetic'),
        dict(id='win',kind='checkpoint',stage='win',atFrame=100,defense={'tank':2})]
    return seal(pack),plan


def run(pack,plan,cash=1200,version=2,inventory=None,stage='win',field=True,**tuning):
    policy=replace(RewardPolicy(),initial_cash=cash,supply_economy_enabled=True,supply_economy_version=version,**tuning)
    return m.evaluate_plan(pack,plan,policy,lambda n:(inventory or {}).get(n,0),
        lambda _:field,lambda _:False,stage=stage)


class WinMarginTests(unittest.TestCase):
    def test_exact_cash_boundary_and_hold_unchanged(self):
        pack,plan=scenario()
        self.assertEqual(run(pack,plan,cash=1199)['status'],'rejected')
        self.assertEqual(run(pack,plan,cash=1199,stage='hold')['status'],'supported')
        self.assertEqual(run(pack,plan,cash=1199,version=1)['status'],'supported')
        result=run(pack,plan)
        self.assertEqual(result['status'],'supported',result)
        self.assertEqual(result['stages']['win'],dict(frame=100,bank=1200,spent=0,income=0,
            homeReplacementBudget=700,winSafetyMargin=500,uncommittedCash=500))

    def test_paid_replacement_is_not_deducted_a_second_time(self):
        pack,plan=scenario()
        plan['actions'].insert(1,dict(id='paid-replacement',kind='buy',template='tank'))
        result=run(pack,plan,cash=1900)
        self.assertEqual(result['status'],'supported',result)
        self.assertEqual(result['stages']['win']['bank'],1200)
        self.assertEqual(result['stages']['win']['spent'],700)

    def test_checkpoint_buffer_overlaps_retained_reserve(self):
        pack,plan=scenario();plan['actions'][-1]['buffer']=800
        self.assertEqual(run(pack,plan,cash=1299)['status'],'rejected')
        self.assertEqual(run(pack,plan,cash=1300)['status'],'supported')
        pack['mechanics']['incomeSources']['near']['firstDelayFrames']=100
        self.assertEqual(run(pack,plan,cash=1299)['status'],'supported')

    def test_future_deliveries_and_reserve_are_not_cash_at_win(self):
        pack,plan=scenario()
        stock=pack['mechanics']['supplyStocks'].pop('one-depot')
        stock['sourceRef']=m.HOME_SUPPLY_REFS['air_force']
        pack['mechanics']['supplyStocks']['air_force-home']=stock
        pack['mechanics']['incomeSources']['near']['stockId']='air_force-home'
        inventory={REWARD_ITEMS['supply_reserve'][0]:2,REWARD_ITEMS['supply_yield'][0]:2}
        result=run(pack,plan,cash=1199,inventory=inventory)
        self.assertEqual(result['status'],'rejected',result)
        self.assertEqual(result['action'],'sortie')
        self.assertEqual(result['trace'][-1]['frame'],0)
        plan['actions'][-1]['atFrame']=200
        self.assertEqual(run(pack,plan,cash=1199,inventory=inventory)['status'],'supported')

    def test_win_never_implicitly_waits_for_even_the_retained_budget(self):
        pack,plan=scenario()
        plan['actions'].insert(-1,dict(id='post-assault-cost',kind='repair',actor='builder',
            cost=600,workFrames=1))
        result=run(pack,plan,cash=1200)
        self.assertEqual(result['status'],'rejected',result)
        self.assertEqual(result['action'],'win')
        self.assertIn('currently funded',result['reason'])

    def test_released_home_budget_and_paid_losses_stay_distinct(self):
        pack,plan=scenario();plan['sustain']['releaseAfterObjectives']=['base']
        plan['actions'].insert(-1,dict(id='paid-loss',kind='repair',actor='builder',cost=700,workFrames=1))
        result=run(pack,plan,cash=1200)
        self.assertEqual(result['status'],'supported',result)
        self.assertEqual(result['stages']['win']['homeReplacementBudget'],0)
        self.assertEqual(result['stages']['win']['uncommittedCash'],500)

    def test_money_does_not_replace_coherent_hold_unit_or_resolved_contract(self):
        pack,plan=scenario()
        self.assertEqual(run(pack,plan,cash=10000,field=False)['status'],'rejected')
        plan['actions']=[a for a in plan['actions'] if a['id']!='hold']
        self.assertEqual(run(pack,plan,cash=10000)['status'],'rejected')
        pack,plan=scenario();plan['unresolved']=['pending evidence']
        self.assertEqual(run(pack,plan,cash=10000)['status'],'unresolved')

    def test_starting_money_or_earned_yield_can_rescue_win_without_item_quota(self):
        pack,plan=scenario()
        self.assertEqual(run(pack,plan,cash=1000)['status'],'rejected')
        cash_item={REWARD_ITEMS['starting_money'][0]:1}
        self.assertEqual(run(pack,plan,cash=1000,inventory=cash_item)['status'],'supported')
        pack['mechanics']['incomeSources']['near']['firstDelayFrames']=100
        self.assertEqual(run(pack,plan,cash=1122)['status'],'rejected')
        income_item={REWARD_ITEMS['supply_yield'][0]:1}
        result=run(pack,plan,cash=1122,inventory=income_item)
        self.assertEqual(result['status'],'supported',result)
        self.assertEqual(result['stages']['win']['bank'],1200)
        self.assertEqual(run(pack,plan,cash=1122,inventory=income_item,supply_yield_cap=0)['status'],'rejected')

    def test_older_evidence_uses_explicit_buffer_without_inventing_sustain(self):
        pack,plan=scenario();pack['schemaVersion']=2
        plan['assessments']['hold'].pop('fundedRecoveryActionIds',None)
        plan.pop('sustain');plan['actions'][2]['buffer']=700
        plan['actions'][-1]['buffer']=700
        self.assertEqual(run(pack,plan,cash=1199)['status'],'rejected')
        self.assertEqual(run(pack,plan,cash=1200)['status'],'supported')

    def test_reserve_rescues_finite_sustain_but_zero_limit_does_not(self):
        pack,plan=scenario()
        source=pack['mechanics']['incomeSources']['near']
        source.update(stock=750,firstDelayFrames=100,stockId='air_force-home')
        pack['mechanics']['supplyStocks']={'air_force-home':dict(amount=750,
            mapKey='air_force',sourceRef=m.HOME_SUPPLY_REFS['air_force'])}
        self.assertEqual(run(pack,plan,cash=1125)['status'],'rejected')
        reserve={REWARD_ITEMS['supply_reserve'][0]:1}
        result=run(pack,plan,cash=1125,inventory=reserve)
        self.assertEqual(result['status'],'supported',result)
        self.assertEqual(result['stages']['win']['income'],75)
        self.assertEqual(run(pack,plan,cash=1125,inventory=reserve,supply_reserve_cap=0)['status'],'rejected')

    def test_eligible_native_bonus_can_supply_margin_without_ap_quota(self):
        pack,plan=scenario();plan['general']='toxin'
        pack['mechanics']['starts']['toxin']=pack['mechanics']['starts'].pop('tank')
        pack['mechanics']['incomeSources']['near']['firstDelayFrames']=100
        pack['mechanics']['templates']['collector']['sourceModules']=[
            dict(kind='WorkerAIUpdate',body='MaxBoxes = 1\nUpgradedSupplyBoost = 8')]
        self.assertEqual(run(pack,plan,cash=1120)['status'],'rejected')
        result=run(pack,plan,cash=1120,inventory={'Worker Shoes':1})
        self.assertEqual(result['status'],'supported',result)
        self.assertEqual(result['stages']['win']['bank'],1203)

    def test_departure_waits_for_real_income_and_more_money_never_loses_win(self):
        pack,plan=scenario()
        plan['actions'][-1].pop('atFrame')
        plan['actions'].insert(3,dict(id='assault-army',kind='buy',template='tank',count=2))
        plan['actions'][4]['after']=['assault-army']
        for cash in range(1200,3001,100):
            with self.subTest(cash=cash):
                result=run(pack,plan,cash=cash)
                self.assertEqual(result['status'],'supported',result)
                self.assertGreaterEqual(result['stages']['win']['bank'],1200)
        result=run(pack,plan,cash=1200)
        departure=next(row for row in result['trace'] if row['action']=='sortie')
        self.assertGreater(departure['frame'],0)
        self.assertGreaterEqual(departure['bank'],1200)
        self.assertEqual(result['stages']['hold']['frame'],0)
        for control in ('late','dead','finite'):
            from copy import deepcopy
            p,a=deepcopy((pack,plan))
            if control=='late':
                a['actions'][-1]['atFrame']=1500
                p['mechanics']['incomeSources']['near']['firstDelayFrames']=1600
            elif control=='dead':
                a['actions'].insert(3,dict(id='crew-loss',kind='pressure',defense={'tank':3},
                    losses={'collector':1},lossRole='income:near'))
            else:
                p['mechanics']['incomeSources']['near']['stock']=750
            with self.subTest(control=control):self.assertEqual(run(p,a)['status'],'rejected')

    def test_timed_home_recovery_can_spend_then_replenish_before_departure(self):
        pack,plan=scenario()
        plan['actions'][-1]['atFrame']=400
        # Home recovery is due before the first delivery. Earmarking the cushion
        # on every post-Hold purchase would incorrectly prevent this action.
        plan['actions'].insert(3,dict(id='home-recovery',kind='repair',actor='builder',
            cost=500,workFrames=1,atFrame=50))
        pack['mechanics']['incomeSources']['near'].update(amount=500,firstDelayFrames=200)
        result=run(pack,plan)
        self.assertEqual(result['status'],'supported',result)
        recovery=next(row for row in result['trace'] if row['action']=='home-recovery')
        self.assertEqual((recovery['frame'],recovery['bank']),(50,700))
        departure=next(row for row in result['trace'] if row['action']=='sortie')
        self.assertEqual((departure['frame'],departure['bank']),(200,1200))


if __name__=='__main__':unittest.main()
