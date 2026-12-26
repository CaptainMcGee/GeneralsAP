"""Actual AP hooks, isolated packages and reader input. Synthetic fights only."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[2]
AP_ROOT = ROOT / 'build/archipelago/archipelago-worktree'
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / 'scripts'))
from archipelago_build_foundry import load_compiler, read
from archipelago_package_foundry import stage


def synthetic_bundle(upgraded=False, root_count=12, *, source_transform=None):
    from test_foundry_content import fixtures
    c = load_compiler()
    args = list(fixtures())
    if source_transform is not None:
        source_transform(args[0])
    if upgraded:
        label = 'AirF_AmericaVehicleComanche'
        enemy = args[0]['unitBuildRules'][-1]
        enemy['gameCodeLabels'] = [label]
        enemy['sourceBuildFacts']['engineLabel'] = label
        args[0]['enemySpawnableUnits'][0]['engineTemplateIds'] = [label]
        args[0]['clusterAccessRules'][0]['enemyUnits'][0].update(
            engineTemplateIds=[label], upgrades=['Upgrade_AmericaCountermeasures'], weaponSetFlags=[])
        args[1]['recommendations'][0]['defenderVariants'] = [label]
        for trial in args[1]['recommendations'][0]['trials']:
            trial.update(defenderTemplate=label, defenderUpgrades=['Upgrade_AmericaCountermeasures'])
    args[3] = read(ROOT / 'Data/Archipelago/contracts/foundry_combat_profile.json')['profile']
    evidence = args[1]
    manifest = evidence['manifest']
    manifest['fileHashes'] = {'/synthetic/' + p: h for p, h in args[3]['inputHashes'].items()}
    manifest['fileHashes']['/synthetic/map.ini'] = args[3]['nativeObjectCorrections']['sha256']
    manifest['experimentId'] = c.digest({k: v for k, v in manifest.items() if k != 'experimentId'})
    for trial in evidence['recommendations'][0]['trials']:
        trial.update(experimentId=manifest['experimentId'], defenderCount=root_count+1)
    evidence['recommendations'][0]['defenderCount'] = root_count+1
    args[0]['clusters'][0]['enemyUnits'][0]['count'] = root_count+1
    larger, _ = c.compile_content(*args)
    args[4] = larger['identityRegistry']
    args[0]['clusters'][0]['enemyUnits'][0]['count'] = root_count
    return c.compile_content(*args)[0]


def worker(package_path, output, scenario):
    # Do not discover optional games. All AP classes and hooks remain real.
    sys.path.insert(0, str(AP_ROOT))
    package = types.ModuleType('worlds')
    package.__path__ = [str(package_path), str(AP_ROOT / 'worlds')]
    sys.modules['worlds'] = package
    from BaseClasses import MultiWorld, CollectionState
    from worlds.generalszh import GeneralsZHWorld
    from worlds.generalszh import options, rules
    from worlds.generalszh.constants import GAME_NAME, MAIN_MAP_KEYS, MAP_SLOTS, mission_location_name, VICTORY_MEDAL_ITEM_NAMES
    from worlds.generalszh.regions import MAIN_TO_BOSS_ENTRANCE
    from worlds.generalszh.foundry_content import validate_bundle
    from worlds.generalszh.foundry_package import PACKAGED_CONTENT, read_content
    from argparse import Namespace

    def make_world(starters=(0, 3, 6), fixture=False):
        multi = MultiWorld(1)
        multi.game[1] = GAME_NAME
        multi.player_name = {1: 'SyntheticOfflineTester'}
        multi.set_seed(12345)
        multi.seed_name = 'SyntheticOfflineContract'
        args = Namespace()
        for name, option in GeneralsZHWorld.options_dataclass.type_hints.items():
            setattr(args, name, {1: option.from_any(option.default)})
        # This archived synthetic fixture tests the unmarked legacy contract.
        args.mission_entry_mode[1] = options.MissionEntryMode.from_any('legacy')
        if fixture:
            args.content_mode[1] = options.ContentMode.from_any('development_fixture')
        multi.set_options(args)
        world = multi.worlds[1]
        world.configure_starter_generals(starters)
        return multi, world

    multi, world = make_world()
    if scenario != 'valid':
        try:
            world.generate_early()
        except ValueError as exc:
            expected = 'not packaged' if scenario == 'missing' else 'unresolved blockers'
            assert expected in str(exc), str(exc)
        else:
            raise AssertionError('Incomplete real path fell back to fixtures')
        return

    validate_bundle(PACKAGED_CONTENT)
    assert len(world.location_name_to_id) == len(set(world.location_name_to_id.values()))
    active_count = len(PACKAGED_CONTENT['camps'][0]['units'])
    retired_index = PACKAGED_CONTENT['identityRegistry']['camps']['test_camp']['roots'][f'enemy_family#{active_count+1}']
    retired = f'Cluster Unit - Air Force General c00 u{retired_index:02d}'
    assert world.location_name_to_id[retired] == 270010000 + retired_index
    try:
        world.generate_early()
    except ValueError as exc:
        assert 'Independent mission Hold/Win' in str(exc), str(exc)
    else:
        raise AssertionError('Unresolved mission rules admitted normal seed generation')
    # Explicit component exercise, NOT a successful seed-generation claim.
    world.create_regions()
    world.create_items()
    world.set_rules()
    assert retired not in {loc.name for loc in multi.get_locations(1)}
    roots = [loc for loc in multi.get_locations(1) if loc.address and loc.address >= 270010000]
    assert len(roots) == active_count
    assert len(multi.itempool) == active_count+7
    assert not multi.precollected_items[1]
    state = CollectionState(multi)
    assert all(not loc.access_rule(state) for loc in roots)
    state.collect(world.create_item('Shared Rocket Infantry'), prevent_sweep=True)
    assert all(loc.access_rule(state) for loc in roots)
    for key in MAP_SLOTS:
        assert not world.get_location(mission_location_name(key)).access_rule(state)
    entrance = world.get_entrance(MAIN_TO_BOSS_ENTRANCE)
    assert not entrance.access_rule(state)
    for medal in VICTORY_MEDAL_ITEM_NAMES.values():
        state.collect(world.create_item(medal), prevent_sweep=True)
    assert entrance.access_rule(state)
    assert not world.get_location(mission_location_name('boss')).access_rule(state)
    assert not multi.completion_condition[1](state)
    other_multi, other = make_world((1, 5, 8))
    other.create_regions()
    other.set_rules()
    other_state = CollectionState(other_multi)
    for item in ('Shared Rocket Infantry', 'Shared Tanks', 'Shared Artillery', 'Progressive Starting Money', 'Progressive Production'):
        other_state.collect(other.create_item(item), prevent_sweep=True)
    assert not other.get_location(roots[0].name).access_rule(other_state)
    payload = world.fill_slot_data()
    assert payload['version'] == 3 and payload['logicModel'] == 'generalszh-foundry-free-upgrades-v3'
    assert payload['upgradePolicy'] == {'schemaVersion': 3, 'delivery': 'free'}
    assert payload['candidateOnly'] and payload['starterGenerals'] == [0, 3, 6]
    assert sum(len(c['units']) for m in payload['maps'].values() for c in m['clusters']) == active_count
    assert [u['apLocationId'] for u in payload['maps']['air_force']['clusters'][0]['units']] == [loc.address for loc in roots]
    output.write_text(json.dumps(payload, sort_keys=True), encoding='utf-8')
    fixture_multi, fixture_world = make_world((0, 3, 6), fixture=True)
    fixture_world.generate_early()
    assert fixture_world.fill_slot_data()['version'] == 2
    for text in ('{"x":1,"x":2}', '{"x":NaN}'):
        try:
            read_content(text)
        except ValueError:
            pass
        else:
            raise AssertionError('Malformed JSON accepted')


class ReauthorPackagingTests(unittest.TestCase):
    def setUp(self):
        from archipelago_reauthor_mission import candidate_profile
        from test_foundry_content import fixtures

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.shared = ROOT / 'Data/Archipelago/contracts/foundry_combat_profile.json'
        self.selected = self.root / 'selected-contract.json'
        compiler = load_compiler()
        from _foundry_offline.permanent_rewards import RewardPolicy

        shared_doc = read(self.shared)
        if shared_doc['profile']['scaling']['gameDifficulty']['medium']['easy'].get('hpMult') != 2.0:
            self.skipTest('Shared combat profile already promoted past pre-20261108 2.0 Easy HP baseline')
        profile = candidate_profile({'combatProfile': shared_doc['profile']})
        self.contract = {'profile': profile, 'combatProfileHash': compiler.digest(profile)}
        self.selected.write_text(json.dumps(self.contract), encoding='utf-8')
        source, evidence, placements, _, registry = fixtures()
        evidence['recommendations'] = []
        reference, _ = compiler.compile_content(source, evidence, placements, profile, registry)
        policy = RewardPolicy().to_dict()
        slot = compiler.build_seed_data(reference, 'inspection', 'Tester', 'offline',
            starter_generals=(0, 3, 6), upgrade_policy={'schemaVersion': 3, 'delivery': 'free'},
            reward_policy=policy)
        self.args = ['archipelago_reauthor_mission.py']
        for key, value in dict(reference=reference, source=source, slot=slot, policy=policy).items():
            path = self.root / (key + '.json')
            path.write_text(json.dumps(value), encoding='utf-8')
            self.args.extend(['--' + key, str(path)])

    def run_revision(self, output, contract=None):
        from archipelago_reauthor_mission import main

        args = [*self.args, '--out', str(output)]
        if contract is not None:
            args.extend(['--candidate-contract', str(contract)])
        with patch.object(sys, 'argv', args):
            main()

    def test_selected_contract_reaches_archive_deterministically(self):
        archives = []
        for name in ('first', 'repeat'):
            output = self.root / name
            self.run_revision(output, self.selected)
            archive = output / 'APWorld/generalszh.apworld'
            with zipfile.ZipFile(archive) as package:
                content = json.loads(package.read('generalszh/data/foundry-content.json'))
            self.assertEqual(content, read(output / 'content.json'))
            self.assertEqual(content['combatProfile'], self.contract['profile'])
            self.assertEqual(content['combatProfile']['scaling']['gameDifficulty']['medium']['easy']['hpMult'], 2.5)
            self.assertEqual(read(output / 'APWorld/package.json')['combatProfileHash'],
                             self.contract['combatProfileHash'])
            archives.append(archive.read_bytes())
        self.assertEqual(archives[0], archives[1])

    def test_shared_profile_refuses_before_revision_output(self):
        for name, contract in [('explicit', self.shared), ('default', None)]:
            with self.subTest(selection=name):
                output = self.root / name
                with self.assertRaisesRegex(ValueError, 'different combat profile'):
                    self.run_revision(output, contract)
                self.assertFalse(output.exists())


class RegisteredWorldTests(unittest.TestCase):
    def run_worker(self, path, output, scenario):
        result = subprocess.run([sys.executable, '-B', __file__, '--worker', str(path), str(output), scenario],
                                capture_output=True, text=True, timeout=90)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_actual_world_hooks_and_deterministic_packaging(self):
        bundle = synthetic_bundle(root_count=32)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            stage(bundle, path / 'one')
            stage(bundle, path / 'two')
            self.assertEqual((path / 'one/generalszh.apworld').read_bytes(), (path / 'two/generalszh.apworld').read_bytes())
            with zipfile.ZipFile(path / 'one/generalszh.apworld') as archive:
                manifest = json.loads(archive.read('generalszh/archipelago.json'))
                self.assertEqual(manifest['game'], bundle['game'])
                self.assertEqual(manifest['minimum_ap_version'], '0.6.7')
            with self.assertRaises(FileExistsError): stage(bundle, path / 'one')
            self.run_worker(path / 'one', path / 'payload.json', 'valid')
            # Exercise the same resource path when loaded directly from .apworld.
            self.run_worker(path / 'one/generalszh.apworld', path / 'zip-payload.json', 'valid')
            self.assertEqual(read(path / 'payload.json'), read(path / 'zip-payload.json'))

    def test_upgraded_counter_reaches_actual_registered_export(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            bundle = synthetic_bundle(upgraded=True, root_count=32)
            stage(bundle, path / 'package')
            self.run_worker(path / 'package', path / 'slot.json', 'valid')
            camp = read(path / 'slot.json')['maps']['air_force']['clusters'][0]
            self.assertEqual(len(camp['units']), 32)
            self.assertTrue(all(u['upgrades'] == ['Upgrade_AmericaCountermeasures'] for u in camp['units']))
            self.assertEqual(bundle['counters'][0]['defenderUpgrades'], ['Upgrade_AmericaCountermeasures'])

    def test_missing_and_blocked_content_never_fall_back(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            missing_pkg = path / 'unpacked_overlay' / 'generalszh'
            missing_pkg.mkdir(parents=True)
            overlay_src = ROOT / 'vendor/archipelago/overlay/worlds/generalszh'
            for item in [*overlay_src.glob('*.py'), overlay_src / 'archipelago.json']:
                (missing_pkg / item.name).write_bytes(item.read_bytes())
            self.run_worker(missing_pkg.parent, path / 'none', 'missing')
            bundle = synthetic_bundle()
            bundle['validation']['errors'] = [{'campId': 'test_camp', 'message': 'Synthetic missing placement'}]
            c = load_compiler()
            bundle['bundleHash'] = c.digest({k: v for k, v in bundle.items() if k != 'bundleHash'})
            with self.assertRaises(ValueError): stage(bundle, path / 'rejected')
            stage(bundle, path / 'blocked', allow_blocked=True)
            self.run_worker(path / 'blocked', path / 'none', 'blocked')

    def test_rehashed_wrong_root_ids_still_rejected(self):
        c = load_compiler()
        for field, value in (('apLocationId', 270010099), ('unitKey', 'u99'), ('runtimeKey', 'cluster.air_force.c00.u99')):
            bundle = synthetic_bundle()
            bundle['camps'][0]['units'][0][field] = value
            bundle['bundleHash'] = c.digest({k: v for k, v in bundle.items() if k != 'bundleHash'})
            with self.assertRaises(ValueError): c.validate_bundle(bundle)

    def test_different_profile_cannot_be_packaged_as_this_candidate(self):
        c = load_compiler()
        bundle = synthetic_bundle()
        bundle['combatProfile']['gameDifficulty'] = 'hard'
        bundle['combatProfileHash'] = c.digest(bundle['combatProfile'])
        bundle['bundleHash'] = c.digest({k: v for k, v in bundle.items() if k != 'bundleHash'})
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / 'refused'
            with self.assertRaises(ValueError): stage(bundle, output)
            self.assertFalse(output.exists())


if __name__ == '__main__':
    if len(sys.argv) == 5 and sys.argv[1] == '--worker':
        worker(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4])
    elif len(sys.argv) == 3 and sys.argv[1] in ('--stage-reader', '--stage-upgraded-reader'):
        output = Path(sys.argv[2])
        output.mkdir(parents=True, exist_ok=False)
        stage(synthetic_bundle(upgraded=sys.argv[1] == '--stage-upgraded-reader'), output / 'package')
        subprocess.run([sys.executable, '-B', __file__, '--worker', str(output / 'package'),
                        str(output / 'registered-world-slot.json'), 'valid'], check=True)
        print('Synthetic registered-world export for offline readers: ' + str(output))
    else:
        unittest.main()
