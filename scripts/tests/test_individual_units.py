"""Exact item identities and route prerequisites; no game or network."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
import copy
import unittest
from test_foundry_content import c, Route, fixtures
from _foundry_offline import individual_units as u
from _foundry_offline.individual_unit_catalog import UNITS, CATALOG_HASH
from archipelago_generate_individual_units import catalog, outputs, ATTACHMENT_ROOTS


class IndividualTests(unittest.TestCase):
    def test_attachments_are_not_items_and_their_ids_stay_reserved(self):
        source=fixtures()[0];unit=self.unit()
        unit['general']='Nuke';unit['sourceBuildFacts']['paths'][0]['general']='Nuke'
        unit['unitId']='attachment';unit['sourceBuildFacts']['engineLabel']='Nuke_ChinaTankOverlordGattlingCannon'
        source['unitBuildRules']=[unit]
        previous={'schemaVersion':1,'reserved':{'unit.Nuke_ChinaTankOverlordGattlingCannon':270110100}}
        kept,body,_,excluded=catalog(source,previous)
        self.assertEqual(kept,previous);self.assertEqual(body['units'],[])
        self.assertEqual(body['attachmentRoots'],ATTACHMENT_ROOTS)
        self.assertEqual(excluded,['attachment'])

    def test_attachment_uses_root_permission_but_keeps_loadout_prerequisites(self):
        unit=self.unit();unit['general']='Nuke'
        facts=unit['sourceBuildFacts'];facts['engineLabel']='Nuke_ChinaTankOverlordGattlingCannon'
        facts['paths'][0]['general']='Nuke'
        root=next(r for r in UNITS if r[2]=='Nuke_ChinaTankOverlord')
        parent=copy.deepcopy(unit);parent['sourceBuildFacts']['engineLabel']=root[2]
        parent['sourceBuildFacts']['paths'][0]['requirements']['all'].append({'item':'TankTechnology'})
        purchase_rules={root[2]:parent}
        owned={root[4],'Shared_WarFactoriesArmsDealers','TankTechnology'}
        has=lambda key,player:key in owned
        route=Route('China','Nuke',native_science_has=lambda _:True)
        self.assertFalse(u.can_field(has,1,unit,route))
        self.assertTrue(u.can_field(has,1,unit,route,purchase_rules=purchase_rules))
        owned.remove('TankTechnology')
        self.assertFalse(u.can_field(has,1,unit,route,purchase_rules=purchase_rules))
        owned.add('TankTechnology')
        owned.remove('Shared_WarFactoriesArmsDealers')
        self.assertFalse(u.can_field(has,1,unit,route,purchase_rules=purchase_rules))
        owned.add('Shared_WarFactoriesArmsDealers');owned.remove(root[4])
        self.assertFalse(u.can_field(has,1,unit,route,purchase_rules=purchase_rules))
        self.assertTrue(all(r[2] not in ATTACHMENT_ROOTS for r in UNITS))
    def unit(self):
        unit=fixtures()[0]['unitBuildRules'][0]
        unit['sourceBuildFacts']['engineLabel']='Tank_ChinaInfantryTankHunter'
        unit['sourceUnlockGroupIds']=['Shared_RocketInfantry']
        unit['allRequiredItemIds']=['Shared_RocketInfantry','Shared_WarFactoriesArmsDealers']
        unit['sourceBuildFacts']['paths'][0]['requirements']={'all':[
            {'item':'Shared_RocketInfantry'},{'item':'Shared_WarFactoriesArmsDealers'},
            {'science':'SCIENCE_Required'}]}
        return unit

    def test_specific_item_is_not_a_whole_category(self):
        unit=self.unit();row=next(r for r in UNITS if r[2]=='Tank_ChinaInfantryTankHunter')
        owned={'Shared_RocketInfantry','Shared_WarFactoriesArmsDealers'}
        has=lambda key,player:key in owned
        route=Route('China','Tank',native_science_has=lambda _:True)
        self.assertFalse(u.can_field(has,1,unit,route))
        owned.remove('Shared_RocketInfantry');owned.add(row[4])
        self.assertTrue(u.can_field(has,1,unit,route))
        owned.remove('Shared_WarFactoriesArmsDealers');self.assertFalse(u.can_field(has,1,unit,route))
        owned.add('Shared_WarFactoriesArmsDealers')
        self.assertFalse(u.can_field(has,1,unit,Route('China','Tank',native_science_has=lambda _:False)))
        self.assertFalse(u.can_field(has,1,unit,Route('USA','Air Force',native_science_has=lambda _:True)))

    def test_versioned_modes_preserve_general_catalog(self):
        self.assertEqual(u.policy()['catalogHash'],CATALOG_HASH)
        self.assertEqual(u.policy('individual_shared')['schemaVersion'],2)
        self.assertEqual(u.require_runtime(),u.policy())
        with self.assertRaises(ValueError):u.policy('unknown')
        self.assertTrue(all(r[3] in (0,3,6) for r in u.selected_items([0,3,6])))
        self.assertNotEqual(u.selected_items([0,3,6]),u.selected_items([1,4,7]))

    def test_registry_keeps_ids_after_reordering_rename_and_removal(self):
        source=fixtures()[0];unit=source['unitBuildRules'][0]
        source['unitBuildRules']=[unit]
        unit['displayName']='Tank Hunter (Tank)'
        registry,body,pin,_=catalog(source)
        original=body['units'][0][1]
        unit['displayName']='Renamed';source['unitBuildRules'].reverse()
        registry2,body2,_,_=catalog(source,registry)
        self.assertEqual(body2['units'][0][1],original)
        source['unitBuildRules']=[]
        kept,empty,_,_=catalog(source,registry2)
        self.assertEqual(kept,registry2);self.assertEqual(empty['units'],[])
        bad=copy.deepcopy(registry);bad['reserved']['different']=original
        with self.assertRaises(ValueError):catalog(source,bad)

    def test_generated_parity_and_exact_aliases(self):
        source=fixtures()[0];unit=source['unitBuildRules'][0];unit['displayName']='Tank Hunter (Tank)'
        source['unitBuildRules']=[unit]
        alias=copy.deepcopy(unit);alias['unitId']='alias';source['unitBuildRules'].append(alias)
        registry,body,pin,_=catalog(source)
        self.assertEqual(len(body['units']),1)
        self.assertEqual(set(body['units'][0][5]),{'attacker','alias'})
        generated=outputs(registry,body,pin)
        self.assertEqual(len(generated),4)
        self.assertTrue(all(pin in text for name,text in generated.items() if not name.endswith('.json')))
        self.assertEqual(len({r[1] for r in UNITS}),len(UNITS))

    def test_catalog_reproduces_and_ids_do_not_collide(self):
        import importlib
        import test_foundry_ap_state  # Loads the existing inert AP test services.
        items=importlib.import_module('_foundry_offline.items')
        self.assertEqual(len(items.ITEM_NAME_TO_ID),len(set(items.ITEM_NAME_TO_ID.values())))
        self.assertTrue(all(items.ITEM_NAME_TO_ID[r[4]]==r[1] for r in UNITS))
        from archipelago_build_foundry import REPO, read
        import hashlib, json
        registry=read(REPO/'Data/Archipelago/contracts/individual_units_registry.json')
        body={'schemaVersion':2,'mode':'individual_general','units':[list(r) for r in UNITS],
              'attachmentRoots':ATTACHMENT_ROOTS}
        pin=hashlib.sha256(json.dumps(body,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        self.assertEqual(pin,CATALOG_HASH)
        self.assertTrue(all(registry['reserved'][r[0]]==r[1] for r in UNITS))
        self.assertEqual(set(registry['reserved'])-{r[0] for r in UNITS},
                         {'unit.'+name for name in ATTACHMENT_ROOTS})
        for name,text in outputs(registry,body,pin).items():
            self.assertEqual((REPO/name).read_text(encoding='utf-8'),text)

    def test_queue_refusal_precedes_payment_or_reservation(self):
        from archipelago_build_foundry import REPO
        from test_native_boss_admission import function
        path=REPO/'GeneralsMD/Code/GameEngine/Source/GameLogic/Object/Update/ProductionUpdate.cpp'
        body=function(path.read_text(),'Bool ProductionUpdate::queueCreateUnit(')
        gate=body.index('isIndividualUnitPurchaseBlocked')
        self.assertLess(gate,body.index('reserveDoorForExit'))
        self.assertLess(gate,body.index('money->withdraw'))


if __name__=='__main__':unittest.main()
