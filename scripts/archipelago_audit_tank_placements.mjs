// Source-only camp audit. No renderer, browser, native game, server or audio.
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { createHash } from 'node:crypto';
import { distanceToFootprint, cliffCell, sampledConnection, locallyStable } from './placement_audit_geometry.mjs';
import { nativeWaterHeight, roadEndpointOnly } from './easy_survey_geometry.mjs';

const [editor, mapFile, inputsFile, output] = process.argv.slice(2);
if (!editor || !mapFile || !inputsFile || !output || fs.existsSync(output)) throw Error('Expected editor, map, inputs and NEW output');
const digest = file => createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const inputs = JSON.parse(fs.readFileSync(inputsFile, 'utf8'));
const cli = await import(pathToFileURL(path.resolve(editor, 'scripts/cluster-tool.mjs')));
const { HeightSampler } = await import(pathToFileURL(path.resolve(editor, 'src/editor/HeightSampler.ts')));
const map = await cli.readMap(mapFile);
if (map.sha256 !== inputs.mapSha256 || map.map_id !== inputs.mapId) throw Error('Map identity differs from placement inputs');
for (const [file, hash] of Object.entries(inputs.inputHashes)) if (digest(file) !== hash) throw Error('Input changed: ' + file);
const sampler = new HeightSampler(map.data.heightMap);
const hm = map.data.heightMap, bits = map.data.blendTile.passability;
const width = (hm.width - 2 * hm.borderSize - 1) * 10, height = (hm.height - 2 * hm.borderSize - 1) * 10;
const triggers = map.data.polygonTriggers.map(t => ({ water: t.isWaterArea, river: t.isRiver,
  xs: t.points.map(p => p.x), ys: t.points.map(p => p.y), zs: t.points.map(p => p.z) }));
const objects = map.data.objects.filter(o => !roadEndpointOnly(o.flags) && !(o.flags & 0x30) && !/waypoint/i.test(o.name))
  .map(o => ({ ...o, source: 'map_object' }));
objects.push(...map.data.buildList.map(o => ({ ...o, name: o.templateName, source: o.initiallyBuilt ? 'built_structure' : 'planned_structure' })));
const obstacleCache = new Map();
const groundBlocked = (x, y) => {
  const key = `${x},${y}`;
  if (obstacleCache.has(key)) return obstacleCache.get(key);
  const blocked = x < 0 || y < 0 || x > width || y > height || cliffCell(x, y, hm, bits) !== false ||
    sampler.getHeight(x, y) <= nativeWaterHeight(x, y, triggers) ||
    objects.some(o => { const d = distanceToFootprint(x, y, o, inputs.geometry[o.name]?.fields); return d !== null && d < 28; });
  obstacleCache.set(key, blocked);
  return blocked;
};
function check(center) {
  const spawnRadius = center.spread * center.phaseZeroSpawnScalar;
  const radius = spawnRadius + 28;
  let wet = 0, cliffs = 0, unknownCliffs = 0, terrainDelta = 0;
  const z = sampler.getHeight(center.x, center.y);
  for (let dy = -radius; dy <= radius; dy += 10) for (let dx = -radius; dx <= radius; dx += 10) if (Math.hypot(dx, dy) <= radius) {
    const x = center.x + dx, y = center.y + dy, sample = sampler.getHeight(x, y);
    if (sample <= nativeWaterHeight(x, y, triggers)) wet++;
    const cliff = cliffCell(x, y, hm, bits); if (cliff === null) unknownCliffs++; else if (cliff) cliffs++;
    terrainDelta = Math.max(terrainDelta, Math.abs(sample - z));
  }
  const footprints = [], unknown = [], nearby = [];
  for (const o of objects) {
    const origin = Math.hypot(o.x - center.x, o.y - center.y);
    const distance = distanceToFootprint(center.x, center.y, o, inputs.geometry[o.name]?.fields);
    const item = { name: o.name, source: o.source, originDistance: origin, footprintDistance: distance };
    if (distance !== null && distance < radius) footprints.push(item);
    if (distance === null && origin < center.maxChaseRadius + 100) unknown.push(item);
    if (distance !== null && distance < center.maxChaseRadius) nearby.push(item);
  }
  const bridges = map.data.objects.filter(o => o.flags & 0x30).filter(o => Math.hypot(o.x - center.x, o.y - center.y) < center.maxChaseRadius + 100);
  const inBounds = center.x - radius >= 0 && center.y - radius >= 0 && center.x + radius <= width && center.y + radius <= height;
  const sampledGroundConnection = sampledConnection(inputs.playerStart, center, groundBlocked, width, height);
  const rootPlan = [];
  // Apply the native 6-unit terrain tolerance across a unit footprint, NOT across
  // the whole camp. A gentle slope or a few bad cells does not forbid a camp.
  for (let ring = 0; ring <= 4 && rootPlan.length < center.rootCount; ring++) {
    const samples = ring ? 24 : 1, r = spawnRadius * ring / 4;
    for (let i = 0; i < samples && rootPlan.length < center.rootCount; i++) {
      const a = i * Math.PI * 2 / samples, x = center.x + Math.cos(a) * r, y = center.y + Math.sin(a) * r;
      if (rootPlan.some(p => Math.hypot(p.x - x, p.y - y) < 54)) continue;
      if (locallyStable(x, y, 28, (px, py) => sampler.getHeight(px, py), groundBlocked)) rootPlan.push({ x, y });
    }
  }
  const sampledSpawnClear = inBounds && !unknownCliffs && rootPlan.length === center.rootCount;
  return { ...center, effectiveSpawnPlusBodyRadius: radius, inBounds, wetSamples: wet, cliffSamples: cliffs, unknownCliffSamples: unknownCliffs,
    maxSpawnHeightDelta: terrainDelta, overlappingFootprints: footprints, unresolvedNearbyObjects: unknown,
    chaseAreaObjects: nearby.sort((a, b) => a.footprintDistance - b.footprintDistance).slice(0, 12), bridgeEndpointCount: bridges.length,
    sampledGroundConnection, sampledSpawnClear, minimumBodyRadius: 28, rootPlan,
    status: !sampledSpawnClear || !sampledGroundConnection ? 'rejected_by_offline_checks' : 'needs_native_and_script_review',
    reviewed: false, nativePathfindingVerified: false };
}
const legacy = inputs.centers.map(check);
const easy = inputs.centers.find(c => c.tier === 'easy');
const baseline = { ...easy, id: 'TG_Easy_current_radius_review', spread: 225, defendRadius: 375, maxChaseRadius: 500,
  rootCount: 3, phaseZeroSpawnScalar: .70, source: 'separate_three_root_ingestion_review_not_authored_change' };
const baselineResult = check(baseline);
const medium = inputs.centers.find(c => c.id === 'TG_Medium');
const mediumIntegrationReview = check({ ...medium, id: 'rocket_tank_hold_medium_placement_review',
  spread: 225, defendRadius: 375, maxChaseRadius: 500, rootCount: 6, phaseZeroSpawnScalar: .70,
  source: 'saved_six_root_tank_camp_separate_ingestion_review' });
const proposals = [];
for (let dy = -500; dy <= 500; dy += 100) for (let dx = -500; dx <= 500; dx += 100) {
  const x = baseline.x + dx, y = baseline.y + dy;
  if (x < 200 || x > width - 200 || y < 200 || y > height - 200) continue;
  const candidate = check({ ...baseline, id: `tank_easy_proposal_${dx}_${dy}`, x, y, source: 'separate_local_search_proposal' });
  if (candidate.sampledSpawnClear && candidate.sampledGroundConnection) proposals.push(candidate);
}
proposals.sort((a, b) => a.unresolvedNearbyObjects.length - b.unresolvedNearbyObjects.length ||
  a.chaseAreaObjects.length - b.chaseAreaObjects.length || Math.hypot(a.x - easy.x, a.y - easy.y) - Math.hypot(b.x - easy.x, b.y - easy.y));
const result = { schemaVersion: 1, kind: 'generalsap_tank_placement_audit', inputHashes: { ...inputs.inputHashes,
  [path.resolve(inputsFile)]: digest(inputsFile), [path.resolve(mapFile)]: map.sha256,
  [path.resolve(process.argv[1])]: digest(process.argv[1]), [path.resolve('scripts/placement_audit_geometry.mjs')]: digest('scripts/placement_audit_geometry.mjs') },
  mapId: map.map_id, playerStart: inputs.playerStart, legacy, baselineResult, mediumIntegrationReview, proposals: proposals.slice(0, 3),
  settingsChanged: false, authoredPlacementsChanged: false, gameLaunched: false, nativePlacementApproved: false,
  limits: ['Primary INI footprints and authored cliff bits improve rejection checks, not complete native collision.',
    'Root plans use the native minimum 28-unit body and 54-unit separation; large-unit extents still need per-template runtime review.',
    'Flood fill checks only sampled static ground; unknown templates, crushable props, bridges and scripts may alter access.',
    'Legacy runtime fallback can move camps; no final runtime center is inferred from configuration.',
    'All proposals remain unreviewed; no camp tier/count/stat/radius was changed in authored data.'] };
for (const [file, hash] of Object.entries(result.inputHashes)) if (digest(file) !== hash) throw Error('Audit input changed: ' + file);
fs.mkdirSync(path.dirname(output), { recursive: true });
fs.writeFileSync(output, JSON.stringify(result, null, 2) + '\n', { flag: 'wx' });
console.log(JSON.stringify({ legacy: legacy.map(({ id, x, y, status }) => ({ id, x, y, status })),
  baselineStatus: baselineResult.status, proposals: result.proposals.map(({ id, x, y, status }) => ({ id, x, y, status })) }));
