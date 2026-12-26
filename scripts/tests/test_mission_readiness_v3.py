"""Sustain accounting and real inventory boundaries, not combat qualification."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from copy import deepcopy
from dataclasses import replace
import unittest
from unittest.mock import patch

from test_foundry_content import c, fixtures, Route
from test_mission_readiness import seal
from test_mission_readiness_v2 import fixture as previous_fixture
from _foundry_offline import mission_readiness as m, authoring_playtest as playtest
from _foundry_offline.permanent_rewards import RewardPolicy, REWARD_ITEMS


def fixture():
    pack, plan = previous_fixture()
    pack['schemaVersion'] = 3
    pack['mechanics']['supplyStocks'] = {
        'one-depot': dict(amount=6000, mapKey='air_force', sourceRef='synthetic finite stock')}
    pack['mechanics']['incomeSources']['near']['stockId'] = 'one-depot'
    plan['sustain'] = dict(incomeSources=['near'], producers={'factory': 1},
        defense={'tank': 1}, replacementForce={'tank': 1}, recoveryFrames=100)
    return seal(pack), plan


def run(pack, plan, *, owned=None, field=None, science=None, stage='win'):
    return m.evaluate_plan(pack, plan, replace(RewardPolicy(), initial_cash=3000),
        lambda n: (owned or {}).get(n, 0), field or (lambda _: True),
        science or (lambda _: False), stage=stage)


class MissionReadinessV3Tests(unittest.TestCase):
    def test_sustain_reports_actual_reserve_producer_and_remaining_finite_income(self):
        pack, plan = fixture()
        m.validate_rules(pack, 'synthetic')
        result = run(pack, plan)
        self.assertEqual(result['status'], 'supported', result)
        self.assertEqual(len(result['sustainChecks']), 3)
        for row in result['sustainChecks']:
            self.assertEqual(row['replacementCost'], 700)
            self.assertLessEqual(row['replacementCost'], row['bank'])
            self.assertGreaterEqual(row['remainingProtectedSupply'], row['replacementCost'])
            self.assertEqual(row['recoveryFrames'], 40)
        self.assertFalse(result['gameplayQualified'])

    def test_legacy_formats_and_reports_do_not_acquire_new_sustain_requirements(self):
        for version in (1, 2):
            pack, plan = previous_fixture()
            pack['schemaVersion'] = version
            seal(pack)
            m.validate_rules(pack, 'synthetic')
            result = run(pack, plan)
            self.assertEqual(result['status'], 'supported')
            self.assertNotIn('sustainChecks', result)

    def test_missing_or_malformed_sustain_fails_closed(self):
        for field in ('incomeSources', 'producers', 'defense', 'replacementForce', 'recoveryFrames'):
            pack, plan = fixture()
            del plan['sustain'][field]
            with self.subTest(field=field), self.assertRaises(ValueError):
                m.validate_rules(seal(pack), 'synthetic')
        for field in ('incomeSources', 'producers', 'defense', 'replacementForce'):
            pack, plan = fixture()
            plan['sustain'][field] = [] if field == 'incomeSources' else {}
            with self.subTest(empty=field), self.assertRaises(ValueError):
                m.validate_rules(seal(pack), 'synthetic')

    def test_shared_stock_is_not_duplicated_across_collectors_or_missions(self):
        pack, plan = fixture()
        sources = pack['mechanics']['incomeSources']
        sources['second'] = deepcopy(sources['near'])
        plan['actions'].insert(2, dict(id='extra', kind='income', source='second'))
        with self.assertRaisesRegex(ValueError, 'duplicates a finite'):
            m.validate_rules(seal(pack), 'synthetic')
        sources['second']['stock'] = 1000
        sources['near']['stock'] = 5000
        m.validate_rules(seal(pack), 'synthetic')
        pack['mechanics']['supplyStocks']['one-depot']['mapKey'] = 'tank'
        with self.assertRaisesRegex(ValueError, 'another mission'):
            m.validate_rules(seal(pack), 'synthetic')

    def test_alternative_plans_can_use_the_same_depot_without_adding_their_quotas(self):
        pack, plan = fixture()
        other = deepcopy(plan)
        other['id'] = 'alternative-not-simultaneous'
        pack['plans'].append(other)
        m.validate_rules(seal(pack), 'synthetic')

    def test_malformed_stocks_and_resolution_lists_are_rejected_cleanly(self):
        for invalid in (None, [], {}, {'bad': []}, {'bad': dict(amount=True, mapKey='air_force', sourceRef='synthetic')}):
            pack, _ = fixture()
            pack['mechanics']['supplyStocks'] = invalid
            with self.subTest(stock=invalid), self.assertRaises(ValueError):
                m.validate_rules(seal(pack), 'synthetic')
        for field in ('incomeSources', 'releaseAfterObjectives'):
            pack, plan = fixture()
            plan['sustain'][field] = [{}]
            with self.subTest(field=field), self.assertRaises(ValueError):
                m.validate_rules(seal(pack), 'synthetic')

    def test_no_collection_or_insufficient_finite_stock_cannot_claim_hold(self):
        pack, plan = fixture()
        plan['actions'] = [a for a in plan['actions'] if a['kind'] != 'income']
        self.assertNotEqual(run(pack, plan)['status'], 'supported')
        pack, plan = fixture()
        pack['mechanics']['incomeSources']['near']['stock'] = 1700
        result = run(pack, plan)
        self.assertNotEqual(result['status'], 'supported')

    def test_home_force_cannot_also_be_the_objective_force(self):
        pack, plan = fixture()
        next(a for a in plan['actions'] if a['kind'] == 'assign')['count'] = 3
        objective = next(a for a in plan['actions'] if a['kind'] == 'objective')
        objective.update(force={'tank': 3}, homeDefense={}, homeThreatResolution='Not enough to waive sustain')
        self.assertIn('home force', run(pack, plan)['reason'])

    def test_home_defense_can_release_only_after_the_named_threat_objective(self):
        pack, plan = fixture()
        plan['sustain']['releaseAfterObjectives'] = ['base']
        plan['actions'].insert(-1, dict(id='release-home', kind='assign', template='tank',
                                       count=1, to='attack'))
        m.validate_rules(seal(pack), 'synthetic')
        result = run(pack, plan)
        self.assertEqual(result['status'], 'supported', result)
        self.assertEqual(result['sustainChecks'][-1]['releasedAfterObjectives'], ['base'])
        objective = next(a for a in plan['actions'] if a['kind'] == 'objective')
        plan['actions'].remove(plan['actions'][-2])
        plan['actions'].insert(plan['actions'].index(objective),
            dict(id='release-early', kind='assign', template='tank', count=1, to='attack'))
        objective.update(homeDefense={}, homeThreatResolution='Prose cannot complete the actual objective')
        self.assertNotEqual(run(pack, plan)['status'], 'supported')
        plan['sustain']['releaseAfterObjectives'] = ['unreviewed-threat']
        with self.assertRaises(ValueError):
            m.validate_rules(seal(pack), 'synthetic')

    def test_replacement_permissions_technology_promotion_and_work_are_enforced(self):
        mutations = (
            lambda f, p: f.update(items=['Missing technology item']),
            lambda f, p: f.update(sciences=['SCIENCE_Unowned']),
            lambda f, p: f.update(requires=['airfield']),
            lambda f, p: f.update(requiresAny=[['airfield', 'barracks']]),
            lambda f, p: p['sustain'].update(recoveryFrames=39),
        )
        for mutate in mutations:
            pack, plan = fixture()
            mutate(pack['mechanics']['templates']['tank'], plan)
            self.assertNotEqual(run(pack, plan)['status'], 'supported')
        pack, plan = fixture()
        self.assertNotEqual(run(pack, plan, field=lambda _: False)['status'], 'supported')

    def test_owned_bonuses_never_make_an_admitted_plan_unreachable(self):
        pack, plan = fixture()
        baseline = run(pack, plan)
        self.assertEqual(baseline['status'], 'supported')
        for name, _ in REWARD_ITEMS.values():
            with self.subTest(item=name):
                self.assertEqual(run(pack, plan, owned={name: 3})['status'], 'supported')

    def test_collector_recovery_needs_explicit_native_permission_or_a_real_unit_rule(self):
        pack, plan = fixture()
        pack['mechanics']['starts']['air_force'] = deepcopy(pack['mechanics']['starts']['tank'])
        plan['general'] = 'air_force'
        plan['sustain']['producers']['builder'] = 1
        label = 'AFG_AmericaVehicleChinook'
        pack['mechanics']['templates'][label] = deepcopy(pack['mechanics']['templates']['collector'])
        plan['sustain']['replacementForce'][label] = 1
        self.assertNotEqual(run(pack, plan)['status'], 'supported')
        fact = pack['mechanics']['templates'][label]
        fact['nativeEconomyPermission'] = dict(kind='supply_chinook_always_unlocked',
            sourceRef='synthetic native-permission fixture', sourceHash='0'*64)
        m.validate_rules(seal(pack), 'synthetic')
        result = run(pack, plan)
        self.assertEqual(result['status'], 'supported', result)
        self.assertEqual(result['sustainChecks'][0]['replacementCost'], 800)
        plan['general'] = 'tank'
        self.assertNotEqual(run(pack, plan)['status'], 'supported')
        fact['category'] = 'vehicle'
        with self.assertRaises(ValueError):
            m.validate_rules(seal(pack), 'synthetic')

    def test_waiting_for_a_reserve_uses_real_income_not_future_cash(self):
        pack, plan = fixture()
        plan['sustain']['replacementForce'] = {'tank': 4}
        plan['sustain']['recoveryFrames'] = 200
        pack['mechanics']['supplyStocks']['one-depot']['amount'] = 9000
        pack['mechanics']['incomeSources']['near']['stock'] = 9000
        result = run(pack, plan, stage='hold')
        self.assertEqual(result['status'], 'supported', result)
        self.assertGreater(result['sustainChecks'][0]['frame'], 380)
        self.assertGreaterEqual(result['sustainChecks'][0]['bank'], 2800)
        pack['mechanics']['incomeSources']['near']['stock'] = 3000
        self.assertNotEqual(run(pack, plan, stage='hold')['status'], 'supported')

    def test_actual_ap_inventory_and_wrong_general_are_checked(self):
        from test_foundry_ap_state import MultiWorld, CollectionState
        from types import SimpleNamespace
        bundle, _ = c.compile_content(*fixtures())
        pack, plan = fixture()
        pack['sourceHash'] = bundle['sourceHash']
        bundle['missionRules'] = seal(pack)
        multi = MultiWorld(1)
        multi.worlds[1] = SimpleNamespace()
        state = CollectionState(multi)
        policy = replace(RewardPolicy(), initial_cash=3000)
        def check(route=Route('China', 'Tank')):
            return m.readiness(bundle, policy, 'air_force', 'win', route,
                               state.has, state.count, 1)['status']
        self.assertEqual(check(), 'rejected')
        state.prog_items[1]['Shared_RocketInfantry'] = 1
        self.assertEqual(check(), 'supported')
        self.assertEqual(check(Route('GLA', 'Toxin')), 'unresolved')
        state.prog_items[1]['Lots of unrelated cash'] = 100000
        state.prog_items[1]['Shared_RocketInfantry'] = 0
        self.assertEqual(check(), 'rejected')

    def test_actual_playtest_consumer_forwards_reinforcement_and_scope_policies(self):
        bundle, _ = c.compile_content(*fixtures())
        bundle['missionRules'] = {'placeholder': True}
        policy = replace(RewardPolicy(), initial_cash=3000)
        reinforcement, scope = object(), object()
        route = Route('China', 'Tank')
        with patch.object(m, 'readiness', return_value={'status': 'supported'}) as evaluator:
            self.assertTrue(playtest.mission_access(bundle, policy, 'air_force', 'win', route,
                lambda *_: True, 1, count=lambda *_: 2,
                reinforcement_policy=reinforcement, scope_policy=scope))
            self.assertIs(evaluator.call_args.kwargs['reinforcement_policy'], reinforcement)
            self.assertIs(evaluator.call_args.kwargs['scope_policy'], scope)

    def test_per_general_research_counts_do_not_borrow_from_another_general(self):
        from roster_fixtures import bundle, scope_policy, with_camp_reviews
        from _foundry_offline.roster_scope import item_name, select_camps
        from _foundry_offline.item_groups import ITEM_BINDINGS
        scope = scope_policy('grouped_per_general', 'per_general')
        pack, plan = fixture()
        pack['mechanics']['templates']['tank']['items'] = ['Autoloader']
        content = select_camps(with_camp_reviews(bundle(), pack, counts=(6,)), scope)
        owned = {item_name('Shared_RocketInfantry', scope, 3): 1, 'Autoloader': 10}
        policy = replace(RewardPolicy(), initial_cash=3000)
        def has(key, _):
            return owned.get(ITEM_BINDINGS.get(key, (key,))[0], 0) > 0
        def check():
            return m.readiness(content, policy, 'air_force', 'win', Route('China', 'Tank'),
                has, lambda n, _: owned.get(n, 0), 1, scope_policy=scope)['status']
        self.assertEqual(check(), 'rejected')
        owned[item_name('Autoloader', scope, 3)] = 1
        self.assertEqual(check(), 'supported')


if __name__ == '__main__':
    unittest.main()
