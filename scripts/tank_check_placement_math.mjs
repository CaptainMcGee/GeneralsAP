export function centerCheck(center, spread, height, wet, cliff) {
  const samples = [{ x: center.x, y: center.y }];
  const radius = Math.max(55, spread * .55);
  for (let i = 0; i < 8; i++) samples.push({ x: center.x + Math.cos(i * Math.PI / 4) * radius,
    y: center.y + Math.sin(i * Math.PI / 4) * radius });
  const z = height(center.x, center.y);
  return samples.map(p => ({ ...p, z: height(p.x, p.y), wet: wet(p.x, p.y), cliff: cliff(p.x, p.y) }))
    .map(p => ({ ...p, passed: !p.wet && p.cliff === false && Math.abs(p.z - z) <= 10 }));
}

export function desiredRoots(center, spread, count, seed = 77, clusterIndex = 0) {
  if (!Number.isInteger(count) || count < 1 || count > 99) throw Error('Invalid root count');
  return Array.from({ length: count }, (_, ordinal) => {
    const hash = Math.imul((Math.imul((seed ^ 0x9e3779b9) >>> 0, 31) + (clusterIndex + 1) * 1024 + ordinal) >>> 0, 2654435761) >>> 0;
    const jitter = (hash % 1000 / 1000 - .5) * .44;
    const angle = .35 * (clusterIndex + 1) + 2.39996322973 * ordinal + jitter;
    const radius = spread * (.12 + .58 * Math.sqrt((ordinal + .5) / count));
    return { ordinal, hash, x: center.x + Math.cos(angle) * radius, y: center.y + Math.sin(angle) * radius };
  });
}
