"""Offline mission-player decision core. No transport, engine hook or launch path.

The future native adapter must supply these observations from real player state
and submit returned orders through ordinary commands, not direct spawning.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Goal:
    id: str
    command: str
    template: str
    quantity: int
    producer: str = ''
    location: str = ''


@dataclass(frozen=True)
class Order:
    sequence: int
    case_id: str
    seed_id: str
    source_hash: str
    goal_id: str
    command: str
    template: str
    actor_id: int
    location: str


class MissionPlayer:
    """Maintain a finite force/build order using only permitted player knowledge."""
    def __init__(self, case_id, seed_id, source_hash, goals, *, max_orders=100, max_frame=27000):
        if (not case_id or not seed_id or len(source_hash)!=64 or not goals
                or len(goals)>64 or not 1<=max_orders<=500 or not 1<=max_frame<=108000):
            raise ValueError('Invalid private mission-player bounds')
        for goal in goals:
            if (not isinstance(goal,Goal) or goal.command not in ('build','train')
                    or not goal.id or not goal.template or not goal.producer
                    or type(goal.quantity) is not int or not 1<=goal.quantity<=64
                    or (goal.command=='build' and not goal.location)):
                raise ValueError('Unsupported mission-player goal')
        if len({g.id for g in goals})!=len(goals): raise ValueError('Duplicate goal identity')
        self.case_id,self.seed_id,self.source_hash=case_id,seed_id,source_hash
        self.goals=tuple(goals); self.max_orders=max_orders; self.max_frame=max_frame
        self.last_decision=-30; self.last_frame=-1; self.pending=None
        self.accepted=False; self.sequence=0; self.stopped=None

    def acknowledge(self, sequence, accepted):
        if not self.pending or sequence!=self.pending.sequence or type(accepted) is not bool:
            raise ValueError('Unexpected or duplicate command acknowledgment')
        if self.accepted: raise ValueError('Command already acknowledged')
        if not accepted:
            self.stopped='controller_fault: ordinary command rejected'
        self.accepted=accepted

    def decide(self, view):
        if self.stopped: return {'status':self.stopped}
        if any(view.get(k)!=v for k,v in (
                ('caseId',self.case_id),('seedId',self.seed_id),('sourceHash',self.source_hash))):
            self.stopped='harness_fault: wrong case/seed/source'; return {'status':self.stopped}
        frame=view.get('frame')
        if type(frame) is not int or frame<0 or frame<self.last_frame:
            self.stopped='harness_fault: invalid clock'; return {'status':self.stopped}
        self.last_frame=frame
        if view.get('interrupted'):
            self.stopped='inconclusive: interrupted'; return {'status':self.stopped}
        if frame>self.max_frame:
            self.stopped='inconclusive: case budget reached'; return {'status':self.stopped}
        if self.pending:
            applied=view.get('appliedCommandSequence',0)
            if type(applied) is not int or applied>self.sequence:
                self.stopped='harness_fault: impossible applied command'; return {'status':self.stopped}
            if self.accepted and applied==self.pending.sequence:
                self.pending=None; self.accepted=False
            else:
                if frame-self.last_decision>300:
                    self.stopped='controller_fault: command not observed in ordinary state'
                    return {'status':self.stopped}
                return {'status':'waiting_for_command_record'}
        if frame-self.last_decision<30: return {'status':'waiting_for_decision'}
        self.last_decision=frame
        assets=view.get('assets',[]); queued=view.get('queued',[])
        if (not isinstance(assets,list) or not isinstance(queued,list)
                or type(view.get('money')) is not int or view['money']<0):
            self.stopped='harness_fault: incomplete player view'; return {'status':self.stopped}
        if (len(assets)>1024 or len(queued)>256
                or any(not isinstance(a,dict) or type(a.get('id')) is not int or a['id']<=0
                       for a in assets+queued)
                or len({a['id'] for a in assets})!=len(assets)
                or len({a['id'] for a in queued})!=len(queued)):
            self.stopped='harness_fault: malformed or duplicate player assets'; return {'status':self.stopped}
        for goal in self.goals:
            own=lambda a: a.get('owner')=='player' and not a.get('dead',False)
            count=sum(own(a) and a.get('ready') is True and a.get('template')==goal.template for a in assets)
            count+=sum(own(a) and a.get('template')==goal.template for a in queued)
            if count>=goal.quantity: continue
            permission=view.get('purchases',{}).get(goal.template,{})
            if not all(permission.get(k) is True for k in ('apUnlocked','nativeLegal','powerReady')):
                return {'status':'waiting_for_permission','goal':goal.id}
            cost=permission.get('actualCost')
            if type(cost) is not int or cost<0:
                self.stopped='harness_fault: missing native price'; return {'status':self.stopped}
            if view['money']<cost: return {'status':'waiting_for_income','goal':goal.id}
            if goal.command=='build' and view.get('placements',{}).get(goal.location) is not True:
                return {'status':'waiting_for_placement','goal':goal.id}
            actors=[a for a in assets if own(a) and a.get('ready') is True
                and a.get('template')==goal.producer and a.get('idle') is True
                and type(a.get('id')) is int and a['id']>0]
            if not actors: return {'status':'waiting_for_producer','goal':goal.id}
            if self.sequence>=self.max_orders:
                self.stopped='inconclusive: order budget reached'; return {'status':self.stopped}
            actor=min(actors,key=lambda a:a['id'])
            self.sequence+=1
            self.pending=Order(self.sequence,self.case_id,self.seed_id,self.source_hash,
                goal.id,goal.command,goal.template,actor['id'],goal.location)
            return {'status':'order','order':self.pending}
        return {'status':'force_ready_not_mission_proof'}


def toxin_tank_opening():
    """Proposal only: no RPG permission, no free army or fabricated income."""
    return (
        Goal('supply','build','Chem_GLASupplyStash',1,'Chem_GLAInfantryWorker','near_supply'),
        Goal('collectors','train','Chem_GLAInfantryWorker',6,'Chem_GLACommandCenter'),
        Goal('dealer','build','Chem_GLAArmsDealer',1,'Chem_GLAInfantryWorker','protected_dealer'),
        Goal('scorpions','train','Chem_GLATankScorpion',6,'Chem_GLAArmsDealer'),
        Goal('quads','train','Chem_GLAVehicleQuadCannon',3,'Chem_GLAArmsDealer'),
    )
