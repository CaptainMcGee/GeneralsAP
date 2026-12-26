"""Real native facts/AP states for provisional economic candidates, not clears."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from copy import deepcopy
from collections import Counter
from dataclasses import replace
from pathlib import Path
import re
from types import SimpleNamespace
import unittest

from archipelago_build_foundry import REPO, read
from archipelago_mission_objectives import matchup_tactics
from archipelago_prepare_roster_estimates import native_ledger, prepare_cases, ROUTES
from test_foundry_ap_state import MultiWorld, CollectionState, c
from _foundry_offline import mission_readiness as m
from _foundry_offline.foundry_source import GENERAL_ROUTES, Route
from _foundry_offline.permanent_rewards import RewardPolicy, STANDARD_STARTING_MONEY_CAP
from _foundry_offline.reward_access import state_has

BASE=REPO/'build/archipelago'
CONTENT=BASE/'mission-readiness-20261116-a/proposals-g/content.provisional.json'
GAME=BASE/'medium-placement-tank-check-20261108-a/Runtime/Game'
INPUTS=(BASE/'mission-openings-20261031-a/source-audit-final.json',
        BASE/'mission-readiness-v2-20261109-a/content/decoded-mission-sources.json',
        BASE/'mission-openings-20261031-a/terrain-survey-final.json')


@unittest.skipUnless(CONTENT.is_file() and (GAME/'INIZH.big').is_file() and all(p.is_file() for p in INPUTS),'Matched local retail and source fixtures required')
class RosterResourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.content=read(CONTENT)
        cls.ledger=native_ledger(GAME,cls.content['authoredSource'])
        cls.inputs=[read(p) for p in INPUTS]
        # Preserve the historical v1 fixtures; v2 safety-margin/frontier probes
        # use an explicit matched policy rather than rewriting these receipts.
        cls.policy=replace(RewardPolicy(),initial_cash=5000,starting_money_cap=8500,supply_economy_enabled=True)
        cls.report=prepare_cases(cls.content,cls.ledger,*cls.inputs,economy_policy=cls.policy)
        cls.conventional=prepare_cases(cls.content,cls.ledger,*cls.inputs,boss_conventional=True,economy_policy=cls.policy)
        cls.two_collectors=prepare_cases(cls.content,cls.ledger,*cls.inputs,boss_conventional=True,extra_collector=True,economy_policy=cls.policy)
        cls.scouts=prepare_cases(cls.content,cls.ledger,*cls.inputs,usa_scout=True,economy_policy=cls.policy)
        cls.gla_dock=prepare_cases(cls.content,cls.ledger,*cls.inputs,gla_dock_hold=True,economy_policy=cls.policy)
        cls.tank_ordinary=prepare_cases(cls.content,cls.ledger,*cls.inputs,tank_conventional=True,economy_policy=cls.policy)

    def bundle(self,case,*,diagnostic=False):
        plan=deepcopy(case['plan'])
        if diagnostic:plan['admittedPlaytest']=True
        pack=dict(kind=m.KIND,nativeDifficulty='normal',schemaVersion=4,
                  sourceHash=self.content['sourceHash'],mechanics=case['mechanics'],plans=[plan])
        pack['mechanicsHash']=m.digest(pack['mechanics']);pack['rulesHash']=m.digest(pack)
        return dict(self.content,missionRules=pack)

    def state(self,case):
        multi=MultiWorld(1);multi.worlds[1]=SimpleNamespace(game=c.GAME_NAME)
        state=CollectionState(multi)
        state.prog_items[1].update(case['declaredInventory'])
        return state

    def test_exact_roster_native_economics_and_no_grants(self):
        self.assertEqual(self.ledger['unresolved'],[])
        self.assertEqual(set(self.ledger['starts']),set(ROUTES))
        cases=self.report['cases']
        self.assertEqual(len(cases),65)
        self.assertEqual(len({(r['general'],r['mapKey']) for r in cases}),65)
        self.assertEqual(sum(r['mapKey']=='boss' for r in cases),9)
        for case in cases:
            self.assertNotEqual(case['general'],case['mapKey'])
            self.assertEqual(case['plan']['startingReinforcements'],{})
            self.assertFalse(case['admittedForAP'])
            self.assertFalse(case['plan']['admittedPlaytest'])
            self.assertFalse(case['gameplayQualified'])
            self.assertNotIn('Progressive Starting Money',case['declaredInventory'])
            self.assertFalse(any(n.startswith('Starting ') for n in case['declaredInventory']))
            m.validate_rules(self.bundle(case)['missionRules'],self.content['sourceHash'])

    def test_each_stage_replays_with_real_ap_inventory_and_missing_factory_control(self):
        positives=0
        for case in self.report['cases']:
            state=self.state(case)
            route=Route(*GENERAL_ROUTES[case['general']],native_science_has=lambda _:False)
            bundle=self.bundle(case,diagnostic=True)
            for stage in ('hold','win'):
                outcome=m.readiness(bundle,self.policy,case['mapKey'],stage,route,state_has(state),state.count,1)
                expected=case['stages'][stage]['status']
                self.assertEqual(outcome['status'],expected,(case['general'],case['mapKey'],stage,outcome))
                positives+=expected=='supported'
                state.prog_items[1]['Shared War Factories and Arms Dealers']=0
                blocked=m.readiness(bundle,self.policy,case['mapKey'],stage,route,state_has(state),state.count,1)
                self.assertNotEqual(blocked['status'],'supported',(case['general'],case['mapKey'],stage))
                self.assertNotEqual(case['missingFactoryControls'][stage]['status'],'supported')
                state.prog_items[1]['Shared War Factories and Arms Dealers']=1
            if case['stages']['win']['status']=='supported':
                self.assertEqual(case['stages']['hold']['status'],'supported')
                self.assertTrue(case['stages']['win']['sustainChecks'])
        # This explicit shortfall is a fixture regression, not a conclusion
        # that alternative armies or legitimate additional economies cannot win.
        self.assertEqual(positives,123)

    def test_no_cross_general_fallback_and_no_all_items_inventory(self):
        for case in self.report['cases']:
            state=self.state(case)
            other='laser' if case['general']!='laser' else 'toxin'
            result=m.readiness(self.bundle(case,diagnostic=True),self.policy,case['mapKey'],'hold',
                              Route(*GENERAL_ROUTES[other]),state_has(state),state.count,1)
            self.assertNotEqual(result['status'],'supported')
            self.assertLess(len(case['declaredInventory']),15)

    def test_siege_permission_does_not_leak_back_into_air_force_hold(self):
        case=next(row for row in self.report['cases'] if row['general']=='air_force' and row['mapKey']=='tank')
        state=self.state(case);state.prog_items[1]['Shared Artillery']=0
        route=Route(*GENERAL_ROUTES['air_force'],native_science_has=lambda _:False)
        check=lambda stage:m.readiness(self.bundle(case,diagnostic=True),self.policy,'tank',stage,route,state_has(state),state.count,1)
        self.assertEqual(check('hold')['status'],'supported')
        self.assertNotEqual(check('win')['status'],'supported')

    def test_bonus_receipts_are_separate_minimal_tested_later_return_examples(self):
        found={}
        for case in self.report['cases']:
            for alternative in case['alternatives']:
                self.assertEqual(alternative['kind'],'hypothetical_owned_bonus_receipts')
                pair=(case['general'],case['mapKey']);found[pair]=alternative
                self.assertNotEqual(case['stages']['win']['status'],'supported')
                state=self.state(case)
                state.prog_items[1]['Progressive Starting Money']=alternative['startingMoneyCopies']
                self.assertFalse({'Vehicle Discount','Progressive Production'} & alternative['declaredInventory'].keys())
                route=Route(*GENERAL_ROUTES[case['general']],native_science_has=lambda _:False)
                check=lambda:m.readiness(self.bundle(case,diagnostic=True),self.policy,case['mapKey'],'win',route,state_has(state),state.count,1)
                self.assertEqual(check()['status'],'supported')
                state.prog_items[1]['Progressive Starting Money']-=1
                self.assertNotEqual(check()['status'],'supported',pair)
        self.assertEqual(set(found),{('laser','superweapon'),('tank','boss'),('superweapon','boss')})
        self.assertEqual(found['laser','superweapon']['additionalCash'],2000)
        self.assertEqual(found['tank','boss']['additionalCash'],5500)
        self.assertEqual(found['superweapon','boss']['additionalCash'],8500)

    def test_exported_plan_does_not_admit_and_diagnostic_copy_does_not_mutate_it(self):
        case=next(row for row in self.report['cases'] if row['general']=='air_force' and row['mapKey']=='tank')
        before=deepcopy(case);state=self.state(case)
        route=Route(*GENERAL_ROUTES['air_force'],native_science_has=lambda _:False)
        check=lambda diagnostic:m.readiness(self.bundle(case,diagnostic=diagnostic),self.policy,'tank','hold',route,state_has(state),state.count,1)
        self.assertNotEqual(check(False)['status'],'supported')
        self.assertEqual(check(True)['status'],'supported')
        self.assertNotEqual(check(False)['status'],'supported')
        self.assertEqual(case,before)

    def test_conditional_early_aa_order_is_paid_and_preserves_final_army(self):
        late=prepare_cases(self.content,self.ledger,*self.inputs,early_aa=False,economy_policy=self.policy)
        old={(row['general'],row['mapKey']):row for row in late['cases']}
        checked=0
        for case in self.report['cases']:
            if case['general'] not in ('tank','nuke','toxin','demolition') or case['mapKey'] not in ('air_force','superweapon'):continue
            previous=old[case['general'],case['mapKey']]
            purchases=lambda row:Counter(a['template'] for a in row['plan']['actions'] if a['kind']=='buy')
            self.assertEqual(purchases(case),purchases(previous))
            self.assertEqual(case['declaredInventory'],previous['declaredInventory'])
            self.assertEqual(case['plan']['sustain'],previous['plan']['sustain'])
            opening=next(a for a in case['plan']['actions'] if a.get('stage')=='opening')
            label,=opening['defense']
            self.assertTrue('Gattling' in label or 'QuadCannon' in label)
            def completion(row):
                action=next(a for a in row['plan']['actions'] if a.get('template')==label)
                trace=next(t for t in row['stages']['hold']['trace'] if t['action']==action['id'])
                return trace['frame']+row['mechanics']['templates'][label]['workFrames']
            self.assertLess(completion(case),completion(previous))
            self.assertEqual(case['stages']['win']['status'],previous['stages']['win']['status'])
            checked+=1
        self.assertEqual(checked,8)

    def test_china_stealth_detector_is_paid_twice_with_its_own_permission(self):
        for general,prefix in (('tank','Tank'),('nuke','Nuke')):
            case=next(r for r in self.report['cases'] if r['general']==general and r['mapKey']=='stealth')
            label=prefix+'_ChinaVehicleListeningOutpost'
            fact=case['mechanics']['templates'][label]
            self.assertFalse(fact['nativeDetection']['initiallyDisabled'])
            self.assertEqual(case['plan']['sustain']['defense'][label],1)
            self.assertEqual(sum(a.get('template')==label and a['kind']=='buy' for a in case['plan']['actions']),2)
            state=self.state(case);self.assertEqual(state.count('Shared Infantry Vehicles',1),1)
            state.prog_items[1]['Shared Infantry Vehicles']=0
            for stage in ('hold','win'):
                result=m.readiness(self.bundle(case,diagnostic=True),self.policy,'stealth',stage,Route(*GENERAL_ROUTES[general]),state_has(state),state.count,1)
                self.assertNotEqual(result['status'],'supported')

    def test_tank_boss_home_purchases_match_the_scripted_dispatch_branches(self):
        case = next(c for c in self.conventional['cases'] if c['general'] == 'tank')
        native = self.inputs[1]['GC_ChinaBoss']
        scripts = {s['name']:s for s in native['scripts'] if s['active'] and s['normal'] and s.get('groupActive') is not False}
        branches = [('T 5 - Ranger attack', 'spec - barracks', 'EVENT - ranger attack'),
                    ('T 8 + defense - paladin attack', 'Base Defenses', 'EVENT - paladin attack'),
                    ('T 12 + war fact - buggies', 'spec - war factory', 'EVENT - buggy attack')]
        plan = case['plan']
        home_purchases = set()
        for action in plan['actions']:
            if action.get('stage') == 'hold':
                break
            if action['kind'] == 'buy':
                home_purchases.add(action['template'])
        for branch, (name, object_list, team) in zip(case['tactics']['homePressure'], branches, strict=True):
            counter, ownership = scripts[name]['conditionsAny'][0]
            self.assertEqual(counter['parameters'][-1]['integer'], branch['tick'])
            self.assertEqual(ownership['parameters'][-1]['text'], object_list)
            dispatch, = [a for a in scripts[name]['actions'] if a['name'] == 'TEAM_ATTACK_AREA']
            self.assertEqual([p['text'] for p in dispatch['parameters']], [team, 'player initial area'])
            eligible = {a['parameters'][1]['text'] for s in scripts.values() for a in s['actions']
                        if a['name'] == 'OBJECTLIST_ADDOBJECTTYPE' and a['parameters'][0]['text'] == object_list}
            self.assertEqual(bool(eligible & home_purchases), branch['qualifyingHomePurchase'])
        def triggers(p):
            return [b['qualifyingHomePurchase'] for b in matchup_tactics(p, native['mapSha256'])['homePressure']]
        self.assertEqual(triggers(plan), [False, False, True])
        changed = deepcopy(plan)
        hold = next(i for i,a in enumerate(changed['actions']) if a.get('stage') == 'hold')
        changed['actions'].insert(hold + 1, dict(kind='buy', template='Tank_ChinaBunker'))
        self.assertEqual(triggers(changed), [False, False, True])
        changed['actions'].insert(hold, dict(kind='buy', template='Tank_ChinaBunker'))
        self.assertEqual(triggers(changed), [False, True, True])
        self.assertEqual(case['tactics']['hold'], 'unverified')

    def test_boss_dispatch_uses_finished_paid_units_and_the_actual_inventory(self):
        from archipelago_matchup_register import explain
        from archipelago_audit_mission_frontier import audit
        history = GAME.parents[1]
        inputs = [history/'Profile/UserData/Archipelago/Seed-Slot-Data.json',
                  history/'Profile/UserData/Save/ArchipelagoState.json', history/'candidate/content.json',
                  BASE/'mission-world-readiness-20261116-a/proposals-e/content.provisional.json']
        if not all(path.is_file() for path in inputs):
            self.skipTest('Requires the matched post-Easy save and bound eight-map fixture')
        slot, save, played_content, world_content = map(read, inputs)
        owned = audit(played_content, save, slot)['inventory']
        self.assertEqual(world_content['sourceHash'], self.content['sourceHash'])
        self.assertEqual(len(save['receivedVictoryMedals']), 3)
        self.assertEqual(slot['startingMoneyPolicy']['initialCash'], 3000)
        for report, cash, copies, factory, first_tank, due, ready, bank in (
                (self.conventional, 3000, 0, 305, 437, 305, 0, 0),
                (self.two_collectors, 3000, 0, 305, 358, 305, 0, 300),
                (self.conventional, 5000, 0, 35, 122, 300, 2, 600),
                (self.two_collectors, 5000, 0, 125, 167, 300, 3, 500),
                (self.conventional, 5000, 1, 35, 47, 300, 3, 400)):
            case = next(c for c in report['cases'] if c['general'] == 'tank')
            pack = self.bundle(case, diagnostic=True)['missionRules']
            outcome = explain(pack, pack['plans'][0], world_content, replace(self.policy, initial_cash=cash),
                              {**owned, 'Progressive Starting Money':copies}, 'win')
            self.assertEqual(outcome['reason'], 'Missing building permission: Shared Base Defenses')
            budget = outcome['openingBudget']
            bought = {p['template']:p for p in budget['firstPurchases']}
            self.assertEqual(bought['Tank_ChinaWarFactory']['readyFrame'], factory * 30)
            self.assertEqual(bought['Tank_ChinaTankBattleMaster']['readyFrame'], first_tank * 30)
            self.assertNotIn('Tank_ChinaPropagandaCenter', bought)
            rangers, paladins, buggies, gattlings = budget['dispatches']
            self.assertIsNone(rangers['eligibleFrame'])
            self.assertIsNone(paladins['eligibleFrame'])
            self.assertEqual(buggies['eligibleFrame'], due * 30)
            self.assertEqual(gattlings['timerFrame'], 425 * 30)
            state = buggies['paidState']
            self.assertEqual(state['bank'], bank)
            self.assertEqual(state['bank'], cash + copies * 500 + state['income'] - state['spent'])
            self.assertEqual(state['assetsByRole']['home'].get('Tank_ChinaTankBattleMaster', 0), ready)
            self.assertEqual(state['assetsByRole']['home'].get('Tank_ChinaTankGattling', 0), 0)
        # An early failure has no later paid state to extrapolate.
        blocked = explain(pack, pack['plans'][0], world_content, self.policy, {}, 'win')
        self.assertIn('Shared War Factories and Arms Dealers', blocked['reason'])
        self.assertTrue(all('paidState' not in w for w in blocked['openingBudget']['dispatches']))

    def test_boss_costed_forces_keep_separate_matchup_judgments(self):
        case_for = lambda report, general: next(c for c in report['cases'] if c['mapKey']=='boss' and c['general']==general)
        for report in (self.conventional, self.two_collectors):
            case = case_for(report, 'tank')
            self.assertEqual(case['stages']['win']['status'], 'supported')  # paid on paper
            self.assertEqual(case['tactics']['win'], 'rejected')
            state = self.state(case)
            state.prog_items[1]['Progressive Starting Money'] = self.policy.copy_count('starting_money')
            route = Route(*GENERAL_ROUTES['tank'], native_science_has=lambda _:False)
            for stage in ('hold','win'):
                self.assertNotEqual(m.readiness(self.bundle(case),self.policy,'boss',stage,route,
                                                state_has(state),state.count,1)['status'], 'supported')
        nuclear = case_for(self.report, 'tank')['tactics']
        self.assertEqual(nuclear['win'], 'unverified')
        self.assertIn('210-unit blast radius', nuclear['winReason'])
        air = case_for(self.conventional, 'air_force')['tactics']
        self.assertIn('Tomahawk', air['winReason'])
        self.assertEqual(air['win'], 'unverified')
        ordinary = next(c for c in self.report['cases'] if c['general']=='tank' and c['mapKey']=='laser')
        self.assertEqual(ordinary['tactics'], dict(hold='unverified', win='unverified'))
        self.assertEqual(matchup_tactics(case_for(self.conventional, 'tank')['plan'], 'different-layout'),
                         dict(hold='unverified', win='unverified'))

    def test_boss_range_and_pursuit_assumptions_against_retail_definitions(self):
        from archipelago_generate_shared_units import inspect, blocks, clean, parse_big_index, ARCHIVE_HASHES
        from archipelago_audit_opening_money import field
        objects, *_ = inspect(GAME)
        definitions = {'weapon': {}, 'locomotor': {}}
        for filename in ARCHIVE_HASHES:
            path = GAME / filename
            with path.open('rb') as stream:
                for name, offset, size in parse_big_index(path):
                    key = name.replace('\\', '/').lower()
                    kind = {'data/ini/weapon.ini':'weapon', 'data/ini/locomotor.ini':'locomotor'}.get(key)
                    if kind:
                        stream.seek(offset)
                        definitions[kind].update(blocks(stream.read(size).decode('cp1252'), kind))
        for kind, table in definitions.items():
            loose = GAME/'Data/INI'/(kind + '.ini')
            if loose.is_file():
                table.update(blocks(loose.read_text('cp1252'), kind))
        for unit, weapon, reach, speed in (
            ('Boss_VehicleRocketBuggy', 'BuggyRocketWeapon', 300, 90),
            ('Tank_ChinaTankBattleMaster', 'BattleMasterTankGun', 150, 25),
            ('Tank_ChinaTankGattling', 'GattlingTankGun', 150, 40),
            ('Boss_PatriotBattery', 'PatriotMissileWeapon', 225, None),
            ('Tank_ChinaTankEmperor', 'OverlordTankGun', 175, None),
            ('AirF_AmericaVehicleTomahawk', 'TomahawkMissileWeapon', 350, None)):
            body = clean(objects[unit])
            self.assertRegex(body, rf'(?im)^Weapon\s*=\s*PRIMARY\s+{weapon}$')
            self.assertEqual(float(field(definitions['weapon'][weapon], 'AttackRange')), reach, unit)
            if speed is not None:
                profile = re.search(r'(?im)^Locomotor\s*=\s*SET_NORMAL\s+(\w+)', body)[1]
                self.assertEqual(float(field(definitions['locomotor'][profile], 'Speed')), speed, unit)

    def test_conventional_boss_uses_only_paid_distinct_forces_and_exact_native_goals(self):
        self.assertEqual(len(self.conventional['cases']),6)
        for case in self.conventional['cases']:
            self.assertFalse(case['plan']['admittedPlaytest'])
            if case['general']!='nuke':self.assertFalse(case['alternatives'])
            self.assertEqual(len(case['plan']['objectiveBinding']['zeroObjectCounts']),5)
            buys=[a['template'] for a in case['plan']['actions'] if a['kind']=='buy']
            self.assertFalse(any('ParticleCannon' in n or 'NuclearMissileLauncher' in n for n in buys))
            self.assertNotIn('Progressive Starting Money',case['declaredInventory'])
            for stage in ('hold','win'):
                expected='rejected' if case['general']=='nuke' and stage=='win' else 'supported'
                self.assertEqual(case['stages'][stage]['status'],expected,(case['general'],stage,case['stages'][stage].get('reason')))
                self.assertNotEqual(case['missingFactoryControls'][stage]['status'],'supported')
                state=self.state(case)
                result=m.readiness(self.bundle(case,diagnostic=True),self.policy,'boss',stage,Route(*GENERAL_ROUTES[case['general']]),state_has(state),state.count,1)
                self.assertEqual(result['status'],expected)
            effective_win=case['stages']['win']
            if case['general']=='nuke':
                alternative,=case['alternatives']
                self.assertEqual(alternative['startingMoneyCopies'],1)
                self.assertFalse(alternative['plan']['admittedPlaytest'])
                state=self.state(alternative)
                effective_win=m.readiness(self.bundle(alternative,diagnostic=True),self.policy,'boss','win',Route(*GENERAL_ROUTES['nuke']),state_has(state),state.count,1)
                self.assertEqual(effective_win['status'],'supported')
                state.prog_items[1]['Shared War Factories and Arms Dealers']=0
                self.assertNotEqual(m.readiness(self.bundle(alternative,diagnostic=True),self.policy,'boss','win',Route(*GENERAL_ROUTES['nuke']),state_has(state),state.count,1)['status'],'supported')
            sustain=effective_win['sustainChecks'][-1]
            self.assertGreaterEqual(sustain['bank'],sustain['replacementCost'])
            self.assertGreaterEqual(sustain['remainingProtectedSupply'],sustain['replacementCost'])
            if case['general']=='infantry':
                self.assertNotIn('Infa_ChinaInfantryTankHunter',buys)
                self.assertIn('Shared Rocket Infantry',case['declaredInventory'])
                self.assertFalse(any('freeChildren' in fact and 'Infa_ChinaInfantryTankHunter' in fact['freeChildren'] for fact in case['mechanics']['templates'].values()))
            if case['general']=='nuke':
                self.assertEqual(buys.count('Nuke_ChinaVehicleInfernoCannon'),4)
                self.assertEqual(buys.count('Nuke_ChinaTankOverlord'),0)

    def test_nuke_boss_plain_cash_has_slack_but_native_payment_granularity_misses_reserves(self):
        case=next(c for c in self.conventional['cases'] if c['general']=='nuke')
        paid=sum(case['mechanics']['templates'][a['template']]['cost'] for a in case['plan']['actions'] if a['kind']=='buy')
        self.assertEqual(paid,22300)
        self.assertEqual(case['stages']['win']['reason'],'Finite supply cannot replenish the replacement reserve')
        self.assertEqual(5000+19050-paid-2*800,150)
        source,=case['mechanics']['incomeSources'].values()
        self.assertEqual(source['amount'],300)
        possible_receipts=[min(300*n,19050) for n in range(65)]
        self.assertFalse(any(5000+received-paid>=800 and 19050-received>=800 for received in possible_receipts))

    def test_extra_collector_is_paid_and_shares_the_same_finite_dock(self):
        from _foundry_offline.economy_openings import BY_GENERAL
        self.assertEqual(len(self.two_collectors['cases']),6)
        for case in self.two_collectors['cases']:
            start=BY_GENERAL[case['general']]
            previous=next(r for r in self.conventional['cases'] if r['general']==case['general'])
            sources=list(case['mechanics']['incomeSources'].values())
            self.assertEqual(len(sources),2)
            self.assertEqual(sum(s['stock'] for s in sources),19050)
            self.assertEqual(len({s['stockId'] for s in sources}),1)
            self.assertEqual(sum(a.get('template')==start.free_collector and a['kind']=='buy' for a in case['plan']['actions']),1)
            self.assertEqual(case['fundingSummary']['plannedNativePurchaseCost']-previous['fundingSummary']['plannedNativePurchaseCost'],case['mechanics']['templates'][start.free_collector]['cost'])
            self.assertEqual(case['plan']['sustain']['defense'],previous['plan']['sustain']['defense'])
            self.assertEqual(case['plan']['sustain']['replacementForce'],previous['plan']['sustain']['replacementForce'])
            self.assertFalse(case['plan']['admittedPlaytest'])
            supported=case if case['stages']['win']['status']=='supported' else case['alternatives'][0]
            if supported is not case:
                self.assertFalse(supported['plan']['admittedPlaytest'])
                self.assertGreater(supported['declaredInventory']['Progressive Starting Money'],0)
                self.assertNotIn('Vehicle Discount',supported['declaredInventory'])
            state=self.state(supported)
            result=m.readiness(self.bundle(supported,diagnostic=True),self.policy,'boss','win',Route(*GENERAL_ROUTES[case['general']]),state_has(state),state.count,1)
            self.assertEqual(result['status'],'supported',case['general'])
            self.assertLess(result['stages']['hold']['frame'],900*30)
            if case['general'] in ('air_force','laser','superweapon'):
                self.assertLess(result['stages']['win']['frame'],900*30)
            else:
                self.assertGreater(result['stages']['win']['frame'],900*30)
            state.prog_items[1]['Shared War Factories and Arms Dealers']=0
            for stage in ('hold','win'):
                blocked=m.readiness(self.bundle(supported,diagnostic=True),self.policy,'boss',stage,Route(*GENERAL_ROUTES[case['general']]),state_has(state),state.count,1)
                self.assertNotEqual(blocked['status'],'supported')

    def test_scout_receipt_variant_preserves_original_and_needs_separate_paid_carriers(self):
        from _foundry_offline.items import ITEM_NAME_TO_ID
        self.assertEqual(ITEM_NAME_TO_ID['Scout Drones'],270100326)
        self.assertEqual(len(self.scouts['cases']),3)
        for case in self.scouts['cases']:
            previous=next(c for c in self.report['cases'] if c['general']==case['general'] and c['mapKey']=='stealth')
            self.assertNotIn('Scout Drones',previous['declaredInventory'])
            self.assertNotIn('detectorEntitlement',previous['plan'])
            self.assertFalse(case['plan']['admittedPlaytest'])
            entitlement=case['plan']['detectorEntitlement']
            self.assertTrue(entitlement['entitlementOnly'])
            self.assertFalse(entitlement['appliedWitness'])
            self.assertFalse(entitlement['detectedInPlay'])
            self.assertEqual(entitlement['nativeDetectionRange'],150)
            self.assertEqual(case['fundingSummary']['plannedNativePurchaseCost'],previous['fundingSummary']['plannedNativePurchaseCost'])
            state=self.state(case)
            self.assertEqual(state.count('Scout Drones',1),1)
            route=Route(*GENERAL_ROUTES[case['general']],native_science_has=lambda _:False)
            for stage in ('hold','win'):
                result=m.readiness(self.bundle(case,diagnostic=True),self.policy,'stealth',stage,route,state_has(state),state.count,1)
                self.assertEqual(result['status'],'supported')
                state.prog_items[1]['Scout Drones']=0
                blocked=m.readiness(self.bundle(case,diagnostic=True),self.policy,'stealth',stage,route,state_has(state),state.count,1)
                self.assertNotEqual(blocked['status'],'supported')
                state.prog_items[1]['Scout Drones']=1
            for role,stage in (('homeCarrier','hold'),('sortieCarrier','win')):
                missing=deepcopy(case)
                label=entitlement[role]['template']
                indices=[i for i,a in enumerate(missing['plan']['actions']) if a['kind']=='buy' and a['template']==label]
                index=indices[0] if role=='homeCarrier' else indices[-1]
                action=missing['plan']['actions'][index]
                # Keep dependency identity while omitting one genuine paid
                # carrier. The held carrier cannot also satisfy the sortie.
                missing['plan']['actions'][index]=dict(id=action['id'],kind='wait',after=action['after'])
                blocked=m.readiness(self.bundle(missing,diagnostic=True),self.policy,'stealth',stage,route,state_has(state),state.count,1)
                self.assertNotEqual(blocked['status'],'supported',(case['general'],role))

    def test_gla_finite_dock_hold_precedes_palace_markets_and_paid_loss_replacement(self):
        self.assertEqual(len(self.gla_dock['cases']),22)
        wins=0
        for case in self.gla_dock['cases']:
            previous=next(r for r in self.report['cases'] if r['general']==case['general'] and r['mapKey']==case['mapKey'])
            self.assertFalse(case['plan']['admittedPlaytest'])
            actions=case['plan']['actions'];hold=next(i for i,a in enumerate(actions) if a.get('stage')=='hold')
            economy=[i for i,a in enumerate(actions) if a['kind']=='buy' and any(n in a['template'] for n in ('Palace','BlackMarket'))]
            self.assertEqual(len(economy),3)
            self.assertTrue(all(i>hold+2 for i in economy))
            self.assertEqual([a['kind'] for a in actions[hold:hold+3]],['checkpoint','pressure','buy'])
            self.assertTrue(all('-secondary-' not in key for key in case['plan']['sustain']['incomeSources']))
            self.assertEqual(Counter(a['template'] for a in actions if a['kind']=='buy'),Counter(a['template'] for a in previous['plan']['actions'] if a['kind']=='buy'))
            state=self.state(case)
            route=Route(*GENERAL_ROUTES[case['general']],native_science_has=lambda _:False)
            for item in ('Income Buildings','Shared Strategy Buildings'):
                state.prog_items[1][item]=0
                self.assertEqual(m.readiness(self.bundle(case,diagnostic=True),self.policy,case['mapKey'],'hold',route,state_has(state),state.count,1)['status'],'supported')
                self.assertNotEqual(m.readiness(self.bundle(case,diagnostic=True),self.policy,case['mapKey'],'win',route,state_has(state),state.count,1)['status'],'supported')
                state.prog_items[1][item]=1
            for stage in ('hold','win'):
                expected='rejected' if stage=='win' and case['mapKey']=='boss' else 'supported'
                outcome=m.readiness(self.bundle(case,diagnostic=True),self.policy,case['mapKey'],stage,route,state_has(state),state.count,1)
                self.assertEqual(outcome['status'],expected,(case['general'],case['mapKey'],stage,outcome.get('reason')))
            wins+=case['stages']['win']['status']=='supported'
            self.assertLess(case['stages']['hold']['stages']['hold']['frame'],previous['stages']['hold']['stages']['hold']['frame'])
            paid_replacement=actions[hold+2]['id']
            self.assertIn(paid_replacement,{row['action'] for row in case['stages']['win']['trace']})
        self.assertEqual(wins,19)

    def test_market_transition_preserves_the_dock_hold_and_buys_each_market(self):
        for count in (1,2):
            cases=prepare_cases(self.content,self.ledger,*self.inputs,boss_markets=count,economy_policy=self.policy)['cases']
            self.assertEqual({c['general'] for c in cases},{'toxin','demolition','stealth'})
            for case in cases:
                with self.subTest(general=case['general'],markets=count):
                    original=next(r for r in self.gla_dock['cases'] if r['general']==case['general'] and r['mapKey']=='boss')
                    self.assertEqual(case['declaredInventory'],original['declaredInventory'])
                    self.assertFalse(case['plan']['admittedPlaytest'])
                    self.assertEqual(case['stages']['hold']['stages'],original['stages']['hold']['stages'])
                    self.assertEqual(case['plan']['sustain'],original['plan']['sustain'])
                    self.assertIn('Protected supply is exhausted',original['stages']['win']['reason'])
                    buys=[a for a in case['plan']['actions'] if a['kind']=='buy' and 'BlackMarket' in a['template']]
                    self.assertEqual(len(buys),count)
                    state=self.state(case)
                    route=Route(*GENERAL_ROUTES[case['general']],native_science_has=lambda _:False)
                    bundle=self.bundle(case,diagnostic=True)
                    win=m.readiness(bundle,self.policy,'boss','win',route,state_has(state),state.count,1)
                    self.assertEqual(win['status'],'supported')
                    old,new=next((a,b) for a,b in zip(win['sustainChecks'],win['sustainChecks'][1:])
                                 if 'incomeTransition' in b)
                    self.assertEqual((old['frame'],old['bank'],old['replacementCost']),
                                     (new['frame'],new['bank'],new['replacementCost']))
                    self.assertGreaterEqual(old['remainingProtectedSupply'],old['replacementCost'])
                    self.assertGreaterEqual(new['bank'],new['replacementCost'])
                    switched=new['incomeTransition']['to']
                    self.assertEqual(len(switched),1)
                    payments=case['fundingSummary']['stageDeliveries']['win']
                    self.assertTrue(all(row['firstFrame']<=new['frame'] for row in payments if row['source'] in switched))
                    sources=case['mechanics']['incomeSources']
                    markets=[row for row in payments if sources[row['source']].get('kind')=='native_auto_deposit']
                    self.assertEqual(len(markets),count)
                    self.assertTrue(all(row['credits']>0 for row in markets))
                    if count==2:
                        second,=set(row['source'] for row in markets)-set(switched)
                        self.assertGreater(next(row['firstFrame'] for row in markets if row['source']==second),new['frame'])
                    self.assertEqual(sum(row['credits'] for row in payments if row not in markets),19050)
                    final=win['stages']['win']
                    self.assertEqual(final['bank'],5000+final['income']-final['spent'])
                    for item in ('Income Buildings','Shared Strategy Buildings'):
                        state.prog_items[1][item]=0
                        for stage,expected in (('hold','supported'),('win','rejected')):
                            self.assertEqual(m.readiness(bundle,self.policy,'boss',stage,route,state_has(state),
                                                         state.count,1)['status'],expected)
                        state.prog_items[1][item]=1

    def test_market_transition_needs_overlap_and_an_actual_payout_from_each_market(self):
        case=prepare_cases(self.content,self.ledger,*self.inputs,boss_markets=2,economy_policy=self.policy)['cases'][0]
        route=Route(*GENERAL_ROUTES[case['general']],native_science_has=lambda _:False)
        state=self.state(case)
        for control,reason in [('before Hold','must follow Hold'),('before first payment','has not delivered'),
                               ('after dock exhaustion','Protected supply is exhausted'),('missing market','force')]:
            with self.subTest(control=control):
                changed=deepcopy(case)
                actions=changed['plan']['actions']
                switch=next(a for a in actions if a['kind']=='switch_income')
                if control=='before first payment':
                    # Accumulate the reserve first, then activate the market.
                    # A scheduled deposit alone cannot support a switch.
                    source=switch['sources'][-1]
                    activation=next(a for a in actions if a.get('source')==source)
                    actions.remove(activation)
                    i=actions.index(switch)
                    actions[i:i]=[dict(kind='wait',id='delayed-market-stream',durationFrames=30*30),activation]
                elif control=='missing market':
                    buys=[a for a in actions if a['kind']=='buy' and 'BlackMarket' in a['template']]
                    actions.remove(buys[-1])
                else:
                    actions.remove(switch)
                    target=next(a for a in actions if (a.get('stage')=='hold' if control=='before Hold' else a['kind']=='objective'))
                    actions.insert(actions.index(target),switch)
                for i,a in enumerate(actions):
                    a['after']=[actions[i-1]['id']] if i else []
                result=m.readiness(self.bundle(changed,diagnostic=True),self.policy,'boss','win',route,
                                   state_has(state),state.count,1)
                self.assertEqual(result['status'],'rejected')
                candidate,=result['candidates']
                self.assertIn(reason,candidate['reason'])

    def test_boss_dock_loss_recovers_with_the_surviving_builder_and_paid_workers(self):
        for count in (1,2):
            cases=prepare_cases(self.content,self.ledger,*self.inputs,boss_markets=count,economy_policy=self.policy)['cases']
            for case in cases:
                plan=case['plan']
                crews=plan['sustain']['incomeSources']
                sources=case['mechanics']['incomeSources']
                worker,=sources[crews[0]]['collectors']
                losses=[dict(kind='pressure',id='loss-'+k,defense=plan['sustain']['defense'],
                             losses={worker:1},lossRole='income:'+k) for k in crews]
                self.assertEqual(len(losses),4)
                recovery=[dict(kind='assign',id='builder-gathers',template=worker,count=1,to='income:'+crews[0])]
                for i,key in enumerate(crews[1:]):
                    recovery.extend([dict(kind='buy',id=f'buy-collector-{i}',template=worker),
                                     dict(kind='assign',id=f'back-to-dock-{i}',template=worker,count=1,to='income:'+key)])
                recovery.append(dict(kind='buy',id='buy-builder',template=worker))
                baseline=case['stages']['win']['stages']['win']
                for control in ('before Palace','replace workers','after market payment'):
                    with self.subTest(general=case['general'],markets=count,control=control):
                        changed=deepcopy(case)
                        actions=changed['plan']['actions']
                        if control=='after market payment':
                            idx=1+next(i for i,a in enumerate(actions) if a['kind']=='switch_income')
                        else:
                            idx=next(i for i,a in enumerate(actions) if a['kind']=='buy' and 'Palace' in a['template'])
                        inserts=losses+recovery if control=='replace workers' else losses
                        actions[idx:idx]=deepcopy(inserts)
                        for i,a in enumerate(actions):
                            a['after']=[actions[i-1]['id']] if i else []
                        state=self.state(changed)
                        route=Route(*GENERAL_ROUTES[case['general']],native_science_has=lambda _:False)
                        win=m.readiness(self.bundle(changed,diagnostic=True),self.policy,'boss','win',route,
                                        state_has(state),state.count,1)
                        if control=='before Palace':
                            self.assertEqual(win['status'],'rejected')
                            self.assertIn('Cash shortfall: need 2500',win['candidates'][0]['reason'])
                            continue
                        self.assertEqual(win['status'],'supported')
                        final=win['stages']['win']
                        self.assertGreater(final['frame'],baseline['frame'])
                        self.assertEqual(final['spent']-baseline['spent'],800 if control=='replace workers' else 0)

    def test_tank_conventional_ordinary_matches_minimal_native_inventories(self):
        self.assertEqual(len(self.tank_ordinary['cases']),6)
        for case in self.tank_ordinary['cases']:
            expected={'Shared Base Defenses','Shared Machine Gun Vehicles','Shared Tanks','Shared War Factories and Arms Dealers'}
            if case['mapKey']=='stealth':expected.add('Shared Infantry Vehicles')
            self.assertEqual(set(case['declaredInventory']),expected)
            self.assertFalse(case['plan']['admittedPlaytest'])
            self.assertFalse(any('NuclearMissileLauncher' in a.get('template','') for a in case['plan']['actions']))
            state=self.state(case);route=Route(*GENERAL_ROUTES['tank'],native_science_has=lambda _:False)
            for stage in ('hold','win'):
                self.assertEqual(m.readiness(self.bundle(case,diagnostic=True),self.policy,case['mapKey'],stage,route,state_has(state),state.count,1)['status'],'supported')
            for item in expected:
                state.prog_items[1][item]=0
                self.assertNotEqual(m.readiness(self.bundle(case,diagnostic=True),self.policy,case['mapKey'],'win',route,state_has(state),state.count,1)['status'],'supported',(case['mapKey'],item))
                state.prog_items[1][item]=1
            no_hold=deepcopy(case)
            checkpoint=next(a for a in no_hold['plan']['actions'] if a.get('stage')=='hold')
            checkpoint['kind']='wait';checkpoint.pop('stage');checkpoint.pop('defense')
            blocked=m.readiness(self.bundle(no_hold,diagnostic=True),self.policy,case['mapKey'],'win',route,state_has(state),state.count,1)
            self.assertNotEqual(blocked['status'],'supported')

    def test_every_objective_is_bound_to_exact_native_owner_and_terminal_path(self):
        for case in self.report['cases']:
            binding=case['plan']['objectiveBinding']
            self.assertEqual(len(binding['scriptHash']),64)
            self.assertTrue(binding['owners'])
            self.assertGreaterEqual(len(binding['scripts']),2)
            self.assertEqual(len(case['plan']['objectives']),len(binding.get('zeroObjectCounts',binding['owners'])))
            if case['mapKey']=='stealth':self.assertEqual(set(binding['owners']),{'AIOpponent','AIOpponent2'})
            if case['mapKey']=='boss':self.assertEqual(len(binding['zeroObjectCounts']),5)
            if case['mapKey']=='toxin' and case['general'] in ('stealth','demolition'):
                self.assertEqual(binding['scripts'][-1],'END_Final_USA')

    def test_variant_exceptions_power_and_finite_income_are_preserved(self):
        for case in self.report['cases']:
            buys=[a['template'] for a in case['plan']['actions'] if a['kind']=='buy']
            if case['general']=='stealth':self.assertFalse(any('Scorpion' in n or 'Marauder' in n for n in buys))
            if case['general']=='infantry':self.assertFalse(any('BattleMaster' in n or 'Overlord' in n for n in buys))
            if case['general']=='laser':
                self.assertNotIn('Lazr_AmericaVehicleTomahawk',buys)
                self.assertEqual('Lazr_AmericaParticleCannonUplink' in buys,case['mapKey'] in ('superweapon','boss'))
            if case['general']=='tank':self.assertIn('Tank_ChinaTankEmperor',buys)
            if case['general'] in ('tank','nuke','infantry'):
                self.assertFalse(any(s.get('kind')=='native_auto_deposit' for s in case['mechanics']['incomeSources'].values()))
            if case['mapKey']=='boss':
                self.assertEqual(next(iter(case['mechanics']['supplyStocks'].values()))['amount'],19050)

    def test_deterministic_and_source_mismatch_rejected(self):
        self.assertEqual(prepare_cases(self.content,self.ledger,*self.inputs,economy_policy=self.policy),self.report)
        broken=deepcopy(self.ledger);broken['sourceHash']='0'*64
        with self.assertRaisesRegex(ValueError,'Mismatched authored source'):
            prepare_cases(self.content,broken,*self.inputs)

    def test_register_refuses_differently_priced_seed_policy(self):
        from archipelago_matchup_register import register
        changed=replace(self.policy,supply_economy_version=2,starting_money_cap=STANDARD_STARTING_MONEY_CAP)
        funding={'admittedRulesHash':self.content['missionRules']['rulesHash']}
        content={**self.content,'missionRules':{**self.content['missionRules'],'reviewedInitialCash':5000}}
        with self.assertRaisesRegex(ValueError,'differs from prepriced cases'):
            register(content,self.report,funding,economy_policy=changed)


if __name__=='__main__':unittest.main()
