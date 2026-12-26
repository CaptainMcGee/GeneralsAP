"""Focused parser/state/startup checks. No game, GUI, network or implicit build."""
from pathlib import Path
import os
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / 'GeneralsMD/Code/GameEngine/Source/GameLogic/ArchipelagoState.cpp'
LOGIC = ROOT / 'GeneralsMD/Code/GameEngine/Source/GameLogic/System/GameLogic.cpp'


def function(source, signature):
    start = source.index(signature)
    opening = source.index('{', start)
    depth = 1
    at = opening + 1
    # Extract these known functions only; braces in their strings/comments are balanced.
    while depth:
        depth += (source[at] == '{') - (source[at] == '}')
        at += 1
    return source[start:at]


class NativeBossAdmissionTests(unittest.TestCase):
    def test_admission_precedes_all_map_loading(self):
        logic_text = LOGIC.read_text()
        sig = 'void GameLogic::tryStartNewGame(' if 'void GameLogic::tryStartNewGame(' in logic_text else 'void GameLogic::startNewGame('
        source = function(logic_text, sig)
        gate = source.index('canEnterChallengeMap(admissionMap)')
        for later in ('m_frame = 0;', 'setLoadingMap( TRUE );', 'loadMapINI(', 'TheTerrainLogic->loadMap('):
            self.assertLess(gate, source.index(later))
        self.assertIn('TheGameState->getPristineMapName()', source[:gate])
        self.assertIn('throw SC_INVALID_DATA', source)
        self.assertIn('clearGameData(FALSE)', source)

    def test_ownership_lifecycle_and_admission_order(self):
        source = STATE.read_text()
        save = function(source, 'Bool ArchipelagoState::saveToFile(')
        load = function(source, 'void ArchipelagoState::loadFromFile(')
        incoming = function(source, 'void ArchipelagoState::importBridgeState(')
        reset = function(source, 'void ArchipelagoState::wipeProgress(')
        self.assertIn('writeStringArray(file, "receivedVictoryMedals", m_receivedVictoryMedals, TRUE);', save)
        self.assertLess(load.index('loadSave('), load.index('readVictoryMedals('))
        self.assertLess(load.index('readVictoryMedals('), load.index('m_receivedVictoryMedals.swap(medals)'))
        self.assertIn('m_receivedVictoryMedals.clear();', reset)
        merge = incoming.index('m_receivedVictoryMedals.insert(*it)')
        for earlier in ('parseInbound(', 'admitIdentity(', 'admitSeedStarters(', 'refreshSlotDataFromInbound(', 'm_slotDataReferencePresent && m_slotDataLoadFailed'):
            self.assertLess(incoming.index(earlier), merge)
        self.assertLess(merge, incoming.index('saveToFile()'))
        self.assertIn('!m_receivedVictoryMedals.empty()', function(source, 'Bool ArchipelagoState::hasUnboundProgress('))
        admission = function(source, 'Bool ArchipelagoState::canEnterChallengeMap(')
        self.assertNotIn('isCheckComplete', admission)
        self.assertNotIn('markRuntimeCheckComplete', admission)

    def test_compiled_changed_paths(self):
        output = os.environ.get('GENERALSAP_BOSS_TEST_OUT')
        compiler = os.environ.get('GENERALSAP_BOSS_TEST_CL')
        if not output or not compiler:
            self.skipTest('Explicit existing compiler and NEW isolated output required')
        folder = Path(output).resolve()
        self.assertTrue(folder.is_relative_to(ROOT / 'build/archipelago'))
        folder.mkdir(exist_ok=False)
        state = STATE.read_text()
        fixture = Path(__file__).with_name('native_boss_admission.cpp.in').read_text()
        fixture = fixture.replace('/* STATE_ADMISSION */', function(state, 'Bool ArchipelagoState::canEnterChallengeMap('))
        incoming = function(state, 'void ArchipelagoState::importBridgeState(')
        start = incoming.index('for (std::set<AsciiString>::const_iterator it = medals.begin();')
        end = incoming.index(';', incoming.index('m_receivedVictoryMedals.insert(*it)', start)) + 1
        fixture = fixture.replace('/* MEDAL_MERGE */', incoming[start:end])
        logic_text = LOGIC.read_text()
        sig = 'void GameLogic::tryStartNewGame(' if 'void GameLogic::tryStartNewGame(' in logic_text else 'void GameLogic::startNewGame('
        startup = function(logic_text, sig)
        start = startup.index('const AsciiString admissionMap')
        end = startup.index('#ifdef DUMP_PERF_STATS', start)
        fixture = fixture.replace('/* STARTUP_ADMISSION */', startup[start:end])
        cpp, exe = folder / 'boss.cpp', folder / 'boss.exe'
        cpp.write_text(fixture, encoding='ascii')
        built = subprocess.run([compiler, '/nologo', '/EHsc', '/std:c++17', '/W3', '/I' + str(ROOT / 'GeneralsMD/Code/GameEngine/Include'),
            str(cpp), '/Fo' + str(folder / 'boss.obj'), '/Fe' + str(exe), '/link', '/SUBSYSTEM:CONSOLE'],
            cwd=folder, capture_output=True, text=True, timeout=30)
        (folder / 'compile.stdout.txt').write_text(built.stdout)
        (folder / 'compile.stderr.txt').write_text(built.stderr)
        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        checked = subprocess.run([str(exe), str(folder / 'state-fixture.json')], cwd=folder, capture_output=True, text=True, timeout=5)
        (folder / 'run.stdout.txt').write_text(checked.stdout)
        (folder / 'run.stderr.txt').write_text(checked.stderr)
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        self.assertRegex(checked.stdout.strip(), r'^PASS [1-9][0-9]+ native medal/admission assertions$')


if __name__ == '__main__':
    unittest.main()
