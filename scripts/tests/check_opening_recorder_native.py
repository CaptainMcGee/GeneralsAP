"""Bounded passive recorder writer checks and native caller compilation; never launch the game."""
import argparse
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from archipelago_build_foundry import REPO, read
from archipelago_private_msvc import verify, process_environment
from archipelago_integration_snapshot import sha
from archipelago_tank_slice_checks import check, WORKER
from test_native_boss_admission import function
from archipelago_report_tank_opening import analyze, read_json
from archipelago_verify_offline_path import write_new


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--toolchain', type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    if out.exists() or not out.is_relative_to((REPO / 'build/archipelago').resolve()):
        raise ValueError('Use a fresh integration output directory')
    private = verify(args.toolchain.resolve())
    prior = read(REPO / 'build/archipelago/ap-promotions-parser-20261026-a/plan.json')
    installed = Path(prior['compiler']['path'])
    compiler = args.toolchain.resolve() / 'bin/cl.exe'
    if Path(private['sourceDirectory']) != installed.parent or sha(compiler) != prior['compiler']['sha256']:
        raise ValueError('Compiler identity changed')
    process_environment()
    sdk = WORKER.parents[1] / 'build/toolchains/windows-sdk-10.0.22621.1'
    for path, digest in prior['pins'].items():
        if '/toolchains/' in path.replace('\\', '/') and sha(Path(path)) != digest:
            raise ValueError('Pinned SDK changed: ' + path)
    vc = installed.parents[3]
    inc = sdk / 'microsoft.windows.sdk.cpp/c/Include/10.0.22621.0'
    lib = sdk / 'microsoft.windows.sdk.cpp.x86/c'
    os.environ['INCLUDE'] = ';'.join(map(str, (vc/'include',vc/'atlmfc/include',inc/'ucrt',inc/'shared',inc/'um')))
    os.environ['LIB'] = ';'.join(map(str, (vc/'lib/x86',lib/'ucrt/x86',lib/'um/x86')))
    os.environ['PATH'] = str(compiler.parent) + os.pathsep + os.environ['PATH']
    if os.environ.get('CL') or os.environ.get('_CL_'):
        raise ValueError('Injected compiler flags are not allowed')
    out.mkdir(parents=True)
    common = [compiler,'/nologo','/std:c++20','/EHsc','/MD','/D_CRT_SECURE_NO_WARNINGS',
              '/I'+str(REPO/'GeneralsMD/Code/GameEngine/Include')]
    check([*common,REPO/'scripts/tests/native_opening_recorder.cpp','/Fe'+str(out/'recorder.exe'),
           '/Fo'+str(out/'recorder.obj')],out/'writer-compile',60)
    check([out/'recorder.exe',out/'cases'],out/'writer-test',20)
    source = REPO/'GeneralsMD/Code/GameEngine/Source/GameLogic/ArchipelagoState.cpp'
    fixture = (REPO/'scripts/tests/native_opening_state.cpp.in').read_text().replace(
        '/* ACTUAL_OBSERVER */',function(source.read_text(),'void ArchipelagoState::recordTankOpening('))
    names = REPO/'Core/GameEngine/Include/Common/AsciiString.h'
    fixture = fixture.replace('/* ACTUAL_NAME_COMPARISON */', function(names.read_text(),
        'inline int AsciiString::compareNoCase(const char* s) const').replace('AsciiString::', 'Text::'))
    game_state = REPO/'GeneralsMD/Code/GameEngine/Source/Common/System/SaveGame/GameState.cpp'
    fixture = fixture.replace('/* ACTUAL_CRC_METADATA */', function(game_state.read_text(),
        'void GameState::friend_xferSaveDataForCRC('))
    (out/'observer.cpp').write_text(fixture,encoding='utf-8')
    check([*common,out/'observer.cpp','/Fe'+str(out/'observer.exe'),'/Fo'+str(out/'observer.obj')],out/'observer-compile',60)
    check([out/'observer.exe',out/'observer-cases'],out/'observer-test',20)
    # Use actual native output, not a separately hand-written observation stream.
    # This attempt is a test input only; no gameplay qualification is written.
    attempt = dict(caseId='opening-fixture', status='exited', exitCode=0,
                   timedOut=False, descendantsTerminated=False)
    reports = {}
    for name in ('0', '15', '16', '23', '24', '25', '26', '33', '34', '35'):
        case = out/'observer-cases'/name
        report = analyze((case/'TankOpeningObservation.ndjson').read_bytes(),
                         read_json(case/'TankOpeningObservation.status.json'), attempt)
        expected = 'Needs review' if name in ('23', '24', '33', '34') else 'Passed'
        if report['result'] != expected or report['gameplayQualificationAdded']:
            raise ValueError('Native writer/reader fixture differs: '+str(report))
        reports[name] = report
    write_new(out/'writer-reader-fixtures.json', {
        'syntheticFixturesOnly': True, 'gameLaunched': False, 'gameplayVerified': False,
        'gameplayQualificationAdded': False, 'reports': reports})
    flags = [s for s in prior['command'][1:] if not s.lower().startswith(('/fo','/fd')) and not s.lower().endswith('.cpp')]
    for relative in ('GameLogic/ArchipelagoState.cpp','GameLogic/ScriptEngine/ScriptActions.cpp',
                     'GameLogic/Object/Update/DockUpdate/SupplyCenterDockUpdate.cpp','Common/System/SaveGame/GameState.cpp'):
        caller = REPO/'GeneralsMD/Code/GameEngine/Source'/relative
        check([compiler,*flags,caller,'/Fo'+str(out/(caller.stem+'.obj')),
               '/Fd'+str(out/(caller.stem+'.pdb'))],out/(caller.stem+'-compile'),90)
    print('Recorder file tests and four actual callers passed. No candidate link or gameplay proof.')


if __name__ == '__main__':
    main()
