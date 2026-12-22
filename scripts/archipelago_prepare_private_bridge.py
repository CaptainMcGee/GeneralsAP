"""Prepare a NEW isolated bridge/profile package; never launch or copy progress."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import uuid

FILES = tuple('GeneralsAPBridge' + suffix for suffix in ('.exe', '.dll', '.deps.json', '.runtimeconfig.json'))
MARKER = b'generalsap-private-profile-v1\n'


def plain(path):
    path = Path(path).absolute()
    for part in (path, *path.parents):
        if part.exists() and (part.is_symlink() or part.is_junction()):
            raise ValueError('Linked package paths are not supported')
    return path


def inspect(source):
    source = plain(source)
    result = {}
    for name in FILES:
        file = plain(source / name)
        if not file.is_file():
            raise ValueError('Missing packaged bridge artifact: ' + name)
        result[name] = hashlib.sha256(file.read_bytes()).hexdigest()
    return result


def prepare(source, output):
    source, output = plain(source), plain(output)
    if output.exists() or output == source or output in source.parents or source in output.parents:
        raise ValueError('Preparation requires a separate NEW output directory')
    pins = inspect(source)
    # No existing profile is converted, copied, merged or reset. Failures leave
    # partial NEW output for diagnosis, never clean somebody else's directory.
    output.mkdir(parents=True, exist_ok=False)
    bridge = output / 'Bridge'
    profile = output / 'UserData' / 'Archipelago'
    bridge.mkdir()
    profile.mkdir(parents=True)
    for name in FILES:
        shutil.copyfile(source / name, bridge / name)
        if hashlib.sha256((bridge / name).read_bytes()).hexdigest() != pins[name]:
            raise ValueError('Bridge artifact changed during packaging')
    if inspect(source) != pins:
        raise ValueError('Bridge source changed during packaging')
    contract = dict(schemaVersion=1, kind='generalsap_private_bridge_package',
                    packageId=uuid.uuid4().hex, profileRelativePath='UserData/Archipelago',
                    files=pins)
    encoded = (json.dumps(contract, sort_keys=True, indent=2) + '\n').encode('utf-8')
    for target in (bridge / 'Bridge-Package.json', profile / 'Bridge-Launch.json'):
        with target.open('xb') as stream:
            stream.write(encoded)
    with (profile / 'PrivateBridgeProfile.v1').open('xb') as stream:
        stream.write(MARKER)
    return contract


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True, type=Path)
    parser.add_argument('--prepare', type=Path, help='Explicit NEW output directory; omission only inspects')
    args = parser.parse_args()
    value = prepare(args.source, args.prepare) if args.prepare else inspect(args.source)
    print(json.dumps(value, sort_keys=True, indent=2))
