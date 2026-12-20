// Console-only placement recommendations. No renderer, browser or game imports.
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { createHash } from 'node:crypto';
import { centerCheck, desiredRoots } from './tank_check_placement_math.mjs';
import { distanceToFootprint, cliffCell, locallyStable, sampledConnection } from './placement_audit_geometry.mjs';
import { nativeWaterHeight, roadEndpointOnly } from './easy_survey_geometry.mjs';

const [editor, directory] = process.argv.slice(2);
if (!editor || !directory) throw Error('Expected explicit editor and prepared proposal directory');
const out = path.resolve(directory, 'placement-survey.json');
if (fs.existsSync(out)) throw Error('Survey output already exists');
const read = n => JSON.parse(fs.readFileSync(path.resolve(directory, n), 'utf8'));
const digest = p => createHash('sha256').update(fs.readFileSync(p)).digest('hex');
const manifest = read('manifest.json'), geometry = read('geometry.json'), roster = read('roster.json'), footprints = read('footprints.json');
const nonblocking = read('nonblocking-markers.json');
for (const [p, expected] of Object.entries(manifest.inputHashes)) if (digest(p) !== expected) throw Error('Protected input drift: ' + p);
const cli = await import(pathToFileURL(path.resolve(editor, 'scripts/cluster-tool.mjs')));
const { HeightSampler } = await import(pathToFileURL(path.resolve(editor, 'src/editor/HeightSampler.ts')));
const mapFile = path.resolve(editor, 'public/maps/GC_TankGeneral.map');
const parsed = await cli.readMap(mapFile);
if (parsed.sha256 !== geometry.mapSha256) throw Error('Map hash changed');
const map = parsed.data, hm = map.heightMap, sampler = new HeightSampler(hm);
const width = (hm.width - 2 * hm.borderSize - 1) * 10, height = (hm.height - 2 * hm.borderSize - 1) * 10;
const sample = (x, y) => sampler.getHeight(x, y);
const cliff = (x, y) => cliffCell(x, y, hm, map.blendTile.passability);
const water = map.polygonTriggers.map(t => ({ water: t.isWaterArea, xs: t.points.map(p => p.x), ys: t.points.map(p => p.y), zs: t.points.map(p => p.z) }));
const wet = (x, y) => sample(x, y) <= nativeWaterHeight(x, y, water);
const objects = map.objects.filter(o => !roadEndpointOnly(o.flags) && !(o.flags & 0x30) && !/waypoint/i.test(o.name));
objects.push(...map.buildList.map(o => ({ ...o, name: o.templateName })));
const obstacles = objects.filter(o => !nonblocking[o.name]).map(o => ({ ...o, geometry: geometry.geometry[o.name]?.fields }));
const start = geometry.playerStart, medium = roster.find(c => c.tier === 'medium');
const middleDistance = Math.hypot(manifest.existingMedium.center.x - start.x, manifest.existingMedium.center.y - start.y);
const cache = new Map();
function blocked(x, y) {
  const key = `${x},${y}`;
  if (!cache.has(key)) cache.set(key, x < 0 || y < 0 || x > width || y > height || wet(x, y) || cliff(x, y) !== false
    || obstacles.some(o => { const d = distanceToFootprint(x, y, o, o.geometry); return d !== null && d < 28; }));
  return cache.get(key);
}
function inspect(camp, x, y) {
  const center = { x, y }, radius = manifest.existingMedium.center.radius;
  const roots = desiredRoots(center, radius, camp.rootCount, 77, camp.index).map(point => {
    const root = camp.roots[point.ordinal], fp = footprints[root.template];
    const collisions = obstacles.filter(o => {
      const d = distanceToFootprint(point.x, point.y, o, o.geometry);
      return d !== null ? d < fp.radius : Math.hypot(point.x - o.x, point.y - o.y) < 100 + fp.radius;
    }).map(o => o.name);
    return { ...point, ...root, radius: fp.radius, collisions,
      locallyStable: locallyStable(point.x, point.y, fp.radius, sample, (a, b) => wet(a, b) || cliff(a, b) !== false) };
  });
  const largest = Math.max(...roots.map(r => r.radius));
  const separated = roots.every((r, i) => roots.slice(0, i).every(s => Math.hypot(r.x - s.x, r.y - s.y) >= r.radius + s.radius));
  const bounds = x >= 500 + largest && y >= 500 + largest && x <= width - 500 - largest && y <= height - 500 - largest;
  const nearBuildings = map.buildList.filter(o => Math.hypot(x - o.x, y - o.y) < 600).map(o => o.templateName);
  const bridges = map.objects.filter(o => (o.flags & 0x30) && Math.hypot(x - o.x, y - o.y) < 600).length;
  const nativeCenter = centerCheck(center, radius, sample, wet, cliff).every(s => s.passed);
  const passed = bounds && nativeCenter && separated && roots.every(r => r.locallyStable && !r.collisions.length)
    && !nearBuildings.length && !bridges;
  return { id: camp.id, tier: camp.tier, center, desiredRoots: roots, separated, bounds,
    nativeCenter, nearBuildings, bridges, sourceChecksPassed: passed,
    playerDistance: Math.hypot(x - start.x, y - start.y), nativePlacementVerified: false };
}
const selected = [], counts = {}, rejected = [];
const original = inspect(medium, manifest.existingMedium.center.x, manifest.existingMedium.center.y);
if (original.sourceChecksPassed && sampledConnection(start, original.center, blocked, width, height)) selected.push({ ...original, sampledConnection: true });
else rejected.push({ id: medium.id, reason: 'Existing Medium recommendation fails refreshed static checks', details: original });
for (const tier of ['easy', 'hard']) {
  const camp = roster.find(c => c.tier === tier), candidates = [];
  for (let y = 550; y <= height - 550; y += 50) for (let x = 550; x <= width - 550; x += 50) {
    const distance = Math.hypot(x - start.x, y - start.y);
    if (tier === 'easy' ? distance < 750 || distance >= middleDistance : distance < middleDistance + 300) continue;
    if (selected.some(c => Math.hypot(x - c.center.x, y - c.center.y) < 815)) continue;
    const candidate = inspect(camp, x, y);
    if (candidate.sourceChecksPassed) candidates.push(candidate);
  }
  candidates.sort((a, b) => a.playerDistance - b.playerDistance || a.center.x - b.center.x || a.center.y - b.center.y);
  counts[tier] = candidates.length;
  const chosen = candidates.find(c => sampledConnection(start, c.center, blocked, width, height));
  if (chosen) selected.push({ ...chosen, sampledConnection: true });
  else rejected.push({ id: camp.id, reason: 'No static candidate passes unchanged clearance, footprint, separation and sampled-connection checks' });
}
// Static optional-route check only; a missing corridor is a blocker, not permission to move camps.
const enemyFacilities = map.buildList.filter(o => /CommandCenter|WarFactory|ArmsDealer|Barracks|Airfield/i.test(o.templateName)
  && Math.hypot(o.x - start.x, o.y - start.y) > middleDistance);
const routeChecks = enemyFacilities.map(o => {
  const end = { x: o.x - 100, y: o.y - 100 };
  const baseline = sampledConnection(start, end, blocked, width, height);
  const avoiding = baseline && sampledConnection(start, end, (x, y) => blocked(x, y)
    || selected.some(c => Math.hypot(x - c.center.x, y - c.center.y) < 375), width, height);
  return { template: o.templateName, x: o.x, y: o.y, sampledBaseline: baseline, sampledAvoidingCamps: avoiding };
});
const bypass = routeChecks.some(r => r.sampledAvoidingCamps);
const placements = { schemaVersion: 1, camps: Object.fromEntries(selected.map(c => [c.id, { mapKey: 'tank',
  center: { ...c.center, radius: 225 }, defendRadius: 375, maxChaseRadius: 500 }])) };
const overlap = selected.flatMap((a, i) => selected.slice(0, i).map(b => ({ camps: [a.id, b.id],
  distance: Math.hypot(a.center.x - b.center.x, a.center.y - b.center.y), chaseAreasOverlap: Math.hypot(a.center.x - b.center.x, a.center.y - b.center.y) < 1000 })));
const result = { schemaVersion: 1, kind: 'tank_slice_static_placement_recommendations', selected, rejected,
  candidateCounts: counts, bounds: { width, height }, playerStart: start, placements, overlaps: overlap,
  missionRouteChecks: routeChecks, sampledMissionBypass: bypass,
  completeStaticProposal: selected.length === 3 && bypass, placementReviewed: false,
  runtimeReady: false, gameLaunched: false, mapSha256: parsed.sha256,
  ignoredNativeAudioMarkers: objects.filter(o => nonblocking[o.name]).map(o => ({ name: o.name, ...nonblocking[o.name] })),
  inputHashes: { [mapFile]: parsed.sha256, [path.resolve(process.argv[1])]: digest(process.argv[1]) },
  limits: ['Sampled corridor/INI footprints do not prove native pathfinding, scripted changes or battle balance.',
    'Chase-area overlap is visible; camp defend areas remain separated. Actual mission routes need a game check.'] };
fs.writeFileSync(out, JSON.stringify(result, null, 2) + '\n', { flag: 'wx' });
console.log(JSON.stringify({ selected: selected.map(c => ({ id: c.id, center: c.center })), rejected,
  sampledMissionBypass: bypass, completeStaticProposal: result.completeStaticProposal }));
if (!result.completeStaticProposal) process.exitCode = 2;
