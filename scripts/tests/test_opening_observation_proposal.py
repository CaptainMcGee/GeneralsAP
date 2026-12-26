import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import archipelago_prepare_opening_observation as proposal
from test_tank_player_case import profile, write
import archipelago_tank_once as once


class ObservationProposalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.case = self.root/'build/archipelago/case'
        self.runtime = self.root/'build/archipelago/runtime'
        self.plan_path = self.case/'launch-plan.json'
        self.out = self.root/'build/archipelago/new-proposal'
        self.case_id = 'tank-mission04-abcdef'
        self.slot = dict(seedId='OFFLINE-'+self.case_id.upper(), slotName='TankSliceReview',
                         sessionNonce=self.case_id+'-not-live',sourceHash='a'*64, combatProfileHash='b'*64,
                         startingMoneyPolicy={'initialCash':3000})
        self.plan = dict(caseId=self.case_id, runtime=str(self.runtime), candidateSha256='c'*64)
        write(self.plan_path, self.plan)
        write(self.runtime/'Inputs/Seed-Slot-Data.fixture.json', self.slot)
        self.addCleanup(patch.stopall)
        patch.object(proposal, 'REPO', self.root).start()
        self.preflight = patch.object(proposal, 'preflight', return_value=self.plan).start()

    def test_inspection_is_read_only_and_never_preflights_or_installs(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(proposal.main(['--plan',str(self.plan_path),'--out',str(self.out)]),0)
        self.preflight.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_proposal_is_exactly_bound_and_case_bytes_are_untouched(self):
        before = {str(p):p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        result = proposal.propose(self.plan_path, self.out)
        self.assertEqual(set(result['configuration']), proposal.KEYS)
        self.assertEqual(result['configuration'],proposal.validate(result['configuration'],self.case_id,self.slot))
        for name, data in before.items():self.assertEqual(Path(name).read_bytes(),data)
        self.assertTrue(result['notInstalled'] and result['notLaunchable'])
        self.assertFalse(result['gameLaunched'] or result['guiLaunched'] or result['candidateRecorderVerified'])
        self.assertEqual(json.loads((self.out/'opening-observation.proposal.json').read_text()),result)
        self.assertFalse(list(self.root.rglob('TankOpeningObservation.json')))

    def test_bad_schema_keys_types_run_ids_and_bindings_refuse(self):
        good=proposal.configuration(self.case_id,self.slot,'c'*32)
        for key,value in [('schemaVersion',True),('enabled',1),('enabled',False),('runId','C'*32),
                          ('runId','a'*31),('caseId','other'),*[(k,'different') for k in proposal.BINDINGS]]:
            bad={**good,key:value}
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                proposal.validate(bad,self.case_id,self.slot)
        for bad in ({**good,'extra':1},{k:v for k,v in good.items() if k!='enabled'}):
            with self.assertRaises(ValueError):proposal.validate(bad,self.case_id,self.slot)
        for slot in ({**self.slot,'sessionNonce':'wrong'}, {**self.slot,'sourceHash':'bad'}):
            with self.assertRaises(ValueError):proposal.configuration(self.case_id,slot)
        with self.assertRaises(ValueError):proposal.configuration('../case',self.slot)
        with self.assertRaises(ValueError):proposal.configuration(self.case_id,{**self.slot,'slotName':'x'*5000})

    def test_default_profile_allowlist_still_rejects_config(self):
        folder=self.root/'private/Archipelago'
        _,_,slot=profile(folder)
        write(folder/'TankOpeningObservation.json',proposal.configuration(self.case_id,self.slot))
        with self.assertRaisesRegex(ValueError,'unexpected files'):
            once.profile_check(folder,{'receivedItems':once.ITEMS},slot)

    def test_wrong_mission_or_opening_amount_refuses_without_output(self):
        for key,value in [('seedId','OTHER'),('slotName','OtherSlot'),('startingMoneyPolicy',{}),
                          ('startingMoneyPolicy',{'initialCash':3000.0}),
                          ('startingMoneyPolicy',{'initialCash':13000})]:
            write(self.runtime/'Inputs/Seed-Slot-Data.fixture.json',{**self.slot,key:value})
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                proposal.propose(self.plan_path,self.out)
            self.assertFalse(self.out.exists())

    def test_existing_external_case_and_runtime_outputs_refuse(self):
        self.out.mkdir();keep=self.out/'old';keep.write_bytes(b'preserve')
        for out in (self.out,self.root/'outside',self.root/'build/archipelago',
                    self.case/'new',self.runtime/'new'):
            with self.subTest(out=out),self.assertRaises(ValueError):proposal.propose(self.plan_path,out)
        self.assertEqual(keep.read_bytes(),b'preserve')
        self.assertFalse((self.case/'new').exists() or (self.runtime/'new').exists())

    def test_preflight_failure_writes_nothing_and_never_retries(self):
        self.preflight.side_effect=ValueError('Consumed or changed case')
        with self.assertRaisesRegex(ValueError,'Consumed'):proposal.propose(self.plan_path,self.out)
        self.preflight.assert_called_once_with(self.plan_path.resolve())
        self.assertFalse(self.out.exists())

    def test_cannot_add_under_a_different_sealed_package(self):
        for name in ('case-manifest.json','runtime-manifest.json','package.json'):
            other=self.root/'build/archipelago'/name.replace('.json','')
            write(other/name,{'preserve':True})
            before=(other/name).read_bytes()
            with self.subTest(name=name),self.assertRaisesRegex(ValueError,'sealed package'):
                proposal.propose(self.plan_path,other/'nested/new')
            self.assertEqual((other/name).read_bytes(),before)
            self.assertFalse((other/'nested').exists())
        self.preflight.assert_not_called()

    def test_explicit_inputs_required_and_no_install_or_launch_option(self):
        for args in (['propose'],['propose','--plan',str(self.plan_path)],['--launch'],['--install']):
            with contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):proposal.main(args)
        self.preflight.assert_not_called()


if __name__=='__main__':unittest.main()
