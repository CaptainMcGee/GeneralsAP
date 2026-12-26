"""Bounded source parser checks; no script execution or mission qualification."""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import archipelago_inspect_tank_scripts as audit
DONOR = ROOT.parent.parent / '46e5/GeneralsAP'
MAP_READER_SCRIPT = DONOR / 'scripts/archipelago_generate_combat_lab_map.py'


@unittest.skipUnless(MAP_READER_SCRIPT.is_file(), 'Archived 46e5 map reader script not present')
class TankScriptInspectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = audit.map_reader(DONOR)

    def action(self, chunk_id, name_id, text):
        param = struct.pack('<iif', 2, 0, 0) + self.m.write_ascii(text)
        payload = struct.pack('<III', 8, (name_id << 8) | 3, 1) + param
        return self.m.write_chunk(chunk_id, 2, payload)

    def script(self, child):
        header = b''.join(self.m.write_ascii(v) for v in ('begin', '', '', ''))
        return header + bytes((1, 1, 1, 1, 1, 0)) + struct.pack('<i', 0) + child

    def test_real_shape_retains_names_conditions_and_flags(self):
        names = {1: 'ScriptAction', 2: 'ENABLE_SCRIPT'}
        row = audit.parse_script(self.m, 2, self.script(self.action(1, 2, 'next')), names, None)
        self.assertEqual((row['name'], row['active'], row['normal']), ('begin', True, True))
        self.assertEqual(row['actions'][0]['name'], 'ENABLE_SCRIPT')
        self.assertEqual(row['actions'][0]['parameters'][0]['text'], 'next')

    def test_truncation_invalid_keys_and_unknown_versions_are_rejected(self):
        names = {1: 'ScriptAction', 2: 'ENABLE_SCRIPT'}
        child = self.action(1, 2, 'next')
        for data in (self.script(child)[:-1], self.script(child[:14] + b'\x00' + child[15:])):
            with self.assertRaises(ValueError): audit.parse_script(self.m, 2, data, names, None)
        with self.assertRaises(ValueError): audit.parse_script(self.m, 9, self.script(child), names, None)

    def test_enable_chain_reports_missing_and_does_not_execute_actions(self):
        first = audit.parse_script(self.m, 2, self.script(self.action(1, 2, 'missing')),
                                   {1: 'ScriptAction', 2: 'ENABLE_SCRIPT'}, None)
        result = audit.follow_enable_chain([first], ['begin'])
        self.assertEqual([r['name'] for r in result['scripts']], ['begin'])
        self.assertEqual(result['unresolvedOrAmbiguous'], ['missing'])

    @unittest.skipUnless(audit.SOURCE_REVIEW.is_file(), 'Archived 20261024 mission-source.json receipt not present')
    def test_saved_tank_script_hash_and_victory_trigger(self):
        result = audit.inspect()
        self.assertEqual(result['unnamedLegacyExpressions'], 0)
        self.assertFalse(result['missionOutcomeProved'])
        self.assertFalse(result['independentXpProved'])
        rows = {r['name']: r for r in result['usaVictoryAndDefeatChain']['scripts']}
        condition = rows['END_Start_USA']['conditionsAny'][0][0]
        self.assertEqual(condition['name'], 'PLAYER_ALL_BUILDFACILITIES_DESTROYED')
        self.assertEqual(condition['parameters'][0]['text'], 'AIOpponent')
        self.assertIn('VICTORY', [a['name'] for a in rows['END_Final_USA']['actions']])

    @unittest.skipUnless(audit.SOURCE_REVIEW.is_file(), 'Archived 20261024 mission-source.json receipt not present')
    def test_air_force_victory_chain_is_resolved_but_not_a_playthrough(self):
        result = audit.inspect()
        chain = result['usaVictoryAndDefeatChain']
        self.assertEqual(chain['unresolvedOrAmbiguous'], [])
        rows = {row['name']: row for row in chain['scripts']}
        factions = {condition['parameters'][1]['text'] for group in rows['Win_Loss_Enable - USA']['conditionsAny']
                    for condition in group if condition['name'] == 'SKIRMISH_PLAYER_FACTION'}
        self.assertIn('AmericaAirForceGeneral', factions)
        for name, successor in (('END_Start_USA', 'END_Cheer_USA'),
                                ('END_Cheer_USA', 'END_Audio_USA'),
                                ('END_Audio_USA', 'END_Final_USA')):
            enabled = [p['text'] for action in rows[name]['actions'] if action['name'] == 'ENABLE_SCRIPT'
                       for p in action['parameters'] if p['type'] == 2]
            self.assertIn(successor, enabled)
        self.assertFalse(result['gameLaunched'])
        self.assertFalse(result['missionOutcomeProved'])
        self.assertFalse(result['independentXpProved'])


if __name__ == '__main__':
    unittest.main()
