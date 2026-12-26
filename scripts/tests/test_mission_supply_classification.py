"""Native collector research advances eligible routes without becoming required."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
import unittest
from dataclasses import replace
from unittest.mock import patch

from test_mission_readiness import seal
from test_mission_readiness_v3 import fixture
from roster_fixtures import bundle, scope_policy, with_camp_reviews
from _foundry_offline import mission_readiness as m
from _foundry_offline.permanent_rewards import RewardPolicy, current_world_economy
from _foundry_offline.reward_pool import plan_pool
from _foundry_offline.roster_scope import select_camps


def worker_pack():
    pack,plan=fixture()
    plan['general']='toxin'
    pack['mechanics']['starts']['toxin']=pack['mechanics']['starts'].pop('tank')
    pack['mechanics']['templates']['collector']['sourceModules']=[
        dict(kind='WorkerAIUpdate',body='MaxBoxes = 1\nUpgradedSupplyBoost = 8')]
    return seal(pack),plan


class SupplyResearchClassificationTests(unittest.TestCase):
    def test_seed_cap_only_classifies_available_supply_income(self):
        from _foundry_offline.reward_openings import progression_families
        pack, _ = worker_pack()
        content = {'missionRules':pack, 'sourceHash':pack['sourceHash']}
        allowed = current_world_economy(RewardPolicy())
        self.assertIn('supply_yield', progression_families(content, allowed, (0,3,6)))
        disabled = replace(allowed, supply_yield_cap=0, supply_reserve_cap=0)
        self.assertTrue({'supply_yield','supply_reserve'}.isdisjoint(progression_families(content, disabled, (0,3,6))))

    def classify(self,pack,scope='per_general',selected=tuple(range(9)),modern=True):
        p=current_world_economy(RewardPolicy()) if modern else RewardPolicy()
        return m.progression_supply_research(pack,p,scope_policy(upgrades=scope),selected)

    def test_only_exact_eligible_offered_scope_is_progression(self):
        pack,plan=worker_pack()
        self.assertEqual(self.classify(pack),{'Worker Shoes (Toxin General)'})
        self.assertEqual(self.classify(pack,'shared'),{'Worker Shoes'})
        self.assertEqual(self.classify(pack,selected=(0,3,7)),set())
        self.assertEqual(self.classify(pack,modern=False),set())
        self.assertEqual(m.progression_supply_research(pack,current_world_economy(RewardPolicy()),None,(0,3,6)),set())
        plan['general']='air_force'
        self.assertEqual(self.classify(pack),set())
        pack['mechanics']['templates']['collector']['sourceModules']=[
            dict(kind='ChinookAIUpdate',body='MaxBoxes = 8\nUpgradedSupplyBoost = 60')]
        self.assertEqual(self.classify(pack),{'Supply Lines (Air Force General)'})
        self.assertEqual(self.classify(pack,'shared'),{'Supply Lines'})

    def test_unadmitted_unresolved_and_unmodeled_income_stays_useful(self):
        for change in ('unadmitted','unresolved','no-income','no-boost'):
            pack,plan=worker_pack()
            if change=='unadmitted':plan['admittedPlaytest']=False
            if change=='unresolved':plan['unresolved']=['pending review']
            if change=='no-income':plan['actions']=[a for a in plan['actions'] if a['kind']!='income']
            if change=='no-boost':pack['mechanics']['templates']['collector']['sourceModules']=[]
            with self.subTest(change=change):self.assertEqual(self.classify(pack),set())

    def test_pool_marks_income_research_progression_without_mandatory_item_gate(self):
        pack,plan=worker_pack()
        p=scope_policy(upgrades='per_general')
        b=select_camps(with_camp_reviews(bundle(), pack, counts=(6,)),p)
        # Pool capacity itself has separate exact-size tests. Retain all optional
        # receipts here to isolate their classifications and required-item checks.
        def pool_all(policy,count,core,optional,before):
            return list(core)+list(optional),{}
        with patch('_foundry_offline.reward_pool.reward_pool',side_effect=pool_all):
            pool,report=plan_pool(b,RewardPolicy(),tuple(range(9)),scope_policy=p)
        classes=report['classifications']
        self.assertIn('Worker Shoes (Toxin General)',pool)
        self.assertEqual(classes['Worker Shoes (Toxin General)'],'progression')
        self.assertEqual(classes['Worker Shoes (Stealth General)'],'useful')
        self.assertEqual(classes['Supply Lines (Air Force General)'],'useful')
        self.assertNotIn('Worker Shoes',classes)


if __name__=='__main__':unittest.main()
