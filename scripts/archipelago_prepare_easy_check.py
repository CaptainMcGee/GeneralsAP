"""Prepare a non-launchable single-camp integration checklist from saved content."""
import argparse
from copy import deepcopy
import importlib
import json
from pathlib import Path

from archipelago_build_foundry import load_compiler, read
from archipelago_integration_snapshot import sha

ROOT = Path(__file__).resolve().parents[1]


def read_receipt(path):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError('Duplicate receipt key: ' + key)
            result[key] = value
        return result
    return json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=pairs)


def prepare(source_document, profile_document, candidate, candidate_hash):
    compiler = load_compiler()
    constants = importlib.import_module('_foundry_offline.constants')
    wrapper = source_document.get('kind') == 'generalsap_camp_proposal'
    source = source_document['proposedSource'] if wrapper else source_document
    compiler.validate_logic_foundry_source(source)
    profile = profile_document['profile']
    if profile_document['combatProfileHash'] != compiler.digest(profile):
        raise ValueError('Frozen profile identity mismatch')
    if candidate.get('sha256') != candidate_hash or candidate.get('installed') or candidate.get('launched'):
        raise ValueError('Expected unchanged, uninstalled and unlaunched candidate receipt')
    camp = deepcopy(compiler.unique_index(source['clusterAccessRules'], 'clusterId')['technical_screen_easy'])
    authored = compiler.unique_index(source['clusters'], 'id')[camp['clusterId']]
    def projection(rows):
        return [(r['enemyUnitId'], r['count'], r['role'], r.get('upgrades', []),
                 r.get('weaponSetFlags', [])) for r in rows]
    if (camp['tier'] != 'easy' or camp['gate'] != 'none' or projection(camp['enemyUnits']) != projection(authored['enemyUnits'])
            or camp['authoredWeaknessTagIds'] != authored['authoredRequirements']['requiredWeaknessTagIds']
            or len(camp['enemyUnits']) != 1 or camp['enemyUnits'][0]['count'] != 3):
        raise ValueError('Selected authored camp changed; review this bounded check rather than resizing it')
    mission = compiler.unique_index(source['missions'], 'id')[camp['missionId']]
    enemy = camp['enemyUnits'][0]
    template = compiler.defender_template(source, mission, camp, enemy)
    if template != 'Chem_GLAVehicleTechnical':
        raise ValueError('Unexpected Toxin Technical template; do not guess variant equivalence')
    registry = {'schemaVersion': 1, 'camps': {}}
    signature = enemy.get('spawnEntryId', enemy['enemyUnitId'])
    allocation = compiler.allocate(registry, camp['clusterId'], mission['mapKey'],
                                    [f'{signature}#{n}' for n in range(1, 4)])
    roots = [{'rootId': key, 'template': template,
              'runtimeKey': constants.cluster_runtime_key(mission['mapKey'], allocation['index'], n),
              'apLocationId': constants.cluster_unit_location_id(mission['mapKey'], allocation['index'], n)}
             for key, n in sorted(allocation['roots'].items())]
    stages = [
        ('before_contact', 'Capture each root identity, owner, health/max-health, rank, damage modifiers, upgrades and starting position. Three roots only; no lab resources, forced power or automatic army orders.'),
        ('assistance', 'Attack one root naturally. Record the other living roots acquiring/helping against the threat while remaining bound to their camp.'),
        ('boundary_return', 'Lure the vehicles beyond the reviewed chase boundary. They must return without sustained reversals, stalls or loss of later target acquisition; then re-engage them.'),
        ('easy_crush', 'If a vehicle crushes infantry, verify the Easy-only 60-logical-frame cooldown after confirmed crushes, not slowed ordinary movement. If no two crushes occur, mark this assertion not exercised; do not manufacture a pass.'),
        ('natural_kill', 'Kill the first root naturally. Its exact runtime key must appear once as a logical completion; remaining roots must not complete. No smoke-completion injection or child checks.'),
        ('bridge_translation', 'Verify the packaged bridge translates that key to the exact listed numeric ID and preserves the seed/slot/session binding. Wrong-session input must be rejected offline.'),
        ('reload_reconnect', 'Save after the first kill with two roots alive. Reload and reconnect in the same isolated session. Completed state must remain monotonic; living roots must retain setup and still engage, without duplicate modifiers or logical rewards. Replayed transport messages are allowed; duplicate item grants are not.'),
        ('finish', 'Kill the other two roots naturally, confirm exactly three distinct root completions in total, then stop. No repeat balance trials or second camp.'),
    ]
    return {'schemaVersion': 1, 'kind': 'generalsap_easy_integration_check_plan',
        'status': 'offline_prepared_not_runtime_ready', 'launchAuthorized': False,
        'fixtureOnly': True, 'balanceEvidence': False, 'gameLaunchesPerformed': 0,
        'sourceHash': compiler.digest(source), 'sourceWasProposalWrapper': wrapper,
        'combatProfileHash': profile_document['combatProfileHash'],
        'candidateSha256': candidate_hash, 'camp': camp, 'mission': deepcopy(mission),
        'expectedTierScaling': deepcopy(profile['scaling']['gameDifficulty']['medium']['easy']),
        'healthRule': 'Frozen APCampSetup: remove existing rank health factor, assign frozen rank without leveling, apply tier HP once to the unranked base; verify runtime values, not just the JSON.',
        'protections': deepcopy(profile['protection']), 'expectedRootChecks': roots,
        'testOnlyRegistry': registry, 'placement': None,
        'playerSetup': {'route': 'Tank General (China)', 'suggestedUnit': 'Tank Hunter',
                        'counts': 'Choose a small manually controlled force for exercising behavior, not a balance verdict.',
                        'requirements': 'Verify actual unit unlock, native producer and technology ownership; no precollect-all, cross-faction substitution or invented promotion availability.'},
        'stages': [{'id': key, 'verify': text, 'result': 'pending_live'} for key, text in stages],
        'negativeControls': ['Ordinary enemy-general units keep normal stats/behavior.',
                             'Player units retain normal stats and obey manual commands.',
                             'No mission Hold/Win, victory medal or Boss completion is implied by a root kill.'],
        'stopOn': ['Wrong template/count/rank/modifier, duplicate tier health, or unsupported profile.',
                   'Unsafe placement, initial overlap, unreachable terrain or non-engagement.',
                   'Stall/oscillation, camp escape, lost assistance, or unexpected ordinary-army effects.',
                   'Missing/extra/wrong-session root check, duplicate logical reward, or save/reload corruption.',
                   'Any unexpected focus/input/audio impact or attempt to use a hidden GUI as headless.'],
        'unresolvedBeforeLive': ['Reviewed map placement and defend/chase radii; no coordinates fabricated.',
                                 'Isolated labelled runtime-check v3 package and session/item setup, passed through actual bridge/native readers; no real seed generation bypass.',
                                 'Review gameplay flags and actual absolute health/weapon values before asserting their checks passed.',
                                 'Fresh explicit foreground authorization and reviewed launcher; current native policy remains blocked.',
                                 'External AP server send/reconnect stays untested unless separately authorized; file translation alone is not server acknowledgment.'],
        'exclusions': ['No fabricated counter trials or new AP access rules.',
                       'No real camp/root registry edits or production publication.',
                       'No combat budgets, stats, AI, upgrades, leashes or settings changed.',
                       'No lab speed setting imposed on normal AP gameplay.',
                       'No deployment, game, browser, GUI, server or audio initialization.']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source', 'profile', 'candidate-receipt', 'out'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists() or not args.out.resolve().is_relative_to((ROOT / 'build/archipelago').resolve()):
        raise ValueError('Use a new isolated packet directory under this integration checkout build/archipelago')
    candidate = read_receipt(args.candidate_receipt)
    exe = Path(candidate['executable'])
    inputs = [args.source, args.profile, args.candidate_receipt, exe]
    before = {str(p.resolve()): sha(p) for p in inputs}
    packet = prepare(read(args.source), read(args.profile), candidate, before[str(exe.resolve())])
    if any(sha(Path(p)) != digest for p, digest in before.items()):
        raise ValueError('Protected packet inputs changed during preparation')
    args.out.mkdir(parents=True, exist_ok=False)
    for name, data in (('check-plan.json', packet), ('input-hashes.json', before),
                       ('pending-observations.json', {'kind': 'unperformed_live_checks',
                         'checks': {s['id']: {'status': 'not_run', 'evidence': []} for s in packet['stages']}})):
        (args.out / name).write_text(json.dumps(data, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    print(f'Prepared {len(packet["expectedRootChecks"])} roots; no runtime slot data or launch permission created: {args.out}')


if __name__ == '__main__':
    main()
