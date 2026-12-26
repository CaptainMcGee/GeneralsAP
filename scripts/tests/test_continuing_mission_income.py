"""Native-source and AP accounting controls for provisional continuing income."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from collections import Counter
from copy import deepcopy
from types import SimpleNamespace
import unittest

from test_foundry_ap_state import CollectionState, MultiWorld, c
from test_mission_readiness import seal
from test_mission_readiness_v3 import fixture, run
from test_roster_resource_estimates import BASE, CONTENT, GAME, INPUTS, read
from archipelago_prepare_roster_estimates import CHINA, GLA, USA, native_ledger, prepare_cases
from _foundry_offline import mission_readiness as m
from _foundry_offline.foundry_source import GENERAL_ROUTES, Route
from _foundry_offline.item_groups import ITEM_BINDINGS
from _foundry_offline.native_mission_routes import native_general_can_enter
from _foundry_offline.permanent_rewards import RewardPolicy
from _foundry_offline.reward_access import state_has


class DropClockTests(unittest.TestCase):
    def test_rebuilt_power_cannot_pay_on_the_interrupted_clock(self):
        pack, plan = fixture()
        pack['schemaVersion'] = 4
        plan['assessments'] = {'opening': plan['assessments']['opening']}
        mechanics = pack['mechanics']
        templates = mechanics['templates']
        templates['grid'] = dict(cost=10, workFrames=3, category='building', producer='builder',
                                 power=2, requires=[], sourceRef='synthetic')
        templates['zone'] = dict(templates['grid'], power=-2, recurringIncome=dict(kind='native_supply_drop',
            amount=100, periodFrames=20, firstDelayFrames=25, sourceRef='synthetic'))
        starts = mechanics['starts']['tank']['assets']
        starts.update(grid=1, zone=1, infantry=1)
        mechanics['incomeSources']['drop'] = dict(kind='native_supply_drop', producer='zone', mapKey='air_force',
            amount=100, stock=1000, periodFrames=20, firstDelayFrames=25, horizonFrames=200,
            requires={'zone': 1}, collectors={'infantry': 1}, sourceRef='synthetic')
        plan['actions'] = [
            dict(id='drop', kind='income', source='drop'),
            dict(id='blackout', kind='pressure', atFrame=1, defense={'builder': 1}, losses={'grid': 1}),
            dict(id='restore', kind='buy', template='grid', after=['blackout']),
            dict(id='opening', kind='checkpoint', stage='opening', atFrame=25, defense={'builder': 1}),
        ]
        for frame, expected in ((25, 0), (45, 100)):
            plan['actions'][-1]['atFrame'] = frame
            m.validate_rules(seal(pack), 'synthetic')
            result = run(pack, plan, stage='opening')
            self.assertEqual(result['status'], 'supported', result)
            self.assertEqual(result['stages']['opening']['income'], expected)
        mechanics['incomeSources']['drop']['collectors'] = {'grid': 1}
        with self.assertRaisesRegex(ValueError, 'Unproved recurring native income'):
            m.validate_rules(seal(pack), 'synthetic')


@unittest.skipUnless(CONTENT.is_file() and (GAME / 'INIZH.big').is_file() and all(p.is_file() for p in INPUTS),
                     'Matched local retail and source fixtures required')
class ContinuingMissionIncomeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.content = read(CONTENT)
        cls.ledger = native_ledger(GAME, cls.content['authoredSource'])
        cls.inputs = tuple(read(p) for p in INPUTS)
        cls.report = prepare_cases(cls.content, cls.ledger, *cls.inputs, continuing_income=True)
        cls.policy = RewardPolicy.from_dict(cls.report['economyPolicy'])
        cls.by_pair = {(row['general'], row['mapKey']): row for row in cls.report['cases']}

    def replay(self, case, stage='win', removed_item=None):
        plan = deepcopy(case['plan'])
        plan['admittedPlaytest'] = True
        pack = dict(kind=m.KIND, nativeDifficulty='normal', schemaVersion=4,
                    sourceHash=self.content['sourceHash'], mechanics=case['mechanics'], plans=[plan])
        pack['mechanicsHash'] = m.digest(pack['mechanics'])
        pack['rulesHash'] = m.digest(pack)
        m.validate_rules(pack, self.content['sourceHash'])
        multi = MultiWorld(1)
        multi.worlds[1] = SimpleNamespace(game=c.GAME_NAME)
        state = CollectionState(multi)
        state.prog_items[1].update(case['declaredInventory'])
        if removed_item:
            state.prog_items[1][removed_item] = 0
        route = Route(*GENERAL_ROUTES[case['general']], native_science_has=lambda _: False)
        return m.readiness(dict(self.content, missionRules=pack), self.policy, case['mapKey'], stage, route,
                           state_has(state), state.count, 1)

    def test_paid_air_force_drop_zone_protects_income_after_finite_hold(self):
        case = self.by_pair['air_force', 'tank']
        native = self.ledger['templates']
        label = 'AirF_AmericaSupplyDropZone'
        zone = native[label]
        self.assertEqual(self.ledger['unresolved'], [])
        self.assertEqual((zone['cost'], zone['workFrames'], zone['power']), (2500, 1350, -4))
        self.assertEqual(zone['requires'], ['AirF_AmericaStrategyCenter'])
        self.assertEqual(zone['items'], ['Income Buildings'])
        self.assertEqual(ITEM_BINDINGS['Shared_AltMoneyBuildings'], ('Income Buildings', 270100019))
        source = case['continuingIncome']['protectedStream']
        self.assertEqual(case['mechanics']['incomeSources'][source]['collectors'], {'AirF_AmericaInfantryRanger': 1})
        self.assertEqual(zone['recurringIncome']['amount'], 6 * 250)
        self.assertEqual(zone['recurringIncome']['periodFrames'], 120 * 30)
        for stage in ('opening', 'hold'):
            self.assertTrue(all(row['source'] != source for row in case['fundingSummary']['stageDeliveries'][stage]))
        win = self.replay(case)
        self.assertEqual(win['status'], 'supported')
        self.assertFalse(win['gameplayQualified'])
        self.assertGreaterEqual(win['stages']['win']['bank'], 2500 + 300 + 500)
        self.assertEqual(win['stages']['win']['homeReplacementBudget'], 2500 + 300)
        trace = {row['action']: row for row in win['trace']}
        self.assertGreater(trace[source]['frame'], win['stages']['hold']['frame'])
        self.assertGreaterEqual(trace['protect-operating-secondary']['frame'] - trace[source]['frame'], 150 * 30)
        self.assertEqual(self.replay(case, 'hold', 'Income Buildings')['status'], 'supported')
        blocked = self.replay(case, removed_item='Income Buildings')
        self.assertIn('Income Buildings', blocked['candidates'][0]['reason'])
        missing_strategy = self.replay(case, removed_item='Shared Strategy Buildings')
        self.assertIn('Shared Strategy Buildings', missing_strategy['candidates'][0]['reason'])

    def test_power_or_pickup_loss_skips_the_drop_and_a_paid_new_crew_recovers(self):
        case = self.by_pair['air_force', 'tank']
        normal = self.replay(case)
        paid_trace = {row['action']: row for row in normal['trace']}
        source = case['continuingIncome']['protectedStream']
        crew = 'AirF_AmericaInfantryRanger'
        power_plant = 'AirF_AmericaPowerPlant'
        source_index = next(i for i, action in enumerate(case['plan']['actions']) if action.get('source') == source)
        power_count = sum(action.get('template') == power_plant for action in case['plan']['actions'][:source_index])
        self.assertGreater(power_count, 0)
        power_loss = dict(losses={power_plant: power_count}, defense={power_plant: power_count})
        pickup_loss = dict(lossRole='income:' + source, losses={crew: 1}, defense={crew: 4})
        for fields, cause in ((power_loss, 'working power'), (pickup_loss, 'has not delivered a payment')):
            changed = deepcopy(case)
            actions = changed['plan']['actions']
            withdrawal = dict(id='withdraw-income-capacity', kind='pressure', after=[source], **fields)
            actions.insert(source_index + 1, withdrawal)
            actions[source_index + 2]['after'] = [withdrawal['id']]
            blocked = self.replay(changed)['candidates'][0]
            self.assertIn(cause, blocked['reason'])
            before_transition = next(row for row in blocked['trace'] if row['action'] == 'wait-for-secondary-payment')
            self.assertEqual(paid_trace['wait-for-secondary-payment']['income'] - before_transition['income'], 1500)

        recovery = deepcopy(case)
        actions = recovery['plan']['actions']
        switch = next(i for i, action in enumerate(actions) if action['kind'] == 'switch_income')
        drop = recovery['mechanics']['incomeSources'][source]
        actions[switch + 1:switch + 1] = [
            dict(id='lose-pickup', kind='pressure', after=[actions[switch]['id']], **pickup_loss),
            dict(id='paid-new-pickup', kind='buy', template=crew, after=['lose-pickup']),
            dict(id='assign-paid-pickup', kind='assign', template=crew, count=1, to='income:' + source,
                 after=['paid-new-pickup']),
            dict(id='wait-for-restored-pickup', kind='wait', after=['assign-paid-pickup'],
                 durationFrames=drop['firstDelayFrames'] + drop['periodFrames']),
        ]
        actions[switch + 5]['after'] = ['wait-for-restored-pickup']
        restored = self.replay(recovery)
        self.assertEqual(restored['status'], 'supported', restored)
        trace = {row['action']: row for row in restored['trace']}
        self.assertEqual(trace['paid-new-pickup']['spent'] - trace['lose-pickup']['spent'], 225)
        self.assertGreaterEqual(trace['wait-for-restored-pickup']['income'] - trace['assign-paid-pickup']['income'], 1500)

    def test_matrix_uses_only_legal_same_general_paid_income_and_proves_material_receipts(self):
        cases = self.report['cases']
        opponents = {row['mapKey'] for row in cases}
        self.assertEqual(set(self.by_pair), {(general, opponent) for general in (*USA, *CHINA, *GLA)
                                            for opponent in opponents if native_general_can_enter(opponent, general)})
        self.assertEqual(len(cases), 65)
        approved = Counter()
        for case in cases:
            general, opponent = case['general'], case['mapKey']
            with self.subTest(general=general, opponent=opponent):
                route = case['continuingIncome']
                fact = case['mechanics']['templates'][route['producer']]
                kind = fact['recurringIncome']['kind']
                approved[kind] += case['stages']['win']['status'] == 'supported'
                self.assertTrue(all(row['status'] == 'supported' for row in case['stages'].values()))
                self.assertFalse(case['admittedForAP'] or case['plan']['admittedPlaytest'] or case['gameplayQualified'])
                self.assertEqual(case['plan']['startingReinforcements'], {})
                self.assertNotIn('Progressive Starting Money', case['declaredInventory'])
                self.assertEqual(route['missingMaterialPermission']['hold']['status'], 'supported')
                self.assertEqual(route['missingMaterialPermission']['win']['status'], 'rejected')
                self.assertEqual(route['missedFirstPayment']['status'], 'rejected')
                self.assertEqual(route['missedFirstPayment']['action'], 'protect-operating-secondary')
                self.assertRegex(route['missedFirstPayment']['reason'], r'has not delivered a payment|Cash shortfall')
                declared = deepcopy(case['plan'])
                declared['admittedPlaytest'] = True
                pack = dict(mechanics=case['mechanics'], plans=[declared], schemaVersion=4)
                material = route['materialPermission']
                pool = set(case['declaredInventory'])
                self.assertIn(material, m.mission_pool_items(pack, tuple(range(9)), pool))
                with self.assertRaisesRegex(ValueError, rf'{opponent} win .*needs {material}'):
                    m.mission_pool_items(pack, tuple(range(9)), pool - {material})
                self.assertTrue(all(case['mechanics']['incomeSources'][key].get('kind', 'supply') == 'supply'
                                    for key in declared['sustain']['incomeSources']))
                self.assertTrue(any(row['source'] == route['protectedStream'] and row['numberOfPayments'] > 1
                                    for row in case['fundingSummary']['stageDeliveries']['win']))
                if general in CHINA:
                    self.assertEqual(kind, 'native_hacker')
                    self.assertEqual((fact['cost'], fact['workFrames']), (780 if general == 'tank' else 625, 600))
                    self.assertEqual(fact['recurringIncome']['amount'], 5)
                    self.assertEqual(fact['recurringIncome']['periodFrames'], 61)
                    self.assertTrue(fact['unitId'].startswith('unit_'))
                    self.assertTrue(any(label.endswith('ChinaPropagandaCenter') for label in fact['requires']))
                    self.assertEqual(ITEM_BINDINGS['Shared_MiscInfantry'], ('Shared Miscellaneous Infantry', 270100013))
                if general in GLA:
                    self.assertEqual(kind, 'native_auto_deposit')
                    self.assertEqual(fact['recurringIncome']['periodFrames'], 60)
                    self.assertEqual(fact['recurringIncome']['amount'], 20)
        self.assertEqual(approved, {'native_supply_drop': 21, 'native_hacker': 22, 'native_auto_deposit': 22})

    def test_played_archive_did_not_earn_either_continuing_income_permission(self):
        receipt = BASE / 'earned-progression-20261130-5b994ec7/entry-controls.json'
        if not receipt.is_file():
            self.skipTest('Historical entry controls are absent')
        earned = read(receipt)['historicalEarnedItems']
        self.assertEqual(len(earned), 8)
        self.assertTrue({'Income Buildings', 'Shared Miscellaneous Infantry'}.isdisjoint(earned))


if __name__ == '__main__':
    unittest.main()
