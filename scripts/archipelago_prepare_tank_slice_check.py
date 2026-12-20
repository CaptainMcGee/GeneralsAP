"""Prepare one unused Tank case from a verified candidate. No launch operation."""
import argparse
from copy import deepcopy
import hashlib
from pathlib import Path
import shutil
import sys

from archipelago_build_foundry import REPO, read, load_compiler
from archipelago_integration_snapshot import sha
from archipelago_prepare_tank_check import player_fixture
from archipelago_stage_tank_runtime import (collect_assets, archive_review, verify_layout,
    plain_path, validate_launch_refusal, RESERVE_BYTES)
from archipelago_tank_once import ITEMS, OPTIONS, NATIVE_POLICY, arguments, preflight, profile_check
from archipelago_tank_slice_checks import check, WORKER
from archipelago_tank_slice_build import verify_lock
from archipelago_verify_tank_setup import candidate_flag_review
from archipelago_verify_offline_path import write_new
import archipelago_private_audio as audio
import archipelago_opening_observation as observation


def verify_package(package, candidate):
    manifest=read(package/'package.json');receipt=read(candidate/'candidate.json')
    if (manifest.get('kind')!='generalsap_inert_tank_slice_overlay' or manifest.get('rootCount')!=22
            or any(manifest.get(k) is not False for k in ('launchAuthorized','launched','installed','gameplayTested','productionSeedReady'))
            or receipt.get('launched') is not False or receipt.get('installed') is not False
            or manifest['candidateSha256']!=receipt['sha256']):
        raise ValueError('Expected the verified unlaunched 22-root Tank package')
    verify_lock(read(candidate/'source-lock.json'))
    actual={p.relative_to(package).as_posix() for p in package.rglob('*') if p.is_file()}
    if actual!=set(manifest['files'])|{'package.json'}:
        raise ValueError('Package inventory changed')
    for name,digest in manifest['files'].items():
        if sha(plain_path(package/name,package))!=digest:raise ValueError('Package changed: '+name)
    if sha(package/'Game/generalszh.exe')!=receipt['sha256']:
        raise ValueError('Wrong game candidate')
    if any(sha(Path(receipt['bridgeDirectory'])/name)!=digest for name,digest in receipt['bridgeHashes'].items()):
        raise ValueError('Production bridge changed')
    if sha(package/'Bridge/GeneralsAPBridge.dll')!=receipt['bridgeHashes']['GeneralsAPBridge.dll']:
        raise ValueError('Package bridge differs from candidate')
    profile=read(REPO/'Data/Archipelago/contracts/foundry_combat_profile.json')
    if manifest['combatProfileHash']!=profile['combatProfileHash']:
        raise ValueError('Combat profile changed')
    validate_launch_refusal(NATIVE_POLICY.read_text())
    return manifest,receipt


def opening_policy():
    load_compiler()
    from _foundry_offline.permanent_rewards import RewardPolicy
    return RewardPolicy(initial_cash=3000)


def fresh_slot(original, case_id, *, opening_check=False):
    expected_model='generalszh-foundry-optional-promotions-v1'
    if opening_check:
        policy=opening_policy()
        from _foundry_offline.permanent_rewards import delivery_fields
        fields=delivery_fields(policy)
        expected_model=fields['logicModel']
        if any(original.get(k)!=v for k,v in fields.items()) or any(k in original for k in ('trapPolicy','unitUnlockPolicy')):
            raise ValueError('Opening fixture changed the fixed money/work/support policy')
    elif any(k in original for k in ('startingMoneyPolicy','workRewardPolicy','unitSupportPolicy','trapPolicy','unitUnlockPolicy')):
        raise ValueError('Ordinary Tank fixture cannot acquire reward policies implicitly')
    if (original.get('version')!=3 or original.get('logicModel')!=expected_model
            or original.get('promotionPolicy')!={'schemaVersion':2,'mode':'shuffled_optional'}
            or original.get('upgradePolicy')!={'schemaVersion':3,'delivery':'free'}
            or original.get('starterGenerals')!=[0,3,6] or original.get('launchAuthorized') is not False):
        raise ValueError('Wrong Tank fixture policy or route')
    slot=deepcopy(original)
    slot.update(seedId='OFFLINE-'+case_id.upper(),slotName='TankSliceReview',sessionNonce=case_id+'-not-live')
    camps=slot['maps']['tank']['clusters']
    if (len(camps)!=3 or {c['tier']:len(c['units']) for c in camps}!={'easy':8,'medium':6,'hard':8}
            or len({u['apLocationId'] for c in camps for u in c['units']})!=22):
        raise ValueError('Expected unchanged three-camp root counts')
    return slot


def verify_profile(folder, fixture, slot, recorder=None):
    profile_check(folder,fixture,slot,recorder)
    for name in ('LocalBridgeSession.json','Bridge-Inbound.json'):
        value=read(folder/name)
        if value.get('promotionMode')!='shuffled_optional' or value.get('upgradeMode')!='free-v3':
            raise ValueError('Profile lost exact promotion/upgrade policy')
        for key in ('receivedPromotions','receivedUpgrades','receivedVictoryMedals'):
            if value.get(key,[])!=[]:raise ValueError('Unexpected bonus entitlement: '+key)


def initial_session(source, slot):
    session,player=player_fixture(source,slot)
    # Bind only this newly created session; never migrate an existing profile.
    session={**session,'promotionMode':'shuffled_optional','upgradeMode':'free-v3'}
    for name in ('startingMoneyPolicy','workRewardPolicy','unitSupportPolicy'):
        if name in slot:session[name]=deepcopy(slot[name])
    if session['receivedItems']!=ITEMS or session['sessionOptions']!=OPTIONS:
        raise ValueError('Minimal existing player fixture changed')
    return session,player


def prepare(package, candidate, retail, out, *, opening_check=False, record_opening=False):
    if out.exists() or not out.is_relative_to((REPO/'build/archipelago').resolve()):
        raise ValueError('Preparation requires a NEW integration case directory')
    plain_path(out.parent,REPO)
    manifest,receipt=verify_package(package,candidate)
    if record_opening:
        if not opening_check:raise ValueError('Recorder requires the explicit opening check')
        observation.require_candidate(REPO,receipt,read(candidate/'source-lock.json'))
    assets=collect_assets(retail);archive=archive_review(assets,package)
    copies={name:package/name for name in manifest['files'] if name.startswith(('Game/','Bridge/'))}
    for name,path in assets.items():
        if 'Game/'+name in copies:raise ValueError('Asset/overlay collision')
        copies['Game/'+name]=path
    needed=sum(p.stat().st_size for p in copies.values())
    if shutil.disk_usage(out.parent).free<needed+RESERVE_BYTES:
        raise ValueError('Insufficient independent-runtime space and reserve')
    pins={str(p.resolve()):sha(p) for p in copies.values()}
    for p in (package/'package.json',candidate/'candidate.json',candidate/'source-lock.json',
              package/'Inspection/mission-source.json',package/'Inputs/Seed-Slot-Data.fixture.json',
              candidate/'native/candidate-1.json',candidate/'native/compile_commands.json',
              Path(__file__),NATIVE_POLICY,WORKER,REPO/'scripts/archipelago_tank_once.py',
              REPO/'scripts/archipelago_private_audio.py'):
        pins[str(p.resolve())]=sha(p)
    case_id='tank-mission04-'+hashlib.sha256((str(out)+'|'+receipt['sha256']).encode()).hexdigest()[:12]
    slot=fresh_slot(read(package/'Inputs/Seed-Slot-Data.fixture.json'),case_id,opening_check=opening_check)
    recorder=observation.configuration(case_id,slot) if record_opening else None
    source=read(package/'Proposal/source.proposed.json')
    session,player=initial_session(source,slot)
    out.mkdir(parents=True,exist_ok=False)
    runtime=out/'runtime';runtime.mkdir()
    for name,path in copies.items():
        target=runtime/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,target)
        if sha(target)!=pins[str(path.resolve())] or target.stat().st_nlink!=1:
            raise ValueError('Independent runtime copy failed: '+name)
    write_new(runtime/'Inputs/Seed-Slot-Data.fixture.json',slot)
    write_new(runtime/'Inputs/LocalBridgeSession.fixture.json',session)
    write_new(runtime/'Inspection/mission-source.json',read(package/'Inspection/mission-source.json'))
    native_receipt=candidate/'native/candidate-1.json'
    protected={str(native_receipt):sha(native_receipt)}
    write_new(runtime/'Inspection/protected-inputs.json',protected)
    flags=candidate_flag_review(runtime)
    write_new(runtime/'archive-review.json',archive)
    mission=read(package/'Inspection/mission-source.json')['mission']
    write_new(runtime/'launch-review.json',{'launchAuthorized':False,'executableMayBeRun':False,
        'playerGeneral':0,'mission':mission,'candidateFlagReview':flags,'launcherCreated':False})
    runtime_manifest={'schemaVersion':1,'kind':'generalsap_private_inert_tank_runtime',
        'installed':False,'launched':False,'launchAuthorized':False,'runtimeReady':False,
        'rootCount':22,'counterCount':0,'candidateSha256':receipt['sha256'],
        'combatProfileHash':manifest['combatProfileHash'],'copiedBytes':needed,'independentCopies':True,
        'privateRetailAssetsIncluded':True,'redistributable':False,'profileActivated':False,
        'files':{p.relative_to(runtime).as_posix():sha(p) for p in runtime.rglob('*') if p.is_file()}}
    write_new(runtime/'runtime-manifest.json',runtime_manifest)
    # Only this newly copied private runtime gets the audio-only overlay.
    overlay=runtime/audio.OVERLAY;overlay.parent.mkdir(parents=True,exist_ok=True);overlay.write_bytes(audio.MASTER)
    verify_layout(runtime,runtime_manifest,audio.overlay_files())
    case=out/'player-case';private=case/'Profile/UserData';bridge=private/'Archipelago'
    bridge.mkdir(parents=True)
    write_new(bridge/'LocalBridgeSession.json',session)
    check([Path('C:/Program Files/dotnet/dotnet.exe'),runtime/'Bridge/GeneralsAPBridge.dll','--once',
           '--archipelago-dir',bridge,'--slot-data',runtime/'Inputs/Seed-Slot-Data.fixture.json'],out/'profile-worker',30)
    verify_profile(bridge,session,slot)
    if recorder is not None:
        write_new(bridge/observation.FILENAME,recorder)
        verify_profile(bridge,session,slot,recorder)
    (private/'Options.ini').write_bytes(audio.OPTIONS);audio.validate(private,runtime)
    plan={'schemaVersion':1,'kind':'generalsap_tank_one_shot_plan','caseId':case_id,
        'runtime':str(runtime),'executable':str(runtime/'Game/generalszh.exe'),
        'workingDirectory':str(runtime/'Game'),'userData':str(private),
        'arguments':arguments(runtime,private),'candidateSha256':receipt['sha256'],
        'combatProfileHash':manifest['combatProfileHash'],'maxLaunches':1,'timeoutSeconds':600,
        'launchAuthorized':False,'nativePolicyModule':str(NATIVE_POLICY.resolve()),
        'consoleHelperModule':str(WORKER.resolve()),'mission':mission,'playerGeneral':0,
        'normalDisplayRequested':True,'hiddenLaunchAllowed':False,'automaticRetryAllowed':False,
        'profilePrepared':True,'audioMode':audio.MODE,'audioOverlay':audio.overlay_files(),
        'optionsPresent':True,'smokeFlagsCreated':False,'launcherCreated':False,
        'focusedCamp':'tank_red_guard_easy','initialProgressEmpty':True,
        'purpose':'One natural Easy root check and save/reload; not combat balance or mission qualification.'}
    if opening_check:
        plan.update(purpose='Supply income, $3000 opening and save/load; no automatic qualification.',
            openingCheck={'initialCash':3000,'powerCost':800,'supplyCost':2000,
                'cashBeforeIncomeAfterBuildings':200,'laterMoneyReceipt':500,
                'receiptInitiallyGranted':False,'incomeVerified':False,'saveReloadVerified':False})
    if recorder is not None:
        plan['openingObservation']={'configuration':recorder,'candidateReceipt':str((candidate/'candidate.json').resolve())}
    write_new(case/'launch-plan.json',plan)
    source_locks={str(runtime/name):h for name,h in runtime_manifest['files'].items()}
    source_locks.update({str(runtime/'runtime-manifest.json'):sha(runtime/'runtime-manifest.json'),str(overlay):sha(overlay),
                         **read(candidate/'source-lock.json'),**pins})
    write_new(case/'case-manifest.json',{'schemaVersion':1,'kind':'generalsap_private_tank_player_case',
        'launchAuthorized':False,'gameLaunched':False,'originalRuntimeFilesModified':False,
        'files':{p.relative_to(case).as_posix():sha(p) for p in case.rglob('*') if p.is_file()},'sourceLocks':source_locks})
    preflight(case/'launch-plan.json')
    verify_lock(pins)
    write_new(out/'preparation.json',{'schemaVersion':1,'caseId':case_id,'candidateSha256':receipt['sha256'],
        'combatProfileHash':manifest['combatProfileHash'],'rootCounts':{'easy':8,'medium':6,'hard':8},
        'focusedCamp':'tank_red_guard_easy','minimalGrant':ITEMS,'playerSetup':player,
        'privateRuntimeBytes':needed,'profilePrepared':True,'emptyProgress':True,
        'sourceHashes':pins,'launchAuthorized':False,'launcherCreated':False,'gameLaunched':False,
        'guiLaunched':False,'serverConnected':False,'playtestModified':False,'gameplayTested':False})
    print('Fresh unused Air Force -> Tank case prepared: 22 roots, one Rocket Infantry receipt, zero progress; no launch permission.')


def inspect(directory):
    plan=preflight(directory/'player-case/launch-plan.json')
    verify_profile(directory/'player-case/Profile/UserData/Archipelago',
                   read(directory/'runtime/Inputs/LocalBridgeSession.fixture.json'),
                   read(directory/'runtime/Inputs/Seed-Slot-Data.fixture.json'),
                   plan.get('openingObservation',{}).get('configuration'))
    print({'caseId':plan['caseId'],'launchAuthorized':False,'focusedCamp':plan['focusedCamp'],
           'rootCount':22,'gameplayTested':False})


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=('inspect','prepare'),nargs='?',default='inspect')
    for name in ('package','candidate','retail','out','case'):p.add_argument('--'+name,type=Path)
    a=p.parse_args()
    if a.action=='prepare':
        if not all((a.package,a.candidate,a.retail,a.out)):p.error('prepare requires --package, --candidate, --retail, --out')
        prepare(a.package.resolve(),a.candidate.resolve(),a.retail.resolve(),a.out.resolve())
    elif a.case:inspect(a.case.resolve())
    else:print('Read-only default. Supply --case to inspect, or explicit prepare inputs. This tool cannot launch the game.')
