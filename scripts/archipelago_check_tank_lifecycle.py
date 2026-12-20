"""Run existing inert native lifecycle tests through strict owned console jobs."""
import argparse
import importlib
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from archipelago_build_foundry import REPO, read
from archipelago_integration_snapshot import sha
from archipelago_private_msvc import verify, process_environment
from archipelago_tank_slice_checks import worker, WORKER, check
from archipelago_verify_offline_path import write_new


def run(out, tools, slot):
    value=verify(tools);process_environment()
    if out.exists() or not out.is_relative_to((REPO/'build/archipelago').resolve()):
        raise ValueError('New integration output required')
    out.mkdir(parents=True,exist_ok=False)
    original=Path(value['sourceDirectory']);vc=original.parents[2]
    sdk=WORKER.parents[1]/'build/toolchains/windows-sdk-10.0.22621.1'
    inc=sdk/'microsoft.windows.sdk.cpp/c/Include/10.0.22621.0';lib=sdk/'microsoft.windows.sdk.cpp.x86/c'
    os.environ['INCLUDE']=';'.join(map(str,[vc/'include',inc/'ucrt',inc/'shared',inc/'um']))
    os.environ['LIB']=';'.join(map(str,[vc/'lib/x86',lib/'ucrt/x86',lib/'um/x86']))
    os.environ['PATH']=str(tools/'bin')+os.pathsep+os.environ['PATH']
    compiler=str(tools/'bin/cl.exe')
    for short,name in (('SELECTOR','selector'),('HANDOFF','handoff'),('SCORE','score'),
                       ('BOSS','boss'),('DISPATCH','dispatch'),('GUARD','guard')):
        os.environ['GENERALSAP_'+short+'_TEST_OUT']=str(out/name)
        os.environ['GENERALSAP_'+short+'_TEST_CL']=compiler
    os.environ['GENERALSAP_MISSION_TEST_OUT']=str(out/'victory')
    os.environ['GENERALSAP_GUARD_BEFORE']=str(REPO/'build/archipelago/tank-guard-fix-20261026-a/before/GeneralsMD/Code/GameEngine/Source/GameLogic/AI/AIGuard.cpp')
    sys.path.insert(0,str(REPO/'scripts/tests'))
    names=('test_native_mission_selection','test_native_general_handoff','test_native_score_return',
           'test_native_boss_admission','test_natural_mission_victory','test_tank_runtime_dispatch',
           'test_tank_guard_entry','test_foundry_camp_contract','test_foundry_camp_setup')
    modules=[importlib.import_module(n) for n in names]
    commands=[]
    def owned_run(command,**kwargs):
        # Existing tests expect CompletedProcess, including deliberate negative
        # controls. Every invocation still gets its own strict job/PE validation.
        output=out/('owned-'+str(len(commands)+1))
        result=worker().run(list(map(str,command)),cwd=str(kwargs.get('cwd',REPO)),output_dir=str(output),
            timeout_seconds=min(kwargs.get('timeout',60),90),log_limit=1024*1024)
        if (result['status']!='completed' or result['forced_termination'] or result['descendants_terminated']
                or not result['job_active_zero'] or not result['owners_closed']):
            raise RuntimeError('Lifecycle process qualification failed: '+str(output))
        commands.append({'receipt':str(output/'result.json'),'exitCode':result['native_exit_code']})
        stdout=(output/'stdout.log').read_text(errors='replace');stderr=(output/'stderr.log').read_text(errors='replace')
        return subprocess.CompletedProcess(command,result['native_exit_code'],stdout,stderr)
    suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromModule(m) for m in modules)
    with patch('subprocess.run',side_effect=owned_run):
        result=unittest.TextTestRunner(verbosity=1).run(suite)
    write_new(out/'lifecycle-report.json',{'tests':result.testsRun,'failures':len(result.failures),
        'errors':len(result.errors),'skipped':len(result.skipped),'commands':commands,
        'gameLaunched':False,'inertServicesOnly':True})
    if not result.wasSuccessful() or result.skipped:raise RuntimeError('Lifecycle tests did not fully pass')
    # Reuse the existing profile/assistance/leash/child contract fixture, adapting
    # its old first-Easy-camp assumptions to the unchanged first Medium Tank camp.
    source=REPO/'scripts/tests/foundry_native/SlotTests.cpp'
    text=source.read_text().replace('["air_force"]','["tank"]').replace('["hpMult"].numberValue = 3;','["hpMult"].numberValue = 999;')
    cpp=out/'profile.cpp';cpp.write_text(text,encoding='utf-8')
    from test_foundry_camp_setup import loadout_vectors
    write_new(out/'loadouts.json',loadout_vectors())
    check([compiler,'/nologo','/std:c++20','/EHsc','/Z7','/MD','/I'+str(REPO/'GeneralsMD/Code/GameEngine/Include'),
        cpp,'/Fo'+str(out/'profile.obj'),'/Fe'+str(out/'profile.exe')],out/'profile-compile',60)
    check([out/'profile.exe',slot,out/'loadouts.json','6'],out/'profile-test',30)
    print('Existing mission selection, general handoff, victory/score return, guard lifecycle and camp profile contracts passed with inert services.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('out','tools','slot'):p.add_argument('--'+name,required=True,type=Path)
    a=p.parse_args();run(a.out.resolve(),a.tools.resolve(),a.slot.resolve())
