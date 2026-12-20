"""Isolated candidate and inert overlay packaging; never install or execute a game."""
import importlib
import json
import os
from pathlib import Path
import shutil

from archipelago_build_foundry import REPO, load_compiler, read
from archipelago_integration_snapshot import sha
from archipelago_tank_slice_checks import check, WORKER
from archipelago_verify_offline_path import write_new


def new_output(out):
    if out.exists() or not out.is_relative_to((REPO/'build/archipelago').resolve()):
        raise ValueError('Use a new output inside integration build/archipelago')
    out.mkdir(parents=True, exist_ok=False)


def source_lock():
    paths = [REPO/'CMakeLists.txt', REPO/'scripts/build_foundry_candidate.ps1']
    for folder in ('Core','GeneralsMD','Dependencies','cmake','scripts','Data/Archipelago',
                   'tools/bridge/GeneralsAPBridge','vendor/archipelago/overlay'):
        paths.extend(p for p in (REPO/folder).rglob('*') if p.is_file()
            and p.suffix.lower() in ('.h','.cpp','.c','.cmake','.txt','.py','.ps1','.cs','.csproj','.json','.ini','.yaml','.yml','.in',
                '.idl','.rc','.rc2','.ico','.bmp','.def','.asm','.inc','.manifest','.resx','.config','.props','.targets')
            and not {'bin','obj','node_modules','__pycache__'}.intersection(p.relative_to(REPO/folder).parts))
    return {str(p.resolve()):sha(p) for p in sorted(set(paths))}


def verify_lock(pins):
    changed = [p for p,h in pins.items() if not Path(p).is_file() or sha(Path(p)) != h]
    if changed:
        raise ValueError('Candidate source lock changed: '+json.dumps(changed))


def require_qualification(directory):
    for name in ('compile','tests'):
        receipt=read(directory/name/'result.json')
        if (receipt.get('status')!='completed' or receipt.get('native_exit_code')!=0
                or receipt.get('forced_termination') or receipt.get('descendants_terminated')
                or not receipt.get('owners_closed') or not receipt.get('job_active_zero')):
            raise ValueError('Native component qualification is incomplete: '+name)
    verify_lock(read(directory/'compile-plan.json')['sourceHashes'])


def stage_bridge_sources(source, destination):
    destination.mkdir(parents=True,exist_ok=False)
    files=[source/'GeneralsAPBridge.csproj',*sorted(source.glob('*.cs'))]
    hashes={}
    for path in files:
        shutil.copyfile(path,destination/path.name)
        hashes[str(path.resolve())]=sha(path)
    return hashes


def proposal_map_source(proposal):
    # The geometry database pins parsed objects; the placement survey pins the
    # actual map bytes. Do not infer a map path from the geometry database.
    survey=read(proposal/'placement-survey.json')
    verify_lock(survey['inputHashes'])
    maps=[Path(p) for p in survey['inputHashes'] if p.lower().endswith('.map')]
    if len(maps)!=1 or maps[0].stem!='GC_TankGeneral':
        raise ValueError('Expected one exact surveyed Tank map source')
    return maps[0]


def build(out, sdk, dependencies, qualification, toolchain=None, candidate_bundle=None):
    # Refuse before reserving output or starting a compiler when the component
    # checks failed, forced cleanup, or tested different source.
    require_qualification(qualification)
    from archipelago_private_msvc import verify as verify_tools, process_environment
    if toolchain is None:raise ValueError('Explicit verified private compiler required')
    verify_tools(toolchain);process_environment()
    new_output(out)
    pins=source_lock();write_new(out/'source-lock.json',pins)
    script=REPO/'scripts/build_foundry_candidate.ps1'
    # The reviewed script invokes configure/build only. Install targets, tools,
    # online dependency resolution and runtime executables are not selected.
    os.environ['PATH']=str(Path(os.sys.executable).parent)+os.pathsep+os.environ['PATH']
    os.environ.update(DOTNET_CLI_TELEMETRY_OPTOUT='1',DOTNET_SKIP_FIRST_TIME_EXPERIENCE='1',
                      DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE='1',MSBUILDDISABLENODEREUSE='1',
                      PYTHONDONTWRITEBYTECODE='1')
    command=[Path('C:/Program Files/PowerShell/7/pwsh.exe'),'-NoLogo','-NoProfile','-NonInteractive',
        '-File',script,'-WindowsSdkRoot',sdk,'-DependencyBuild',dependencies,'-OutputDirectory',out/'native',
        '-CompilerDirectory',toolchain/'bin','-ConsoleOutputOnly']
    if candidate_bundle is not None:
        candidate_bundle = candidate_bundle.resolve(strict=True)
        load_compiler().validate_bundle(read(candidate_bundle))
        pins[str(candidate_bundle)] = sha(candidate_bundle)
        write_new(out/'candidate-profile-input.json', {'bundle': str(candidate_bundle),
            'sha256': sha(candidate_bundle)})
        command.extend(['-CandidateBundle', candidate_bundle])
    write_new(out/'build-plan.json',{'schemaVersion':1,'command':list(map(str,command)),
        'workerSha256':sha(WORKER),'networkAllowed':False,'gameLaunched':False,'installed':False,
        'audit':'Existing CMake name/config generators write isolated binary metadata; no install/game target.'})
    check(command,out/'native-worker',1200,log_limit=16*1024*1024)
    verify_lock(pins)
    exe=out/'native/GeneralsMD/Release/generalszh.exe'
    if not exe.is_file():raise ValueError('Candidate did not link')
    bridge=out/'bridge';bridge.mkdir();feed=bridge/'empty-local-feed';feed.mkdir()
    # An exact source-only copy prevents old obj/bin generated C# from becoming
    # inputs when BaseIntermediateOutputPath is outside the original project.
    bridge_pins=stage_bridge_sources(REPO/'tools/bridge/GeneralsAPBridge',bridge/'source')
    write_new(bridge/'source-hashes.json',bridge_pins)
    project=bridge/'source/GeneralsAPBridge.csproj'
    flags=['-p:BaseIntermediateOutputPath='+str(bridge/'obj')+'/', '-p:UseSharedCompilation=false',
           '-p:MSBuildEnableWorkloadResolver=false','-p:UseAppHost=false','-nodeReuse:false']
    if candidate_bundle is not None:
        flags.append('-p:FoundryContractRoot='+str(out/'native/foundry-contract'))
    dotnet=Path('C:/Program Files/dotnet/dotnet.exe')
    check([dotnet,'restore',project,'--source',feed,'--disable-parallel',*flags],bridge/'restore')
    check([dotnet,'build',project,'--no-restore','-c','Release','-o',bridge/'bin',*flags],bridge/'build')
    verify_lock(pins)
    from archipelago_opening_observation import capability
    write_new(out/'candidate.json',{'schemaVersion':1,'executable':str(exe),'sha256':sha(exe),
        'bridgeDirectory':str(bridge/'bin'),'sourceLockSha256':sha(out/'source-lock.json'),
        'bridgeHashes':{p.name:sha(p) for p in (bridge/'bin').iterdir() if p.is_file()},
        'linked':True,'installed':False,'launched':False,
        'openingObservation':capability(REPO,pins)})
    print('Separate native candidate and production bridge linked; neither was installed or launched.')


def package(out, candidate, bridge, proposal, retail):
    from archipelago_prepare_tank_slice import verify
    from archipelago_stage_tank_runtime import collect_assets, validate_launch_refusal
    from archipelago_tank_mission import inspect_mission
    from archipelago_package_foundry import stage
    manifest=verify(proposal)
    receipt=read(candidate/'candidate.json');verify_lock(read(candidate/'source-lock.json'))
    if bridge != Path(receipt['bridgeDirectory']) or any(sha(bridge/name)!=h for name,h in receipt['bridgeHashes'].items()):
        raise ValueError('Production bridge differs from the candidate receipt')
    exe=Path(receipt['executable'])
    if receipt['launched'] or receipt['installed'] or sha(exe)!=receipt['sha256']:
        raise ValueError('Candidate identity changed')
    slot=read(proposal/'Seed-Slot-Data.fixture.json');bundle=read(proposal/'content.proposed.json')
    load_compiler()
    if sum(len(c['units']) for c in bundle['camps'])!=22 or bundle['counters']:
        raise ValueError('Expected proposed 22-root component with no invented evidence')
    map_path=proposal_map_source(proposal)
    donor=WORKER.parents[1]
    mission,challenge=inspect_mission(REPO,donor,map_path)
    assets=collect_assets(retail)
    validate_launch_refusal((donor/'scripts/native_case_permit.py').read_text())
    new_output(out)
    copies={'Game/generalszh.exe':exe,'Game/zlib1.dll':exe.parent/'zlib1.dll',
        'Game/Maps/GC_TankGeneral/GC_TankGeneral.map':map_path,
        'Game/Data/INI/Archipelago.ini':REPO/'Data/INI/Archipelago.ini'}
    for name in ('GeneralsAPBridge.dll','GeneralsAPBridge.deps.json','GeneralsAPBridge.runtimeconfig.json'):
        copies['Bridge/'+name]=bridge/name
    for name,p in copies.items():
        target=out/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,target)
    correction=importlib.import_module('_foundry_offline.foundry_loadouts').materialize_correction(bundle['combatProfile'])
    (out/'Game/Data/APCampMarauder.ini').write_bytes(correction)
    directory=out/'Game/Data/INI/ChallengeMode';directory.mkdir()
    (directory/'ChallengeMode.ini').write_bytes(challenge)
    stage(bundle,out/'APWorld')
    shutil.copytree(proposal,out/'Proposal')
    write_new(out/'Inputs/Seed-Slot-Data.fixture.json',slot)
    write_new(out/'Inspection/mission-source.json',mission)
    write_new(out/'Inspection/source-lock.json',read(candidate/'source-lock.json'))
    # Retail archives remain in their existing location: this package is an
    # inert overlay, not an active or runnable installation.
    write_new(out/'Inspection/retail-assets.json',{'copied':False,'privateOnly':True,
        'files':{name:{'path':str(p),'sha256':sha(p),'bytes':p.stat().st_size} for name,p in assets.items()}})
    files={p.relative_to(out).as_posix():sha(p) for p in sorted(out.rglob('*')) if p.is_file()}
    if any(p.name.lower().endswith('.flag') or p.name in ('CombatLab.ini','Bridge-Outbound.json') for p in out.rglob('*')):
        raise ValueError('Active lab/runtime state is forbidden')
    verify_lock(read(candidate/'source-lock.json'))
    write_new(out/'package.json',{'schemaVersion':1,'kind':'generalsap_inert_tank_slice_overlay',
        'rootCount':22,'tankVictoryLocations':1,'promotionPolicy':slot['promotionPolicy'],
        'logicModel':slot['logicModel'],'combatProfileHash':manifest['combatProfileHash'],
        'candidateSha256':sha(exe),'files':files,'retailArchivesCopied':False,
        'installed':False,'launched':False,'launchAuthorized':False,'profileActivated':False,
        'productionSeedReady':False,'gameplayTested':False,
        'remaining':['Native placement and combat acceptance','Independent Hold/Win and qualified counters',
                     'Fresh explicit foreground approval before any runtime assembly/activation']})
    print('Private 22-root proposal overlay prepared, with matched AP source and production bridge. Retail archives were not duplicated.')
