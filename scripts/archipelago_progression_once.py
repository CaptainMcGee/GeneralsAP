"""One reviewed visible/muted real-AP Tank playtest, using the existing owner.

Read-only inspection is the default. The native permit is required before any
reservation or CreateProcess call. Neither this path nor preparation issues a
permit. Historical offline and synthetic-UI paths remain unchanged.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

from archipelago_tank_once import load_module, perform_once
import archipelago_tank_once as owner
import archipelago_private_audio as audio

NATIVE_POLICY = Path(__file__).with_name('native_case_permit.py').resolve()
PURPOSE = 'full-world-authored-playtest-visible-muted-one-shot'
NATIVE_HASH = '1d52bb36ea3e343d0bd4272725b4cf186238cf54ef3f8baaf0e6edd6aa3a0b9c'

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''): h.update(chunk)
    return h.hexdigest()

def read(path): return json.loads(Path(path).read_text(encoding='utf-8'))

def inspect(path):
    path=Path(path).resolve(); plan=read(path)
    root=Path(plan['caseRoot']).resolve()
    runtime=root/'Runtime'; private=root/'Profile/UserData'
    manifest_path=root/'runtime-manifest.json'; manifest=read(manifest_path)
    expected=['-win','-userDataDir',str(private)+'\\','-file',
              'Maps\\GC_TankGeneral\\GC_TankGeneral.map','-apSmokeChallenge','0']
    if not (plan['kind']=='generalsap_real_progression_one_shot_plan'
            and plan['purpose']==PURPOSE and plan['playerGeneral']==0
            and plan['maxLaunches']==1 and type(plan['maxLaunches']) is int
            and plan['timeoutSeconds']==1800 and type(plan['timeoutSeconds']) is int
            and plan['hiddenLaunchAllowed'] is False and plan['automaticRetryAllowed'] is False
            and plan['audioMode']==audio.MODE and plan['gameplayQualified'] is False
            and plan['arguments']==expected
            and Path(plan['executable']).resolve()==runtime/'Game/generalszh.exe'
            and Path(plan['workingDirectory']).resolve()==runtime/'Game'
            and Path(plan['userData']).resolve()==private
            and Path(plan['nativePolicyModule']).resolve()==NATIVE_POLICY
            and manifest['kind']=='generalsap_real_full_world_authoring_playtest_runtime'
            and manifest['nativeSha256']==NATIVE_HASH
            and sha(plan['executable'])==NATIVE_HASH
            and sha(manifest_path)==plan['runtimeManifestSha256']):
        raise ValueError('Real AP Tank scope changed')
    if any((path.parent/name).exists() for name in ('one-shot-reserved.json','attempt-result.json')):
        raise ValueError('Case already attempted; no automatic retry')
    for name,digest in manifest['files'].items():
        file=(runtime/name).resolve()
        if not file.is_relative_to(runtime) or file.stat().st_nlink!=1 or sha(file)!=digest:
            raise ValueError('Private runtime changed: '+name)
    runtime_files = {p.relative_to(runtime).as_posix() for p in runtime.rglob('*') if p.is_file()}
    # Known native diagnostic outputs from the settled previous run are data.
    diagnostics = {'Game/'+n for n in ('DebugLogFile.txt','Perf.txt','Ping.txt','QMPerf.txt','StateChanged.txt')}
    if runtime_files - set(manifest['files']) - diagnostics:
        raise ValueError('Private runtime has unreviewed additional files')
    if plan.get('resumeSession',False): audio.validate_existing(private,runtime)
    else: audio.validate(private,runtime)
    helpers={Path(__file__).resolve(),NATIVE_POLICY,Path(owner.__file__).resolve(),
             Path(audio.__file__).resolve(),Path(plan['consoleHelperModule']).resolve()}
    if set(map(Path,plan['helperHashes']))!=helpers:
        raise ValueError('Launcher/helper closure changed')
    for name,digest in plan['helperHashes'].items():
        if sha(name)!=digest: raise ValueError('Launcher/helper bytes changed: '+name)
    for name,digest in plan['inputHashes'].items():
        if sha(name)!=digest: raise ValueError('Seed/AP package/input changed: '+name)
    generated=read(root/'Seed-Slot-Data.generated.json')
    profile=private/'Archipelago'
    actual=read(profile/'Seed-Slot-Data.json'); inbound=read(profile/'Bridge-Inbound.json')
    for key in ('seedId','sourceHash','combatProfileHash'):
        if actual[key]!=generated[key]:
            raise ValueError('Real server/profile identity mismatch: '+key)
    if inbound['seedId']!=generated['seedId'] or inbound['sessionNonce']!=actual['sessionNonce']:
        raise ValueError('Real inbound session identity mismatch')
    if actual['authoringPlaytest']['qualification']!='unqualified_until_played':
        raise ValueError('Playtest label missing')
    if not plan.get('resumeSession',False) and (inbound.get('receivedItems',[]) or inbound.get('completedChecks',[])):
        raise ValueError('First launch requires natural empty real-AP progress')
    status=read(profile/'Bridge-Status.json')
    if status.get('state')!='connected' or status.get('authenticated') is not True or status.get('itemHistorySynced') is not True:
        raise ValueError('Real AP bridge must be connected before launch')
    if not 0 <= time.time()-status.get('updatedAtUnixSeconds',0) <= 15:
        raise ValueError('AP connection status is stale; start the real room before play')
    return plan

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan',type=Path); parser.add_argument('--launch',action='store_true')
    args=parser.parse_args()
    if not args.launch:
        plan=inspect(args.plan); print('REVIEWED_NO_LAUNCH '+plan['caseId']); return
    policy=load_module(NATIVE_POLICY,'_tank_once_native_policy')
    policy.enforce_background_only_policy(foreground_plan=args.plan)
    plan=inspect(args.plan)
    permit=policy.NativeCasePermit(plan['caseId'],plan['executable'],args.plan)
    permit.require_args(plan['arguments'])
    owner.NATIVE_POLICY=NATIVE_POLICY
    print(json.dumps(perform_once(args.plan,plan,permit,owner.foreground_game)))

if __name__=='__main__': main()
