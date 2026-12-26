"""Stage semantics and counted money; no engine, server or source-data writes."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from dataclasses import replace
import unittest

from test_foundry_content import fixtures, Route
from _foundry_offline import authoring_playtest as play
from _foundry_offline.mission_stages import stage_access
from _foundry_offline.permanent_rewards import RewardPolicy


class MissionStageConsistency(unittest.TestCase):
    def test_win_cannot_bypass_hold_in_either_composition(self):
        for hold in (False, True):
            for win in (False, True):
                met = lambda stage: {'hold': hold, 'win': win}.get(stage, False)
                self.assertEqual(stage_access('hold', met), hold)
                self.assertEqual(stage_access('win', met), hold and win)
        self.assertFalse(stage_access('victory', lambda _: True))

    def test_playtest_checks_hold_and_win_on_same_route(self):
        source = fixtures()[0]
        source.update(schemaVersion=3, missionAlternatives=[])
        for stage in ('hold', 'win'):
            source['missionAlternatives'].append({'id': stage, 'mapKey': 'air_force',
                'playerGeneral': 'Tank', 'stage': stage, 'unitIds': ['attacker'],
                'requirements': {'item': stage}, 'reviewState': 'reviewed'})
        bundle = {'authoredSource': source}
        p = replace(RewardPolicy(), initial_cash=3000)
        owned = {'Shared_RocketInfantry', 'win'}
        has = lambda n, _: n in owned
        self.assertFalse(play.mission_access(bundle,p,'air_force','win',Route('China','Tank'),has,1))
        owned.add('hold')
        self.assertTrue(play.mission_access(bundle,p,'air_force','win',Route('China','Tank'),has,1))
        self.assertFalse(play.mission_access(bundle,p,'air_force','win',Route('GLA','Toxin'),has,1))
        self.assertFalse(play.mission_access(bundle,p,'tank','win',Route('China','Tank'),has,1))

    def test_money_uses_real_copies_not_boolean_or_configured_cap(self):
        p = replace(RewardPolicy(), initial_cash=1000)
        route = Route('China','Tank')
        for copies, expected in ((0,False),(2,False),(3,True),(99,True)):
            self.assertEqual(play.opening_access(p,route,lambda *_:True,1,
                count=lambda *_:copies), expected)
        self.assertFalse(play.opening_access(p,route,lambda *_:True,1))
        self.assertFalse(play.opening_access(replace(p,starting_money_enabled=False),route,
            lambda *_:True,1,count=lambda *_:99))
        native = RewardPolicy()
        self.assertFalse(play.opening_access(native,route,lambda *_:True,1))
        self.assertTrue(play.opening_access(native,route,lambda *_:True,1,native_initial_cash=3000))


if __name__ == '__main__': unittest.main()
