"""Compose audited owned-console component checks. Never a game/GUI/network runner."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys

from archipelago_build_foundry import load_compiler, read, REPO
from archipelago_integration_snapshot import sha
from archipelago_verify_offline_path import write_new

WORKER = REPO.parent.parent / '46e5/GeneralsAP/scripts/combat_lab_console_worker.py'
WORKER_HASH = 'cf6e627e35621ad1a778d6c46faab4b11b09fd3ef8550388504dbcd72ac5a74d'


def worker():
    if sha(WORKER) != WORKER_HASH:
        raise ValueError('Reviewed owned console worker changed')
    spec = importlib.util.spec_from_file_location('_tank_slice_worker', WORKER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check(command, out, seconds=120, *, log_limit=1024*1024):
    result = worker().run(list(map(str, command)), cwd=str(REPO), output_dir=str(out),
                          timeout_seconds=seconds, log_limit=log_limit)
    if (result['status'] != 'completed' or result['native_exit_code'] != 0
            or not result['job_active_zero'] or not result['owners_closed']
            or any(s.get('overflow') for s in result.get('streams', []))):
        raise RuntimeError('Component failed or process qualification incomplete: ' + str(out))
    return result


def fixture(component, out):
    compiler = load_compiler()
    value = compiler.build_seed_data(read(component), 'OFFLINE-TANK-OPTIONAL-COMPONENT', 'TankOptionalReview',
        'tank-optional-component-not-live', starter_generals=(0,3,6),
        promotion_policy={'schemaVersion':2,'mode':'shuffled_optional'},
        upgrade_policy={'schemaVersion':3,'delivery':'free'})
    value.update(fixtureOnly=True, runtimeCheckOnly=True, notForAPGeneration=True, launchAuthorized=False)
    write_new(out, value)


def managed(out, component):
    os.environ.update(DOTNET_CLI_TELEMETRY_OPTOUT='1', DOTNET_SKIP_FIRST_TIME_EXPERIENCE='1',
                      DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE='1', MSBUILDDISABLENODEREUSE='1')
    exe = Path('C:/Program Files/dotnet/dotnet.exe')
    feed=out/'empty-local-feed';feed.mkdir()
    obj=out/'obj';bin_dir=out/'bin'
    project=REPO/'scripts/tests/bridge_receipts/BridgeReceiptTests.csproj'
    flags=['-p:BaseIntermediateOutputPath='+str(obj)+'/', '-p:UseSharedCompilation=false',
           '-p:MSBuildEnableWorkloadResolver=false', '-nodeReuse:false']
    check([exe,'restore',project,'--source',feed,'--disable-parallel',*flags],out/'restore')
    check([exe,'build',project,'--no-restore','-c','Release','-o',bin_dir,*flags],out/'build')
    slot=out/'Seed-Slot-Data.fixture.json';fixture(component,slot)
    check([exe,bin_dir/'BridgeReceiptTests.dll','--optional-promotion-contracts',slot],out/'tests')
    for name, flag in (('legacy-promotions','--promotion-contracts'),('legacy-receipts',None),
                       ('medals','--medal-contracts'),('goal','--goal-contracts')):
        args=[exe,bin_dir/'BridgeReceiptTests.dll']
        if flag:args.append(flag)
        check(args,out/name)
    print('Actual managed bridge and optional/legacy receipt contracts passed without a network connection.')


def native(out, inbound, slot_path, toolchain):
    from archipelago_private_msvc import verify as verify_tools, process_environment
    private=verify_tools(toolchain)
    process_environment()
    sys.path.insert(0,str(REPO/'scripts/tests'))
    from test_native_boss_admission import function
    from test_tank_pathfinder_observation import row, current, encode, RUN
    state=(REPO/'GeneralsMD/Code/GameEngine/Source/GameLogic/ArchipelagoState.cpp').read_text()
    player=(REPO/'GeneralsMD/Code/GameEngine/Source/Common/RTS/Player.cpp').read_text()
    template=(REPO/'scripts/tests/native_optional_promotions.cpp.in').read_text()
    methods='\n'.join(function(state,name) for name in (
        'Bool ArchipelagoState::usesShuffledPromotionsForPlayer(',
        'Bool ArchipelagoState::isScienceAvailableForPlayer(', 'Bool ArchipelagoState::mayPurchaseScience(',
        'void ArchipelagoState::reconcilePromotions('))
    add=function(player,'Bool Player::addScience(')
    admission=add[:add.index("\t//DEBUG_LOG")]
    admission+='\n m_sciences.push_back(science); ++notifications; return true;\n}'
    template=template.replace('/* METHODS */',methods).replace('/* PLAYER_HAS */',function(player,'Bool Player::hasScience('))
    template=template.replace('/* PLAYER_GRANT */',function(player,'Bool Player::grantScience('))
    template=template.replace('/* PLAYER_ADD_ADMISSION */',admission)
    source=out/'fixture.cpp';source.write_text(template,encoding='utf-8')
    prior=read(REPO/'build/archipelago/ap-promotions-parser-20261026-a/plan.json')
    original=Path(prior['compiler']['path']);vc=original.parents[3]
    compiler=toolchain/'bin/cl.exe'
    if Path(private['sourceDirectory'])!=original.parent or sha(compiler)!=prior['compiler']['sha256']:
        raise ValueError('Pinned native compiler changed')
    sdk=WORKER.parents[1]/'build/toolchains/windows-sdk-10.0.22621.1'
    include=sdk/'microsoft.windows.sdk.cpp/c/Include/10.0.22621.0'
    lib=sdk/'microsoft.windows.sdk.cpp.x86/c'
    for path,digest in prior['pins'].items():
        if '/toolchains/' in path.replace('\\','/') and sha(Path(path))!=digest:
            raise ValueError('Pinned SDK changed: '+path)
    os.environ['INCLUDE']=';'.join(map(str,[vc/'include',include/'ucrt',include/'shared',include/'um']))
    os.environ['LIB']=';'.join(map(str,[vc/'lib/x86',lib/'ucrt/x86',lib/'um/x86']))
    os.environ['PATH']=str(compiler.parent)+os.pathsep+os.environ['PATH']
    if os.environ.get('CL') or os.environ.get('_CL_'):
        raise ValueError('Injected compiler flags are not allowed')
    command=[compiler,'/nologo','/std:c++20','/EHsc','/MD','/Z7','/D_CRT_SECURE_NO_WARNINGS',
             '/I'+str(REPO/'GeneralsMD/Code/GameEngine/Include'),source,
             '/Fe'+str(out/'fixture.exe'),'/Fo'+str(out/'fixture.obj'),'/Fd'+str(out/'fixture.pdb')]
    from archipelago_tank_slice_build import source_lock, verify_lock
    pins=source_lock()
    pins.update({str(p):sha(p) for p in (source,Path(__file__),toolchain/'manifest.json',
            REPO/'scripts/archipelago_private_msvc.py',REPO/'GeneralsMD/Code/GameEngine/Source/GameLogic/ArchipelagoState.cpp',
            REPO/'GeneralsMD/Code/GameEngine/Source/Common/RTS/Player.cpp',
            *(REPO/'GeneralsMD/Code/GameEngine/Include/GameLogic'/name for name in
              ('APPromotionRegistry.h','APPromotionPolicy.h','ArchipelagoProgress.h','ArchipelagoJson.h',
               'FoundrySlotValidation.h','TankPathfinderObservation.h')))})
    write_new(out/'compile-plan.json',{'command':list(map(str,command)),'gameLaunched':False,
        'sourceHashes':pins})
    check(command,out/'compile',60)
    records=out/'writer-input.ndjson'
    records.write_bytes(encode(current(row(0)),current(row(1,'pre_clear_state'))))
    data=out/'data';data.mkdir()
    transport=out/'transport';transport.mkdir()
    if read(inbound)['slotDataHash'] != 'sha256:'+sha(slot_path):
        raise ValueError('Bridge fixture does not bind this exact slot file')
    shutil.copyfile(inbound,transport/'Bridge-Inbound.json')
    shutil.copyfile(slot_path,transport/'Seed-Slot-Data.json')
    check([out/'fixture.exe',transport/'Bridge-Inbound.json',records,data],out/'tests',30)
    from archipelago_inspect_tank_pathfinder_observation import inspect
    written=data/'writer/TankPathfinderObservation.ndjson'
    report=inspect(written.read_bytes(),RUN)
    if report['evidenceQualified'] or report['completeRunVerified']:
        raise ValueError('Synthetic native writer output became gameplay proof')
    write_new(out/'writer-reader-report.json',report)
    verify_lock(pins)
    print('Actual native admission/reconciliation, persistence and writer/reader checks passed; no game services ran.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('managed','native','survey'))
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--component',type=Path)
    parser.add_argument('--inbound',type=Path)
    parser.add_argument('--slot',type=Path)
    parser.add_argument('--proposal',type=Path)
    parser.add_argument('--editor',type=Path)
    parser.add_argument('--toolchain',type=Path)
    args=parser.parse_args();out=args.out.resolve()
    if out.exists() or not out.is_relative_to((REPO/'build/archipelago').resolve()):
        raise ValueError('Use a new output directory inside integration build/archipelago')
    out.mkdir(parents=True,exist_ok=False)
    if args.action=='managed':
        if not args.component:parser.error('managed needs --component')
        managed(out,args.component.resolve())
    elif args.action=='native':
        if not args.inbound or not args.slot or not args.toolchain:parser.error('native needs --inbound, --slot and --toolchain')
        native(out,args.inbound.resolve(),args.slot.resolve(),args.toolchain.resolve())
    else:
        if not args.proposal or not args.editor:parser.error('survey needs --proposal and --editor')
        check([Path('C:/Program Files/nodejs/node.exe'),'--experimental-strip-types',
               REPO/'scripts/archipelago_survey_tank_slice.mjs',args.editor.resolve(),args.proposal.resolve()],out/'survey',120)


if __name__=='__main__':
    main()
