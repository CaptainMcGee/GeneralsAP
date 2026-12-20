"""Compile only the new native query and its existing selector caller; no link."""
import argparse
import json
from pathlib import Path
import subprocess

from build_native_boss_objects import ROOT, digest, windows_args

FILES = ('GameLogic/ArchipelagoState.cpp', 'GameClient/GUI/GUICallbacks/Menus/ArchipelagoShell.cpp')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    if out.exists() or not out.is_relative_to(ROOT / 'build/archipelago'):
        raise ValueError('NEW isolated output directory required')
    database_path = ROOT / 'build/foundry-mapname-20261024-a/compile_commands.json'
    database = json.loads(database_path.read_text())
    plans = []
    for name in FILES:
        source = ROOT / 'GeneralsMD/Code/GameEngine/Source' / name
        entries = [r for r in database if Path(r['file']).resolve() == source.resolve()
                   and '/Release/' in r['command'].replace('\\', '/')]
        if len(entries) != 1:
            raise ValueError('Expected one exact existing Release command for ' + name)
        entry = entries[0]
        command = windows_args(entry['command'])
        if '-c' not in command or '/link' in command or not Path(command[0]).is_file():
            raise ValueError('Existing compile-only command required')
        command = [a for a in command if not a.startswith(('/Fo', '/Fd')) and a not in ('/MP', '/FS')]
        output = out / (source.stem + '.obj')
        command.extend(['/Fo' + str(output), '/Fd' + str(out / (source.stem + '.pdb'))])
        pch = [Path(a[3:]) for a in command if a.startswith('/Fp')]
        if len(pch) != 1 or not pch[0].is_file():
            raise ValueError('Existing PCH required, never rebuild it here')
        plans.append((source, entry, command, output, pch[0]))
    out.mkdir()
    results = []
    for source, entry, command, output, pch in plans:
        before = digest(pch)
        built = subprocess.run(command, cwd=entry['directory'], capture_output=True, text=True, timeout=45)
        (out / (source.stem + '.stdout.txt')).write_text(built.stdout)
        (out / (source.stem + '.stderr.txt')).write_text(built.stderr)
        row = {'source': str(source), 'sourceSha256': digest(source), 'command': command,
               'directory': entry['directory'], 'returncode': built.returncode, 'object': str(output),
               'objectSha256': digest(output) if output.is_file() else None, 'pchSha256': before,
               'pchUnchanged': digest(pch) == before}
        results.append(row)
        with (out / 'compile-results.json').open('w', encoding='utf-8') as stream:
            json.dump({'compileDatabaseSha256': digest(database_path), 'results': results,
                       'linked': False, 'deployed': False}, stream, indent=2)
        if built.returncode or not row['pchUnchanged']:
            raise RuntimeError(source.name + ' failed: ' + built.stdout + built.stderr)
        print('PASS compile-only ' + source.name + ' (existing PCH unchanged)')


if __name__ == '__main__':
    main()
