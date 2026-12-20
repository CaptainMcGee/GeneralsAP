"""Qualify native AP map names against the existing retail campaign, read-only."""
import argparse
import json
from pathlib import Path
import re

from archipelago_integration_snapshot import sha
from archipelago_build_foundry import REPO
from wnd_workbench import parse_big_index

QUALIFIED_INI = '1a6d41a7a2cb31e67ad2f868aca9264ad069c275e0074f8a0d970a336071e9a0'


def compare_names(campaign, entries):
    names = set(re.findall(r'^\s*Map\s+Maps[\\/]([^\\/\s]+)[\\/]\1\.map\s*$', campaign, re.M | re.I))
    missing = sorted(retail for _, retail, _ in entries if retail not in names)
    return {'retailCampaignLeaves': sorted(names), 'missingRetailLeaves': missing,
            'expectedCount': len(entries), 'passed': len(entries) == 8 and not missing}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists() or not args.out.resolve().is_relative_to((REPO / 'build/archipelago').resolve()):
        raise ValueError('Use a new isolated report file under this checkout build/archipelago')
    if sha(args.archive) != QUALIFIED_INI:
        raise ValueError('Unqualified INIZH archive; do not infer map identities')
    matches = [(off, size) for name, off, size in parse_big_index(args.archive)
               if name.replace('\\', '/').lower() == 'data/ini/campaign.ini']
    if len(matches) != 1:
        raise ValueError('Campaign source missing or ambiguous')
    with args.archive.open('rb') as stream:
        stream.seek(matches[0][0])
        campaign = stream.read(matches[0][1]).decode('latin1')
    header = REPO / 'GeneralsMD/Code/GameEngine/Include/GameLogic/APMapNames.h'
    entries = re.findall(r'\{"([a-z_]+)", "([A-Za-z0-9_]+)", "([A-Za-z0-9_]+)"\}', header.read_text())
    result = compare_names(campaign, entries)
    if not result['passed']:
        raise ValueError('Native map table does not match retail campaign: ' + str(result))
    result.update(schemaVersion=1, kind='generalsap_native_map_name_qualification',
                  archiveSha256=QUALIFIED_INI, headerSha256=sha(header),
                  readerSourceSha256=sha(REPO / 'GeneralsMD/Code/GameEngine/Source/GameLogic/ArchipelagoSlotData.cpp'),
                  inputMutated=False, gameLaunched=False, candidateRelinked=False,
                  names=[{'mapKey': key, 'retailLeaf': retail, 'acceptedLegacyLeaf': old} for key, retail, old in entries])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open('x', encoding='utf-8') as output:
        json.dump(result, output, indent=2, sort_keys=True)
        output.write('\n')
    print('Eight native AP map names match qualified Campaign.ini; source-only fix, no relink or launch.')


if __name__ == '__main__':
    main()
