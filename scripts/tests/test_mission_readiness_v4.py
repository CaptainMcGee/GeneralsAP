"""Recurring native income is purchased capacity, never imaginary supply stock."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from copy import deepcopy
from dataclasses import replace
import unittest

from test_mission_readiness import seal
from test_mission_readiness_v3 import fixture, run
from _foundry_offline import mission_readiness as m


def native_fixture():
    pack,plan=fixture();pack['schemaVersion']=4
    pack['mechanics']['templates']['market']=dict(cost=100,workFrames=10,category='building',
        producer='builder',power=0,requires=[],items=['Income Buildings'],sourceRef='synthetic',
        recurringIncome=dict(kind='native_auto_deposit',amount=100,periodFrames=20,sourceRef='synthetic'))
    pack['mechanics']['starts']['tank']['assets']['market']=1
    source=dict(kind='native_auto_deposit',producer='market',mapKey='air_force',amount=100,
        stock=10000,periodFrames=20,firstDelayFrames=20,horizonFrames=2000,
        requires={'market':1},collectors={},sourceRef='synthetic native module')
    pack['mechanics']['incomeSources']['native']=source
    plan['actions'].insert(0,dict(id='native-income',kind='income',source='native'))
    plan['sustain']['incomeSources']=['native']
    return seal(pack),plan


class RecurringMissionIncomeTests(unittest.TestCase):
    def test_bound_native_income_has_real_building_permission_and_wallet(self):
        pack,plan=native_fixture();m.validate_rules(pack,'synthetic')
        self.assertNotEqual(run(pack,plan)['status'],'supported')
        result=run(pack,plan,owned={'Income Buildings':1})
        self.assertEqual(result['status'],'supported',result)
        stage=result['stages']['win']
        self.assertEqual(stage['bank'],3000+stage['income']-stage['spent'])
        self.assertFalse(result['gameplayQualified'])

    def test_absent_or_duplicate_physical_income_producers_fail(self):
        pack,plan=native_fixture()
        del pack['mechanics']['starts']['tank']['assets']['market']
        self.assertNotEqual(run(pack,plan,owned={'Income Buildings':1})['status'],'supported')
        pack,plan=native_fixture()
        pack['mechanics']['incomeSources']['second']=deepcopy(pack['mechanics']['incomeSources']['native'])
        plan['actions'].insert(1,dict(id='duplicate-capacity',kind='income',source='second'))
        self.assertNotEqual(run(pack,plan,owned={'Income Buildings':1})['status'],'supported')
        pack['mechanics']['starts']['tank']['assets']['market']=2
        self.assertEqual(run(pack,plan,owned={'Income Buildings':1})['status'],'supported')

    def test_destroying_one_of_two_markets_stops_the_duplicated_capacity(self):
        pack,plan=native_fixture()
        pack['mechanics']['incomeSources']['second']=deepcopy(pack['mechanics']['incomeSources']['native'])
        pack['mechanics']['starts']['tank']['assets']['market']=2
        plan['actions'].insert(1,dict(id='second-income',kind='income',source='second'))
        plan['actions'].insert(2,dict(id='market-loss',kind='pressure',defense={'market':2},losses={'market':1}))
        self.assertNotEqual(run(pack,plan,owned={'Income Buildings':1})['status'],'supported')

    def test_native_income_is_neither_a_free_bonus_nor_a_faster_production_effect(self):
        pack,plan=native_fixture()
        plan['actions']=[dict(id='income',kind='income',source='native'),
            dict(id='wait',kind='wait',durationFrames=40),
            dict(id='opening',kind='checkpoint',stage='opening',defense={'builder':1})]
        for production in (0,4):
            result=run(pack,plan,owned={'Income Buildings':1,'Progressive Production':production},stage='opening')
            self.assertEqual(result['status'],'supported')
            self.assertEqual(result['stages']['opening']['income'],200)
        del plan['actions'][0]
        self.assertEqual(run(pack,plan,owned={'Income Buildings':1},stage='opening')['stages']['opening']['income'],0)

    def test_recurring_income_requires_native_rate_and_a_finite_analysis_bound(self):
        for changes in (dict(amount=101),dict(periodFrames=19),dict(collectors={'builder':1}),
                        dict(stock=10001),dict(horizonFrames=999999),dict(kind='imaginary_interest')):
            pack,plan=native_fixture();pack['mechanics']['incomeSources']['native'].update(changes)
            with self.subTest(changes=changes),self.assertRaises(ValueError):m.validate_rules(seal(pack),'synthetic')

    def test_v3_does_not_silently_interpret_new_income_or_relative_waits(self):
        pack,plan=native_fixture();pack['schemaVersion']=3
        with self.assertRaises(ValueError):m.validate_rules(seal(pack),'synthetic')
        pack,plan=fixture();plan['actions'].insert(0,dict(id='new-wait',kind='wait',durationFrames=100))
        with self.assertRaises(ValueError):m.validate_rules(seal(pack),'synthetic')


class InterruptedSupplyTests(unittest.TestCase):
    def scenario(self, recovery=(), stop=60):
        pack, plan = fixture()
        pack['schemaVersion'] = 4
        del plan['assessments']['hold']['fundedRecoveryActionIds']
        mechanics = pack['mechanics']
        mechanics['starts']['tank']['assets'].update(supply=1, collector=2, factory=1, tank=1)
        mechanics['templates']['collector'].update(unitId='worker', workFrames=5)
        sources = mechanics['incomeSources']
        sources['near'].update(amount=100, stock=600, periodFrames=10, firstDelayFrames=10, ratePercent=100)
        sources['second'] = deepcopy(sources['near'])
        plan['actions'] = [
            dict(id='near', kind='income', source='near'),
            dict(id='second', kind='income', source='second'),
            dict(id='lost', kind='pressure', atFrame=11, defense={'builder':1},
                 losses={'collector':1}, lossRole='income:near'),
            dict(id='still-collecting', kind='wait', atFrame=30),
            *recovery,
            dict(id='opening', kind='checkpoint', atFrame=stop, stage='opening', defense={'builder':1}),
        ]
        return m.validate_rules(seal(pack), 'synthetic'), plan

    def test_only_the_understaffed_stream_misses_its_deposits(self):
        pack, plan = self.scenario()
        result = run(pack, plan, stage='opening')
        self.assertEqual(result['status'], 'supported', result)
        self.assertEqual(result['stages']['opening']['income'], 700)
        plan['actions'].pop(2)
        self.assertEqual(run(pack, plan, stage='opening')['stages']['opening']['income'], 1200)

    def test_replacement_must_arrive_and_make_a_fresh_trip(self):
        for direct, assign, expected in ((False, False, 700), (True, False, 900), (False, True, 900)):
            with self.subTest(direct=direct, assign=assign):
                recovery = [dict(id='new', kind='buy', template='collector',
                                 role='income:near' if direct else 'home')]
                if assign:
                    recovery.append(dict(id='resume', kind='assign', after=['new'], template='collector',
                                         count=1, to='income:near'))
                pack, plan = self.scenario(recovery)
                result = run(pack, plan, stage='opening')
                self.assertEqual(result['status'], 'supported', result)
                ledger = result['stages']['opening']
                self.assertEqual((ledger['income'], ledger['spent'], ledger['bank']),
                                 (expected, 100, 3000 + expected - 100))

    def test_protected_collection_requires_a_resumed_delivery(self):
        for stop, expected in ((40, 'rejected'), (50, 'supported')):
            pack, plan = self.scenario([dict(id='new', kind='buy', template='collector', role='income:near')], stop)
            # Keep enough future stock for the existing $700 replacement reserve.
            pack['mechanics']['incomeSources']['near']['stock'] = 2000
            plan['actions'].append(dict(id='hold', kind='checkpoint', stage='hold', defense={'tank':1}))
            m.validate_rules(seal(pack), 'synthetic')
            result = run(pack, plan, stage='hold')
            self.assertEqual(result['status'], expected, result)
            if stop == 40:
                self.assertEqual(result['action'], 'hold')
                self.assertIn('collection', result['reason'])

    def test_reassigning_a_busy_builder_cannot_restore_a_supply_trip(self):
        pack, plan = self.scenario()
        pack['mechanics']['templates']['factory']['producer'] = 'collector'
        plan['actions'][2] = dict(id='leave', kind='assign', atFrame=11, template='collector',
                                  count=1, to='home', **{'from':'income:near'})
        plan['actions'][3:3] = [
            dict(id='construct', kind='buy', template='factory'),
            dict(id='return', kind='assign', template='collector', count=1, to='income:near'),
        ]
        result = run(pack, plan, stage='opening')
        self.assertEqual(result['action'], 'return')
        self.assertIn('occupied', result['reason'])
        plan['actions'][4]['after'] = ['construct']
        del plan['actions'][5]  # The builder finishes after the frame-30 checkpoint.
        self.assertEqual(run(pack, plan, stage='opening')['stages']['opening']['income'], 800)


if __name__=='__main__':unittest.main()
