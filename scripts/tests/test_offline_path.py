import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from archipelago_build_foundry import read, REPO
from archipelago_verify_offline_path import component_bundle
from test_foundry_content import fixtures


def component_inputs():
    source = fixtures()[0]
    source['missions'] = [{'id': 'tank', 'mapKey': 'tank'}]
    entries = []
    source['enemySpawnableUnits'] = []
    for index, (template, count) in enumerate((('Tank_ChinaInfantryTankHunter', 4), ('Tank_ChinaTankBattleMaster', 2))):
        uid = 'enemy_' + str(index)
        unit = deepcopy(source['unitBuildRules'][-1])
        unit.update(unitId=uid, gameCodeLabels=[template], faction='China', general='Tank')
        unit['sourceBuildFacts'].update(engineLabel=template)
        unit['sourceBuildFacts']['paths'][0]['general'] = 'Tank'
        source['unitBuildRules'].append(unit)
        entries.append({'enemyUnitId': uid, 'count': count, 'role': 'core', 'engineTemplateIds': [template]})
        source['enemySpawnableUnits'].append({'id': uid, 'engineTemplateIds': [template], 'spawnPools': ['medium'],
                                             'clusterWeaknessTagIds': ['anti_rifle_infantry']})
    rule = source['clusterAccessRules'][0]
    rule.update(clusterId='rocket_tank_hold_medium', missionId='tank', tier='medium', gate='mission_hold', enemyUnits=entries)
    source['clusters'][0].update(id=rule['clusterId'], tier='medium', gate='mission_hold', enemyUnits=deepcopy(entries))
    audit = {'mapId': 'GC_TankGeneral', 'authoredPlacementsChanged': False, 'mediumIntegrationReview':
        {'id': 'rocket_tank_hold_medium_placement_review', 'status': 'needs_native_and_script_review',
         'reviewed': False, 'rootCount': 6, 'spread': 225, 'defendRadius': 375, 'maxChaseRadius': 500, 'x': 1270, 'y': 1281}}
    return {'proposedSource': source}, read(REPO / 'Data/Archipelago/contracts/foundry_combat_profile.json'), audit


class OfflinePathTests(unittest.TestCase):
    def test_saved_requirements_preserved_no_evidence_or_source_mutation(self):
        args = component_inputs()
        before = deepcopy(args)
        _, _, bundle, report = component_bundle(*args)
        self.assertEqual(report['rootCount'], 6)
        self.assertEqual(bundle['camps'][0]['requiredMissionGate'], 'hold')
        self.assertEqual(bundle['counters'], [])
        self.assertEqual(args, before)

    def test_rejected_or_wrong_map_placement_is_not_a_component_fallback(self):
        for change in ({'mapId': 'GC_ChemGeneral'}, {'authoredPlacementsChanged': True}):
            args = component_inputs()
            args[2].update(change)
            with self.assertRaises(ValueError): component_bundle(*args)
        args = component_inputs()
        args[2]['mediumIntegrationReview']['status'] = 'rejected_by_offline_checks'
        with self.assertRaises(ValueError): component_bundle(*args)

    def test_changed_profile_and_root_counts_stop_instead_of_resizing(self):
        args = component_inputs()
        args[1]['profile']['gameDifficulty'] = 'hard'
        with self.assertRaises(ValueError): component_bundle(*args)
        args = component_inputs()
        args[0]['proposedSource']['clusterAccessRules'][0]['enemyUnits'][0]['count'] = 5
        with self.assertRaises(ValueError): component_bundle(*args)


if __name__ == '__main__':
    unittest.main()
