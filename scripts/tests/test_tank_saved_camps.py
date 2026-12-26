"""Extract real camp restore decisions into inert native tests; never load a game."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from pathlib import Path
import unittest
from test_native_boss_admission import function

ROOT = Path(__file__).resolve().parents[2]
SPAWNER = ROOT/'GeneralsMD/Code/GameEngine/Source/GameLogic/UnlockableCheckSpawner.cpp'
STATE = ROOT/'GeneralsMD/Code/GameEngine/Source/Common/System/SaveGame/GameState.cpp'
TEAM = ROOT/'GeneralsMD/Code/GameEngine/Source/Common/RTS/Team.cpp'


def native_fixture():
    source = SPAWNER.read_text()
    fixture = Path(__file__).with_name('native_tank_saved_camps.cpp.in').read_text()
    for token, signature in (
        ('PREPARE', 'void UnlockableCheckSpawner::prepareCampTeams('),
        ('FINISH', 'void UnlockableCheckSpawner::finishSaveGameLoad('),
        ('CREATE', 'Team* UnlockableCheckSpawner::getOrCreateClusterTeam(')):
        fixture = fixture.replace('/* '+token+' */', function(source, signature))
    guard = function(TEAM.read_text(), 'if( prototypeCount != m_prototypes.size() )')
    return fixture.replace('/* COUNT_GUARD */', guard)


class SavedCampTests(unittest.TestCase):
    def test_teams_precede_load_return_and_spawning(self):
        code = function(SPAWNER.read_text(), 'void UnlockableCheckSpawner::runAfterMapLoad(')
        start = code.index('prepareCampTeams( config, loadingSaveGame );')
        self.assertLess(start, code.index('if ( loadingSaveGame )', start))
        self.assertLess(start, code.index('spawnUnitsForMap('))
        self.assertNotIn('rebuildRuntimeStateFromLoadedObjects(', code)

    def test_reconnect_follows_all_native_snapshot_postprocessing(self):
        code = function(STATE.read_text(), 'void GameState::gameStatePostProcessLoad()')
        self.assertLess(code.index('snapshot->loadPostProcess();'), code.index('finishSaveGameLoad();'))
        self.assertLess(code.index('ThePartitionManager->update();'), code.index('finishSaveGameLoad();'))
        load = function(STATE.read_text(), 'SaveCode GameState::loadGame(')
        self.assertIn('if ( !error )\n\t\t\tgameStatePostProcessLoad();', load)

    def test_restore_does_not_respawn_or_modify_saved_combat_state(self):
        code = function(SPAWNER.read_text(), 'void UnlockableCheckSpawner::finishSaveGameLoad(')
        for forbidden in ('spawnUnitsForMap', 'reset(', 'apply(', 'giveUpgrade', 'aiGuard', 'setHealth'):
            self.assertNotIn(forbidden, code)
        self.assertIn('rebuildRuntimeStateFromLoadedObjects( m_currentMapConfig )', code)

    def test_block_failure_is_logged_without_weakening_validation(self):
        self.assertIn('Failed loading block', STATE.read_text())
        guard = function(TEAM.read_text(), 'if( prototypeCount != m_prototypes.size() )')
        self.assertIn('throw SC_INVALID_DATA;', guard)
        self.assertNotIn('/* PREPARE */', native_fixture())


if __name__ == '__main__':
    unittest.main()
