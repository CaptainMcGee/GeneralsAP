#!/usr/bin/env node
/**
 * Render clean, un-annotated 512x512 power-of-two TGA map backgrounds for the
 * in-game GeneralsAP Logic Map using tools/cluster-editor's real .map parser,
 * retail Zero Hour terrain atlas (TerrainTextureBuilder blending logic),
 * TerrainColors fallback, HeightSampler hillshading, WaterMath shorelines,
 * and bridge endpoint geometry.
 *
 * Outputs:
 *   Data/Archipelago/UI/Maps/APMap_GC_*.tga
 *   Data/Archipelago/UI/Maps/zz_ArchipelagoMaps.ini
 *   Data/Archipelago/UI/Maps/map_geometry.json
 *
 * Strictly CPU-only & headless (no browser, no game launch, no audio).
 */
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { fileURLToPath, pathToFileURL } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, '..');
const EDITOR_ROOT = path.join(REPO_ROOT, 'tools/cluster-editor');
const CACHE_DIR = path.join(REPO_ROOT, 'build/archipelago/logic-map-assets');
const OUT_DIR = path.join(REPO_ROOT, 'Data/Archipelago/UI/Maps');
const PREVIEW_DIR = path.join(CACHE_DIR, 'clean-previews');

fs.mkdirSync(OUT_DIR, { recursive: true });
fs.mkdirSync(PREVIEW_DIR, { recursive: true });

const cli = await import(pathToFileURL(path.join(EDITOR_ROOT, 'scripts/cluster-tool.mjs')).href);
const { HeightSampler } = await import(pathToFileURL(path.join(EDITOR_ROOT, 'src/editor/HeightSampler.ts')).href);
const { waterHeightAt } = await import(pathToFileURL(path.join(EDITOR_ROOT, 'src/editor/WaterMath.ts')).href);
const { findBaseZones } = await import(pathToFileURL(path.join(EDITOR_ROOT, 'src/editor/BaseZones.ts')).href);
const { getTerrainColor } = await import(pathToFileURL(path.join(EDITOR_ROOT, 'src/data/TerrainColors.ts')).href);

const MAPS = [
  { key: 'air_force', leaf: 'GC_AirGeneral', label: 'Air Force General', waterBarrierY: null },
  { key: 'laser', leaf: 'GC_LaserGeneral', label: 'Laser General', waterBarrierY: null },
  { key: 'superweapon', leaf: 'GC_SuperWeaponsGeneral', label: 'Superweapons General', waterBarrierY: 1340 },
  { key: 'tank', leaf: 'GC_TankGeneral', label: 'Tank General', waterBarrierY: null },
  { key: 'nuke', leaf: 'GC_NukeGeneral', label: 'Nuke General', waterBarrierY: null },
  { key: 'stealth', leaf: 'GC_Stealth', label: 'Stealth General', waterBarrierY: null },
  { key: 'toxin', leaf: 'GC_ChemGeneral', label: 'Toxin General', waterBarrierY: null },
  { key: 'boss', leaf: 'GC_ChinaBoss', label: 'China Boss General', waterBarrierY: null },
];

const TEX_SIZE = 512; // DX8 W3D power-of-two texture
const TEX = TEX_SIZE;

// ---------------- Terrain grading v3 "Daylight Recon Print" ----------------
// The in-game enamel tokens (opaque white edge + dark halo) guarantee pin contrast on any ground,
// so terrain keeps its biome identity: only tile grain, glare and fake red structure specks are removed.
const GRADE = {
  // v3 "Daylight Recon Print": the sandwich token guarantees pin contrast on ANY ground,
  // so terrain no longer has to be crushed dark. Keep biome identity, kill only grain + extremes.
  detailSuppress: 0.55,     // lerp albedo -> 5x5 blurred albedo (kills tile grain / snow sparkle)
  blurRadius: 2,            // box radius, 2 passes (~gaussian sigma 1.6px @512)
  saturation: 0.88,         // keep most biome colour (sand stays sand, snow stays snow)
  landLo: 50, landHi: 200,  // land albedo luma p2..p98 remapped into this sRGB band
  coolTint: 0.04,           // barely-there unification
  shadeBase: 0.64, shadeGain: 0.48, shadeElev: 0.10, // hillshade multiplier ~0.64..1.17
  shadeTint: 0.05,          // sunlit faces warm, shadow faces cool (tabletop relief, no gloom)
  cliffSlope: 0.85, cliffFloor: 0.58,               // impassable cliff ink
  contourBands: 14, contourMul: 0.90, contourIndexMul: 0.82, // topo lines
  waterShallow: [62, 128, 152], waterDeep: [24, 70, 104], waterAlpha: 0.86, waterDepthFull: 34,
  shoreRim: [196, 226, 232], shoreRimAlpha: 0.50,
  structureInk: [26, 28, 32], structureAlpha: 0.55,
  bridgeOuter: [12, 14, 18], bridgeOuterR: 3.0, bridgeInner: [190, 178, 150], bridgeInnerR: 1.6,
  midTarget: 120, midAnchor: 0.40, midAnchorBright: 0.18, // shared land midtone (sRGB luma) + blend strength
  vignette: 0.08,           // edge darkening (mild; runtime viewport shadow does the rest)
  outLo: 20, outHi: 212,    // final soft clip: snow tops out as soft paper-white, never glare
};

const luma = (r, g, b) => 0.2126 * r + 0.7152 * g + 0.0722 * b;
const smooth = (e0, e1, x) => { const t = Math.min(1, Math.max(0, (x - e0) / (e1 - e0))); return t * t * (3 - 2 * t); };

function boxBlur3(src, w, h, r) { // src Float32Array RGB interleaved, separable box, returns new
  const tmp = new Float32Array(src.length), out = new Float32Array(src.length);
  const n = 2 * r + 1;
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) for (let c = 0; c < 3; c++) {
    let s = 0; for (let k = -r; k <= r; k++) { const xx = Math.min(w - 1, Math.max(0, x + k)); s += src[(y * w + xx) * 3 + c]; }
    tmp[(y * w + x) * 3 + c] = s / n;
  }
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) for (let c = 0; c < 3; c++) {
    let s = 0; for (let k = -r; k <= r; k++) { const yy = Math.min(h - 1, Math.max(0, y + k)); s += tmp[(yy * w + x) * 3 + c]; }
    out[(y * w + x) * 3 + c] = s / n;
  }
  return out;
}
function boxBlur1(src, w, h, r) {
  const tmp = new Float32Array(src.length), out = new Float32Array(src.length);
  const n = 2 * r + 1;
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { let s = 0; for (let k = -r; k <= r; k++) s += src[y * w + Math.min(w - 1, Math.max(0, x + k))]; tmp[y * w + x] = s / n; }
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { let s = 0; for (let k = -r; k <= r; k++) s += tmp[Math.min(h - 1, Math.max(0, y + k)) * w + x]; out[y * w + x] = s / n; }
  return out;
}
function percentile(arr, p) { const a = Float32Array.from(arr).sort(); return a[Math.min(a.length - 1, Math.max(0, Math.floor(p * (a.length - 1))))]; }


// Load cluster-editor's terrain_atlas.png as raw RGB via Python PIL (zero extra npm deps)
const atlasPng = path.join(CACHE_DIR, 'terrain_atlas.png');
const atlasMetaPath = path.join(CACHE_DIR, 'terrain_atlas.json');
let atlasMeta = null;
let atlasRgb = null;
if (fs.existsSync(atlasPng) && fs.existsSync(atlasMetaPath)) {
  atlasMeta = JSON.parse(fs.readFileSync(atlasMetaPath, 'utf8'));
  const rawAtlasPath = path.join(CACHE_DIR, 'terrain_atlas.rgb');
  execFileSync('python', [
    '-c',
    'from PIL import Image; import sys; im=Image.open(sys.argv[1]).convert("RGB"); open(sys.argv[2],"wb").write(im.tobytes())',
    atlasPng,
    rawAtlasPath,
  ]);
  atlasRgb = fs.readFileSync(rawAtlasPath);
  console.log(`Loaded cluster-editor terrain atlas: ${atlasMeta.atlasWidth}x${atlasMeta.atlasHeight}, ${Object.keys(atlasMeta.tiles).length} tiles`);
} else {
  console.warn('WARNING: terrain_atlas.png not found in build/archipelago/logic-map-assets; using TerrainColors.ts fallback.');
}

function terrainTileUV(tileIndex, fx, fy) {
  // Exact match to cluster-editor src/viewer/TerrainTextureBuilder.ts
  return [((tileIndex & 1) + fx) / 2, ((tileIndex & 2 ? 0 : 1) + fy) / 2];
}

function pairBridgeEndpoints(objects) {
  const pairs = [];
  for (let i = 0; i < objects.length - 1; i++) {
    if ((objects[i].flags & 0x10) && (objects[i + 1].flags & 0x20) && objects[i].name === objects[i + 1].name) {
      pairs.push([objects[i], objects[i + 1]]);
      i++;
    }
  }
  return pairs;
}

function clampByte(v) {
  return v < 0 ? 0 : v > 255 ? 255 : (v + 0.5) | 0;
}

function writeUncompressedTga24BottomUp(outPath, width, height, rgbTopDown) {
  // Exact match to retail Zero Hour Defeated.tga: idlen=0, cmap=0, imgtype=2, 24bpp BGR, desc=0x00 (bottom-up)
  const header = Buffer.alloc(18, 0);
  header[2] = 2; // uncompressed true-color
  header.writeUInt16LE(width, 12);
  header.writeUInt16LE(height, 14);
  header[16] = 24; // 24-bit BGR
  header[17] = 0x00; // origin bottom-left
  const body = Buffer.alloc(width * height * 3);
  for (let y = 0; y < height; y++) {
    const srcRow = (height - 1 - y) * width * 3;
    const dstRow = y * width * 3;
    for (let x = 0; x < width; x++) {
      const si = srcRow + x * 3;
      const di = dstRow + x * 3;
      body[di] = rgbTopDown[si + 2];     // B
      body[di + 1] = rgbTopDown[si + 1]; // G
      body[di + 2] = rgbTopDown[si];     // R
    }
  }
  fs.writeFileSync(outPath, Buffer.concat([header, body]));
}

function drawThickLine(rgb, w, h, x0, y0, x1, y1, radius, col, alpha) {
  const dist = Math.hypot(x1 - x0, y1 - y0);
  const steps = Math.max(1, Math.ceil(dist * 1.5));
  const r2 = radius * radius;
  for (let s = 0; s <= steps; s++) {
    const t = s / steps;
    const cx = x0 + (x1 - x0) * t;
    const cy = y0 + (y1 - y0) * t;
    const minX = Math.max(0, Math.floor(cx - radius));
    const maxX = Math.min(w - 1, Math.ceil(cx + radius));
    const minY = Math.max(0, Math.floor(cy - radius));
    const maxY = Math.min(h - 1, Math.ceil(cy + radius));
    for (let py = minY; py <= maxY; py++) {
      for (let px = minX; px <= maxX; px++) {
        const dx = px - cx, dy = py - cy;
        if (dx * dx + dy * dy <= r2) {
          const i = (py * w + px) * 3;
          rgb[i] = clampByte(rgb[i] * (1 - alpha) + col[0] * alpha);
          rgb[i + 1] = clampByte(rgb[i + 1] * (1 - alpha) + col[1] * alpha);
          rgb[i + 2] = clampByte(rgb[i + 2] * (1 - alpha) + col[2] * alpha);
        }
      }
    }
  }
}

const geometry = { schemaVersion: 1, textureSize: TEX_SIZE, maps: {} };
const iniLines = [
  ';------------------------------------------------------------------------------',
  '; Auto-generated by scripts/archipelago_render_logic_map_tgas.mjs',
  '; Clean 512x512 power-of-two Challenge map textures built via tools/cluster-editor',
  ';------------------------------------------------------------------------------',
  '',
];

for (const spec of MAPS) {
  const mapFile = path.join(EDITOR_ROOT, 'public/maps', `${spec.leaf}.map`);
  const parsed = await cli.readMap(mapFile);
  const d = parsed.data;
  const hm = d.heightMap;
  const bt = d.blendTile;
  const sampler = new HeightSampler(hm);
  const border = hm.borderSize;
  const cellsW = hm.width - border * 2 - 1;
  const cellsH = hm.height - border * 2 - 1;
  const worldW = cellsW * 10;
  const worldH = cellsH * 10;

  // Build tileIndex -> TextureClassInfo lookup matching TerrainTextureBuilder.ts
  const classes = new Map();
  for (const tc of bt.textureClasses) {
    for (let i = 0; i < tc.numTiles; i++) {
      classes.set(tc.firstTile + i, tc);
    }
  }

  const sampleTile = (tileIdx, fx, fy) => {
    const source = (tileIdx & 0xffff) >>> 2;
    const tc = classes.get(source);
    if (tc && atlasMeta && atlasRgb) {
      const tile = atlasMeta.tiles[tc.name];
      if (tile) {
        const [u, v] = terrainTileUV(tileIdx, fx, fy);
        const ax = tile.x + Math.min(atlasMeta.tileSize - 1, Math.max(0, Math.floor(u * atlasMeta.tileSize)));
        const ay = tile.y + Math.min(atlasMeta.tileSize - 1, Math.max(0, Math.floor(v * atlasMeta.tileSize)));
        const off = (ay * atlasMeta.atlasWidth + ax) * 3;
        return [atlasRgb[off], atlasRgb[off + 1], atlasRgb[off + 2]];
      }
    }
    const c = getTerrainColor(tc?.name || '');
    return [c[0] * 255, c[1] * 255, c[2] * 255];
  };

  // Pass 0: elevation + water
  const N = TEX * TEX;
  const elev = new Float32Array(N), waterDepth = new Float32Array(N), isWet = new Uint8Array(N);
  let minZ = Infinity, maxZ = -Infinity;
  for (let py = 0; py < TEX; py++) {
    const wy = (1 - (py + 0.5) / TEX) * worldH;
    for (let px = 0; px < TEX; px++) {
      const wx = ((px + 0.5) / TEX) * worldW, idx = py * TEX + px;
      const z = sampler.getHeight(wx, wy); elev[idx] = z;
      if (z < minZ) minZ = z; if (z > maxZ) maxZ = z;
      const wh = waterHeightAt(wx, wy, d.polygonTriggers);
      if (wh !== null && z <= wh) { isWet[idx] = 1; waterDepth[idx] = Math.max(0, wh - z); }
    }
  }
  const spanZ = Math.max(1, maxZ - minZ);

  // Pass 1: raw albedo (exact BlendTile sampling, unchanged from live script)
  const alb = new Float32Array(N * 3);
  for (let py = 0; py < TEX; py++) {
    const wy = (1 - (py + 0.5) / TEX) * worldH, cyF = wy / 10;
    const cy = Math.max(0, Math.min(cellsH - 1, Math.floor(cyF))), fy = Math.max(0, Math.min(0.999, cyF - cy));
    for (let px = 0; px < TEX; px++) {
      const wx = ((px + 0.5) / TEX) * worldW, cxF = wx / 10;
      const cx = Math.max(0, Math.min(cellsW - 1, Math.floor(cxF))), fx = Math.max(0, Math.min(0.999, cxF - cx));
      const cellIdx = (cy + border) * hm.width + (cx + border);
      let col = sampleTile(bt.tileIndices[cellIdx], fx, fy);
      const blendIdx = bt.blendIndices[cellIdx];
      if (blendIdx > 0) {
        const b = bt.blendTileInfos[blendIdx - 1];
        if (b) {
          const other = sampleTile(b.blendNdx, fx, fy);
          let a = b.horiz ? fy : b.vert ? fx : b.rightDiagonal ? (fx + fy) * 0.5 : b.leftDiagonal ? (1 - fx + fy) * 0.5 : 0.5;
          if (b.inverted & 1) a = 1 - a;
          col = [col[0] * (1 - a) + other[0] * a, col[1] * (1 - a) + other[1] * a, col[2] * (1 - a) + other[2] * a];
        }
      }
      const o = (py * TEX + px) * 3; alb[o] = col[0]; alb[o + 1] = col[1]; alb[o + 2] = col[2];
    }
  }

  // Pass 2: detail suppression + desaturation
  const blur = boxBlur3(boxBlur3(alb, TEX, TEX, GRADE.blurRadius), TEX, TEX, GRADE.blurRadius);
  const landY = [];
  for (let i = 0; i < N; i++) {
    const o = i * 3;
    let r = alb[o] + (blur[o] - alb[o]) * GRADE.detailSuppress;
    let g = alb[o + 1] + (blur[o + 1] - alb[o + 1]) * GRADE.detailSuppress;
    let b = alb[o + 2] + (blur[o + 2] - alb[o + 2]) * GRADE.detailSuppress;
    const Y = luma(r, g, b);
    r = Y + (r - Y) * GRADE.saturation; g = Y + (g - Y) * GRADE.saturation; b = Y + (b - Y) * GRADE.saturation;
    alb[o] = r; alb[o + 1] = g; alb[o + 2] = b;
    if (!isWet[i] && (i % 3 === 0)) landY.push(Y);
  }
  // Pass 3: per-map land auto-levels (hue-preserving luma remap)
  const p2 = percentile(landY, 0.02), p98 = percentile(landY, 0.98);
  const k = (GRADE.landHi - GRADE.landLo) / Math.max(8, p98 - p2);
  // Mid-anchor: pull each map's land median toward a shared midtone so all 8 read as one set
  const p50 = percentile(landY, 0.50);
  const Ym = Math.min(240, Math.max(12, GRADE.landLo + (p50 - p2) * k));
  const gFull = Math.log(GRADE.midTarget / 255) / Math.log(Ym / 255);
  const gEff = 1 + (gFull - 1) * (Ym > GRADE.midTarget ? GRADE.midAnchorBright : GRADE.midAnchor); // asymmetric: lift dark maps, barely darken bright biomes

  // Smoothed elevation for contours
  const elevS = boxBlur1(boxBlur1(elev, TEX, TEX, 2), TEX, TEX, 2);
  const band = spanZ / GRADE.contourBands;
  const bandIdx = i => Math.floor((elevS[i] - minZ) / band);

  const stepX = worldW / TEX, stepY = worldH / TEX;
  const lx = -0.58, ly = 0.52, lz = 0.63;
  const rgb = Buffer.alloc(N * 3);
  const outY = [];
  for (let py = 0; py < TEX; py++) {
    const pyU = Math.max(0, py - 1), pyD = Math.min(TEX - 1, py + 1);
    for (let px = 0; px < TEX; px++) {
      const pxL = Math.max(0, px - 1), pxR = Math.min(TEX - 1, px + 1);
      const i = py * TEX + px, o = i * 3;
      let r = alb[o], g = alb[o + 1], b = alb[o + 2];
      const Y = Math.max(1, luma(r, g, b));
      const YtLin = Math.max(4, GRADE.landLo + (Math.min(Math.max(Y, p2 - 20), p98 + 20) - p2) * k);
      const Yt = 255 * Math.pow(YtLin / 255, gEff);
      const s = Math.max(0.15, Yt / Y);
      r *= s; g *= s; b *= s;
      // cool steel unification
      const Y2 = luma(r, g, b);
      r += (Y2 * 0.93 - r) * GRADE.coolTint; g += (Y2 * 0.99 - g) * GRADE.coolTint; b += (Y2 * 1.07 - b) * GRADE.coolTint;

      // hillshade (unchanged normal math, softer response)
      const dzdx = (elev[py * TEX + pxR] - elev[py * TEX + pxL]) / (2 * stepX);
      const dzdy = (elev[pyU * TEX + px] - elev[pyD * TEX + px]) / (2 * stepY);
      const nx = -dzdx * 1.15, ny = -dzdy * 1.15, nz = 1.0, nLen = Math.hypot(nx, ny, nz);
      const ndotl = Math.max(0, (nx * lx + ny * ly + nz * lz) / nLen);
      const zNorm = (elev[i] - minZ) / spanZ;
      let shade = GRADE.shadeBase + ndotl * GRADE.shadeGain + (zNorm - 0.4) * GRADE.shadeElev;
      const slope = Math.hypot(dzdx, dzdy);
      if (slope > GRADE.cliffSlope) shade *= Math.max(GRADE.cliffFloor, 1.0 - (slope - GRADE.cliffSlope) * 0.35);
      r *= shade; g *= shade; b *= shade;
      { const tw = Math.max(-1, Math.min(1, (ndotl - 0.62) * 2.5)); r *= 1 + GRADE.shadeTint * tw; b *= 1 - GRADE.shadeTint * tw; }

      if (isWet[i]) {
        const t = Math.min(1, waterDepth[i] / GRADE.waterDepthFull);
        const wr = GRADE.waterShallow[0] + (GRADE.waterDeep[0] - GRADE.waterShallow[0]) * t;
        const wg = GRADE.waterShallow[1] + (GRADE.waterDeep[1] - GRADE.waterShallow[1]) * t;
        const wb = GRADE.waterShallow[2] + (GRADE.waterDeep[2] - GRADE.waterShallow[2]) * t;
        const a = GRADE.waterAlpha;
        r = r * (1 - a) + wr * a; g = g * (1 - a) + wg * a; b = b * (1 - a) + wb * a;
        let nearLand = false;
        for (let oy = -1; oy <= 1 && !nearLand; oy++) for (let ox = -1; ox <= 1; ox++) {
          const yy = py + oy, xx = px + ox;
          if (yy >= 0 && yy < TEX && xx >= 0 && xx < TEX && !isWet[yy * TEX + xx]) { nearLand = true; break; }
        }
        if (nearLand) { const ra = GRADE.shoreRimAlpha; r += (GRADE.shoreRim[0] - r) * ra; g += (GRADE.shoreRim[1] - g) * ra; b += (GRADE.shoreRim[2] - b) * ra; }
      } else {
        // topo contour: band index differs from right/down neighbour (land only)
        const bi = bandIdx(i);
        if (bi !== bandIdx(py * TEX + pxR) || bi !== bandIdx(pyD * TEX + px)) {
          const m = (bi % 5 === 0) ? GRADE.contourIndexMul : GRADE.contourMul;
          r *= m; g *= m; b *= m;
        }
      }
      // vignette (UV space)
      const ux = (px + 0.5) / TEX - 0.5, uy = (py + 0.5) / TEX - 0.5;
      const v = 1 - GRADE.vignette * smooth(0.30, 0.72, Math.hypot(ux, uy));
      r *= v; g *= v; b *= v;
      // soft clip into the terrain band
      const Yf = luma(r, g, b);
      if (Yf > GRADE.outHi) { const t = GRADE.outHi + (Yf - GRADE.outHi) * 0.25; const f = t / Yf; r *= f; g *= f; b *= f; }
      if (Yf < GRADE.outLo) { const add = (GRADE.outLo - Yf) * 0.6; r += add; g += add; b += add; }
      rgb[o] = clampByte(r); rgb[o + 1] = clampByte(g); rgb[o + 2] = clampByte(b);
      if ((i % 7) === 0) outY.push(luma(rgb[o], rgb[o + 1], rgb[o + 2]));
    }
  }

  // Bridges: thinner, neutral parchment (never reads as a yellow logic pin)
  const bridges = pairBridgeEndpoints(d.objects).map(([a, b]) => [
    Math.round(a.x), Math.round(a.y), Math.round(b.x), Math.round(b.y),
  ]);
  for (const [bx1, by1, bx2, by2] of bridges) {
    const p1x = (bx1 / worldW) * TEX, p1y = (1 - by1 / worldH) * TEX, p2x = (bx2 / worldW) * TEX, p2y = (1 - by2 / worldH) * TEX;
    drawThickLine(rgb, TEX, TEX, p1x, p1y, p2x, p2y, GRADE.bridgeOuterR, GRADE.bridgeOuter, 0.9);
    drawThickLine(rgb, TEX, TEX, p1x, p1y, p2x, p2y, GRADE.bridgeInnerR, GRADE.bridgeInner, 0.95);
  }
  // Structures: neutral dark ink 4x4 (was reddish 5x5 — collided with LOCKED red pins)
  for (const bl of d.buildList) {
    if (bl.owner === 0) continue;
    const bx = Math.round((bl.x / worldW) * TEX), by = Math.round((1 - bl.y / worldH) * TEX);
    for (let oy = -2; oy <= 1; oy++) for (let ox = -2; ox <= 1; ox++) {
      const px = bx + ox, py = by + oy;
      if (px >= 0 && px < TEX && py >= 0 && py < TEX) {
        const j = (py * TEX + px) * 3, a = GRADE.structureAlpha;
        for (let c = 0; c < 3; c++) rgb[j + c] = clampByte(rgb[j + c] * (1 - a) + GRADE.structureInk[c] * a);
      }
    }
  }

  const tgaName = `APMap_${spec.leaf}.tga`;
  const tgaPath = path.join(OUT_DIR, tgaName);
  writeUncompressedTga24BottomUp(tgaPath, TEX_SIZE, TEX_SIZE, rgb);

  // Also write an aspect-accurate PNG preview in build cache for quick visual audit
  const ppmPath = path.join(PREVIEW_DIR, `${spec.leaf}.ppm`);
  fs.writeFileSync(ppmPath, Buffer.concat([Buffer.from(`P6\n${TEX_SIZE} ${TEX_SIZE}\n255\n`, 'ascii'), rgb]));
  const aspW = worldW >= worldH ? 512 : Math.round(512 * (worldW / worldH));
  const aspH = worldH >= worldW ? 512 : Math.round(512 * (worldH / worldW));
  execFileSync('python', [
    '-c',
    'from PIL import Image; import sys; im=Image.open(sys.argv[1]).resize((int(sys.argv[3]),int(sys.argv[4])),Image.Resampling.LANCZOS); im.save(sys.argv[2],optimize=True)',
    ppmPath,
    path.join(PREVIEW_DIR, `${spec.leaf}.png`),
    String(aspW),
    String(aspH),
  ]);
  fs.unlinkSync(ppmPath);

  const { playerStarts, enemyCCs } = findBaseZones(d.objects, d.buildList);
  const pStart = playerStarts[0] ?? { x: 400, y: 400 };
  const enemyBuilds = d.buildList.filter(b => b.owner !== 0);
  const eRef = enemyCCs.length ? enemyCCs : enemyBuilds;
  const eBase = eRef.length
    ? {
        x: Math.round(eRef.reduce((s, c) => s + c.x, 0) / eRef.length),
        y: Math.round(eRef.reduce((s, c) => s + c.y, 0) / eRef.length),
      }
    : { x: Math.round(worldW - pStart.x), y: Math.round(worldH - pStart.y) };

  const supplies = d.objects
    .filter(o => /SupplyDock|SupplyPile|SupplyWarehouse/i.test(o.name))
    .map(o => [Math.round(o.x), Math.round(o.y)]);
  const oils = d.objects
    .filter(o => /OilDerrick/i.test(o.name))
    .map(o => [Math.round(o.x), Math.round(o.y)]);

  geometry.maps[spec.key] = {
    mapLeaf: spec.leaf,
    label: spec.label,
    mappedImage: `APMap_${spec.key}`,
    textureFile: tgaName,
    worldWidth: worldW,
    worldHeight: worldH,
    borderSize: border,
    aspect: Number((worldW / worldH).toFixed(4)),
    playerStart: [Math.round(pStart.x), Math.round(pStart.y)],
    enemyBase: [eBase.x, eBase.y],
    waterBarrierY: spec.waterBarrierY,
    bridgeCount: bridges.length,
    bridges,
    supplyDocks: supplies,
    oilDerricks: oils,
  };

  iniLines.push(
    `MappedImage APMap_${spec.key}`,
    `  Texture = ${tgaName}`,
    `  TextureWidth = ${TEX_SIZE}`,
    `  TextureHeight = ${TEX_SIZE}`,
    `  Coords = Left:0 Top:0 Right:${TEX_SIZE} Bottom:${TEX_SIZE}`,
    `  Status = NONE`,
    `End`,
    ''
  );

  console.log(`Rendered ${tgaName} (${TEX_SIZE}x${TEX_SIZE}, world ${worldW}x${worldH}, bridges=${bridges.length}, supplies=${supplies.length}, oils=${oils.length})`);
}

fs.writeFileSync(path.join(OUT_DIR, 'zz_ArchipelagoMaps.ini'), iniLines.join('\r\n'), 'ascii');
fs.writeFileSync(path.join(OUT_DIR, 'map_geometry.json'), JSON.stringify(geometry, null, 2) + '\n', 'utf8');
console.log('Done! Generated all 8 clean cluster-editor TGA textures + zz_ArchipelagoMaps.ini + map_geometry.json.');
