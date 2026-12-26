"""Game-free extraction and saved-team identity/cleanup regression tests."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from pathlib import Path
import unittest
from test_native_boss_admission import function

ROOT=Path(__file__).resolve().parents[2]
TEAM=ROOT/'GeneralsMD/Code/GameEngine/Source/Common/RTS/Team.cpp'
UPDATE=ROOT/'GeneralsMD/Code/GameEngine/Source/GameLogic/Object/Update/UpdateModule.cpp'
SPAWNER=ROOT/'GeneralsMD/Code/GameEngine/Source/GameLogic/UnlockableCheckSpawner.cpp'
LOGIC=ROOT/'GeneralsMD/Code/GameEngine/Source/GameLogic/System/GameLogic.cpp'

def native_fixture(team=None, update=None, prototype=None):
    team=TEAM.read_text() if team is None else team
    update=UPDATE.read_text() if update is None else update
    template=Path(__file__).with_name('native_tank_object_restore.cpp.in').read_text()
    for token,source,signature in (
        ('INIT',team,'void TeamFactory::initTeam('),
        ('CREATE',team,'Team *TeamFactory::createTeamOnPrototype('),
        ('PROTOTYPE',team if prototype is None else prototype,'void TeamPrototype::xfer('),
        ('UPDATE',update,'void UpdateModule::xfer('),
        ('ERASE',LOGIC.read_text(),'void GameLogic::eraseSleepyUpdate(')):
        template=template.replace('/* '+token+' */',function(source,signature))
    return template

class ObjectRestoreTests(unittest.TestCase):
    def test_saved_camps_prepare_no_live_singletons(self):
        code=function(SPAWNER.read_text(),'void UnlockableCheckSpawner::prepareCampTeams(')
        self.assertIn('if ( loadingSaveGame )',code)
        self.assertIn('TRUE, &dict, FALSE',code)
        self.assertIn('findTeamPrototype( name )',code)
    def test_ordinary_team_creation_defaults_unchanged(self):
        code=function(TEAM.read_text(),'void TeamFactory::initTeam(')
        self.assertIn('if (isSingleton && createSingleton)',code)
        self.assertIn('Bool createSingleton = TRUE',
            (ROOT/'GeneralsMD/Code/GameEngine/Include/Common/Team.h').read_text())
    def test_no_reset_of_registered_index_during_snapshot(self):
        code=function(UPDATE.read_text(),'void UpdateModule::xfer(')
        self.assertNotIn('m_indexInLogic = -1',code)
        post=function(LOGIC.read_text(),'void GameLogic::loadPostProcess(')
        self.assertIn('friend_setIndexInLogic(-1)',post)
        self.assertIn('remakeSleepyUpdate()',post)
    def test_cross_prototype_identity_rejected(self):
        code=function(TEAM.read_text(),'void TeamPrototype::xfer(')
        self.assertIn('teamInstance->getPrototype() != this',code)
        self.assertLess(code.index('teamInstance->getPrototype() != this'),code.index('teamInstance->setID('))
    def test_extracts_real_functions(self):
        code=native_fixture()
        for name in ('INIT','CREATE','PROTOTYPE','UPDATE','ERASE'):
            self.assertNotIn('/* '+name+' */',code)

if __name__=='__main__':unittest.main()
