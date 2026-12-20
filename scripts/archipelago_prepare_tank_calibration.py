"""Generate a private Tank calibration room with the standard Archipelago writer.

The archived Tank checks determine placements. New progress starts empty. The
local completion rule is a milestone marker and never becomes release logic.
"""
from argparse import ArgumentParser
from collections import Counter
import json
import os
from pathlib import Path
import shutil
import sys
from zipfile import ZipFile

from archipelago_build_foundry import REPO, read
from archipelago_integration_snapshot import sha
from archipelago_playtest_room import load_core, SAVE_PIN, TANK_CALIBRATION
from archipelago_verify_offline_path import write_new

BASE = REPO / 'build/archipelago'
ARCHIVE = BASE / 'medium-placement-tank-check-20261108-a/candidate'
RELEASE = BASE / 'release-implementation-20261204-a'
PACKAGE = RELEASE / 'player-inspection/package/GeneralsAP-0.1.2-local-player-inspection.zip'
SLOT_NAME = 'TankCalibration'
ARMY = [0, 3, 6]
ENTRY = {'schemaVersion': 1, 'mode': 'shared', 'startingGeneral': 6,
         'startingOpponent': 'tank', 'enabledGenerals': ARMY}
MEDIUM_REWARDS = {270040007: 270100012, 270040008: 270100004}


def stage_world(out):
    source = RELEASE / 'current-apworld'
    with ZipFile(PACKAGE) as package:
        if (source / 'generalszh.apworld').read_bytes() != package.read('payload/APWorld/generalszh.apworld'):
            raise ValueError('Calibration requires the APWorld bound to the inspection package')
        if read(source / 'generalszh/data/foundry-content.json')['combatProfileHash'] != \
                json.loads(package.read('payload/Docs/Native-Build-Receipt.json').decode('utf-8-sig'))['combatProfileHash']:
            raise ValueError('Calibration content differs from the pinned native combat profile')
    shutil.copytree(source, out / 'APWorld')
    return read(out / 'APWorld/generalszh/data/foundry-content.json')


def generate_room(out, core, content, seed, seed_name, player):
    from BaseClasses import Item, ItemClassification, Location, Region
    from Generate import main as roll_options, mystery_argparse
    from Main import main as generate_ap
    from worlds.AutoWorld import AutoWorldRegister
    from worlds.generalszh import GeneralsZHWorld
    from worlds.generalszh.constants import mission_victory_location_id
    from worlds.generalszh.foundry_content import build_seed_data
    from worlds.generalszh.free_upgrades import POLICY
    from worlds.generalszh.mission_entries import starting_items
    from worlds.generalszh.mission_recorder import EARNED_ITEMS
    from worlds.generalszh.permanent_rewards import RewardPolicy

    source_slot = read(ARCHIVE / 'Seed-Slot-Data.generated.json')
    slot = build_seed_data(content, seed_name, SLOT_NAME, f'{seed_name}:1',
                           starter_generals=tuple(ARMY), reward_policy=RewardPolicy(initial_cash=5000).to_dict(),
                           promotion_policy=source_slot['promotionPolicy'], upgrade_policy=POLICY, entry_policy=ENTRY)
    if slot['maps']['tank'] != source_slot['maps']['tank']:
        raise ValueError('Released Tank root data differs from the played archive')
    camps = {camp['tier']: camp for camp in content['camps'] if camp['mapKey'] == 'tank'}
    if {tier: len(camp['units']) for tier, camp in camps.items()} != dict(easy=8, medium=8, hard=8):
        raise ValueError('Expected the three archived eight-root Tank camps')
    tiers = {tier: {root['apLocationId'] for root in camp['units']} for tier, camp in camps.items()}
    addresses = set.union(*tiers.values(), {mission_victory_location_id('tank')})
    rows = {row['address']: row for row in read(ARCHIVE / 'placements.generated.json')
            if row['address'] in addresses}
    if (set(rows) != addresses or tiers['easy'] != set(EARNED_ITEMS)
            or any(rows[loc]['itemId'] != item for loc, item in (EARNED_ITEMS | MEDIUM_REWARDS).items())):
        raise ValueError('Historical Tank placements or earned rewards differ')

    first = Counter(rows[loc]['item'] for loc in tiers['easy'])
    medium = Counter(rows[loc]['item'] for loc in tiers['medium'])
    world_type = GeneralsZHWorld
    for row in rows.values():
        if (world_type.item_name_to_id.get(row['item']) != row['itemId']
                or world_type.location_name_to_id.get(row['name']) != row['address']):
            raise ValueError('Historical placement differs from the current AP IDs: ' + row['name'])

    class TankCalibrationWorld(GeneralsZHWorld):
        # Only this generator invocation registers the local rules.
        def generate_early(self):
            if self.player != 1 or self.options.initial_cash.value != 5000 or self.options.start_inventory.value:
                raise ValueError('Calibration requires one slot and no extra starting inventory')
            for name in starting_items(ENTRY):
                self.multiworld.push_precollected(self.calibration_item(name))

        def calibration_item(self, name):
            return Item(name, ItemClassification.progression, self.item_name_to_id[name], self.player)

        def create_regions(self):
            menu = Region('Menu', self.player, self.multiworld)
            tank = Region('Tank Calibration', self.player, self.multiworld)
            self.multiworld.regions.extend((menu, tank))
            menu.connect(tank, 'Toxin enters Tank')
            for loc, row in sorted(rows.items()):
                tank.locations.append(Location(self.player, row['name'], loc, tank))

        def create_items(self):
            for location in self.multiworld.get_locations(self.player):
                location.place_locked_item(self.calibration_item(rows[location.address]['item']))

        def set_rules(self):
            def owns(state, requirements):
                return all(state.has(name, self.player, count) for name, count in requirements.items())

            for location in self.multiworld.get_locations(self.player):
                if location.address in tiers['medium']:
                    location.access_rule = lambda state: owns(state, first)
                elif location.address not in tiers['easy']:
                    location.access_rule = lambda state: owns(state, first + medium)
            self.multiworld.completion_condition[self.player] = lambda state: owns(state, first + medium)

        def fill_slot_data(self):
            return slot

    registry = AutoWorldRegister.world_types
    registry[world_type.game] = TankCalibrationWorld
    try:
        args = mystery_argparse(['--player_files_path', str(player.parent), '--weights_file_path', 'weights.yaml',
                                 '--meta_file_path', 'meta.yaml', '--outputpath', str(out / 'Generated'),
                                 '--seed', str(seed), '--multi', '1', '--spoiler', '0', '--plando', ''])
        args.race = False
        args, rolled_seed = roll_options(args)
        args.outputname = seed_name
        multi = generate_ap(args, seed=rolled_seed, baked_server_options={
            'host': '127.0.0.1', 'disable_item_cheat': True, 'password': None, 'server_password': None})
    finally:
        registry[world_type.game] = world_type

    archive, = (out / 'Generated').glob('*.zip')
    ctx = core.Context('127.0.0.1', 0, None, None, 1, 10, False,
                       'disabled', 'disabled', 'disabled', 'disabled', 0, 2, False)
    ctx.load(str(archive), False)
    if ctx.seed_name != seed_name:
        raise ValueError('AP writer changed the seed identity')
    if json.dumps(ctx.slot_data[1], sort_keys=True) != json.dumps(slot, sort_keys=True):
        raise ValueError('AP writer changed the slot data')
    if set(ctx.locations[1]) != addresses:
        raise ValueError('AP writer changed the selected Tank check IDs')
    if any(ctx.location_checks.values()) or any(ctx.received_items.values()):
        raise ValueError('The fresh AP calibration room has earned progress')
    if not multi.can_beat_game():
        raise ValueError('AP cannot reach its calibration completion condition')
    if any(ctx.locations[1][loc][:2] != (row['itemId'], 1) for loc, row in rows.items()):
        raise ValueError('AP writer changed the archived location rewards')
    starters = sorted(world_type.item_name_to_id[item] for item in starting_items(ENTRY))
    if sorted(item.item for item in ctx.start_inventory[1]) != starters:
        raise ValueError('AP room starts with something other than the Toxin and Tank entry permissions')
    return archive, ctx, slot, rows, starters


def stage_runtime(out, port):
    from stat import FILE_ATTRIBUTE_REPARSE_POINT
    import subprocess
    from archipelago_private_audio import MASTER, MODE, OPTIONS, OVERLAY, validate as validate_mute
    from archipelago_stage_tank_runtime import collect_assets, plain_path
    from archipelago_inspect_toxin_tank_hold import runtime_pins
    from archipelago_playtest_room import configuration

    receipt = read(out / 'generation.json')
    archive = (out / receipt['seedArchive']).resolve(strict=True)
    world = out / 'APWorld/generalszh.apworld'
    if (receipt['kind'] != TANK_CALIBRATION or receipt['checkedLocations'] or receipt['earnedItems']
            or not archive.is_relative_to(out / 'Generated') or sha(archive) != receipt['seedSha256']
            or sha(world) != receipt['apWorldSha256'] or sha(PACKAGE) != receipt['packageSha256']):
        raise ValueError('Use an intact generated calibration case with an empty history')
    if not 1024 <= port <= 65535:
        raise ValueError('Use an unprivileged loopback port')

    retail = Path(r'C:\Program Files (x86)\Steam\steamapps\common\Command & Conquer Generals - Zero Hour')
    assets = collect_assets(retail)
    assets['Game.dat'] = plain_path(retail / 'Game.dat', retail)
    size = sum(asset.stat().st_size for asset in assets.values())
    if shutil.disk_usage(out).free < size + 2 * 1024**3:
        raise ValueError('Insufficient space for the isolated runtime and 2 GiB reserve')

    runtime = out / 'Runtime'
    game = runtime / 'Game'
    bridge = runtime / 'Bridge'
    private = out / 'Profile/UserData'
    if runtime.exists() or (out / 'Profile').exists() or (out / 'room-config.json').exists():
        raise ValueError('Use a calibration case with no staged runtime or player profile')
    game.mkdir(parents=True, exist_ok=False)
    bridge.mkdir(exist_ok=False)
    for rel, source in assets.items():
        dest = game / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)

    with ZipFile(PACKAGE) as payload:
        for entry in payload.infolist():
            if entry.is_dir():
                continue
            if entry.filename.startswith('payload/Game/'):
                dest = game / entry.filename.removeprefix('payload/Game/')
                if dest.name == 'Run-GeneralsAP.cmd':
                    continue
                parent = game
            elif entry.filename.startswith('payload/Bridge/'):
                dest = bridge / entry.filename.removeprefix('payload/Bridge/')
                parent = bridge
            else:
                continue
            if not dest.resolve().is_relative_to(parent) or '..' in Path(entry.filename).parts:
                raise ValueError('Overlay member escapes the isolated runtime')
            dest.parent.mkdir(parents=True, exist_ok=True)
            with payload.open(entry) as source, dest.open('xb') as target:
                shutil.copyfileobj(source, target)
    bridge_exe = bridge / 'GeneralsAPBridge.exe'
    setup = subprocess.run([str(bridge_exe), '--prepare-player-clone', str(game)],
                           capture_output=True, text=True, timeout=60)
    if setup.returncode != 0:
        raise ValueError('Player clone preparation failed: ' + setup.stderr.strip())

    mute = runtime / OVERLAY
    mute.parent.mkdir(parents=True, exist_ok=True)
    with mute.open('xb') as stream:
        stream.write(MASTER)
    profile = private / 'Archipelago'
    profile.mkdir(parents=True, exist_ok=False)
    with (private / 'Options.ini').open('xb') as stream:
        stream.write(OPTIONS)
    validate_mute(private, runtime)
    source_slot = out / 'Seed-Slot-Data.generated.json'
    shutil.copyfile(source_slot, profile / 'Seed-Slot-Data.json')

    data = []
    for path in game.rglob('*'):
        if path.is_symlink() or path.stat().st_file_attributes & FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError('Runtime contains a linked file')
        if path.is_file() and path.suffix.lower() in ('.big', '.ini', '.wnd', '.str', '.csf'):
            data.append(path.relative_to(game).as_posix())
    runtime_files = {'package': str(PACKAGE), 'apWorld': str(world), 'runtimeRoot': str(game),
                     'bridgeRoot': str(bridge), 'roomSeed': str(archive), 'loadedData': sorted(data),
                     'map': {'archive': 'MapsZH.big', 'member': 'Maps/GC_TankGeneral/GC_TankGeneral.map'}}
    pins = runtime_pins(runtime_files, read(source_slot))
    write_new(out / 'runtime-files.json', runtime_files)
    write_new(out / 'runtime-readiness.json', {
        'kind': 'generalsap_inert_tank_calibration_runtime', 'pins': pins, 'setup': setup.stdout.strip(),
        'audioMode': MODE, 'workingDirectory': str(game), 'executable': str(game / 'generalszh.exe'),
        'proposedArgs': ['-win', '-userDataDir', str(private) + '\\'],
        'nativeVisitOrder': ['Toxin Tank Easy', 'Toxin Tank Hold', 'Toxin Tank Medium after recovery'],
        'gameStarted': False, 'serverStarted': False, 'launchAuthorized': False,
        'nativeProgressWritten': False})

    dotnet = Path(shutil.which('dotnet') or '').resolve(strict=True)
    if not dotnet.is_file():
        raise ValueError('Existing .NET runtime is required for the owned AP bridge')
    worker = REPO.parent.parent / '46e5/GeneralsAP/scripts/combat_lab_console_worker.py'
    host = out / 'host.yaml'
    paths = [archive, world, dotnet, worker, host, source_slot,
             Path(__file__).with_name('archipelago_playtest_room.py'), *bridge.iterdir()]
    cfg = {**{key: receipt[key] for key in ('kind', 'seedArchive', 'seedSha256', 'seedId', 'slotName',
                                             'sourceHash', 'combatProfileHash')},
           'host': '127.0.0.1', 'port': port, 'apRoot': str(BASE / 'archipelago-worktree'),
           'python': sys.executable, 'apPython': sys.executable, 'bridgeDll': str(bridge / 'GeneralsAPBridge.dll'),
           'dotnet': str(dotnet), 'worker': str(worker), 'hostSettings': str(host), 'durationSeconds': 1200,
           'legacySaveSha256': None, 'inputHashes': {str(path): sha(path) for path in paths}}
    config = out / 'room-config.json'
    write_new(config, cfg)
    configuration(config)
    print(f'Staged the pinned Tank runtime and dormant loopback room at {out}.')


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--seed', type=int, default=2026120402)
    parser.add_argument('--stage-runtime', action='store_true', help='Prepare the runtime of an existing calibration case')
    parser.add_argument('--port', type=int, default=38741, help='Loopback port for the prepared room')
    args = parser.parse_args()
    out = args.out.resolve()
    if out == BASE or not out.is_relative_to(BASE):
        raise ValueError('Choose a new calibration directory below build/archipelago')
    if args.stage_runtime:
        stage_runtime(out, args.port)
        return
    out.mkdir(parents=True, exist_ok=False)
    (out / 'APData').mkdir()
    content = stage_world(out)
    cfg = {'apRoot': str(BASE / 'archipelago-worktree'), 'hostSettings': str(out / 'host.yaml'),
           'sourceHash': content['sourceHash']}
    (out / 'host.yaml').write_text('{}\n', encoding='utf-8')
    os.environ['SKIP_REQUIREMENTS_UPDATE'] = '1'
    sys.dont_write_bytecode = True

    def offline(event, event_args):
        if event in ('socket.connect', 'socket.bind', 'socket.getaddrinfo', 'socket.sendto', 'urllib.Request'):
            raise RuntimeError('Calibration preparation cannot access the network: ' + event)

    sys.addaudithook(offline)
    core = load_core(cfg, out)
    player = out / 'Players/Calibration.json'
    player.parent.mkdir()
    write_new(player, {'name': SLOT_NAME, 'game': 'Command & Conquer Generals: Zero Hour',
                       'Command & Conquer Generals: Zero Hour': {'initial_cash': 5000}})
    seed_name = f'Tank-Calibration-{args.seed}'
    archive, ctx, slot, placements, starters = generate_room(out, core, content, args.seed, seed_name, player)
    from Utils import restricted_dumps
    from zlib import compress
    live = out / 'Live'
    live.mkdir()
    save = ctx.get_save()
    save[SAVE_PIN] = sha(archive)
    with (live / 'Room.apsave').open('xb') as stream:
        stream.write(compress(restricted_dumps(save), 9))
    write_new(out / 'Seed-Slot-Data.generated.json', slot)
    write_new(out / 'placements.generated.json', [row for _, row in sorted(placements.items())])
    write_new(out / 'generation.json', {
        'kind': TANK_CALIBRATION, 'initialCash': 5000, 'entry': ENTRY,
        'seedArchive': archive.relative_to(out).as_posix(), 'seedSha256': sha(archive),
        'seedId': seed_name, 'slotName': SLOT_NAME, 'sourceHash': slot['sourceHash'],
        'combatProfileHash': slot['combatProfileHash'], 'locationCount': len(placements),
        'precollectedEntryItems': starters, 'checkedLocations': [], 'earnedItems': [],
        'apWorldSha256': sha(out / 'APWorld/generalszh.apworld'),
        'packageSha256': sha(PACKAGE), 'gameplayQualified': False, 'serverStarted': False})
    print(f'Generated private {seed_name} with {len(placements)} fixed Tank locations and no earned checks.')


if __name__ == '__main__':
    main()
