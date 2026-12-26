"""A reduced-money fixture is explicit, unused, and never live evidence."""
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

_THIS_DIR = str(Path(__file__).resolve().parent)
_SCRIPTS_DIR = str(Path(__file__).resolve().parents[1])
for _p in (_SCRIPTS_DIR, _THIS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import test_tank_slice_fresh_case as existing
from archipelago_build_foundry import load_compiler, read, REPO
load_compiler()
import archipelago_prepare_tank_slice_check as prep
from archipelago_prepare_tank_opening_check import current_component, staged_money_receipt, assemble
from archipelago_tank_once import profile_check
from _foundry_offline.permanent_rewards import delivery_fields

slot_fixture=existing.slot_fixture


def opening_slot():
    return {**slot_fixture(),**delivery_fields(prep.opening_policy())}


class TankOpeningCaseTests(unittest.TestCase):
    def test_opening_explicit_and_ordinary_case_unchanged(self):
        old=slot_fixture();saved=deepcopy(old)
        self.assertEqual(prep.fresh_slot(old,'fresh')['logicModel'],old['logicModel'])
        with self.assertRaises(ValueError):prep.fresh_slot(old,'fresh',opening_check=True)
        new=opening_slot();before=deepcopy(new)
        with self.assertRaises(ValueError):prep.fresh_slot(new,'fresh')
        made=prep.fresh_slot(new,'fresh',opening_check=True)
        self.assertEqual(made['maps'],new['maps'])
        self.assertEqual(made['startingMoneyPolicy']['initialCash'],3000)
        self.assertEqual((old,new),(saved,before))

    def test_changed_money_policies_or_extra_modes_fail(self):
        for mutate in (
            lambda s:s['startingMoneyPolicy'].update(initialCash=3500),
            lambda s:s['startingMoneyPolicy'].update(step=1000),
            lambda s:s['startingMoneyPolicy'].update(rewardsEnabled=False),
            lambda s:s['workRewardPolicy'].update(id='changed'),
            lambda s:s.update(trapPolicy={}),lambda s:s.update(unitUnlockPolicy={})):
            s=opening_slot();mutate(s)
            with self.assertRaises(ValueError):prep.fresh_slot(s,'fresh',opening_check=True)

    def test_initial_session_is_bound_but_has_no_money_grant(self):
        s=opening_slot();original={'receivedItems':deepcopy(prep.ITEMS),'sessionOptions':deepcopy(prep.OPTIONS)}
        with patch.object(prep,'player_fixture',return_value=(original,{})):
            session,_=prep.initial_session({},s)
        self.assertEqual(session['receivedItems'],prep.ITEMS)
        self.assertEqual(session['startingMoneyPolicy'],s['startingMoneyPolicy'])
        self.assertNotIn('startingMoneyPolicy',original)
        session['startingMoneyPolicy']['initialCash']=9999
        self.assertEqual(s['startingMoneyPolicy']['initialCash'],3000)

    def test_initial_profile_rejects_policy_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp);session,slot,inbound=existing.FreshTankCaseTests().make_profile(folder)
            fields=delivery_fields(prep.opening_policy());slot.update(fields)
            for key in ('startingMoneyPolicy','workRewardPolicy','unitSupportPolicy'):
                session[key]=deepcopy(slot[key]);inbound[key]=deepcopy(slot[key])
            for name,value in (('LocalBridgeSession.json',session),('Seed-Slot-Data.json',slot)):
                (folder/name).write_text(__import__('json').dumps(value))
            from archipelago_integration_snapshot import sha
            inbound['slotDataHash']='sha256:'+sha(folder/'Seed-Slot-Data.json')
            (folder/'Bridge-Inbound.json').write_text(__import__('json').dumps(inbound))
            profile_check(folder,session,slot)
            inbound['startingMoneyPolicy']['initialCash']=3500
            (folder/'Bridge-Inbound.json').write_text(__import__('json').dumps(inbound))
            with self.assertRaisesRegex(ValueError,'policy changed'):profile_check(folder,session,slot)

    def test_idle_status_is_optional_but_exact_and_seed_bound(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp);session,slot,_=existing.FreshTankCaseTests().make_profile(folder)
            status={'schemaVersion':1,'kind':'generalsap_bridge_status','state':'disconnected',
                'updatedAtUnixSeconds':1793480000,'transportOpen':False,'authenticated':False,
                'itemHistorySynced':False,'acknowledgedLocations':[],'errorCode':'',
                **{k:slot.get(k,'') for k in ('seedId','slotName','sessionNonce','sourceHash','combatProfileHash')}}
            (folder/'Bridge-Status.json').write_text(json.dumps(status))
            profile_check(folder,session,slot)
            for key,value in (('schemaVersion',True),('seedId','wrong'),('sessionNonce','wrong'),('sourceHash','wrong'),
                ('combatProfileHash','wrong'),('state','connected'),('authenticated',True),
                ('transportOpen',0),('itemHistorySynced',True),('acknowledgedLocations',[270040001]),
                ('updatedAtUnixSeconds',True),('errorCode','failed'),('command','unexpected')):
                bad={**status,key:value};(folder/'Bridge-Status.json').write_text(json.dumps(bad))
                with self.subTest(key=key),self.assertRaisesRegex(ValueError,'status'):profile_check(folder,session,slot)

    def test_later_receipt_is_not_a_replacement_session(self):
        s=opening_slot();before=deepcopy(s)
        staged=staged_money_receipt(s)
        self.assertFalse(staged['applied'] or staged['applyAutomatically'])
        self.assertEqual(staged['appendReceipt']['sequence'],1)
        self.assertEqual(staged['expectedCashIncrease'],500)
        for key in ('receivedItems','completedChecks','lastAppliedReceivedItemSequence','sessionOptions'):
            self.assertNotIn(key,staged)
        self.assertEqual(s,before)
        s['startingMoneyPolicy']['initialCash']=2500
        with self.assertRaises(ValueError):staged_money_receipt(s)

    def test_existing_output_refuses_before_packaging(self):
        with tempfile.TemporaryDirectory() as tmp,patch('archipelago_prepare_tank_opening_check.package') as run:
            out=Path(tmp)
            with self.assertRaises(ValueError):assemble(out,out,out,out)
            run.assert_not_called()

    @unittest.skipUnless((REPO/'build/archipelago/tank-combined-prep-20261025-a/packet/Inspection/content.json').is_file(), 'Archived 20261025 Tank inspection packet not present')
    def test_historical_component_retains_ids_and_authored_rules_not_old_stats(self):
        source=read(REPO/'build/archipelago/tank-combined-prep-20261025-a/packet/Inspection/content.json')
        before=deepcopy(source)
        profile=read(REPO/'Data/Archipelago/contracts/foundry_combat_profile.json')
        made=current_component(source,profile)
        self.assertEqual(source,before)
        self.assertEqual(made['authoredSource'],source['authoredSource'])
        self.assertEqual(made['identityRegistry'],source['identityRegistry'])
        self.assertEqual(made['combatProfileHash'],profile['combatProfileHash'])
        self.assertEqual(made['camps'][0]['tierScaling'],{'hpMult':3.5,'dmgMult':1.5,'veterancyRank':2})
        self.assertEqual(made['counters'],[])


if __name__=='__main__':unittest.main()
