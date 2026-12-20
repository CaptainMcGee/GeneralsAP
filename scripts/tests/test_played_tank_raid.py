"""Historical regression for the labelled Tank preset, with real saved inputs."""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from archipelago_build_foundry import load_compiler, read

CASE = ROOT / 'build/archipelago/medium-placement-tank-check-20261108-a'
CONTENT = ROOT / 'build/archipelago/mission-world-readiness-20261116-a/proposals-e/content.provisional.json'


@unittest.skipUnless(CONTENT.is_file() and (CASE / 'candidate/Player.json').is_file(),
                     'requires the preserved November Tank case and v4 candidate')
class PlayedTankRaidTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = load_compiler()
        from _foundry_offline import authoring_playtest, foundry_source, permanent_rewards
        cls.play = authoring_playtest
        cls.source = foundry_source
        cls.bundle = read(CONTENT)
        compiler.validate_bundle(cls.bundle)
        cls.camp = next(c for c in cls.bundle['camps'] if c['tier'] == 'easy')
        cls.air = foundry_source.Route(*foundry_source.GENERAL_ROUTES['air_force'])
        cls.policy = permanent_rewards.RewardPolicy(initial_cash=3000)
        cls.save = read(CASE / 'review-20261109/ArchipelagoState.json')

    def access(self, *, bundle=None, camp=None, route=None, policy=None):
        return self.play.camp_access(bundle or self.bundle, camp or self.camp, policy or self.policy,
                                     lambda key, player: False, 1, [route or self.air],
                                     count=lambda key, player: 0)

    def test_earned_easy_roots_before_receipts_without_mission_capability(self):
        self.assertEqual(set(self.save['completedLocations']), {u['apLocationId'] for u in self.camp['units']})
        self.assertEqual(len(self.save['completedLocations']), 8)
        self.assertTrue(self.access())
        for stage in ('opening', 'hold', 'win'):
            with self.subTest(stage=stage):
                self.assertFalse(self.play.mission_access(self.bundle, self.policy, 'tank', stage, self.air,
                                 lambda key, player: False, 1, count=lambda key, player: 0))
        for camp in self.bundle['camps']:
            if camp['tier'] != 'easy':
                self.assertFalse(self.access(camp=camp))

    def test_other_general_cash_force_and_placement_do_not_inherit_this_raid(self):
        self.assertTrue(self.access(policy=replace(self.policy, initial_cash=5000)))
        self.assertFalse(self.access(route=self.source.Route(*self.source.GENERAL_ROUTES['toxin'])))
        self.assertFalse(self.access(policy=replace(self.policy, initial_cash=2000)))
        for field, value in [('units', self.camp['units'][:-1]), ('center', dict(self.camp['center'], x=900))]:
            with self.subTest(field=field):
                self.assertFalse(self.access(camp=dict(self.camp, **{field: value})))
        self.assertFalse(self.access(bundle=dict(self.bundle, combatProfileHash='different')))
        rules = dict(self.bundle['missionRules'], nativeDifficulty='hard')
        self.assertFalse(self.play.played_ranger_raid(dict(self.bundle, missionRules=rules),
                         self.camp, self.policy, self.air, lambda key, player: False, 1))

    def test_ranger_without_a_usable_barracks_is_still_blocked(self):
        bundle = deepcopy(self.bundle)
        ranger = next(u for u in bundle['authoredSource']['unitBuildRules']
                      if u['unitId'] == 'unit_AirF_AmericaInfantryRanger')
        ranger['sourceBuildFacts']['startingItemIds'].remove('Shared_Barracks')
        self.assertFalse(self.access(bundle=bundle))

    @unittest.skipUnless((CASE / 'candidate/placements.generated.json').is_file()
                         and CONTENT.with_name('pool.arithmetic.json').is_file(), 'requires both original pool records')
    def test_toxin_can_continue_only_after_the_needed_items_become_reachable(self):
        from _foundry_offline.item_groups import ITEM_BINDINGS
        route = self.source.Route(*self.source.GENERAL_ROUTES['toxin'])
        camps = {camp['tier']: camp for camp in self.bundle['camps']}
        easy_ids = self.save['completedLocations']
        medium_ids = [u['apLocationId'] for u in camps['medium']['units']]
        layout = {row['address']: row['item'] for row in read(CASE / 'candidate/placements.generated.json')}

        def can_clear(tier, reached):
            inventory = Counter(layout[n] for n in reached)
            def count(name, player):
                return inventory[ITEM_BINDINGS.get(name, (name,))[0]]
            return self.play.camp_access(self.bundle, camps[tier], self.policy,
                                         lambda name, player: count(name, player) > 0, 1, [route], count=count)

        self.assertFalse(can_clear('medium', easy_ids))
        # Project the frozen revision-2 pool and exchange only existing checks in memory.
        layout[270040005], layout[270040106] = 'Income Buildings', 'Superweapon Buildings'
        frozen = read(CONTENT.with_name('pool.arithmetic.json'))['counts']
        self.assertEqual(Counter(layout.values()), frozen)
        self.assertEqual((layout[270040201], layout[270000006]), ('Stealth General Medal', 'Shared Rocket Infantry'))
        layout[270040201], layout[270000006] = layout[270000006], layout[270040201]
        self.assertTrue(can_clear('medium', easy_ids))
        self.assertFalse(can_clear('hard', [*easy_ids, *medium_ids]))
        self.assertEqual((layout[270040101], layout[270040001]), ('Shared Strategy Buildings', 'Countermeasures'))
        layout[270040101], layout[270040001] = layout[270040001], layout[270040101]
        self.assertEqual(Counter(layout.values()), frozen)
        self.assertFalse(can_clear('hard', easy_ids))
        self.assertTrue(can_clear('hard', [*easy_ids, *medium_ids]))
        artillery = next(n for n in medium_ids if layout[n] == 'Shared Artillery')
        self.assertFalse(can_clear('hard', [*easy_ids, *(n for n in medium_ids if n != artillery)]))

