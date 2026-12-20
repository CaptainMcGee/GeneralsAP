"""Offline setup contracts. Synthetic cases are never combat evidence."""
import copy
import hashlib
import importlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_foundry_content import c, fixtures

loadouts = importlib.import_module('_foundry_offline.foundry_loadouts')
ROOT = Path(__file__).resolve().parents[2]


def loadout_vectors():
    rows = []
    units = {unit for units in loadouts.UPGRADES.values() for unit in units} | {'AmericaInfantryRanger'}
    for unit in sorted(units):
        for prefix in ('', 'Tank_', 'Chem_', 'Lazr_'):
            for upgrade in sorted(loadouts.UPGRADES):
                upgrades = [upgrade]
                if upgrade == 'Upgrade_GLAToxinShells': upgrades += ['Upgrade_GLAAnthraxBeta']
                if upgrade == 'Upgrade_GLAAnthraxBeta': upgrades += ['Upgrade_GLAToxinShells']
                for flags in ([], ['CRATEUPGRADE_ONE'], ['CRATEUPGRADE_TWO'], ['PLAYER_UPGRADE'], ['unknown'], ['CRATEUPGRADE_ONE', 'CRATEUPGRADE_TWO']):
                    try:
                        loadouts.validate_loadout(prefix + unit, upgrades, flags)
                        expected = True
                    except ValueError:
                        expected = False
                    rows.append({'template': prefix + unit, 'upgrades': upgrades, 'flags': flags, 'expected': expected})
    rows += [dict(template='GLATankMarauder', upgrades=['Upgrade_GLAToxinShells'], flags=[], expected=False),
             dict(template='GLATankMarauder', upgrades=['Upgrade_GLAToxinShells', 'Upgrade_GLAAnthraxBeta'], flags=['CRATEUPGRADE_TWO'], expected=True),
             dict(template='Tank_ChinaTankBattleMaster', upgrades=['Tank_Upgrade_ChinaTankAutoLoader'], flags=[], expected=True),
             dict(template='GLAVehicleTechnical', upgrades=[], flags=['CRATEUPGRADE_TWO'], expected=True),
             dict(template='GLATankMarauder', upgrades=['Upgrade_Unknown'], flags=[], expected=False)]
    return rows


class CampSetupTests(unittest.TestCase):
    def test_staging_is_new_output_only(self):
        from archipelago_stage_foundry_assets import stage
        args = list(fixtures())
        args[3] = json.loads((ROOT / 'Data/Archipelago/contracts/foundry_combat_profile.json').read_text())['profile']
        bundle, _ = c.compile_content(*args)
        before = copy.deepcopy(bundle)
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / 'candidate'
            receipt = stage(bundle, output)
            data = (output / 'Data/APCampMarauder.ini').read_bytes()
            self.assertEqual(receipt['files']['Data/APCampMarauder.ini'], hashlib.sha256(data).hexdigest())
            self.assertTrue(receipt['candidateOnly'])
            with self.assertRaises(FileExistsError): stage(bundle, output)
            self.assertEqual((output / 'Data/APCampMarauder.ini').read_bytes(), data)
        self.assertEqual(bundle, before)

    def test_explicit_loadouts(self):
        for row in loadout_vectors():
            if row['expected']:
                loadouts.validate_loadout(row['template'], row['upgrades'], row['flags'])
            else:
                with self.assertRaises(ValueError): loadouts.validate_loadout(row['template'], row['upgrades'], row['flags'])

    def test_root_expansion_preserves_upgrades_and_authored_source(self):
        args = list(fixtures())
        source = args[0]
        label = 'AirF_AmericaVehicleComanche'
        unit = source['unitBuildRules'][-1]
        unit['gameCodeLabels'] = [label]
        unit['sourceBuildFacts']['engineLabel'] = label
        source['enemySpawnableUnits'][0]['engineTemplateIds'] = [label]
        enemy = source['clusterAccessRules'][0]['enemyUnits'][0]
        enemy.update(engineTemplateIds=[label], upgrades=['Upgrade_AmericaCountermeasures'], weaponSetFlags=[])
        source['clusters'][0]['enemyUnits'] = copy.deepcopy(source['clusterAccessRules'][0]['enemyUnits'])
        before = copy.deepcopy(source)
        bundle, report = c.compile_content(*args)
        self.assertFalse(report['errors'], report['errors'])
        self.assertEqual(source, before)
        roots = bundle['camps'][0]['units']
        self.assertEqual(len(roots), 6)
        self.assertEqual({r['defenderTemplate'] for r in roots}, {label})
        self.assertTrue(all(r['upgrades'] == ['Upgrade_AmericaCountermeasures'] for r in roots))
        self.assertEqual(len({r['runtimeKey'] for r in roots}), 6)
        # Contrary projections must not override the authored loadout.
        source['clusters'][0]['enemyUnits'][0]['upgrades'] = []
        with self.assertRaises(ValueError): c.compile_content(*args)

    def test_correction_is_byte_exact_and_never_rewrites_retail(self):
        profile = json.loads((ROOT / 'Data/Archipelago/contracts/foundry_combat_profile.json').read_text())['profile']
        data = loadouts.materialize_correction(profile)
        self.assertEqual(hashlib.sha256(data).hexdigest(), profile['nativeObjectCorrections']['sha256'])
        data = data.replace(b'\r\n', b'\n')
        self.assertIn(b'Object CombatLab_GLATankMarauder\n', data)
        self.assertNotIn(b'Object GLATankMarauder\n', data)
        self.assertIn(b'ControlledWeaponSlots = PRIMARY', data)
        changed = copy.deepcopy(profile)
        changed['nativeObjectCorrections']['content'] += '\n'
        with self.assertRaises(ValueError): loadouts.materialize_correction(changed)

    def test_setup_scope_and_save_hooks_are_present(self):
        # These are source-wiring checks, not a substitute for the later live check.
        path = ROOT / 'GeneralsMD/Code/GameEngine'
        setup = (path / 'Source/GameLogic/APCampSetup.cpp').read_text()
        obj = (path / 'Source/GameLogic/Object/Object.cpp').read_text()
        self.assertNotIn('player->addUpgrade', setup)
        self.assertNotIn('TheCombatLabRunner', setup)
        self.assertIn('APCampProfile::needsSetup', setup)
        self.assertIn('m_camps.insert', setup)  # Copy seed records, not external pointers.
        self.assertIn('m_apCampSetupApplied', obj)
        self.assertIn('version >= 11', obj)
        self.assertIn('TheAPCampSetup->inherit(obj, this)', obj)
        self.assertIn('TheAPCampSetup->ownershipChanging(this)', obj)
        self.assertIn('isSpawnedUnitProtectionTarget( this )', obj)
        self.assertIn('isCampTeam(getTeam())', obj)
        self.assertIn('clearAPCampRoot()', obj)
        spawn = (path / 'Source/GameLogic/Object/Behavior/SpawnBehavior.cpp').read_text()
        ocl = (path / 'Source/GameLogic/Object/ObjectCreationList.cpp').read_text()
        transport = (path / 'Source/GameLogic/Object/Update/AIUpdate/AssaultTransportAIUpdate.cpp').read_text()
        self.assertIn('TheAPCampSetup->apply(newSpawn)', spawn)
        self.assertGreater(ocl.index('TheAPCampSetup->apply(obj)'), ocl.index('body->setInitialHealth(healthPercent'))
        self.assertIn('shouldPreserveReleasedPassengerOrders(member)', transport)


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--write-contract':
        output = Path(sys.argv[2])
        with output.open('x', encoding='utf-8') as file: json.dump(loadout_vectors(), file)
        print(f'{len(loadout_vectors())} loadout parity cases: {output}')
    else:
        unittest.main()
