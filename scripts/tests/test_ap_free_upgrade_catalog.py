"""Expanded catalog contracts; no game or invented upgraded combat trials."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
import importlib
import unittest
from pathlib import Path
from test_foundry_content import c, fixtures, Route
import test_ap_free_upgrades as original
from archipelago_generate_free_upgrades import generated_sources

u=importlib.import_module('_foundry_offline.free_upgrades')


class FreeUpgradeCatalogTests(unittest.TestCase):
    def test_catalog_ids_effects_and_generated_tables(self):
        self.assertEqual([r.id for r in u.UPGRADES if r.catalog_version <= 2],list(range(270100300,270100326)))
        self.assertEqual(len([r for r in u.UPGRADES if r.catalog_version <= 2]),26)
        for r in u.UPGRADES:
            self.assertTrue(r.generals,r.key)
            self.assertTrue(all(u.COMBAT_TEMPLATES[r.key][g] for g in r.generals),r.key)
        root=Path(__file__).resolve().parents[2]
        for name,text in generated_sources().items(): self.assertEqual((root/name).read_text(),text)

    def test_catalog_versions_are_distinct_and_strict(self):
        bundle,_=c.compile_content(*fixtures())
        for version in (1,2):
            slot=c.build_seed_data(bundle,'s','p','n',starter_generals=(0,3,6),
                upgrade_policy={'schemaVersion':version,'delivery':'free'})
            self.assertEqual(slot['logicModel'],f'generalszh-foundry-free-upgrades-v{version}')
        for version in (True,0,4,2.0,'2'):
            with self.assertRaises(ValueError):u.validate_policy({'schemaVersion':version,'delivery':'free'})

    def test_free_player_effects_keep_unit_needs_but_not_research_buildings(self):
        make=original.FreeUpgradeTests().unit
        cases=[('Tank_ChinaTankBattleMaster','China','Tank','Uranium Shells','Upgrade_ChinaUraniumShells'),
               ('Chem_GLAInfantryAngryMobNexus','GLA','Toxin','Arm the Mob','Upgrade_GLAArmTheMob'),
               ('Demo_GLAInfantryTunnelDefender','GLA','Demolition','AP Rockets','Upgrade_GLAAPRockets'),
               ('AirF_AmericaJetRaptor','USA','Air Force','Laser Missiles','Upgrade_AmericaLaserMissiles')]
        for label,faction,general,item,native in cases:
            unit=make(label,faction,general); owned={'Shared_Tanks','Shared_WarFactoriesArmsDealers',item}
            has=lambda n,p:n in owned
            self.assertTrue(u.can_field_upgrade(has,1,unit,Route(faction,general),native),label)
            owned.remove('Shared_Tanks')
            self.assertFalse(u.can_field_upgrade(has,1,unit,Route(faction,general),native),label)
            owned.add('Shared_Tanks');unit['sourceBuildFacts']['paths'][0]['requirements']['all'].append({'science':'SCIENCE_Separate'})
            self.assertFalse(u.can_field_upgrade(has,1,unit,Route(faction,general),native),label)
            self.assertTrue(u.can_field_upgrade(has,1,unit,Route(faction,general,native_science_has=lambda n:n=='SCIENCE_Separate'),native),label)

    def test_intrinsic_general_effects_do_not_create_extra_items(self):
        self.assertNotIn('Upgrade_GLAToxinShells',u.BY_NATIVE)
        self.assertNotIn('Upgrade_GLACamouflage',u.BY_NATIVE)
        self.assertEqual(u.BY_NATIVE['Upgrade_GLAAnthraxBeta'].generals,('stealth',))
        self.assertEqual(u.BY_NATIVE['Upgrade_Nationalism'].generals,('nuke','tank'))
        self.assertEqual(u.BY_NATIVE['Upgrade_ChinaOverlordGattlingCannon'].catalog_version,3)
        self.assertEqual(u.BY_NATIVE['Upgrade_AmericaScoutDrone'].catalog_version,3)
        self.assertEqual(u.BY_NATIVE['Upgrade_GLARadarVanScan'].required_group,'Upgrade_Radar')

    def test_drone_armor_requires_a_real_drone_path(self):
        unit=original.FreeUpgradeTests().unit('Lazr_AmericaTankCrusader','USA','Laser')
        owned={'Shared_Tanks','Shared_WarFactoriesArmsDealers','Drone Armor'}
        has=lambda n,p:n in owned
        self.assertFalse(u.can_field_upgrade(has,1,unit,Route('USA','Laser'),'Upgrade_AmericaDroneArmor'))
        owned.add('Battle Drones')
        self.assertTrue(u.can_field_upgrade(has,1,unit,Route('USA','Laser'),'Upgrade_AmericaDroneArmor'))

    def test_mines_keep_exact_buildings_and_no_unit_effect(self):
        self.assertIn('land_mines',u.OBJECT_TARGETS)
        self.assertIn('Tank_ChinaCommandCenter',u.OBJECT_TARGETS['land_mines']['tank'])
        self.assertNotIn('Tank_ChinaTankBattleMaster',u.OBJECT_TARGETS['land_mines']['tank'])
        self.assertNotIn('Tank_ChinaAirfield',u.OBJECT_TARGETS['land_mines']['tank']) # No ordinary Tank build route.
        source={'unitBuildRules':[original.FreeUpgradeTests().unit('Tank_ChinaTankBattleMaster','China','Tank')]}
        self.assertIn('Land Mines',u.selected_items((0,3,6),source))
        self.assertNotIn('Land Mines',u.selected_items((0,4,6),source))

    def test_no_expanded_upgrade_is_accepted_as_combat_evidence(self):
        args=fixtures()
        for row in u.UPGRADES:
            for trial in args[1]['recommendations'][0]['trials']:trial['attackerUpgrades']=[row.native_name]
            self.assertEqual(c.evidence_counters(args[1],args[3])[0],[],row.key)


if __name__=='__main__':unittest.main()
