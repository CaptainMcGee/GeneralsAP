"""Real AP CollectionState mission requirements; no game, GUI or network."""
from copy import deepcopy
import importlib
import json
from pathlib import Path
import sys
import types
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'build/archipelago/archipelago-worktree'))
from BaseClasses import CollectionState, MultiWorld
package = types.ModuleType('_mission_alternatives')
package.__path__ = [str(ROOT / 'vendor/archipelago/overlay/worlds/generalszh')]
sys.modules[package.__name__] = package
f = importlib.import_module(package.__name__ + '.foundry_source')


class MissionAlternatives(unittest.TestCase):
    def setUp(self):
        multi = MultiWorld(1)
        multi.worlds[1] = types.SimpleNamespace()
        self.state = CollectionState(multi)
        self.route = f.Route('USA', 'Air Force', native_science_has=lambda name: self.state.has(name, 1))
        self.unit = {'unitId': 'u', 'faction': 'USA', 'allRequiredItemIds': ['unit'],
            'sourceBuildFacts': {'status': 'verified', 'alwaysUnlocked': False, 'startingItemIds': [],
                'paths': [{'general': 'Air Force', 'producer': 'barracks',
                    'requirements': {'all': [{'item': 'facility'}, {'item': 'tech'}, {'science': 'promotion'}]}}]}}
        self.row = {'id': 'a', 'mapKey': 'tank', 'playerGeneral': 'Air Force', 'stage': 'win',
                    'unitIds': ['u'], 'requirements': {'all': []}, 'reviewState': 'reviewed'}
        self.source = {'schemaVersion': 3, 'unitBuildRules': [self.unit], 'missionAlternatives': [self.row]}

    def access(self, route=None):
        return f.mission_alternative_access(self.source, 'tank', 'win', route or self.route, self.state.has, 1)

    def grant(self, *names):
        for name in names: self.state.prog_items[1][name] += 1

    def test_actual_state_missing_facility_technology_and_promotion(self):
        for name in ('unit', 'facility', 'tech', 'promotion'):
            self.assertFalse(self.access(), name)
            self.grant(name)
        self.assertTrue(self.access())

    def test_same_general_all_units_and_or_alternatives(self):
        self.grant('unit', 'facility', 'tech', 'promotion')
        self.assertFalse(self.access(f.Route('China', 'Tank')))
        self.row['unitIds'].append('missing')
        self.assertFalse(self.access())
        other = deepcopy(self.row); other.update(id='b', unitIds=['u'])
        self.source['missionAlternatives'].append(other)
        self.assertTrue(self.access())

    def test_unresolved_requirements_fail_closed_and_proposals_do_not_grant(self):
        self.grant('unit', 'facility', 'tech', 'promotion')
        self.row['requirements'] = {'unresolved': 'unknown prerequisite'}
        self.assertFalse(self.access())
        self.row['requirements'] = {'all': []}
        self.row['reviewState'] = 'proposed'
        self.assertFalse(self.access())

    def test_optional_ownership_cannot_remove_access(self):
        self.grant('unit', 'facility', 'tech', 'promotion')
        self.assertTrue(self.access())
        self.grant('Building Repairs', 'Progressive Production', 'unrelated optional trigger')
        self.assertTrue(self.access())

    def test_notes_not_requirements_and_old_source_fails_closed(self):
        self.grant('unit', 'facility', 'tech', 'promotion')
        self.row['evidence'] = {'unresolved': ['unplayed Hold and economy uncertainty']}
        self.assertTrue(self.access())
        self.source['schemaVersion'] = 2
        self.assertFalse(self.access())

    def test_schema3_rejects_malformed_extensions(self):
        from test_foundry_content import fixtures
        source = fixtures()[0]
        source.update(schemaVersion=3, apCompatibility={'slotDataVersion': 3})
        row = {'id': 'test', 'label': 'Test', 'mapKey': 'air_force', 'playerGeneral': 'Tank',
            'stage': 'hold', 'unitIds': ['attacker'], 'requirements': {'all': []},
            'reviewState': 'reviewed', 'evidence': {'basis': 'reviewed_estimate',
                'sourceRefs': ['synthetic-only'], 'assumptions': [], 'unresolved': []}}
        source['missionAlternatives'] = [row]
        f.validate_logic_foundry_source(source)
        mutations = [lambda s: s['missionAlternatives'][0].update(strictQualified=True),
            lambda s: s['missionAlternatives'][0]['evidence'].update(strictQualified=True),
            lambda s: s['missionAlternatives'][0]['evidence'].update(sourceRefs=[]),
            lambda s: s['missionAlternatives'][0].update(playerGeneral='Air Force'),
            lambda s: s['missionAlternatives'][0].update(requirements={'item': 'unknown'}),
            lambda s: s['missionAlternatives'][0].update(requirements={'science': 'unknown'}),
            lambda s: s['apCompatibility'].update(slotDataVersion=2)]
        for mutate in mutations:
            invalid = deepcopy(source); mutate(invalid)
            with self.assertRaises(ValueError): f.validate_logic_foundry_source(invalid)


if __name__ == '__main__': unittest.main()
