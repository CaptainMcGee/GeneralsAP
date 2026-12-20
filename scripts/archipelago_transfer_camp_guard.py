"""Transfer the accepted non-archived guard block; no game or content writes."""
import argparse
import hashlib
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--donor', type=Path, required=True)
    parser.add_argument('--target', type=Path, required=True)
    parser.add_argument('--receipt', type=Path, required=True)
    args = parser.parse_args()
    donor = args.donor.read_text(encoding='utf-8')
    before = args.target.read_bytes()
    target = before.decode('utf-8')
    start = donor.index('\t\tif ( !kUseArchivedRangedGuardBehavior )')
    end = donor.index('\t\t// --- Per-unit state machine:', start)
    block = donor[start:end].replace('if ( !kUseArchivedRangedGuardBehavior )', 'if (TheAPCampSetup->owns(obj))')
    block = block.replace('\t\t{\n', '\t\t{\n\t\t\tconst ArchipelagoSlotCluster* camp = TheAPCampSetup->cluster(obj);\n', 1)
    for field, member in [('MaxChaseRadii', 'maxChaseRadius'), ('DefendRadii', 'defendRadius')]:
        first = block.index(' = ( i < m_spawnedUnit' + field)
        last = block.index(';', first)
        block = block[:first] + ' = camp->' + member + block[last:]
    first = block.index('\t\t\t\t\tconst Bool ignoreGuardLeash =')
    last = block.index(';', first)
    block = block[:first] + '\t\t\t\t\tconst Bool ignoreGuardLeash = FALSE' + block[last:]
    anchor = '\t\t// --- Per-unit state machine:'
    if 'const ArchipelagoSlotCluster* camp = TheAPCampSetup->cluster(obj);' in target[target.index('void UnlockableCheckSpawner::update()'):]:
        raise ValueError('Guard transfer already present')
    if target.count(anchor) != 1 or 'TheCombatLabRunner' in block:
        raise ValueError('Unexpected guard source/target')
    args.receipt.parent.mkdir(parents=True, exist_ok=True)
    backup = args.receipt.with_suffix('.before.cpp')
    if backup.exists() or args.receipt.exists():
        raise ValueError('Refusing to replace prior receipt/backup')
    backup.write_bytes(before)
    args.target.write_text(target.replace(anchor, block + anchor), encoding='utf-8', newline='\n')
    args.receipt.write_text(json.dumps({'donor': hashlib.sha256(args.donor.read_bytes()).hexdigest(),
        'before': hashlib.sha256(before).hexdigest(), 'after': hashlib.sha256(args.target.read_bytes()).hexdigest(),
        'scope': 'non-archived guard; AP radii and retained leashes'}, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
