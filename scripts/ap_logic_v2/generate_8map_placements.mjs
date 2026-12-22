#!/usr/bin/env node
/**
 * Generate terrain-audited, tactically placed 6-camp-per-map layouts across all 8 Challenge maps.
 * Preserves Tank's 3 established camps (c00, c01, c02) and places all remaining camps on dry,
 * low-slope, cliff-free, base-exclusion-safe terrain near expansion landmarks and approach routes.
 *
 * 100% console/CPU-only: no browser, no game launch, no server, no audio.
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, '../..');
const EDITOR_ROOT = path.join(REPO_ROOT, 'tools/cluster-editor');
const OUT_DIR = path.join(REPO_ROOT, 'build/archipelago/v2-8map-candidate-20261205');

const cli = await import(pathToFileURL(path.join(EDITOR_ROOT, 'scripts/cluster-tool.mjs')).href);
const { HeightSampler } = await import(pathToFileURL(path.join(EDITOR_ROOT, 'src/editor/HeightSampler.ts')).href);
const { waterSampleCount } = await import(pathToFileURL(path.join(EDITOR_ROOT, 'src/editor/WaterMath.ts')).href);
const { findBaseZones, intersectsZone } = await import(pathToFileURL(path.join(EDITOR_ROOT, 'src/editor/BaseZones.ts')).href);
const { validatePlacement, isPlacementObject } = await import(pathToFileURL(path.join(EDITOR_ROOT, 'src/editor/PlacementValidation.ts')).href);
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

// Camp definitions matching audit_50_seeds.py (total root count per camp)
const MAP_SPECS = [
  {
    mapId: 'GC_AirGeneral', mapKey: 'air_force',
    camps: [
      { id: 'af_ranger_patrol_e1', name: 'Air Force Ranger Patrol', tier: 'easy', num_units: 8 },
      { id: 'af_md_screen_e2', name: 'Missile Defender Screen', tier: 'easy', num_units: 6 },
      { id: 'af_md_humvee_m1', name: 'Missile & Humvee Picket', tier: 'medium', num_units: 9 },
      { id: 'af_comanche_flight_m2', name: 'Stealth Comanche Flight', tier: 'medium', num_units: 5 },
      { id: 'af_comanche_avenger_h1', name: 'Avenger Air Wing', tier: 'hard', num_units: 8 },
      { id: 'af_tomahawk_escort_h2', name: 'Tomahawk Escort Battery', tier: 'hard', num_units: 8 },
    ],
  },
  {
    mapId: 'GC_LaserGeneral', mapKey: 'laser',
    camps: [
      { id: 'lz_ranger_post_e1', name: 'Laser Perimeter Guard', tier: 'easy', num_units: 8 },
      { id: 'lz_md_recon_e2', name: 'Missile Defender Detachment', tier: 'easy', num_units: 6 },
      { id: 'lz_crusader_column_m1', name: 'Laser Tank Column', tier: 'medium', num_units: 6 },
      { id: 'lz_md_avenger_m2', name: 'Avenger Missile Screen', tier: 'medium', num_units: 8 },
      { id: 'lz_crusader_drone_h1', name: 'Armored Laser Vanguard', tier: 'hard', num_units: 8 },
      { id: 'lz_comanche_armor_h2', name: 'Comanche & Laser Armor', tier: 'hard', num_units: 8 },
    ],
  },
  {
    mapId: 'GC_SuperWeaponsGeneral', mapKey: 'superweapon',
    camps: [
      { id: 'sw_ranger_guard_e1', name: 'Perimeter Ranger Watch', tier: 'easy', num_units: 8, fixed: { x: 1600, y: 1200 } },
      { id: 'sw_md_checkpoint_e2', name: 'Missile Defender Post', tier: 'easy', num_units: 6, fixed: { x: 2100, y: 820 } },
      { id: 'sw_humvee_patrol_m1', name: 'Security Humvee Sweep', tier: 'medium', num_units: 6, fixed: { x: 2180, y: 260 } },
      { id: 'sw_comanche_screen_m2', name: 'Gunship Coastal Screen', tier: 'medium', num_units: 5 },
      { id: 'sw_tomahawk_battery_h1', name: 'Pathfinder & Tomahawk Ridge', tier: 'hard', num_units: 8 },
      { id: 'sw_burton_comanche_h2', name: 'Burton Special Ops Wing', tier: 'hard', num_units: 8 },
    ],
  },
  {
    mapId: 'GC_TankGeneral', mapKey: 'tank',
    camps: [
      { id: 'rocket_tank_hold_medium', name: 'Rocket Tank Screen', tier: 'medium', num_units: 8, fixed: { x: 1380.599839791881, y: 791.4448688937007 } },
      { id: 'tank_emperor_helix_hard', name: 'Emperor Helix Guard', tier: 'hard', num_units: 8, fixed: { x: 2000, y: 2100 } },
      { id: 'tank_red_guard_easy', name: 'Red Guard Outpost', tier: 'easy', num_units: 8, fixed: { x: 820, y: 1360 } },
      { id: 'tank_th_screen_e2', name: 'Tank Hunter Flank Post', tier: 'easy', num_units: 6 },
      { id: 'tank_dragon_napalm_m2', name: 'Black Napalm Dragon Detachment', tier: 'medium', num_units: 6 },
      { id: 'tank_emperor_gattling_h2', name: 'Emperor Heavy Spearhead', tier: 'hard', num_units: 8 },
    ],
  },
  {
    mapId: 'GC_NukeGeneral', mapKey: 'nuke',
    camps: [
      { id: 'nk_redguard_post_e1', name: 'Red Guard Forward Post', tier: 'easy', num_units: 8 },
      { id: 'nk_th_patrol_e2', name: 'Tank Hunter Recon Post', tier: 'easy', num_units: 6 },
      { id: 'nk_battlemaster_m1', name: 'Isotope BattleMaster Squadron', tier: 'medium', num_units: 6 },
      { id: 'nk_th_dragon_m2', name: 'Tank Hunter & Dragon Hold', tier: 'medium', num_units: 9 },
      { id: 'nk_overlord_helix_h1', name: 'Nuclear Overlord & Helix Wing', tier: 'hard', num_units: 7 },
      { id: 'nk_nukecannon_guard_h2', name: 'Nuke Cannon Battery Guard', tier: 'hard', num_units: 6 },
    ],
  },
  {
    mapId: 'GC_Stealth', mapKey: 'stealth',
    camps: [
      { id: 'st_rebel_ambush_e1', name: 'Rebel Lookout Cell', tier: 'easy', num_units: 8 },
      { id: 'st_rpg_raid_e2', name: 'RPG Trooper Cell', tier: 'easy', num_units: 6 },
      { id: 'st_quad_rpg_m1', name: 'Quad & RPG Ambush', tier: 'medium', num_units: 9 },
      { id: 'st_combat_bike_m2', name: 'Outrider Bike Squadron', tier: 'medium', num_units: 6 },
      { id: 'st_buggy_quad_h1', name: 'Rocket Buggy Strike Cell', tier: 'hard', num_units: 9 },
      { id: 'st_mob_ak47_h2', name: 'Armed Insurgent Uprising', tier: 'hard', num_units: 9 },
    ],
  },
  {
    mapId: 'GC_ChemGeneral', mapKey: 'toxin',
    camps: [
      { id: 'tx_rpg_picket_e2', name: 'Toxin RPG Picket', tier: 'easy', num_units: 6 },
      { id: 'tx_rebel_patrol_e1', name: 'Toxin Rebel Crossing', tier: 'easy', num_units: 8 },
      { id: 'tx_scorpion_rocket_m1', name: 'Scorpion Rocket Pack', tier: 'medium', num_units: 6 },
      { id: 'tx_quad_rpg_m2', name: 'Riverbank Quad & RPG Guard', tier: 'medium', num_units: 9 },
      { id: 'tx_marauder_anthrax_h1', name: 'Anthrax Marauder Column', tier: 'hard', num_units: 8 },
      { id: 'tx_scud_battery_h2', name: 'SCUD Launcher Battery', tier: 'hard', num_units: 7 },
    ],
  },
  {
    mapId: 'GC_ChinaBoss', mapKey: 'boss',
    camps: [
      { id: 'bs_redguard_screen_e1', name: 'Outer Garrison Patrol', tier: 'easy', num_units: 8 },
      { id: 'bs_th_patrol_e2', name: 'Coalition Tank Hunter Post', tier: 'easy', num_units: 6 },
      { id: 'bs_paladin_column_m1', name: 'Paladin Bridgehead Guard', tier: 'medium', num_units: 5 },
      { id: 'bs_inferno_gattling_m2', name: 'Inferno Fire Support Group', tier: 'medium', num_units: 8 },
      { id: 'bs_paladin_helix_h1', name: 'Helix & Paladin Bastion', tier: 'hard', num_units: 8 },
      { id: 'bs_overlord_nuke_h2', name: 'Citadel Overlord & Nuke Guard', tier: 'hard', num_units: 7 },
    ],
  },
];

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

  // Carve bridge corridors across rivers between paired bridge endpoints!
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

  // Also carve landmark object bridges (e.g. EuropeanLandmarkBridge)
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
  // Seed flood fill around player start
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

fs.mkdirSync(OUT_DIR, { recursive: true });
const editorCollection = { version: 1, maps: {} };
const placementSummary = [];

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
  const maxDist = Math.max(1200, Math.hypot(eCenter.x - pStart.x, eCenter.y - pStart.y));

  const reach = computeReachableGrid(data, sampler, width, height, pStart);

  // Landmarks: supply docks/piles, oil derricks, tech buildings, waypoints
  const landmarks = data.objects.filter(o =>
    /supply|derrick|refinery|hospital|repair|artillery|waypoint/i.test(o.name) &&
    Math.hypot(o.x - pStart.x, o.y - pStart.y) > 750
  );
  const placementObjs = data.objects.filter(isPlacementObject);

  // Build strict zero-buildList-overlap candidate pool first, then secondary pool, then dry plateau fallback
  const cleanBuildCandidates = [];
  const candidates = [];
  const fallbackCandidates = [];
  const margin = Math.ceil(SPAWN_RADIUS + 20);
  for (let y = margin; y <= height - margin; y += 40) {
    for (let x = margin; x <= width - margin; x += 40) {
      if (spec.mapId === 'GC_ChinaBoss' && x > 1900) continue;
      // Must be outside all base exclusion zones for both spawn AND chase!
      if (zones.some(z => intersectsZone(x, y, SPAWN_RADIUS + 5, z) || intersectsZone(x, y, CHASE + 5, z))) continue;

      // Must have zero wet samples in validatePlacement!
      if (waterSampleCount(x, y, SPAWN_RADIUS + 2, (px, py) => sampler.getHeight(px, py), data.polygonTriggers) > 0) continue;

      const h0 = sampler.getHeight(x, y);
      if (cliffCell(x, y, hm, bits) === true) continue;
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

      const gx = Math.round(x / reach.step), gy = Math.round(y / reach.step);
      const isGroundReachable = gx >= 0 && gx < reach.gw && gy >= 0 && gy < reach.gh && reach.reachable[gy * reach.gw + gx] === 1;

      let minBuildDist = Infinity;
      for (const b of data.buildList) {
        const d = Math.hypot(b.x - x, b.y - y);
        if (d < minBuildDist) minBuildDist = d;
      }
      if (minBuildDist < 165) continue;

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
        x, y, isGroundReachable, minBuildDist, objCount, landmarkDist,
        distFromPlayer, distToEnemy, prog, maxSlope, outerCliffs, borderClearance,
      };
      if (!innerCliff && maxSlope <= 0.195 && minBuildDist >= CHASE + 15) {
        cleanBuildCandidates.push(entry);
      } else if (!innerCliff && maxSlope <= 0.195 && minBuildDist >= SPAWN_RADIUS + 80) {
        candidates.push(entry);
      } else if (maxSlope <= 0.34) {
        fallbackCandidates.push(entry);
      }
    }
  }

  const chosen = [];
  // First add fixed camps (Tank c00, c01, c02)
  // Place Easy (near player) and Hard (near enemy stronghold) first, then Medium along the contested midline!
  const tierOrder = { easy: 0, hard: 1, medium: 2 };
  const orderedSpecs = [...spec.camps].sort((a, b) => (a.fixed ? -1 : b.fixed ? 1 : tierOrder[a.tier] - tierOrder[b.tier]));
  for (const c of orderedSpecs) {
    if (c.fixed) {
      chosen.push({
        cluster_id: c.id, name: c.name, tier: c.tier,
        x: c.fixed.x, y: c.fixed.y, waypoint_name: '',
        num_units: c.num_units, spread: SPREAD, defend_radius: DEFEND, chase_radius: CHASE,
        center_reserved_radius: 0, notes: spec.mapKey === 'tank' ? 'Preserved authored Tank placement' : 'Authored on-island placement',
      });
    }
  }

  // Target frontline progression bands (0 = player start, 0.5 = mid-map, 1.0 = enemy base)
  const tierTargets = { easy: [0.33, 0.40], medium: [0.47, 0.55], hard: [0.63, 0.72] };
  const tierSeen = { easy: 0, medium: 0, hard: 0 };

  for (const c of orderedSpecs) {
    if (c.fixed) {
      tierSeen[c.tier]++;
      continue;
    }
    const idxInTier = tierSeen[c.tier]++;
    const targetProg = tierTargets[c.tier][idxInTier % 2];

    // Score every non-overlapping candidate!
    let best = null;
    let bestScore = -Infinity;

    for (const pool of [cleanBuildCandidates, candidates, fallbackCandidates]) {
      for (const minSep of [520, 420, 330]) {
        for (const requireReachable of [true, false]) {
          if (c.tier === 'easy' && !requireReachable) continue;
          for (const cand of pool) {
          if (requireReachable && !cand.isGroundReachable) continue;
          if (chosen.some(o => Math.hypot(o.x - cand.x, o.y - cand.y) < minSep)) continue;
          // Double check checkOverlap strictly
          const probe = { x: cand.x, y: cand.y, spread: SPREAD };
          if (chosen.some(o => checkOverlap(probe, o))) continue;

          let score = 0;
          // 1. Frontline progression band match (Easy on player half, Medium at midline, Hard guarding enemy base approaches!)
          score -= Math.abs(cand.prog - targetProg) * 420;
          if (c.tier === 'easy' && cand.prog > 0.48) score -= (cand.prog - 0.48) * 900;
          if (c.tier === 'hard' && cand.prog < 0.52) score -= (0.52 - cand.prog) * 900;
          if (cand.borderClearance < 260) score -= (260 - cand.borderClearance) * 0.6;

          // 2. Strongly prefer zero buildList warnings (minBuildDist >= CHASE + 15)
          if (cand.minBuildDist >= CHASE + 15) score += 220;
          else score -= 350;

          // 3. Prefer open clearings with very few prop origins, zero outer cliffs, and flat slope
          score -= cand.objCount * 8;
          score -= cand.outerCliffs * 25;
          score -= cand.maxSlope * 100;

          // 4. Tactical landmark proximity (220..500 units from expansion supply/tech/road waypoint)
          if (cand.landmarkDist >= 180 && cand.landmarkDist <= 520) score += 35;

          // 5. Lateral spread from sibling camps of same tier so the 2 Easy / 2 Medium / 2 Hard flank different routes!
          for (const prev of chosen) {
            const ang1 = Math.atan2(prev.y - pStart.y, prev.x - pStart.x);
            const ang2 = Math.atan2(cand.y - pStart.y, cand.x - pStart.x);
            const dAng = Math.abs(Math.atan2(Math.sin(ang1 - ang2), Math.cos(ang1 - ang2)));
            if (prev.tier === c.tier) score += dAng * 45;
          }

          if (score > bestScore) {
            bestScore = score;
            best = cand;
          }
        }
          if (best) break;
        }
        if (best) break;
      }
      if (best) break;
    }

    if (!best) throw new Error(`Could not find valid terrain placement for ${spec.mapId}:${c.id}`);
    chosen.push({
      cluster_id: c.id, name: c.name, tier: c.tier,
      x: Math.round(best.x), y: Math.round(best.y), waypoint_name: '',
      num_units: c.num_units, spread: SPREAD, defend_radius: DEFEND, chase_radius: CHASE,
      center_reserved_radius: 0, notes: `Terrain-audited ${c.tier} candidate`,
    });
  }

  // Restore canonical spec.camps order (e1, e2, m1, m2, h1, h2; or Tank c00..c05)
  const byId = new Map(chosen.map(ch => [ch.cluster_id, ch]));
  const orderedChosen = spec.camps.map(sc => byId.get(sc.id));
  const mapState = { version: 1, map_id: spec.mapId, clusters: orderedChosen };
  const issues = validatePlacement(mapState, data);
  const errors = issues.filter(i => i.severity === 'error');
  if (errors.length > 0) {
    throw new Error(`Placement validation errors on ${spec.mapId}: ${JSON.stringify(errors)}`);
  }

  editorCollection.maps[spec.mapId] = mapState;
  const mapJsonPath = path.join(OUT_DIR, `clusters_${spec.mapId}.json`);
  fs.writeFileSync(mapJsonPath, JSON.stringify(mapState, null, 2) + '\n', 'utf8');

  placementSummary.push({
    mapId: spec.mapId,
    mapKey: spec.mapKey,
    campCount: chosen.length,
    rootCount: chosen.reduce((s, c) => s + c.num_units, 0),
    errorCount: errors.length,
    warningCount: issues.filter(i => i.severity === 'warning').length,
    warnings: issues.map(i => `${i.cluster_id}:${i.code}`),
    camps: orderedChosen.map(c => ({ id: c.cluster_id, tier: c.tier, x: Math.round(c.x), y: Math.round(c.y), units: c.num_units })),
  });
}

const allPath = path.join(OUT_DIR, 'cluster-editor-8maps.json');
fs.writeFileSync(allPath, JSON.stringify(editorCollection, null, 2) + '\n', 'utf8');
fs.writeFileSync(path.join(OUT_DIR, 'placement-audit-summary.json'), JSON.stringify(placementSummary, null, 2) + '\n', 'utf8');
console.log(JSON.stringify({ ok: true, mapsPlaced: placementSummary.length, totalCamps: 48, summary: placementSummary }, null, 2));
