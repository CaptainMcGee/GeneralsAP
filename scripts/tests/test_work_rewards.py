"""Bounded work rewards do not establish a unit counter or a mission opening."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from dataclasses import replace
import unittest
from test_foundry_content import c
from _foundry_offline import work_rewards as w
from _foundry_offline.permanent_rewards import RewardPolicy
from archipelago_build_foundry import REPO


class WorkRewardTests(unittest.TestCase):
    def test_defaults_and_original_item_ids(self):
        p=RewardPolicy();value=w.policy(p)
        self.assertEqual(value['id'],'work-rewards-v1:production:1:25:100:repairs:1:10:50')
        self.assertEqual(w.receipt_identity('production'),('Progressive Production',270100007))
        self.assertEqual(w.receipt_identity('repairs'),('Building Repairs',270100400))
        self.assertEqual(w.multiplier(p,'production',[0,2,2]),1.5)
        self.assertEqual(w.multiplier(p,'repairs',[1,3,3]),1.2)

    def test_every_bound_cap_disabled_family_and_partial_copy(self):
        for family,step,cap in (('production',10,50),('production',25,150),('repairs',5,25),('repairs',7,25),('repairs',10,50)):
            p=replace(RewardPolicy(),**{family+'_step':step,family+'_cap':cap})
            for n in range(30):self.assertEqual(w.multiplier(p,family,list(range(n))),1+min(step*n,cap)/100)
            disabled=replace(p,**{family+'_enabled':False})
            self.assertEqual(w.multiplier(disabled,family,[0,1,2]),1)
        for bad in ([True],[-1],[2147483648]):
            with self.assertRaises(ValueError):w.multiplier(RewardPolicy(),'production',bad)

    def test_helpers_do_not_enable_full_output_or_mission_rules(self):
        with self.assertRaises(ValueError):w.policy({})
        with self.assertRaises(ValueError):w.multiplier(RewardPolicy(),'combat',[1])
        from _foundry_offline.permanent_rewards import require_runtime
        with self.assertRaises(ValueError):require_runtime({})

    def test_worker_and_dozer_share_the_normal_repair_state(self):
        source=(REPO/'GeneralsMD/Code/GameEngine/Source/GameLogic/Object/Update/AIUpdate/DozerAIUpdate.cpp').read_text()
        repair=source.split('case DOZER_TASK_REPAIR:',1)[1].split('break;',1)[0]
        self.assertEqual(source.count('getBuildingRepairMultiplier(dozer,goalObject)'),1)
        self.assertLess(repair.index('getBuildingRepairMultiplier'),repair.index('attemptHealingFromSoleBenefactor'))
        worker=(REPO/'GeneralsMD/Code/GameEngine/Source/GameLogic/Object/Update/AIUpdate/WorkerAIUpdate.cpp').read_text()
        header=(REPO/'GeneralsMD/Code/GameEngine/Include/GameLogic/Module/WorkerAIUpdate.h').read_text()
        self.assertTrue('DozerAIInterface' in header)
        self.assertTrue('newInstance(DozerPrimaryStateMachine)' in worker)
        self.assertIn('m_repairHealthPercentPerSecond',worker)

    def test_production_and_vehicle_discount_unpaused_in_r5(self):
        from _foundry_offline import permanent_rewards as pr
        self.assertEqual(pr.PAUSED_REWARD_FAMILIES, ())
        econ = pr.current_world_economy(RewardPolicy())
        self.assertTrue(econ.production_enabled)
        self.assertTrue(econ.vehicle_discount_enabled)
        self.assertEqual(w.policy(econ)['id'], 'work-rewards-v1:production:1:25:100:repairs:1:10:50')


if __name__=='__main__':unittest.main()
