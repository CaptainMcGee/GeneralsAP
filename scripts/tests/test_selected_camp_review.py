"""Exercise reviewed count options with synthetic placements and the offline AP world."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile

_THIS_DIR = str(Path(__file__).resolve().parent)
_SCRIPTS_DIR = str(Path(__file__).resolve().parents[1])
for _p in (_SCRIPTS_DIR, _THIS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from test_foundry_ap_state import CollectionState, MultiWorld, ensure_real_ap_autoworld
from test_foundry_content import c, Route
from test_mission_readiness import seal
from test_mission_readiness_v3 import fixture
from roster_fixtures import bundle, scope_policy
from archipelago_build_foundry import REPO
from archipelago_inspect_roster_readiness import inspect
from archipelago_review_camp_counts import main, review
from _foundry_offline import mission_entries, mission_readiness as missions
from _foundry_offline.constants import MAP_SLOTS
from _foundry_offline.foundry_package import read_content
from _foundry_offline.permanent_rewards import PoolMismatch, RewardPolicy
from _foundry_offline.reward_pool import plan_pool
from _foundry_offline.roster_scope import camps_for_count, select_camps, upgrade_policy

COUNTS = (6, 7, 8, 9)
ARCHIVE = REPO / 'build/archipelago/earned-progression-20261130-5b994ec7/entry-final/APWorld/generalszh.apworld'


def seal_bundle(content):
    content['bundleHash'] = c.digest({key: value for key, value in content.items() if key != 'bundleHash'})
    return content


def camp(content, map_key, index):
    return next(row for row in content['camps'] if row['mapKey'] == map_key and row['clusterKey'] == f'c{index:02d}')


def identity(camp_row):
    return (camp_row['clusterId'], camp_row['clusterKey'],
            [(root['rootId'], root['runtimeKey'], root['apLocationId']) for root in camp_row['units']])


class SelectedCampReviewTests(unittest.TestCase):
    def setUp(self):
        ensure_real_ap_autoworld()
        self.authored = bundle()
        rules, _ = fixture()
        rules.update(schemaVersion=4, sourceHash=self.authored['sourceHash'],
                     campContextBinding=missions.camp_context_binding(self.authored))
        self.authored['missionRules'] = seal(rules)
        seal_bundle(self.authored)
        self.reviewed = review(self.authored, self.authored['bundleHash'], COUNTS)

    def scoped_issues(self, content, count):
        selected = camps_for_count(content, count)
        return {key for key in MAP_SLOTS if missions.camp_context_review_issue(
            content, key, camp_count=count, camps=selected) is not None}

    def test_four_layouts_keep_hashes_registry_order_and_retained_tank_ids(self):
        shuffled = deepcopy(self.reviewed)
        shuffled['camps'].reverse()
        seal_bundle(shuffled)
        before = deepcopy(self.reviewed)
        for count, total in zip(COUNTS, (48, 56, 64, 72)):
            with self.subTest(count=count):
                policy = scope_policy(camps=count)
                selected = select_camps(self.reviewed, policy)
                self.assertEqual(selected, select_camps(shuffled, policy))
                self.assertEqual(len(selected['camps']), total)
                self.assertEqual(selected['validation']['rootCount'], total * 8)
                self.assertEqual(selected['missionRules'], before['missionRules'])
                self.assertEqual(selected['identityRegistry'], before['identityRegistry'])
                self.assertEqual(self.scoped_issues(selected, count), set())
                for index in range(3):
                    self.assertEqual(identity(camp(selected, 'tank', index)), identity(camp(before, 'tank', index)))
        self.assertEqual(self.reviewed, before)
        self.assertEqual(self.authored['missionRules']['campContextBinding']['schemaVersion'], 1)

    def test_retained_placement_and_authored_weakness_invalidate_only_tank(self):
        for mutation in ('placement', 'weakness'):
            changed = deepcopy(self.reviewed)
            retained = camp(changed, 'tank', 0)
            if mutation == 'placement':
                retained['center']['x'] += 50
            else:
                weakness = ['anti_air']
                source = changed['authoredSource']
                source['clusterWeaknessTags'].append({'id': weakness[0]})
                next(row for row in source['clusters'] if row['id'] == retained['clusterId'])[
                    'authoredRequirements']['requiredWeaknessTagIds'] = weakness
                next(row for row in source['clusterAccessRules'] if row['clusterId'] == retained['clusterId'])[
                    'authoredWeaknessTagIds'] = weakness
                retained.update(requiredWeaknesses=weakness, primaryRequirement=weakness[0], clusterClass=weakness[0])
                # Rebind the amended source identity so this tests the independent camp review.
                changed['sourceHash'] = c.digest(source)
                changed['missionRules']['sourceHash'] = changed['sourceHash']
                seal(changed['missionRules'])
            seal_bundle(changed)
            c.validate_bundle(changed)
            for count in COUNTS:
                with self.subTest(mutation=mutation, count=count):
                    self.assertEqual(self.scoped_issues(changed, count), {'tank'})
                    with self.assertRaisesRegex(ValueError, r'tank: Compiled camp placement or effective threats changed'):
                        select_camps(changed, scope_policy(camps=count))
            self.assertEqual(changed['missionRules']['campContextBinding'],
                             self.reviewed['missionRules']['campContextBinding'])
            report = inspect(changed, 6)['selectedCampReview']
            self.assertFalse(report['ready'])
            self.assertEqual(set(report['issues']), {'tank'})

    def test_unselected_ninth_camp_does_not_invalidate_reviewed_prefixes(self):
        changed = deepcopy(self.reviewed)
        camp(changed, 'tank', 8)['center']['x'] += 50
        seal_bundle(changed)
        for count in (6, 7, 8):
            self.assertEqual(self.scoped_issues(changed, count), set())
            self.assertEqual(select_camps(changed, scope_policy(camps=count)),
                             select_camps(self.reviewed, scope_policy(camps=count)))
        self.assertEqual(self.scoped_issues(changed, 9), {'tank'})
        with self.assertRaisesRegex(ValueError, r'tank: Compiled camp placement'):
            select_camps(changed, scope_policy(camps=9))
        self.assertTrue(missions.camp_context_changed(changed, 'tank'))  # Authored means all nine here.

    def test_missing_malformed_or_unsealed_review_fails_closed(self):
        legacy = deepcopy(self.authored)
        del legacy['missionRules']['campContextBinding']
        seal(legacy['missionRules'])
        seal_bundle(legacy)
        partial = review(self.authored, self.authored['bundleHash'], (7,))
        for unreviewed in (bundle(), legacy, self.authored, partial):
            with self.assertRaisesRegex(ValueError, r'Missing reviewed camp layout for 6'):
                select_camps(unreviewed, scope_policy(camps=6))
        self.assertEqual(len(select_camps(partial, scope_policy(camps=7))['camps']), 56)
        for mutation in ('map', 'fingerprint', 'count', 'unsealed'):
            malformed = deepcopy(self.reviewed)
            bindings = malformed['missionRules']['campContextBinding']['counts']
            if mutation == 'map':
                del bindings['6']['tank']
            if mutation == 'fingerprint':
                bindings['6']['tank'] = 'f' * 63
            if mutation == 'count':
                bindings['06'] = bindings.pop('6')
            if mutation == 'unsealed':
                bindings['6']['tank'] = 'f' * 64
            else:
                seal(malformed['missionRules'])
            seal_bundle(malformed)
            message = 'Unsupported or mismatched mission rules' if mutation == 'unsealed' else 'Malformed per-map camp context binding'
            with self.subTest(mutation=mutation), self.assertRaisesRegex(ValueError, message):
                select_camps(malformed, scope_policy(camps=6))

    def test_review_cli_binds_exact_input_and_preserves_other_reviews(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            source, output = folder / 'compiled.json', folder / 'reviewed.json'
            source.write_text(json.dumps(self.authored), encoding='utf-8')
            args = ['review', '--content', str(source), '--out', str(output), '--reviewed-count', '6',
                    '--reviewed-bundle-hash']
            with patch('sys.argv', [*args, 'f' * 64]), self.assertRaisesRegex(ValueError, 'reviewed bundle hash'):
                main()
            self.assertFalse(output.exists())
            with patch('sys.argv', [*args, self.authored['bundleHash']]):
                main()
                with self.assertRaises(FileExistsError):
                    main()
            self.assertEqual(json.loads(source.read_text('utf-8')), self.authored)
            approved = read_content(output.read_text('utf-8'))
        approved_six = approved['missionRules']['campContextBinding']['counts']['6']
        changed = deepcopy(approved)
        camp(changed, 'tank', 0)['center']['x'] += 50
        seal_bundle(changed)
        added = review(changed, changed['bundleHash'], (9,))
        self.assertEqual(added['missionRules']['campContextBinding']['counts']['6'], approved_six)
        self.assertEqual(self.scoped_issues(added, 6), {'tank'})
        self.assertEqual(self.scoped_issues(added, 9), set())
        self.assertTrue(missions.camp_context_changed(added, 'tank'))

    def test_generation_checks_reviews_in_strict_shared_and_pair_specific_option_paths(self):
        from _foundry_offline import options
        from _foundry_offline.world import GeneralsZHWorld

        stale = deepcopy(self.reviewed)
        camp(stale, 'tank', 0)['center']['x'] += 50
        seal_bundle(stale)
        for mode in ('legacy', 'shared', 'pair_specific'):
            for content, error in ((self.reviewed, None), (self.authored, 'Missing reviewed camp layout for 6'),
                                   (stale, r'tank: Compiled camp placement')):
                with self.subTest(mode=mode, error=error):
                    multi = MultiWorld(1)
                    multi.set_seed(42)
                    world = GeneralsZHWorld(multi, 1)
                    multi.worlds[1] = world
                    multi.state = CollectionState(multi)
                    world.options = SimpleNamespace(**{name: option.from_any(option.default)
                        for name, option in GeneralsZHWorld.options_dataclass.type_hints.items()})
                    world.options.content_mode = options.ContentMode.from_any(
                        'foundry' if mode == 'legacy' else 'entry_aware_estimate')
                    world.options.reward_mode = options.RewardMode.from_any('permanent')
                    world.options.mission_entry_mode = options.MissionEntryMode.from_any(mode)
                    world.options.camps_per_mission = options.CampsPerMission.from_any(6)
                    world.options.start_inventory.value = {'Shared Rocket Infantry': 1}
                    world.configure_starter_generals((0, 3, 6))
                    with patch('_foundry_offline.world.PACKAGED_CONTENT', content):
                        if error:
                            with self.assertRaisesRegex(ValueError, error):
                                world.generate_early()
                            self.assertIsNone(mission_entries.selected(world))
                        else:
                            # Actual start selection and estimate validation pass. The limited synthetic
                            # item catalog cannot fill 384 roots, so ordinary pool planning rejects it.
                            with self.assertRaises(PoolMismatch) as result:
                                world.generate_early()
                            self.assertEqual(result.exception.report['locationCount'], 391)
                            if mode != 'legacy':
                                entry = mission_entries.selected(world)
                                self.assertEqual((entry['startingGeneral'], entry['startingOpponent']), (3, 'air_force'))
                                mission_entries.validate_estimate_content(world)

    def test_active_review_is_required_by_mission_readiness_pool_and_slot_export(self):
        policy = scope_policy(roster='one_per_faction')
        active = select_camps(self.reviewed, policy)
        changed = deepcopy(active)
        camp(changed, 'air_force', 0)['center']['x'] += 50
        seal_bundle(changed)
        reward = RewardPolicy(initial_cash=3000)
        has = lambda *_: True
        readiness = lambda content: missions.readiness(content, reward, 'air_force', 'opening', Route('China', 'Tank'),
                                                       has, lambda *_: 1, 1, scope_policy=policy)
        self.assertEqual(readiness(active)['status'], 'supported')
        self.assertEqual(readiness(changed)['status'], 'unresolved')
        with self.assertRaisesRegex(ValueError, r'air_force: Compiled camp placement'):
            plan_pool(changed, reward, (0, 3, 6), scope_policy=policy)
        export = dict(starter_generals=(0, 3, 6), scope_policy=policy, upgrade_policy=upgrade_policy(policy),
                      reward_policy=reward.to_dict())
        slot = c.build_seed_data(active, 'review', 'synthetic', 'offline', **export)
        self.assertEqual(sum(len(row['clusters']) for row in slot['maps'].values()), 48)
        with self.assertRaisesRegex(ValueError, r'air_force: Compiled camp placement'):
            c.build_seed_data(changed, 'review', 'synthetic', 'offline', **export)

    @unittest.skipUnless(ARCHIVE.is_file(), 'Local entry-aware archive is required')
    def test_authored_count_archive_keeps_all_24_established_tank_keys_and_ids(self):
        with ZipFile(ARCHIVE) as archive:
            content = read_content(archive.read('generalszh/data/foundry-content.json').decode('utf-8'))
        self.assertEqual(content['missionRules']['schemaVersion'], 4)
        self.assertEqual(content['missionRules']['campContextBinding']['schemaVersion'], 1)
        self.assertFalse(any(missions.camp_context_changed(content, key) for key in MAP_SLOTS))
        self.assertEqual({(root['runtimeKey'], root['apLocationId']) for row in content['camps'] for root in row['units']},
            {(f'cluster.tank.c{slot:02d}.u{root:02d}', 270040000 + slot * 100 + root)
             for slot in range(3) for root in range(1, 9)})


if __name__ == '__main__':
    unittest.main()
