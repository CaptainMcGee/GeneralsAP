"""Stage pinned Foundry runtime assets in a new directory. Never install them."""
import argparse
import hashlib
import importlib
import json
from pathlib import Path
from archipelago_build_foundry import load_compiler, read, REPO


def stage(bundle, output):
    load_compiler().validate_bundle(bundle)
    pinned = read(REPO / 'Data/Archipelago/contracts/foundry_combat_profile.json')
    if bundle['combatProfileHash'] != pinned['combatProfileHash'] or bundle['combatProfile'] != pinned['profile']:
        raise ValueError('Bundle does not match the compiled combat profile')
    data = importlib.import_module('_foundry_offline.foundry_loadouts').materialize_correction(bundle['combatProfile'])
    output.mkdir(parents=True, exist_ok=False)
    path = output / 'Data/APCampMarauder.ini'
    path.parent.mkdir(parents=True)
    path.write_bytes(data)
    receipt = {'schemaVersion': 1, 'candidateOnly': True, 'sourceHash': bundle['sourceHash'],
               'combatProfileHash': bundle['combatProfileHash'], 'bundleHash': bundle['bundleHash'],
               'contentHasBlockers': bool(bundle['validation']['errors']),
               'files': {'Data/APCampMarauder.ini': hashlib.sha256(data).hexdigest()}}
    (output / 'assets.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(stage(read(args.bundle), args.out), indent=2))


if __name__ == '__main__':
    main()
