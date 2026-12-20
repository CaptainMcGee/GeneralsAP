"""Compose existing bounded headless checks for roster/catalog contracts only."""
import argparse
import os
from pathlib import Path
import sys

from archipelago_build_foundry import REPO,read
from archipelago_verify_offline_path import write_new
from archipelago_tank_slice_checks import check,WORKER
from archipelago_private_msvc import verify,process_environment
from archipelago_tank_slice_build import source_lock,verify_lock


def managed(out,fixtures):
    out.mkdir(exist_ok=False)
    os.environ.update(DOTNET_CLI_TELEMETRY_OPTOUT='1',DOTNET_SKIP_FIRST_TIME_EXPERIENCE='1',
        DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE='1',MSBUILDDISABLENODEREUSE='1')
    dotnet=Path('C:/Program Files/dotnet/dotnet.exe');feed=out/'empty-feed';feed.mkdir()
    flags=['-p:BaseIntermediateOutputPath='+str(out/'obj')+'/', '-p:UseSharedCompilation=false','-p:MSBuildEnableWorkloadResolver=false','-nodeReuse:false']
    project=REPO/'scripts/tests/bridge_receipts/BridgeReceiptTests.csproj'
    check([dotnet,'restore',project,'--source',feed,'--disable-parallel',*flags],out/'restore',90)
    check([dotnet,'build',project,'--no-restore','-c','Release','-o',out/'bin',*flags],out/'compile',90)
    check([dotnet,out/'bin/BridgeReceiptTests.dll','--roster-scopes',fixtures],out/'tests',60)


def native(out,fixtures,toolchain):
    private=verify(toolchain);process_environment();out.mkdir(exist_ok=False)
    sys.path.insert(0,str(REPO/'scripts/tests'))
    from test_native_boss_admission import function
    state=(REPO/'GeneralsMD/Code/GameEngine/Source/GameLogic/ArchipelagoState.cpp').read_text()
    prefix=(REPO/'scripts/tests/native_ap_addon_choice.cpp.in').read_text().split('static int checks=0;',1)[0]
    prefix=prefix.replace('@@SAVE_BLOCK@@','').replace('@@UPGRADE_METHODS@@','')
    prefix=prefix.replace('float getProductionMultiplier()',
        'Bool ownsScopedUpgrade(const Player*,const APRosterCatalog::Upgrade*)const;Bool scopedUpgradeChoice(Object*,const UpgradeTemplate*)const;void reconcileScopedUpgrades();\nfloat getProductionMultiplier()')
    methods=('Bool ArchipelagoState::freeUpgradeContext(', 'Bool ArchipelagoState::ownsFreeUpgrade(',
        'static Int installedAPAddon(', 'Bool ArchipelagoState::isFreeUpgradeOwnedByPlayer(',
        'Bool ArchipelagoState::isFreeUpgradeChoiceAvailable(', 'Bool ArchipelagoState::applyFreeUpgradeChoice(',
        'Bool ArchipelagoState::isFreeUpgradePurchaseBlocked(', 'void ArchipelagoState::reconcileFreeUpgrades(',
        'Bool ArchipelagoState::ownsScopedUpgrade(', 'Bool ArchipelagoState::scopedUpgradeChoice(',
        'void ArchipelagoState::reconcileScopedUpgrades(')
    prefix=prefix.replace('@@STATE_METHODS@@','\n'.join(function(state,s) for s in methods))
    source=out/'roster.cpp';source.write_text('#include <filesystem>\n#include <algorithm>\n'+prefix+(REPO/'scripts/tests/native_roster_scopes.cpp.in').read_text(),encoding='utf-8')
    prior=read(REPO/'build/archipelago/ap-promotions-parser-20261026-a/plan.json');original=Path(prior['compiler']['path']);vc=original.parents[3]
    if Path(private['sourceDirectory'])!=original.parent:raise ValueError('Unexpected private compiler source')
    sdk=WORKER.parents[1]/'build/toolchains/windows-sdk-10.0.22621.1'
    include=sdk/'microsoft.windows.sdk.cpp/c/Include/10.0.22621.0';lib=sdk/'microsoft.windows.sdk.cpp.x86/c'
    os.environ['INCLUDE']=';'.join(map(str,[vc/'include',include/'ucrt',include/'shared',include/'um']))
    os.environ['LIB']=';'.join(map(str,[vc/'lib/x86',lib/'ucrt/x86',lib/'um/x86']))
    os.environ['PATH']=str(toolchain/'bin')+os.pathsep+os.environ['PATH']
    if os.environ.get('CL') or os.environ.get('_CL_'):raise ValueError('Injected compiler flags')
    command=[toolchain/'bin/cl.exe','/nologo','/std:c++20','/EHsc','/MD','/Z7','/I'+str(REPO/'GeneralsMD/Code/GameEngine/Include'),source,'/Fe'+str(out/'roster.exe'),'/Fo'+str(out/'roster.obj')]
    pins=source_lock();write_new(out/'compile-plan.json',dict(command=list(map(str,command)),sourceHashes=pins,gameLaunched=False))
    check(command,out/'compile',90)
    check([out/'roster.exe',fixtures],out/'tests',60)
    verify_lock(pins)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=('managed','native'))
    p.add_argument('--out',type=Path,required=True);p.add_argument('--fixtures',type=Path,required=True);p.add_argument('--toolchain',type=Path)
    a=p.parse_args();out=a.out.resolve()
    if out.exists() or not out.is_relative_to(REPO/'build/archipelago'):raise ValueError('Fresh isolated output required')
    if a.action=='managed':managed(out,a.fixtures.resolve())
    elif not a.toolchain:raise ValueError('Explicit existing private compiler required')
    else:native(out,a.fixtures.resolve(),a.toolchain.resolve())
