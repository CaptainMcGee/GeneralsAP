"""Synthetic arithmetic and permission checks, not game balance evidence."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from copy import deepcopy
from dataclasses import replace
import unittest

from test_foundry_content import c, fixtures, Route
from _foundry_offline import mission_readiness as m
from _foundry_offline.permanent_rewards import RewardPolicy, REWARD_ITEMS


def seal(pack):
    pack['mechanicsHash'] = m.digest(pack['mechanics'])
    pack['rulesHash'] = m.digest({k:v for k,v in pack.items() if k != 'rulesHash'})
    return pack


def fixture():
    def fact(cost=0, frames=0, category='building', producer='builder', **extra):
        return dict(cost=cost, workFrames=frames, category=category, producer=producer,
                    requires=[], power=0, sourceRef='synthetic arithmetic only', **extra)
    facts = {
        'builder':fact(), 'power':fact(100,10),
        'supply':fact(200,20,freeChildren={'collector':1}), 'factory':fact(500,30),
        'collector':fact(100,10,'collector'),
        'tank':fact(700,40,'vehicle','factory',unitId='attacker'),
        'infantry':fact(300,15,'infantry','barracks'),
        'plane':fact(900,60,'aircraft','airfield'),
        'barracks':fact(400,20), 'airfield':fact(600,30),
    }
    actions = [
        dict(id='supply',kind='buy',template='supply'),
        dict(id='income',kind='income',source='near',after=['supply']),
        dict(id='opening',kind='checkpoint',stage='opening'),
        dict(id='factory',kind='buy',template='factory'),
        dict(id='army',kind='buy',template='tank',count=2,after=['factory']),
        dict(id='first',kind='pressure',atFrame=200,defense={'tank':2},losses={'tank':1}),
        dict(id='replacement',kind='buy',template='tank'),
        dict(id='second',kind='pressure',atFrame=300,defense={'tank':2},losses={'tank':1}),
        dict(id='investment',kind='buy',template='tank',count=2,purpose='Replace loss and expand mobile defense'),
        dict(id='hold',kind='checkpoint',stage='hold',after=['investment'],defense={'tank':3}),
        dict(id='sortie',kind='assign',template='tank',count=2,to='attack'),
        dict(id='base',kind='objective',objective='base',force={'tank':2},homeDefense={'tank':1},
             method='Synthetic objective',sourceRef='synthetic'),
        dict(id='win',kind='checkpoint',stage='win'),
    ]
    plan = dict(id='synthetic',mapKey='air_force',general='tank',basis='reviewed_estimate',
        sourceRefs=['synthetic'],assumptions=['Not a mission estimate'],unresolved=[],
        admittedPlaytest=True,investmentId='investment',objectives=['base'],actions=actions)
    pack = dict(kind=m.KIND,schemaVersion=1,sourceHash='synthetic',nativeDifficulty='normal',
        mechanics=dict(templates=facts,starts={'tank':dict(assets={'builder':1},nativeCash={'air_force':3000})},
            incomeSources={'near':dict(amount=200,stock=6000,periodFrames=20,firstDelayFrames=40,
                requires={'supply':1},collectors={'collector':1},sourceRef='synthetic',ratePercent=80)}),plans=[plan])
    return seal(pack),plan


class MissionReadinessTests(unittest.TestCase):
    def test_pool_checks_alternatives_per_legal_map_checkpoint_and_copy_count(self):
        from _foundry_offline.reinforcements import ROWS

        pack, paid = fixture()
        row = next(row for row in ROWS if row['general'] == 3 and row['copies'] >= 2)
        reinforced = dict(deepcopy(paid), id='reinforced', startingReinforcements={row['key']: 2})
        paid['id'] = 'paid'
        paid['actions'][-2]['items'] = ['Shared Strategy Buildings']
        pack['plans'] = [reinforced, paid]
        self.assertEqual(m.mission_pool_items(pack, (0, 3, 6), ['Shared Strategy Buildings']),
                         {'Shared Strategy Buildings'})
        self.assertEqual(m.mission_pool_items(pack, (0, 3, 6), [row['name']] * 2), {row['name']})

        # Only the unavailable alternative has a complete offered Win route.
        with self.assertRaisesRegex(ValueError, r'air_force win .*2 needed, 1 offered'):
            m.mission_pool_items(pack, (0, 3, 6), [row['name']])

        # An ordinary plan on a different map, an unselected general's plan,
        # and the target general's native-incompatible plan cover no checkpoint.
        pack['plans'] = [reinforced, dict(paid, mapKey='laser'), dict(paid, general='nuke'),
                         dict(paid, general='air_force')]
        with self.assertRaisesRegex(ValueError, r'air_force opening/hold/win .*reinforcements absent'):
            m.mission_pool_items(pack, (0, 3, 6), ['Shared Strategy Buildings'])

        scrambled = deepcopy(paid)
        opening = next(i for i, action in enumerate(scrambled['actions']) if action.get('stage') == 'opening')
        hold = next(i for i, action in enumerate(scrambled['actions']) if action.get('stage') == 'hold')
        scrambled['actions'][opening], scrambled['actions'][hold] = scrambled['actions'][hold], scrambled['actions'][opening]
        pack['plans'] = [scrambled]
        with self.assertRaisesRegex(ValueError, r'air_force hold/win .*lacks an earlier checkpoint'):
            m.mission_pool_items(pack, (0, 3, 6), ['Shared Strategy Buildings'])

    def test_mission_pool_maps_each_plans_requirements_to_its_own_general_scope(self):
        from _foundry_offline.roster_scope import item_name
        from roster_fixtures import scope_policy

        pack, plan = fixture()
        plan['actions'][0]['items'] = ['Shared_RocketInfantry']
        scoped = scope_policy(units='grouped_per_general')
        tank_rockets = item_name('Shared_RocketInfantry', scoped, 3)
        toxin_rockets = item_name('Shared_RocketInfantry', scoped, 6)
        self.assertIsNotNone(tank_rockets)
        self.assertIsNotNone(toxin_rockets)
        self.assertNotEqual(tank_rockets, toxin_rockets)
        self.assertEqual(m.mission_pool_items(pack, (0, 3, 6), [tank_rockets], scope_policy=scoped),
                         {tank_rockets})
        with self.assertRaisesRegex(ValueError, 'No offered mission alternative for air_force'):
            m.mission_pool_items(pack, (0, 3, 6), [toxin_rockets], scope_policy=scoped)

    def run_plan(self, pack=None, plan=None, policy=None, counts=None, field=True, science=False, stage='win'):
        p,a=fixture()
        return m.evaluate_plan(pack or p, plan or a, policy or replace(RewardPolicy(),initial_cash=3000),
            lambda n:(counts or {}).get(n,0),lambda _:field,lambda _:science,stage=stage)

    def test_one_wallet_retains_hold_costs_and_actual_losses(self):
        result=self.run_plan()
        self.assertEqual(result['status'],'supported')
        self.assertEqual(result['stages']['hold']['spent'],4200)
        self.assertEqual(result['stages']['win']['spent'],4200)
        self.assertEqual(result['stages']['win']['bank'],3000+result['stages']['win']['income']-4200)
        self.assertFalse(result['gameplayQualified'])

    def test_money_cannot_supply_missing_unit_or_promotion(self):
        self.assertEqual(self.run_plan(field=False)['status'],'rejected')
        p,a=fixture(); a['actions'][4]['sciences']=['SCIENCE_Test']
        self.assertIn('promotion',self.run_plan(p,a)['reason'])
        self.assertEqual(self.run_plan(p,a,science=True)['status'],'supported')

    def test_counted_starting_money_exact_boundary(self):
        p,a=fixture()
        a['actions']=[dict(id='army',kind='buy',template='tank',count=1),
                      dict(id='ok',kind='checkpoint',stage='opening')]
        p['mechanics']['starts']['tank']['assets']['factory']=1
        p['mechanics']['templates']['tank']['cost']=5400
        for copies,expected in ((0,'rejected'),(4,'rejected'),(5,'supported')):
            result=self.run_plan(p,a,counts={'Progressive Starting Money':copies},stage='opening')
            self.assertEqual(result['status'],expected)
        self.assertEqual(self.run_plan(p,a,policy=replace(RewardPolicy(),initial_cash=3000,
            starting_money_enabled=False),counts={'Progressive Starting Money':100},stage='opening')['status'],'rejected')

    def test_native_cash_is_not_added_to_custom_cash(self):
        p,a=fixture(); p['mechanics']['starts']['tank']['nativeCash']['air_force']=13000
        result=self.run_plan(p,a,stage='opening')
        self.assertEqual(result['stages']['opening']['bank'],2800)
        p['mechanics']['starts']['tank']['nativeCash']={}
        self.assertEqual(self.run_plan(p,a,policy=RewardPolicy())['status'],'unresolved')

    def test_income_is_not_available_before_first_deposit(self):
        p,a=fixture(); p['mechanics']['templates']['factory']['cost']=2900
        r=self.run_plan(p,a)
        self.assertEqual(r['status'],'rejected')
        self.assertEqual(r['trace'][-1]['income'],0)

    def test_income_is_finite_and_not_double_counted(self):
        p,a=fixture(); p['mechanics']['incomeSources']['near']['stock']=250
        result=self.run_plan(p,a)
        self.assertEqual(result['status'],'rejected')
        self.assertLessEqual(result['trace'][-1]['income'],250)
        a['actions'].insert(2,dict(id='double',kind='income',source='near'))
        self.assertEqual(self.run_plan(p,a)['status'],'unresolved')

    def test_collection_requires_real_setup_and_permissions(self):
        p,a=fixture(); p['mechanics']['incomeSources']['near']['requires']['infantry']=1
        self.assertIn('force',self.run_plan(p,a)['reason'])
        del p['mechanics']['incomeSources']['near']['requires']['infantry']
        p['mechanics']['incomeSources']['near']['items']=['Capture Building']
        self.assertIn('income permission',self.run_plan(p,a)['reason'])

    def test_destroyed_collector_stops_deposits(self):
        p,a=fixture()
        a['actions'][5].update(losses={'collector':1},lossRole='income:near')
        self.assertIn('collector',self.run_plan(p,a)['reason'])

    def test_same_worker_cannot_build_and_collect_simultaneously(self):
        p,a=fixture();source=p['mechanics']['incomeSources']['near']
        source['collectors']={'builder':1}
        result=self.run_plan(p,a)
        self.assertIn('Producer/builder missing',result['reason'])

    def test_repairs_and_capture_change_work_not_permissions_or_free_money(self):
        for kind,name,work in (('repair','Building Repairs',91),('capture','Capture Training',95)):
            p,a=fixture()
            a['actions']=[dict(id='service',kind=kind,actor='builder',workFrames=100,cost=200,
                              items=['Capture Building'] if kind=='capture' else []),
                          dict(id='ready',kind='checkpoint',stage='opening',after=['service'])]
            owned={name:1,'Capture Building':1}
            result=self.run_plan(p,a,counts=owned,stage='opening')
            self.assertEqual(result['stages']['opening']['frame'],work)
            self.assertEqual(result['stages']['opening']['bank'],2800)
            if kind=='capture':
                self.assertEqual(self.run_plan(p,a,counts={name:1},stage='opening')['status'],'rejected')

    def test_real_queue_and_production_bonus_deadline(self):
        p,a=fixture(); f=p['mechanics']['templates']['tank']; f['workFrames']=4800
        p['mechanics']['starts']['tank']['assets']['factory']=1
        a['actions']=[dict(id='army',kind='buy',template='tank'),
            dict(id='ready',kind='checkpoint',stage='opening',atFrame=4350,defense={'tank':1})]
        self.assertEqual(self.run_plan(p,a,stage='opening')['status'],'rejected')
        self.assertEqual(self.run_plan(p,a,counts={'Progressive Production':1},stage='opening')['status'],'supported')
        slow=replace(RewardPolicy(),initial_cash=3000,production_step=10)
        self.assertEqual(self.run_plan(p,a,policy=slow,counts={'Progressive Production':1},stage='opening')['status'],'rejected')
        a['actions'][0]['count']=2
        a['actions'][1]['defense']['tank']=2
        self.assertEqual(self.run_plan(p,a,counts={'Progressive Production':1},stage='opening')['status'],'rejected')

    def test_missing_producer_and_technology(self):
        p,a=fixture(); p['mechanics']['templates']['tank']['requires']=['airfield']
        self.assertIn('Physical prerequisite',self.run_plan(p,a)['reason'])
        p['mechanics']['templates']['tank']['requires']=[]
        p['mechanics']['templates']['factory']['items']=['Factories']
        self.assertIn('building permission',self.run_plan(p,a)['reason'])

    def test_simultaneously_ordered_power_is_reserved(self):
        p,a=fixture(); p['mechanics']['templates']['builder']['power']=10
        p['mechanics']['templates']['factory']['power']=-6
        a['actions']=[dict(id='two',kind='buy',template='factory',count=2),
                      dict(id='ok',kind='checkpoint',stage='opening')]
        self.assertIn('power',self.run_plan(p,a,stage='opening')['reason'])

    def test_discount_rounding_per_unit_and_disabled_family(self):
        p,a=fixture(); p['mechanics']['templates']['tank']['cost']=701
        one=self.run_plan(p,a,counts={'Vehicle Discount':1})
        self.assertEqual(one['stages']['hold']['spent'],200+500+5*666)
        disabled=self.run_plan(p,a,policy=replace(RewardPolicy(),initial_cash=3000,
            vehicle_discount_enabled=False),counts={'Vehicle Discount':999})
        self.assertEqual(disabled['stages']['hold']['spent'],200+500+5*701)

    def test_defenders_cannot_be_spent_on_sortie_twice(self):
        p,a=fixture(); a['actions'][10]['count']=3
        self.assertIn('home force',self.run_plan(p,a)['reason'])

    def test_hold_needs_recovery_and_meaningful_investment(self):
        p,a=fixture(); a['actions']=[x for x in a['actions'] if x['id']!='second']
        self.assertEqual(self.run_plan(p,a)['status'],'unresolved')
        p,a=fixture(); a['actions'][8].pop('purpose')
        self.assertIn('investment',self.run_plan(p,a)['reason'])

    def test_win_needs_hold_and_actual_objectives(self):
        for removed in ('hold','base'):
            p,a=fixture(); a['actions']=[x for x in a['actions'] if x['id']!=removed]
            self.assertNotEqual(self.run_plan(p,a)['status'],'supported')

    def test_extra_inventory_cannot_remove_support(self):
        for key,(name,_) in REWARD_ITEMS.items():
            with self.subTest(key=key):
                self.assertEqual(self.run_plan(counts={name:2})['status'],'supported')

    def test_hashes_versions_and_unknown_references_fail_closed(self):
        p,a=fixture(); m.validate_rules(p,'synthetic')
        for changed in (dict(schemaVersion=3),dict(schemaVersion=True),dict(schemaVersion=1.0),
                        dict(sourceHash='other'),dict(nativeDifficulty='easy')):
            bad=deepcopy(p); bad.update(changed); seal(bad)
            with self.assertRaises(ValueError): m.validate_rules(bad,'synthetic')
        p['mechanics']['templates']['tank']['cost']+=1
        with self.assertRaises(ValueError): m.validate_rules(p,'synthetic')

    def test_new_bundle_validates_plan_and_binds_same_source_without_overwriting(self):
        bundle,_=c.compile_content(*fixtures()); before=deepcopy(bundle['authoredSource'])
        pack,_=fixture(); pack['sourceHash']=bundle['sourceHash']; seal(pack)
        bundle['missionRules']=pack
        bundle['bundleHash']=c.digest({k:v for k,v in bundle.items() if k!='bundleHash'})
        c.validate_bundle(bundle)
        self.assertEqual(bundle['authoredSource'],before)
        bundle['missionRules']['schemaVersion']=99; seal(bundle['missionRules'])
        bundle['bundleHash']=c.digest({k:v for k,v in bundle.items() if k!='bundleHash'})
        with self.assertRaises(ValueError): c.validate_bundle(bundle)

    def test_resource_rules_use_actual_inventory_and_never_fall_back(self):
        bundle,_=c.compile_content(*fixtures())
        pack,plan=fixture(); pack['sourceHash']=bundle['sourceHash']; seal(pack)
        bundle['missionRules']=pack
        has=lambda name,_:name=='Shared_RocketInfantry'
        r=m.readiness(bundle,replace(RewardPolicy(),initial_cash=3000),'air_force','win',
            Route('China','Tank'),has,lambda *_:0,1)
        self.assertEqual(r['status'],'supported')
        self.assertEqual(m.readiness(bundle,replace(RewardPolicy(),initial_cash=3000),'air_force','win',
            Route('China','Tank'),lambda *_:False,lambda *_:0,1)['status'],'rejected')
        self.assertEqual(m.readiness(bundle,replace(RewardPolicy(),initial_cash=3000),'air_force','win',
            Route('GLA','Toxin'),has,lambda *_:0,1)['status'],'unresolved')
        self.assertEqual(m.readiness(bundle,replace(RewardPolicy(),initial_cash=3000),'air_force','win',
            Route('China','Tank'),has,None,1)['status'],'unresolved')

    def test_only_families_read_by_admitted_plans_become_logical(self):
        from _foundry_offline.reward_openings import progression_families
        pack,_=fixture(); bundle=dict(sourceHash='synthetic',missionRules=pack)
        self.assertEqual(progression_families(bundle,RewardPolicy(),(0,3,6)),
                         {'starting_money','production','vehicle_discount'})
        pack['plans'][0]['admittedPlaytest']=False; seal(pack)
        # No admission means no new claimed route, including no starting-money shortcut.
        self.assertEqual(m.used_effects(pack),set())


if __name__=='__main__': unittest.main()
