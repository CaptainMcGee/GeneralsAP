"""Record explicit camp-layout reviews in a new Foundry content file."""
import argparse
from copy import deepcopy
from pathlib import Path

from archipelago_build_foundry import load_compiler, read
from archipelago_verify_offline_path import write_new


def review(content, reviewed_bundle_hash, counts):
    compiler = load_compiler()
    from _foundry_offline.constants import MAP_SLOTS
    from _foundry_offline.mission_readiness import camp_context_hash
    from _foundry_offline.roster_scope import CAMP_COUNTS, camps_for_count

    compiler.validate_bundle(content)
    if content['bundleHash'] != reviewed_bundle_hash:
        raise ValueError('Content differs from the reviewed bundle hash')
    if content['validation']['errors'] or 'missionRules' not in content:
        raise ValueError('Camp count review requires unblocked compiled content with mission rules')
    if (not counts or any(type(count) is not int or count not in CAMP_COUNTS for count in counts)
            or len(set(counts)) != len(counts)):
        raise ValueError('Choose distinct reviewed counts from 6 through 9')

    output = deepcopy(content)
    rules = output['missionRules']
    old_binding = rules.get('campContextBinding', {})
    binding = dict(schemaVersion=2, maps=old_binding.get('maps'), counts=old_binding.get('counts', {}))
    for count in counts:
        selected = camps_for_count(content, count)
        binding['counts'][str(count)] = {key: camp_context_hash(content, key, camps=selected) for key in MAP_SLOTS}
    rules['campContextBinding'] = binding
    rules['rulesHash'] = compiler.digest({key: value for key, value in rules.items() if key != 'rulesHash'})
    output['bundleHash'] = compiler.digest({key: value for key, value in output.items() if key != 'bundleHash'})
    compiler.validate_bundle(output)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--content', type=Path, required=True)
    parser.add_argument('--reviewed-bundle-hash', required=True, help='bundleHash of the content that was inspected')
    parser.add_argument('--reviewed-count', type=int, action='append', required=True,
                        help='A reviewed count across all eight maps. Repeat for each approved count.')
    parser.add_argument('--out', type=Path, required=True, help='Path to a new output file')
    args = parser.parse_args()
    result = review(read(args.content), args.reviewed_bundle_hash, args.reviewed_count)
    write_new(args.out, result)
    print('Recorded camp layout fingerprints for', ', '.join(map(str, sorted(args.reviewed_count))), 'camps per mission.')


if __name__ == '__main__':
    main()
