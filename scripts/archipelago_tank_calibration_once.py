"""Review and run one explicitly authorized, visible Tank Easy visit."""
import argparse
import json
from pathlib import Path
import time

from archipelago_build_foundry import REPO, load_compiler, read
from archipelago_integration_snapshot import sha
import archipelago_playtest_room as room
from archipelago_private_audio import validate as validate_mute
from archipelago_verify_offline_path import write_new
import archipelago_tank_once as native
from archipelago_inspect_toxin_tank_hold import runtime_pins
from native_case_permit import TANK_CALIBRATION_PURPOSE

BASE = REPO / 'build/archipelago'
WORKER = REPO.parent.parent / '46e5/GeneralsAP/scripts/combat_lab_console_worker.py'
POLICY = REPO / 'scripts/native_case_permit.py'
REVIEW = 'runtime-readiness.json'
PLAN = 'launch-easy.json'


def prepare(case):
    cfg, _ = room.configuration(case / 'room-config.json')
    ready = read(case / REVIEW)
    if cfg['kind'] != room.TANK_CALIBRATION or ready['kind'] != 'generalsap_inert_tank_calibration_runtime':
        raise ValueError('Use the pinned, prepared Tank calibration runtime')
    inputs = [case / name for name in (REVIEW, 'runtime-files.json', 'generation.json', 'room-config.json',
                                        'Seed-Slot-Data.generated.json', 'connection-preflight.json')]
    helpers = [Path(__file__), POLICY, Path(native.__file__), Path(room.__file__), WORKER,
               REPO / 'scripts/archipelago_private_audio.py']
    output = {
        'kind': 'generalsap_tank_calibration_easy_one_shot', 'purpose': TANK_CALIBRATION_PURPOSE,
        'caseId': cfg['seedId'] + '-easy', 'caseRoot': str(case), 'playerGeneral': 6,
        'executable': ready['executable'], 'workingDirectory': ready['workingDirectory'],
        'arguments': ready['proposedArgs'], 'audioMode': ready['audioMode'],
        'timeoutSeconds': 900, 'maxLaunches': 1, 'hiddenLaunchAllowed': False,
        'runtimeReadinessSha256': sha(case / REVIEW), 'consoleHelperModule': str(WORKER),
        'inputHashes': {str(path): sha(path) for path in inputs + helpers},
    }
    inspect(case, output)
    write_new(case / PLAN, output)


def inspect(case, plan):
    cfg, _ = room.configuration(case / 'room-config.json')
    ready = read(case / REVIEW)
    private = case / 'Profile/UserData'
    game = case / 'Runtime/Game'
    expected = ['-win', '-userDataDir', str(private) + '\\']
    if (cfg['kind'] != room.TANK_CALIBRATION or plan['caseId'] != cfg['seedId'] + '-easy'
            or Path(plan['caseRoot']) != case or Path(plan['workingDirectory']) != game
            or Path(plan['executable']) != game / 'generalszh.exe' or plan['arguments'] != expected
            or plan['audioMode'] != 'disabled-v1' or plan['playerGeneral'] != 6
            or ready['audioMode'] != plan['audioMode'] or plan['runtimeReadinessSha256'] != sha(case / REVIEW)):
        raise ValueError('Native Easy launch differs from the prepared calibration runtime')
    if any((case / name).exists() for name in ('easy-launch-reserved.json', 'easy-result.json')):
        raise ValueError('This Easy attempt already has an owner or settlement')
    if any(sha(Path(path)) != digest for path, digest in plan['inputHashes'].items()):
        raise ValueError('A reviewed launch input or helper changed')
    validate_mute(private, case / 'Runtime')
    if runtime_pins(read(case / 'runtime-files.json'), read(case / 'Seed-Slot-Data.generated.json')) != ready['pins']:
        raise ValueError('A pinned native, bridge, map, package or seed input changed')
    status = read(case / 'connection-preflight.json')
    if status['seed'] != cfg['seedId'] or not status['loopbackReady'] or status['checkedLocations'] != 0:
        raise ValueError('The local AP connection was not verified at the empty opening')
    if any((private / 'Archipelago' / name).exists()
           for name in ('TankHoldObservation.json', 'Bridge-Outbound.json', 'ArchipelagoState.json')):
        raise ValueError('The Easy visit needs its fresh isolated native profile')
    return cfg


def progress(case, status):
    load_compiler()
    from _foundry_offline.mission_recorder import EARNED_ITEMS

    history = read(case / 'Profile/UserData/Archipelago/Received-Items.json')
    locations = set(status.get('checks', {}).get('0:1', []))
    earned = {entry['sourceLocationId']: entry['apItemId'] for entry in history['items']
              if entry['sourcePlayer'] == 1 and entry['sourceLocationId'] in EARNED_ITEMS}
    return {'checks': sorted(locations), 'matchedEasyRewards': len(earned),
            'earnedEasyBaseline': locations == set(EARNED_ITEMS) and earned == EARNED_ITEMS}


def finish_room(run):
    (run / 'stop.request').write_text('Explicit end of the owned Easy practice visit', encoding='utf-8')
    report = run / 'worker/result.json'
    deadline = time.monotonic() + 25
    while not report.exists() and time.monotonic() < deadline:
        time.sleep(.25)
    closed = read(report)
    if closed['native_exit_code'] != 0 or not closed['owners_closed'] or not closed['job_active_zero']:
        raise ValueError('The owned AP room did not settle cleanly')


def launch(case, plan):
    policy = native.load_module(POLICY, '_tank_once_native_policy')
    cfg = inspect(case, plan)
    if room.room_status(cfg, case)['running']:
        raise ValueError('This room already has a live owner')
    permit = policy.NativeCasePermit(plan['caseId'], plan['executable'], case / PLAN)
    permit.require_args(plan['arguments'])
    permit.reserve()
    write_new(case / 'easy-launch-reserved.json', {'caseId': plan['caseId'], 'purpose': plan['purpose']})
    owned = None
    result = None
    try:
        before = room.start(case / 'room-config.json', cfg, case, 1050)
        owned = Path(before['runDirectory']).resolve()
        if not owned.is_relative_to(case / 'RoomRuns'):
            raise ValueError('Room owner is outside the isolated calibration case')
        if any(before['checks'].values()) or any(before['items'].values()):
            raise ValueError('Re-earn the Easy rewards from the empty room, not a populated save')
        permit.consume()
        native.NATIVE_POLICY = POLICY
        result = native.foreground_game(plan, permit)
        after = room.room_status(cfg, case)
        final = progress(case, after)
        deadline = time.monotonic() + 8
        while not final['earnedEasyBaseline'] and time.monotonic() < deadline:
            time.sleep(.25)
            final = progress(case, room.room_status(cfg, case))
        write_new(case / 'easy-result.json', {'native': result, 'progress': final, 'roomRun': str(owned)})
        print(json.dumps(final, indent=2))
    finally:
        if owned is not None:
            finish_room(owned)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', type=Path)
    parser.add_argument('--launch', action='store_true')
    args = parser.parse_args()
    case = args.case.resolve()
    if case == BASE or not case.is_relative_to(BASE):
        raise ValueError('Use the isolated calibration case below build/archipelago')
    if args.launch:
        launch(case, read(case / PLAN))
    else:
        prepare(case)
        print('REVIEWED_NO_LAUNCH ' + str(case / PLAN))


if __name__ == '__main__':
    main()
