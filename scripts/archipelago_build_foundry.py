"""Compile saved Foundry data offline; never install or launch the output."""
import argparse
import importlib
import json
from pathlib import Path
import sys
import types

REPO = Path(__file__).resolve().parents[1]


def load_compiler():
    package = types.ModuleType('_foundry_offline')
    package.__path__ = [str(REPO / 'vendor/archipelago/overlay/worlds/generalszh')]
    sys.modules[package.__name__] = package
    return importlib.import_module(package.__name__ + '.foundry_content')


def read(path):
    def pairs(values):
        result = {}
        for key, value in values:
            if key in result:
                raise ValueError('Duplicate JSON key: ' + key)
            result[key] = value
        return result
    def invalid(value):
        raise ValueError('Non-finite JSON value: ' + value)
    return json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=pairs, parse_constant=invalid)


def donor_profile(donor, file_digest):
    data_paths = ('Data/Archipelago/cluster_tier_scaling.json',
                  'Data/Archipelago/challenge_unit_protection.json')
    behavior_paths = (
        'GeneralsMD/Code/GameEngine/Include/GameLogic/CampUnitModifiers.h',
        'GeneralsMD/Code/GameEngine/Source/GameLogic/CombatLabRunner.cpp',
        'GeneralsMD/Code/GameEngine/Source/GameLogic/UnlockableCheckSpawner.cpp',
        'GeneralsMD/Code/GameEngine/Source/GameLogic/AI/AIStates.cpp',
        'GeneralsMD/Code/GameEngine/Source/GameLogic/AI/AIGuard.cpp',
        'GeneralsMD/Code/GameEngine/Source/GameLogic/Object/Update/AIUpdate.cpp',
        'GeneralsMD/Code/GameEngine/Source/GameLogic/Object/Update/PointDefenseLaserUpdate.cpp',
        'GeneralsMD/Code/GameEngine/Source/GameLogic/Object/Update/AIUpdate/DeployStyleAIUpdate.cpp',
        'GeneralsMD/Code/GameEngine/Source/GameLogic/Object/Update/AIUpdate/AssaultTransportAIUpdate.cpp',
        'GeneralsMD/Code/GameEngine/Source/GameLogic/Object/Contain/OpenContain.cpp',
        'GeneralsMD/Code/GameEngine/Source/GameLogic/Object/Behavior/SlowDeathBehavior.cpp',
        'GeneralsMD/Code/GameEngine/Source/GameLogic/Object/Collide/SquishCollide.cpp',
        'GeneralsMD/Code/GameEngine/Source/GameLogic/Object/Update/MobMemberSlavedUpdate.cpp')
    profile = {'schemaVersion': 1, 'gameDifficulty': 'medium',
               'scaling': read(donor / data_paths[0]),
               'protection': read(donor / data_paths[1]),
               'inputHashes': {p: file_digest(donor / p) for p in (*data_paths, *behavior_paths)}}
    correction = donor / 'build/win32-vcpkg-playtest/GeneralsMD/Release/Maps/CombatLabArena/map.ini'
    profile['nativeObjectCorrections'] = {'kind': 'combat_arena_map_ini',
        'sha256': file_digest(correction), 'content': correction.read_text(encoding='utf-8')}
    return profile


def candidate_profile(path, digest):
    contract = read(path)
    if (not isinstance(contract, dict) or type(contract.get('schemaVersion')) is not int
            or contract['schemaVersion'] != 1 or not isinstance(contract.get('profile'), dict)
            or contract.get('combatProfileHash') != digest(contract['profile'])):
        raise ValueError('Invalid selected combat profile contract')
    return contract['profile']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source', 'evidence', 'cases', 'placements', 'out'):
        parser.add_argument('--' + name, type=Path, required=True)
    identity = parser.add_mutually_exclusive_group(required=True)
    identity.add_argument('--registry', type=Path)
    identity.add_argument('--new-registry', action='store_true')
    profiles = parser.add_mutually_exclusive_group(required=True)
    profiles.add_argument('--donor', type=Path)
    profiles.add_argument('--candidate-contract', type=Path,
                          help='Reuse an explicitly selected native/bridge combat profile')
    args = parser.parse_args()
    compiler = load_compiler()
    from_module = importlib.import_module('_foundry_offline.foundry_evidence')
    profile = (candidate_profile(args.candidate_contract, compiler.digest) if args.candidate_contract
               else donor_profile(args.donor, from_module.file_digest))
    registry = read(args.registry) if args.registry else {'schemaVersion': 1, 'camps': {}}
    evidence = compiler.bind_cases(read(args.evidence), read(args.cases), from_module.file_digest(args.cases))
    bundle, report = compiler.compile_content(read(args.source), evidence,
                                              read(args.placements), profile, registry)
    # Never replace an existing bundle, registry or report, including a failed build.
    args.out.mkdir(parents=True, exist_ok=False)
    for name, value in (('content.json', bundle), ('report.json', report),
                        ('registry.json', bundle['identityRegistry']),
                        ('counters.json', {'schemaVersion': 1, 'combatProfileHash': bundle['combatProfileHash'],
                                           'counters': bundle['counters']})):
        (args.out / name).write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + '\n', encoding='utf-8')
    readiness = importlib.import_module('_foundry_offline.foundry_readiness')
    preflight = readiness.seed_readiness(bundle)
    (args.out / 'readiness.json').write_text(json.dumps(preflight, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    (args.out / 'readiness.txt').write_text('\n'.join(readiness.readiness_lines(preflight)) + '\n', encoding='utf-8')
    # Candidate content only, never copied into a playtest installation here.
    from_module_loadouts = importlib.import_module('_foundry_offline.foundry_loadouts')
    correction = args.out / 'candidate-content/Data/APCampMarauder.ini'
    correction.parent.mkdir(parents=True, exist_ok=True)
    correction.write_bytes(from_module_loadouts.materialize_correction(profile))
    from archipelago_package_foundry import stage
    stage(bundle, args.out / 'ap-world', allow_blocked=True, candidate_contract=args.candidate_contract)
    lines = [f"{report['campCount']} camps, {report['rootCount']} roots, {report['counterCount']} counters.",
             'Production ready: no. See readiness.txt for seed blockers; live qualification remains pending.']
    lines += [f"{e['campId'] or 'Items'}: {e['message']}" for e in report['errors']]
    lines += report['pending']
    (args.out / 'report.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('\n'.join(lines))
    return 2 if preflight['blockers'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
