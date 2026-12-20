"""Bounded, audio-free console qualification. Never install, launch, or simulate."""
import argparse
import json
import os
from pathlib import Path
import re
import sys
import ctypes
from ctypes import wintypes

from archipelago_build_foundry import REPO, read, load_compiler
from archipelago_tank_slice_checks import check, WORKER
from archipelago_verify_offline_path import write_new
from archipelago_integration_snapshot import sha
from archipelago_tank_slice_build import source_lock,verify_lock


def run(out):
    if out.exists() or not out.is_relative_to((REPO/'build/archipelago').resolve()):raise ValueError('Fresh isolated output required')
    out.mkdir(parents=True)
    pins=source_lock()
    prior=REPO/'build/archipelago/a9p-20261109/native'
    for path in [prior/'compile_commands.json',*(prior/'foundry-contract').rglob('*.h')]:
        pins[str(path.resolve())]=sha(path)
    write_new(out/'source-lock.json',pins)
    os.environ.update(PYTHONDONTWRITEBYTECODE='1',PYTHONPATH='scripts/tests;scripts;build/archipelago/archipelago-worktree',
        DOTNET_CLI_TELEMETRY_OPTOUT='1',DOTNET_SKIP_FIRST_TIME_EXPERIENCE='1',DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE='1',MSBUILDDISABLENODEREUSE='1')
    check([sys.executable,'-m','unittest','test_starting_reinforcements','test_mission_readiness','test_mission_readiness_v2',
           'test_roster_scopes','test_optional_promotions','test_individual_units','test_shared_units_cash','test_permanent_rewards','-q'],out/'python',120)
    load_compiler();sys.path.insert(0,str(REPO/'scripts/tests'))
    from roster_fixtures import slot
    from _foundry_offline.reinforcements import policy,MODEL
    fixtures=out/'fixtures';fixtures.mkdir()
    for roster in ('all_nine','one_per_faction'):
        for units in ('grouped','grouped_per_general','individual_shared','individual_general'):
            for upgrades in ('shared','per_general'):
                s=slot(units,upgrades,roster);s['reinforcementPolicy']=policy(s['starterGenerals']);s['logicModel']=MODEL
                write_new(fixtures/f'slot-{roster}-{units}-{upgrades}.json',s)
    dotnet=Path('C:/Program Files/dotnet/dotnet.exe');managed=out/'managed';managed.mkdir();feed=managed/'feed';feed.mkdir()
    project=REPO/'scripts/tests/reinforcement_bridge/Tests.csproj'
    flags=['-p:BaseIntermediateOutputPath='+str(managed/'obj')+'/', '-p:UseSharedCompilation=false',
           '-p:MSBuildEnableWorkloadResolver=false','-nodeReuse:false']
    check([dotnet,'restore',project,'--source',feed,'--disable-parallel',*flags],managed/'restore',120)
    check([dotnet,'build',project,'--no-restore','-c','Release','-o',managed/'bin',*flags],managed/'build',120)
    check([dotnet,managed/'bin/Tests.dll',fixtures],managed/'tests',120)
    legacy=out/'legacy-bridge';legacy.mkdir()
    project=REPO/'scripts/tests/bridge_receipts/BridgeReceiptTests.csproj'
    flags=['-p:BaseIntermediateOutputPath='+str(legacy/'obj')+'/', '-p:UseSharedCompilation=false',
           '-p:MSBuildEnableWorkloadResolver=false','-nodeReuse:false']
    check([dotnet,'restore',project,'--source',feed,'--disable-parallel',*flags],legacy/'restore',120)
    check([dotnet,'build',project,'--no-restore','-c','Release','-o',legacy/'bin',*flags],legacy/'build',120)
    check([dotnet,legacy/'bin/BridgeReceiptTests.dll'],legacy/'tests',120)
    from archipelago_private_msvc import verify,process_environment
    toolchain=REPO/'build/archipelago/tank-slice-resume-20261026-a/private-msvc'
    private=verify(toolchain);process_environment()
    vc=Path(private['sourceDirectory']).parents[2]
    sdk=WORKER.parents[1]/'build/toolchains/windows-sdk-10.0.22621.1'
    include=sdk/'microsoft.windows.sdk.cpp/c/Include/10.0.22621.0';lib=sdk/'microsoft.windows.sdk.cpp.x86/c'
    os.environ['INCLUDE']=';'.join(map(str,[vc/'include',include/'ucrt',include/'shared',include/'um']))
    os.environ['LIB']=';'.join(map(str,[vc/'lib/x86',lib/'ucrt/x86',lib/'um/x86']))
    os.environ['PATH']=str(toolchain/'bin')+os.pathsep+os.environ['PATH']
    if os.environ.get('CL') or os.environ.get('_CL_'):raise ValueError('Unexpected injected compiler flags')
    native=out/'native';native.mkdir()
    write_new(native/'compile-plan.json',{'sourceHashes':pins,'gameLaunched':False,'installed':False})
    check([toolchain/'bin/cl.exe','/nologo','/std:c++20','/EHsc','/MD','/D_CRT_SECURE_NO_WARNINGS',
        '/I'+str(REPO/'GeneralsMD/Code/GameEngine/Include'),REPO/'scripts/tests/native_starting_reinforcements.cpp',
        '/Fe'+str(native/'tests.exe'),'/Fo'+str(native/'tests.obj'),'/Fd'+str(native/'tests.pdb')],native/'compile',120)
    check([native/'tests.exe',fixtures],native/'tests',120)
    from test_native_boss_admission import function
    method=function((REPO/'GeneralsMD/Code/GameEngine/Source/GameLogic/ArchipelagoState.cpp').read_text(),
                    'void ArchipelagoState::deployStartingReinforcements(')
    opening=(REPO/'scripts/tests/native_reinforcement_opening.cpp.in').read_text().replace('/* ACTUAL METHOD */',method)
    opening_path=native/'opening.cpp';opening_path.write_text(opening,encoding='utf-8')
    check([toolchain/'bin/cl.exe','/nologo','/std:c++20','/EHsc','/MD',
        '/I'+str(REPO/'GeneralsMD/Code/GameEngine/Include'),opening_path,
        '/Fe'+str(native/'opening.exe'),'/Fo'+str(native/'opening.obj'),'/Fd'+str(native/'opening.pdb')],native/'opening-compile',120)
    check([native/'opening.exe',fixtures/'slot-all_nine-grouped-shared.json'],native/'opening-tests',120)
    # Compile actual engine callers using their qualified Release flags, changing
    # only object/debug outputs. No old build or generated profile is rewritten.
    commands=read(REPO/'build/archipelago/a9p-20261109/native/compile_commands.json')
    for source in ('ArchipelagoState.cpp','ArchipelagoSlotData.cpp'):
        rows=[r for r in commands if Path(r['file']).name==source and 'Release' in r['command']]
        if len(rows)!=1:raise ValueError('Ambiguous qualified caller compile: '+source)
        command=rows[0]['command']
        for flag,extension in (('Fo','obj'),('Fd','pdb')):
            command,n=re.subn(r'/'+flag+r'(?:"[^"]+"|\S+)',lambda _: '/'+flag+str(native/(source+'.'+extension)),command)
            if n!=1:raise ValueError('Missing isolated output flag '+flag)
        if str(toolchain/'bin/cl.exe').lower() not in command.lower():raise ValueError('Unexpected caller compiler')
        argc=ctypes.c_int()
        parse=ctypes.windll.shell32.CommandLineToArgvW
        parse.argtypes=[wintypes.LPCWSTR,ctypes.POINTER(ctypes.c_int)]
        parse.restype=ctypes.POINTER(wintypes.LPWSTR)
        argv=parse(command,ctypes.byref(argc))
        if not argv:raise ValueError('Qualified compiler argument parsing failed')
        args=[argv[i] for i in range(argc.value)]
        free=ctypes.windll.kernel32.LocalFree;free.argtypes=[ctypes.c_void_p];free.restype=ctypes.c_void_p
        free(ctypes.cast(argv,ctypes.c_void_p))
        check(args,native/(source+'-compile'),180)
    verify_lock(pins)
    write_new(out/'report.json',dict(schemaVersion=1,offlineConnectionsVerified=True,gameLaunched=False,
        guiLaunched=False,installed=False,simulationsRun=0,optionCases=16,authoredLogicChanged=False,
        candidateLinked=False,engineCallersCompiled=True,gameplayQualified=False,sourceLockSha256=sha(out/'source-lock.json')))
    print('Reinforcement AP, bridge, native persistence and mission accounting passed offline; no gameplay claim.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
    run(parser.parse_args().out.resolve())
