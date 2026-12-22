"""Prepare an unused private player profile and locked one-shot launcher. No game launch."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys

from archipelago_build_foundry import read, REPO
from archipelago_integration_snapshot import sha
from archipelago_stage_tank_runtime import verify_layout, plain_path
from archipelago_tank_once import arguments, NATIVE_POLICY, profile_check, preflight
from archipelago_verify_offline_path import write_new
import archipelago_private_audio as audio


def wrapper(python, runner, plan):
    def quote(value):
        return "'" + str(value).replace("'", "''") + "'"
    return '\n'.join([
        '[CmdletBinding()]', 'param([switch]$Launch)', 'Set-StrictMode -Version Latest',
        "$ErrorActionPreference = 'Stop'", '$Python = ' + quote(python), '$Runner = ' + quote(runner),
        '$Plan = ' + quote(plan),
        "if ((Get-FileHash -LiteralPath $Python -Algorithm SHA256).Hash.ToLowerInvariant() -ne '" + sha(python) + "') { throw 'Python changed; stop and review.' }",
        "if ((Get-FileHash -LiteralPath $Runner -Algorithm SHA256).Hash.ToLowerInvariant() -ne '" + sha(runner) + "') { throw 'Launcher changed; stop and review.' }",
        "$RunnerArguments = @('--plan', $Plan)",
        "if ($Launch) { $RunnerArguments += '--launch' }",
        '& $Python $Runner @RunnerArguments',
        "if ($LASTEXITCODE -ne 0) { throw 'Tank check refused or failed. Do not retry automatically; inspect the receipt.' }", ''])


def prepare(runtime, out, muted=False):
    if out.exists() or not out.resolve().is_relative_to((REPO / 'build/archipelago').resolve()):
        raise ValueError('Use a NEW private player-case directory')
    plain_path(out.parent, REPO)
    runtime = runtime.resolve()
    manifest = read(runtime / 'runtime-manifest.json')
    overlay = runtime / audio.OVERLAY
    verify_layout(runtime, manifest, audio.overlay_files() if muted and overlay.exists() else None)
    fixture = runtime / 'Inputs/LocalBridgeSession.fixture.json'
    slot_path = runtime / 'Inputs/Seed-Slot-Data.fixture.json'
    slot = read(slot_path)
    review = read(runtime / 'launch-review.json')
    if (slot.get('launchAuthorized') is not False or review['playerGeneral'] != 0
            or manifest['rootCount'] != 6 or manifest['counterCount'] != 0):
        raise ValueError('Wrong/incomplete original Tank fixture')
    source_locks = {str((runtime / p).resolve()): digest for p, digest in manifest['files'].items()}
    source_locks[str(runtime / 'runtime-manifest.json')] = sha(runtime / 'runtime-manifest.json')
    runner = REPO / 'scripts/archipelago_tank_once.py'
    for p in (Path(__file__), runner, Path(sys.executable), NATIVE_POLICY,
              NATIVE_POLICY.parent / 'combat_lab_console_worker.py'):
        source_locks[str(p.resolve())] = sha(p)
    for module in list(sys.modules.values()):
        filename = getattr(module, '__file__', None)
        if filename and Path(filename).suffix == '.py' and Path(filename).resolve().is_relative_to(REPO / 'scripts'):
            source_locks[str(Path(filename).resolve())] = sha(Path(filename))
    out.mkdir(exist_ok=False)
    private = (out / 'Profile/UserData').resolve()
    bridge_folder = private / 'Archipelago'
    bridge_folder.mkdir(parents=True)
    shutil.copyfile(fixture, bridge_folder / 'LocalBridgeSession.json')
    exe = runtime / 'Bridge/GeneralsAPBridge.exe'
    command = [str(exe), '--once', '--archipelago-dir', str(bridge_folder), '--slot-data', str(slot_path)]
    result = subprocess.run(command, capture_output=True, text=True, timeout=20,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    write_new(out / 'profile-receipt.json', {'schemaVersion': 1, 'kind': 'generalsap_private_profile_prepare',
        'command': command, 'exitCode': result.returncode, 'stdout': result.stdout[-8192:],
        'stderr': result.stderr[-8192:], 'gameLaunched': False, 'serverConnected': False,
        'optionsCopied': False, 'smokeFlagsCreated': False})
    if result.returncode:
        raise ValueError('File bridge preparation failed; preserve this directory for inspection')
    profile_check(bridge_folder, read(fixture), slot)
    if muted:
        with (private / 'Options.ini').open('xb') as stream:
            stream.write(audio.OPTIONS)
        overlay.parent.mkdir(parents=True, exist_ok=True)
        if not overlay.exists():
            with overlay.open('xb') as stream:
                stream.write(audio.MASTER)
        audio.validate(private, runtime)
        source_locks[str(overlay)] = sha(overlay)
        for name in ('Core/GameEngine/Source/Common/OptionPreferences.cpp',
                     'GeneralsMD/Code/GameEngine/Source/GameClient/GUI/GUICallbacks/Menus/OptionsMenu.cpp',
                     'Core/GameEngine/Source/Common/Audio/GameAudio.cpp',
                     'GeneralsMD/Code/GameEngine/Source/Common/GlobalData.cpp',
                     'GeneralsMD/Code/GameEngine/Source/Common/GameEngine.cpp',
                     'Core/GameEngine/Source/Common/INI/INI.cpp',
                     'Core/GameEngineDevice/Source/MilesAudioDevice/MilesAudioManager.cpp',
                     'Core/GameEngineDevice/Source/VideoDevice/Bink/BinkVideoPlayer.cpp'):
            source_locks[str(REPO / name)] = sha(REPO / name)
    plan = {'schemaVersion': 1, 'kind': 'generalsap_tank_one_shot_plan',
        'caseId': 'tank-camp-mission04-' + sha(slot_path)[:12] + '-' + out.name,
        'runtime': str(runtime), 'executable': str(runtime / 'Game/generalszh.exe'),
        'workingDirectory': str(runtime / 'Game'), 'userData': str(private),
        'arguments': arguments(runtime, private), 'candidateSha256': manifest['candidateSha256'],
        'combatProfileHash': manifest['combatProfileHash'], 'maxLaunches': 1, 'timeoutSeconds': 600,
        'launchAuthorized': False, 'nativePolicyModule': str(NATIVE_POLICY.resolve()),
        'consoleHelperModule': str((NATIVE_POLICY.parent / 'combat_lab_console_worker.py').resolve()),
        'normalDisplayRequested': True, 'hiddenLaunchAllowed': False, 'automaticRetryAllowed': False,
        'mission': review['mission'], 'playerGeneral': 0, 'profilePrepared': True,
        'optionsPresent': muted, 'smokeFlagsCreated': False, 'sourceRuntimeModified': muted,
        'originalRuntimeFilesModified': False,
        'remaining': ['Fresh explicit foreground authorization and a reviewed current-case native permit are required.',
            'Current native background-only refusal remains unchanged; this packet cannot authorize itself.',
            'Any policy/launcher change requires rechecking source locks and a fresh reviewed case.',
            'Windowed display is selected; audio is disabled by private files, not a verified live silence test.' if muted else
            'Display/audio setup must be reviewed before foreground testing; no old Options.ini was imported.',
            'GUI ownership, graphics startup, camp behavior and natural kills remain untested.',
            'This launcher starts no AP server or background bridge; bridge acknowledgment is a separate console step.']}
    if muted:
        plan['audioMode'] = audio.MODE
        plan['audioOverlay'] = audio.overlay_files()
    write_new(out / 'launch-plan.json', plan)
    (out / 'Launch-Tank-Once.ps1').write_text(wrapper(Path(sys.executable), runner, (out / 'launch-plan.json').resolve()), encoding='ascii')
    changed = [p for p, digest in source_locks.items() if sha(Path(p)) != digest]
    if changed:
        raise ValueError('Preparation changed its sources: ' + str(changed))
    case_manifest = {'schemaVersion': 1, 'kind': 'generalsap_private_tank_player_case',
        'launchAuthorized': False, 'gameLaunched': False, 'sourceRuntimeModified': muted,
        'originalRuntimeFilesModified': False,
        'files': {p.relative_to(out).as_posix(): sha(p) for p in sorted(out.rglob('*')) if p.is_file()},
        'sourceLocks': source_locks}
    write_new(out / 'case-manifest.json', case_manifest)
    preflight(out / 'launch-plan.json')
    print('Prepared private Tank player case: one Rocket Infantry receipt, zero progress; default check only, native launch still blocked.')
    return case_manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runtime', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--muted', action='store_true')
    args = parser.parse_args()
    prepare(args.runtime, args.out, args.muted)
