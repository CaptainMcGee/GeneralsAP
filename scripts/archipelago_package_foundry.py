"""Stage a self-contained candidate AP world. Never materialize or replace an installed world."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

from archipelago_build_foundry import REPO, load_compiler, read


def validate_combat_contract(bundle, candidate_contract=None):
    expected = read(candidate_contract or REPO / 'Data/Archipelago/contracts/foundry_combat_profile.json')
    if (bundle['combatProfileHash'] != expected['combatProfileHash']
            or bundle['combatProfile'] != expected['profile']):
        raise ValueError('Bundle uses a different combat profile than this candidate')


def stage(bundle, output, *, allow_blocked=False, candidate_contract=None):
    compiler = load_compiler()
    compiler.validate_bundle(bundle)
    validate_combat_contract(bundle, candidate_contract)
    if bundle['validation']['errors'] and not allow_blocked:
        raise ValueError('Content has blockers; only an explicitly blocked inspection candidate may be staged')
    # Refuse replacement before writing anything, including after a failed stage.
    output.mkdir(parents=True, exist_ok=False)
    source = REPO / 'vendor/archipelago/overlay/worlds/generalszh'
    destination = output / 'generalszh'
    destination.mkdir()
    hashes = {}
    for path in sorted([*source.glob('*.py'), source / 'archipelago.json']):
        data = path.read_bytes()
        (destination / path.name).write_bytes(data)
        hashes['generalszh/' + path.name] = hashlib.sha256(data).hexdigest()
    data_dir = destination / 'data'
    data_dir.mkdir()
    data = (json.dumps(bundle, indent=2, sort_keys=True, allow_nan=False) + '\n').encode('utf-8')
    (data_dir / 'foundry-content.json').write_bytes(data)
    hashes['generalszh/data/foundry-content.json'] = hashlib.sha256(data).hexdigest()
    # No timestamps from the host or absolute developer paths in the receipt.
    receipt = {'schemaVersion': 1, 'kind': 'generalsap_candidate_package',
               'bundleHash': bundle['bundleHash'], 'sourceHash': bundle['sourceHash'],
               'combatProfileHash': bundle['combatProfileHash'], 'files': hashes,
               'contentHasBlockers': bool(bundle['validation']['errors']),
               'productionReady': False, 'installed': False}
    (output / 'package.json').write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    # Fixed archive metadata makes identical package inputs byte-identical.
    with zipfile.ZipFile(output / 'generalszh.apworld', 'x', compression=zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(hashes):
            info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, (output / name).read_bytes())
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--allow-blocked-candidate', action='store_true')
    parser.add_argument('--candidate-contract', type=Path)
    args = parser.parse_args()
    receipt = stage(read(args.bundle), args.out, allow_blocked=args.allow_blocked_candidate,
                    candidate_contract=args.candidate_contract)
    print(f"Staged candidate only; content blockers: {receipt['contentHasBlockers']}. No installation or generation performed.")


if __name__ == '__main__':
    main()
