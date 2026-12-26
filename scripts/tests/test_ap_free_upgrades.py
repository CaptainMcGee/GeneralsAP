"""New free-delivery contracts only; fixtures are not combat evidence."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
import importlib
import unittest
from test_foundry_content import c, fixtures, Route
from test_foundry_ap_state import MultiWorld, CollectionState
from archipelago_generate_free_upgrades import generated_sources
from pathlib import Path

u=importlib.import_module('_foundry_offline.free_upgrades')
items=importlib.import_module('_foundry_offline.items')


class FreeUpgradeTests(unittest.TestCase):
    def unit(self,label,faction,general):
        unit=fixtures()[0]['unitBuildRules'][0]
        unit.update(faction=faction,general=general)
        unit['sourceBuildFacts']['engineLabel']=label
        unit['sourceBuildFacts']['paths'][0]['general']=general
        unit['allRequiredItemIds']=['Shared_Tanks','Shared_WarFactoriesArmsDealers']
        unit['sourceBuildFacts']['paths'][0]['requirements']={'all':[{'item':x} for x in unit['allRequiredItemIds']]}
        return unit

    def test_stable_ids_and_no_collateral_groups(self):
        self.assertEqual([r.id for r in u.UPGRADES if r.catalog_version == 1],list(range(270100300,270100304)))
        self.assertEqual(u.BY_ITEM['Buggy Ammo'].key,'buggy_ammo')
        self.assertEqual(len({*items.ITEM_NAME_TO_ID.values()}),len(items.ITEM_NAME_TO_ID))
        self.assertEqual([n for n in u.selected_items((0,3,6)) if u.BY_ITEM[n].catalog_version == 1],['Autoloader','Countermeasures','Battle Drones','Buggy Ammo'])
        self.assertNotIn('Autoloader',u.selected_items((1,4,8)))

    def test_autoloader_does_not_require_its_purchase_building(self):
        unit=self.unit('Tank_ChinaTankBattleMaster','China','Tank')
        owned={'Shared_Tanks','Shared_WarFactoriesArmsDealers','Autoloader'}
        has=lambda name,player:name in owned
        route=Route('China','Tank')
        self.assertTrue(u.can_field_upgrade(has,1,unit,route,'Tank_Upgrade_ChinaTankAutoLoader'))
        for missing in owned.copy():
            owned.remove(missing)
            self.assertFalse(u.can_field_upgrade(has,1,unit,route,'Tank_Upgrade_ChinaTankAutoLoader'))
            owned.add(missing)
        self.assertNotIn('Shared_BaseDefenses',owned) # Tank Propaganda Center is research-only here.

    def test_buggy_ammo_is_free_but_buggy_technology_still_required(self):
        unit=self.unit('Chem_GLAVehicleRocketBuggy','GLA','Toxin')
        unit['allRequiredItemIds']=['Shared_Artillery','Shared_WarFactoriesArmsDealers','Shared_StrategyBuildings']
        unit['sourceBuildFacts']['paths'][0]['requirements']={'all':[{'item':n} for n in unit['allRequiredItemIds']]}
        owned=set(unit['allRequiredItemIds'])|{'Buggy Ammo'}
        self.assertTrue(u.can_field_upgrade(lambda n,p:n in owned,1,unit,Route('GLA','Toxin'),'Upgrade_GLABuggyAmmo'))
        self.assertNotIn('Shared_AltMoneyBuildings',owned)
        self.assertNotIn('Upgrade_Vehicles',owned)
        owned.remove('Shared_StrategyBuildings')
        self.assertFalse(u.can_field_upgrade(lambda n,p:n in owned,1,unit,Route('GLA','Toxin'),'Upgrade_GLABuggyAmmo'))

    def test_wrong_general_and_wrong_native_effect_stay_blocked(self):
        unit=self.unit('Nuke_ChinaTankBattleMaster','China','Nuke')
        self.assertFalse(u.can_field_upgrade(lambda *a:True,1,unit,Route('China','Nuke'),'Tank_Upgrade_ChinaTankAutoLoader'))
        unit=self.unit('Tank_ChinaTankDragon','China','Tank')
        self.assertFalse(u.can_field_upgrade(lambda *a:True,1,unit,Route('China','Tank'),'Tank_Upgrade_ChinaTankAutoLoader'))

    def test_real_ap_state_and_separate_promotion(self):
        multi=MultiWorld(1)
        class World:
            game=c.GAME_NAME
            player=1
        multi.worlds[1]=World()
        state=CollectionState(multi)
        unit=self.unit('Lazr_AmericaTankCrusader','USA','Laser')
        for name in ('Shared Tanks','Shared War Factories and Arms Dealers','Battle Drones'):state.prog_items[1][name]+=1
        route=Route('USA','Laser')
        self.assertTrue(u.can_use_upgrade(state,1,unit,route,'Upgrade_AmericaBattleDrone'))
        unit['sourceBuildFacts']['paths'][0]['requirements']['all'].append({'science':'SCIENCE_Separate'})
        self.assertFalse(u.can_use_upgrade(state,1,unit,route,'Upgrade_AmericaBattleDrone'))
        promoted=Route('USA','Laser',native_science_has=lambda n:n=='SCIENCE_Separate')
        self.assertTrue(u.can_use_upgrade(state,1,unit,promoted,'Upgrade_AmericaBattleDrone'))

    def test_delivery_is_explicit_and_legacy_fixtures_identifiable(self):
        args=fixtures()
        bundle,_=c.compile_content(*args)
        old=c.build_seed_data(bundle,'s','p','n',starter_generals=(0,3,6))
        new=c.build_seed_data(bundle,'s','p','n',starter_generals=(0,3,6),upgrade_policy=u.POLICY)
        self.assertEqual(old['logicModel'],'generalszh-foundry-v1')
        self.assertEqual(new['logicModel'],u.MODEL)
        both=c.build_seed_data(bundle,'s','p','n',starter_generals=(0,3,6),upgrade_policy=u.POLICY,
            promotion_policy={'schemaVersion':1,'mode':'shuffled'})
        self.assertEqual(both['logicModel'],u.PROMOTIONS_MODEL)
        for policy in ({'schemaVersion':1,'delivery':'purchase'}, {'schemaVersion':True,'delivery':'free'},
                       {'schemaVersion':1,'delivery':'free','extra':1}):
            with self.assertRaises(ValueError):u.validate_policy(policy)

    def test_no_upgraded_combat_evidence_is_invented(self):
        args=fixtures()
        for trial in args[1]['recommendations'][0]['trials']:trial['attackerUpgrades']=['Upgrade_GLABuggyAmmo']
        self.assertEqual(c.evidence_counters(args[1],args[3])[0],[])
        self.assertEqual(items.DEFAULT_ITEM_CLASSIFICATIONS['Buggy Ammo'].name,'useful')

    def test_old_purchase_report_cannot_reintroduce_black_market_requirement(self):
        research=importlib.import_module('_foundry_offline.foundry_research')
        unit=self.unit('Chem_GLAVehicleRocketBuggy','GLA','Toxin')
        entry={'upgrade':'Upgrade_GLABuggyAmmo','type':'PLAYER','paths':[]}
        owned={'Shared_Tanks','Shared_WarFactoriesArmsDealers','Buggy Ammo'}
        self.assertTrue(research.research_available(entry,unit,Route('GLA','Toxin'),lambda n,p:n in owned,1))
        entry['type']='OBJECT'
        self.assertFalse(research.research_available(entry,unit,Route('GLA','Toxin'),lambda n,p:n in owned,1))

    def test_countermeasures_keep_airfield_as_unit_not_research_requirement(self):
        unit=self.unit('AirF_AmericaVehicleComanche','USA','Air Force')
        unit['allRequiredItemIds']=['Shared_ComanchesHelixes','Shared_AirFields']
        unit['sourceBuildFacts']['paths'][0]['requirements']={'all':[{'item':n} for n in unit['allRequiredItemIds']]}
        owned={'Countermeasures','Shared_ComanchesHelixes'}
        has=lambda n,p:n in owned
        self.assertFalse(u.can_field_upgrade(has,1,unit,Route('USA','Air Force'),'Upgrade_AmericaCountermeasures'))
        owned.add('Shared_AirFields')
        self.assertTrue(u.can_field_upgrade(has,1,unit,Route('USA','Air Force'),'Upgrade_AmericaCountermeasures'))
        self.assertNotIn('Upgrade_Aircraft',owned)

    def test_generated_tables_and_separate_pool(self):
        root=Path(__file__).resolve().parents[2]
        for name,text in generated_sources().items():self.assertEqual((root/name).read_text(),text)
        pool=items.item_pool_for_location_count(80,upgrade_items=u.selected_items((0,3,6)))
        for name in ('Autoloader','Countermeasures','Battle Drones','Buggy Ammo'):self.assertEqual(pool.count(name),1)
        self.assertNotIn('Alt. Money Buildings',pool)
        with self.assertRaises(ValueError):items.item_pool_for_location_count(1,upgrade_items=['Buggy Ammo'])

    def test_pool_does_not_add_upgrades_without_applicable_catalog_units(self):
        self.assertFalse(any(u.BY_ITEM[n].catalog_version == 1 for n in u.selected_items((0,3,6),fixtures()[0])))
        source={'unitBuildRules':[self.unit('Tank_ChinaTankBattleMaster','China','Tank')]}
        self.assertEqual([n for n in u.selected_items((0,3,6),source) if u.BY_ITEM[n].catalog_version == 1],['Autoloader'])
        self.assertEqual(u.selected_items((0,4,6),source),[])
        source['unitBuildRules'][0]['sourceBuildFacts']['paths'][0]['general']='Nuke'
        self.assertEqual(u.selected_items((0,3,6),source),[])


if __name__=='__main__':unittest.main()
