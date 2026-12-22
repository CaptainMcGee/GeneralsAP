from dataclasses import replace
import unittest
from test_foundry_content import c
from _foundry_offline import unit_support_rewards as s
from _foundry_offline.permanent_rewards import RewardPolicy, require_runtime


class SupportTests(unittest.TestCase):
    def test_purchase_consumers_share_the_quote_and_paid_price(self):
        from archipelago_build_foundry import REPO
        from test_native_boss_admission import function
        root=REPO/'GeneralsMD/Code/GameEngine/Source'
        player=(root/'Common/RTS/Player.cpp').read_text()
        self.assertIn('calcPurchaseCostToBuild',function(player,'Bool Player::canAffordBuild('))
        self.assertIn('calcCostToBuild',function(player,'void Player::doBountyForKill('))
        production=(root/'GameLogic/Object/Update/ProductionUpdate.cpp').read_text()
        body=function(production,'Bool ProductionUpdate::queueCreateUnit(')
        self.assertIn('paidUnitCost = unitType->calcPurchaseCostToBuild',body)
        self.assertIn('production->m_paidUnitCost = paidUnitCost',body)
        self.assertIn('calcPurchaseCostToBuild',(root/'Common/System/BuildAssistant.cpp').read_text())
        self.assertIn('calcPurchaseCostToBuild',(root/'GameClient/GUI/GUICallbacks/ControlBarPopupDescription.cpp').read_text())
    def test_policy_bounds_and_unique_receipt_values(self):
        p=RewardPolicy();policy=s.policy(p)
        self.assertEqual(policy['capture'],{'enabled':True,'step':5,'cap':20})
        for key in s.FAMILIES:
            self.assertEqual(s.value(p,key,[0,0,1]),10)
            self.assertEqual(s.value(p,key,list(range(100))),20 if key=='capture' else 10)
        self.assertEqual(s.value(replace(p,capture_enabled=False),'capture',[0,1,2]),0)
        for key,step,cap in [('capture',10,25),('infantry_discount',2,5)]:
            q=replace(p,**{key+'_step' if key=='capture' else 'discount_step':step,key+'_cap' if key=='capture' else 'discount_cap':cap})
            self.assertEqual(s.value(q,key,list(range(10))),cap)
        for bad in ([True],[-1],[2147483648]):
            with self.assertRaises(ValueError):s.value(p,'capture',bad)
        with self.assertRaises(ValueError):require_runtime({})

    def test_rounding_never_exceeds_discount_or_capture_cap(self):
        for price in [0,1,3,9,99,333,1000,2147483647]:
            for p in range(11):
                value=s.discounted_cost(price,p)
                self.assertGreaterEqual(value*100,price*(100-p))
                self.assertLessEqual(value,price)
        for frames in [0,1,7,100,1001,4294967295]:
            for p in range(26):
                value=s.capture_frames(frames,p)
                self.assertGreaterEqual(value*100,frames*(100-p))
                self.assertLessEqual(value,frames)
        self.assertEqual(s.capture_frames(7,20),6)
        self.assertEqual(s.discounted_cost(333,10),300)


if __name__=='__main__':unittest.main()
