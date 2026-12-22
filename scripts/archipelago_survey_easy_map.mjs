// Offline map parsing only. No browser, renderer, audio or native game imports.
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { createHash } from 'node:crypto';
import { nativeWaterHeight, roadEndpointOnly, staticallyClear } from './easy_survey_geometry.mjs';

const [editor, mapPath, output] = process.argv.slice(2);
if (!editor || !mapPath || !output || fs.existsSync(output)) throw Error('Need editor root, map path and a NEW output file');
const modulePath = path.resolve(editor, 'wasm/map_parser.mjs');
const wasmPath = path.resolve(editor, 'wasm/map_parser.wasm');
const digest = p => createHash('sha256').update(fs.readFileSync(p)).digest('hex');
const helperPath = new URL('./easy_survey_geometry.mjs', import.meta.url);
const before = Object.fromEntries([mapPath, modulePath, wasmPath].map(p => [path.resolve(p), digest(p)]));
const { default: initialize } = await import(pathToFileURL(modulePath));
const mod = await initialize({ wasmBinary: fs.readFileSync(wasmPath) });
const bytes = fs.readFileSync(mapPath);
const ptr = mod._malloc(bytes.length);
mod.HEAPU8.set(bytes, ptr);
const data = mod.parseMapFromPointer(ptr, bytes.length);
const list = v => Array.from({ length: v.size() }, (_, i) => v.get(i));
const hm = data.heightMap;
const heights = list(hm.data);
const objects = list(data.objects).map(o => ({ x: o.x, y: o.y, name: o.name, flags: o.flags,
  properties: list(o.properties).map(p => ({ key: p.key, value: p.strVal || p.intVal || p.realVal || p.boolVal })) }));
const builds = list(data.buildList).map(o => ({ x: o.x, y: o.y, name: o.templateName, owner: o.owner }));
const triggers = list(data.polygonTriggers).map(t => ({ name: t.name, water: t.isWaterArea, river: t.isRiver,
  xs: list(t.pointsX), ys: list(t.pointsY), zs: list(t.pointsZ) }));
const width = (hm.width - 2 * hm.borderSize - 1) * 10;
const height = (hm.height - 2 * hm.borderSize - 1) * 10;
const sample = (x, y) => heights[Math.round(y / 10 + hm.borderSize) * hm.width + Math.round(x / 10 + hm.borderSize)] * .625;
// MapObject.h / GameLogic::loadObjects: road endpoints are terrain road data,
// not spawned collision objects. Keep bridge endpoints as potential obstacles.
const roads = objects.filter(o => roadEndpointOnly(o.flags));
const obstacles = [...objects.filter(o => !/waypoint/i.test(o.name)
  && !roadEndpointOnly(o.flags)), ...builds];
const candidates = [];
let excludedNearBuildings = 0;
for (let y = 600; y <= height - 600; y += 50) for (let x = 600; x <= width - 600; x += 50) {
  const nearestBuild = builds.map(o => ({...o, distance: Math.hypot(o.x - x, o.y - y)})).sort((a,b) => a.distance - b.distance)[0];
  // The runtime check must not be contaminated by an existing/planned base.
  // Include future build-list entries, not just initially-built structures.
  if (nearestBuild && nearestBuild.distance < 600) { excludedNearBuildings++; continue; }
  const levels = [];
  const spawnLevels = [];
  let wetSamples = 0;
  let spawnWetSamples = 0;
  for (let dy = -600; dy <= 600; dy += 20) for (let dx = -600; dx <= 600; dx += 20)
    if (Math.hypot(dx, dy) <= 600) {
      const z = sample(x + dx, y + dy);
      levels.push(z);
      const core = Math.hypot(dx, dy) <= 190;
      if (core) spawnLevels.push(z);
      if (z <= nativeWaterHeight(x + dx, y + dy, triggers) + 2) {
        wetSamples++;
        if (core) spawnWetSamples++;
      }
    }
  const heightVariation = Math.max(...levels) - Math.min(...levels);
  const nearest = obstacles.map(o => ({ ...o, distance: Math.hypot(o.x - x, o.y - y) })).sort((a, b) => a.distance - b.distance).slice(0, 5);
  const overlappingTriggers = triggers.filter(t => t.xs.length && x + 600 >= Math.min(...t.xs) && x - 600 <= Math.max(...t.xs)
    && y + 600 >= Math.min(...t.ys) && y - 600 <= Math.max(...t.ys)).map(t => ({ name: t.name, water: t.water, river: t.river }));
  if (spawnWetSamples) continue;
  const spawnHeightVariation = Math.max(...spawnLevels) - Math.min(...spawnLevels);
  candidates.push({ x, y, z: sample(x, y), heightVariation, nearestObjects: nearest, nearestBuild,
    overlappingTriggers, wetSamples, spawnWetSamples, spawnHeightVariation,
    score: (nearest[0]?.distance || 0) - spawnHeightVariation * 20 - heightVariation - wetSamples,
    staticClearancePassed: staticallyClear({ heightVariation, nearestDistance: nearest[0]?.distance || 0, wetSamples }) });
}
const recommendations = [];
for (const c of candidates.sort((a, b) => Number(b.staticClearancePassed) - Number(a.staticClearancePassed) || b.score - a.score || a.x - b.x || a.y - b.y)) {
  if (recommendations.every(o => Math.hypot(o.x - c.x, o.y - c.y) >= 400)) recommendations.push(c);
  if (recommendations.length === 3) break;
}
const report = { schemaVersion: 1, kind: 'generalsap_offline_placement_recommendations', reviewed: false,
  sourceMap: path.resolve(mapPath), inputHashes: before,
  surveyVersion: 3, algorithmSha256: digest(new URL(import.meta.url)), geometryHelperSha256: digest(helperPath),
  dimensions: { samplesX: hm.width, samplesY: hm.height, border: hm.borderSize, worldWidth: width, worldHeight: height },
  counts: { objects: objects.length, buildList: builds.length, triggers: triggers.length, excludedRoadEndpoints: roads.length, excludedNearBuildings },
  proposedRadii: { spread: 225, effectiveSpawnRadius: 157.5, defendRadius: 375, maxChaseRadius: 500, surveyRadius: 600 },
  recommendations, limits: ['Terrain heights and object/build-list origins only, not object footprints or native pathfinding.',
    'Trigger bounding boxes are context, not complete mission-script interpretation.',
    'Passability bits are not assumed to prove vehicle reachability; terrain/mission review remains pending.',
    'No original map, camp placement or radius was changed.'] };
if (Object.entries(before).some(([p, h]) => digest(p) !== h)) throw Error('Survey inputs changed');
fs.mkdirSync(path.dirname(output), { recursive: true });
fs.writeFileSync(output, JSON.stringify(report, null, 2) + '\n', { flag: 'wx' });
mod._free(ptr);
console.log(JSON.stringify({ dimensions: report.dimensions, counts: report.counts,
  reviewed: false, recommendations: recommendations.map(({x, y, z, spawnHeightVariation, heightVariation, wetSamples, staticClearancePassed}) =>
    ({x, y, z, spawnHeightVariation, heightVariation, wetSamples, staticClearancePassed})) }, null, 2));
