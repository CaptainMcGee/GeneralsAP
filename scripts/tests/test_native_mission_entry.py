"""Headless extracted native entry contract through the existing owned worker."""
from pathlib import Path
import importlib.util
import hashlib
import json
import os
import sys
import unittest

_THIS_DIR = str(Path(__file__).resolve().parent)
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from test_native_boss_admission import function

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / 'GeneralsMD/Code/GameEngine/Source/GameLogic/ArchipelagoState.cpp'
_PICKER_CORE = ROOT / 'Core/GameEngine/Source/GameClient/GUI/GUICallbacks/Menus/ChallengeMenu.cpp'
PICKER_PATH = _PICKER_CORE if _PICKER_CORE.is_file() else (ROOT / 'GeneralsMD/Code/GameEngine/Source/GameClient/GUI/GUICallbacks/Menus/ChallengeMenu.cpp')


class NativeMissionEntryTests(unittest.TestCase):
    def test_production_sources_compile(self):
        if os.environ.get('GENERALSAP_ENTRY_SOURCE_CHECK') != '1':
            self.skipTest('Explicit production compile requested separately')
        folder=Path(os.environ['GENERALSAP_ENTRY_TEST_OUT']).resolve() / 'production'
        self.assertTrue(folder.is_relative_to(Path('C:/Users/Matt/Documents/Codex/2026-11-01/task-5/checks').resolve()))
        folder.mkdir(parents=True,exist_ok=False)
        sys.path.insert(0,str(ROOT / 'scripts'))
        from archipelago_private_msvc import verify,process_environment
        from archipelago_tank_slice_checks import worker
        compiler=Path(os.environ['GENERALSAP_ENTRY_TEST_CL']).resolve()
        private=verify(compiler.parent.parent);process_environment()
        prior=json.loads((ROOT / 'build/archipelago/ap-promotions-parser-20261026-a/plan.json').read_text())
        installed=Path(prior['compiler']['path']);self.assertEqual(Path(private['sourceDirectory']),installed.parent)
        for path,digest in prior['pins'].items():
            if '/toolchains/' in path.replace('\\','/'):
                self.assertEqual(hashlib.sha256(Path(path).read_bytes()).hexdigest(),digest,path)
        vc=installed.parents[3]
        sdk=ROOT.parent.parent / '46e5/GeneralsAP/build/toolchains/windows-sdk-10.0.22621.1'
        inc=sdk / 'microsoft.windows.sdk.cpp/c/Include/10.0.22621.0'
        lib=sdk / 'microsoft.windows.sdk.cpp.x86/c'
        os.environ['INCLUDE']=';'.join(map(str,(vc/'include',vc/'atlmfc/include',inc/'ucrt',inc/'shared',inc/'um')))
        os.environ['LIB']=';'.join(map(str,(vc/'lib/x86',lib/'ucrt/x86',lib/'um/x86')))
        flags=[s for s in prior['command'][1:] if not s.lower().startswith(('/fo','/fd')) and not s.lower().endswith('.cpp')]
        for relative in ('GameLogic/ArchipelagoState.cpp','GameLogic/ArchipelagoSlotData.cpp','GameLogic/System/GameLogic.cpp','GameClient/GUI/GUICallbacks/Menus/ChallengeMenu.cpp'):
            source=ROOT / 'GeneralsMD/Code/GameEngine/Source' / relative
            result=worker().run(list(map(str,[compiler,*flags,source,'/Fo'+str(folder/(source.stem+'.obj')),'/Fd'+str(folder/(source.stem+'.pdb'))])),
                cwd=str(ROOT),output_dir=str(folder/source.stem),timeout_seconds=60,log_limit=524288)
            self.assertEqual((result['status'],result['native_exit_code']),('completed',0),json.dumps(result))

    def test_native_wiring(self):
        source = STATE.read_text()
        self.assertIn('APMissionEntry::write(file, m_missionEntryPolicy)', function(source, 'Bool ArchipelagoState::saveToFile('))
        self.assertIn('m_receivedMissionEntries.swap(missionEntries)', function(source, 'void ArchipelagoState::loadFromFile('))
        incoming = function(source, 'void ArchipelagoState::importBridgeState(')
        self.assertLess(incoming.index('admitIdentity('), incoming.index('m_missionEntryPolicy=entryPolicy'))
        self.assertLess(incoming.index('entryPolicy==m_slotData.getMissionEntryPolicy()'), incoming.index('m_missionEntryPolicy=entryPolicy'))
        self.assertIn('entryPolicy.enabled()?starters:generals', incoming)
        picker = PICKER_PATH.read_text()
        self.assertIn('canEnterChallengeMapAsGeneral(selected->mapLeafName,general)', function(picker, 'static const Mission* findAPChallengeMission('))
        self.assertIn('findAPChallengeMission(i)', function(picker, 'void ChallengeMenuUpdate('))
        logic = (ROOT / 'GeneralsMD/Code/GameEngine/Source/GameLogic/System/GameLogic.cpp').read_text()
        sig = 'void GameLogic::tryStartNewGame(' if 'void GameLogic::tryStartNewGame(' in logic else 'void GameLogic::startNewGame('
        startup = function(logic, sig)
        self.assertLess(startup.index('canEnterChallengeMapAsGeneral('), startup.index('m_frame = 0;'))
        for signature in ('Bool ArchipelagoState::canEnterChallengeMapAsGeneral(', 'Bool ArchipelagoState::canEnterChallengeMap('):
            admission = function(source, signature)
            for forbidden in ('markRuntimeCheckComplete', 'isCheckComplete', 'mission_hold', 'mission_win'):
                self.assertNotIn(forbidden, admission)

    def test_compiled_entry_paths(self):
        output = os.environ.get('GENERALSAP_ENTRY_TEST_OUT')
        compiler = os.environ.get('GENERALSAP_ENTRY_TEST_CL')
        if not output or not compiler:
            self.skipTest('Explicit existing compiler and new isolated evidence output required')
        folder = Path(output).resolve()
        evidence = Path('C:/Users/Matt/Documents/Codex/2026-11-01/task-5/checks').resolve()
        self.assertTrue(folder.is_relative_to(evidence))
        folder.mkdir(exist_ok=False)
        sys.path.insert(0,str(ROOT / 'scripts'))
        import archipelago_private_msvc
        archipelago_private_msvc.verify(Path(compiler).resolve().parent.parent)
        archipelago_private_msvc.process_environment()
        worker = ROOT.parent.parent / '46e5/GeneralsAP/scripts/combat_lab_console_worker.py'
        spec = importlib.util.spec_from_file_location('owned_console', worker)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        source = STATE.read_text()
        fixture = Path(__file__).with_name('native_mission_entry.cpp.in').read_text()
        fixture=fixture.replace('/* REWARD_GENERAL_QUERY */',function((ROOT / 'GeneralsMD/Code/GameEngine/Include/GameLogic/ArchipelagoState.h').read_text(),'const std::set<Int>& getRewardGenerals('))
        fixture = fixture.replace('/* NATIVE_ADMISSION */', '\n'.join(function(source, signature) for signature in (
            'const ArchipelagoSlotData* ArchipelagoState::getMissionSelectionSlotData(',
            'Bool ArchipelagoState::canEnterChallengeMap(', 'Bool ArchipelagoState::canEnterChallengeMapAsGeneral(')))
        startup = function((ROOT / 'GeneralsMD/Code/GameEngine/Source/GameLogic/System/GameLogic.cpp').read_text(), 'void GameLogic::startNewGame(')
        fixture = fixture.replace('/* STARTUP_ADMISSION */',startup[startup.index('const AsciiString admissionMap'):startup.index('#ifdef DUMP_PERF_STATS')])
        cpp, exe = folder / 'entry.cpp', folder / 'entry.exe'
        cpp.write_text(fixture, encoding='ascii')
        profile_flags=[]
        if os.environ.get('GENERALSAP_ENTRY_INBOUND'):
            inbound=json.loads(Path(os.environ['GENERALSAP_ENTRY_INBOUND']).read_text())
            slot_path=Path(inbound['slotDataPath'])
            if not slot_path.is_absolute():slot_path=Path(os.environ['GENERALSAP_ENTRY_INBOUND']).parent/slot_path
            slot=json.loads(slot_path.read_text())
            profile=json.dumps(slot['combatProfile'],sort_keys=True,separators=(',',':'),allow_nan=False)
            self.assertEqual(hashlib.sha256(profile.encode()).hexdigest(),slot['combatProfileHash'])
            selected=folder/'selected-profile/GameLogic';selected.mkdir(parents=True)
            (selected/'FoundryCombatProfile.h').write_text('#pragma once\nnamespace FoundryCombatProfile {\nstatic const char* const Hash="'+slot['combatProfileHash']+'";\nstatic const char* const Json=\n'+
                '\n'.join('R"foundry('+profile[i:i+6000]+')foundry"' for i in range(0,len(profile),6000))+';\n}\n',encoding='ascii')
            profile_flags=['/I'+str(selected.parent)]
            shared=json.loads((ROOT/'Data/Archipelago/contracts/foundry_combat_profile.json').read_text())
            self.assertNotEqual(shared['combatProfileHash'],slot['combatProfileHash'])
            mismatch=dict(slot,combatProfile=shared['profile'],combatProfileHash=shared['combatProfileHash'])
            (folder/'genuine-mismatch-slot.json').write_text(json.dumps(mismatch,sort_keys=True),encoding='utf-8')
        built = module.run([compiler, '/nologo', '/EHsc', '/std:c++17', '/W3', '/Z7',
            *profile_flags,'/I' + str(ROOT / 'GeneralsMD/Code/GameEngine/Include'), str(cpp),
            '/Fo' + str(folder / 'entry.obj'), '/Fe' + str(exe), '/link', '/SUBSYSTEM:CONSOLE', '/INCREMENTAL:NO', '/DEBUG:NONE'],
            cwd=str(folder), output_dir=folder / 'compile', timeout_seconds=45, log_limit=262144)
        self.assertEqual((built['status'], built['native_exit_code']), ('completed', 0), json.dumps(built))
        command = [str(exe)]
        if os.environ.get('GENERALSAP_ENTRY_INBOUND'):
            command.append(os.environ['GENERALSAP_ENTRY_INBOUND'])
            command.append(str(folder/'genuine-mismatch-slot.json'))
        checked = module.run(command, cwd=str(folder), output_dir=folder / 'run', timeout_seconds=10, log_limit=65536)
        self.assertEqual((checked['status'], checked['native_exit_code']), ('completed', 0), json.dumps(checked))
        if os.environ.get('GENERALSAP_ENTRY_INBOUND'):
            from archipelago_check_tank_progress import connected_source
            connected,_=connected_source()
            cpp=folder/'connected.cpp';exe=folder/'connected.exe';cpp.write_text(connected,encoding='utf-8')
            built=module.run([compiler,'/nologo','/EHsc','/std:c++20','/I'+str(ROOT/'GeneralsMD/Code/GameEngine/Include'),str(cpp),
                '/Fo'+str(folder/'connected.obj'),'/Fe'+str(exe),'/link','/SUBSYSTEM:CONSOLE','/INCREMENTAL:NO'],
                cwd=str(folder),output_dir=folder/'connected-compile',timeout_seconds=45,log_limit=262144)
            self.assertEqual((built['status'],built['native_exit_code']),('completed',0),json.dumps(built))
            checked=module.run([str(exe),'--entry-save',os.environ['GENERALSAP_ENTRY_INBOUND'],str(folder/'connected-data')],
                cwd=str(folder),output_dir=folder/'connected-run',timeout_seconds=10,log_limit=65536)
            self.assertEqual((checked['status'],checked['native_exit_code']),('completed',0),json.dumps(checked))


if __name__ == '__main__':
    unittest.main()
