"""Record dirty source and protected evidence without modifying either checkout."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess


def sha(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(chunk)
    return result.hexdigest()


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args])


def snapshot(roots, pins, paths=()):
    files, repos = {}, {}
    for root in roots:
        root = root.resolve()
        repos[str(root)] = {'head': git(root, 'rev-parse', 'HEAD').decode().strip(),
                            'status': git(root, '--no-optional-locks', 'status', '--porcelain=v1',
                                          '--ignore-submodules=all', '-uall', '--', *paths).decode()}
        names = git(root, 'ls-files', '-z', '--cached', '--others', '--exclude-standard',
                    '--', *paths).decode().split('\0')
        for name in names:
            path = root / name
            if path.is_file():
                files[str(path)] = sha(path)
    for path in pins:
        path = Path(path)
        files[str(path)] = sha(path) if path.is_file() else None
    return {'schemaVersion': 1, 'repositories': repos, 'files': dict(sorted(files.items()))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', action='append', type=Path, default=[])
    parser.add_argument('--pins', type=Path)
    parser.add_argument('--path', action='append', default=[], help='Repo-relative Git pathspec to include')
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--verify', type=Path)
    args = parser.parse_args()
    pins = json.loads(args.pins.read_text(encoding='utf-8-sig')) if args.pins else {}
    if args.verify:
        before = json.loads(args.verify.read_text(encoding='utf-8'))
        if args.root:
            after = snapshot(args.root, pins, args.path)
            old, new = before['files'], after['files']
            changes = sorted(path for path in old.keys() | new.keys() if old.get(path) != new.get(path))
        else:
            changes = [path for path, expected in before['files'].items()
                       if (sha(Path(path)) if Path(path).is_file() else None) != expected]
        result = {'changedFiles': changes}
    else:
        result = snapshot(args.root, pins, args.path)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2)
    if args.verify and changes:
        raise SystemExit(f'{len(changes)} changed files; see verification output')


if __name__ == '__main__':
    main()
