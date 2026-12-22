export function distanceToFootprint(x, y, object, fields) {
  if (!fields || fields.AdditionalGeometry) return null;
  const major = Number(fields.GeometryMajorRadius), minor = Number(fields.GeometryMinorRadius ?? major);
  if (!Number.isFinite(major) || major < 0 || !Number.isFinite(minor) || minor < 0) return null;
  const type = fields.Geometry?.toUpperCase();
  if (!['BOX', 'CYLINDER', 'SPHERE'].includes(type)) return null;
  let ox = 0, oy = 0;
  if (fields.GeometryOffset) {
    const match = fields.GeometryOffset.match(/^X:\s*([-\d.]+)\s+Y:\s*([-\d.]+)\s+Z:\s*([-\d.]+)$/i);
    if (!match) return null;
    [ox, oy] = [Number(match[1]), Number(match[2])];
  }
  const angle = object.angle || 0, c = Math.cos(angle), s = Math.sin(angle);
  const dx = x - object.x, dy = y - object.y;
  const lx = dx * c + dy * s - ox, ly = -dx * s + dy * c - oy;
  if (type !== 'BOX') return Math.hypot(lx, ly) - major;
  return Math.hypot(Math.max(0, Math.abs(lx) - major), Math.max(0, Math.abs(ly) - minor));
}

export function cliffCell(x, y, heightMap, passability) {
  if (!passability?.length || passability.length % heightMap.height) return null;
  const stride = passability.length / heightMap.height;
  const ix = Math.floor(x / 10) + heightMap.borderSize, iy = Math.floor(y / 10) + heightMap.borderSize;
  if (ix < 0 || iy < 0 || ix >= heightMap.width || iy >= heightMap.height) return true;
  if ((ix >> 3) >= stride) return null;
  return Boolean(passability[iy * stride + (ix >> 3)] & (1 << (ix & 7)));
}

export function locallyStable(x, y, radius, sampleHeight, blocked) {
  const z = sampleHeight(x, y);
  if (blocked(x, y)) return false;
  for (let i = 0; i < 8; i++) {
    const a = i * Math.PI / 4, px = x + Math.cos(a) * radius, py = y + Math.sin(a) * radius;
    if (blocked(px, py) || Math.abs(sampleHeight(px, py) - z) > 6) return false;
  }
  return true;
}

// Flood fill is deliberately not native reachability: it only rejects a disconnected
// sampled corridor. It cannot establish locomotor-specific paths or dynamic access.
export function sampledConnection(start, end, blocked, width, height, step = 20) {
  const cols = Math.floor(width / step) + 1, rows = Math.floor(height / step) + 1;
  const cell = p => [Math.round(p.x / step), Math.round(p.y / step)];
  const [sx, sy] = cell(start), [ex, ey] = cell(end);
  const key = (x, y) => y * cols + x;
  if (blocked(sx * step, sy * step) || blocked(ex * step, ey * step)) return false;
  const queue = [[sx, sy]], seen = new Set([key(sx, sy)]);
  for (let at = 0; at < queue.length; at++) {
    const [x, y] = queue[at];
    if (x === ex && y === ey) return true;
    for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
      const nx = x + dx, ny = y + dy, id = key(nx, ny);
      if (nx < 0 || ny < 0 || nx >= cols || ny >= rows || seen.has(id)) continue;
      seen.add(id);
      if (!blocked(nx * step, ny * step)) queue.push([nx, ny]);
    }
  }
  return false;
}
