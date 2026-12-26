"""Bounded hypothetical receipt comparisons, not mission admission."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from types import SimpleNamespace
import unittest

from archipelago_matchup_register import economy_frontier


class EconomyFrontierTests(unittest.TestCase):
    def policy(self):
        return SimpleNamespace(initial_cash=5000,copy_count=lambda key:8 if key=='starting_money' else 2,
                               benefit=lambda _,n:min(n*500,4000))

    def test_tradeoffs_keep_permissions_and_allow_cash_above_vanilla(self):
        inventory={'Required Factory':1}
        def replay(owned,stage):
            self.assertEqual(owned['Required Factory'],1)
            enough=owned.get('Progressive Starting Money',0)>=2 or owned.get('Reserve',0)>=1
            return dict(status='supported' if enough else 'blocked',stages={stage:dict(frame=100,bank=500)})
        result=economy_frontier(replay,inventory,self.policy(),'Income','Reserve')
        self.assertLess(result['trialCount'],81)
        for stage in ('hold','win'):
            self.assertEqual([r['additionalReceipts'] for r in result['alternatives'][stage]],
                             [{'Reserve':1},{'Progressive Starting Money':2}])
            self.assertEqual(result['alternatives'][stage][1]['startingCash'],6000)
        self.assertEqual(inventory,{'Required Factory':1})

    def test_win_cannot_borrow_another_hold_inventory(self):
        def replay(owned,stage):
            return dict(status='supported' if stage=='win' else 'blocked')
        result=economy_frontier(replay,{},self.policy(),'Income','Reserve')
        self.assertEqual(result['alternatives'],{'hold':[],'win':[]})

    def test_existing_receipts_are_never_removed(self):
        def replay(owned,stage):
            self.assertGreaterEqual(owned['Income'],1)
            return dict(status='supported')
        result=economy_frontier(replay,{'Income':1},self.policy(),'Income','Reserve')
        self.assertEqual(result['trialCount'],1)
        self.assertEqual(result['alternatives']['win'][0]['additionalReceipts'],{})

    def test_seed_specific_caps_and_zero_families(self):
        policy=SimpleNamespace(initial_cash=5000,copy_count=lambda key:dict(starting_money=30,supply_yield=6,supply_reserve=0)[key],
                               benefit=lambda _,n:n*500)
        def replay(owned,stage):
            self.assertEqual(owned['Reserve'],0)
            return dict(status='supported' if owned['Income']>=3 else 'blocked')
        result=economy_frontier(replay,{},policy,'Income','Reserve')
        self.assertEqual(result['configuredCopyLimits'],{'Progressive Starting Money':30,'Income':6,'Reserve':0})
        self.assertEqual(result['alternatives']['win'][0]['additionalReceipts'],{'Income':3})
        self.assertLess(result['trialCount'],31*7)


if __name__=='__main__':unittest.main()
