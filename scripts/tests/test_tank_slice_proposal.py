"""Exact draft counts/identities and unchanged authored/profile inputs; no game."""
from copy import deepcopy
import importlib
from pathlib import Path
import sys
import unittest

_THIS_DIR = str(Path(__file__).resolve().parent)
_SCRIPTS_DIR = str(Path(__file__).resolve().parents[1])
for _p in (_SCRIPTS_DIR, _THIS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from test_foundry_content import c
from archipelago_build_foundry import read
from archipelago_prepare_tank_slice import proposal, MEDIUM, EASY, HARD

ROOT = Path(__file__).resolve().parents[2]
COMPONENT_PATH = ROOT / 'build/archipelago/tank-combined-prep-20261025-a/packet/Inspection/content.json'


@unittest.skipUnless(COMPONENT_PATH.is_file(), 'Archived 20261025 Tank inspection packet not present')
class TankSliceProposalTests(unittest.TestCase):
    def component(self):
        return read(ROOT/'build/archipelago/tank-combined-prep-20261025-a/packet/Inspection/content.json')

    def test_exact_counts_general_variants_and_original_medium(self):
        component=self.component();before=deepcopy(component)
        source,roster,registry=proposal(component)
        self.assertEqual(component,before)
        self.assertEqual({r['tier']:r['rootCount'] for r in roster},{'easy':8,'medium':6,'hard':8})
        self.assertEqual(next(r for r in source['clusters'] if r['id']==MEDIUM),component['authoredSource']['clusters'][0])
        self.assertEqual(registry['camps'][MEDIUM],component['identityRegistry']['camps'][MEDIUM])
        self.assertEqual([r['template'] for r in next(camp for camp in roster if camp['id']==EASY)['roots']],['Tank_ChinaInfantryRedguard']*8)
        hard=next(camp for camp in roster if camp['id']==HARD)
        self.assertEqual(sorted(r['template'] for r in hard['roots']),sorted(['Tank_ChinaTankEmperor']*4+['Tank_ChinaVehicleHelix']*4))
        self.assertEqual(hard['requirements'],['anti_elite','anti_air'])
        self.assertTrue(all(camp['reviewed'] is False for camp in roster))

    def test_exact_compiler_preserves_roots_profile_and_absent_evidence(self):
        component=self.component();source,roster,registry=proposal(component)
        placements={'schemaVersion':1,'camps':{r['id']:{'mapKey':'tank','center':{'x':1000,'y':1000,'radius':225},
            'defendRadius':375,'maxChaseRadius':500} for r in roster}}
        placements['camps'][MEDIUM]['center']=deepcopy(component['camps'][0]['center'])
        manifest={'schemaVersion':2,'kind':'combat_lab_experiment','fileHashes':{},'settings':{'purpose':'synthetic_offline_test'}}
        manifest['experimentId']=c.digest(manifest)
        evidence={'schemaVersion':2,'kind':'combat_lab_evidence','manifest':manifest,'recommendations':[]}
        bundle,report=c.compile_content(source,evidence,placements,component['combatProfile'],registry)
        self.assertEqual(report['errors'],[])
        self.assertEqual(report['rootCount'],22)
        self.assertEqual(bundle['counters'],[])
        self.assertEqual(bundle['combatProfile'],component['combatProfile'])
        self.assertEqual(next(v for v in bundle['camps'] if v['clusterId']==MEDIUM),component['camps'][0])
        roots=[r for camp in bundle['camps'] for r in camp['units']]
        self.assertEqual(len({r['apLocationId'] for r in roots}),22)
        renamed=deepcopy(source)
        renamed['clusters'].reverse();renamed['clusterAccessRules'].reverse()
        for row in renamed['clusterAccessRules']:row['label']='Renamed proposal'
        for row in renamed['clusters']:row['label']='Renamed proposal'
        rebuilt,_=c.compile_content(renamed,evidence,placements,component['combatProfile'],registry)
        self.assertEqual([[r['runtimeKey'] for r in camp['units']] for camp in bundle['camps']],
                         [[r['runtimeKey'] for r in camp['units']] for camp in rebuilt['camps']])
        missing=deepcopy(placements);del missing['camps'][EASY]
        _,bad=c.compile_content(source,evidence,missing,component['combatProfile'],registry)
        self.assertTrue(any('placement' in e['message'].lower() for e in bad['errors']))
        readiness=importlib.import_module('_foundry_offline.foundry_readiness').seed_readiness(bundle,(0,3,6),'shuffled_optional')
        self.assertFalse(readiness['readyForGeneration'])
        self.assertEqual(len(readiness['missionRuleGaps']),16)

    def test_ambiguous_input_and_new_general_alias_cannot_replace_medium(self):
        component=self.component();component['camps'][0]['units'].pop()
        with self.assertRaises(ValueError):proposal(component)
        component=self.component()
        rules=component['authoredSource']['unitBuildRules']
        emperor=next(r for r in rules if r['sourceBuildFacts'].get('engineLabel')=='Tank_ChinaTankEmperor')
        emperor['sourceBuildFacts']['status']='unavailable'
        with self.assertRaises(ValueError):proposal(component)


if __name__=='__main__':unittest.main()
