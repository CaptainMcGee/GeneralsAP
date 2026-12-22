"""Compile only the two changed callers into NEW outputs, reusing the existing PCH.

Run through the bounded console worker with the existing x86 toolchain environment.
No CMake/Ninja regeneration, links, assets, package installs or runtime launches.
"""
import argparse
import ctypes
from ctypes import wintypes
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
SOURCES = ('ArchipelagoState.cpp', 'System/GameLogic.cpp')


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def windows_args(command):
    shell = ctypes.WinDLL('shell32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    shell.CommandLineToArgvW.argtypes = (wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_int))
    shell.CommandLineToArgvW.restype = ctypes.POINTER(wintypes.LPWSTR)
    kernel.LocalFree.argtypes = (wintypes.HLOCAL,)
    kernel.LocalFree.restype = wintypes.HLOCAL
    count = ctypes.c_int()
    values = shell.CommandLineToArgvW(command, ctypes.byref(count))
    if not values:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return [values[i] for i in range(count.value)]
    finally:
        kernel.LocalFree(values)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--source', choices=SOURCES, action='append', help='Only an explicitly changed translation unit; default both')
    args = parser.parse_args()
    out = args.out.resolve()
    if out.exists() or not out.is_relative_to(ROOT / 'build/archipelago'):
        raise ValueError('NEW isolated build/archipelago directory required')
    database_path = ROOT / 'build/foundry-mapname-20261024-a/compile_commands.json'
    database = json.loads(database_path.read_text())
    plans = []
    for name in args.source or SOURCES:
        source = ROOT / 'GeneralsMD/Code/GameEngine/Source/GameLogic' / name
        entries = [r for r in database if Path(r['file']).resolve() == source.resolve()
                   and '/Release/' in r['command'].replace('\\', '/')]
        if len(entries) != 1:
            raise ValueError('Expected one exact existing Release command for ' + name)
        entry = entries[0]
        command = windows_args(entry['command'])
        if '-c' not in command or '/link' in command or not Path(command[0]).is_file():
            raise ValueError('Only an existing compile-only command is allowed')
        output = out / (source.stem + '.obj')
        command = [arg for arg in command if not arg.startswith(('/Fo', '/Fd')) and arg not in ('/MP', '/FS')]
        command.extend(['/Fo' + str(output), '/Fd' + str(out / (source.stem + '.pdb'))])
        pch = [Path(a[3:]) for a in command if a.startswith('/Fp')]
        if len(pch) != 1 or not pch[0].is_file():
            raise ValueError('Existing PCH required; never rebuild it here')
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
