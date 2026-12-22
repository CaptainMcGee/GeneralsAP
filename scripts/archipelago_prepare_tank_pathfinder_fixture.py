"""Create an inert, test-only Tank mission fixture. Never launch a game or bridge."""
import argparse
import importlib
import json
from pathlib import Path
import re

from archipelago_build_foundry import load_compiler, read, REPO
from archipelago_bridge_local import canonicalize_session
from archipelago_integration_snapshot import sha
from archipelago_verify_offline_path import write_new

GROUPS = (
    'Shared_RocketInfantry', 'Shared_InfantryVehicles',
    'Shared_WarFactoriesArmsDealers', 'Shared_Artillery',
    'Shared_StrategyBuildings', 'Shared_MiscInfantry',
)
EXPECTED_IDS = (270100001, 270100012, 270100009, 270100004, 270100010, 270100013)
UNITS = ('AirF_AmericaInfantryMissileDefender', 'AirF_AmericaVehicleHumvee',
         'AirF_AmericaVehicleTomahawk', 'AirF_AmericaInfantryPathfinder')


def make_fixture(bundle):
    c = load_compiler()
    c.validate_bundle(bundle)
    if len(bundle['camps']) != 1 or len(bundle['camps'][0]['units']) != 6 or bundle['counters']:
        raise ValueError('Expected only the existing six-root component, without counter evidence')
    source = bundle['authoredSource']
    logic = importlib.import_module('_foundry_offline.foundry_source')
    bindings = importlib.import_module('_foundry_offline.item_groups').ITEM_BINDINGS
    if tuple(bindings[g][1] for g in GROUPS) != EXPECTED_IDS:
        raise ValueError('AP item identities changed; review before creating this fixture')
    by_label = {}
    for label in UNITS:
        matches = [u for u in source['unitBuildRules'] if u['gameCodeLabels'] == [label]]
        if len(matches) != 1:
            raise ValueError('Missing or ambiguous exact Air Force unit: ' + label)
        by_label[label] = matches[0]
    owned = set(GROUPS)
    has = lambda item, _: item in owned
    no_science = logic.Route('USA', 'Air Force', native_science_has=lambda _: False)
    with_pathfinder = logic.Route('USA', 'Air Force', native_science_has=lambda s: s == 'SCIENCE_Pathfinder')
    for label in UNITS[:3]:
        if not logic.unit_buildable(has, 1, by_label[label], no_science):
            raise ValueError('Fixture does not supply a required unit path: ' + label)
        if logic.unit_buildable(lambda *_: False, 1, by_label[label], no_science):
            raise ValueError('Unit became available without its required item: ' + label)
        if logic.unit_buildable(has, 1, by_label[label], logic.Route('China', 'Tank')):
            raise ValueError('Wrong general unexpectedly can field: ' + label)
    pathfinder = by_label[UNITS[3]]
    if (logic.unit_buildable(has, 1, pathfinder, no_science)
            or not logic.unit_buildable(has, 1, pathfinder, with_pathfinder)):
        raise ValueError('Pathfinder must retain its separate native promotion')
    slot = c.build_seed_data(bundle, 'OFFLINE-TANK-PATHFINDER-20261026', 'TankPathfinderReview',
        'tank-pathfinder-prepared-not-live', starter_generals=(0, 3, 6),
        promotion_policy={'schemaVersion': 1, 'mode': 'earned'},
        upgrade_policy={'schemaVersion': 3, 'delivery': 'free'})
    slot.update(fixtureOnly=True, runtimeCheckOnly=True, notForAPGeneration=True,
                placementReviewRequired=True, launchAuthorized=False)
    received = [{'sequence': i, 'kind': 'unlock_group', 'groupId': group}
                for i, group in enumerate(GROUPS)]
    session = canonicalize_session({'seedId': slot['seedId'], 'slotName': slot['slotName'],
        'sessionNonce': slot['sessionNonce'], 'startingGenerals': [0, 3, 6],
        'unlockedGenerals': [0, 3, 6], 'receivedItems': received,
        'sessionOptions': {'startingCashBonus': 0, 'productionMultiplier': 1.0,
                           'disableZoomLimit': False, 'starterGenerals': [0, 3, 6]},
        'notes': ['Test fixture only. No rank, XP, points, promotion or mission proof is granted.']})
    return slot, session, {'items': [{'group': g, 'name': bindings[g][0], 'id': bindings[g][1]}
                                    for g in GROUPS],
        'units': list(UNITS), 'promotion': 'SCIENCE_Pathfinder',
        'promotionGranted': False, 'nativeUsabilityVerified': False, 'launchAuthorized': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--content', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--run-id', required=True, help='A fresh 32-character lowercase hexadecimal case ID')
    args = parser.parse_args()
    if not re.fullmatch('[0-9a-f]{32}', args.run_id):
        raise ValueError('A fresh 32-character lowercase hexadecimal run ID is required')
    out = args.out.resolve()
    root = (REPO / 'build/archipelago').resolve()
    if not out.is_relative_to(root) or out == root or out.exists():
        raise ValueError('Output must be a new directory inside build/archipelago')
    before = sha(args.content)
    slot, session, inventory = make_fixture(read(args.content))
    if sha(args.content) != before:
        raise ValueError('Input changed while preparing fixture')
    out.mkdir(parents=True, exist_ok=False)
    observer = {'schemaVersion': 1, 'enabled': True, 'caseId': 'tank-pathfinder-evidence-v1',
                'runId': args.run_id}
    for name, value in (('Seed-Slot-Data.fixture.json', slot),
                        ('LocalBridgeSession.fixture.json', session), ('inventory.json', inventory),
                        ('TankPathfinderObservation.fixture.json', observer)):
        write_new(out / name, value)
    write_new(out / 'manifest.json', {'schemaVersion': 1, 'inputSha256': before,
        'fixtureOnly': True, 'runtimeReady': False, 'launchAuthorized': False,
        'files': {p.name: sha(p) for p in sorted(out.iterdir()) if p.is_file()}})


if __name__ == '__main__':
    main()
