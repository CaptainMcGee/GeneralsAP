import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from archipelago_prepare_placement_audit import parse_geometry, resolve_geometry, legacy_centers


class PlacementAuditTests(unittest.TestCase):
    def test_plain_object_does_not_capture_next_line_as_parent(self):
        data = {}
        parse_geometry('Object Rock\n Geometry = BOX\n GeometryMajorRadius = 35\nEnd\n', 'base', data)
        self.assertIsNone(data['Rock']['parent'])
        self.assertEqual(resolve_geometry(data, 'Rock')['GeometryMajorRadius'], '35')

    def test_reskin_partial_override_and_sources(self):
        data = {}
        parse_geometry('Object Base\n Geometry = CYLINDER\n GeometryMajorRadius = 25\nEnd\nObjectReskin Child Base\nEnd\n', 'base', data)
        parse_geometry('Object Child\n GeometryMajorRadius = 40\nEnd\n', 'patch', data)
        self.assertEqual(resolve_geometry(data, 'Child'), {'Geometry': 'CYLINDER', 'GeometryMajorRadius': '40'})
        self.assertEqual(data['Child']['sources'], ['base', 'patch'])

    def test_uncertain_inheritance_stays_unresolved(self):
        data = {}
        parse_geometry('ChildObject A B\nEnd\nChildObject B A\nEnd\n', 'fixture', data)
        self.assertIsNone(resolve_geometry(data, 'A'))
        self.assertIsNone(resolve_geometry(data, 'Missing'))

    def test_legacy_offsets_do_not_mutate_map_or_lose_native_spread_floor(self):
        text = '[GC_TankGeneral]\nClusterIds=TG_Easy,TG_Medium\nClusterTiers=easy,medium\nClusterAngles=0,1.5707963267948966\nClusterRadii=1000,1200\nClusterSpreads=82,104\nDefendRadius=375\nMaxChaseRadius=500\n'
        source = {'objects': [{'x': 400, 'y': 430, 'properties': {'waypointName': {'value': 'Player_1_Start'}}}]}
        before = copy.deepcopy(source)
        rows, start = legacy_centers(text, source)
        self.assertEqual(rows[0]['x'], 1400)
        self.assertEqual(rows[0]['spread'], 90)
        self.assertEqual(rows[0]['configuredSpread'], 82)
        self.assertAlmostEqual(rows[1]['y'], 1630)
        self.assertEqual(source, before)
        self.assertEqual(start, {'x': 400, 'y': 430})
        with self.assertRaises(ValueError):
            legacy_centers(text, {'objects': []})


if __name__ == '__main__':
    unittest.main()
