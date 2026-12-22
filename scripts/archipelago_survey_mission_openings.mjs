// CPU-only terrain survey. No renderer, browser, game, audio or authored writes.
import fs from 'node:fs';
import path from 'node:path';
import { createHash } from 'node:crypto';
import { pathToFileURL, fileURLToPath } from 'node:url';
import { cliffCell, sampledConnection } from './placement_audit_geometry.mjs';
import { nativeWaterHeight } from './easy_survey_geometry.mjs';

export function footprintRadius(fields) {
  if (!fields || fields.AdditionalGeometry) return null;
  const a = Number(fields.GeometryMajorRadius), b = Number(fields.GeometryMinorRadius ?? a);
  if (!Number.isFinite(a) || !Number.isFinite(b) || a <= 0 || b <= 0) return null;
  let radius;
  if (fields.Geometry === 'BOX') radius = Math.hypot(a, b);
  else if (['SPHERE', 'CYLINDER'].includes(fields.Geometry)) radius = a;
  else return null;
  if (fields.GeometryOffset) {
    const match = fields.GeometryOffset.match(/^X:\s*([-\d.]+)\s+Y:\s*([-\d.]+)\s+Z:\s*([-\d.]+)$/i);
    if (!match || !match.slice(1).every(v => Number.isFinite(Number(v)))) return null;
    radius += Math.hypot(Number(match[1]), Number(match[2]));
  }
  return radius <= 2048 ? radius : null;
}

export function footprintSamples(start, radius, sample, width, height) {
  if (!Number.isFinite(radius) || radius <= 0 || radius > 2048 ||
    ![start.x, start.y, width, height].every(Number.isFinite) || width <= 0 || height <= 0) return null;
  let outOfBounds = 0, water = 0, cliff = 0, unknownCliff = 0, heightVariation = 0;
  const z = sample(start.x, start.y).height;
  const offsets = [[0, 0]];
  // Cover the bounding disc at ten-unit spacing and its complete perimeter.
  for (let y = -radius; y <= radius; y += 10) for (let x = -radius; x <= radius; x += 10)
    if (Math.hypot(x, y) <= radius) offsets.push([x, y]);
  const n = Math.max(8, Math.ceil(2 * Math.PI * radius / 10));
  for (let i = 0; i < n; i++) offsets.push([Math.cos(i * 2 * Math.PI / n) * radius, Math.sin(i * 2 * Math.PI / n) * radius]);
  for (const [dx, dy] of offsets) {
    const x = start.x + dx, y = start.y + dy;
    if (x < 0 || y < 0 || x > width || y > height) { outOfBounds++; continue; }
    const p = sample(x, y);
    water += Number(p.wet); cliff += Number(p.cliff === true); unknownCliff += Number(p.cliff === null);
    heightVariation = Math.max(heightVariation, Math.abs(p.height - z));
  }
  return { boundingRadius: radius, outOfBounds, wetSamples: water, cliffSamples: cliff,
    unknownCliffSamples: unknownCliff, heightVariation, nativePlacementProved: false };
}

export async function survey(source, editor) {
  if (source.kind !== 'generalsap_mission_opening_source_audit' || source.schemaVersion !== 1 || source.launchedGame !== false)
    throw Error('Expected a source-only mission-opening audit');
  const { readMap } = await import(pathToFileURL(path.resolve(editor, 'scripts/cluster-tool.mjs')));
  const { HeightSampler } = await import(pathToFileURL(path.resolve(editor, 'src/editor/HeightSampler.ts')));
  const maps = [];
  for (const row of source.maps) {
    const map = await readMap(row.mapPath);
    if (map.sha256 !== row.mapSha256 || map.map_id !== row.mapId) throw Error('Mission map changed: ' + row.mapKey);
    const hm = map.data.heightMap, bits = map.data.blendTile.passability, sampler = new HeightSampler(hm);
    const width = (hm.width - 2 * hm.borderSize - 1) * 10, height = (hm.height - 2 * hm.borderSize - 1) * 10;
    const water = map.data.polygonTriggers.map(t => ({ water: t.isWaterArea,
      xs: t.points.map(p => p.x), ys: t.points.map(p => p.y), zs: t.points.map(p => p.z) }));
    const sample = (x, y) => { const z = sampler.getHeight(x, y); return { height: z,
      wet: z <= nativeWaterHeight(x, y, water), cliff: cliffCell(x, y, hm, bits) }; };
    const blocked = (x, y) => {
      if (x < 0 || y < 0 || x > width || y > height) return true;
      const p = sample(x, y); return p.wet || p.cliff !== false;
    };
    const knownCliffs = cliffCell(row.playerStart.x, row.playerStart.y, hm, bits) !== null;
    maps.push({ mapKey: row.mapKey, mapSha256: map.sha256, playableBounds: [0, 0, width, height],
      playerStart: row.playerStart,
      startingBuildingTerrain: source.startKits.map(kit => ({ general: kit.general, template: kit.command_center,
        campaignRoutePresent: row.routes.find(r => r.general === kit.general).campaignRoutePresent,
        sampledDisc: footprintSamples(row.playerStart, footprintRadius(kit.geometry), sample, width, height) })),
      nearbySupplies: row.supplies.map(s => ({ uniqueId: s.uniqueId, template: s.template,
        distanceFromStart: s.distanceFromStart,
        terrainOnlyGroundConnection: knownCliffs ? sampledConnection(row.playerStart, s, blocked, width, height) : null,
        nativeCollectorAccessProved: false })), openingQualified: false });
  }
  return { schemaVersion: 1, kind: 'generalsap_mission_opening_terrain_survey', maps,
    limitations: ['Bounding discs are conservative samples, not native building placement or collision',
      'Ground connectivity includes terrain/water/cliffs only, NOT objects, bridges, camps or scripts',
      'Does not choose a supply/power building site or verify collector spawn, docking or income',
      'No mission survival, reduced-money opening or Hold/Win qualification'],
    settingsChanged: false, authoredLogicChanged: false, launchedGame: false };
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const [input, editor, output] = process.argv.slice(2);
  if (!input || !editor || !output || fs.existsSync(output)) throw Error('Expected source audit, editor and NEW output');
  const digest = file => createHash('sha256').update(fs.readFileSync(file)).digest('hex');
  const bytes = fs.readFileSync(input);
  if (bytes.length > 16 * 1024 * 1024) throw Error('Audit exceeds size limit');
  const source = JSON.parse(bytes);
  for (const [file, hash] of Object.entries(source.inputHashes)) if (digest(file) !== hash) throw Error('Input changed: ' + file);
  const result = await survey(source, editor);
  for (const [file, hash] of Object.entries(source.inputHashes)) if (digest(file) !== hash) throw Error('Input changed during survey: ' + file);
  result.inputHashes = { [path.resolve(input)]: digest(input), [path.resolve(process.argv[1])]: digest(process.argv[1]) };
  for (const name of ['scripts/cluster-tool.mjs', 'src/editor/HeightSampler.ts', 'src/parser/WasmMapParser.ts',
    'src/parser/map_parser.mjs', 'src/parser/map_parser.wasm']) result.inputHashes[path.resolve(editor, name)] = digest(path.resolve(editor, name));
  for (const name of ['scripts/placement_audit_geometry.mjs', 'scripts/easy_survey_geometry.mjs'])
    result.inputHashes[path.resolve(name)] = digest(name);
  fs.writeFileSync(output, JSON.stringify(result, null, 2) + '\n', { flag: 'wx' });
  console.log(JSON.stringify({ mapsSurveyed: result.maps.length, missionOpeningsQualified: 0 }));
}
