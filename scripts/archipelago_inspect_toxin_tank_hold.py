"""Bind or inspect a Toxin/Tank visit with local, read-only evidence inputs."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import sys
import uuid
from zipfile import ZipFile

from archipelago_build_foundry import REPO, load_compiler
from wnd_workbench import parse_big_index

if '_foundry_offline' not in sys.modules:
    load_compiler()
from _foundry_offline.mission_recorder import (MAX_ROWS, MAX_ROW_BYTES, EARNED_ITEMS, _json,
    inspect_toxin_tank_visit, prepare_toxin_tank_binding)


def _hash(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _archive_hash(archive, name):
    with archive.open(name) as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _file(path, limit=8 * 1024 * 1024):
    with Path(path).open('rb') as stream:
        raw = stream.read(limit + 1)
    if not raw or len(raw) > limit:
        raise ValueError(f'Missing or oversized evidence file {Path(path).name}')
    return raw


def _document(path):
    return _json(_file(path).decode('utf-8-sig'))


def _map_hash(spec, runtime, data):
    if isinstance(spec, str):
        map_path = Path(spec).resolve(strict=True)
        if map_path.name.casefold() != 'gc_tankgeneral.map' or not map_path.is_relative_to(runtime):
            raise ValueError('Tank map must be GC_TankGeneral in the reviewed runtime')
        return _hash(map_path)
    name = spec['member'].replace('\\', '/')
    archive = runtime / spec['archive']
    if spec['archive'] not in data or not name.casefold().endswith('/gc_tankgeneral.map'):
        raise ValueError('Tank map archive or member lacks a runtime binding')
    entries = [(offset, size) for candidate, offset, size in parse_big_index(archive)
               if candidate.casefold() == name.casefold()]
    if len(entries) != 1:
        raise ValueError('Missing or ambiguous Tank map member in the specified retail archive')
    offset, size = entries[0]
    if size <= 0 or size > 16 * 1024 * 1024 or offset + size > archive.stat().st_size:
        raise ValueError('Invalid Tank map archive member size')
    with archive.open('rb') as stream:
        stream.seek(offset)
        payload = stream.read(size)
    loose = (runtime / name).resolve()
    if not loose.is_relative_to(runtime) or (loose.is_file() and _file(loose, 16 * 1024 * 1024) != payload):
        raise ValueError('Tank map archive member differs from the loose runtime map at the same logical path')
    return hashlib.sha256(payload).hexdigest()


def runtime_pins(spec, slot):
    runtime = Path(spec['runtimeRoot']).resolve(strict=True)
    package = Path(spec['package'])
    executable = runtime / 'generalszh.exe'
    bridge = Path(spec['bridgeRoot']).resolve(strict=True)
    data = {}
    for relative in spec['loadedData']:
        path = (runtime / relative).resolve(strict=True)
        actual = path.relative_to(runtime).as_posix()
        if actual != relative or actual in data:
            raise ValueError('Duplicate, linked or non-canonical loaded data path')
        data[actual] = _hash(path)
    if not data:
        raise ValueError('Missing named loaded-data files')
    with ZipFile(package) as archive:
        if len(archive.namelist()) != len(set(archive.namelist())):
            raise ValueError('Duplicate player package members')
        executable_hash = _hash(executable)
        if executable_hash != _archive_hash(archive, 'payload/Game/generalszh.exe'):
            raise ValueError('The runtime executable differs from the release payload')
        for name in archive.namelist():
            base = 'payload/Game/'
            if name.startswith(base) and not name.endswith('/') and name.casefold().endswith(('.ini', '.big', '.wnd', '.csf', '.str')):
                if data.get(name.removeprefix(base)) != _archive_hash(archive, name):
                    raise ValueError('Loaded data differs from packaged overlay member ' + name)
        files = ('GeneralsAPBridge.exe', 'GeneralsAPBridge.dll', 'GeneralsAPBridge.deps.json',
                 'GeneralsAPBridge.runtimeconfig.json')
        bridge_hashes = {name: _hash(bridge / name) for name in files}
        if any(_archive_hash(archive, 'payload/Bridge/' + name) != digest for name, digest in bridge_hashes.items()):
            raise ValueError('Managed bridge differs from the release payload')
        member = 'payload/APWorld/generalszh.apworld'
        if archive.getinfo(member).file_size > 32 * 1024 * 1024:
            raise ValueError('Oversized APWorld payload')
        world_bytes = archive.read(member)
        world_hash = hashlib.sha256(world_bytes).hexdigest()
        if world_hash != _hash(spec['apWorld']):
            raise ValueError('The room APWorld differs from the release payload')
        with ZipFile(io.BytesIO(world_bytes)) as world:
            content = _json(world.read('generalszh/data/foundry-content.json'))
    for key in ('sourceHash', 'combatProfileHash'):
        if content[key] != slot[key]:
            raise ValueError('The active slot differs from the packaged APWorld in ' + key)
    return {'packageSha256': _hash(package), 'apWorldSha256': world_hash,
        'executableSha256': executable_hash, 'mapSha256': _map_hash(spec['map'], runtime, data),
        'loadedDataSha256': hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest(),
        'bridgeSha256': hashlib.sha256(json.dumps(bridge_hashes, sort_keys=True).encode()).hexdigest(),
        'roomSeedSha256': _hash(spec['roomSeed'])}


def room_receipt(path, binding):
    """Read original selected AP packets from the same authenticated connection."""
    raw = _file(path)
    directions = {'Connected': 'received', 'LocationChecks': 'sent', 'RoomUpdate': 'received'}
    connected = None
    submitted, acknowledged = set(), set()
    for line in raw.splitlines():
        record = _json(line)
        packet = record['packet']
        command = packet['cmd']
        if directions.get(command) != record['direction'] or command not in directions:
            raise ValueError('Expected only Connect result, LocationChecks and RoomUpdate packet records')
        if command == 'Connected':
            if connected is not None or packet['slot'] != binding['apPlayer']:
                raise ValueError('Room trace crosses authenticated slots or connections')
            slot = packet['slot_data']
            if any(slot.get(key) != value for key, value in binding['identity'].items()):
                raise ValueError('The room trace identifies another seed, slot or session')
            connected = set(packet['checked_locations'])
            if connected != set(EARNED_ITEMS):
                raise ValueError('The authenticated room baseline differs from the eight Easy checks')
        elif connected is None:
            raise ValueError('Room trace must start with the authenticated Connected packet')
        elif command == 'LocationChecks':
            submitted.update(packet['locations'])
        else:
            acknowledged.update(set(packet.get('checked_locations', ())).intersection(submitted) - connected)
    if connected is None:
        raise ValueError('Missing initial checked-location snapshot from the authenticated server')
    return {**binding['identity'], 'runId': binding['runId'], 'player': binding['apPlayer'],
        'roomSeedSha256': binding['runtimePins']['roomSeedSha256'], 'checkedBefore': sorted(connected),
        'submitted': sorted(submitted), 'acknowledged': sorted(acknowledged),
        'source': 'authenticated-ap-packets', 'sourceSha256': hashlib.sha256(raw).hexdigest()}


def status_receipt(before_file, after_file, binding):
    """Join packet-derived, server-only IDs from one private bridge instance."""
    before_raw, after_raw = _file(before_file), _file(after_file)
    before, after = (_json(raw.decode('utf-8-sig')) for raw in (before_raw, after_raw))
    for status in (before, after):
        if (status.get('schemaVersion') != 2 or status.get('kind') != 'generalsap_bridge_status'
                or status.get('state') != 'connected'
                or any(status.get(key) is not True for key in ('transportOpen', 'authenticated', 'itemHistorySynced'))
                or any(status.get(key) != value for key, value in binding['identity'].items())
                or not isinstance(status.get('bridgeInstanceId'), str) or not status['bridgeInstanceId']
                or type(status.get('updatedAtUnixSeconds')) is not int
                or not isinstance(status.get('acknowledgedLocations'), list)
                or any(type(value) is not int for value in status['acknowledgedLocations'])):
            raise ValueError('Bridge status is not an authenticated snapshot of the bound private session')
    old, new = set(before['acknowledgedLocations']), set(after['acknowledgedLocations'])
    if (old != set(EARNED_ITEMS) or not new.issuperset(old)
            or before['bridgeInstanceId'] != after['bridgeInstanceId']
            or before['updatedAtUnixSeconds'] >= after['updatedAtUnixSeconds']):
        raise ValueError('Bridge status differs in earned baseline, private instance, time or acknowledgement continuity')
    return {**binding['identity'], 'runId': binding['runId'], 'player': binding['apPlayer'],
        'roomSeedSha256': binding['runtimePins']['roomSeedSha256'], 'checkedBefore': sorted(old),
        'acknowledged': sorted(new - old), 'submitted': None, 'source': 'private-bridge-server-status',
        'sourceSha256': hashlib.sha256(before_raw + b'\0' + after_raw).hexdigest()}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    for action in ('bind', 'inspect'):
        command = commands.add_parser(action)
        command.add_argument('--runtime-files', type=Path, required=True)
        command.add_argument('--slot-data', type=Path, required=True)
        command.add_argument('--opening-history', type=Path, required=True)
    bind = commands.choices['bind']
    bind.add_argument('--player', type=int, required=True)
    bind.add_argument('--out', type=Path, required=True, help='Fresh review output directory under build/archipelago')
    inspect = commands.choices['inspect']
    inspect.add_argument('--binding', type=Path, required=True)
    inspect.add_argument('--observation', type=Path, required=True)
    inspect.add_argument('--settlement', type=Path, required=True)
    inspect.add_argument('--native-outbound', type=Path)
    inspect.add_argument('--bridge-inbound', type=Path)
    inspect.add_argument('--room-trace', type=Path)
    inspect.add_argument('--bridge-status-before', type=Path)
    inspect.add_argument('--bridge-status-after', type=Path)
    args = parser.parse_args(argv)
    try:
        slot_data = _file(args.slot_data)
        runtime_files = _document(args.runtime_files)
        pins = runtime_pins(runtime_files, _json(slot_data))
        history = _document(args.opening_history)
        if args.action == 'bind':
            binding = prepare_toxin_tank_binding(slot_data, history, pins, uuid.uuid4().hex, args.player)
            out = args.out.resolve()
            base = REPO / 'build/archipelago'
            protected = [Path(runtime_files[key]).resolve() for key in ('runtimeRoot', 'bridgeRoot')]
            protected.extend((args.slot_data.resolve().parent, args.opening_history.resolve().parent))
            if (not out.is_relative_to(base) or out == base
                    or any(out.is_relative_to(directory) for directory in protected)):
                raise ValueError('Choose a fresh review output directory under build/archipelago')
            out.mkdir(parents=True)
            for name, value in [('binding.json', binding), ('TankHoldObservation.json', binding['configuration'])]:
                with (out / name).open('x', encoding='utf-8') as stream:
                    json.dump(value, stream, indent=2)
                    stream.write('\n')
            print(out)
            return 0
        binding = _document(args.binding)
        if binding != prepare_toxin_tank_binding(slot_data, history, pins, binding['runId'], binding['apPlayer']):
            raise ValueError('Binding differs from checked original slot, inventory and runtime')
        status_files = (args.bridge_status_before, args.bridge_status_after)
        if (any(status_files) and not all(status_files)) or (args.room_trace and any(status_files)):
            raise ValueError('Provide either a room trace or both private bridge status snapshots')
        server = (room_receipt(args.room_trace, binding) if args.room_trace else
                  status_receipt(*status_files, binding) if all(status_files) else None)
        medium = (args.native_outbound, args.bridge_inbound, server)
        if any(medium) and not all(medium):
            raise ValueError('Provide the native outbound, managed inbound and one server acknowledgement source')
        report = inspect_toxin_tank_visit(_file(args.observation, MAX_ROWS * MAX_ROW_BYTES), binding,
            pins, _document(args.settlement), _document(args.native_outbound) if args.native_outbound else None,
            _document(args.bridge_inbound) if args.bridge_inbound else None,
            server)
        print(json.dumps(report, indent=2))
        return 0 if report['holdChecksMatched'] else 2
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.exit(2, str(exc) + '\n')


if __name__ == '__main__':
    raise SystemExit(main())
