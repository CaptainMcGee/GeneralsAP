"""Static economy arithmetic is necessary, not mission-opening qualification."""
import copy
from dataclasses import replace
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

_THIS_DIR = str(Path(__file__).resolve().parent)
_SCRIPTS_DIR = str(Path(__file__).resolve().parents[1])
for _p in (_SCRIPTS_DIR, _THIS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from test_foundry_content import c, fixtures, Route
from _foundry_offline import economy_openings as economy, reward_openings as openings
from _foundry_offline.permanent_rewards import RewardPolicy
from _foundry_offline.foundry_readiness import seed_readiness
from archipelago_generate_shared_units import inspect
from archipelago_audit_opening_money import audit


class OpeningMoneyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle = c.compile_content(*fixtures())[0]

    def test_exact_general_costs_and_no_second_collector_charge(self):
        expected = {'air_force':2800, 'laser':2700, 'superweapon':2900,
            'tank':2500, 'infantry':2500, 'nuke':2700,
            'toxin':1500, 'demolition':1500, 'stealth':1500}
        self.assertEqual({r.general:r.minimum_cash for r in economy.STARTS}, expected)
        for name, floor in expected.items():
            for delta, affordable in ((-1,False),(0,True),(1,True)):
                p = replace(RewardPolicy(), initial_cash=floor+delta)
                row = economy.money_status(p, name)
                self.assertEqual(row['affordable'], affordable)
                self.assertFalse(row['missionOpeningProved'])
        for name in ('china', 'USA', 'boss', '', None):
            with self.assertRaises(ValueError):economy.minimum_cash(name)

    def test_capped_reward_rounding_and_disabled_money(self):
        p = replace(RewardPolicy(), initial_cash=1000, starting_money_step=750,
            starting_money_cap=2000)
        r = economy.money_status(p,'superweapon')
        self.assertEqual((r['shortfall'], r['additionalMoneyItems']), (1900,3))
        for copies, cash, missing in ((1,1750,1150),(2,2500,400),(3,3000,0),(99,3000,0)):
            row = economy.money_status(p,'superweapon',copies=copies)
            self.assertEqual((row['availableCash'],row['shortfall']),(cash,missing))
        disabled = economy.money_status(replace(p,starting_money_enabled=False), 'superweapon',copies=99)
        self.assertFalse(disabled['reachableWithConfiguredMoney'])
        self.assertIsNone(disabled['additionalMoneyItems'])
        impossible = economy.money_status(p,'tank',required_cash=3001)
        self.assertFalse(impossible['reachableWithConfiguredMoney'])
        self.assertIsNone(impossible['additionalMoneyItems'])

    def test_all_routes_and_reward_bounds_have_monotonic_exact_thresholds(self):
        for general in economy.BY_GENERAL:
            for step in (250,333,750,1000):
                for cap in (2000,2001,6000):
                    p=replace(RewardPolicy(),initial_cash=1000,starting_money_step=step,starting_money_cap=cap)
                    report=economy.money_status(p,general)
                    values=[economy.money_status(p,general,copies=n)['affordable']
                        for n in range(p.copy_count('starting_money')+2)]
                    self.assertEqual(values,sorted(values))
                    first=next((i for i,value in enumerate(values) if value),None)
                    self.assertEqual(report['additionalMoneyItems'],first)
                    self.assertEqual(report['reachableWithConfiguredMoney'],first is not None)
                    for n in range(p.copy_count('starting_money')+2):
                        r=economy.money_status(p,general,copies=n)
                        self.assertEqual(r['availableCash'],1000+min(n*step,cap))
                        if r['additionalMoneyItems'] is not None:
                            self.assertTrue(economy.money_status(p,general,copies=n+r['additionalMoneyItems'])['affordable'])

    def test_native_cash_unknown_not_assumed_and_bad_counts_rejected(self):
        p = RewardPolicy()
        row = economy.money_status(p,'tank')
        for field in ('initialCash','availableCash','shortfall','affordable','reachableWithConfiguredMoney'):
            self.assertIsNone(row[field])
        self.assertTrue(economy.money_status(p,'tank',native_initial_cash=10000)['affordable'])
        for value in (True, -1, 1.5, '3'):
            with self.assertRaises(ValueError):economy.money_status(p,'tank',copies=value)
        for value in (False,-1,1.5):
            with self.assertRaises(ValueError):economy.money_status(p,'tank',native_initial_cash=value)

    def test_qualified_opening_must_cover_real_economy_floor(self):
        p = replace(RewardPolicy(),initial_cash=1000)
        row = openings.Opening('air_force','superweapon','SYNTHETIC',self.bundle['sourceHash'],1000,2800)
        with patch.object(openings,'PROVEN_OPENINGS',(row,)), patch.object(openings,'QUALIFIED_OPENING_REFS',frozenset({'SYNTHETIC'})):
            with self.assertRaises(ValueError):openings.validate_openings(self.bundle)
            with patch.object(openings,'PROVEN_OPENINGS',(replace(row,cash_before_income=2900),)):
                owned = {'Progressive Starting Money':3,'Progressive Production':100}
                has=lambda n,p:owned.get(n,0)>0
                count=lambda n,p:owned.get(n,0)
                route=Route('USA','Superweapon')
                self.assertFalse(openings.access(self.bundle,p,'air_force',route,has,count,1))
                owned['Progressive Starting Money']=4
                self.assertTrue(openings.access(self.bundle,p,'air_force',route,has,count,1))
                self.assertFalse(openings.access(self.bundle,p,'tank',route,has,count,1))
                self.assertFalse(openings.access(self.bundle,p,'air_force',Route('China','Tank'),has,count,1))
                self.assertEqual(openings.progression_families(self.bundle,p,(2,3,6)),{'starting_money'})

    def test_affordability_never_self_certifies_or_changes_native_default(self):
        before=copy.deepcopy(self.bundle)
        for general, route in (('tank',Route('China','Tank')),('toxin',Route('GLA','Toxin'))):
            p=replace(RewardPolicy(),initial_cash=10000)
            self.assertTrue(economy.money_status(p,general)['affordable'])
            self.assertFalse(openings.access(self.bundle,p,'air_force',route,lambda n,p:True,lambda n,p:99,1))
            self.assertTrue(openings.access(self.bundle,RewardPolicy(),'air_force',route,lambda n,p:False,lambda n,p:0,1))
        report=seed_readiness(self.bundle,(0,3,6),reward_policy=replace(RewardPolicy(),initial_cash=1000))
        self.assertEqual(len(report['openingRuleGaps']),8)
        self.assertEqual(len(report['startingMoneyRequirements']),24)
        tank=next(r for r in report['startingMoneyRequirements'] if r['mapKey']=='tank' and r['general']=='tank')
        self.assertEqual((tank['shortfall'],tank['additionalMoneyItems']),(1500,3))
        self.assertFalse(tank['missionOpeningProved'])
        self.assertFalse(report['readyForGeneration'])
        self.assertEqual(openings.PROVEN_OPENINGS,())
        self.assertEqual(self.bundle,before)

    def test_actual_ap_rule_requires_cash_counter_and_same_route_items(self):
        from test_reward_pool_access import RewardPoolAccessTests
        from _foundry_offline import reward_pool
        from _foundry_offline.individual_unit_catalog import UNITS
        p=replace(RewardPolicy(),initial_cash=1000,unit_unlock_mode='individual_general')
        bundle=RewardPoolAccessTests().fit(p)
        row=openings.Opening('air_force','tank','SYNTHETIC',bundle['sourceHash'],1000,2500,
            required_items=('Shared_WarFactoriesArmsDealers',))
        with patch.object(openings,'PROVEN_OPENINGS',(row,)), patch.object(openings,'QUALIFIED_OPENING_REFS',frozenset({'SYNTHETIC'})), patch.object(reward_pool,'selected_policy',return_value=p):
            rule,state,_=RewardPoolAccessTests().harness(bundle,p)
            state.prog_items[1]['Progressive Starting Money']=8
            state.prog_items[1]['Progressive Production']=4
            state.prog_items[1]['Vehicle Discount']=2
            self.assertFalse(rule(state)) # Rich is not a counter.
            exact=next(r[4] for r in UNITS if r[2]=='Tank_ChinaInfantryTankHunter')
            state.prog_items[1][exact]=1
            self.assertFalse(rule(state)) # Missing the opening's actual item.
            state.prog_items[1]['Shared War Factories and Arms Dealers']=1
            state.prog_items[1]['Progressive Starting Money']=2
            self.assertFalse(rule(state)) # Production and discounts cannot fill cash.
            state.prog_items[1]['Progressive Starting Money']=3
            self.assertTrue(rule(state))
            state.prog_items[1][exact]=0
            wrong=next(r[4] for r in UNITS if r[3]==4)
            state.prog_items[1][wrong]=1
            self.assertFalse(rule(state))
            state.prog_items[1][exact]=1
            self.assertTrue(rule(state))

    def test_reports_are_deterministic_and_starters_are_checked(self):
        p=replace(RewardPolicy(),initial_cash=1500)
        a=openings.money_requirements(self.bundle,p,(0,3,6))
        self.assertEqual(a,openings.money_requirements(self.bundle,p,(6,0,3)))
        for starters in ((True,),(-1,),(9,),(0,0),()):
            with self.assertRaises(ValueError):openings.money_requirements(self.bundle,p,starters)
        for value in (False,-1,1000001,2.5):
            with self.assertRaises(ValueError):economy.money_status(p,'tank',required_cash=value)

    def test_source_audit_all_nine_and_fail_closed_on_changed_definitions(self):
        retail=Path(__file__).resolve().parents[2].parent.parent/'46e5/GeneralsAP/build/win32-vcpkg-playtest/GeneralsMD/Release'
        if not (retail/'INIZH.big').is_file():self.skipTest('Pinned retail input unavailable')
        sources=inspect(retail)
        report=audit(retail,sources)
        self.assertEqual(len(report['starts']),9)
        self.assertEqual(report['missionOpeningsQualified'],0)
        self.assertFalse(report['mutatedInputs'])
        for name, old, new in (
            ('SupW_AmericaPowerPlant','BuildCost','UnresolvedCost'),
            ('AirF_AmericaSupplyCenter','SpawnNumber = 1','SpawnNumber = 2'),
            ('Tank_ChinaSupplyCenter','Tank_ChinaPowerPlant','Tank_ChinaPropagandaCenter'),
        ):
            changed=copy.deepcopy(sources)
            # Ignore layout spacing, as the real INI uses aligned fields.
            import re
            if old=='SpawnNumber = 1':
                changed[0][name]=re.sub(r'SpawnNumber\s*=\s*1',new,changed[0][name])
            else:changed[0][name]=changed[0][name].replace(old,new)
            self.assertNotEqual(changed[0][name],sources[0][name])
            with self.assertRaises(ValueError):audit(retail,changed)
        changed=copy.deepcopy(sources)
        changed[5]['FactionChinaNukeGeneral']+='\nProductionCostChange = Nuke_ChinaPowerPlant -20%\n'
        with self.assertRaises(ValueError):audit(retail,changed)


if __name__=='__main__':unittest.main()
