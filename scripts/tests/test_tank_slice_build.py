"""Build gating is tested without invoking a compiler or any game services."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
import json
from pathlib import Path
import tempfile
import shutil
import subprocess
import unittest
from unittest.mock import patch
from archipelago_tank_slice_build import require_qualification, build, verify_lock, stage_bridge_sources, proposal_map_source, source_lock
from archipelago_integration_snapshot import sha


class TankSliceBuildTests(unittest.TestCase):
    def test_candidate_powershell_parses_without_execution(self):
        from archipelago_build_foundry import REPO
        path=(REPO/'scripts/build_foundry_candidate.ps1').as_posix()
        script=('$errors=$null;$tokens=$null;[System.Management.Automation.Language.Parser]::ParseFile('
            f'"{path}",[ref]$tokens,[ref]$errors)|Out-Null;'
            'if($errors.Count){$errors|Out-String|Write-Output;exit 1}')
        result=subprocess.run(['C:/Program Files/PowerShell/7/pwsh.exe','-NoProfile','-NonInteractive',
            '-Command',script],capture_output=True,text=True,timeout=30)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def test_component_rejects_incomplete_logs_without_changing_cleanup(self):
        from archipelago_tank_slice_checks import check
        from types import SimpleNamespace
        ok={'status':'completed','native_exit_code':0,'job_active_zero':True,'owners_closed':True,
            'streams':[{'overflow':False}]}
        with patch('archipelago_tank_slice_checks.worker') as worker:
            worker.return_value=SimpleNamespace(run=lambda *a,**k:{**ok,'streams':[{'overflow':True}]})
            with self.assertRaises(RuntimeError):check(['console-test'],Path('unused'),10,log_limit=4096)
            calls=[]
            worker.return_value=SimpleNamespace(run=lambda *a,**k:(calls.append(k) or ok))
            self.assertEqual(check(['console-test'],Path('unused'),10,log_limit=4096),ok)
            self.assertEqual(calls[0]['log_limit'],4096)
            self.assertEqual(calls[0]['timeout_seconds'],10)

    def test_source_lock_includes_reward_headers_ap_rules_and_templates(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            names=('GeneralsMD/Code/GameEngine/Include/GameLogic/APSharedCatalog.h',
                   'vendor/archipelago/overlay/worlds/generalszh/reward_pool.py',
                   'Data/Archipelago/options_schema.yaml','Dependencies/Utility/CMakeLists.txt',
                   'scripts/tests/native_money_opening.cpp.in','Core/Libraries/Source/BrowserDispatch.idl')
            for name in names:
                path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text('source')
            (root/'CMakeLists.txt').write_text('source')
            (root/'scripts/build_foundry_candidate.ps1').write_text('source')
            with patch('archipelago_tank_slice_build.REPO',root):pins=source_lock()
            self.assertTrue(all(str(root/name) in pins for name in names))
            for name in names:
                path=root/name;path.write_text('changed')
                with self.assertRaises(ValueError):verify_lock(pins)
                path.write_text('source')

    def test_offline_lzhl_uses_local_sources_and_cannot_fall_back_to_download(self):
        from archipelago_build_foundry import REPO
        cmake=shutil.which('cmake')
        self.assertIsNotNone(cmake,'Existing console CMake required')
        module=REPO/'cmake/lzhl.cmake'
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);project=root/'project';project.mkdir();local=root/'local';local.mkdir()
            for name in ('_huff.h','_lz.h','_lzhl.h','Huff.cpp','Lz.cpp','Lzhl.cpp','lzhl.h'):
                (local/name).write_text('// inert source')
            # No compiler detection, network, build or target execution. Any
            # population call is a hard failure, even with a supplied directory.
            (project/'CMakeLists.txt').write_text('cmake_minimum_required(VERSION 3.25)\n'
                'project(OfflineLzhl NONE)\nfunction(FetchContent_Populate)\n'
                'message(FATAL_ERROR "Forbidden population")\nendfunction()\n'
                'function(add_library)\nendfunction()\nfunction(target_sources)\nendfunction()\n'
                'function(target_include_directories)\nendfunction()\n'
                f'include("{module.as_posix()}")\n'
                'file(WRITE "${CMAKE_BINARY_DIR}/source.txt" "${LZHL_DIR}")\n')
            def configure(name,*args):
                return subprocess.run([cmake,'-S',str(project),'-B',str(root/name),'-G','Ninja',
                    '-DFETCHCONTENT_FULLY_DISCONNECTED=ON',*args],capture_output=True,text=True,timeout=30)
            good=configure('good','-DFETCHCONTENT_SOURCE_DIR_LZHL='+str(local))
            self.assertEqual(good.returncode,0,good.stdout+good.stderr)
            self.assertEqual(Path((root/'good/source.txt').read_text()),local)
            absent=configure('absent')
            self.assertNotEqual(absent.returncode,0)
            self.assertIn('Offline LZHL requires',absent.stdout+absent.stderr)
            self.assertNotIn('Forbidden population',absent.stdout+absent.stderr)
            (local/'Lzhl.cpp').unlink()
            incomplete=configure('incomplete','-DFETCHCONTENT_SOURCE_DIR_LZHL='+str(local))
            self.assertNotEqual(incomplete.returncode,0)
            self.assertIn('Incomplete local LZHL source',incomplete.stdout+incomplete.stderr)

    def test_offline_missing_zlib_cannot_download_fallback(self):
        from archipelago_build_foundry import REPO
        cmake=shutil.which('cmake');self.assertIsNotNone(cmake)
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);script=root/'guard.cmake'
            script.write_text('set(FETCHCONTENT_FULLY_DISCONNECTED ON)\n'
                'function(FetchContent_Populate)\nmessage(FATAL_ERROR "Forbidden population")\nendfunction()\n'
                f'include("{(REPO/"cmake/zlib.cmake").as_posix()}")\n')
            result=subprocess.run([cmake,'-P',str(script)],capture_output=True,text=True,timeout=30)
            self.assertNotEqual(result.returncode,0)
            self.assertIn('Offline ZLIB requires',result.stdout+result.stderr)
            self.assertNotIn('Forbidden population',result.stdout+result.stderr)

    def test_packaging_uses_surveyed_map_bytes_and_rejects_drift_or_wrong_map(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);path=root/'GC_TankGeneral.map';path.write_bytes(b'surveyed map')
            survey=root/'placement-survey.json'
            survey.write_text(json.dumps({'inputHashes':{str(path):sha(path)}}))
            self.assertEqual(proposal_map_source(root),path)
            path.write_bytes(b'changed')
            with self.assertRaises(ValueError):proposal_map_source(root)
            other=root/'GC_ChinaBoss.map';other.write_bytes(b'not Tank')
            survey.write_text(json.dumps({'inputHashes':{str(other):sha(other)}}))
            with self.assertRaises(ValueError):proposal_map_source(root)

    def test_bridge_staging_excludes_old_generated_sources_without_deleting_them(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);source=root/'source';source.mkdir()
            (source/'GeneralsAPBridge.csproj').write_text('<Project/>')
            (source/'Program.cs').write_text('actual source')
            (source/'obj').mkdir();old=source/'obj/AssemblyInfo.cs';old.write_text('old generated source')
            dest=root/'staged';pins=stage_bridge_sources(source,dest)
            self.assertEqual(set(p.name for p in dest.iterdir()),{'GeneralsAPBridge.csproj','Program.cs'})
            self.assertEqual(len(pins),2);self.assertEqual(old.read_text(),'old generated source')
            with self.assertRaises(FileExistsError):stage_bridge_sources(source,dest)

    def test_failed_or_stale_component_cannot_reserve_candidate(self):
        with tempfile.TemporaryDirectory() as root:
            root=Path(root);source=root/'source.h';source.write_text('original')
            checks=root/'checks';checks.mkdir()
            pins={str(source):sha(source)}
            (checks/'compile-plan.json').write_text(json.dumps({'sourceHashes':pins}))
            ok={'status':'completed','native_exit_code':0,'forced_termination':False,
                'descendants_terminated':False,'owners_closed':True,'job_active_zero':True}
            for name in ('compile','tests'):
                (checks/name).mkdir();(checks/name/'result.json').write_text(json.dumps(ok))
            require_qualification(checks)
            for bad in ({'status':'incomplete'},{'native_exit_code':1},{'forced_termination':True},
                        {'descendants_terminated':True},{'owners_closed':False},{'job_active_zero':False}):
                (checks/'compile/result.json').write_text(json.dumps({**ok,**bad}))
                out=root/'must-not-exist'
                with patch('archipelago_tank_slice_build.check') as worker:
                    with self.assertRaises(ValueError):build(out,root,root,checks)
                    worker.assert_not_called()
                self.assertFalse(out.exists())
            (checks/'compile/result.json').write_text(json.dumps(ok))
            source.write_text('changed')
            with self.assertRaises(ValueError):require_qualification(checks)
            source.unlink()
            with self.assertRaises(ValueError):verify_lock(pins)


if __name__=='__main__':unittest.main()
