#!/usr/bin/env node
/**
 * Generate terrain-audited, tactically placed 11-12 camp candidate pools across all 8 Challenge maps,
 * compute symmetric mutual-exclusion tags (`excludesClusterIds`), extract the 46 softlock-free
 * neutral capturable Tech Buildings directly from `.map` coordinates, and rebuild:
 *   - build/archipelago/v2-8map-candidate-20261205/cluster-editor-8maps.json
 *   - build/archipelago/v2-8map-candidate-20261205/clusters_GC_*.json
 *   - build/archipelago/v2-8map-candidate-20261205/placement-audit-summary.json
 *   - build/archipelago/v2-8map-candidate-20261205/foundry-content-v2-8maps.json
 *   - Data/Archipelago/UI/Maps/map_geometry.json (adds `techBuildings[]` per map)
 *
 * 100% console/CPU-only: no browser, no game launch, no server, no audio.
 */
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { fileURLToPath, pathToFileURL } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, '../..');
const EDITOR_ROOT = path.join(REPO_ROOT, 'tools/cluster-editor');
const OUT_DIR = path.join(REPO_ROOT, 'build/archipelago/v2-8map-candidate-20261205');
const MAP_GEOMETRY_PATH = path.join(REPO_ROOT, 'Data/Archipelago/UI/Maps/map_geometry.json');
const BASE_BUNDLE_PATH = path.join(
  REPO_ROOT,
  'build/archipelago/release-implementation-20261204-a/current-apworld/generalszh/data/foundry-content.json'
);
const COMBAT_PROFILE_PATH = path.join(REPO_ROOT, 'Data/Archipelago/contracts/foundry_combat_profile.json');

const cli = await import(pathToFileURL(path.join(EDITOR_ROOT, 'scripts/cluster-tool.mjs')).href);
const { HeightSampler } = await import(pathToFileURL(path.join(EDITOR_ROOT, 'src/editor/HeightSampler.ts')).href);
const { waterSampleCount } = await import(pathToFileURL(path.join(EDITOR_ROOT, 'src/editor/WaterMath.ts')).href);
const { findBaseZones, intersectsZone } = await import(pathToFileURL(path.join(EDITOR_ROOT, 'src/editor/BaseZones.ts')).href);
const { validatePlacement, isPlacementObject } = await import(pathToFileURL(path.join(EDITOR_ROOT, 'src/editor/PlacementValidation.ts')).href);
const { waterHeightAt } = await import(pathToFileURL(path.join(EDITOR_ROOT, 'src/editor/WaterMath.ts')).href);
const { SPAWN_OUTER_SCALAR, checkOverlap } = await import(pathToFileURL(path.join(EDITOR_ROOT, 'src/editor/types.ts')).href);
const { cliffCell } = await import(pathToFileURL(path.join(REPO_ROOT, 'scripts/placement_audit_geometry.mjs')).href);

function pairBridgeEndpoints(objects) {
  const pairs = new Map();
  for (let i = 0; i < objects.length - 1; i++) {
    if ((objects[i].flags & 0x10) && (objects[i + 1].flags & 0x20) && objects[i].name === objects[i + 1].name) {
      pairs.set(objects[i], objects[i + 1]);
      i++;
    }
  }
  return pairs;
}

// 95 themed candidate camps across all 8 maps (12 on 7 maps = 4E/4M/4H; 11 on superweapon = 3E mainland + 4M/4H island).
// Every camp has 5..8 explicit defenders, every Easy camp is Opening-safe for all 9 generals,
// every Medium camp is answerable at medium by every legal general, and every Hard camp is answerable at hard by every legal general.
const MAP_SPECS = [
  {
    mapId: 'GC_AirGeneral', mapKey: 'air_force', mapSlot: 0, exclusionThreshold: 550.0,
    camps: [
      { id: 'af_ranger_patrol_e1', clusterIndex: 0, name: 'Air Force Ranger Patrol', tier: 'easy', weaknesses: ['anti_rifle_infantry'], groups: [['AirF_AmericaInfantryRanger', [], 8]] },
      { id: 'af_md_screen_e2', clusterIndex: 1, name: 'Missile Defender Screen', tier: 'easy', weaknesses: ['anti_rocket_infantry'], groups: [['AirF_AmericaInfantryMissileDefender', [], 6]] },
      { id: 'af_md_humvee_m1', clusterIndex: 2, name: 'Missile & Humvee Picket', tier: 'medium', weaknesses: ['anti_rocket_infantry', 'anti_light_vehicle'], groups: [['AirF_AmericaInfantryMissileDefender', [], 4], ['AirF_AmericaVehicleHumvee', [], 4]] },
      { id: 'af_comanche_flight_m2', clusterIndex: 3, name: 'Stealth Comanche Flight', tier: 'medium', weaknesses: ['anti_air'], groups: [['AirF_AmericaVehicleComanche', [], 5]] },
      { id: 'af_comanche_avenger_h1', clusterIndex: 4, name: 'Avenger Air Wing', tier: 'hard', weaknesses: ['anti_air', 'anti_tank'], groups: [['AirF_AmericaVehicleComanche', ['Upgrade_AmericaCountermeasures'], 5], ['AirF_AmericaTankAvenger', [], 3]] },
      { id: 'af_tomahawk_escort_h2', clusterIndex: 5, name: 'Tomahawk Escort Battery', tier: 'hard', weaknesses: ['anti_light_vehicle', 'anti_air'], groups: [['AmericaVehicleTomahawk', [], 4], ['AirF_AmericaVehicleComanche', ['Upgrade_AmericaCountermeasures'], 4]] },
      { id: 'af_ranger_outpost_e3', clusterIndex: 6, name: 'Airfield Forward Rangers', tier: 'easy', weaknesses: ['anti_rifle_infantry'], groups: [['AirF_AmericaInfantryRanger', [], 5]] },
      { id: 'af_md_ambush_e4', clusterIndex: 7, name: 'Ridge Missile Ambush', tier: 'easy', weaknesses: ['anti_rocket_infantry'], groups: [['AirF_AmericaInfantryMissileDefender', [], 4], ['AirF_AmericaInfantryRanger', [], 3]] },
      { id: 'af_humvee_raider_m3', clusterIndex: 8, name: 'Recon Humvee Raiders', tier: 'medium', weaknesses: ['anti_light_vehicle'], groups: [['AirF_AmericaVehicleHumvee', [], 6]] },
      { id: 'af_comanche_patrol_m4', clusterIndex: 9, name: 'Gunship Support Patrol', tier: 'medium', weaknesses: ['anti_air', 'anti_rocket_infantry'], groups: [['AirF_AmericaVehicleComanche', [], 4], ['AirF_AmericaInfantryMissileDefender', [], 3]] },
      { id: 'af_raptor_avenger_h3', clusterIndex: 10, name: 'King Raptor & Avenger Wing', tier: 'hard', weaknesses: ['anti_air', 'anti_tank'], groups: [['AirF_AmericaJetRaptor', [], 4], ['AirF_AmericaTankAvenger', [], 3]] },
      { id: 'af_burton_pathfinder_h4', clusterIndex: 11, name: 'Burton Special Operations Team', tier: 'hard', weaknesses: ['anti_elite', 'anti_air'], groups: [['AirF_AmericaInfantryColonelBurton', [], 2], ['AirF_AmericaInfantryPathfinder', [], 3], ['AirF_AmericaTankAvenger', [], 3]] },
    ],
  },
  {
    mapId: 'GC_LaserGeneral', mapKey: 'laser', mapSlot: 1, exclusionThreshold: 750.0,
    camps: [
      { id: 'lz_ranger_post_e1', clusterIndex: 0, name: 'Laser Perimeter Guard', tier: 'easy', weaknesses: ['anti_rifle_infantry'], groups: [['AmericaInfantryRanger', [], 8]] },
      { id: 'lz_md_recon_e2', clusterIndex: 1, name: 'Missile Defender Detachment', tier: 'easy', weaknesses: ['anti_rocket_infantry'], groups: [['AmericaInfantryMissileDefender', [], 6]] },
      { id: 'lz_crusader_column_m1', clusterIndex: 2, name: 'Laser Tank Column', tier: 'medium', weaknesses: ['anti_tank'], groups: [['Lazr_AmericaTankCrusader', [], 6]] },
      { id: 'lz_md_avenger_m2', clusterIndex: 3, name: 'Avenger Missile Screen', tier: 'medium', weaknesses: ['anti_rocket_infantry', 'anti_light_vehicle'], groups: [['AmericaInfantryMissileDefender', [], 6], ['Lazr_AmericaTankAvenger', [], 2]] },
      { id: 'lz_crusader_drone_h1', clusterIndex: 4, name: 'Armored Laser Vanguard', tier: 'hard', weaknesses: ['anti_tank', 'anti_light_vehicle'], groups: [['Lazr_AmericaTankCrusader', [], 6], ['Lazr_AmericaTankAvenger', [], 2]] },
      { id: 'lz_comanche_armor_h2', clusterIndex: 5, name: 'Comanche & Laser Armor', tier: 'hard', weaknesses: ['anti_air', 'anti_tank'], groups: [['AmericaVehicleComanche', ['Upgrade_AmericaCountermeasures'], 4], ['Lazr_AmericaTankCrusader', [], 4]] },
      { id: 'lz_ranger_screen_e3', clusterIndex: 6, name: 'Riverbank Ranger Watch', tier: 'easy', weaknesses: ['anti_rifle_infantry'], groups: [['Lazr_AmericaInfantryRanger', [], 6]] },
      { id: 'lz_md_picket_e4', clusterIndex: 7, name: 'Bridgehead Missile Picket', tier: 'easy', weaknesses: ['anti_rocket_infantry'], groups: [['Lazr_AmericaInfantryMissileDefender', [], 4], ['Lazr_AmericaInfantryRanger', [], 3]] },
      { id: 'lz_humvee_sweep_m3', clusterIndex: 8, name: 'Laser Recon Humvee Sweep', tier: 'medium', weaknesses: ['anti_light_vehicle'], groups: [['Lazr_AmericaVehicleHumvee', [], 6]] },
      { id: 'lz_comanche_laser_m4', clusterIndex: 9, name: 'Gunship & Tank Escort', tier: 'medium', weaknesses: ['anti_air', 'anti_tank'], groups: [['Lazr_AmericaVehicleComanche', [], 4], ['Lazr_AmericaTankCrusader', [], 3]] },
      { id: 'lz_paladin_avenger_h3', clusterIndex: 10, name: 'Paladin & Avenger Battery', tier: 'hard', weaknesses: ['anti_tank', 'anti_air'], groups: [['Lazr_AmericaTankPaladin', [], 4], ['Lazr_AmericaTankAvenger', [], 3]] },
      { id: 'lz_raptor_tomahawk_h4', clusterIndex: 11, name: 'Laser Strike & Siege Group', tier: 'hard', weaknesses: ['anti_air', 'anti_light_vehicle'], groups: [['Lazr_AmericaJetRaptor', [], 4], ['Lazr_AmericaVehicleTomahawk', [], 4]] },
    ],
  },
  {
    mapId: 'GC_SuperWeaponsGeneral', mapKey: 'superweapon', mapSlot: 2, exclusionThreshold: 550.0,
    camps: [
      // All 3 Easy camps sit on mainland (y <= 1340) so Sphere 0 never softlocks.
      { id: 'sw_ranger_guard_e1', clusterIndex: 0, name: 'Perimeter Ranger Watch', tier: 'easy', mainlandOnly: true, weaknesses: ['anti_rifle_infantry'], groups: [['AmericaInfantryRanger', [], 8]] },
      { id: 'sw_md_checkpoint_e2', clusterIndex: 1, name: 'Missile Defender Post', tier: 'easy', mainlandOnly: true, weaknesses: ['anti_rocket_infantry'], groups: [['AmericaInfantryMissileDefender', [], 6]] },
      { id: 'sw_humvee_patrol_m1', clusterIndex: 2, name: 'Security Humvee Sweep', tier: 'medium', weaknesses: ['anti_light_vehicle'], islandOnly: true, groups: [['AmericaVehicleHumvee', [], 6]] },
      { id: 'sw_comanche_screen_m2', clusterIndex: 3, name: 'Gunship Coastal Screen', tier: 'medium', weaknesses: ['anti_air'], islandOnly: true, groups: [['AmericaVehicleComanche', [], 5]] },
      { id: 'sw_tomahawk_battery_h1', clusterIndex: 4, name: 'Pathfinder & Tomahawk Ridge', tier: 'hard', weaknesses: ['anti_light_vehicle', 'anti_rocket_infantry'], islandOnly: true, groups: [['AmericaVehicleTomahawk', [], 4], ['AmericaInfantryPathfinder', [], 4]] },
      { id: 'sw_burton_comanche_h2', clusterIndex: 5, name: 'Burton Special Ops Wing', tier: 'hard', weaknesses: ['anti_elite', 'anti_air'], islandOnly: true, groups: [['AmericaInfantryColonelBurton', [], 1], ['AmericaInfantryPathfinder', [], 3], ['AmericaVehicleComanche', ['Upgrade_AmericaCountermeasures'], 4]] },
      { id: 'sw_ranger_outpost_e3', clusterIndex: 6, name: 'North Coast Ranger Outpost', tier: 'easy', mainlandOnly: true, weaknesses: ['anti_rifle_infantry'], groups: [['SupW_AmericaInfantryRanger', [], 4], ['SupW_AmericaInfantryMissileDefender', [], 3]] },
      { id: 'sw_avenger_screen_m3', clusterIndex: 7, name: 'Island Air Defense Screen', tier: 'medium', weaknesses: ['anti_light_vehicle', 'anti_air'], islandOnly: true, groups: [['SupW_AmericaTankAvenger', [], 3], ['SupW_AmericaInfantryMissileDefender', [], 4]] },
      { id: 'sw_tomahawk_picket_m4', clusterIndex: 8, name: 'Coastal Siege Picket', tier: 'medium', weaknesses: ['anti_light_vehicle'], islandOnly: true, groups: [['SupW_AmericaVehicleTomahawk', [], 3], ['SupW_AmericaVehicleHumvee', [], 3]] },
      { id: 'sw_raptor_avenger_h3', clusterIndex: 9, name: 'Island Strike & Avenger Wing', tier: 'hard', weaknesses: ['anti_air', 'anti_tank'], islandOnly: true, groups: [['SupW_AmericaJetRaptor', [], 4], ['SupW_AmericaTankAvenger', [], 3]] },
    ],
  },
  {
    mapId: 'GC_TankGeneral', mapKey: 'tank', mapSlot: 3, exclusionThreshold: 750.0,
    camps: [
      { id: 'rocket_tank_hold_medium', clusterIndex: 0, name: 'Rocket Tank Screen', tier: 'medium', weaknesses: ['anti_rocket_infantry', 'anti_tank'], fixed: { x: 1380.599839791881, y: 791.4448688937007 }, groups: [['Tank_ChinaInfantryTankHunter', [], 4], ['Tank_ChinaTankBattleMaster', [], 4]] },
      { id: 'tank_emperor_helix_hard', clusterIndex: 1, name: 'Emperor Helix Guard', tier: 'hard', weaknesses: ['anti_elite', 'anti_air'], fixed: { x: 2000, y: 2100 }, groups: [['Tank_ChinaTankEmperor', [], 4], ['Tank_ChinaVehicleHelix', [], 4]] },
      { id: 'tank_red_guard_easy', clusterIndex: 2, name: 'Red Guard Outpost', tier: 'easy', weaknesses: ['anti_rifle_infantry'], fixed: { x: 820, y: 1360 }, groups: [['Tank_ChinaInfantryRedguard', [], 8]] },
      { id: 'tank_th_screen_e2', clusterIndex: 3, name: 'Tank Hunter Flank Post', tier: 'easy', weaknesses: ['anti_rocket_infantry'], groups: [['Tank_ChinaInfantryTankHunter', [], 6]] },
      { id: 'tank_dragon_napalm_m2', clusterIndex: 4, name: 'Gattling & BattleMaster Screen', tier: 'medium', weaknesses: ['anti_tank', 'anti_light_vehicle'], groups: [['Tank_ChinaTankGattling', [], 3], ['Tank_ChinaTankBattleMaster', [], 3]] },
      { id: 'tank_emperor_gattling_h2', clusterIndex: 5, name: 'Emperor Heavy Spearhead', tier: 'hard', weaknesses: ['anti_elite', 'anti_tank'], groups: [['Tank_ChinaTankEmperor', [], 4], ['Tank_ChinaTankBattleMaster', [], 4]] },
      { id: 'tank_redguard_patrol_e3', clusterIndex: 6, name: 'Western Red Guard Patrol', tier: 'easy', weaknesses: ['anti_rifle_infantry'], groups: [['Tank_ChinaInfantryRedguard', [], 6]] },
      { id: 'tank_th_ambush_e4', clusterIndex: 7, name: 'Canyon Tank Hunter Ambush', tier: 'easy', weaknesses: ['anti_rocket_infantry'], groups: [['Tank_ChinaInfantryTankHunter', [], 5], ['Tank_ChinaInfantryRedguard', [], 2]] },
      { id: 'tank_battlemaster_column_m3', clusterIndex: 8, name: 'BattleMaster Reserve Column', tier: 'medium', weaknesses: ['anti_tank'], groups: [['Tank_ChinaTankBattleMaster', [], 6]] },
      { id: 'tank_gattling_armor_m4', clusterIndex: 9, name: 'Gattling Escort Division', tier: 'medium', weaknesses: ['anti_light_vehicle', 'anti_tank'], groups: [['Tank_ChinaTankGattling', [], 4], ['Tank_ChinaTankBattleMaster', [], 3]] },
      { id: 'tank_autoloader_helix_h3', clusterIndex: 10, name: 'Autoloader & Helix Reserve', tier: 'hard', weaknesses: ['anti_tank', 'anti_air'], groups: [['Tank_ChinaTankBattleMaster', ['Tank_Upgrade_ChinaTankAutoLoader'], 5], ['Tank_ChinaVehicleHelix', [], 3]] },
      { id: 'tank_emperor_dragon_h4', clusterIndex: 11, name: 'Emperor & Black Napalm Guard', tier: 'hard', weaknesses: ['anti_elite', 'anti_tank'], groups: [['Tank_ChinaTankEmperor', [], 4], ['Tank_ChinaTankDragon', ['Upgrade_ChinaBlackNapalm'], 4]] },
    ],
  },
  {
    mapId: 'GC_NukeGeneral', mapKey: 'nuke', mapSlot: 4, exclusionThreshold: 750.0,
    camps: [
      { id: 'nk_redguard_post_e1', clusterIndex: 0, name: 'Red Guard Forward Post', tier: 'easy', weaknesses: ['anti_rifle_infantry'], groups: [['ChinaInfantryRedguard', [], 8]] },
      { id: 'nk_th_patrol_e2', clusterIndex: 1, name: 'Tank Hunter Recon Post', tier: 'easy', weaknesses: ['anti_rocket_infantry'], groups: [['ChinaInfantryTankHunter', [], 6]] },
      { id: 'nk_battlemaster_m1', clusterIndex: 2, name: 'Isotope BattleMaster Squadron', tier: 'medium', weaknesses: ['anti_tank'], groups: [['Nuke_ChinaTankBattleMaster', [], 6]] },
      { id: 'nk_th_dragon_m2', clusterIndex: 3, name: 'Tank Hunter & Gattling Hold', tier: 'medium', weaknesses: ['anti_rocket_infantry', 'anti_light_vehicle'], groups: [['ChinaInfantryTankHunter', [], 4], ['Nuke_ChinaTankGattling', [], 4]] },
      { id: 'nk_overlord_helix_h1', clusterIndex: 4, name: 'Nuclear Overlord & Helix Wing', tier: 'hard', weaknesses: ['anti_elite', 'anti_air'], groups: [['Nuke_ChinaTankOverlord', ['Upgrade_ChinaOverlordPropagandaTower'], 4], ['ChinaVehicleHelix', [], 3]] },
      { id: 'nk_nukecannon_guard_h2', clusterIndex: 5, name: 'Nuke Cannon Battery Guard', tier: 'hard', weaknesses: ['anti_elite', 'anti_tank'], groups: [['ChinaVehicleNukeLauncher', [], 3], ['Nuke_ChinaTankOverlord', ['Upgrade_ChinaOverlordPropagandaTower'], 3]] },
      { id: 'nk_redguard_flank_e3', clusterIndex: 6, name: 'Perimeter Red Guard Flank', tier: 'easy', weaknesses: ['anti_rifle_infantry'], groups: [['Nuke_ChinaInfantryRedguard', [], 6]] },
      { id: 'nk_th_outpost_e4', clusterIndex: 7, name: 'Nuclear Tank Hunter Outpost', tier: 'easy', weaknesses: ['anti_rocket_infantry'], groups: [['Nuke_ChinaInfantryTankHunter', [], 5], ['Nuke_ChinaInfantryRedguard', [], 2]] },
      { id: 'nk_gattling_bm_m3', clusterIndex: 8, name: 'Gattling & BattleMaster Screen', tier: 'medium', weaknesses: ['anti_light_vehicle', 'anti_tank'], groups: [['Nuke_ChinaTankGattling', [], 4], ['Nuke_ChinaTankBattleMaster', [], 3]] },
      { id: 'nk_mig_screen_m4', clusterIndex: 9, name: 'Tactical MiG Interceptor Wing', tier: 'medium', weaknesses: ['anti_air', 'anti_tank'], groups: [['Nuke_ChinaJetMIG', [], 4], ['Nuke_ChinaTankBattleMaster', [], 3]] },
      { id: 'nk_overlord_dragon_h3', clusterIndex: 10, name: 'Nuclear Overlord & Napalm Guard', tier: 'hard', weaknesses: ['anti_elite', 'anti_tank'], groups: [['Nuke_ChinaTankOverlord', ['Upgrade_ChinaOverlordPropagandaTower'], 4], ['Nuke_ChinaTankDragon', ['Upgrade_ChinaBlackNapalm'], 4]] },
      { id: 'nk_nuke_helix_h4', clusterIndex: 11, name: 'Nuke Artillery & Helix Reserve', tier: 'hard', weaknesses: ['anti_elite', 'anti_air'], groups: [['Nuke_ChinaVehicleNukeLauncher', [], 3], ['Nuke_ChinaVehicleHelix', [], 4]] },
    ],
  },
  {
    mapId: 'GC_Stealth', mapKey: 'stealth', mapSlot: 5, exclusionThreshold: 550.0,
    camps: [
      { id: 'st_rebel_ambush_e1', clusterIndex: 0, name: 'Rebel Lookout Cell', tier: 'easy', weaknesses: ['anti_rifle_infantry'], groups: [['GLAInfantryRebel', [], 8]] },
      { id: 'st_rpg_raid_e2', clusterIndex: 1, name: 'RPG Trooper Cell', tier: 'easy', weaknesses: ['anti_rocket_infantry'], groups: [['GLAInfantryTunnelDefender', [], 6]] },
      { id: 'st_quad_rpg_m1', clusterIndex: 2, name: 'Marauder & RPG Ambush', tier: 'medium', weaknesses: ['anti_tank', 'anti_rocket_infantry'], groups: [['Slth_GLATankMarauder', [], 4], ['GLAInfantryTunnelDefender', [], 4]] },
      { id: 'st_combat_bike_m2', clusterIndex: 3, name: 'Outrider Bike Squadron', tier: 'medium', weaknesses: ['anti_light_vehicle'], groups: [['GLAVehicleCombatBike', [], 6]] },
      { id: 'st_buggy_quad_h1', clusterIndex: 4, name: 'Rocket Buggy Strike Cell', tier: 'hard', weaknesses: ['anti_light_vehicle', 'anti_rocket_infantry'], groups: [['GLAVehicleRocketBuggy', [], 4], ['GLAVehicleQuadCannon', [], 4]] },
      { id: 'st_mob_ak47_h2', clusterIndex: 5, name: 'Armed Insurgent Uprising', tier: 'hard', weaknesses: ['anti_rifle_infantry', 'anti_light_vehicle'], groups: [['Slth_GLAInfantryAngryMobNexus', ['Upgrade_GLAArmTheMob'], 4], ['GLAVehicleQuadCannon', [], 4]] },
      { id: 'st_rebel_cell_e3', clusterIndex: 6, name: 'Hidden Rebel Cell', tier: 'easy', weaknesses: ['anti_rifle_infantry'], groups: [['Slth_GLAInfantryRebel', [], 6]] },
      { id: 'st_rpg_cell_e4', clusterIndex: 7, name: 'Tunnel Defender Outpost', tier: 'easy', weaknesses: ['anti_rocket_infantry'], groups: [['Slth_GLAInfantryTunnelDefender', [], 4], ['Slth_GLAInfantryRebel', [], 3]] },
      { id: 'st_scorpion_ambush_m3', clusterIndex: 8, name: 'Camouflaged Scorpion Pack', tier: 'medium', weaknesses: ['anti_tank'], groups: [['Slth_GLATankScorpion', [], 6]] },
      { id: 'st_technical_bike_m4', clusterIndex: 9, name: 'Technical & Bike Raiders', tier: 'medium', weaknesses: ['anti_light_vehicle'], groups: [['Slth_GLAVehicleTechnical', [], 4], ['Slth_GLAVehicleCombatBike', [], 4]] },
      { id: 'st_marauder_quad_h3', clusterIndex: 10, name: 'Marauder & Quad Bastion', tier: 'hard', weaknesses: ['anti_tank', 'anti_light_vehicle'], groups: [['Slth_GLATankMarauder', [], 4], ['Slth_GLAVehicleQuadCannon', [], 4]] },
      { id: 'st_bus_scud_h4', clusterIndex: 11, name: 'Battle Bus & SCUD Battery', tier: 'hard', weaknesses: ['anti_elite', 'anti_light_vehicle'], groups: [['Slth_GLAVehicleBattleBus', [], 4], ['Slth_GLAVehicleScudLauncher', [], 3]] },
    ],
  },
  {
    mapId: 'GC_ChemGeneral', mapKey: 'toxin', mapSlot: 6, exclusionThreshold: 550.0,
    camps: [
      { id: 'tx_rpg_picket_e2', clusterIndex: 0, name: 'Toxin RPG Picket', tier: 'easy', weaknesses: ['anti_rocket_infantry'], groups: [['Chem_GLAInfantryTunnelDefender', [], 6]] },
      { id: 'tx_rebel_patrol_e1', clusterIndex: 1, name: 'Toxin Tunnel Crossing', tier: 'easy', weaknesses: ['anti_rocket_infantry'], groups: [['Chem_GLAInfantryTunnelDefender', [], 7]] },
      { id: 'tx_scorpion_rocket_m1', clusterIndex: 2, name: 'Scorpion Rocket Pack', tier: 'medium', weaknesses: ['anti_tank', 'anti_light_vehicle'], groups: [['Chem_GLATankScorpion', ['Upgrade_GLAScorpionRocket'], 6]] },
      { id: 'tx_quad_rpg_m2', clusterIndex: 3, name: 'Riverbank Toxin & RPG Guard', tier: 'medium', weaknesses: ['anti_light_vehicle', 'anti_rocket_infantry'], groups: [['Chem_GLAVehicleToxinTruck', [], 4], ['Chem_GLAInfantryTunnelDefender', [], 4]] },
      { id: 'tx_marauder_anthrax_h1', clusterIndex: 4, name: 'Anthrax Marauder Column', tier: 'hard', weaknesses: ['anti_tank', 'anti_elite'], groups: [['GLATankMarauder', ['Upgrade_GLAToxinShells', 'Upgrade_GLAAnthraxBeta'], 5], ['GLAVehicleQuadCannon', [], 3]] },
      { id: 'tx_scud_battery_h2', clusterIndex: 5, name: 'SCUD Launcher Battery', tier: 'hard', weaknesses: ['anti_light_vehicle', 'anti_tank'], groups: [['Chem_GLAVehicleScudLauncher', [], 4], ['GLATankMarauder', ['Upgrade_GLAToxinShells', 'Upgrade_GLAAnthraxBeta'], 3]] },
      { id: 'tx_rpg_outpost_e3', clusterIndex: 6, name: 'Forward Anthrax RPG Cell', tier: 'easy', weaknesses: ['anti_rocket_infantry'], groups: [['Chem_GLAInfantryTunnelDefender', [], 5]] },
      { id: 'tx_rpg_reserve_e4', clusterIndex: 7, name: 'Canyon RPG Reserve', tier: 'easy', weaknesses: ['anti_rocket_infantry'], groups: [['Chem_GLAInfantryTunnelDefender', [], 8]] },
      { id: 'tx_toxintruck_bike_m3', clusterIndex: 8, name: 'Toxin Tractor & Bike Column', tier: 'medium', weaknesses: ['anti_light_vehicle'], groups: [['Chem_GLAVehicleToxinTruck', [], 4], ['Chem_GLAVehicleCombatBike', [], 4]] },
      { id: 'tx_rebel_scorpion_m4', clusterIndex: 9, name: 'Toxin Rebel & Scorpion Pack', tier: 'medium', weaknesses: ['anti_rifle_infantry', 'anti_tank'], groups: [['Chem_GLAInfantryRebel', [], 4], ['Chem_GLATankScorpion', [], 4]] },
      { id: 'tx_bus_marauder_h3', clusterIndex: 10, name: 'Battle Bus & Anthrax Marauders', tier: 'hard', weaknesses: ['anti_elite', 'anti_tank'], groups: [['Chem_GLAVehicleBattleBus', [], 4], ['Chem_GLATankMarauder', ['Upgrade_GLAToxinShells', 'Upgrade_GLAAnthraxBeta'], 4]] },
      { id: 'tx_mob_scud_h4', clusterIndex: 11, name: 'Armed Mob & SCUD Reserve', tier: 'hard', weaknesses: ['anti_rifle_infantry', 'anti_light_vehicle'], groups: [['Chem_GLAInfantryAngryMobNexus', ['Upgrade_GLAArmTheMob'], 4], ['Chem_GLAVehicleScudLauncher', [], 3]] },
    ],
  },
  {
    mapId: 'GC_ChinaBoss', mapKey: 'boss', mapSlot: 7, exclusionThreshold: 550.0,
    camps: [
      { id: 'bs_redguard_screen_e1', clusterIndex: 0, name: 'Outer Garrison Patrol', tier: 'easy', weaknesses: ['anti_rifle_infantry'], groups: [['ChinaInfantryRedguard', [], 8]] },
      { id: 'bs_th_patrol_e2', clusterIndex: 1, name: 'Coalition Tank Hunter Post', tier: 'easy', weaknesses: ['anti_rocket_infantry'], groups: [['ChinaInfantryTankHunter', [], 6]] },
      { id: 'bs_paladin_column_m1', clusterIndex: 2, name: 'Coalition Armor Vanguard', tier: 'medium', weaknesses: ['anti_tank'], groups: [['ChinaTankBattleMaster', [], 5]] },
      { id: 'bs_inferno_gattling_m2', clusterIndex: 3, name: 'Inferno Fire Support Group', tier: 'medium', weaknesses: ['anti_light_vehicle', 'anti_tank'], groups: [['ChinaVehicleInfernoCannon', ['Upgrade_ChinaBlackNapalm'], 4], ['ChinaTankGattling', [], 4]] },
      { id: 'bs_paladin_helix_h1', clusterIndex: 4, name: 'Helix & Paladin Bastion', tier: 'hard', weaknesses: ['anti_elite', 'anti_air'], groups: [['AmericaTankPaladin', ['Upgrade_AmericaBattleDrone'], 4], ['ChinaVehicleHelix', [], 4]] },
      { id: 'bs_overlord_nuke_h2', clusterIndex: 5, name: 'Citadel Overlord & Nuke Guard', tier: 'hard', weaknesses: ['anti_elite', 'anti_tank'], groups: [['ChinaTankOverlord', ['Upgrade_ChinaOverlordPropagandaTower'], 4], ['ChinaVehicleNukeLauncher', [], 3]] },
      { id: 'bs_redguard_vanguard_e3', clusterIndex: 6, name: 'Northern Approach Garrison', tier: 'easy', weaknesses: ['anti_rifle_infantry'], groups: [['ChinaInfantryRedguard', [], 6]] },
      { id: 'bs_md_coalition_e4', clusterIndex: 7, name: 'Coalition Missile Picket', tier: 'easy', weaknesses: ['anti_rocket_infantry'], groups: [['AmericaInfantryMissileDefender', [], 5], ['ChinaInfantryRedguard', [], 2]] },
      { id: 'bs_avenger_gattling_m3', clusterIndex: 8, name: 'Coalition Air-Defense Screen', tier: 'medium', weaknesses: ['anti_light_vehicle', 'anti_air'], groups: [['AmericaTankAvenger', [], 3], ['ChinaTankGattling', [], 4]] },
      { id: 'bs_mig_battlemaster_m4', clusterIndex: 9, name: 'MiG & BattleMaster Reserve', tier: 'medium', weaknesses: ['anti_air', 'anti_tank'], groups: [['ChinaJetMIG', [], 4], ['ChinaTankBattleMaster', [], 3]] },
      { id: 'bs_overlord_avenger_h3', clusterIndex: 10, name: 'Citadel Overlord & Avenger Guard', tier: 'hard', weaknesses: ['anti_elite', 'anti_air'], groups: [['ChinaTankOverlord', ['Upgrade_ChinaOverlordPropagandaTower'], 4], ['AmericaTankAvenger', [], 3]] },
      { id: 'bs_emperor_tomahawk_h4', clusterIndex: 11, name: 'Emperor & Tomahawk Strike Force', tier: 'hard', weaknesses: ['anti_elite', 'anti_light_vehicle'], groups: [['Tank_ChinaTankEmperor', [], 4], ['AmericaVehicleTomahawk', [], 3]] },
    ],
  },
];

// Curated readable labels for the 46 verified Tech Buildings (excluding Boss easy rigs & Laser delete 4).
const TECH_BUILDING_LABELS = {
  air_force: [
    'West Base Oil Derrick',
    'South Flank Oil Derrick',
    'East Ridge Oil Derrick 1',
    'East Ridge Oil Derrick 2',
    'Southwest Basin Oil Derrick 1',
    'Southwest Basin Oil Derrick 2',
    'Southwest Basin Oil Derrick 3',
  ],
  laser: [
    'Southern Reinforcement Pad',
    'North Approach Repair Bay',
    'Southeast Oil Derrick 1',
    'Southeast Oil Derrick 2',
    'Southeast Oil Derrick 3',
    'Southwest Field Hospital',
  ],
  superweapon: [
    'South Island Oil Derrick',
    'East Peninsula Oil Derrick',
    'West Coast Oil Derrick 1',
    'West Coast Oil Derrick 2',
  ],
  tank: [
    'South Canyon Repair Bay',
    'Northeast Plateau Oil Derrick 1',
    'Southwest Corner Reinforcement Pad',
    'Northeast Plateau Oil Derrick 2',
  ],
  nuke: [
    'West Midfield Oil Derrick',
    'North Expansion Oil Derrick',
    'Near-Base Oil Derrick',
    'Northeast Corner Oil Derrick',
  ],
  stealth: [
    'East Flank Oil Derrick',
    'Southeast Reinforcement Pad',
    'Southeast Contested Oil Derrick',
    'North Road Oil Derrick 2',
    'North Road Oil Derrick 1',
  ],
  toxin: [
    'East Enemy-Side Oil Derrick',
    'Northeast Outpost Oil Derrick',
    'West Riverbank Oil Derrick',
    'North Expansion Oil Derrick',
    'Southwest Base Oil Derrick 1',
    'Southwest Base Oil Derrick 2',
    'Southeast Base Oil Derrick',
  ],
  boss: [
    'West City Oil Derrick',
    'South River Oil Derrick 2',
    'North Valley Repair Bay',
    'East Ridge Oil Derrick',
    'Southeast Island Reinforcement Pad',
    'Near-Base Oil Derrick',
    'Midfield Riverside Oil Derrick',
    'South River Oil Derrick 1',
    'East Hidden Oil Derrick',
  ],
};

const SPREAD = 225;
const DEFEND = 375;
const CHASE = 500;
const SPAWN_RADIUS = SPREAD * SPAWN_OUTER_SCALAR; // 157.5

function computeReachableGrid(mapData, sampler, width, height, pStart) {
  const step = 20;
  const gw = Math.floor(width / step) + 1;
  const gh = Math.floor(height / step) + 1;
  const hm = mapData.heightMap;
  const bits = mapData.blendTile.passability;
  const passable = new Uint8Array(gw * gh);

  for (let gy = 0; gy < gh; gy++) {
    for (let gx = 0; gx < gw; gx++) {
      const x = gx * step, y = gy * step;
      if (x < 10 || y < 10 || x > width - 10 || y > height - 10) continue;
      if (cliffCell(x, y, hm, bits) === true) continue;
      const wet = waterSampleCount(x, y, 4, (px, py) => sampler.getHeight(px, py), mapData.polygonTriggers);
      if (wet > 0) continue;
      passable[gy * gw + gx] = 1;
    }
  }

  const bridgePairs = pairBridgeEndpoints(mapData.objects);
  for (const [s, e] of bridgePairs) {
    const dist = Math.hypot(e.x - s.x, e.y - s.y);
    const steps = Math.max(4, Math.ceil(dist / 15));
    for (let i = -2; i <= steps + 2; i++) {
      const t = i / steps;
      const bx = s.x + (e.x - s.x) * t;
      const by = s.y + (e.y - s.y) * t;
      const gx = Math.round(bx / step), gy = Math.round(by / step);
      for (let dy = -1; dy <= 1; dy++) {
        for (let dx = -1; dx <= 1; dx++) {
          const nx = gx + dx, ny = gy + dy;
          if (nx >= 0 && nx < gw && ny >= 0 && ny < gh) passable[ny * gw + nx] = 1;
        }
      }
    }
  }

  for (const o of mapData.objects) {
    if (/landmarkbridge|floodbridge|trainbridge/i.test(o.name)) {
      const ca = Math.cos(o.angle), sa = Math.sin(o.angle);
      for (let d = -180; d <= 180; d += 20) {
        const gx = Math.round((o.x + ca * d) / step), gy = Math.round((o.y + sa * d) / step);
        for (let dy = -1; dy <= 1; dy++) {
          for (let dx = -1; dx <= 1; dx++) {
            const nx = gx + dx, ny = gy + dy;
            if (nx >= 0 && nx < gw && ny >= 0 && ny < gh) passable[ny * gw + nx] = 1;
          }
        }
      }
    }
  }

  const reachable = new Uint8Array(gw * gh);
  const sx = Math.max(0, Math.min(gw - 1, Math.round(pStart.x / step)));
  const sy = Math.max(0, Math.min(gh - 1, Math.round(pStart.y / step)));
  const queue = [];
  for (let dy = -4; dy <= 4; dy++) {
    for (let dx = -4; dx <= 4; dx++) {
      const nx = sx + dx, ny = sy + dy;
      if (nx >= 0 && nx < gw && ny >= 0 && ny < gh && passable[ny * gw + nx]) {
        reachable[ny * gw + nx] = 1;
        queue.push(ny * gw + nx);
      }
    }
  }
  let head = 0;
  while (head < queue.length) {
    const cur = queue[head++];
    const cx = cur % gw, cy = (cur / gw) | 0;
    for (let dy = -1; dy <= 1; dy++) {
      for (let dx = -1; dx <= 1; dx++) {
        if (!dx && !dy) continue;
        const nx = cx + dx, ny = cy + dy;
        if (nx >= 0 && nx < gw && ny >= 0 && ny < gh) {
          const ni = ny * gw + nx;
          if (passable[ni] && !reachable[ni]) {
            reachable[ni] = 1;
            queue.push(ni);
          }
        }
      }
    }
  }
  return { reachable, gw, gh, step };
}

function findNonConflictingSubset(camps, conflictMap, quota) {
  const byTier = {
    easy: camps.filter(c => c.tier === 'easy'),
    medium: camps.filter(c => c.tier === 'medium'),
    hard: camps.filter(c => c.tier === 'hard'),
  };
  const order = [
    ...Array(quota.hard).fill('hard'),
    ...Array(quota.medium).fill('medium'),
    ...Array(quota.easy).fill('easy'),
  ];
  const chosen = [];
  const usedIds = new Set();

  function bt(pos, startByTier) {
    if (pos === order.length) return true;
    const tier = order[pos];
    const list = byTier[tier];
    const startIdx = startByTier[tier];
    for (let i = startIdx; i < list.length; i++) {
      const cand = list[i];
      const excl = conflictMap.get(cand.cluster_id);
      if (excl && [...excl].some(id => usedIds.has(id))) continue;
      chosen.push(cand);
      usedIds.add(cand.cluster_id);
      const nextStarts = { ...startByTier, [tier]: i + 1 };
      if (bt(pos + 1, nextStarts)) return true;
      usedIds.delete(cand.cluster_id);
      chosen.pop();
    }
    return false;
  }

  return bt(0, { easy: 0, medium: 0, hard: 0 }) ? chosen : null;
}

function extractTechBuildings(spec, data, pStart, eRef, reach) {
  const rawTech = data.objects.filter(o => {
    if (!/^(TechOilDerrick|TechHospital|TechRepairbay|TechReinforcementPad)$/i.test(o.name)) return false;
    const oname = o.properties.get('objectName')?.value || '';
    // Exclude script-deleted buildings across Easy/Normal/Hard so 0 softlocks occur:
    if (spec.mapKey === 'laser' && oname === 'delete 4') return false;
    if (spec.mapKey === 'boss' && (oname === 'TECH - easy rig 1' || oname === 'TECH - easy rig 2')) return false;
    return true;
  });

  const labels = TECH_BUILDING_LABELS[spec.mapKey];
  if (rawTech.length !== labels.length) {
    throw new Error(`Tech building count mismatch on ${spec.mapKey}: found ${rawTech.length}, expected ${labels.length}`);
  }

  return rawTech.map((t, idx) => {
    const bIdx = idx + 1;
    const buildingKey = `b${String(bIdx).padStart(3, '0')}`;
    const runtimeKey = `capture.${spec.mapKey}.${buildingKey}`;
    const apLocationId = 270090000 + spec.mapSlot * 500 + bIdx;
    const x = Math.round(t.x);
    const y = Math.round(t.y);
    const islandRestricted = spec.mapKey === 'superweapon' && y > 1340;
    const owner = t.properties.get('originalOwner')?.value || '';

    const dp = Math.hypot(x - pStart.x, y - pStart.y);
    const de = eRef.length ? Math.min(...eRef.map(e => Math.hypot(x - e.x, y - e.y))) : 9999;
    const prog = dp / Math.max(1, dp + de);

    const gx = Math.round(x / reach.step), gy = Math.round(y / reach.step);
    const isReachable = gx >= 0 && gx < reach.gw && gy >= 0 && gy < reach.gh && reach.reachable[gy * reach.gw + gx] === 1;

    let safetyTier = 'hold';
    if (islandRestricted || owner === 'teamSkirmishGLA' || prog >= 0.70 || (spec.mapKey === 'laser' && y > 2400)) {
      safetyTier = 'win';
    } else if (spec.mapKey === 'stealth' && idx > 0) {
      safetyTier = 'hold'; // Script-contested Oil - 1/2/3 & SE pad
    } else if (spec.mapKey === 'tank') {
      safetyTier = 'hold'; // Far-flung corners on large Tank map
    } else if (isReachable && dp <= 1000 && prog <= 0.36) {
      safetyTier = 'opening';
    } else if (spec.mapKey === 'nuke' && dp <= 900) {
      safetyTier = 'opening';
    }

    return {
      buildingKey,
      runtimeKey,
      apLocationId,
      label: labels[idx],
      template: t.name,
      x,
      y,
      safetyTier,
      islandRestricted,
    };
  });
}

fs.mkdirSync(OUT_DIR, { recursive: true });
const editorCollection = { version: 1, maps: {} };
const placementSummary = [];
const techByMap = {};
const campBundleMeta = {};

for (const spec of MAP_SPECS) {
  const mapFile = path.join(EDITOR_ROOT, 'public/maps', `${spec.mapId}.map`);
  const map = await cli.readMap(mapFile);
  const data = map.data;
  const sampler = new HeightSampler(data.heightMap);
  const hm = data.heightMap;
  const bits = data.blendTile.passability;
  const width = (hm.width - hm.borderSize * 2 - 1) * 10;
  const height = (hm.height - hm.borderSize * 2 - 1) * 10;

  const { playerStarts, enemyCCs, zones } = findBaseZones(data.objects, data.buildList);
  const pStart = playerStarts[0] ?? { x: 500, y: 500 };
  const enemyBuilds = data.buildList.filter(b => b.owner !== 0);
  const eRef = [...enemyCCs, ...enemyBuilds];
  const eCenter = eRef.length
    ? {
        x: eRef.reduce((s, c) => s + c.x, 0) / eRef.length,
        y: eRef.reduce((s, c) => s + c.y, 0) / eRef.length,
      }
    : { x: width - pStart.x, y: height - pStart.y };

  const reach = computeReachableGrid(data, sampler, width, height, pStart);
  techByMap[spec.mapKey] = extractTechBuildings(spec, data, pStart, eRef, reach);

  const landmarks = data.objects.filter(o =>
    /supply|derrick|refinery|hospital|repair|artillery|waypoint/i.test(o.name) &&
    Math.hypot(o.x - pStart.x, o.y - pStart.y) > 750
  );
  const placementObjs = data.objects.filter(isPlacementObject);
  const solidObjs = placementObjs.filter(o =>
    !/^(Tree|Shrub|Bush|Grass|Decal|Word|Circle|Ambient|Prop|Scorch|GreekRuin|.*Crate)/i.test(o.name) &&
    !/(Vehicle|Infantry|Jet|Comanche|SpyDrone|Pilot|Dozer|Worker)/i.test(o.name)
  );

  function countLocalSpawnSlots(cx, cy, h0) {
    let good = 0;
    let s28 = 0;
    let wide = 0;
    let quadMask = 0;
    let q28Mask = 0;
    let wideQuadMask = 0;
    for (let dy = -150; dy <= 150; dy += 30) {
      for (let dx = -150; dx <= 150; dx += 30) {
        if (dx * dx + dy * dy > 157 * 157) continue;
        const px = cx + dx, py = cy + dy;
        const pz = sampler.getHeight(px, py);
        if (Math.abs(pz - h0) > 18.0) continue;
        if (cliffCell(px, py, hm, bits) === true) continue;
        const pw = waterHeightAt(px, py, data.polygonTriggers);
        if (pw !== null && pz <= pw) continue;
        if (solidObjs.some(o => Math.hypot(o.x - px, o.y - py) < 40)) continue;
        let ok24 = true;
        let ok28 = true;
        let ok38 = !solidObjs.some(o => Math.hypot(o.x - px, o.y - py) < 45);
        for (let i = 0; i < 8; i++) {
          const a = (i * Math.PI) / 4;
          const sx24 = px + Math.cos(a) * 24, sy24 = py + Math.sin(a) * 24;
          const sz24 = sampler.getHeight(sx24, sy24);
          const sw24 = waterHeightAt(sx24, sy24, data.polygonTriggers);
          if (cliffCell(sx24, sy24, hm, bits) === true || (sw24 !== null && sz24 <= sw24) || Math.abs(sz24 - pz) > 6.0) {
            ok24 = false; ok28 = false; ok38 = false; break;
          }
          const sx28 = px + Math.cos(a) * 28, sy28 = py + Math.sin(a) * 28;
          const sz28 = sampler.getHeight(sx28, sy28);
          const sw28 = waterHeightAt(sx28, sy28, data.polygonTriggers);
          if (cliffCell(sx28, sy28, hm, bits) === true || (sw28 !== null && sz28 <= sw28) || Math.abs(sz28 - pz) > 6.0) {
            ok28 = false; ok38 = false;
          }
          if (ok38) {
            const sx38 = px + Math.cos(a) * 38, sy38 = py + Math.sin(a) * 38;
            const sz38 = sampler.getHeight(sx38, sy38);
            const sw38 = waterHeightAt(sx38, sy38, data.polygonTriggers);
            if (cliffCell(sx38, sy38, hm, bits) === true || (sw38 !== null && sz38 <= sw38) || Math.abs(sz38 - pz) > 6.0) {
              ok38 = false;
            }
          }
        }
        const qBit = 1 << ((dx >= 0 ? 1 : 0) | (dy >= 0 ? 2 : 0));
        if (ok24) { good++; quadMask |= qBit; }
        if (ok28) { s28++; q28Mask |= qBit; }
        if (ok38) { wide++; wideQuadMask |= qBit; }
      }
    }
    const pop4 = m => ((m & 1) ? 1 : 0) + ((m & 2) ? 1 : 0) + ((m & 4) ? 1 : 0) + ((m & 8) ? 1 : 0);
    return { good, quadCount: pop4(quadMask), s28, q28Count: pop4(q28Mask), wide, wideQuadCount: pop4(wideQuadMask) };
  }

  const cleanBuildCandidates = [];
  const candidates = [];
  const strictFallbackCandidates = [];
  const margin = Math.ceil(SPAWN_RADIUS + 20);

  for (let y = margin; y <= height - margin; y += 20) {
    for (let x = margin; x <= width - margin; x += 20) {
      if (spec.mapId === 'GC_ChinaBoss' && x > 1900) continue;
      if (zones.some(z => intersectsZone(x, y, SPAWN_RADIUS + 5, z) || intersectsZone(x, y, CHASE + 5, z))) continue;
      if (Math.hypot(x - pStart.x, y - pStart.y) < 750) continue;
      if (waterSampleCount(x, y, SPAWN_RADIUS + 2, (px, py) => sampler.getHeight(px, py), data.polygonTriggers) > 0) continue;
      if (cliffCell(x, y, hm, bits) === true) continue;

      const h0 = sampler.getHeight(x, y);
      const isSwIsland = spec.mapKey === 'superweapon' && y > 1340;
      let centerFlat = true;
      for (let i = 0; i < 8; i++) {
        const a = (i * Math.PI) / 4;
        const x28 = x + Math.cos(a) * 28, y28 = y + Math.sin(a) * 28;
        if (cliffCell(x28, y28, hm, bits) === true || Math.abs(sampler.getHeight(x28, y28) - h0) > 6.0) { centerFlat = false; break; }
        if (!isSwIsland) {
          const x50 = x + Math.cos(a) * 50, y50 = y + Math.sin(a) * 50;
          if (cliffCell(x50, y50, hm, bits) === true || Math.abs(sampler.getHeight(x50, y50) - h0) > 10.0) { centerFlat = false; break; }
        }
      }
      if (!centerFlat) continue;

      let innerCliff = false;
      let outerCliffs = 0;
      let maxSlope = 0;
      for (let i = 0; i < 8; i++) {
        const a = (i * Math.PI) / 4;
        if (cliffCell(x + Math.cos(a) * (SPAWN_RADIUS * 0.55), y + Math.sin(a) * (SPAWN_RADIUS * 0.55), hm, bits) === true) innerCliff = true;
        if (cliffCell(x + Math.cos(a) * SPAWN_RADIUS, y + Math.sin(a) * SPAWN_RADIUS, hm, bits) === true) outerCliffs++;
        const sl = Math.abs(sampler.getHeight(x + Math.cos(a) * SPAWN_RADIUS, y + Math.sin(a) * SPAWN_RADIUS) - h0) / SPAWN_RADIUS;
        if (sl > maxSlope) maxSlope = sl;
      }
      if (maxSlope > 0.20) continue;

      const gx = Math.round(x / reach.step), gy = Math.round(y / reach.step);
      const isGroundReachable = gx >= 0 && gx < reach.gw && gy >= 0 && gy < reach.gh && reach.reachable[gy * reach.gw + gx] === 1;

      let minBuildDist = Infinity;
      for (const b of data.buildList) {
        const d = Math.hypot(b.x - x, b.y - y);
        if (d < minBuildDist) minBuildDist = d;
      }
      if (minBuildDist < 100) continue;

      const minSolidObjDist = solidObjs.length
        ? Math.min(...solidObjs.map(o => Math.hypot(o.x - x, o.y - y)))
        : 9999;
      if (minSolidObjDist < 65) continue;

      const slotInfo = countLocalSpawnSlots(x, y, h0);
      const isSwMainland = spec.mapKey === 'superweapon' && y <= 1340;
      const localSlots = isSwMainland ? slotInfo.good : (isSwIsland ? slotInfo.s28 : slotInfo.wide);
      const qCount = isSwMainland ? slotInfo.quadCount : (isSwIsland ? slotInfo.q28Count : slotInfo.wideQuadCount);
      if (localSlots < (isSwIsland ? 24 : 20) || qCount < (isSwMainland ? 4 : (isSwIsland ? 2 : 3))) continue;

      const objCount = placementObjs.filter(o => Math.hypot(o.x - x, o.y - y) < SPAWN_RADIUS).length;
      const landmarkDist = landmarks.reduce((best, l) => Math.min(best, Math.hypot(l.x - x, l.y - y)), 9999);
      const distFromPlayer = Math.hypot(x - pStart.x, y - pStart.y);
      const sortedEnemyDists = eRef.map(c => Math.hypot(x - c.x, y - c.y)).sort((a, b) => a - b);
      const distToEnemy = sortedEnemyDists.length >= 4
        ? sortedEnemyDists[3]
        : (sortedEnemyDists[0] ?? Math.hypot(x - eCenter.x, y - eCenter.y));
      const prog = distFromPlayer / Math.max(1, distFromPlayer + distToEnemy);
      const borderClearance = Math.min(x, y, width - x, height - y);

      const entry = {
        x, y, isGroundReachable, minBuildDist, minSolidObjDist, localSlots, objCount, landmarkDist,
        distFromPlayer, distToEnemy, prog, maxSlope, innerCliff, outerCliffs, borderClearance,
      };
      if (minBuildDist >= CHASE + 15) cleanBuildCandidates.push(entry);
      else if (minBuildDist >= SPAWN_RADIUS + 80) candidates.push(entry);
      else if (minBuildDist >= 165) strictFallbackCandidates.push(entry);
      else strictFallbackCandidates.push({ ...entry, nearBuildList: true });
    }
  }

  const allPool = [...cleanBuildCandidates, ...candidates, ...strictFallbackCandidates];
  const chosen = [];

  // Two-phase placement:
  // Phase 1 finds a 9-site mutually separated core (all pairwise >= spec.exclusionThreshold),
  // preserving fixed placements (Tank c00..c02, Superweapon 3E mainland), with >=3 ground-reachable Easy sites.
  // Phase 2 places the extra 4th camp per tier (if present) at >= 320u (> checkOverlap 315u).
  const fixedSpecs = spec.camps.filter(c => c.fixed);
  const p1PoolSpecs = [];
  const tierSeen = { easy: 0, medium: 0, hard: 0 };
  const phase2Specs = [];
  for (const c of spec.camps) {
    const idx = tierSeen[c.tier]++;
    if (c.fixed || idx < 3) p1PoolSpecs.push({ ...c, idxInTier: idx });
    else phase2Specs.push({ ...c, idxInTier: idx });
  }

  // Build 9-site mutually >= exclusionThreshold core
  const fixedPoints = fixedSpecs.map(c => ({
    x: c.fixed.x, y: c.fixed.y, isGroundReachable: true,
    prog: Math.hypot(c.fixed.x - pStart.x, c.fixed.y - pStart.y) / Math.max(1, Math.hypot(c.fixed.x - pStart.x, c.fixed.y - pStart.y) + (eRef.length ? Math.min(...eRef.map(e => Math.hypot(c.fixed.x - e.x, c.fixed.y - e.y))) : 1000)),
    fixedSpec: c,
  }));

  function findCore9Sites(thresh) {
    const needEasyReachable = p1PoolSpecs.filter(c => !c.fixed && c.tier === 'easy').length;
    const eligible = allPool.filter(cand => {
      if (fixedPoints.some(fp => Math.hypot(fp.x - cand.x, fp.y - cand.y) < thresh)) return false;
      return true;
    });
    const mainlandEligible = spec.mapKey === 'superweapon'
      ? eligible.filter(c => c.y <= 1340 && c.isGroundReachable)
      : [];
    const islandEligible = spec.mapKey === 'superweapon'
      ? eligible.filter(c => c.y > 1340)
      : eligible;

    let bestCore = null;
    let bestScore = -Infinity;

    // On superweapon, deterministically pick top mainland 3-sets first so island 6-packing isn't starved by random mainland picks.
    let mainlandCandidates = [[]];
    if (spec.mapKey === 'superweapon') {
      const cellBest = new Map();
      for (const c of mainlandEligible) {
        const key = `${Math.floor(c.x / 80)},${Math.floor(c.y / 80)}`;
        const prev = cellBest.get(key);
        if (!prev || c.localSlots > prev.localSlots) cellBest.set(key, c);
      }
      const mList = [...cellBest.values()].sort((a, b) => b.localSlots - a.localSlots);
      const topM = mList.slice(0, Math.min(45, mList.length));
      const mSets = [];
      for (let i = 0; i < topM.length; i++) {
        for (let j = i + 1; j < topM.length; j++) {
          if (Math.hypot(topM[i].x - topM[j].x, topM[i].y - topM[j].y) < thresh) continue;
          for (let k = j + 1; k < topM.length; k++) {
            if (Math.hypot(topM[i].x - topM[k].x, topM[i].y - topM[k].y) < thresh) continue;
            if (Math.hypot(topM[j].x - topM[k].x, topM[j].y - topM[k].y) < thresh) continue;
            const sc = Math.min(topM[i].localSlots, topM[j].localSlots, topM[k].localSlots) * 10
              + topM[i].localSlots + topM[j].localSlots + topM[k].localSlots
              - Math.max(topM[i].y, topM[j].y, topM[k].y) * 0.05;
            mSets.push({ sc, pts: [topM[i], topM[j], topM[k]] });
          }
        }
      }
      mSets.sort((a, b) => b.sc - a.sc);
      mainlandCandidates = mSets.slice(0, 8).map(m => m.pts);
    }

    for (const mPick of mainlandCandidates) {
      const basePicked = [...fixedPoints, ...mPick];
      const remEligible = islandEligible.filter(c => basePicked.every(p => Math.hypot(p.x - c.x, p.y - c.y) >= thresh));
      const maxTrials = spec.mapKey === 'superweapon' ? 1200 : 500;
      for (let trial = 0; trial < maxTrials; trial++) {
        const picked = [...basePicked];
        let s = (trial + 1) * 2654435761 >>> 0;
        let iOrder;
        if (trial === 0) {
          iOrder = remEligible.slice().sort((a, b) => b.localSlots - a.localSlots || (b.minBuildDist >= CHASE + 15) - (a.minBuildDist >= CHASE + 15));
        } else if (trial === 1) {
          iOrder = remEligible.slice().sort((a, b) => a.x - b.x || a.y - b.y);
        } else if (trial === 2) {
          iOrder = remEligible.slice().sort((a, b) => b.x - a.x || b.y - a.y);
        } else if (trial === 3) {
          iOrder = remEligible.slice().sort((a, b) => (Math.min(a.x, width - a.x) + Math.min(a.y, height - a.y)) - (Math.min(b.x, width - b.x) + Math.min(b.y, height - b.y)));
        } else {
          iOrder = remEligible.slice();
          for (let i = iOrder.length - 1; i > 0; i--) {
            s = (s * 1664525 + 1013904223) >>> 0;
            const j = s % (i + 1);
            [iOrder[i], iOrder[j]] = [iOrder[j], iOrder[i]];
          }
          if (trial % 4 === 0) {
            iOrder.sort((a, b) => b.localSlots - a.localSlots);
          }
        }
        for (const cand of iOrder) {
          if (picked.every(p => Math.hypot(p.x - cand.x, p.y - cand.y) >= thresh)) {
            picked.push(cand);
            if (picked.length === p1PoolSpecs.length) break;
          }
        }
        if (picked.length < p1PoolSpecs.length) continue;
        const nonFixedPicked = picked.filter(p => !p.fixedSpec);
        if (nonFixedPicked.filter(p => p.isGroundReachable).length < needEasyReachable) continue;
        const cleanCount = nonFixedPicked.filter(p => p.minBuildDist >= CHASE + 15 && !p.innerCliff && p.localSlots >= 32).length;
        const slotSum = nonFixedPicked.reduce((acc, p) => acc + Math.min(70, p.localSlots), 0);
        const spreadSpan = Math.max(...picked.map(p => p.prog)) - Math.min(...picked.map(p => p.prog));
        const hasPhase2Island = spec.mapKey !== 'superweapon' || remEligible.some(c => picked.every(p => Math.hypot(p.x - c.x, p.y - c.y) >= 320));
        const score = (hasPhase2Island ? 10000 : 0) + cleanCount * 100 + slotSum * 4 + spreadSpan * 50 - nonFixedPicked.reduce((acc, p) => acc + p.objCount + (p.innerCliff ? 3 : 0) + (p.nearBuildList ? 25 : 0) + (p.localSlots < 28 ? 40 : 0), 0);
        if (score > bestScore) {
          bestScore = score;
          bestCore = picked;
        }
      }
      if ((!bestCore || bestScore < 10000) && spec.mapKey === 'superweapon') {
        const iCellBest = new Map();
        for (const c of remEligible) {
          const key = `${Math.floor(c.x / 40)},${Math.floor(c.y / 40)}`;
          const prev = iCellBest.get(key);
          if (!prev || c.localSlots > prev.localSlots) iCellBest.set(key, c);
        }
        const pool = [...iCellBest.values()].sort((a, b) => a.x - b.x || a.y - b.y);
        const need = p1PoolSpecs.length - basePicked.length;
        const btPicked = [...basePicked];
        let btSteps = 0;
        const searchBt = (idx) => {
          if (++btSteps > 500000) return false;
          if (btPicked.length === p1PoolSpecs.length) {
            return remEligible.some(c => btPicked.every(p => Math.hypot(p.x - c.x, p.y - c.y) >= 320));
          }
          const remNeed = p1PoolSpecs.length - btPicked.length;
          for (let i = idx; i <= pool.length - remNeed; i++) {
            const cand = pool[i];
            if (btPicked.every(p => Math.hypot(p.x - cand.x, p.y - cand.y) >= thresh)) {
              btPicked.push(cand);
              if (searchBt(i + 1)) return true;
              btPicked.pop();
            }
          }
          return false;
        };
        if (need >= 0 && searchBt(0)) {
          bestCore = btPicked;
          bestScore = 10000;
        }
      }
      if (bestCore && spec.mapKey === 'superweapon' && bestScore >= 10000) break;
    }
    return bestCore;
  }

  const core9 = findCore9Sites(spec.exclusionThreshold);
  if (!core9) throw new Error(`Could not find 9-site conflict-free core on ${spec.mapId} at ${spec.exclusionThreshold}u`);

  // Assign fixed specs first, then Easy (lowest prog & ground-reachable), Hard (highest prog), Medium (remaining)
  const remainingSites = core9.filter(s => !s.fixedSpec);
  for (const fp of fixedPoints) {
    const c = fp.fixedSpec;
    const unitCount = c.groups.reduce((s, g) => s + g[2], 0);
    chosen.push({
      cluster_id: c.id, name: c.name, tier: c.tier,
      x: c.fixed.x, y: c.fixed.y, waypoint_name: '',
      num_units: unitCount, spread: SPREAD, defend_radius: DEFEND, chase_radius: CHASE,
      center_reserved_radius: 0, notes: spec.mapKey === 'tank' ? 'Preserved authored Tank placement' : 'Authored mainland placement',
    });
  }

  const nonFixedP1 = p1PoolSpecs.filter(c => !c.fixed);
  const easyP1 = nonFixedP1.filter(c => c.tier === 'easy');
  const hardP1 = nonFixedP1.filter(c => c.tier === 'hard');
  const medP1 = nonFixedP1.filter(c => c.tier === 'medium');

  remainingSites.sort((a, b) => a.prog - b.prog);
  for (const c of easyP1) {
    const idx = remainingSites.findIndex(s =>
      (spec.mapKey === 'superweapon' ? s.y <= 1340 : true) && s.isGroundReachable
    );
    const site = remainingSites.splice(idx >= 0 ? idx : 0, 1)[0];
    chosen.push({
      cluster_id: c.id, name: c.name, tier: c.tier,
      x: Math.round(site.x), y: Math.round(site.y), waypoint_name: '',
      num_units: c.groups.reduce((s, g) => s + g[2], 0), spread: SPREAD, defend_radius: DEFEND, chase_radius: CHASE,
      center_reserved_radius: 0, notes: `Terrain-audited ${c.tier} candidate`,
    });
  }
  remainingSites.sort((a, b) => b.prog - a.prog);
  for (const c of hardP1) {
    const site = remainingSites.shift();
    chosen.push({
      cluster_id: c.id, name: c.name, tier: c.tier,
      x: Math.round(site.x), y: Math.round(site.y), waypoint_name: '',
      num_units: c.groups.reduce((s, g) => s + g[2], 0), spread: SPREAD, defend_radius: DEFEND, chase_radius: CHASE,
      center_reserved_radius: 0, notes: `Terrain-audited ${c.tier} candidate`,
    });
  }
  for (const c of medP1) {
    const site = remainingSites.shift();
    chosen.push({
      cluster_id: c.id, name: c.name, tier: c.tier,
      x: Math.round(site.x), y: Math.round(site.y), waypoint_name: '',
      num_units: c.groups.reduce((s, g) => s + g[2], 0), spread: SPREAD, defend_radius: DEFEND, chase_radius: CHASE,
      center_reserved_radius: 0, notes: `Terrain-audited ${c.tier} candidate`,
    });
  }

  const tierTargets = {
    easy: [0.30, 0.36, 0.42, 0.34],
    medium: [0.46, 0.52, 0.58, 0.50],
    hard: [0.64, 0.72, 0.78, 0.68],
  };

  function pickCandidate(cSpec, minSepList) {
    const targetProg = tierTargets[cSpec.tier][cSpec.idxInTier % 4];
    for (const minSep of minSepList) {
      for (const pool of [cleanBuildCandidates, [...cleanBuildCandidates, ...candidates], allPool]) {
        for (const requireReachable of (cSpec.tier === 'easy' || (spec.mapKey === 'superweapon' && cSpec.islandOnly)) ? [cSpec.tier === 'easy'] : [true, false]) {
          let best = null;
          let bestScore = -Infinity;
          for (const cand of pool) {
            if (spec.mapKey === 'superweapon') {
              if (cSpec.tier === 'easy' && cand.y > 1340) continue;
              if (cSpec.islandOnly && cand.y <= 1340) continue;
            }
            if (requireReachable && !cand.isGroundReachable) continue;
            if (chosen.some(o => Math.hypot(o.x - cand.x, o.y - cand.y) < minSep)) continue;
            const probe = { x: cand.x, y: cand.y, spread: SPREAD };
            if (chosen.some(o => checkOverlap(probe, o))) continue;

            let score = 0;
            score -= Math.abs(cand.prog - targetProg) * 320;
            if (cSpec.tier === 'easy' && cand.prog > 0.50) score -= (cand.prog - 0.50) * 600;
            if (cSpec.tier === 'hard' && cand.prog < 0.50) score -= (0.50 - cand.prog) * 600;
            if (cand.borderClearance < 220) score -= (220 - cand.borderClearance) * 0.6;
            if (cand.minBuildDist >= CHASE + 15) score += 200;
            else if (cand.minBuildDist >= SPAWN_RADIUS + 80) score += 40;
            else if (cand.minBuildDist >= 165) score -= 180;
            else score -= 450;
            score -= cand.objCount * 8;
            score += Math.min(70, cand.localSlots) * 3;
            score += Math.min(120, cand.minSolidObjDist) * 0.5;
            if (cand.innerCliff) score -= 40;
            score -= cand.outerCliffs * 20;
            score -= cand.maxSlope * 100;
            if (cand.landmarkDist >= 180 && cand.landmarkDist <= 520) score += 30;
            for (const prev of chosen) {
              const ang1 = Math.atan2(prev.y - pStart.y, prev.x - pStart.x);
              const ang2 = Math.atan2(cand.y - pStart.y, cand.x - pStart.x);
              const dAng = Math.abs(Math.atan2(Math.sin(ang1 - ang2), Math.cos(ang1 - ang2)));
              if (prev.tier === cSpec.tier) score += dAng * 40;
            }
            if (score > bestScore) {
              bestScore = score;
              best = cand;
            }
          }
          if (best) return best;
        }
      }
    }
    return null;
  }

  for (const c of phase2Specs) {
    const unitCount = c.groups.reduce((s, g) => s + g[2], 0);
    const best = pickCandidate(c, [spec.exclusionThreshold, 550, 480, 420, 360, 320]);
    if (!best) throw new Error(`Could not place Phase 2 camp ${spec.mapId}:${c.id}`);
    chosen.push({
      cluster_id: c.id, name: c.name, tier: c.tier,
      x: Math.round(best.x), y: Math.round(best.y), waypoint_name: '',
      num_units: unitCount, spread: SPREAD, defend_radius: DEFEND, chase_radius: CHASE,
      center_reserved_radius: 0, notes: `Terrain-audited ${c.tier} candidate (pool expansion)`,
    });
  }

  // Restore canonical spec.camps order (c00..c11 / c00..c10)
  const byId = new Map(chosen.map(ch => [ch.cluster_id, ch]));
  const orderedChosen = spec.camps.map(sc => byId.get(sc.id));

  // Compute symmetric excludesClusterIds for any same-map pair with center distance < exclusionThreshold
  let thresholdUsed = spec.exclusionThreshold;
  let conflictMap = new Map();
  for (const candThresh of [spec.exclusionThreshold, 550.0]) {
    conflictMap = new Map(orderedChosen.map(c => [c.cluster_id, new Set()]));
    for (let i = 0; i < orderedChosen.length; i++) {
      for (let j = i + 1; j < orderedChosen.length; j++) {
        const a = orderedChosen[i], b = orderedChosen[j];
        const dist = Math.hypot(a.x - b.x, a.y - b.y);
        if (dist < candThresh) {
          conflictMap.get(a.cluster_id).add(b.cluster_id);
          conflictMap.get(b.cluster_id).add(a.cluster_id);
        }
      }
    }
    const ok222 = findNonConflictingSubset(orderedChosen, conflictMap, { easy: 2, medium: 2, hard: 2 });
    const ok322 = findNonConflictingSubset(orderedChosen, conflictMap, { easy: 3, medium: 2, hard: 2 });
    const ok332 = findNonConflictingSubset(orderedChosen, conflictMap, { easy: 3, medium: 3, hard: 2 });
    const ok333 = findNonConflictingSubset(orderedChosen, conflictMap, { easy: 3, medium: 3, hard: 3 });
    thresholdUsed = candThresh;
    if (ok222 && ok322 && ok332 && ok333) break;
  }

  for (const quota of [
    { easy: 2, medium: 2, hard: 2 },
    { easy: 3, medium: 2, hard: 2 },
    { easy: 3, medium: 3, hard: 2 },
    { easy: 3, medium: 3, hard: 3 },
  ]) {
    const sub = findNonConflictingSubset(orderedChosen, conflictMap, quota);
    if (!sub) {
      throw new Error(`No non-conflicting (${quota.easy}E,${quota.medium}M,${quota.hard}H) subset on ${spec.mapKey} at ${thresholdUsed}u!`);
    }
  }

  const mapState = { version: 1, map_id: spec.mapId, clusters: orderedChosen };
  const issues = validatePlacement(mapState, data);
  const errors = issues.filter(i => i.severity === 'error');
  const waterOrSlope = issues.filter(i => i.code === 'water_samples' || i.code === 'slope_samples');
  if (errors.length > 0 || waterOrSlope.length > 0) {
    throw new Error(`Placement validation issues on ${spec.mapId}: ${JSON.stringify([...errors, ...waterOrSlope])}`);
  }

  editorCollection.maps[spec.mapId] = mapState;
  fs.writeFileSync(path.join(OUT_DIR, `clusters_${spec.mapId}.json`), JSON.stringify(mapState, null, 2) + '\n', 'utf8');

  const exclPairs = [];
  for (let i = 0; i < orderedChosen.length; i++) {
    for (let j = i + 1; j < orderedChosen.length; j++) {
      const a = orderedChosen[i], b = orderedChosen[j];
      if (conflictMap.get(a.cluster_id).has(b.cluster_id)) {
        exclPairs.push({ a: a.cluster_id, b: b.cluster_id, dist: Math.round(Math.hypot(a.x - b.x, a.y - b.y)) });
      }
    }
  }

  campBundleMeta[spec.mapKey] = {
    mapKey: spec.mapKey,
    mapSlot: spec.mapSlot,
    exclusionThreshold: thresholdUsed,
    camps: spec.camps.map(sc => {
      const pos = byId.get(sc.id);
      return {
        id: sc.id,
        clusterIndex: sc.clusterIndex,
        name: sc.name,
        tier: sc.tier,
        weaknesses: sc.weaknesses,
        groups: sc.groups,
        x: pos.x,
        y: pos.y,
        spread: pos.spread,
        defendRadius: pos.defend_radius,
        maxChaseRadius: pos.chase_radius,
        excludesClusterIds: [...conflictMap.get(sc.id)].sort(),
      };
    }),
  };

  const tierCounts = {
    easy: orderedChosen.filter(c => c.tier === 'easy').length,
    medium: orderedChosen.filter(c => c.tier === 'medium').length,
    hard: orderedChosen.filter(c => c.tier === 'hard').length,
  };
  placementSummary.push({
    mapId: spec.mapId,
    mapKey: spec.mapKey,
    campCount: orderedChosen.length,
    tierCounts,
    exclusionThreshold: thresholdUsed,
    exclusionPairCount: exclPairs.length,
    exclusionPairs: exclPairs,
    techBuildingCount: techByMap[spec.mapKey].length,
    rootCount: orderedChosen.reduce((s, c) => s + c.num_units, 0),
    errorCount: errors.length,
    warningCount: issues.filter(i => i.severity === 'warning').length,
    warnings: issues.map(i => `${i.cluster_id}:${i.code}`),
    camps: orderedChosen.map(c => ({
      id: c.cluster_id,
      tier: c.tier,
      x: Math.round(c.x),
      y: Math.round(c.y),
      units: c.num_units,
      excludesClusterIds: [...conflictMap.get(c.cluster_id)].sort(),
    })),
  });
}

// Update Data/Archipelago/UI/Maps/map_geometry.json with verified `techBuildings[]` per map
const mapGeom = JSON.parse(fs.readFileSync(MAP_GEOMETRY_PATH, 'utf8'));
for (const [mk, entries] of Object.entries(techByMap)) {
  if (!mapGeom.maps[mk]) throw new Error(`Missing mapKey ${mk} in map_geometry.json`);
  mapGeom.maps[mk].techBuildings = entries;
}
fs.writeFileSync(MAP_GEOMETRY_PATH, JSON.stringify(mapGeom, null, 2) + '\n', 'utf8');

fs.writeFileSync(path.join(OUT_DIR, 'cluster-editor-8maps.json'), JSON.stringify(editorCollection, null, 2) + '\n', 'utf8');
fs.writeFileSync(path.join(OUT_DIR, 'placement-audit-summary.json'), JSON.stringify(placementSummary, null, 2) + '\n', 'utf8');

// Assemble & validate foundry-content-v2-8maps.json via Python so sourceHash/bundleHash & validate_bundle() match Python 100%
const assembleInput = {
  baseBundlePath: BASE_BUNDLE_PATH,
  combatProfilePath: COMBAT_PROFILE_PATH,
  outBundlePath: path.join(OUT_DIR, 'foundry-content-v2-8maps.json'),
  repoRoot: REPO_ROOT,
  campBundleMeta,
  techByMap,
};
const pyScript = `
import importlib, json, sys, types
from copy import deepcopy
from pathlib import Path

payload = json.loads(sys.stdin.read())
repo = Path(payload["repoRoot"])
sys.path.insert(0, str(repo / "vendor/archipelago/overlay"))
pkg = types.ModuleType("worlds")
pkg.__path__ = [str(repo / "vendor/archipelago/overlay/worlds")]
sys.modules["worlds"] = pkg
if "BaseClasses" not in sys.modules:
    bc = types.ModuleType("BaseClasses")
    class _IC:
        progression = 1; useful = 2; filler = 0; trap = 4; skip_balancing = 8
    class _Item: pass
    bc.Item = _Item; bc.ItemClassification = _IC; bc.Region = _Item; bc.Location = _Item
    bc.Entrance = _Item; bc.CollectionState = _Item; bc.Tutorial = _Item
    sys.modules["BaseClasses"] = bc
if "worlds.generic" not in sys.modules:
    wg = types.ModuleType("worlds.generic")
    wgr = types.ModuleType("worlds.generic.Rules")
    wgr.set_rule = lambda *a, **k: None
    wgr.add_rule = lambda *a, **k: None
    wg.Rules = wgr
    sys.modules["worlds.generic"] = wg
    sys.modules["worlds.generic.Rules"] = wgr
if "worlds.generalszh" not in sys.modules:
    gz = types.ModuleType("worlds.generalszh")
    gz.__path__ = [str(repo / "vendor/archipelago/overlay/worlds/generalszh")]
    sys.modules["worlds.generalszh"] = gz

constants = importlib.import_module("worlds.generalszh.constants")
fc = importlib.import_module("worlds.generalszh.foundry_content")

b = json.loads(Path(payload["baseBundlePath"]).read_text(encoding="utf-8"))
contract = json.loads(Path(payload["combatProfilePath"]).read_text(encoding="utf-8"))
b["combatProfile"] = deepcopy(contract["profile"])
b["combatProfileHash"] = contract["combatProfileHash"]

src = b["authoredSource"]
map_to_mission_id = {m.get("mapKey", m["id"]): m["id"] for m in src["missions"]}
tpl_to_enemy_id = {}
for eu in src["enemySpawnableUnits"]:
    for et in eu.get("engineTemplateIds", []):
        tpl_to_enemy_id[et] = eu["id"]
# Explicit overload alias for Nuke_ChinaTankOverlord (shares Overlord spawn class)
tpl_to_enemy_id.setdefault("Nuke_ChinaTankOverlord", "spawn_ChinaTankOverlordPropagandaTower")
tpl_to_enemy_id.setdefault("ChinaTankOverlord", "spawn_ChinaTankOverlordPropagandaTower")
fallback_enemy_id = src["enemySpawnableUnits"][0]["id"]

template_cluster = deepcopy(src["clusters"][0])
template_rule = deepcopy(src["clusterAccessRules"][0])
scaling_by_tier = b["combatProfile"]["scaling"]["gameDifficulty"]["medium"]
gate_by_tier = {"easy": ("none", "none"), "medium": ("mission_hold", "hold"), "hard": ("mission_win", "win")}

# Index base camps (tank c00..c02) and update their coordinates/exclusion/scaling cleanly
base_camps_by_id = {c["clusterId"]: c for c in b["camps"]}
base_src_by_id = {c["id"]: c for c in src["clusters"]}
base_rule_by_id = {c["clusterId"]: c for c in src["clusterAccessRules"]}

new_camps = []
for map_key, meta in payload["campBundleMeta"].items():
    for cspec in meta["camps"]:
        cid = cspec["id"]
        c_idx = int(cspec["clusterIndex"])
        excl = sorted(cspec["excludesClusterIds"])
        if cid in base_camps_by_id:
            camp = deepcopy(base_camps_by_id[cid])
            camp["center"] = {"x": cspec["x"], "y": cspec["y"], "radius": cspec["spread"]}
            camp["defendRadius"] = float(cspec["defendRadius"])
            camp["maxChaseRadius"] = float(cspec["maxChaseRadius"])
            camp["tierScaling"] = deepcopy(scaling_by_tier[camp["tier"]])
            camp["excludesClusterIds"] = excl
            new_camps.append(camp)
            base_src_by_id[cid]["excludesClusterIds"] = excl
            base_rule_by_id[cid]["excludesClusterIds"] = excl
            continue

        tier = cspec["tier"]
        req_tags = list(cspec["weaknesses"])
        authored_gate, runtime_gate = gate_by_tier[tier]
        enemy_entries = []
        roots_map = {}
        unit_records = []
        u_idx = 1
        for grp_num, (def_tpl, upgs, cnt) in enumerate(cspec["groups"], start=1):
            eid = tpl_to_enemy_id.get(def_tpl, fallback_enemy_id)
            spawn_entry_id = f"{cid}_g{grp_num}"
            enemy_entries.append({
                "count": cnt,
                "enemyUnitId": eid,
                "overrideTemplateId": def_tpl,
                "spawnEntryId": spawn_entry_id,
                "upgrades": list(upgs),
                "weaponSetFlags": [],
            })
            for n in range(1, cnt + 1):
                rid = f"{spawn_entry_id}#{n}"
                roots_map[rid] = u_idx
                unit_records.append({
                    "apLocationId": constants.cluster_unit_location_id(map_key, c_idx, u_idx),
                    "defenderTemplate": def_tpl,
                    "enemyUnitId": eid,
                    "rootId": rid,
                    "runtimeKey": constants.cluster_runtime_key(map_key, c_idx, u_idx),
                    "unitKey": f"u{u_idx:02d}",
                    "upgrades": list(upgs),
                    "weaponSetFlags": [],
                })
                u_idx += 1

        cl = deepcopy(template_cluster)
        cl.update(
            id=cid,
            missionId=map_to_mission_id[map_key],
            label=cspec["name"],
            tier=tier,
            gate=authored_gate,
            authoredRequirements={"requiredWeaknessTagIds": req_tags},
            enemyUnits=deepcopy(enemy_entries),
            excludesClusterIds=excl,
        )
        rl = deepcopy(template_rule)
        rl.update(
            clusterId=cid,
            missionId=map_to_mission_id[map_key],
            label=cspec["name"],
            tier=tier,
            gate=authored_gate,
            authoredWeaknessTagIds=req_tags,
            enemyUnits=deepcopy(enemy_entries),
            excludesClusterIds=excl,
        )
        src["clusters"].append(cl)
        src["clusterAccessRules"].append(rl)
        b["identityRegistry"]["camps"][cid] = {"index": c_idx, "mapKey": map_key, "roots": roots_map}
        new_camps.append({
            "center": {"x": cspec["x"], "y": cspec["y"], "radius": cspec["spread"]},
            "clusterClass": req_tags[0],
            "clusterId": cid,
            "clusterKey": f"c{c_idx:02d}",
            "defendRadius": float(cspec["defendRadius"]),
            "excludesClusterIds": excl,
            "label": cspec["name"],
            "mapKey": map_key,
            "maxChaseRadius": float(cspec["maxChaseRadius"]),
            "primaryRequirement": req_tags[0],
            "requiredMissionGate": runtime_gate,
            "requiredWeaknesses": req_tags,
            "tier": tier,
            "tierScaling": deepcopy(scaling_by_tier[tier]),
            "units": unit_records,
        })

b["camps"] = new_camps

# Author 46 neutral capturable Tech Buildings in maps[mapKey].capturedBuildings[], techBuildings[], and authoredSource.techBuildings[]
all_tech = []
maps_section = {}
for mk, meta in payload["campBundleMeta"].items():
    entries = deepcopy(payload["techByMap"][mk])
    maps_section[mk] = {
        "mapSlot": int(meta["mapSlot"]),
        "capturedBuildings": entries,
    }
    for row in entries:
        all_tech.append({**row, "mapKey": mk, "mapSlot": int(meta["mapSlot"])})

b["maps"] = maps_section
b["techBuildings"] = deepcopy(all_tech)
src["techBuildings"] = deepcopy(all_tech)

b["sourceHash"] = fc.digest(src)
b["validation"]["campCount"] = len(b["camps"])
b["validation"]["rootCount"] = sum(len(c["units"]) for c in b["camps"])
b["validation"]["techBuildingCount"] = len(all_tech)
b["bundleHash"] = fc.digest({k: v for k, v in b.items() if k != "bundleHash"})
fc.validate_bundle(b)

# Verify Combat Lab / WINNING_CELLS reachability for EVERY camp across ALL legal generals:
# - Every Easy camp is Opening-safe across all legal generals
# - Every Medium/Hard camp has >=1 WINNING_CELLS counter for every legal individual general
# - Every camp has 5..8 explicit defenders and zero count collapsing
ap_v2 = importlib.import_module("worlds.generalszh.ap_logic_v2")
v2d = importlib.import_module("worlds.generalszh.ap_logic_v2_data")
fs_mod = importlib.import_module("worlds.generalszh.foundry_source")
nmr = importlib.import_module("worlds.generalszh.native_mission_routes")

kits_open = {}
kits_full = {}
for gk, (fac, gen) in fs_mod.GENERAL_ROUTES.items():
    if gen is None:
        continue
    r = fs_mod.Route(fac, gen)
    kits_open[gk] = ap_v2.buildable_kit(b, None, None, lambda i, p: False, lambda i, p: 0, 1, r, allow_earned_science=False, promo_mode="shuffled_optional")
    kits_full[gk] = ap_v2.buildable_kit(b, None, None, lambda i, p: True, lambda i, p: 10, 1, r, allow_earned_science=True, promo_mode="earned")

# Verify every defenderTemplate exists in retail INIZH.big / Data/INI (when retail INIZH.big is present)
import re as _re, struct as _struct
_retail_ini = Path(r"C:\Program Files (x86)\Steam\steamapps\common\Command & Conquer Generals - Zero Hour\INIZH.big")
_defined_objs = set()
if _retail_ini.is_file():
    _raw_big = _retail_ini.read_bytes()
    _cnt = _struct.unpack_from(">I", _raw_big, 8)[0]
    _pos = 16
    for _ in range(_cnt):
        _off, _sz = _struct.unpack_from(">II", _raw_big, _pos)
        _pos += 8
        _end = _raw_big.index(bytes([0]), _pos)
        _nm = _raw_big[_pos:_end].decode("ascii", errors="replace")
        _pos = _end + 1
        if _nm.lower().endswith(".ini"):
            _txt = _raw_big[_off:_off + _sz].decode("latin-1", errors="replace")
            _defined_objs.update(_re.findall(r"^\s*(?:Object|ObjectReskin)\s+([A-Za-z0-9_]+)\b", _txt, _re.M))
for _p in (repo / "Data/INI").rglob("*.ini"):
    _defined_objs.update(_re.findall(r"^\s*(?:Object|ObjectReskin)\s+([A-Za-z0-9_]+)\b", _p.read_text(errors="ignore"), _re.M))

for camp in b["camps"]:
    mk = camp["mapKey"]
    tier = camp["tier"]
    n_units = len(camp["units"])
    assert 5 <= n_units <= 8, f"{mk}:{camp['clusterId']} unit count {n_units} not in 5..8"
    strict = (tier == "hard")
    kit_map = kits_open if tier == "easy" else kits_full
    for u in camp["units"]:
        assert "count" not in u, f"{mk}:{camp['clusterId']} has collapsed count"
        if _defined_objs:
            assert u["defenderTemplate"] in _defined_objs, f"{mk}:{camp['clusterId']} unknown INI template {u['defenderTemplate']}"
        dfp = v2d.DEFENDER_TO_FP[(u["defenderTemplate"], tuple(sorted(u.get("upgrades", ()))))]
        for gk, kit in kit_map.items():
            if not nmr.native_general_can_enter(mk, gk):
                continue
            assert ap_v2._answers_defender(kit["fps"], dfp, tier, strict_hard=strict), (
                f"{mk}:{camp['clusterId']} ({tier}) {u['defenderTemplate']} {u.get('upgrades', [])} unanswerable by {gk}"
            )

Path(payload["outBundlePath"]).write_text(json.dumps(b, indent=2, sort_keys=True) + "\\n", encoding="utf-8")
print(json.dumps({"validated": True, "campCount": len(b["camps"]), "rootCount": b["validation"]["rootCount"], "techBuildingCount": len(all_tech)}))
`;

const pyOut = execFileSync('python', ['-c', pyScript], {
  input: JSON.stringify(assembleInput),
  encoding: 'utf8',
});

console.log(JSON.stringify({
  ok: true,
  mapsPlaced: placementSummary.length,
  totalCamps: placementSummary.reduce((s, m) => s + m.campCount, 0),
  totalTechBuildings: placementSummary.reduce((s, m) => s + m.techBuildingCount, 0),
  bundleValidation: JSON.parse(pyOut.trim()),
  summary: placementSummary,
}, null, 2));
