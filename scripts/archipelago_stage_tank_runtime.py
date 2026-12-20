"""Assemble private Tank test files and an inert launch review. Never execute them."""
import argparse
import ast
from pathlib import Path, PurePosixPath
import shutil
import stat

from archipelago_build_foundry import read, REPO
from archipelago_integration_snapshot import sha
from archipelago_tank_mission import archive_member
from archipelago_verify_offline_path import write_new
from archipelago_verify_tank_setup import inspect_packet, candidate_flag_review
from wnd_workbench import parse_big_index


ROOT_ARCHIVES = (
    'AudioEnglishZH.big', 'AudioZH.big', 'EnglishZH.big', 'gensecZH.big', 'INIZH.big',
    'MapsZH.big', 'Music.big', 'MusicZH.big', 'PatchData.big', 'PatchINI.big',
    'PatchZH.big', 'ShadersZH.big', 'SpeechEnglishZH.big', 'SpeechZH.big',
    'TerrainZH.big', 'TexturesZH.big', 'W3DEnglishZH.big', 'W3DZH.big', 'WindowZH.big')
BASE_ARCHIVES = (
    'Audio.big', 'AudioEnglish.big', 'English.big', 'gensec.big', 'INI.big', 'maps.big',
    'Music.big', 'Patch.big', 'shaders.big', 'Speech.big', 'SpeechEnglish.big',
    'Terrain.big', 'Textures.big', 'W3D.big', 'Window.big')
LOOSE_DIRECTORIES = ('Data/Cursors', 'Data/English/Movies', 'Data/Movies',
                     'Data/Scripts', 'Data/WaterPlane', 'MSS')
BASE_DIRECTORIES = ('Data/Cursors', 'Data/Movies', 'Data/Scripts', 'Data/WaterPlane', 'MSS')
FORBIDDEN = {'combatlab.ini', 'combatlab.cases.json', 'unlockablechecksdemo.ini',
    'archipelagochallengeunitprotection.ini', 'options.ini', 'runtime-smoke-complete.json',
    'bridge-outbound.json', 'archipelagostate.json'}
RESERVE_BYTES = 2 * 1024 ** 3


def validate_launch_refusal(source):
    # Source sanity check only; the actual permit authority is never executed here.
    try:
        module = ast.parse(source)
    except SyntaxError as error:
        raise ValueError('Current launch refusal source is invalid') from error
    guards = [node for node in module.body if isinstance(node, ast.FunctionDef)
              and node.name == 'enforce_background_only_policy']
    final = guards[0].body[-1] if len(guards) == 1 else None
    call = final.exc if isinstance(final, ast.Raise) else None
    if (not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name)
            or call.func.id != 'RuntimeError'
            or not any(isinstance(arg, ast.Constant) and isinstance(arg.value, str)
                       and 'Background-only policy' in arg.value for arg in call.args)):
        raise ValueError('Current launch refusal is not established')


def plain_path(path, root):
    root = root.absolute()
    path = path.absolute()
    if '..' in path.parts or not path.resolve().is_relative_to(root.resolve()):
        raise ValueError('Path escapes source root: ' + str(path))
    for p in (path, *path.parents):
        if p.exists() and (p.is_symlink() or p.stat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError('Linked/reparse source is not an independent file: ' + str(p))
        if p == root:
            break
    return path


def safe_member(name):
    name = name.replace('\\', '/')
    parts = PurePosixPath(name).parts
    if not parts or name.startswith('/') or ':' in name or '..' in parts:
        raise ValueError('Unsafe archive member: ' + name)
    if PurePosixPath(name).name.lower() in FORBIDDEN or name.lower().endswith('.flag'):
        raise ValueError('Unexpected AP/lab/settings member in base assets: ' + name)
    return name.lower()


def collect_assets(retail):
    retail = retail.absolute()
    files = {}

    def add(relative):
        p = plain_path(retail / relative, retail)
        if not p.is_file():
            raise ValueError('Required local runtime asset missing: ' + relative)
        safe_member(relative)
        if relative.lower() in {name.lower() for name in files}:
            raise ValueError('Duplicate asset path: ' + relative)
        files[relative] = p

    for name in (*ROOT_ARCHIVES, 'BINKW32.DLL', 'mss32.dll', 'langdata.dat'):
        add(name)
    for name in BASE_ARCHIVES:
        add('ZH_Generals/' + name)
    for prefix in (*LOOSE_DIRECTORIES, *('ZH_Generals/' + p for p in BASE_DIRECTORIES)):
        folder = plain_path(retail / prefix, retail)
        if not folder.is_dir():
            raise ValueError('Required runtime directory missing: ' + prefix)
        for p in sorted(folder.rglob('*')):
            plain_path(p, retail)
            if p.is_file():
                add(p.relative_to(retail).as_posix())
    return files


def archive_review(assets, packet):
    winners, archives, placeholders = {}, [], []
    for name, path in sorted(assets.items(), key=lambda pair: pair[0].lower()):
        if path.suffix.lower() != '.big':
            continue
        entries = parse_big_index(path)
        size = path.stat().st_size
        seen = set()
        for member, offset, length in entries:
            key = safe_member(member)
            # Retail PatchZH contains this literal empty index marker, not file data.
            placeholder = key == 'data/*' and offset == 0 and length == 0
            if key in seen or (offset < 16 and not placeholder) or length < 0 or offset + length > size:
                raise ValueError('Duplicate or invalid archive entry: ' + name + ':' + member)
            seen.add(key)
            winners.setdefault(key, name)
            if placeholder:
                placeholders.append({'archive': name, 'member': member, 'offset': offset, 'size': length})
        archives.append({'path': name, 'members': len(entries)})
    required = ('Data/INI/GameData.ini', 'Data/INI/Campaign.ini', 'Data/INI/PlayerTemplate.ini',
                'Data/INI/ChallengeMode.ini', 'Maps/GC_TankGeneral/GC_TankGeneral.map')
    selected = {name: winners.get(name.lower()) for name in required}
    if any(value is None for value in selected.values()):
        raise ValueError('Required mission definitions missing from selected archives')
    for member, target in (
            ('Data/INI/ChallengeMode.ini', packet / 'Game/Data/INI/ChallengeMode/ChallengeMode.ini'),
            ('Maps/GC_TankGeneral/GC_TankGeneral.map', packet / 'Game/Maps/GC_TankGeneral/GC_TankGeneral.map')):
        if archive_member(assets[selected[member]], member) != target.read_bytes():
            raise ValueError('Archive precedence differs from prepared mission: ' + member)
    return {'archives': archives, 'archiveCount': len(archives), 'uniqueMembers': len(winners),
            'emptyRetailIndexMarkers': placeholders,
            'requiredMemberSources': selected, 'order': 'case-insensitive full relative path; first entry wins',
            'recursiveBaseAssetsPresent': True, 'nativeArchiveLoadingVerified': False}


def launch_review(runtime, packet):
    plan = read(packet / 'check-plan.json')
    mission = plan['mission']
    if (mission['campaign'] != 'CHALLENGE_0' or mission['mission'] != 'Mission04'
            or mission['map'].replace('\\', '/') != 'Maps/GC_TankGeneral/GC_TankGeneral.map'
            or plan['playerSetup']['playerGeneralApIndex'] != 0 or plan['launchAuthorized'] is not False):
        raise ValueError('Wrong or already authorized Tank mission plan')
    game = runtime.resolve() / 'Game'
    private = game / 'UserData'
    args = ['-win', '-userDataDir', str(private) + '\\', '-file', mission['map'], '-apSmokeChallenge', '0']
    return {'schemaVersion': 1, 'kind': 'generalsap_inert_tank_launch_review',
        'launchAuthorized': False, 'executableMayBeRun': False, 'launcherCreated': False,
        'executable': str(game / 'generalszh.exe'), 'workingDirectory': str(game), 'proposedArguments': args,
        'mission': mission, 'playerGeneral': 0, 'privateUserData': str(private),
        'bridgeDirectory': str(private / 'Archipelago'), 'profileActivated': False,
        'sessionFixture': 'Inputs/LocalBridgeSession.fixture.json',
        'slotFixture': 'Inputs/Seed-Slot-Data.fixture.json', 'smokeFlagsCreated': False,
        'candidateFlagReview': candidate_flag_review(packet),
        'activationStillRequired': [
            'Fresh explicit foreground approval and a reviewed one-shot launcher; the native permit stays disabled.',
            'Rehash every staged file and source lock; stop on a changed setting, candidate or mission identity.',
            'Create only this private profile; use the original empty-progress fixture, never synthetic completion profiles.',
            'Run the existing file bridge against that profile and verify its session/slot before any game start.',
            'Any optional spawned-unit dump flags require separate review; never include Runtime-Smoke-Complete.json.',
            'Review display/audio options separately; no old Options.ini or hidden/muted runner is authorized.',
            'Check native placement, mission scripts, funds, ownership, assistance/leashes, one natural check and save/reload.'],
        'limits': [
            'No game or graphics/audio initialization was performed; static file checks cannot prove Direct3D startup.',
            'The engine still reads installed registry language/base paths; no registry changes are made.',
            'GlobalData constructs its default user directory before the startup override; this is not an OS write-isolation guarantee.',
            'Local retail assets are private and must not enter Git or any distributable package.']}


def verify_layout(runtime, manifest, extra_files=None):
    game = runtime / 'Game'
    extra_files = extra_files or {}
    if set(extra_files) & set(manifest['files']):
        raise ValueError('An additive overlay cannot replace a protected runtime file')
    expected_files = {**manifest['files'], **extra_files}
    actual = {p.relative_to(runtime).as_posix() for p in runtime.rglob('*') if p.is_file()}
    if actual != set(expected_files) | {'runtime-manifest.json'}:
        raise ValueError('Unlisted or missing runtime file')
    for name, digest in expected_files.items():
        path = plain_path(runtime / name, runtime)
        if sha(path) != digest or path.stat().st_nlink != 1:
            raise ValueError('Changed or hardlinked runtime file: ' + name)
    if (game / 'UserData').exists():
        raise ValueError('Player profile must remain inactive')
    for p in game.rglob('*'):
        if p.is_file() and (p.name.lower() in FORBIDDEN or p.suffix.lower() in ('.flag', '.ps1', '.cmd', '.bat')):
            raise ValueError('Forbidden active or launcher file: ' + str(p))
    if manifest['launchAuthorized'] is not False or manifest['launched'] is not False:
        raise ValueError('Runtime may not authorize itself')


def stage(packet, retail, out):
    if out.exists() or not out.resolve().is_relative_to((REPO / 'build/archipelago').resolve()):
        raise ValueError('Use a NEW private build/archipelago runtime directory')
    plain_path(out.parent, REPO)
    packet_manifest = inspect_packet(packet)
    prior_pins = read(packet / 'Inspection/protected-inputs.json')
    if any(sha(Path(p)) != digest for p, digest in prior_pins.items()):
        raise ValueError('Prepared Tank packet source lock changed')
    assets = collect_assets(retail)
    review = archive_review(assets, packet)
    copies = {name: packet / name for name in packet_manifest['files']}
    for name, path in assets.items():
        if 'Game/' + name in copies:
            raise ValueError('Base asset would replace approved overlay: ' + name)
        copies['Game/' + name] = path
    if len({p.lower() for p in copies}) != len(copies):
        raise ValueError('Case-insensitive runtime collision')
    count_bytes = sum(p.stat().st_size for p in copies.values())
    if shutil.disk_usage(out.parent).free < count_bytes + RESERVE_BYTES:
        raise ValueError('Not enough free space for independent copies and 2 GiB reserve')
    sources = {str(p.resolve()): sha(p) for p in copies.values()}
    sources[str((packet / 'package.json').resolve())] = sha(packet / 'package.json')
    policy = REPO.parent.parent / '46e5/GeneralsAP/scripts/native_case_permit.py'
    if not policy.is_file():
        raise ValueError('Current launch refusal is not established')
    validate_launch_refusal(policy.read_text(encoding='utf-8'))
    sources[str(policy)] = sha(policy)
    source_names = ('scripts/archipelago_stage_tank_runtime.py',
        'Core/GameEngineDevice/Source/Win32Device/Common/Win32BIGFileSystem.cpp',
        'Core/GameEngineDevice/Source/Win32Device/Common/Win32LocalFileSystem.cpp',
        'Core/GameEngine/Include/Common/FileSystem.h',
        'GeneralsMD/Code/Main/WinMain.cpp',
        'GeneralsMD/Code/GameEngine/Source/Common/CommandLine.cpp',
        'GeneralsMD/Code/GameEngine/Source/Common/GameEngine.cpp',
        'GeneralsMD/Code/GameEngine/Source/Common/GlobalData.cpp',
        'GeneralsMD/Code/GameEngine/Source/Common/System/registry.cpp',
        'GeneralsMD/Code/GameEngine/Source/GameLogic/ArchipelagoState.cpp')
    sources.update({str((REPO / p).resolve()): sha(REPO / p) for p in source_names})
    inert = launch_review(out, packet)
    out.mkdir(exist_ok=False)
    for name, source in copies.items():
        target = out / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        if sha(target) != sources[str(source.resolve())] or target.stat().st_nlink != 1:
            raise ValueError('Independent copy verification failed: ' + name)
    write_new(out / 'launch-review.json', inert)
    write_new(out / 'archive-review.json', review)
    write_new(out / 'protected-inputs.json', sources)
    changed = [p for p, digest in sources.items() if sha(Path(p)) != digest]
    if changed:
        raise ValueError('Preparation changed its inputs: ' + str(changed))
    manifest = {'schemaVersion': 1, 'kind': 'generalsap_private_inert_tank_runtime',
        'installed': False, 'launched': False, 'launchAuthorized': False, 'runtimeReady': False,
        'foregroundCheckReady': False, 'productionReady': False, 'profileActivated': False,
        'privateRetailAssetsIncluded': True, 'redistributable': False, 'independentCopies': True,
        'copiedBytes': count_bytes, 'reserveBytes': RESERVE_BYTES,
        'freeBytesAfterCopy': shutil.disk_usage(out).free, 'archiveCount': review['archiveCount'],
        'candidateSha256': packet_manifest['candidateSha256'],
        'combatProfileHash': packet_manifest['combatProfileHash'],
        'rootCount': packet_manifest['rootCount'], 'counterCount': 0,
        'excluded': ['UserData', 'all donor loose Data/INI', 'all donor loose Maps',
            '310_ExpandedLANLobbyMenu.big', '990_DecalsZH.big', 'PDBs', 'old executables/logs',
            'D3D wrappers', 'smoke runners/flags/completions', 'native permits'],
        'files': {p.relative_to(out).as_posix(): sha(p) for p in sorted(out.rglob('*')) if p.is_file()}}
    write_new(out / 'runtime-manifest.json', manifest)
    verify_layout(out, manifest)
    print(f'Private inert Tank runtime: {len(manifest["files"])} hashed files, {count_bytes} copied bytes; no activation or launch.')
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('packet', 'retail', 'out'):
        parser.add_argument('--' + name, required=True, type=Path)
    args = parser.parse_args()
    stage(args.packet, args.retail, args.out)
