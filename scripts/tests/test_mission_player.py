"""Fake ordinary state tests only. Nothing calls a game or opens a device."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from copy import deepcopy
import unittest
from archipelago_mission_player import Goal, MissionPlayer, toxin_tank_opening


def view():
    return dict(caseId='private',seedId='seed',sourceHash='a'*64,frame=30,money=1500,
        assets=[dict(id=7,owner='player',ready=True,idle=True,template='Chem_GLAInfantryWorker')],queued=[],
        purchases={'Chem_GLASupplyStash':dict(apUnlocked=True,nativeLegal=True,powerReady=True,actualCost=1500)},
        placements={'near_supply':True},appliedCommandSequence=0)


class MissionPlayerTests(unittest.TestCase):
    def player(self,**kw): return MissionPlayer('private','seed','a'*64,toxin_tank_opening(),**kw)

    def test_ordinary_price_and_ap_native_permissions(self):
        for key in ('apUnlocked','nativeLegal','powerReady'):
            v=view(); v['purchases']['Chem_GLASupplyStash'][key]=False
            self.assertEqual(self.player().decide(v)['status'],'waiting_for_permission')
        v=view(); v['money']=1499
        self.assertEqual(self.player().decide(v)['status'],'waiting_for_income')
        self.assertEqual(self.player().decide(view())['order'].actor_id,7)

    def test_no_duplicate_purchase_before_ack_and_observed_queue(self):
        p=self.player(); v=view(); first=p.decide(v)['order']
        v['frame']=60; self.assertEqual(p.decide(v)['status'],'waiting_for_command_record')
        p.acknowledge(first.sequence,True)
        v['frame']=90; self.assertEqual(p.decide(v)['status'],'waiting_for_command_record')
        v['appliedCommandSequence']=1
        v['queued']=[dict(id=8,owner='player',template='Chem_GLASupplyStash')]
        self.assertNotEqual(p.decide(v)['status'],'order')
        with self.assertRaises(ValueError):p.acknowledge(1,True)

    def test_rejected_command_is_fault_not_plan_loss(self):
        p=self.player(); p.decide(view()); p.acknowledge(1,False)
        self.assertTrue(p.decide(view())['status'].startswith('controller_fault'))

    def test_no_hidden_enemy_knowledge_influences_purchase(self):
        v=view(); other=deepcopy(v); other['observerOnlyEnemies']=[dict(id=99,template='SecretEnemy')]
        self.assertEqual(self.player().decide(v),self.player().decide(other))

    def test_busy_foreign_or_dead_builder_cannot_be_used(self):
        for change in (dict(idle=False),dict(owner='enemy'),dict(dead=True)):
            v=view(); v['assets'][0].update(change)
            self.assertEqual(self.player().decide(v)['status'],'waiting_for_producer')

    def test_invalid_placement_waits_without_spawning(self):
        v=view(); v['placements']['near_supply']=False
        self.assertEqual(self.player().decide(v)['status'],'waiting_for_placement')

    def test_replaces_observed_losses_and_never_claims_hold(self):
        goal=Goal('force','train','tank',2,'factory')
        p=MissionPlayer('private','seed','a'*64,[goal]); v=view()
        v['assets']=[dict(id=1,owner='player',ready=True,idle=True,template='factory'),
            dict(id=2,owner='player',ready=True,template='tank'),dict(id=3,owner='player',ready=True,template='tank')]
        v['purchases']['tank']=dict(apUnlocked=True,nativeLegal=True,powerReady=True,actualCost=700)
        self.assertEqual(p.decide(v)['status'],'force_ready_not_mission_proof')
        v['frame']=60;v['assets'][2]['dead']=True
        self.assertEqual(p.decide(v)['order'].template,'tank')

    def test_timeout_interruption_and_wrong_seed_stop(self):
        p=self.player(); v=view(); p.decide(v);v['frame']=331
        self.assertTrue(p.decide(v)['status'].startswith('controller_fault'))
        v=view();v['seedId']='wrong'
        self.assertTrue(self.player().decide(v)['status'].startswith('harness_fault'))
        v=view();v['interrupted']=True
        self.assertTrue(self.player().decide(v)['status'].startswith('inconclusive'))

    def test_duplicate_assets_and_invalid_clock_never_establish_a_force(self):
        v=view(); v['assets'].append(deepcopy(v['assets'][0]))
        self.assertTrue(self.player().decide(v)['status'].startswith('harness_fault'))
        v=view();v['frame']=-1
        self.assertTrue(self.player().decide(v)['status'].startswith('harness_fault'))


if __name__=='__main__':unittest.main()
