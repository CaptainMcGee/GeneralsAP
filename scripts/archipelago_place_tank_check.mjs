// Offline approximation of native center/desired-root checks; never runs game code.
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { createHash } from 'node:crypto';
import { centerCheck, desiredRoots } from './tank_check_placement_math.mjs';
import { distanceToFootprint, cliffCell, locallyStable, sampledConnection } from './placement_audit_geometry.mjs';
import { nativeWaterHeight, roadEndpointOnly } from './easy_survey_geometry.mjs';

const [editor, geometryFile, sourceSlotFile, out] = process.argv.slice(2);
if (!editor || !geometryFile || !sourceSlotFile || !out || fs.existsSync(out)) throw Error('Expected editor, geometry, source slot and NEW output');
const digest = p => createHash('sha256').update(fs.readFileSync(p)).digest('hex');
const files = [geometryFile, sourceSlotFile, process.argv[1], ...['tank_check_placement_math.mjs', 'placement_audit_geometry.mjs', 'easy_survey_geometry.mjs'].map(n => path.resolve('scripts', n)),
  ...['scripts/cluster-tool.mjs', 'src/editor/HeightSampler.ts', 'src/parser/WasmMapParser.ts', 'src/parser/map_parser.mjs', 'src/parser/map_parser.wasm'].map(n => path.resolve(editor, n))];
const hashes = Object.fromEntries(files.map(p => [path.resolve(p), digest(p)]));
const inputs = JSON.parse(fs.readFileSync(geometryFile, 'utf8')), slot = JSON.parse(fs.readFileSync(sourceSlotFile, 'utf8'));
for (const [p, hash] of Object.entries(inputs.inputHashes)) if (digest(p) !== hash) throw Error('Geometry input changed: ' + p);
const camp = slot.maps.tank.clusters[0];
if (camp.units.length !== 6 || camp.tier !== 'medium' || camp.requiredMissionGate !== 'hold') throw Error('Expected unchanged six-root Medium Tank camp');
const cli = await import(pathToFileURL(path.resolve(editor, 'scripts/cluster-tool.mjs')));
const { HeightSampler } = await import(pathToFileURL(path.resolve(editor, 'src/editor/HeightSampler.ts')));
const mapFile = path.resolve(editor, 'public/maps/GC_TankGeneral.map'), parsed = await cli.readMap(mapFile);
if (parsed.sha256 !== inputs.mapSha256) throw Error('Map changed');
hashes[mapFile] = parsed.sha256;
const map = parsed.data, hm = map.heightMap, sampler = new HeightSampler(hm);
const width = (hm.width - 2 * hm.borderSize - 1) * 10, height = (hm.height - 2 * hm.borderSize - 1) * 10;
const sample = (x, y) => sampler.getHeight(x, y);
const cliff = (x, y) => cliffCell(x, y, hm, map.blendTile.passability);
const water = map.polygonTriggers.map(t => ({ water: t.isWaterArea, xs: t.points.map(p => p.x), ys: t.points.map(p => p.y), zs: t.points.map(p => p.z) }));
const wet = (x, y) => sample(x, y) <= nativeWaterHeight(x, y, water);
const objects = map.objects.filter(o => !roadEndpointOnly(o.flags) && !(o.flags & 0x30) && !/waypoint/i.test(o.name))
  .map(o => ({ ...o, source: 'map_object' }));
objects.push(...map.buildList.map(o => ({ ...o, name: o.templateName, source: 'build_list' })));
const obstacles = objects.map(o => ({ ...o, geometry: inputs.geometry[o.name]?.fields }))
  .map(o => ({ ...o, geometryKnown: distanceToFootprint(o.x, o.y, o, o.geometry) !== null }));
const blocked = (x, y) => x < 0 || y < 0 || x > width || y > height || wet(x, y) || cliff(x, y) !== false ||
  obstacles.some(o => { const distance = distanceToFootprint(x, y, o, o.geometry); return distance !== null && distance < 28; });
const blockage = new Map();
const cachedBlocked = (x, y) => {
  const key = `${x},${y}`;
  if (!blockage.has(key)) blockage.set(key, blocked(x, y));
  return blockage.get(key);
};
function inspect(x, y) {
  const center = { x, y }, checks = centerCheck(center, camp.center.radius, sample, wet, cliff);
  const roots = desiredRoots(center, camp.center.radius, camp.units.length).map(p => {
    const knownCollisions = obstacles.filter(o => {
      const distance = distanceToFootprint(p.x, p.y, o, o.geometry);
      return distance !== null && distance < 28;
    }).map(o => o.name);
    const unknownNearby = obstacles.filter(o => !o.geometryKnown && Math.hypot(o.x - p.x, o.y - p.y) < 100).map(o => o.name);
    return { ...p, runtimeKey: camp.units[p.ordinal].runtimeKey, defenderTemplate: camp.units[p.ordinal].defenderTemplate,
      locallyStable: locallyStable(p.x, p.y, 28, sample, (px, py) => wet(px, py) || cliff(px, py) !== false),
      knownCollisions, unknownNearby };
  });
  const separated = roots.every((p, i) => roots.slice(0, i).every(q => Math.hypot(p.x - q.x, p.y - q.y) >= 54));
  const chaseInBounds = x >= 528 && y >= 528 && x <= width - 528 && y <= height - 528;
  const buildings = map.buildList.filter(b => Math.hypot(x - b.x, y - b.y) < 600).map(b => b.templateName);
  const bridges = map.objects.filter(o => (o.flags & 0x30) && Math.hypot(x - o.x, y - o.y) < 600).length;
  const passed = checks.every(c => c.passed) && roots.every(r => r.locallyStable && !r.knownCollisions.length) && separated && chaseInBounds;
  return { center, centerSamples: checks, desiredRoots: roots, separated, chaseInBounds, nearbyBuildList: buildings,
    nearbyBridgeEndpoints: bridges, approximateSourceChecksPassed: passed, nativePlacementVerified: false,
    unresolvedNearDesiredRoots: roots.reduce((n, r) => n + r.unknownNearby.length, 0) };
}
const original = inspect(camp.center.x, camp.center.y), candidates = [];
for (let dy = -600; dy <= 600; dy += 50) for (let dx = -600; dx <= 600; dx += 50) {
  const item = inspect(camp.center.x + dx, camp.center.y + dy);
  if (!item.approximateSourceChecksPassed || item.nearbyBuildList.length || item.nearbyBridgeEndpoints ||
      Math.hypot(item.center.x - inputs.playerStart.x, item.center.y - inputs.playerStart.y) < 800) continue;
  candidates.push(item);
}
candidates.sort((a, b) => a.unresolvedNearDesiredRoots - b.unresolvedNearDesiredRoots ||
  Math.hypot(a.center.x - camp.center.x, a.center.y - camp.center.y) - Math.hypot(b.center.x - camp.center.x, b.center.y - camp.center.y));
const selected = candidates.find(c => sampledConnection(inputs.playerStart, c.center, cachedBlocked, width, height)) ?? null;
if (selected) selected.sampledGroundConnection = true;
const result = { schemaVersion: 1, kind: 'generalsap_tank_test_placement_proposal', original, selected,
  viableCandidateCount: candidates.length, inputHashes: { ...inputs.inputHashes, ...hashes },
  radii: { spread: camp.center.radius, defend: camp.defendRadius, chase: camp.maxChaseRadius },
  sourceCampId: camp.authoredCampId ?? 'rocket_tank_hold_medium', rootCount: camp.units.length,
  reviewed: false, authoredDataChanged: false, runtimeReady: false,
  limits: ['Analytical preview uses the source center predicate and deterministic desired points, not native pathfinding/partition collision.',
    'Floating-point interpolation, unknown props, scripted changes and runtime local searches may change actual positions.',
    'Full possible unit search is bounded by the unchanged 225-unit spread, not only the 70% desired-ring radius.',
    'No change to actual camp counts, stats, seed generation, mission gates, leashes or native AI.'] };
for (const [p, hash] of Object.entries(result.inputHashes)) if (digest(p) !== hash) throw Error('Placement input changed: ' + p);
fs.mkdirSync(path.dirname(out), { recursive: true });
fs.writeFileSync(out, JSON.stringify(result, null, 2) + '\n', { flag: 'wx' });
console.log(JSON.stringify({ originalSourceChecksPassed: original.approximateSourceChecksPassed, viableCandidates: candidates.length,
  selected: selected?.center, unresolvedNearDesiredRoots: selected?.unresolvedNearDesiredRoots, reviewed: false }));
if (!selected) process.exitCode = 2;
