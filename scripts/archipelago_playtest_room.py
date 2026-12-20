"""Resume the approved full-world AP playtest room. No game or GUI entry point.

Uses the real installed AP core/registered packaged world and production bridge.
Only persistence/lifetime are adapted: seed-bound atomic AP saves, one owner per
profile, explicit stop, finite owned console work. No check/item injection.
"""
from __future__ import annotations
import argparse
import asyncio
from contextlib import contextmanager
import functools
import hashlib
import json
import logging
import os
from pathlib import Path
import pickle
import subprocess
import sys
import threading
import time
import types
import uuid
import zlib

SAVE_PIN='generalsap_playtest_seed_sha256'
TANK_CALIBRATION='generalsap_tank_calibration_room'
class RoomBusy(RuntimeError):pass

def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def atomic_bytes(path, data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_name(path.name+'.tmp.'+uuid.uuid4().hex)
    with temp.open('xb') as stream:
        stream.write(data);stream.flush();os.fsync(stream.fileno())
    os.replace(temp,path)

def write(path,value):atomic_bytes(path,(json.dumps(value,indent=2)+'\n').encode())

@contextmanager
def profile_owner(control):
    """An OS lock protects only this room/profile; stale files never own it."""
    control.mkdir(parents=True,exist_ok=True)
    stream=(control/'room.lock').open('a+b')
    if stream.seek(0,2)==0:stream.write(b'0');stream.flush()
    stream.seek(0)
    locked=False
    try:
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as error:
            if getattr(error,'winerror',None) in (32,33) or error.errno in (11,13):
                raise RoomBusy('This AP room/profile already has an owner') from error
            raise
        locked=True
        yield
    finally:
        if locked:
            stream.seek(0)
            if os.name=='nt':msvcrt.locking(stream.fileno(),msvcrt.LK_UNLCK,1)
            else:fcntl.flock(stream,fcntl.LOCK_UN)
        stream.close()

def busy(control):
    try:
        with profile_owner(control):return False
    except RoomBusy:return True

def configuration(path,verify=True):
    path=Path(path).resolve();cfg=read(path);case=path.parent
    calibration=cfg['kind']==TANK_CALIBRATION
    if (not calibration and cfg['kind']!='generalsap_full_world_authored_playtest_room') or cfg['host']!='127.0.0.1':
        raise ValueError('Only reviewed loopback playtest rooms are supported')
    if not 1<=cfg['durationSeconds']<=3300:raise ValueError('Invalid finite room lifetime')
    # Readiness/owned stop must remain available if a dependency was edited or
    # disappeared after startup. Neither action executes that dependency.
    if not verify:return cfg,case
    for filename,digest in cfg['inputHashes'].items():
        if sha(filename)!=digest:raise ValueError('Room dependency changed: '+filename)
    slot=read(case/'Seed-Slot-Data.generated.json')
    for key in ('seedId','sourceHash','combatProfileHash'):
        if cfg[key]!=slot[key]:raise ValueError('Wrong generated room identity: '+key)
    if calibration:
        receipt=read(case/'generation.json')
        archive=(case/cfg['seedArchive']).resolve()
        if (receipt['kind']!=TANK_CALIBRATION or not archive.is_relative_to(case/'Generated')
                or receipt['seedSha256']!=cfg['seedSha256'] or sha(archive)!=cfg['seedSha256']
                or receipt['locationCount']!=25 or receipt['checkedLocations'] or receipt['earnedItems']
                or slot['startingMoneyPolicy']['initialCash']!=5000 or slot['missionEntryPolicy']!=receipt['entry']
                or slot['slotName']!=cfg['slotName']):
            raise ValueError('The reviewed $5,000 Tank calibration room changed')
    elif slot['authoringPlaytest']['qualification']!='unqualified_until_played' or len(slot['maps'])!=8:
        raise ValueError('Full-world playtest declaration changed')
    profile=case/'Profile/UserData/Archipelago'
    existing=read(profile/'Seed-Slot-Data.json')
    if any(existing[key]!=slot[key] for key in ('seedId','sourceHash','combatProfileHash','sessionNonce')):
        raise ValueError('Existing native profile belongs to another room; do not reset it')
    return cfg,case

def load_core(cfg,case):
    os.environ['SKIP_REQUIREMENTS_UPDATE']='1'
    ap=Path(cfg['apRoot']);sys.path.insert(0,str(ap))
    import Utils
    Utils.user_path.cached_path=str(case/'APData')
    import settings
    settings.no_gui=True;settings.skip_autosave=True
    settings.get_settings._cache=settings.Settings(cfg['hostSettings'])
    package=types.ModuleType('worlds');package.__path__=[str(case/'APWorld'),str(ap/'worlds')]
    sys.modules['worlds']=package
    import worlds.generic
    from worlds.generalszh import GeneralsZHWorld
    from worlds.generalszh.foundry_package import PACKAGED_CONTENT
    from worlds.AutoWorld import AutoWorldRegister
    package.AutoWorldRegister=AutoWorldRegister
    package.network_data_package={'games':{n:c.get_data_package_data() for n,c in AutoWorldRegister.world_types.items()}}
    package.failed_world_loads=[]
    manifest=read(case/'APWorld/package.json')
    for name,digest in manifest['files'].items():
        if sha(case/'APWorld'/name)!=digest:raise ValueError('APWorld changed: '+name)
    if PACKAGED_CONTENT['sourceHash']!=cfg['sourceHash']:raise ValueError('Authored source mismatch')
    import MultiServer
    return MultiServer

def restore(ctx,path,seed_sha,legacy_sha,restricted_loads):
    """Never use AP init_save's catch-and-continue behavior for an existing room."""
    raw=Path(path).read_bytes()  # Missing/corrupt existing saves are hard failures.
    data=restricted_loads(zlib.decompress(raw))
    pin=data.get(SAVE_PIN)
    if pin!=seed_sha and not (pin is None and hashlib.sha256(raw).hexdigest()==legacy_sha):
        raise ValueError('AP save is not bound to this generated seed; original files retained')
    ctx.set_save(data)  # Real AP version, names, random-state, items/checks restore.
    return raw

def durable_context(core,seed_sha):
    class DurableContext(core.Context):
        def __init__(self,*args,**kwargs):
            self.persist_lock=threading.RLock();self.persist_error=None
            super().__init__(*args,**kwargs)
        def _save(self,exit_save=False):
            with self.persist_lock:
                if self.persist_error:return False
                try:
                    state=self.get_save();state[SAVE_PIN]=seed_sha
                    data=zlib.compress(pickle.dumps(state))
                    target=Path(self.save_filename)
                    if target.exists():atomic_bytes(target.with_suffix('.apsave.previous'),target.read_bytes())
                    atomic_bytes(target,data)
                    return True
                except Exception as error:
                    self.persist_error=str(error);self.logger.exception('AP persistence stopped; previous save retained')
                    return False
        def save(self,now=False):
            if not self.saving:return False
            # AP's synchronous check handler queues packets, then calls save
            # before yielding. Commit here before its queued acknowledgments or
            # item history can reach a client, rather than on a later timer.
            self.save_dirty=False
            return self._save()
        async def send_msgs(self,endpoint,msgs):
            if self.persist_error:return False
            return await super().send_msgs(endpoint,msgs)
        async def send_encoded_msgs(self,endpoint,msg):
            if self.persist_error:return False
            return await super().send_encoded_msgs(endpoint,msg)
    return DurableContext

def room_status(cfg,case):
    control=case/'APSession';owner_live=busy(control)
    owner=read(control/'owner.json') if (control/'owner.json').exists() else {}
    run=Path(owner['runDirectory']) if owner else None
    state=read(run/'state.json') if run and (run/'state.json').exists() else {}
    path=case/'Profile/UserData/Archipelago/Bridge-Status.json'
    bridge=read(path) if path.exists() else {}
    identity=all(bridge.get(k)==cfg[k] for k in ('seedId','sourceHash','combatProfileHash'))
    ready=(owner_live and state.get('phase')=='running' and identity
        and bridge.get('state')=='connected' and bridge.get('authenticated') is True
        and bridge.get('itemHistorySynced') is True
        and 0<=time.time()-bridge.get('updatedAtUnixSeconds',0)<=15)
    return {'running':owner_live,'ready':ready,'runDirectory':str(run) if run else None,
        'phase':state.get('phase','stopped'),'seedId':cfg['seedId'],
        'checks':state.get('checkedLocations',{}),'items':state.get('receivedItems',{}),
        'gameplayQualified':False}

async def serve(cfg,case,run,seconds):
    core=load_core(cfg,case)
    Context=durable_context(core,cfg['seedSha256'])
    ctx=Context(cfg['host'],cfg['port'],None,None,1,10,False,
                'disabled','disabled','disabled','disabled',0,2,False)
    ctx.load(str(case/cfg['seedArchive']),False)
    if ctx.seed_name!=cfg['seedId']:raise ValueError('Multidata seed identity mismatch')
    save=case/'Live/Room.apsave'
    before=restore(ctx,save,cfg['seedSha256'],cfg['legacySaveSha256'],core.restricted_loads)
    (run/'Room.before.apsave').write_bytes(before)
    ctx.save_filename=str(save)
    listener=child=log=None;reason='error';started=time.monotonic()
    def snapshot(phase,**extra):
        write(run/'state.json',{'phase':phase,'pid':os.getpid(),'seedId':ctx.seed_name,
            'checkedLocations':{f'{k[0]}:{k[1]}':sorted(v) for k,v in ctx.location_checks.items()},
            'receivedItems':{':'.join(map(str,k)):[list(i) for i in v] for k,v in ctx.received_items.items()},
            'gameplayQualified':False,**extra})
    snapshot('starting')
    try:
        ctx.server=core.websockets.serve(functools.partial(core.server,ctx=ctx),host=cfg['host'],
            port=cfg['port'],extensions=[core.server_per_message_deflate_factory])
        listener=await ctx.server
        ctx.saving=True
        if not ctx.save(True):raise RuntimeError('Initial atomic AP checkpoint failed')
        log=(run/'bridge.log').open('xb')
        child=subprocess.Popen([cfg['dotnet'],cfg['bridgeDll'],'--connect',f"ws://{cfg['host']}:{cfg['port']}",
            '--slot-name',cfg['slotName'],'--archipelago-dir',str(case/'Profile/UserData/Archipelago'),
            '--poll-interval','2','--stop-file',str(run/'bridge.stop'),'--run-seconds',str(seconds+10)],
            cwd=run,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        while time.monotonic()-started<seconds:
            if ctx.save_dirty and not ctx.save(True):raise RuntimeError('Atomic AP checkpoint failed')
            if ctx.persist_error:raise RuntimeError(ctx.persist_error)
            snapshot('running',bridgePid=child.pid)
            if (run/'stop.request').exists():reason='requested_stop';break
            if child.poll() is not None:
                reason='bridge_exited';raise RuntimeError(f'Bridge exited with {child.returncode}; see bridge.log')
            await asyncio.sleep(.5)
        else:reason='deadline'
    finally:
        # Stop the exact owned bridge before closing its real server transport.
        if child:
            (run/'bridge.stop').write_text('Owned room stop; retain session and pending checks')
            try:await asyncio.to_thread(child.wait,10)
            except subprocess.TimeoutExpired:
                child.terminate();await asyncio.to_thread(child.wait,5)
        ctx.exit_event.set()
        if listener:
            listener.close();await listener.wait_closed()
        if log:log.close()
        saved=ctx.save(True) if ctx.saving and not ctx.persist_error else False
        snapshot('stopped' if reason!='error' and saved else 'error',reason=reason,
            bridgeExitCode=None if child is None else child.returncode,saveSucceeded=saved,
            saveSha256=sha(save),persistenceError=ctx.persist_error)
        if child and child.returncode!=0 and reason in ('deadline','requested_stop'):
            raise RuntimeError('Controlled bridge shutdown failed; see retained bridge.log')

def start(config,cfg,case,seconds):
    control=case/'APSession'
    if busy(control):
        status=room_status(cfg,case)
        if not status['ready']:raise RuntimeError('Existing room owner is not ready; inspect/stop it before retrying')
        return status
    run=case/'RoomRuns'/(time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'-'+uuid.uuid4().hex[:8])
    run.mkdir(parents=True)
    with (run/'owner.stdout.log').open('xb') as out,(run/'owner.stderr.log').open('xb') as err:
        subprocess.Popen([cfg['python'],cfg['worker'],'--cwd',str(case),'--output-dir',str(run/'worker'),
            '--timeout',str(seconds+30),'--log-limit','1048576','--',cfg['apPython'],'-B',
            str(Path(__file__).resolve()),'serve',str(config),'--run-directory',str(run),'--seconds',str(seconds)],
            stdin=subprocess.DEVNULL,stdout=out,stderr=err,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0,close_fds=True)
    deadline=time.monotonic()+30
    while time.monotonic()<deadline:
        status=room_status(cfg,case)
        if status['ready']:return status
        receipt=run/'worker/result.json'
        if receipt.exists():raise RuntimeError('Room did not start; inspect '+str(receipt))
        time.sleep(.25)
    raise RuntimeError('Room not ready within startup limit; inspect '+str(run))

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('start','status','stop','serve'))
    parser.add_argument('config',type=Path)
    parser.add_argument('--run-directory',type=Path)
    parser.add_argument('--seconds',type=int)
    args=parser.parse_args(argv);cfg,case=configuration(args.config,verify=args.action in ('start','serve'))
    seconds=args.seconds or cfg['durationSeconds']
    if not 1<=seconds<=3300:raise ValueError('Finite room duration must be 1..3300seconds')
    if args.action=='start':result=start(args.config.resolve(),cfg,case,seconds)
    elif args.action=='status':result=room_status(cfg,case)
    elif args.action=='stop':
        result=room_status(cfg,case)
        if result['running']:
            run=Path(result['runDirectory']).resolve()
            if not run.is_relative_to(case/'RoomRuns'):raise ValueError('Invalid owned room directory')
            (run/'stop.request').write_text('Explicit owned background room stop')
    else:
        run=args.run_directory.resolve()
        if not run.is_relative_to(case/'RoomRuns') or not run.is_dir():raise ValueError('Invalid run directory')
        with profile_owner(case/'APSession'):
            write(case/'APSession/owner.json',{'pid':os.getpid(),'runDirectory':str(run),
                'seedId':cfg['seedId'],'nonce':uuid.uuid4().hex})
            logging.basicConfig(level=logging.INFO)
            asyncio.run(serve(cfg,case,run,seconds))
        result=read(run/'state.json')
    print(json.dumps(result,indent=2))
    return 0

if __name__=='__main__':
    try:raise SystemExit(main())
    except Exception as error:
        print('AP room stopped: '+str(error),file=sys.stderr);raise SystemExit(1)
