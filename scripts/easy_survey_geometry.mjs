export function insidePolygon(x, y, polygon) {
  let inside = false;
  const {xs, ys} = polygon;
  for (let i = 0, j = xs.length - 1; i < xs.length; j = i++)
    if ((ys[i] > y) !== (ys[j] > y) && x < (xs[j] - xs[i]) * (y - ys[i]) / (ys[j] - ys[i]) + xs[i]) inside = !inside;
  return inside;
}

export function nativeWaterHeight(x, y, polygons) {
  // W3DWater::getWaterHeight: first-vertex world Z, highest containing water
  // polygon; a river-only flag does not itself make a native water area.
  let height = -Infinity;
  for (const polygon of polygons)
    if (polygon.water && polygon.zs.length && insidePolygon(x, y, polygon) && polygon.zs[0] >= 0)
      height = Math.max(height, polygon.zs[0]);
  return height;
}

export function roadEndpointOnly(flags) {
  return Boolean((flags & 0x06) && !(flags & 0x30));
}

export function staticallyClear({heightVariation, nearestDistance, wetSamples}) {
  return Number.isFinite(heightVariation) && heightVariation <= 5 && nearestDistance >= 650 && wetSamples === 0;
}
