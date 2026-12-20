"""Fresh-case safety and empty state, without starting a game or bridge."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import archipelago_prepare_tank_slice_check as prep
from archipelago_verify_offline_path import write_new
from archipelago_integration_snapshot import sha


def slot_fixture():
    n=0;camps=[]
    for tier,count in (('easy',8),('medium',6),('hard',8)):
        roots=[]
        for _ in range(count):
            n+=1;roots.append({'apLocationId':270040000+n,'runtimeKey':'root'+str(n)})
        camps.append({'tier':tier,'units':roots})
    return {'version':3,'logicModel':'generalszh-foundry-optional-promotions-v1',
        'promotionPolicy':{'schemaVersion':2,'mode':'shuffled_optional'},'starterGenerals':[0,3,6],
        'upgradePolicy':{'schemaVersion':3,'delivery':'free'},
        'launchAuthorized':False,'seedId':'previous-fixture','slotName':'Old','sessionNonce':'old',
        'sourceHash':'source','combatProfileHash':'profile','maps':{'tank':{'clusters':camps}}}


class FreshTankCaseTests(unittest.TestCase):
    def test_initial_new_session_has_exact_policy_without_changing_factory_data(self):
        original={'receivedItems':deepcopy(prep.ITEMS),'sessionOptions':deepcopy(prep.OPTIONS)}
        with patch.object(prep,'player_fixture',return_value=(original,{'route':'Air Force'})):
            session,_=prep.initial_session({},slot_fixture())
        self.assertEqual(session['promotionMode'],'shuffled_optional')
        self.assertEqual(session['upgradeMode'],'free-v3')
        self.assertNotIn('promotionMode',original)
        self.assertEqual(session['receivedItems'],prep.ITEMS)

    def test_new_binding_preserves_every_camp_and_policy_without_modifying_source(self):
        original=slot_fixture();before=deepcopy(original)
        fresh=prep.fresh_slot(original,'tank-test-unique')
        self.assertEqual(original,before)
        self.assertNotEqual(fresh['seedId'],original['seedId'])
        self.assertNotEqual(fresh['sessionNonce'],original['sessionNonce'])
        self.assertEqual({k:v for k,v in fresh.items() if k not in ('seedId','slotName','sessionNonce')},
                         {k:v for k,v in original.items() if k not in ('seedId','slotName','sessionNonce')})

    def test_wrong_mode_tiers_counts_and_duplicate_root_ids_refuse(self):
        for mutate in (
            lambda s:s.update(version=2),lambda s:s.update(starterGenerals=[0,5,6]),
            lambda s:s.update(launchAuthorized=True),lambda s:s['promotionPolicy'].update(mode='earned'),
            lambda s:s['maps']['tank']['clusters'][0]['units'].pop(),
            lambda s:s['maps']['tank']['clusters'][1]['units'][0].update(apLocationId=270040001)):
            slot=slot_fixture();mutate(slot)
            with self.assertRaises(ValueError):prep.fresh_slot(slot,'new')

    def test_existing_case_refuses_before_reading_inputs_or_starting_console_job(self):
        with tempfile.TemporaryDirectory() as temp:
            out=Path(temp)
            with patch.object(prep,'verify_package') as verify,patch.object(prep,'check') as run:
                with self.assertRaises(ValueError):prep.prepare(out,out,out,out)
                verify.assert_not_called();run.assert_not_called()

    def make_profile(self, folder):
        slot=slot_fixture()
        state={k:slot[k] for k in ('seedId','slotName','sessionNonce')}
        state.update(receivedItems=deepcopy(prep.ITEMS),sessionOptions=deepcopy(prep.OPTIONS),
            promotionMode='shuffled_optional',upgradeMode='free-v3',
            startingGenerals=[0,3,6],unlockedGenerals=[0,3,6],lastAppliedReceivedItemSequence=-1)
        for key in ('completedChecks','completedLocations','capturedBuildingState','supplyPileState',
                    'unlockedUnits','unlockedBuildings','unlockedGroupIds'):
            state[key]=[]
        write_new(folder/'Seed-Slot-Data.json',slot)
        write_new(folder/'LocalBridgeSession.json',state)
        inbound={**state,'slotDataVersion':3,'slotDataPath':'Seed-Slot-Data.json',
            'slotDataHash':'sha256:'+sha(folder/'Seed-Slot-Data.json'),
            'promotionMode':'shuffled_optional','upgradeMode':'free-v3'}
        write_new(folder/'Bridge-Inbound.json',inbound)
        (folder/'Bridge-Events.jsonl').write_text('')
        return state,slot,inbound

    def test_actual_profile_contract_rejects_extra_progress_bonus_or_wrong_policy(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp);session,slot,inbound=self.make_profile(folder)
            prep.verify_profile(folder,session,slot)
            for key,value in (('completedChecks',['fake']),('receivedPromotions',['air_force:SCIENCE_Pathfinder']),
                ('receivedUpgrades',['unknown']),('receivedVictoryMedals',['tank']),
                ('promotionMode','earned'),('upgradeMode','free-v2')):
                bad=deepcopy(inbound);bad[key]=value
                (folder/'Bridge-Inbound.json').write_text(__import__('json').dumps(bad))
                with self.assertRaises(ValueError):prep.verify_profile(folder,session,slot)


if __name__=='__main__':unittest.main()
