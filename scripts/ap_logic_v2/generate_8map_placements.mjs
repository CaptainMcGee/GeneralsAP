#!/usr/bin/env node
/**
 * Generate terrain-audited, BFS-corridor-verified v3 camp candidate pools across the 7 main
 * Challenge maps (82 candidate camps total: 12 on 6 main maps + 10 on Superweapons; 0 on China Boss),
 * compute symmetric mutual-exclusion tags (`excludesClusterIds`), verify Superweapons GLA Sneak Attack
 * Safe Zones, extract the 46 softlock-free neutral capturable Tech Buildings (including all 9 Boss Tech
 * Buildings) directly from `.map` coordinates, and rebuild:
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
const { waterSampleCount, waterHeightAt } = await import(pathToFileURL(path.join(EDITOR_ROOT, 'src/editor/WaterMath.ts')).href);
const { findBaseZones } = await import(pathToFileURL(path.join(EDITOR_ROOT, 'src/editor/BaseZones.ts')).href);
const { validatePlacement, isPlacementObject } = await import(pathToFileURL(path.join(EDITOR_ROOT, 'src/editor/PlacementValidation.ts')).href);
const { SPAWN_OUTER_SCALAR, checkOverlap } = await import(pathToFileURL(path.join(EDITOR_ROOT, 'src/editor/types.ts')).href);
const { cliffCell } = await import(pathToFileURL(path.join(REPO_ROOT, 'scripts/placement_audit_geometry.mjs')).href);

// Tightened v3 tactical camp radii
const SPREAD = 165;
const DEFEND = 285;
const CHASE = 385;
const SPAWN_RADIUS = SPREAD * SPAWN_OUTER_SCALAR; // 115.5u
const PATH_BLOCK_R = 295; // > DEFEND (285u) aggro clearance for Tech Building corridor BFS

// Superweapons GLA Sneak Attack Safe Zones (flat, buildable, >=350u from Patriots, >=420u from NW camp centers)
const SW_SNEAK_ZONES = [
  { label: 'NW Island GLA Sneak Attack Safe Zone', x: 280, y: 2560, safeRadius: 135, campClear: 420 },
  { label: 'Central Island Sneak Zone (Oil Derrick)', x: 1050, y: 1480, safeRadius: 110, campClear: 400 },
];

const CORE_RE = /(CommandCenter|PowerPlant|SupplyCenter|SupplyStash|Barracks|WarFactory|ArmsDealer|Airfield|StrategyCenter|PropagandaCenter|Palace|Superweapon|ParticleCannon|NuclearMissile|ScudStorm|InternetCenter|BlackMarket|DropZone)/i;
const DEF_RE = /(Patriot|FireBase|GattlingCannon|Bunker|StingerSite|TunnelNetwork|SpeakerTower)/i;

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

function dedupePts(arr, rad = 15) {
  const out = [];
  for (const p of arr) {
    if (!out.some(q => Math.hypot(q.x - p.x, q.y - p.y) < rad)) out.push(p);
  }
  return out;
}

// 82 themed v3 candidate camps across the 7 main Challenge maps (12 on 6 main maps = 4E/4M/4H;
// 10 on superweapon = 3E + 3M mainland + 1M + 3H NW island; 0 on boss = disabled for custom Boss implementation).
// Every camp has 5..8 explicit defenders, every Easy camp is Opening-safe for all legal generals,
// every Medium camp is answerable at medium by every legal general, and every Hard camp is answerable at hard by every legal general.
const MAP_SPECS = [
  {
    mapId: 'GC_AirGeneral', mapKey: 'air_force', mapSlot: 0, prefRe: /^AirF_/i, exclusionThreshold: 480.0,
    camps: [
      { id: 'af_ranger_patrol_e1', name: 'Air Force Ranger Patrol', clusterIndex: 0, tier: 'easy', pos: { x: 291, y: 1731 }, weaknesses: ['anti_rifle_infantry'], groups: [['AirF_AmericaInfantryRanger', [], 8]] },
      { id: 'af_md_screen_e2', name: 'Missile Defender Screen', clusterIndex: 1, tier: 'easy', pos: { x: 1031, y: 131 }, weaknesses: ['anti_rocket_infantry'], groups: [['AirF_AmericaInfantryMissileDefender', [], 6]] },
      { id: 'af_md_humvee_m1', name: 'Missile & Humvee Picket', clusterIndex: 2, tier: 'medium', pos: { x: 851, y: 1611 }, weaknesses: ['anti_rocket_infantry', 'anti_light_vehicle'], groups: [['AirF_AmericaInfantryMissileDefender', [], 4], ['AirF_AmericaVehicleHumvee', [], 4]] },
      { id: 'af_comanche_flight_m2', name: 'Stealth Comanche Flight', clusterIndex: 3, tier: 'medium', pos: { x: 1491, y: 1011 }, weaknesses: ['anti_air'], groups: [['AirF_AmericaVehicleComanche', [], 5]] },
      { id: 'af_comanche_avenger_h1', name: 'Avenger Air Wing', clusterIndex: 4, tier: 'hard', pos: { x: 651, y: 2251 }, weaknesses: ['anti_air', 'anti_tank'], groups: [['AirF_AmericaVehicleComanche', ['Upgrade_AmericaCountermeasures'], 5], ['AirF_AmericaTankAvenger', [], 3]] },
      { id: 'af_tomahawk_escort_h2', name: 'Tomahawk Escort Battery', clusterIndex: 5, tier: 'hard', pos: { x: 1971, y: 131 }, weaknesses: ['anti_light_vehicle', 'anti_air'], groups: [['AmericaVehicleTomahawk', [], 4], ['AirF_AmericaVehicleComanche', ['Upgrade_AmericaCountermeasures'], 4]] },
      { id: 'af_ranger_outpost_e3', name: 'Airfield Forward Rangers', clusterIndex: 6, tier: 'easy', pos: { x: 1011, y: 1091 }, weaknesses: ['anti_rifle_infantry'], groups: [['AirF_AmericaInfantryRanger', [], 5]] },
      { id: 'af_md_ambush_e4', name: 'Ridge Missile Ambush', clusterIndex: 7, tier: 'easy', pos: { x: 131, y: 1291 }, weaknesses: ['anti_rocket_infantry'], groups: [['AirF_AmericaInfantryMissileDefender', [], 4], ['AirF_AmericaInfantryRanger', [], 3]] },
      { id: 'af_humvee_raider_m3', name: 'Recon Humvee Raiders', clusterIndex: 8, tier: 'medium', pos: { x: 171, y: 2211 }, weaknesses: ['anti_light_vehicle'], groups: [['AirF_AmericaVehicleHumvee', [], 6]] },
      { id: 'af_comanche_patrol_m4', name: 'Gunship Support Patrol', clusterIndex: 9, tier: 'medium', pos: { x: 1811, y: 371 }, weaknesses: ['anti_air', 'anti_rocket_infantry'], groups: [['AirF_AmericaVehicleComanche', [], 4], ['AirF_AmericaInfantryMissileDefender', [], 3]] },
      { id: 'af_raptor_avenger_h3', name: 'King Raptor & Avenger Wing', clusterIndex: 10, tier: 'hard', pos: { x: 1931, y: 651 }, weaknesses: ['anti_air', 'anti_tank'], groups: [['AirF_AmericaJetRaptor', [], 4], ['AirF_AmericaTankAvenger', [], 3]] },
      { id: 'af_burton_pathfinder_h4', name: 'Burton Special Operations Team', clusterIndex: 11, tier: 'hard', pos: { x: 1331, y: 1491 }, weaknesses: ['anti_elite', 'anti_air'], groups: [['AirF_AmericaInfantryColonelBurton', [], 2], ['AirF_AmericaInfantryPathfinder', [], 3], ['AirF_AmericaTankAvenger', [], 3]] },
    ],
  },
  {
    mapId: 'GC_LaserGeneral', mapKey: 'laser', mapSlot: 1, prefRe: /^Lazr_/i, exclusionThreshold: 500.0,
    camps: [
      { id: 'lz_ranger_post_e1', name: 'Laser Perimeter Guard', clusterIndex: 0, tier: 'easy', pos: { x: 131, y: 1731 }, weaknesses: ['anti_rifle_infantry'], groups: [['AmericaInfantryRanger', [], 8]] },
      { id: 'lz_md_recon_e2', name: 'Missile Defender Detachment', clusterIndex: 1, tier: 'easy', pos: { x: 1811, y: 171 }, weaknesses: ['anti_rocket_infantry'], groups: [['AmericaInfantryMissileDefender', [], 6]] },
      { id: 'lz_crusader_column_m1', name: 'Laser Tank Column', clusterIndex: 2, tier: 'medium', pos: { x: 1971, y: 3131 }, weaknesses: ['anti_tank'], groups: [['Lazr_AmericaTankCrusader', [], 6]] },
      { id: 'lz_md_avenger_m2', name: 'Avenger Missile Screen', clusterIndex: 3, tier: 'medium', pos: { x: 2651, y: 1491 }, weaknesses: ['anti_rocket_infantry', 'anti_light_vehicle'], groups: [['AmericaInfantryMissileDefender', [], 6], ['Lazr_AmericaTankAvenger', [], 2]] },
      { id: 'lz_crusader_drone_h1', name: 'Armored Laser Vanguard', clusterIndex: 4, tier: 'hard', pos: { x: 2331, y: 1091 }, weaknesses: ['anti_tank', 'anti_light_vehicle'], groups: [['Lazr_AmericaTankCrusader', [], 6], ['Lazr_AmericaTankAvenger', [], 2]] },
      { id: 'lz_comanche_armor_h2', name: 'Comanche & Laser Armor', clusterIndex: 5, tier: 'hard', pos: { x: 571, y: 3211 }, weaknesses: ['anti_air', 'anti_tank'], groups: [['AmericaVehicleComanche', ['Upgrade_AmericaCountermeasures'], 4], ['Lazr_AmericaTankCrusader', [], 4]] },
      { id: 'lz_ranger_screen_e3', name: 'Riverbank Ranger Watch', clusterIndex: 6, tier: 'easy', pos: { x: 1451, y: 691 }, weaknesses: ['anti_rifle_infantry'], groups: [['Lazr_AmericaInfantryRanger', [], 6]] },
      { id: 'lz_md_picket_e4', name: 'Bridgehead Missile Picket', clusterIndex: 7, tier: 'easy', pos: { x: 411, y: 1211 }, weaknesses: ['anti_rocket_infantry'], groups: [['Lazr_AmericaInfantryMissileDefender', [], 4], ['Lazr_AmericaInfantryRanger', [], 3]] },
      { id: 'lz_humvee_sweep_m3', name: 'Laser Recon Humvee Sweep', clusterIndex: 8, tier: 'medium', pos: { x: 2651, y: 691 }, weaknesses: ['anti_light_vehicle'], groups: [['Lazr_AmericaVehicleHumvee', [], 6]] },
      { id: 'lz_comanche_laser_m4', name: 'Gunship & Tank Escort', clusterIndex: 9, tier: 'medium', pos: { x: 1211, y: 3251 }, weaknesses: ['anti_air', 'anti_tank'], groups: [['Lazr_AmericaVehicleComanche', [], 4], ['Lazr_AmericaTankCrusader', [], 3]] },
      { id: 'lz_paladin_avenger_h3', name: 'Paladin & Avenger Battery', clusterIndex: 10, tier: 'hard', pos: { x: 2131, y: 611 }, weaknesses: ['anti_tank', 'anti_air'], groups: [['Lazr_AmericaTankPaladin', [], 4], ['Lazr_AmericaTankAvenger', [], 3]] },
      { id: 'lz_raptor_tomahawk_h4', name: 'Laser Strike & Siege Group', clusterIndex: 11, tier: 'hard', pos: { x: 131, y: 2971 }, weaknesses: ['anti_air', 'anti_light_vehicle'], groups: [['Lazr_AmericaJetRaptor', [], 4], ['Lazr_AmericaVehicleTomahawk', [], 4]] },
    ],
  },
  {
    mapId: 'GC_SuperWeaponsGeneral', mapKey: 'superweapon', mapSlot: 2, prefRe: /^SupW_/i, exclusionThreshold: 280.0,
    camps: [
      // v3 Superweapons layout: 3E + 3M on Mainland (y <= 1340), 1M + 3H on NW Island (>= 420u from GLA Sneak Safe Zone (280,2560)), 0 on Central Island (b001), 0 on NE Enemy Base Island.
      { id: 'sw_ranger_guard_e1', name: 'Perimeter Ranger Watch', clusterIndex: 0, tier: 'easy', mainlandOnly: true, pos: { x: 1587, y: 950 }, weaknesses: ['anti_rifle_infantry'], groups: [['AmericaInfantryRanger', [], 8]] },
      { id: 'sw_md_checkpoint_e2', name: 'Missile Defender Post', clusterIndex: 1, tier: 'easy', mainlandOnly: true, pos: { x: 138, y: 258 }, weaknesses: ['anti_rocket_infantry'], groups: [['AmericaInfantryMissileDefender', [], 6]] },
      { id: 'sw_humvee_patrol_m1', name: 'Security Humvee Sweep', clusterIndex: 2, tier: 'medium', mainlandOnly: true, pos: { x: 1610, y: 1230 }, weaknesses: ['anti_light_vehicle'], groups: [['AmericaVehicleHumvee', [], 6]] },
      { id: 'sw_comanche_screen_m2', name: 'Gunship Coastal Screen', clusterIndex: 3, tier: 'medium', mainlandOnly: true, pos: { x: 2198, y: 498 }, weaknesses: ['anti_air'], groups: [['AmericaVehicleComanche', [], 5]] },
      { id: 'sw_tomahawk_battery_h1', name: 'Pathfinder & Tomahawk Ridge', clusterIndex: 4, tier: 'hard', islandOnly: true, pos: { x: 338, y: 2118 }, weaknesses: ['anti_light_vehicle', 'anti_rocket_infantry'], groups: [['AmericaVehicleTomahawk', [], 4], ['AmericaInfantryPathfinder', [], 4]] },
      { id: 'sw_burton_comanche_h2', name: 'Burton Special Ops Wing', clusterIndex: 5, tier: 'hard', islandOnly: true, pos: { x: 678, y: 2058 }, weaknesses: ['anti_elite', 'anti_air'], groups: [['AmericaInfantryColonelBurton', [], 1], ['AmericaInfantryPathfinder', [], 3], ['AmericaVehicleComanche', ['Upgrade_AmericaCountermeasures'], 4]] },
      { id: 'sw_ranger_outpost_e3', name: 'North Coast Ranger Outpost', clusterIndex: 6, tier: 'easy', mainlandOnly: true, pos: { x: 1858, y: 878 }, weaknesses: ['anti_rifle_infantry'], groups: [['SupW_AmericaInfantryRanger', [], 4], ['SupW_AmericaInfantryMissileDefender', [], 3]] },
      { id: 'sw_avenger_screen_m3', name: 'Island Air Defense Screen', clusterIndex: 7, tier: 'medium', islandOnly: true, pos: { x: 698, y: 2478 }, weaknesses: ['anti_light_vehicle', 'anti_air'], groups: [['SupW_AmericaTankAvenger', [], 3], ['SupW_AmericaInfantryMissileDefender', [], 4]] },
      { id: 'sw_tomahawk_picket_m4', name: 'Coastal Siege Picket', clusterIndex: 8, tier: 'medium', mainlandOnly: true, pos: { x: 1978, y: 618 }, weaknesses: ['anti_light_vehicle'], groups: [['SupW_AmericaVehicleTomahawk', [], 3], ['SupW_AmericaVehicleHumvee', [], 3]] },
      { id: 'sw_raptor_avenger_h3', name: 'Island Strike & Avenger Wing', clusterIndex: 9, tier: 'hard', islandOnly: true, pos: { x: 878, y: 2258 }, weaknesses: ['anti_air', 'anti_tank'], groups: [['SupW_AmericaJetRaptor', [], 4], ['SupW_AmericaTankAvenger', [], 3]] },
    ],
  },
  {
    mapId: 'GC_TankGeneral', mapKey: 'tank', mapSlot: 3, prefRe: /^Tank_/i, exclusionThreshold: 580.0,
    camps: [
      { id: 'rocket_tank_hold_medium', name: 'Rocket Tank Screen', clusterIndex: 0, tier: 'medium', pos: { x: 1381, y: 791 }, weaknesses: ['anti_rocket_infantry', 'anti_tank'], groups: [['Tank_ChinaInfantryTankHunter', [], 4], ['Tank_ChinaTankBattleMaster', [], 4]] },
      { id: 'tank_emperor_helix_hard', name: 'Emperor Helix Guard', clusterIndex: 1, tier: 'hard', pos: { x: 2000, y: 2100 }, weaknesses: ['anti_elite', 'anti_air'], groups: [['Tank_ChinaTankEmperor', [], 4], ['Tank_ChinaVehicleHelix', [], 4]] },
      { id: 'tank_red_guard_easy', name: 'Red Guard Outpost', clusterIndex: 2, tier: 'easy', pos: { x: 820, y: 1360 }, weaknesses: ['anti_rifle_infantry'], groups: [['Tank_ChinaInfantryRedguard', [], 8]] },
      { id: 'tank_th_screen_e2', name: 'Tank Hunter Flank Post', clusterIndex: 3, tier: 'easy', pos: { x: 1051, y: 2011 }, weaknesses: ['anti_rocket_infantry'], groups: [['Tank_ChinaInfantryTankHunter', [], 6]] },
      { id: 'tank_dragon_napalm_m2', name: 'Gattling & BattleMaster Screen', clusterIndex: 4, tier: 'medium', pos: { x: 2051, y: 1291 }, weaknesses: ['anti_tank', 'anti_light_vehicle'], groups: [['Tank_ChinaTankGattling', [], 3], ['Tank_ChinaTankBattleMaster', [], 3]] },
      { id: 'tank_emperor_gattling_h2', name: 'Emperor Heavy Spearhead', clusterIndex: 5, tier: 'hard', pos: { x: 2851, y: 1451 }, weaknesses: ['anti_elite', 'anti_tank'], groups: [['Tank_ChinaTankEmperor', [], 4], ['Tank_ChinaTankBattleMaster', [], 4]] },
      { id: 'tank_redguard_patrol_e3', name: 'Western Red Guard Patrol', clusterIndex: 6, tier: 'easy', pos: { x: 331, y: 2011 }, weaknesses: ['anti_rifle_infantry'], groups: [['Tank_ChinaInfantryRedguard', [], 6]] },
      { id: 'tank_th_ambush_e4', name: 'Canyon Tank Hunter Ambush', clusterIndex: 7, tier: 'easy', pos: { x: 171, y: 1331 }, weaknesses: ['anti_rocket_infantry'], groups: [['Tank_ChinaInfantryTankHunter', [], 5], ['Tank_ChinaInfantryRedguard', [], 2]] },
      { id: 'tank_battlemaster_column_m3', name: 'BattleMaster Reserve Column', clusterIndex: 8, tier: 'medium', pos: { x: 3371, y: 1051 }, weaknesses: ['anti_tank'], groups: [['Tank_ChinaTankBattleMaster', [], 6]] },
      { id: 'tank_gattling_armor_m4', name: 'Gattling Escort Division', clusterIndex: 9, tier: 'medium', pos: { x: 1531, y: 171 }, weaknesses: ['anti_light_vehicle', 'anti_tank'], groups: [['Tank_ChinaTankGattling', [], 4], ['Tank_ChinaTankBattleMaster', [], 3]] },
      { id: 'tank_autoloader_helix_h3', name: 'Autoloader & Helix Reserve', clusterIndex: 10, tier: 'hard', pos: { x: 3051, y: 131 }, weaknesses: ['anti_tank', 'anti_air'], groups: [['Tank_ChinaTankBattleMaster', ['Tank_Upgrade_ChinaTankAutoLoader'], 5], ['Tank_ChinaVehicleHelix', [], 3]] },
      { id: 'tank_emperor_dragon_h4', name: 'Emperor & Black Napalm Guard', clusterIndex: 11, tier: 'hard', pos: { x: 3851, y: 171 }, weaknesses: ['anti_elite', 'anti_tank'], groups: [['Tank_ChinaTankEmperor', [], 4], ['Tank_ChinaTankDragon', ['Upgrade_ChinaBlackNapalm'], 4]] },
    ],
  },
  {
    mapId: 'GC_NukeGeneral', mapKey: 'nuke', mapSlot: 4, prefRe: /^Nuke_/i, exclusionThreshold: 500.0,
    camps: [
      { id: 'nk_redguard_post_e1', name: 'Red Guard Forward Post', clusterIndex: 0, tier: 'easy', pos: { x: 1291, y: 611 }, weaknesses: ['anti_rifle_infantry'], groups: [['ChinaInfantryRedguard', [], 8]] },
      { id: 'nk_th_patrol_e2', name: 'Tank Hunter Recon Post', clusterIndex: 1, tier: 'easy', pos: { x: 811, y: 1171 }, weaknesses: ['anti_rocket_infantry'], groups: [['ChinaInfantryTankHunter', [], 6]] },
      { id: 'nk_battlemaster_m1', name: 'Isotope BattleMaster Squadron', clusterIndex: 2, tier: 'medium', pos: { x: 1891, y: 1851 }, weaknesses: ['anti_tank'], groups: [['Nuke_ChinaTankBattleMaster', [], 6]] },
      { id: 'nk_th_dragon_m2', name: 'Tank Hunter & Gattling Hold', clusterIndex: 3, tier: 'medium', pos: { x: 411, y: 2291 }, weaknesses: ['anti_rocket_infantry', 'anti_light_vehicle'], groups: [['ChinaInfantryTankHunter', [], 4], ['Nuke_ChinaTankGattling', [], 4]] },
      { id: 'nk_overlord_helix_h1', name: 'Nuclear Overlord & Helix Wing', clusterIndex: 4, tier: 'hard', pos: { x: 1491, y: 2771 }, weaknesses: ['anti_elite', 'anti_air'], groups: [['Nuke_ChinaTankOverlord', ['Upgrade_ChinaOverlordPropagandaTower'], 4], ['ChinaVehicleHelix', [], 3]] },
      { id: 'nk_nukecannon_guard_h2', name: 'Nuke Cannon Battery Guard', clusterIndex: 5, tier: 'hard', pos: { x: 1411, y: 2171 }, weaknesses: ['anti_elite', 'anti_tank'], groups: [['ChinaVehicleNukeLauncher', [], 3], ['Nuke_ChinaTankOverlord', ['Upgrade_ChinaOverlordPropagandaTower'], 3]] },
      { id: 'nk_redguard_flank_e3', name: 'Perimeter Red Guard Flank', clusterIndex: 6, tier: 'easy', pos: { x: 1091, y: 1691 }, weaknesses: ['anti_rifle_infantry'], groups: [['Nuke_ChinaInfantryRedguard', [], 6]] },
      { id: 'nk_th_outpost_e4', name: 'Nuclear Tank Hunter Outpost', clusterIndex: 7, tier: 'easy', pos: { x: 131, y: 1131 }, weaknesses: ['anti_rocket_infantry'], groups: [['Nuke_ChinaInfantryTankHunter', [], 5], ['Nuke_ChinaInfantryRedguard', [], 2]] },
      { id: 'nk_gattling_bm_m3', name: 'Gattling & BattleMaster Screen', clusterIndex: 8, tier: 'medium', pos: { x: 1571, y: 1211 }, weaknesses: ['anti_light_vehicle', 'anti_tank'], groups: [['Nuke_ChinaTankGattling', [], 4], ['Nuke_ChinaTankBattleMaster', [], 3]] },
      { id: 'nk_mig_screen_m4', name: 'Tactical MiG Interceptor Wing', clusterIndex: 9, tier: 'medium', pos: { x: 931, y: 2451 }, weaknesses: ['anti_air', 'anti_tank'], groups: [['Nuke_ChinaJetMIG', [], 4], ['Nuke_ChinaTankBattleMaster', [], 3]] },
      { id: 'nk_overlord_dragon_h3', name: 'Nuclear Overlord & Napalm Guard', clusterIndex: 10, tier: 'hard', pos: { x: 1851, y: 611 }, weaknesses: ['anti_elite', 'anti_tank'], groups: [['Nuke_ChinaTankOverlord', ['Upgrade_ChinaOverlordPropagandaTower'], 4], ['Nuke_ChinaTankDragon', ['Upgrade_ChinaBlackNapalm'], 4]] },
      { id: 'nk_nuke_helix_h4', name: 'Nuke Artillery & Helix Reserve', clusterIndex: 11, tier: 'hard', pos: { x: 2331, y: 1171 }, weaknesses: ['anti_elite', 'anti_air'], groups: [['Nuke_ChinaVehicleNukeLauncher', [], 3], ['Nuke_ChinaVehicleHelix', [], 4]] },
    ],
  },
  {
    mapId: 'GC_Stealth', mapKey: 'stealth', mapSlot: 5, prefRe: /^(Slth_|GC_Slth_)/i, exclusionThreshold: 340.0,
    camps: [
      { id: 'st_rebel_ambush_e1', name: 'Rebel Lookout Cell', clusterIndex: 0, tier: 'easy', pos: { x: 1815, y: 1095 }, weaknesses: ['anti_rifle_infantry'], groups: [['GLAInfantryRebel', [], 8]] },
      { id: 'st_rpg_raid_e2', name: 'RPG Trooper Cell', clusterIndex: 1, tier: 'easy', pos: { x: 2265, y: 1365 }, weaknesses: ['anti_rocket_infantry'], groups: [['GLAInfantryTunnelDefender', [], 6]] },
      { id: 'st_quad_rpg_m1', name: 'Marauder & RPG Ambush', clusterIndex: 2, tier: 'medium', pos: { x: 1335, y: 1845 }, weaknesses: ['anti_tank', 'anti_rocket_infantry'], groups: [['Slth_GLATankMarauder', [], 4], ['GLAInfantryTunnelDefender', [], 4]] },
      { id: 'st_combat_bike_m2', name: 'Outrider Bike Squadron', clusterIndex: 3, tier: 'medium', pos: { x: 1095, y: 465 }, weaknesses: ['anti_light_vehicle'], groups: [['GLAVehicleCombatBike', [], 6]] },
      { id: 'st_buggy_quad_h1', name: 'Rocket Buggy Strike Cell', clusterIndex: 4, tier: 'hard', pos: { x: 1875, y: 1545 }, weaknesses: ['anti_light_vehicle', 'anti_rocket_infantry'], groups: [['GLAVehicleRocketBuggy', [], 4], ['GLAVehicleQuadCannon', [], 4]] },
      { id: 'st_mob_ak47_h2', name: 'Armed Insurgent Uprising', clusterIndex: 5, tier: 'hard', pos: { x: 795, y: 135 }, weaknesses: ['anti_rifle_infantry', 'anti_light_vehicle'], groups: [['Slth_GLAInfantryAngryMobNexus', ['Upgrade_GLAArmTheMob'], 4], ['GLAVehicleQuadCannon', [], 4]] },
      { id: 'st_rebel_cell_e3', name: 'Hidden Rebel Cell', clusterIndex: 6, tier: 'easy', pos: { x: 1755, y: 1875 }, weaknesses: ['anti_rifle_infantry'], groups: [['Slth_GLAInfantryRebel', [], 6]] },
      { id: 'st_rpg_cell_e4', name: 'Tunnel Defender Outpost', clusterIndex: 7, tier: 'easy', pos: { x: 1575, y: 1515 }, weaknesses: ['anti_rocket_infantry'], groups: [['Slth_GLAInfantryTunnelDefender', [], 4], ['Slth_GLAInfantryRebel', [], 3]] },
      { id: 'st_scorpion_ambush_m3', name: 'Camouflaged Scorpion Pack', clusterIndex: 8, tier: 'medium', pos: { x: 1245, y: 795 }, weaknesses: ['anti_tank'], groups: [['Slth_GLATankScorpion', [], 6]] },
      { id: 'st_technical_bike_m4', name: 'Technical & Bike Raiders', clusterIndex: 9, tier: 'medium', pos: { x: 1605, y: 855 }, weaknesses: ['anti_light_vehicle'], groups: [['Slth_GLAVehicleTechnical', [], 4], ['Slth_GLAVehicleCombatBike', [], 4]] },
      { id: 'st_marauder_quad_h3', name: 'Marauder & Quad Bastion', clusterIndex: 10, tier: 'hard', pos: { x: 1395, y: 1155 }, weaknesses: ['anti_tank', 'anti_light_vehicle'], groups: [['Slth_GLATankMarauder', [], 4], ['Slth_GLAVehicleQuadCannon', [], 4]] },
      { id: 'st_bus_scud_h4', name: 'Battle Bus & SCUD Battery', clusterIndex: 11, tier: 'hard', pos: { x: 1095, y: 195 }, weaknesses: ['anti_elite', 'anti_light_vehicle'], groups: [['Slth_GLAVehicleBattleBus', [], 4], ['Slth_GLAVehicleScudLauncher', [], 3]] },
    ],
  },
  {
    mapId: 'GC_ChemGeneral', mapKey: 'toxin', mapSlot: 6, prefRe: /^Chem_/i, exclusionThreshold: 340.0,
    camps: [
      { id: 'tx_rpg_picket_e2', name: 'Toxin RPG Picket', clusterIndex: 0, tier: 'easy', pos: { x: 1251, y: 491 }, weaknesses: ['anti_rocket_infantry'], groups: [['Chem_GLAInfantryTunnelDefender', [], 6]] },
      { id: 'tx_rebel_patrol_e1', name: 'Toxin Tunnel Crossing', clusterIndex: 1, tier: 'easy', pos: { x: 1291, y: 891 }, weaknesses: ['anti_rocket_infantry'], groups: [['Chem_GLAInfantryTunnelDefender', [], 7]] },
      { id: 'tx_scorpion_rocket_m1', name: 'Scorpion Rocket Pack', clusterIndex: 2, tier: 'medium', pos: { x: 1771, y: 611 }, weaknesses: ['anti_tank', 'anti_light_vehicle'], groups: [['Chem_GLATankScorpion', ['Upgrade_GLAScorpionRocket'], 6]] },
      { id: 'tx_quad_rpg_m2', name: 'Riverbank Toxin & RPG Guard', clusterIndex: 3, tier: 'medium', pos: { x: 1691, y: 1051 }, weaknesses: ['anti_light_vehicle', 'anti_rocket_infantry'], groups: [['Chem_GLAVehicleToxinTruck', [], 4], ['Chem_GLAInfantryTunnelDefender', [], 4]] },
      { id: 'tx_marauder_anthrax_h1', name: 'Anthrax Marauder Column', clusterIndex: 4, tier: 'hard', pos: { x: 1331, y: 1811 }, weaknesses: ['anti_tank', 'anti_elite'], groups: [['GLATankMarauder', ['Upgrade_GLAToxinShells', 'Upgrade_GLAAnthraxBeta'], 5], ['GLAVehicleQuadCannon', [], 3]] },
      { id: 'tx_scud_battery_h2', name: 'SCUD Launcher Battery', clusterIndex: 5, tier: 'hard', pos: { x: 171, y: 2411 }, weaknesses: ['anti_light_vehicle', 'anti_tank'], groups: [['Chem_GLAVehicleScudLauncher', [], 4], ['GLATankMarauder', ['Upgrade_GLAToxinShells', 'Upgrade_GLAAnthraxBeta'], 3]] },
      { id: 'tx_rpg_outpost_e3', name: 'Forward Anthrax RPG Cell', clusterIndex: 6, tier: 'easy', pos: { x: 251, y: 1451 }, weaknesses: ['anti_rocket_infantry'], groups: [['Chem_GLAInfantryTunnelDefender', [], 5]] },
      { id: 'tx_rpg_reserve_e4', name: 'Canyon RPG Reserve', clusterIndex: 7, tier: 'easy', pos: { x: 1291, y: 131 }, weaknesses: ['anti_rocket_infantry'], groups: [['Chem_GLAInfantryTunnelDefender', [], 8]] },
      { id: 'tx_toxintruck_bike_m3', name: 'Toxin Tractor & Bike Column', clusterIndex: 8, tier: 'medium', pos: { x: 2251, y: 931 }, weaknesses: ['anti_light_vehicle'], groups: [['Chem_GLAVehicleToxinTruck', [], 4], ['Chem_GLAVehicleCombatBike', [], 4]] },
      { id: 'tx_rebel_scorpion_m4', name: 'Toxin Rebel & Scorpion Pack', clusterIndex: 9, tier: 'medium', pos: { x: 491, y: 1731 }, weaknesses: ['anti_rifle_infantry', 'anti_tank'], groups: [['Chem_GLAInfantryRebel', [], 4], ['Chem_GLATankScorpion', [], 4]] },
      { id: 'tx_bus_marauder_h3', name: 'Battle Bus & Anthrax Marauders', clusterIndex: 10, tier: 'hard', pos: { x: 371, y: 2051 }, weaknesses: ['anti_elite', 'anti_tank'], groups: [['Chem_GLAVehicleBattleBus', [], 4], ['Chem_GLATankMarauder', ['Upgrade_GLAToxinShells', 'Upgrade_GLAAnthraxBeta'], 4]] },
      { id: 'tx_mob_scud_h4', name: 'Armed Mob & SCUD Reserve', clusterIndex: 11, tier: 'hard', pos: { x: 1931, y: 251 }, weaknesses: ['anti_rifle_infantry', 'anti_light_vehicle'], groups: [['Chem_GLAInfantryAngryMobNexus', ['Upgrade_GLAArmTheMob'], 4], ['Chem_GLAVehicleScudLauncher', [], 3]] },
    ],
  },
  {
    mapId: 'GC_ChinaBoss', mapKey: 'boss', mapSlot: 7, prefRe: /^Boss_/i, exclusionThreshold: 0.0, disabled: true,
    camps: [],
    // Retired Boss camp identities stay reserved in `identityRegistry.camps` for monotonic AP LOCATION_NAME_TO_ID stability,
    // while `camps`, `authoredSource.clusters`, and `authoredSource.clusterAccessRules` omit Boss camps (0 active/candidate Boss camps).
    retiredIdentityCamps: [
      { id: 'bs_redguard_screen_e1', clusterIndex: 0, groups: [8] },
      { id: 'bs_th_patrol_e2', clusterIndex: 1, groups: [6] },
      { id: 'bs_paladin_column_m1', clusterIndex: 2, groups: [5] },
      { id: 'bs_inferno_gattling_m2', clusterIndex: 3, groups: [4, 4] },
      { id: 'bs_paladin_helix_h1', clusterIndex: 4, groups: [4, 4] },
      { id: 'bs_overlord_nuke_h2', clusterIndex: 5, groups: [4, 3] },
      { id: 'bs_redguard_vanguard_e3', clusterIndex: 6, groups: [6] },
      { id: 'bs_md_coalition_e4', clusterIndex: 7, groups: [5, 2] },
      { id: 'bs_avenger_gattling_m3', clusterIndex: 8, groups: [3, 4] },
      { id: 'bs_mig_battlemaster_m4', clusterIndex: 9, groups: [4, 3] },
      { id: 'bs_overlord_avenger_h3', clusterIndex: 10, groups: [4, 3] },
      { id: 'bs_emperor_tomahawk_h4', clusterIndex: 11, groups: [4, 3] },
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

function buildPassableGrid(mapData, sampler, width, height, step = 20) {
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
  return { step, gw, gh, passable, bridgePairs };
}

function runBfs(grid, startX, startY, blockCamps = [], blockRadius = 0) {
  const { step, gw, gh, passable } = grid;
  const reach = new Uint8Array(gw * gh);
  const sx = Math.max(0, Math.min(gw - 1, Math.round(startX / step)));
  const sy = Math.max(0, Math.min(gh - 1, Math.round(startY / step)));
  const q = new Int32Array(gw * gh);
  let head = 0, tail = 0;
  const seedRad = Math.max(2, Math.round(80 / step));
  for (let dy = -seedRad; dy <= seedRad; dy++) {
    for (let dx = -seedRad; dx <= seedRad; dx++) {
      const nx = sx + dx, ny = sy + dy;
      if (nx >= 0 && nx < gw && ny >= 0 && ny < gh && passable[ny * gw + nx]) {
        const ni = ny * gw + nx;
        if (!reach[ni]) { reach[ni] = 1; q[tail++] = ni; }
      }
    }
  }
  const r2 = blockRadius * blockRadius;
  const nCamps = blockCamps.length;
  while (head < tail) {
    const cur = q[head++];
    const cx = cur % gw, cy = (cur / gw) | 0;
    for (let dy = -1; dy <= 1; dy++) {
      const ny = cy + dy;
      if (ny < 0 || ny >= gh) continue;
      const row = ny * gw;
      const wy = ny * step;
      for (let dx = -1; dx <= 1; dx++) {
        if (!dx && !dy) continue;
        const nx = cx + dx;
        if (nx < 0 || nx >= gw) continue;
        const ni = row + nx;
        if (reach[ni] || !passable[ni]) continue;
        if (nCamps > 0) {
          const wx = nx * step;
          let blocked = false;
          for (let k = 0; k < nCamps; k++) {
            const ddx = wx - blockCamps[k].x, ddy = wy - blockCamps[k].y;
            if (ddx * ddx + ddy * ddy < r2) { blocked = true; break; }
          }
          if (blocked) continue;
        }
        reach[ni] = 1;
        q[tail++] = ni;
      }
    }
  }
  return reach;
}

function gridCanReach(grid, reach, tx, ty) {
  const { step, gw, gh } = grid;
  const gx = Math.round(tx / step), gy = Math.round(ty / step);
  const rad = Math.max(2, Math.round(80 / step));
  for (let dy = -rad; dy <= rad; dy++) {
    for (let dx = -rad; dx <= rad; dx++) {
      const nx = gx + dx, ny = gy + dy;
      if (nx >= 0 && nx < gw && ny >= 0 && ny < gh && reach[ny * gw + nx]) return true;
    }
  }
  return false;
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

function extractTechBuildings(spec, data, pStart, eRef, grid, baseReach) {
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

    const gx = Math.round(x / grid.step), gy = Math.round(y / grid.step);
    const isReachable = gx >= 0 && gx < grid.gw && gy >= 0 && gy < grid.gh && baseReach[gy * grid.gw + gx] === 1;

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

function verifyMapTechPathAudit(mapKey, orderedChosen, techPathAudit, techBuildings) {
  const byKey = new Map(techPathAudit.map(t => [t.key, t]));
  if (mapKey === 'boss') {
    if (orderedChosen.length !== 0) throw new Error(`boss must have 0 camps, got ${orderedChosen.length}`);
    if (techBuildings.length !== 9) throw new Error(`boss must keep all 9 Tech Buildings, got ${techBuildings.length}`);
    return;
  }
  if (mapKey === 'laser' || mapKey === 'tank' || mapKey === 'nuke') {
    if (!techPathAudit.every(t => t.free300)) {
      throw new Error(`${mapKey}: expected 100% of Tech Buildings FREE at ${PATH_BLOCK_R}u, got ${JSON.stringify(techPathAudit)}`);
    }
    return;
  }
  if (mapKey === 'air_force') {
    if (!byKey.get('b001')?.free300 || !byKey.get('b002')?.free300) {
      throw new Error(`air_force: b001-b002 must be FREE, got ${JSON.stringify(techPathAudit)}`);
    }
    if (!techPathAudit.every(t => t.noH300)) {
      throw new Error(`air_force: expected 0 Hard blockers across b001-b007, got ${JSON.stringify(techPathAudit)}`);
    }
    return;
  }
  if (mapKey === 'stealth') {
    if (!techPathAudit.every(t => t.noH300)) {
      throw new Error(`stealth: expected 0 Hard blockers across all 5 hold Tech Buildings, got ${JSON.stringify(techPathAudit)}`);
    }
    if (!byKey.get('b001')?.free300) {
      throw new Error(`stealth: b001 must be 100% FREE, got ${JSON.stringify(byKey.get('b001'))}`);
    }
    if (!byKey.get('b002')?.noMH300 || !byKey.get('b003')?.noMH300) {
      throw new Error(`stealth: b002-b003 must have 0 Med/Hard blockers, got ${JSON.stringify(techPathAudit)}`);
    }
    for (const c of orderedChosen) {
      const minTech = Math.min(...techBuildings.map(t => Math.hypot(c.x - t.x, c.y - t.y)));
      if (minTech < 508) {
        throw new Error(`stealth: ${c.cluster_id} radial tech clearance ${minTech.toFixed(1)}u < 508u`);
      }
    }
    return;
  }
  if (mapKey === 'toxin') {
    for (const k of ['b001', 'b003', 'b004', 'b005', 'b006', 'b007']) {
      if (!byKey.get(k)?.free300) {
        throw new Error(`toxin: expected ${k} to be 100% FREE, got ${JSON.stringify(byKey.get(k))}`);
      }
    }
    if (!byKey.get('b002')?.noH300) {
      throw new Error(`toxin: expected b002 to have 0 Hard blockers, got ${JSON.stringify(byKey.get('b002'))}`);
    }
    return;
  }
  if (mapKey === 'superweapon') {
    if (!byKey.get('b003')?.free300 || !byKey.get('b004')?.free300) {
      throw new Error(`superweapon: b003-b004 must be 100% FREE, got ${JSON.stringify(techPathAudit)}`);
    }
    if (!byKey.get('b002')?.noMH300) {
      throw new Error(`superweapon: b002 must have 0 Med/Hard blockers, got ${JSON.stringify(byKey.get('b002'))}`);
    }
  }
}

fs.mkdirSync(OUT_DIR, { recursive: true });
const editorCollection = { version: 1, maps: {} };
const placementSummary = [];
const techByMap = {};
const campBundleMeta = {};
const retiredRegistryByMap = {};

for (const spec of MAP_SPECS) {
  const mapFile = path.join(EDITOR_ROOT, 'public/maps', `${spec.mapId}.map`);
  const map = await cli.readMap(mapFile);
  const data = map.data;
  const sampler = new HeightSampler(data.heightMap);
  const hm = data.heightMap;
  const bits = data.blendTile.passability;
  const width = (hm.width - hm.borderSize * 2 - 1) * 10;
  const height = (hm.height - hm.borderSize * 2 - 1) * 10;
  const inBounds = (x, y) => x >= 0 && y >= 0 && x <= width && y <= height;

  const { playerStarts, enemyCCs } = findBaseZones(data.objects, data.buildList);
  const pStart = playerStarts[0] ?? { x: 500, y: 500 };
  const enemyBuilds = data.buildList.filter(b => b.owner !== 0);
  const eRef = [...enemyCCs, ...enemyBuilds];

  const objStructs = data.objects.filter(o => inBounds(o.x, o.y) && spec.prefRe.test(o.name));
  const buildStructs = data.buildList.filter(b => b.owner !== 0 && inBounds(b.x, b.y));
  const defBuildings = dedupePts([
    ...objStructs.filter(o => DEF_RE.test(o.name)).map(o => ({ x: o.x, y: o.y, name: o.name })),
    ...buildStructs.filter(b => DEF_RE.test(b.templateName)).map(b => ({ x: b.x, y: b.y, name: b.templateName })),
  ]);
  const coreBuildings = dedupePts([
    ...objStructs.filter(o => CORE_RE.test(o.name)).map(o => ({ x: o.x, y: o.y, name: o.name })),
    ...buildStructs.filter(b => CORE_RE.test(b.templateName)).map(b => ({ x: b.x, y: b.y, name: b.templateName })),
  ]);

  const grid = buildPassableGrid(data, sampler, width, height, 20);
  const baseReach = runBfs(grid, pStart.x, pStart.y);
  techByMap[spec.mapKey] = extractTechBuildings(spec, data, pStart, eRef, grid, baseReach);
  retiredRegistryByMap[spec.mapKey] = spec.retiredIdentityCamps || [];

  if (spec.disabled) {
    const emptyState = { version: 1, map_id: spec.mapId, clusters: [] };
    editorCollection.maps[spec.mapId] = emptyState;
    fs.writeFileSync(path.join(OUT_DIR, `clusters_${spec.mapId}.json`), JSON.stringify(emptyState, null, 2) + '\n', 'utf8');
    const techPathAudit = techByMap[spec.mapKey].map(tb => ({
      key: tb.buildingKey,
      tier: tb.safetyTier,
      label: tb.label,
      free300: true,
      noMH300: true,
      noH300: true,
    }));
    verifyMapTechPathAudit(spec.mapKey, [], techPathAudit, techByMap[spec.mapKey]);
    campBundleMeta[spec.mapKey] = {
      mapKey: spec.mapKey,
      mapSlot: spec.mapSlot,
      disabled: true,
      exclusionThreshold: 0,
      camps: [],
      retiredIdentityCamps: retiredRegistryByMap[spec.mapKey],
    };
    placementSummary.push({
      mapId: spec.mapId,
      mapKey: spec.mapKey,
      disabled: true,
      campCount: 0,
      tierCounts: { easy: 0, medium: 0, hard: 0 },
      exclusionThreshold: 0,
      exclusionPairCount: 0,
      exclusionPairs: [],
      techBuildingCount: techByMap[spec.mapKey].length,
      techPathAudit,
      rootCount: 0,
      errorCount: 0,
      warningCount: 0,
      warnings: [],
      camps: [],
    });
    continue;
  }

  const placementObjs = data.objects.filter(isPlacementObject);
  const solidObjs = placementObjs.filter(o =>
    !/^(Tree|Shrub|Bush|Grass|Decal|Word|Circle|Ambient|Prop|Scorch|GreekRuin|.*Crate)/i.test(o.name) &&
    !/(Vehicle|Infantry|Jet|Comanche|SpyDrone|Pilot|Dozer|Worker)/i.test(o.name)
  );

  function countSlots(cx, cy, h0) {
    let good = 0, quadMask = 0;
    for (let dy = -115; dy <= 115; dy += 25) {
      for (let dx = -115; dx <= 115; dx += 25) {
        if (dx * dx + dy * dy > SPAWN_RADIUS * SPAWN_RADIUS) continue;
        const px = cx + dx, py = cy + dy;
        const pz = sampler.getHeight(px, py);
        if (Math.abs(pz - h0) > 15.0) continue;
        if (cliffCell(px, py, hm, bits) === true) continue;
        const pw = waterHeightAt(px, py, data.polygonTriggers);
        if (pw !== null && pz <= pw) continue;
        if (solidObjs.some(o => Math.hypot(o.x - px, o.y - py) < 38)) continue;
        good++;
        quadMask |= 1 << ((dx >= 0 ? 1 : 0) | (dy >= 0 ? 2 : 0));
      }
    }
    const q = ((quadMask & 1) ? 1 : 0) + ((quadMask & 2) ? 1 : 0) + ((quadMask & 4) ? 1 : 0) + ((quadMask & 8) ? 1 : 0);
    return { good, q };
  }

  const swNwReach = spec.mapKey === 'superweapon'
    ? runBfs(grid, SW_SNEAK_ZONES[0].x, SW_SNEAK_ZONES[0].y)
    : null;

  if (spec.mapKey === 'superweapon') {
    const nwZone = SW_SNEAK_ZONES[0];
    const minPatriotDist = Math.min(...defBuildings.map(d => Math.hypot(nwZone.x - d.x, nwZone.y - d.y)));
    if (minPatriotDist < 350) {
      throw new Error(`superweapon: NW GLA Sneak Safe Zone Patriot clearance ${minPatriotDist.toFixed(1)}u < 350u`);
    }
    if (waterSampleCount(nwZone.x, nwZone.y, 100, (px, py) => sampler.getHeight(px, py), data.polygonTriggers) > 0) {
      throw new Error('superweapon: NW GLA Sneak Safe Zone overlaps water within 100u landing footprint');
    }
  }

  const orderedChosen = spec.camps.map(c => {
    const x = Math.round(c.pos.x);
    const y = Math.round(c.pos.y);
    const dp = Math.hypot(x - pStart.x, y - pStart.y);
    if (dp < 750) {
      throw new Error(`${spec.mapKey}:${c.id} violates 750u Player Start clearance (${dp.toFixed(1)}u)`);
    }
    if (waterSampleCount(x, y, SPAWN_RADIUS + 2, (px, py) => sampler.getHeight(px, py), data.polygonTriggers) > 0) {
      throw new Error(`${spec.mapKey}:${c.id} overlaps water within ${SPAWN_RADIUS + 2}u`);
    }
    if (cliffCell(x, y, hm, bits) === true) {
      throw new Error(`${spec.mapKey}:${c.id} sits on a cliff cell`);
    }
    const isFixedAuthoredTank = spec.mapKey === 'tank' && c.clusterIndex <= 2;
    if (!isFixedAuthoredTank) {
      const h0 = sampler.getHeight(x, y);
      for (let i = 0; i < 8; i++) {
        const a = (i * Math.PI) / 4;
        const x28 = x + Math.cos(a) * 28, y28 = y + Math.sin(a) * 28;
        if (cliffCell(x28, y28, hm, bits) === true || Math.abs(sampler.getHeight(x28, y28) - h0) > 6.0) {
          throw new Error(`${spec.mapKey}:${c.id} center 28u flatness check failed`);
        }
      }
      const slots = countSlots(x, y, h0);
      if (slots.good < 16 || slots.q < 3) {
        throw new Error(`${spec.mapKey}:${c.id} insufficient buildable spawn slots (${JSON.stringify(slots)})`);
      }
    }

    if (spec.mapKey === 'superweapon') {
      if (c.mainlandOnly) {
        if (y > 1340) throw new Error(`superweapon:${c.id} marked mainlandOnly but y=${y} > 1340`);
        if (c.islandOnly) throw new Error(`superweapon:${c.id} cannot set both mainlandOnly and islandOnly`);
      } else if (c.islandOnly) {
        if (!(x < 1150 && y > 1850)) {
          throw new Error(`superweapon:${c.id} off-island camp must sit on NW island (0 Central/NE camps allowed), got (${x},${y})`);
        }
        const dSneak = Math.hypot(x - SW_SNEAK_ZONES[0].x, y - SW_SNEAK_ZONES[0].y);
        if (dSneak < SW_SNEAK_ZONES[0].campClear) {
          throw new Error(`superweapon:${c.id} violates NW GLA Sneak Safe Zone clearance (${dSneak.toFixed(1)}u < ${SW_SNEAK_ZONES[0].campClear}u)`);
        }
        if (!gridCanReach(grid, swNwReach, x, y)) {
          throw new Error(`superweapon:${c.id} is not ground-reachable from NW GLA Sneak Attack Safe Zone`);
        }
      } else {
        throw new Error(`superweapon:${c.id} must declare mainlandOnly or islandOnly`);
      }
    }

    if (c.tier === 'easy') {
      if (!gridCanReach(grid, baseReach, x, y)) {
        throw new Error(`${spec.mapKey}:${c.id} Easy camp is not ground-reachable from Player Start`);
      }
    }

    const unitCount = c.groups.reduce((s, g) => s + g[2], 0);
    return {
      cluster_id: c.id,
      name: c.name,
      tier: c.tier,
      x,
      y,
      waypoint_name: '',
      num_units: unitCount,
      spread: SPREAD,
      defend_radius: DEFEND,
      chase_radius: CHASE,
      center_reserved_radius: 0,
      notes: isFixedAuthoredTank ? 'Preserved authored Tank placement (v3 radii)' : `Terrain & corridor-audited v3 ${c.tier} candidate`,
    };
  });

  for (let i = 0; i < orderedChosen.length; i++) {
    for (let j = i + 1; j < orderedChosen.length; j++) {
      if (checkOverlap(orderedChosen[i], orderedChosen[j])) {
        throw new Error(`${spec.mapKey}: spawn overlap between ${orderedChosen[i].cluster_id} and ${orderedChosen[j].cluster_id}`);
      }
    }
  }

  // Compute symmetric excludesClusterIds for any same-map pair with center distance < exclusionThreshold
  const thresholdUsed = spec.exclusionThreshold;
  const conflictMap = new Map(orderedChosen.map(c => [c.cluster_id, new Set()]));
  for (let i = 0; i < orderedChosen.length; i++) {
    for (let j = i + 1; j < orderedChosen.length; j++) {
      const a = orderedChosen[i], b = orderedChosen[j];
      const dist = Math.hypot(a.x - b.x, a.y - b.y);
      if (dist < thresholdUsed) {
        conflictMap.get(a.cluster_id).add(b.cluster_id);
        conflictMap.get(b.cluster_id).add(a.cluster_id);
      }
    }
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
  // Note: editor BaseZones uses PLAYER_START_RADIUS=450 (so chase_radius 385 + 450 = 835 > 750u v3 player-start ring,
  // while defend_radius 285 + 450 = 735 < 750u never enters the 450u base zone). Reject all spawn/bounds/overlap/CC/water errors!
  const hardViolations = issues.filter(i =>
    (i.severity === 'error' && i.code !== 'player_start_chase') || i.code === 'water_samples'
  );
  if (hardViolations.length > 0) {
    throw new Error(`Placement validation violations on ${spec.mapId}: ${JSON.stringify(hardViolations)}`);
  }

  const rFree = runBfs(grid, pStart.x, pStart.y, orderedChosen, PATH_BLOCK_R);
  const rNoMH = runBfs(grid, pStart.x, pStart.y, orderedChosen.filter(c => c.tier !== 'easy'), PATH_BLOCK_R);
  const rNoH = runBfs(grid, pStart.x, pStart.y, orderedChosen.filter(c => c.tier === 'hard'), PATH_BLOCK_R);
  const techPathAudit = techByMap[spec.mapKey].map(tb => ({
    key: tb.buildingKey,
    tier: tb.safetyTier,
    label: tb.label,
    free300: gridCanReach(grid, rFree, tb.x, tb.y),
    noMH300: gridCanReach(grid, rNoMH, tb.x, tb.y),
    noH300: gridCanReach(grid, rNoH, tb.x, tb.y),
  }));
  verifyMapTechPathAudit(spec.mapKey, orderedChosen, techPathAudit, techByMap[spec.mapKey]);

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

  const byId = new Map(orderedChosen.map(ch => [ch.cluster_id, ch]));
  campBundleMeta[spec.mapKey] = {
    mapKey: spec.mapKey,
    mapSlot: spec.mapSlot,
    disabled: false,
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
    retiredIdentityCamps: [],
  };

  const tierCounts = {
    easy: orderedChosen.filter(c => c.tier === 'easy').length,
    medium: orderedChosen.filter(c => c.tier === 'medium').length,
    hard: orderedChosen.filter(c => c.tier === 'hard').length,
  };
  const minTechDist = Math.round(Math.min(...orderedChosen.map(c =>
    Math.min(...techByMap[spec.mapKey].map(t => Math.hypot(c.x - t.x, c.y - t.y)))
  )));
  const minCoreDist = Math.round(Math.min(...orderedChosen.map(c =>
    coreBuildings.length ? Math.min(...coreBuildings.map(b => Math.hypot(c.x - b.x, c.y - b.y))) : 9999
  )));
  placementSummary.push({
    mapId: spec.mapId,
    mapKey: spec.mapKey,
    disabled: false,
    radii: { spread: SPREAD, spawnRadius: SPAWN_RADIUS, defend: DEFEND, chase: CHASE },
    campCount: orderedChosen.length,
    tierCounts,
    exclusionThreshold: thresholdUsed,
    exclusionPairCount: exclPairs.length,
    exclusionPairs: exclPairs,
    minTechDist,
    minCoreDist,
    sneakZones: spec.mapKey === 'superweapon' ? SW_SNEAK_ZONES : [],
    techBuildingCount: techByMap[spec.mapKey].length,
    techPathAudit,
    rootCount: orderedChosen.reduce((s, c) => s + c.num_units, 0),
    errorCount: hardViolations.length,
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
tpl_to_enemy_id.setdefault("Nuke_ChinaTankOverlord", "spawn_ChinaTankOverlordPropagandaTower")
tpl_to_enemy_id.setdefault("ChinaTankOverlord", "spawn_ChinaTankOverlordPropagandaTower")
fallback_enemy_id = src["enemySpawnableUnits"][0]["id"]

template_cluster = deepcopy(src["clusters"][0])
template_rule = deepcopy(src["clusterAccessRules"][0])
scaling_by_tier = b["combatProfile"]["scaling"]["gameDifficulty"]["medium"]
gate_by_tier = {"easy": ("none", "none"), "medium": ("mission_hold", "hold"), "hard": ("mission_win", "win")}

base_camps_by_id = {c["clusterId"]: c for c in b["camps"]}
base_src_by_id = {c["id"]: c for c in src["clusters"]}
base_rule_by_id = {c["clusterId"]: c for c in src["clusterAccessRules"]}

new_camps = []
for map_key, meta in payload["campBundleMeta"].items():
    for rspec in meta.get("retiredIdentityCamps", []):
        rcid = rspec["id"]
        rc_idx = int(rspec["clusterIndex"])
        r_roots = {}
        ru_idx = 1
        for g_num, cnt in enumerate(rspec["groups"], start=1):
            for n in range(1, int(cnt) + 1):
                r_roots[f"{rcid}_g{g_num}#{n}"] = ru_idx
                ru_idx += 1
        b["identityRegistry"]["camps"][rcid] = {"index": rc_idx, "mapKey": map_key, "roots": r_roots}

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
assert len(b["camps"]) == 82, f"Expected 82 candidate camps across 7 main maps, got {len(b['camps'])}"
assert not any(c["mapKey"] == "boss" for c in b["camps"]), "Boss must have 0 candidate camps!"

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

assert len(all_tech) == 46, f"Expected 46 Tech Buildings across 8 maps, got {len(all_tech)}"
assert sum(1 for tb in all_tech if tb["mapKey"] == "boss") == 9, "Boss must retain all 9 Tech Buildings!"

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

import re as _re, struct as _struct
_retail_ini = Path(r"C:\\Program Files (x86)\\Steam\\steamapps\\common\\Command & Conquer Generals - Zero Hour\\INIZH.big")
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
            _defined_objs.update(_re.findall(r"^\\s*(?:Object|ObjectReskin)\\s+([A-Za-z0-9_]+)\\b", _txt, _re.M))
for _p in (repo / "Data/INI").rglob("*.ini"):
    _defined_objs.update(_re.findall(r"^\\s*(?:Object|ObjectReskin)\\s+([A-Za-z0-9_]+)\\b", _p.read_text(errors="ignore"), _re.M))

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
