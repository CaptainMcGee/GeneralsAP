"""Owned starting forces and mission accounting; no gameplay or authored edits."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from itertools import product
from types import SimpleNamespace
import unittest

from test_foundry_content import c, Route
from roster_fixtures import bundle,reviewed_bundle,scope_policy,slot,with_camp_reviews
from _foundry_offline import reinforcements as r
from _foundry_offline.permanent_rewards import RewardPolicy,PoolMismatch
from _foundry_offline.reward_pool import plan_pool
from _foundry_offline import mission_readiness as m
from test_mission_readiness_v2 import fixture
from test_mission_readiness import seal


class StartingReinforcementTests(unittest.TestCase):
    def test_catalog_counts_and_exact_names(self):
        self.assertEqual(len(r.ROWS),82)
        self.assertEqual(sum(x['copies'] for x in r.ROWS),155)
        from _foundry_offline.items import ITEM_NAME_TO_ID
        self.assertEqual(len(ITEM_NAME_TO_ID),len(set(ITEM_NAME_TO_ID.values())))
        self.assertEqual(len({x['engine'] for x in r.ROWS}),82)
        for text in ('Starting Toxin Rebel (Toxin)','Starting RPG Trooper (Demolition)',
                     'Starting Toxin RPG Trooper (Toxin)','Starting Laser Tank (Laser)',
                     'Starting Emperor Overlord (Tank)','Starting Assault Troop Crawler (Infantry)'):
            self.assertIn(text,r.BY_NAME)
        self.assertFalse(any('Jet' in x['engine'] or 'Hacker' in x['engine'] for x in r.ROWS))
        self.assertTrue(any(x['children'] for x in r.ROWS))

    def test_options_are_off_and_do_not_change_legacy_reward_policy(self):
        from _foundry_offline.options import StartingReinforcements,ReinforcementItemCount
        self.assertEqual(StartingReinforcements.default,0)
        self.assertEqual(ReinforcementItemCount.from_text('all').value,0)
        self.assertIsNone(r.selected(SimpleNamespace(),(0,3,6)))
        with self.assertRaises(ValueError):r.selected(SimpleNamespace(reinforcement_item_count=SimpleNamespace(value=1)),(0,3,6))
        self.assertNotIn('reinforcements',RewardPolicy().to_dict())

    def test_every_budget_is_bounded_deterministic_and_does_not_silently_fill(self):
        for selected in (tuple(range(9)),(0,3,6),(1,4,8)):
            p=r.policy(selected);maximum=len(r.items(p))
            for n in range(1,maximum+1):
                q=r.policy(selected,n)
                self.assertEqual(len(r.items(q)),n);self.assertEqual(q,r.policy(selected,n))
                r.validate(q,selected)
            with self.assertRaises(ValueError):r.policy(selected,maximum+1)
        self.assertEqual(len(r.items(r.policy(tuple(range(9)),151))),151)

    def test_corrupt_wrong_general_unknown_version_and_boolean_counts_refused(self):
        p=r.policy((0,3,6));r.validate(p,(0,3,6))
        for key,value in [('schemaVersion',True),('catalogHash','0'*64),('counts',[1]),('id','old')]:
            bad=deepcopy(p);bad[key]=value
            with self.assertRaises(ValueError):r.validate(bad)
        bad=deepcopy(p);bad['counts'][0]=True
        with self.assertRaises(ValueError):r.validate(bad)
        with self.assertRaises(ValueError):r.validate(p,(1,4,8))

    def test_receipts_preserve_sparse_sequences_and_cap_excess_copies(self):
        p=r.policy(tuple(range(9)));row=r.ROWS[0]
        history=[(10+i*7,row['id']) for i in range(row['copies']+2)]
        receipts=r.receipt_history(p,history,tuple(range(9)))
        self.assertEqual([e['sequence'] for e in receipts],[x[0] for x in history[:row['copies']]])
        for bad in ([(0,row['id']),(0,row['id'])],[(True,row['id'])],[(0,-1)]):
            with self.assertRaises(ValueError):r.receipt_history(p,bad,tuple(range(9)))

    def test_all_eight_yaml_combinations_add_exactly_the_chosen_pool(self):
        from _foundry_offline.roster_scope import select_camps
        b=reviewed_bundle();before=deepcopy(b)
        for units,upgrades in product(('grouped','grouped_per_general','individual_shared','individual_general'),('shared','per_general')):
            scope=scope_policy(units,upgrades,camps=9);active=select_camps(b,scope)
            args=(active,replace(RewardPolicy(),unit_unlock_mode=units),tuple(range(9)),'shuffled_optional')
            with self.assertRaises(PoolMismatch) as old:plan_pool(*args,scope_policy=scope)
            if old.exception.report['itemCount'] + 155 == 583:
                pool, report = plan_pool(*args,scope_policy=scope,reinforcement_policy=r.policy(tuple(range(9))))
                self.assertEqual(len(pool),583)
            else:
                with self.assertRaises(PoolMismatch) as new:
                    plan_pool(*args,scope_policy=scope,reinforcement_policy=r.policy(tuple(range(9))))
                report = new.exception.report
            self.assertEqual(report['itemCount']-old.exception.report['itemCount'],155)
            self.assertEqual(report['locationCount'],583)
        self.assertEqual(b,before)

    def test_exact_synthetic_pool_uses_explicit_count_and_never_changes_checks(self):
        from _foundry_offline.roster_scope import select_camps
        scope=scope_policy('individual_general','per_general',camps=9)
        b=select_camps(reviewed_bundle(),scope);p=replace(RewardPolicy(),unit_unlock_mode='individual_general')
        # Six income copies plus R5 unpaused production (4) & vehicle discount (2) leave room for 145 starting reinforcements.
        with self.assertRaises(PoolMismatch) as short:
            plan_pool(b,p,tuple(range(9)),'shuffled_optional',scope_policy=scope,
                      reinforcement_policy=r.policy(tuple(range(9)),143))
        self.assertEqual(short.exception.report['difference'],2)
        pool,report=plan_pool(b,p,tuple(range(9)),'shuffled_optional',scope_policy=scope,
                             reinforcement_policy=r.policy(tuple(range(9)),145))
        self.assertEqual(len(pool),583);self.assertEqual(report['difference'],0)
        self.assertEqual(sum(n for name,n in Counter(pool).items() if name in r.BY_NAME),145)
        self.assertEqual(sum(len(c['units']) for c in b['camps']),576)
        self.assertNotIn('Building Repairs',pool);self.assertNotIn('Supply Cache',pool)
        self.assertTrue(all(report['classifications'][name]=='useful' for name in set(pool)&r.BY_NAME.keys()))

    def test_slot_policy_is_explicit_and_old_payloads_unchanged(self):
        from _foundry_offline.roster_scope import upgrade_policy,select_camps
        scope=scope_policy();b=select_camps(reviewed_bundle(),scope)
        kw=dict(starter_generals=tuple(range(9)),scope_policy=scope,upgrade_policy=upgrade_policy(scope),
                reward_policy=replace(RewardPolicy(),unit_unlock_mode=scope['units']).to_dict())
        old=c.build_seed_data(b,'test','slot','nonce',**kw);before=deepcopy(old)
        new=c.build_seed_data(b,'test','slot','nonce',reinforcement_policy=r.policy(tuple(range(9))),**kw)
        self.assertEqual(new['logicModel'],r.MODEL);self.assertEqual(new['version'],3)
        new.pop('reinforcementPolicy');new['logicModel']=old['logicModel']
        self.assertEqual(new,old);self.assertEqual(old,before)

    def mission(self):
        pack,plan=fixture();row=next(x for x in r.ROWS if x['engine']=='Tank_ChinaInfantryRedguard')
        pack['mechanics']['templates'][row['engine']]=dict(cost=150,workFrames=100,category='infantry',
            requires=[],producer='builder',power=0,sourceRef='synthetic',unitId=row['unitId'])
        plan['startingReinforcements']={row['key']:2}
        plan['actions']=[dict(id='opening',kind='checkpoint',stage='opening',defense={row['engine']:2})]
        plan['assessments']={'opening':plan['assessments']['opening']}
        return seal(pack),plan,row

    def test_owned_reinforcements_are_exact_free_assets_not_automatic_hold_or_win(self):
        pack,plan,row=self.mission();m.validate_rules(pack,'synthetic');before=deepcopy(pack)
        result=m.evaluate_plan(pack,plan,RewardPolicy(),lambda n:2 if n==row['name'] else 0,
            lambda uid:uid==row['unitId'],lambda _:False,stage='opening',reinforcement_policy=r.policy((0,3,6)))
        self.assertEqual(result['status'],'supported');self.assertEqual(result['stages']['opening']['spent'],0)
        self.assertIn(row['name'],m.referenced_items(pack))
        self.assertNotIn(row['name'],m.used_effects(pack))
        for stage in ('hold','win'):
            self.assertEqual(m.evaluate_plan(pack,plan,RewardPolicy(),lambda _:4,lambda _:True,lambda _:True,
                stage=stage,reinforcement_policy=r.policy((0,3,6)))['status'],'unresolved')
        self.assertEqual(pack,before)

    def test_required_reinforcement_is_progression_and_missing_seed_policy_blocks(self):
        from _foundry_offline.roster_scope import select_camps
        scope=scope_policy('individual_general','per_general',camps=9)
        pack,plan,row=self.mission()
        b=select_camps(with_camp_reviews(bundle(), pack, counts=(9,)),scope)
        p=replace(RewardPolicy(),unit_unlock_mode='individual_general')
        with self.assertRaisesRegex(ValueError,'absent from this seed'):
            plan_pool(b,p,tuple(range(9)),'shuffled_optional',scope_policy=scope)
        pool,report=plan_pool(b,p,tuple(range(9)),'shuffled_optional',scope_policy=scope,
            reinforcement_policy=r.policy(tuple(range(9)),145))
        self.assertEqual(report['classifications'][row['name']],'progression')
        from unittest.mock import patch
        from _foundry_offline.items import create_item
        from BaseClasses import ItemClassification
        world=SimpleNamespace(player=1,options=SimpleNamespace(starting_reinforcements=SimpleNamespace(value=1)),
            scope_policy=lambda:None,require_reward_pool=lambda:(pool,report))
        with patch('_foundry_offline.reward_pool.selected_policy',return_value=p):
            item=create_item(world,row['name'])
        self.assertEqual(item.classification,ItemClassification.progression)

    def test_missing_unlock_copies_policy_and_passenger_proof_do_not_pass(self):
        pack,plan,row=self.mission()
        for owned,field,policy in ((lambda _:0,lambda _:True,r.policy((0,3,6))),
                                  (lambda _:4,lambda _:False,r.policy((0,3,6))),
                                  (lambda _:4,lambda _:True,None)):
            result=m.evaluate_plan(pack,plan,RewardPolicy(),owned,field,lambda _:False,
                stage='opening',reinforcement_policy=policy)
            self.assertNotEqual(result['status'],'supported')
        plan['startingReinforcements']={next(x['key'] for x in r.ROWS if x['general']==0):1}
        with self.assertRaises(ValueError):m.validate_rules(seal(pack),'synthetic')

    def test_additional_inventory_does_not_force_a_larger_opening_army(self):
        pack,plan,row=self.mission()
        a=m.evaluate_plan(pack,plan,RewardPolicy(),lambda n:2 if n==row['name'] else 0,lambda _:True,
            lambda _:False,stage='opening',reinforcement_policy=r.policy((0,3,6)))
        b=m.evaluate_plan(pack,plan,RewardPolicy(),lambda n:4 if n==row['name'] else 0,lambda _:True,
            lambda _:False,stage='opening',reinforcement_policy=r.policy((0,3,6)))
        self.assertEqual(a,b)

    def test_reinforced_transports_require_exact_passengers_and_do_not_double_count(self):
        pack,plan,_=self.mission();row=next(x for x in r.ROWS if x['engine']=='Tank_ChinaVehicleTroopCrawler')
        self.assertTrue(row['children'])
        facts=pack['mechanics']['templates']
        facts[row['engine']]=dict(cost=1400,workFrames=200,category='vehicle',requires=[],producer='builder',power=0,
            sourceRef='synthetic',unitId=row['unitId'],freeChildren=dict(row['children']))
        for child,n in row['children'].items():facts[child]=dict(cost=150,workFrames=50,category='infantry',requires=[],
            producer='builder',power=0,sourceRef='synthetic',unitId='unit_'+child)
        plan['startingReinforcements']={row['key']:1}
        plan['actions'][0]['defense']={row['engine']:1,**row['children']}
        def evaluate(field):return m.evaluate_plan(pack,plan,RewardPolicy(),lambda _:1,field,lambda _:False,
            stage='opening',reinforcement_policy=r.policy((0,3,6)))
        self.assertEqual(evaluate(lambda _:True)['status'],'supported')
        self.assertEqual(evaluate(lambda uid:uid==row['unitId'])['status'],'rejected')
        child=next(iter(row['children']));plan['actions'][0]['defense'][child]+=1
        self.assertEqual(evaluate(lambda _:True)['status'],'rejected')


if __name__=='__main__':unittest.main()
