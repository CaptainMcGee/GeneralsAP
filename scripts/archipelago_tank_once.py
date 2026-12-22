"""Check a private Tank launch packet. Execution remains blocked by native policy."""
import argparse
import ctypes as c
import importlib.util
from pathlib import Path
import subprocess
import sys
import time

from archipelago_build_foundry import read
from archipelago_integration_snapshot import sha
from archipelago_stage_tank_runtime import plain_path, verify_layout
from archipelago_verify_offline_path import write_new
import archipelago_private_audio as audio
import archipelago_opening_observation as observation


ITEMS = [{'sequence': 0, 'kind': 'unlock_group', 'groupId': 'Shared_RocketInfantry'}]
OPTIONS = {'startingCashBonus': 0, 'productionMultiplier': 1.0,
           'disableZoomLimit': False, 'starterGenerals': [0, 3, 6]}
NATIVE_POLICY = Path(__file__).resolve().parents[1].parent.parent / '46e5/GeneralsAP/scripts/native_case_permit.py'


def load_module(path, name):
    path = Path(path).resolve()
    if name in sys.modules:
        module = sys.modules[name]
        if Path(module.__file__).resolve() != path:
            raise ValueError('Native helper module identity changed')
        return module
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def profile_check(folder, fixture, slot, recorder=None):
    session = read(folder / 'LocalBridgeSession.json')
    inbound = read(folder / 'Bridge-Inbound.json')
    for document in (session, inbound):
        if any(document.get(k) != slot[k] for k in ('seedId', 'slotName', 'sessionNonce')):
            raise ValueError('Private profile session binding differs')
        if document.get('receivedItems') != ITEMS or document.get('sessionOptions') != OPTIONS:
            raise ValueError('Private profile grants or settings changed')
        for key in ('startingMoneyPolicy','workRewardPolicy','unitSupportPolicy','trapPolicy','unitUnlockPolicy'):
            if document.get(key)!=slot.get(key):
                raise ValueError('Private profile delivery policy changed: '+key)
        for k in ('completedChecks', 'completedLocations', 'capturedBuildingState', 'supplyPileState',
                  'unlockedUnits', 'unlockedBuildings', 'unlockedGroupIds'):
            if document.get(k) != []:
                raise ValueError('Private profile contains extra progress or unlocks: ' + k)
        if document.get('startingGenerals') != [0, 3, 6] or document.get('unlockedGenerals') != [0, 3, 6]:
            raise ValueError('Private profile general selection changed')
    if session.get('lastAppliedReceivedItemSequence') != -1:
        raise ValueError('Private receipt was already consumed')
    if read(folder / 'Seed-Slot-Data.json') != slot or fixture['receivedItems'] != ITEMS:
        raise ValueError('Private slot data differs from the original fixture')
    if (inbound.get('slotDataVersion') != 3 or inbound.get('slotDataPath') != 'Seed-Slot-Data.json'
            or inbound.get('slotDataHash') != 'sha256:' + sha(folder / 'Seed-Slot-Data.json')):
        raise ValueError('Private inbound slot pointer/hash differs')
    expected = {'LocalBridgeSession.json', 'Bridge-Inbound.json', 'Seed-Slot-Data.json', 'Bridge-Events.jsonl'}
    expected.update(observation.check_profile(folder, slot, recorder))
    status_path=folder/'Bridge-Status.json'
    if status_path.exists():
        status=read(status_path)
        keys={'schemaVersion','kind','state','updatedAtUnixSeconds','seedId','slotName','sessionNonce',
            'sourceHash','combatProfileHash','transportOpen','authenticated','itemHistorySynced',
            'acknowledgedLocations','errorCode'}
        if (not isinstance(status,dict) or set(status)!=keys or type(status.get('schemaVersion')) is not int or status.get('schemaVersion')!=1
                or status.get('kind')!='generalsap_bridge_status' or status.get('state')!='disconnected'
                or type(status.get('updatedAtUnixSeconds')) is not int or status['updatedAtUnixSeconds']<=0
                or any(status.get(k) is not False for k in ('transportOpen','authenticated','itemHistorySynced'))
                or status.get('acknowledgedLocations')!=[] or status.get('errorCode')!=''
                or any(status.get(k)!=slot.get(k,'') for k in ('seedId','slotName','sessionNonce','sourceHash','combatProfileHash'))):
            raise ValueError('Private bridge status is not an idle, seed-bound report')
        expected.add('Bridge-Status.json')
    if {p.name for p in folder.iterdir()} != expected:
        raise ValueError('Private bridge folder contains unexpected files')
    return session


def arguments(runtime, user_data):
    return ['-win', '-userDataDir', str(user_data.resolve()) + '\\',
            '-file', 'Maps\\GC_TankGeneral\\GC_TankGeneral.map', '-apSmokeChallenge', '0']


def preflight(plan_path):
    plan_path = plan_path.resolve()
    medium_plan = Path(__file__).resolve().parents[1] / 'build/archipelago/medium-placement-tank-check-20261108-a/launch-plan.json'
    if plan_path == medium_plan:
        return medium_placement_preflight(plan_path)
    case = plan_path.parent
    if (case / 'one-shot-reserved.json').exists() or (case / 'attempt-result.json').exists():
        raise ValueError('This one-shot case is already reserved or attempted; no automatic retry')
    manifest = read(case / 'case-manifest.json')
    if manifest.get('kind') != 'generalsap_private_tank_player_case' or manifest.get('launchAuthorized') is not False:
        raise ValueError('Expected an offline, unapproved player case')
    actual = {p.relative_to(case).as_posix() for p in case.rglob('*') if p.is_file()}
    if actual != set(manifest['files']) | {'case-manifest.json'}:
        raise ValueError('Unexpected or missing private case file')
    for name, expected in manifest['files'].items():
        path = plain_path(case / name, case)
        if sha(path) != expected or path.stat().st_nlink != 1:
            raise ValueError('Private case file changed or is hardlinked: ' + name)
    plan = read(plan_path)
    if (plan.get('kind') != 'generalsap_tank_one_shot_plan' or plan.get('launchAuthorized') is not False
            or plan.get('maxLaunches') != 1 or plan.get('timeoutSeconds') != 600):
        raise ValueError('Unexpected one-shot plan')
    if (Path(plan['nativePolicyModule']).resolve() != NATIVE_POLICY.resolve()
            or Path(plan['consoleHelperModule']).resolve() != (NATIVE_POLICY.parent / 'combat_lab_console_worker.py').resolve()):
        raise ValueError('Unexpected native guard/helper module')
    runtime = Path(plan['runtime']).resolve()
    private = (case / 'Profile/UserData').resolve()
    if (Path(plan['userData']).resolve() != private or Path(plan['executable']).resolve() != runtime / 'Game/generalszh.exe'
            or Path(plan['workingDirectory']).resolve() != runtime / 'Game'
            or plan['arguments'] != arguments(runtime, private)):
        raise ValueError('Launch path, private profile, general or arguments changed')
    runtime_manifest = read(runtime / 'runtime-manifest.json')
    mode = plan.get('audioMode')
    if mode not in (None, audio.MODE):
        raise ValueError('Unknown private audio mode')
    verify_layout(runtime, runtime_manifest, audio.overlay_files() if mode == audio.MODE else None)
    if mode == audio.MODE:
        if plan.get('optionsPresent') is not True or plan.get('audioOverlay') != audio.overlay_files():
            raise ValueError('Muted profile must declare private audio options')
        audio.validate(private, runtime)
    if runtime_manifest['candidateSha256'] != plan['candidateSha256']:
        raise ValueError('Wrong candidate in one-shot plan')
    for path, expected in manifest['sourceLocks'].items():
        if sha(Path(path)) != expected:
            raise ValueError('One-shot source lock changed: ' + path)
    slot = read(runtime / 'Inputs/Seed-Slot-Data.fixture.json')
    recorder = None
    if 'openingObservation' in plan:
        declaration = plan['openingObservation']
        if (not isinstance(declaration, dict) or set(declaration) != {'configuration', 'candidateReceipt'}
                or plan.get('openingCheck', {}).get('initialCash') != 3000):
            raise ValueError('Invalid private recorder declaration')
        recorder = observation.validate(declaration['configuration'], plan['caseId'], slot)
        candidate_path = Path(declaration['candidateReceipt']).resolve()
        candidate_lock = candidate_path.parent/'source-lock.json'
        for path in (candidate_path, candidate_lock):
            if manifest['sourceLocks'].get(str(path)) != sha(path):
                raise ValueError('Recorder candidate is not pinned by this private case')
        receipt = read(candidate_path)
        from archipelago_build_foundry import REPO
        observation.require_candidate(REPO, receipt, read(candidate_lock))
        if (receipt['sha256'] != plan['candidateSha256']
                or receipt.get('sourceLockSha256') != sha(candidate_lock)):
            raise ValueError('Recorder candidate/source identity differs')
    profile_check(private / 'Archipelago', read(runtime / 'Inputs/LocalBridgeSession.fixture.json'), slot, recorder)
    profile_files = {p.relative_to(private).as_posix() for p in private.rglob('*') if p.is_file()}
    expected_profile_files = {'Archipelago/' + name for name in (
            'LocalBridgeSession.json', 'Bridge-Inbound.json', 'Seed-Slot-Data.json', 'Bridge-Events.jsonl')}
    if (private/'Archipelago/Bridge-Status.json').exists():
        expected_profile_files.add('Archipelago/Bridge-Status.json')
    if mode == audio.MODE:
        expected_profile_files.add('Options.ini')
    if recorder is not None:
        expected_profile_files.add('Archipelago/' + observation.FILENAME)
    if profile_files != expected_profile_files:
        raise ValueError('Unapproved saves, settings or test flags in the prepared profile')
    return plan


def medium_placement_preflight(plan_path):
    """One exact prepared 31-check case; no grant fixture or launch authority."""
    case = plan_path.parent
    if any((case / name).exists() for name in ('one-shot-reserved.json', 'attempt-result.json')):
        raise ValueError('Fresh Medium placement case already attempted; no automatic retry')
    plan = read(plan_path)
    runtime = case / 'Runtime'
    private = case / 'Profile/UserData'
    expected_seed = 'GeneralsAP-Medium-Placement-Tank-20261108-a'
    if (plan.get('kind') != 'generalsap_medium_placement_tank_one_shot_plan'
            or plan.get('caseId') != 'medium-placement-tank-check-20261108-a'
            or type(plan.get('playerGeneral')) is not int or plan['playerGeneral'] != 0
            or plan.get('launchAuthorized') is not False or plan.get('maxLaunches') != 1
            or type(plan.get('timeoutSeconds')) is not int or plan['timeoutSeconds'] != 1800
            or plan.get('automaticRetryAllowed') is not False or plan.get('audioMode') != audio.MODE
            or Path(plan.get('runtime', '')).resolve() != runtime
            or Path(plan.get('userData', '')).resolve() != private
            or Path(plan.get('executable', '')).resolve() != runtime / 'Game/generalszh.exe'
            or Path(plan.get('workingDirectory', '')).resolve() != runtime / 'Game'
            or plan.get('arguments') != arguments(runtime, private)
            or Path(plan.get('nativePolicyModule', '')).resolve() != NATIVE_POLICY.resolve()
            or Path(plan.get('consoleHelperModule', '')).resolve() != (NATIVE_POLICY.parent / 'combat_lab_console_worker.py').resolve()):
        raise ValueError('Unexpected exact Medium placement launch plan')
    manifest_path = case / 'materialized-manifest.json'
    if sha(manifest_path) != plan.get('runtimeManifestSha256'):
        raise ValueError('Materialized runtime manifest changed')
    manifest = read(manifest_path)
    if (manifest.get('kind') != 'generalsap_materialized_medium_placement_tank_runtime'
            or manifest.get('launchAuthorized') is not False or manifest.get('launched') is not False
            or manifest.get('retailAssetsMaterialized') is not True or manifest.get('independentCopies') is not True):
        raise ValueError('Expected complete unlaunched independent runtime')
    for folder, key in ((runtime, 'files'), (private, 'profileFiles')):
        actual = {p.relative_to(folder).as_posix() for p in folder.rglob('*') if p.is_file()}
        if actual != set(manifest[key]):
            raise ValueError('Unexpected or missing materialized runtime/profile file')
        for name, digest in manifest[key].items():
            path = plain_path(folder / name, folder)
            if sha(path) != digest or path.stat().st_nlink != 1:
                raise ValueError('Changed or linked materialized file: ' + name)
    for path, digest in plan['helperHashes'].items():
        if sha(Path(path)) != digest:
            raise ValueError('Launch helper changed: ' + path)
    for path, digest in plan['inputHashes'].items():
        if sha(Path(path)) != digest:
            raise ValueError('Launch input changed: ' + path)
    audio.validate(private, runtime)
    slot_path = case / 'candidate/Seed-Slot-Data.generated.json'
    slot = read(slot_path)
    if (slot.get('seedId') != expected_seed or slot.get('slotName') != 'TankMediumPlacement20261108'
            or slot.get('sessionNonce') != expected_seed + ':1' or slot.get('version') != 3
            or slot.get('startingMoneyPolicy', {}).get('initialCash') != 3000
            or slot.get('starterGenerals') != [0, 3, 6]):
        raise ValueError('Fresh 31-check slot identity/settings changed')
    camps = slot.get('maps', {}).get('tank', {}).get('clusters', [])
    if len(camps) != 3 or any(len(camp.get('units', [])) != 8 for camp in camps):
        raise ValueError('Expected the reviewed three eight-root camps')
    placements = read(case / 'candidate/placements.generated.json')
    if len(placements) != 31 or len({row['address'] for row in placements}) != 31:
        raise ValueError('Expected 31 unique actual generated locations')
    profile = private / 'Archipelago'
    if read(profile / 'Seed-Slot-Data.json') != slot:
        raise ValueError('Private slot does not equal generated slot')
    for filename in ('LocalBridgeSession.json', 'Bridge-Inbound.json'):
        doc = read(profile / filename)
        if (any(doc.get(key) != slot[key] for key in ('seedId', 'slotName', 'sessionNonce'))
                or doc.get('receivedItems') != [] or doc.get('completedChecks') != []
                or doc.get('completedLocations') != [] or doc.get('sessionOptions') != OPTIONS
                or doc.get('startingGenerals') != [0, 3, 6] or doc.get('unlockedGenerals') != [0, 3, 6]):
            raise ValueError('Private fresh profile has progress, grants or mismatched settings')
        for key in ('startingMoneyPolicy', 'workRewardPolicy', 'unitSupportPolicy', 'trapPolicy', 'unitUnlockPolicy'):
            if doc.get(key) != slot.get(key):
                raise ValueError('Private delivery policy changed: ' + key)
    inbound = read(profile / 'Bridge-Inbound.json')
    if (inbound.get('slotDataVersion') != 3 or inbound.get('slotDataPath') != 'Seed-Slot-Data.json'
            or inbound.get('slotDataHash') != 'sha256:' + sha(slot_path)):
        raise ValueError('Native slot pointer/hash changed')
    if sha(runtime / 'Game/generalszh.exe') != plan['candidateSha256']:
        raise ValueError('Prepared native binary differs')
    return plan


def foreground_game(plan, permit):
    # Every path into GUI creation must pass the unchanged native guard first.
    policy = load_module(NATIVE_POLICY, '_tank_once_native_policy')
    policy.require_permit(permit)
    permit.validate()
    if read(permit.inputs) != plan or Path(permit.executable).resolve() != Path(plan['executable']).resolve():
        raise ValueError('Foreground launch does not match the fresh permit')
    worker = load_module(plan['consoleHelperModule'], '_tank_once_kernel_types')
    k = worker._kernel()
    job = process = thread = None
    assigned = False
    started = time.monotonic()
    try:
        job = worker._check(k.CreateJobObjectW(None, None))
        limits = worker.JOB_LIMIT()
        limits.basic.flags = 0x2000  # Kill only this owned job on close; no breakaway.
        worker._check(k.SetInformationJobObject(job, 9, c.byref(limits), c.sizeof(limits)))
        startup = worker.STARTUPEX()
        startup.startup.cb = c.sizeof(worker.STARTUP)
        startup.startup.flags, startup.startup.show = 1, 1  # SW_SHOWNORMAL, never hidden.
        pi = worker.PROCESS()
        command = c.create_unicode_buffer(subprocess.list2cmdline([plan['executable'], *plan['arguments']]))
        permit.validate()
        # CREATE_SUSPENDED lets us establish exact ownership before any game code runs.
        worker._check(k.CreateProcessW(plan['executable'], command, None, None, False, 4,
            None, plan['workingDirectory'], c.byref(startup), c.byref(pi)))
        process, thread = pi.process, pi.thread
        worker._check(k.AssignProcessToJobObject(job, process))
        assigned = True
        if k.ResumeThread(thread) == 0xffffffff:
            raise c.WinError(c.get_last_error())
        k.CloseHandle(thread)
        thread = None
        waited = k.WaitForSingleObject(process, plan['timeoutSeconds'] * 1000)
        if waited not in (0, 258):
            raise RuntimeError('Unexpected owned-game wait result')
        timed_out = waited == 258
        if timed_out:
            worker._check(k.TerminateJobObject(job, 124))
            worker._check(k.WaitForSingleObject(process, 10000) == 0)
        code = worker.w.DWORD()
        worker._check(k.GetExitCodeProcess(process, c.byref(code)))
        account = worker.ACCOUNT()
        worker._check(k.QueryInformationJobObject(job, 1, c.byref(account), c.sizeof(account), None))
        descendants = account.active != 0
        if descendants:
            worker._check(k.TerminateJobObject(job, 125))
            deadline = time.monotonic() + 5
            while account.active and time.monotonic() < deadline:
                time.sleep(.05)
                worker._check(k.QueryInformationJobObject(job, 1, c.byref(account), c.sizeof(account), None))
            if account.active:
                raise RuntimeError('Owned game job did not settle after termination')
        return {'status': 'timeout' if timed_out else 'exited', 'exitCode': code.value,
                'pid': pi.pid, 'timedOut': timed_out, 'descendantsTerminated': descendants,
                'elapsedSeconds': round(time.monotonic() - started, 3)}
    finally:
        if process and not assigned:
            k.TerminateProcess(process, 126)  # Only the exact still-suspended owned child.
            k.WaitForSingleObject(process, 10000)
        for handle in (thread, job, process):
            if handle:
                k.CloseHandle(handle)


def medium_foreground_game(plan, permit):
    """Start only this prepared room after the unchanged foreground permit gate."""
    policy = load_module(NATIVE_POLICY, '_tank_once_native_policy')
    policy.require_permit(permit)
    permit.validate()
    room = load_module(Path(__file__).with_name('archipelago_playtest_room.py'), '_medium_prepared_room')
    config_path = Path(plan['roomConfig']).resolve()
    cfg, case = room.configuration(config_path)
    started = False
    try:
        status = room.start(config_path, cfg, case, cfg['durationSeconds'])
        started = True
        if not status['ready']:
            raise ValueError('Prepared fresh AP room did not become ready')
        private = case / 'Profile/UserData/Archipelago'
        actual = read(private / 'Seed-Slot-Data.json')
        canonical = read(case / 'CanonicalNetworkSlot.generated.json')
        if actual != canonical:
            raise ValueError('Real Connected slot differs from reviewed canonical generated slot')
        bridge = read(private / 'Bridge-Status.json')
        if (bridge.get('state') != 'connected' or bridge.get('authenticated') is not True
                or bridge.get('itemHistorySynced') is not True
                or any(bridge.get(key) != actual[key] for key in ('seedId', 'slotName', 'sessionNonce', 'sourceHash', 'combatProfileHash'))):
            raise ValueError('Prepared real AP bridge identity/readiness mismatch')
        return foreground_game(plan, permit)
    finally:
        if started:
            status = room.room_status(cfg, case)
            if status['running']:
                run = Path(status['runDirectory']).resolve()
                if not run.is_relative_to(case / 'RoomRuns'):
                    raise ValueError('Refusing to stop an unrelated room')
                (run / 'stop.request').write_text('Owned fresh Tank one-shot ended; preserve AP/session/save')
                deadline = time.monotonic() + 25
                while room.room_status(cfg, case)['running'] and time.monotonic() < deadline:
                    time.sleep(.25)
                if room.room_status(cfg, case)['running']:
                    raise RuntimeError('Owned AP room did not stop; preserve evidence and inspect its finite worker')


def perform_once(plan_path, plan, permit, runner):
    case = plan_path.parent
    permit.validate()
    permit.reserve()
    marker_created = False
    try:
        write_new(case / 'one-shot-reserved.json', {'caseId': plan['caseId'],
            'planSha256': sha(plan_path), 'automaticRetryAllowed': False})
        marker_created = True
        permit.consume()
        permit.validate()
        result = runner(plan, permit)
    except BaseException as error:
        if marker_created and not (case / 'attempt-result.json').exists():
            write_new(case / 'attempt-result.json', {'status': 'interrupted_or_failed', 'error': str(error),
                'caseId': plan['caseId'], 'automaticRetryAllowed': False})
        raise
    else:
        write_new(case / 'attempt-result.json', {**result, 'caseId': plan['caseId'], 'automaticRetryAllowed': False})
        return result
    finally:
        # Never clear a changed or unrelated coordinator reservation.
        if permit.reserved and permit.reservation.exists() and permit.reservation.read_bytes() == permit.snapshot:
            permit.reservation.unlink()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', required=True, type=Path)
    parser.add_argument('--launch', action='store_true')
    args = parser.parse_args(argv)
    if args.launch:
        # Refuse BEFORE reservations, mutable profile reads, imports of Win32 helpers, or GUI creation.
        policy = load_module(NATIVE_POLICY, '_tank_once_native_policy')
        policy.enforce_background_only_policy(foreground_plan=args.plan.resolve())
    plan = preflight(args.plan)
    if not args.launch:
        print('Offline check passed. Prepared profile verified; no game, flags or launch reservation.')
        return 0
    permit = policy.NativeCasePermit(plan['caseId'], plan['executable'], args.plan.resolve())
    permit.require_args(['--plan', str(args.plan.resolve()), '--launch'])
    runner = medium_foreground_game if plan.get('kind') == 'generalsap_medium_placement_tank_one_shot_plan' else foreground_game
    result = perform_once(args.plan.resolve(), plan, permit, runner)
    return 0 if result['status'] == 'exited' and result['exitCode'] == 0 else 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, RuntimeError, OSError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(2)
