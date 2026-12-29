"""Approved addon/Radar acquisition, not combat qualification or game execution."""
import importlib
from pathlib import Path
import sys
import unittest

_THIS_DIR = str(Path(__file__).resolve().parent)
_SCRIPTS_DIR = str(Path(__file__).resolve().parents[1])
for _p in (_SCRIPTS_DIR, _THIS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from test_foundry_content import c, fixtures, Route
import test_ap_free_upgrades as original
from archipelago_generate_free_upgrades import generated_sources
u=importlib.import_module('_foundry_offline.free_upgrades')
items=importlib.import_module('_foundry_offline.items')
ROOT=Path(__file__).resolve().parents[2]


class AddonChoiceTests(unittest.TestCase):
    def test_thirty_items_plus_existing_radar_cover_thirty_two_effects(self):
        self.assertEqual([r.id for r in u.UPGRADES],list(range(270100300,270100330)))
        self.assertEqual(len(u.BY_NATIVE),32)
        self.assertEqual({r.item_name for r in u.GROUP_EFFECTS},{'Upgrade Radar'})
        self.assertEqual({r.id for r in u.GROUP_EFFECTS},{270100005})
        optional=importlib.import_module('_foundry_offline.optional_promotions')
        expected=65+sum(not r.legacy for r in optional.PROMOTIONS)
        self.assertGreaterEqual(len(items.ITEM_NAME_TO_ID),expected)
        self.assertEqual(len(set(items.ITEM_NAME_TO_ID.values())),len(items.ITEM_NAME_TO_ID))
        for r in u.UPGRADES:
            self.assertEqual(items.ITEM_NAME_TO_ID.get(r.item_name), r.id)
        for n in ('Upgrade_AmericaRadar','Upgrade_GLARadar','Upgrade_GLAToxinShells','Upgrade_GLACamouflage'):
            self.assertNotIn(n,u.BY_NATIVE)
        for name,text in generated_sources().items():self.assertEqual((ROOT/name).read_text(),text)

    def test_new_policy_preserves_all_old_contract_identities(self):
        bundle,_=c.compile_content(*fixtures())
        for v in (1,2,3):
            p={'schemaVersion':v,'delivery':'free'}
            for shuffled in (False,True):
                kwargs={'promotion_policy':{'schemaVersion':1,'mode':'shuffled'}} if shuffled else {}
                slot=c.build_seed_data(bundle,'s','p','n',starter_generals=(0,3,6),upgrade_policy=p,**kwargs)
                self.assertEqual(slot['logicModel'],u.policy_model(p,shuffled))
        for v in (True,4,3.0,'3'):
            with self.assertRaises(ValueError):u.validate_policy({'schemaVersion':v,'delivery':'free'})

    def test_overlord_general_and_technology_are_not_collapsed(self):
        make=original.FreeUpgradeTests().unit
        nuke=make('Nuke_ChinaTankOverlord','China','Nuke')
        tank=make('Tank_ChinaTankEmperor','China','Tank')
        owned={'Shared_Tanks','Shared_WarFactoriesArmsDealers','Overlord Gattling Cannon','Overlord Bunker','Overlord Propaganda Tower'}
        has=lambda n,p:n in owned
        self.assertTrue(u.can_field_upgrade(has,1,nuke,Route('China','Nuke'),'Upgrade_ChinaOverlordBattleBunker'))
        self.assertTrue(u.can_field_upgrade(has,1,tank,Route('China','Tank'),'Upgrade_ChinaOverlordGattlingCannon'))
        for native in ('Upgrade_ChinaOverlordBattleBunker','Upgrade_ChinaOverlordPropagandaTower'):
            self.assertFalse(u.can_field_upgrade(has,1,tank,Route('China','Tank'),native))
        owned.remove('Shared_WarFactoriesArmsDealers')
        self.assertFalse(u.can_field_upgrade(has,1,nuke,Route('China','Nuke'),'Upgrade_ChinaOverlordGattlingCannon'))
        owned.add('Shared_WarFactoriesArmsDealers')
        nuke['sourceBuildFacts']['paths'][0]['requirements']['all'].append({'science':'SCIENCE_Separate'})
        self.assertFalse(u.can_field_upgrade(has,1,nuke,Route('China','Nuke'),'Upgrade_ChinaOverlordGattlingCannon'))

    def test_radar_scan_needs_real_van_not_black_market_or_invented_science(self):
        unit=original.FreeUpgradeTests().unit('Chem_GLAVehicleRadarVan','GLA','Toxin')
        unit['sourceBuildFacts']['paths'][0]['requirements']={'all':[{'item':'Upgrade_Radar'},{'item':'Shared_WarFactoriesArmsDealers'}]}
        unit['allRequiredItemIds']=['Upgrade_Radar','Shared_WarFactoriesArmsDealers']
        owned={'Upgrade_Radar','Upgrade Radar','Shared_WarFactoriesArmsDealers'}
        has=lambda n,p:n in owned
        self.assertTrue(u.can_field_upgrade(has,1,unit,Route('GLA','Toxin'),'Upgrade_GLARadarVanScan'))
        self.assertNotIn('Shared_AltMoneyBuildings',owned)
        owned.remove('Shared_WarFactoriesArmsDealers')
        self.assertFalse(u.can_field_upgrade(has,1,unit,Route('GLA','Toxin'),'Upgrade_GLARadarVanScan'))
        self.assertFalse(u.can_field_upgrade(lambda *a:True,1,unit,Route('China','Tank'),'Upgrade_GLARadarVanScan'))

    def test_scout_drone_armor_and_exact_chassis(self):
        unit=original.FreeUpgradeTests().unit('Lazr_AmericaVehicleHumvee','USA','Laser')
        owned={'Shared_Tanks','Shared_WarFactoriesArmsDealers','Scout Drones','Drone Armor'}
        for native in ('Upgrade_AmericaScoutDrone','Upgrade_AmericaDroneArmor'):
            self.assertTrue(u.can_field_upgrade(lambda n,p:n in owned,1,unit,Route('USA','Laser'),native))
        unit['sourceBuildFacts']['engineLabel']='Lazr_AmericaTankPaladin'
        self.assertFalse(u.can_field_upgrade(lambda *a:True,1,unit,Route('USA','Laser'),'Upgrade_AmericaScoutDrone'))
        self.assertNotIn('Upgrade_AmericaHellfireDrone',u.BY_NATIVE)

    def test_no_extra_building_or_passenger_item_is_granted(self):
        selected=u.selected_items((1,5,8),{'unitBuildRules':[original.FreeUpgradeTests().unit('Nuke_ChinaTankOverlord','China','Nuke')]})
        self.assertTrue({'Overlord Bunker','Overlord Gattling Cannon','Overlord Propaganda Tower'} <= set(selected))
        self.assertFalse({'Shared Rocket Infantry','Shared Rifle Infantry','Alt. Money Buildings'} & set(selected))
        self.assertEqual(u.OBJECT_TARGETS['overlord_gattling']['tank'],('Tank_ChinaTankEmperor',))
        self.assertNotIn('tank',u.OBJECT_TARGETS['overlord_bunker'])

    def test_native_choice_save_and_actual_command_paths_are_connected(self):
        obj=(ROOT/'GeneralsMD/Code/GameEngine/Source/GameLogic/Object/Object.cpp').read_text()
        state=(ROOT/'GeneralsMD/Code/GameEngine/Source/GameLogic/ArchipelagoState.cpp').read_text()
        queue=(ROOT/'GeneralsMD/Code/GameEngine/Source/GameLogic/Object/Update/ProductionUpdate.cpp').read_text()
        self.assertIn('const XferVersion currentVersion = 13;',obj)
        self.assertIn('if (version >= 12)',obj)
        self.assertIn('if (version >= 13)',obj)
        self.assertIn('xfer->xferBool(&m_apBossBuffApplied);',obj)
        self.assertIn('xfer->xferInt(&m_apFreeAddonChoice)',obj)
        self.assertIn('setAPFreeAddonChoice(-1, 0); // Never carry another owner',obj)
        self.assertIn('entry->requiredGroup[0] ? m_unlockedGroupIds.count',state)
        self.assertIn('return TheArchipelagoState->applyFreeUpgradeChoice(getObject(), upgrade)',queue)
        self.assertLess(queue.index('applyFreeUpgradeChoice'),queue.index('money->withdraw'))
        self.assertNotIn('removeUpgrade(',state[state.index('Bool ArchipelagoState::applyFreeUpgradeChoice'):state.index('void ArchipelagoState::reconcilePromotions')])

    def test_new_effects_still_do_not_fabricate_combat_evidence(self):
        args=fixtures()
        for row in (*u.UPGRADES,*u.GROUP_EFFECTS):
            if row.catalog_version!=3:continue
            for trial in args[1]['recommendations'][0]['trials']:trial['attackerUpgrades']=[row.native_name]
            self.assertEqual(c.evidence_counters(args[1],args[3])[0],[],row.key)


if __name__=='__main__':unittest.main()
