"""Offline contracts for the live caller missed by isolated slot-reader tests."""
from pathlib import Path
import os
import re
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[2]
LOGIC = ROOT / 'GeneralsMD/Code/GameEngine/Source/GameLogic/System/GameLogic.cpp'
SPAWNER = ROOT / 'GeneralsMD/Code/GameEngine/Source/GameLogic/UnlockableCheckSpawner.cpp'


class TankRuntimeDispatchTests(unittest.TestCase):
    def test_compiled_production_caller_lifecycle(self):
        output = os.environ.get('GENERALSAP_DISPATCH_TEST_OUT')
        compiler = os.environ.get('GENERALSAP_DISPATCH_TEST_CL')
        if not output or not compiler:
            self.skipTest('Explicit isolated C++ output and existing compiler required; no implicit build')
        folder = Path(output).resolve()
        self.assertTrue(folder.is_relative_to(ROOT / 'build/archipelago'))
        folder.mkdir(exist_ok=False)
        source = LOGIC.read_text()
        map_start = source.index('// Seeded camps')
        map_start = source.index('if (TheUnlockableCheckSpawner', map_start)
        map_end = source.index(';', source.index('->runAfterMapLoad(', map_start)) + 1
        tick_start = source.index('UnsignedInt now = getFrame();', source.index('void GameLogic::update( void )'))
        tick_end = source.index('// update (execute) scripts', tick_start)
        self.assertLess(tick_end - tick_start, 1000, 'Extract only the production dispatch block')
        fixture = (Path(__file__).with_name('tank_runtime_dispatch_caller.cpp.in')).read_text()
        fixture = fixture.replace('/* MAP_DISPATCH */', source[map_start:map_end])
        fixture = fixture.replace('/* TICK_DISPATCH */', source[tick_start:tick_end])
        cpp, exe = folder / 'caller.cpp', folder / 'caller.exe'
        cpp.write_text(fixture, encoding='ascii')
        command = [compiler, '/nologo', '/EHsc', '/std:c++17', '/W3', '/Z7', str(cpp),
                   '/Fo' + str(folder / 'caller.obj'), '/Fe' + str(exe),
                   '/link', '/SUBSYSTEM:CONSOLE', '/PDB:' + str(folder / 'caller.pdb')]
        built = subprocess.run(command, cwd=folder, capture_output=True, text=True, timeout=30)
        (folder / 'compile.stdout.txt').write_text(built.stdout)
        (folder / 'compile.stderr.txt').write_text(built.stderr)
        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        checked = subprocess.run([str(exe)], cwd=folder, capture_output=True, text=True, timeout=5)
        (folder / 'run.stdout.txt').write_text(checked.stdout)
        (folder / 'run.stderr.txt').write_text(checked.stderr)
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        self.assertEqual(checked.stdout.strip(), 'PASS 9 production caller lifecycle cases')

    def test_seed_reference_reaches_map_validation_without_demo_config(self):
        source = LOGIC.read_text()
        call = 'TheUnlockableCheckSpawner->runAfterMapLoad('
        self.assertEqual(source.count(call), 1)
        dispatch = source[source.index('// Seeded camps'):source.index(call)]
        self.assertIn('TheUnlockableCheckSpawner->isEnabled()', dispatch)
        self.assertIn('|| (TheArchipelagoState && TheArchipelagoState->hasSlotDataReference())', dispatch)

    def test_seeded_spawner_still_rejects_unverified_data_without_fallback(self):
        source = SPAWNER.read_text()
        start = source.index('void UnlockableCheckSpawner::runAfterMapLoad(')
        source = source[start:source.index('spawnUnitsForMap( leafName, config );', start)]
        rejected = source.index('!TheArchipelagoState->hasVerifiedSlotData()')
        selected = source.index('!buildSlotDataConfigForMap( leafName, seededConfig )')
        enabled = source.index('m_enabled = TRUE;')
        self.assertLess(rejected, selected)
        self.assertLess(selected, enabled)
        self.assertIn('return;', source[rejected:selected])
        self.assertIn('return;', source[selected:enabled])

    def test_state_updates_once_per_logic_tick_before_camp_updates(self):
        source = LOGIC.read_text()
        self.assertEqual(len(re.findall(r'TheArchipelagoState\s*->\s*update\s*\(', source)), 1)
        state = source.index('TheArchipelagoState->update();')
        clock = source.rfind('TheGameClient->setFrame(now);', 0, state)
        camp = source.index('TheUnlockableCheckSpawner->update();', state)
        scripts = source.index('TheScriptEngine->UPDATE();', camp)
        self.assertGreater(clock, 0)
        self.assertLess(clock, state)
        self.assertLess(state, camp)
        self.assertLess(camp, scripts)


if __name__ == '__main__':
    unittest.main()
