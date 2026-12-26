"""Synthetic native-format bytes through the real admission path; no gameplay proof."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
import copy
import hashlib
import importlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from test_mission_evidence_admission import make_bundle, proof, mission, admitted, context
from test_tank_pathfinder_observation import RUN, row, current, boundary, encode

recorder = importlib.import_module('_foundry_offline.mission_recorder')
reader = importlib.import_module('_foundry_offline.tank_observation')


class MissionRecorderConnectionTests(unittest.TestCase):
    def setUp(self):
        self.bundle=make_bundle('medium')
        self.alt=mission.MissionAlternative('tank','win','air_force','synthetic-native-record',('attacker',))
        self.expected=dict(route=proof.route_identity(self.alt),runId=RUN,
            sourceHash=self.bundle['sourceHash'],combatProfileHash=self.bundle['combatProfileHash'],
            context={**context(),'observationContractId':recorder.CONTRACT_ID})
        self.rows=[current(row(0)),current(row(1,'script_victory_action')),
            current(row(2,'pre_clear_state')),boundary(3,'game_data_clear_begin'),
            boundary(4,'ap_reset_after_clear'),boundary(5,'engine_execute_returned')]
        for value in self.rows:
            if 'context' in value:
                value['context'].update(sourceHash=self.expected['sourceHash'],
                                        combatProfileHash=self.expected['combatProfileHash'])

    def diagnostic(self):
        return recorder.inspect_mission_observations(encode(*self.rows),self.expected)

    def test_closed_stream_and_script_victory_are_not_mission_proof(self):
        diagnostic=self.diagnostic()
        self.assertTrue(diagnostic.identity_matches)
        self.assertTrue(diagnostic.stream_lifecycle_closed)
        self.assertTrue(diagnostic.victory_action_observed)
        self.assertIn('exact_route_inventory_not_recorded',diagnostic.issues)
        self.assertIn('normal_process_settlement_not_recorded',diagnostic.issues)
        self.assertIn('native_runtime_hashes_not_recorded',diagnostic.issues)
        self.assertIn('mission_stage_unqualified',diagnostic.issues)
        self.expected['route']['stage']='hold'
        self.assertIn('hold_criteria_unqualified',self.diagnostic().issues)

    def test_cross_run_context_stage_and_general_are_not_borrowed(self):
        for key,value in [('runId','0'*32),('sourceHash','0'*64),('combatProfileHash','0'*64),
                          ('route',{**self.expected['route'],'general':'tank'}),
                          ('route',{**self.expected['route'],'mapKey':'laser'}),
                          ('route',{**self.expected['route'],'stage':'victory'})]:
            with self.subTest(key=key):
                changed=copy.deepcopy(self.expected);changed[key]=value
                try:
                    diagnostic=recorder.inspect_mission_observations(encode(*self.rows),changed)
                except ValueError:
                    continue
                self.assertFalse(diagnostic.identity_matches)

    def test_incomplete_and_malformed_records_cannot_claim_closed_stream(self):
        good=copy.deepcopy(self.rows)
        for rows in [good[:-1],good[:3]+[boundary(3,'engine_execute_returned')],
                     good[:4]+[boundary(4,'ap_reset_after_clear'),boundary(5,'ap_reset_after_clear'),
                               boundary(6,'engine_execute_returned')]]:
            self.assertFalse(recorder.inspect_mission_observations(encode(*rows),self.expected).stream_lifecycle_closed)
        data=encode(*good)
        for invalid in [data[:-1], data+encode(boundary(6,'application_quit_requested')),
                        data.replace(b'"sequence": 0',b'"sequence": 0, "sequence": 0')]:
            with self.assertRaises(ValueError):recorder.inspect_mission_observations(invalid,self.expected)
        self.rows=[current(row(0,'purchase_before','SCIENCE_Pathfinder')),boundary(1,'engine_execute_returned')]
        self.assertFalse(self.diagnostic().stream_lifecycle_closed)

    def test_actual_route_admission_reports_known_recorder_but_never_qualifies(self):
        data=encode(*self.rows).decode()
        record=dict(schemaVersion=1,kind='generalsap_mission_evidence',evidenceId=self.alt.evidence_ref,
            **self.expected,observation=data,observationSha256=hashlib.sha256(data.encode()).hexdigest())
        before=copy.deepcopy(self.bundle)
        with admitted([record]), patch.dict(proof.CURRENT_MISSION_CONTEXTS,
                {('tank','air_force'):self.expected['context']},clear=True):
            with self.assertRaisesRegex(ValueError,'exact_route_inventory_not_recorded'):
                mission.validate_alternatives((self.alt,),self.bundle)
            proof.MISSION_EVIDENCE_RECORDS[self.alt.evidence_ref]['observation']=data[:-1]
            changed=proof.MISSION_EVIDENCE_RECORDS[self.alt.evidence_ref]
            changed['observationSha256']=hashlib.sha256(changed['observation'].encode()).hexdigest()
            proof.APPROVED_MISSION_EVIDENCE_HASHES[self.alt.evidence_ref]=proof.digest(changed)
            with self.assertRaisesRegex(ValueError,'Malformed or incomplete'):
                mission.validate_alternatives((self.alt,),self.bundle)
        self.assertEqual(self.bundle,before)
        self.assertEqual(proof.OBSERVATION_VERIFIERS,{})
        self.assertEqual(mission.PROVEN_MISSION_ALTERNATIVES,())

    def test_existing_cli_and_world_share_reader_and_packager_carries_both_modules(self):
        from archipelago_inspect_tank_pathfinder_observation import inspect as cli_inspect
        data=encode(*self.rows)
        self.assertEqual(cli_inspect(data,RUN),reader.inspect(data,RUN))
        from archipelago_package_foundry import stage
        profile={'combatProfileHash':self.bundle['combatProfileHash'],'profile':self.bundle['combatProfile']}
        with tempfile.TemporaryDirectory() as folder,patch('archipelago_package_foundry.read',return_value=profile):
            output=Path(folder)/'package';receipt=stage(self.bundle,output)
            with zipfile.ZipFile(output/'generalszh.apworld') as archive:
                for file in ('mission_evidence.py','mission_recorder.py','tank_observation.py'):
                    name='generalszh/'+file;data=(output/name).read_bytes()
                    self.assertEqual(hashlib.sha256(data).hexdigest(),receipt['files'][name])
                    self.assertEqual(archive.read(name),data)


if __name__=='__main__':unittest.main()
