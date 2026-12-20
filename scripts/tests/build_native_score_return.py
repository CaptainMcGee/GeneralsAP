"""Compile only ScoreScreen's changed AP routing against the existing PCH; no link."""
import argparse
import json
from pathlib import Path
import subprocess

from build_native_boss_objects import ROOT, digest, windows_args


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    if out.exists() or not out.is_relative_to(ROOT / 'build/archipelago'):
        raise ValueError('NEW isolated output required')
    source = ROOT / 'GeneralsMD/Code/GameEngine/Source/GameClient/GUI/GUICallbacks/Menus/ScoreScreen.cpp'
    database_path = ROOT / 'build/foundry-mapname-20261024-a/compile_commands.json'
    rows = [r for r in json.loads(database_path.read_text()) if Path(r['file']).resolve() == source.resolve()
            and '/Release/' in r['command'].replace('\\', '/')]
    if len(rows) != 1:
        raise ValueError('One exact existing Release command required')
    row = rows[0]
    command = windows_args(row['command'])
    if '-c' not in command or '/link' in command or not Path(command[0]).is_file():
        raise ValueError('Existing compile-only command required')
    command = [a for a in command if not a.startswith(('/Fo', '/Fd')) and a not in ('/MP', '/FS')]
    output = out / 'ScoreScreen.obj'
    command.extend(['/Fo' + str(output), '/Fd' + str(out / 'ScoreScreen.pdb')])
    pch = [Path(a[3:]) for a in command if a.startswith('/Fp')]
    if len(pch) != 1 or not pch[0].is_file():
        raise ValueError('Existing PCH required; no rebuild')
    before = digest(pch[0])
    out.mkdir()
    built = subprocess.run(command, cwd=row['directory'], capture_output=True, text=True, timeout=45)
    (out / 'compile.stdout.txt').write_text(built.stdout)
    (out / 'compile.stderr.txt').write_text(built.stderr)
    result = {'source': str(source), 'sourceSha256': digest(source), 'command': command,
              'directory': row['directory'], 'returncode': built.returncode, 'object': str(output),
              'objectSha256': digest(output) if output.is_file() else None,
              'pchSha256': before, 'pchUnchanged': digest(pch[0]) == before}
    with (out / 'compile-results.json').open('x', encoding='utf-8') as stream:
        json.dump({'compileDatabaseSha256': digest(database_path), 'results': [result],
                   'linked': False, 'deployed': False}, stream, indent=2)
    if built.returncode or not result['pchUnchanged']:
        raise RuntimeError(built.stdout + built.stderr)
    print('PASS compile-only ScoreScreen.cpp (existing PCH unchanged)')


if __name__ == '__main__':
    main()
