import assert from 'node:assert/strict';
import test from 'node:test';
import { distanceToFootprint, cliffCell, sampledConnection, locallyStable } from '../placement_audit_geometry.mjs';

test('rotated footprint extends beyond origin; offset follows rotation', () => {
  const box = { Geometry: 'BOX', GeometryMajorRadius: '100', GeometryMinorRadius: '10' };
  assert.equal(distanceToFootprint(0, 90, { x: 0, y: 0, angle: Math.PI / 2 }, box), 0);
  assert.equal(distanceToFootprint(0, 40, { x: 0, y: 0 }, { ...box, GeometryOffset: 'X:0 Y:20 Z:0' }), 10);
  assert.equal(distanceToFootprint(40, 0, { x: 0, y: 0 }, { Geometry: 'CYLINDER', GeometryMajorRadius: '25' }), 15);
});
test('unknown or additional geometry never becomes a zero-sized safe obstacle', () => {
  assert.equal(distanceToFootprint(0, 0, { x: 0, y: 0 }, null), null);
  assert.equal(distanceToFootprint(0, 0, { x: 0, y: 0 }, { Geometry: 'BOX', GeometryMajorRadius: 'bad' }), null);
  assert.equal(distanceToFootprint(0, 0, { x: 0, y: 0 }, { AdditionalGeometry: 'BOX' }), null);
});
test('native cliff bits include border and handle byte boundaries', () => {
  const map = { width: 20, height: 4, borderSize: 1 }, bits = new Uint8Array(12);
  bits[3] = 128;
  assert.equal(cliffCell(60, 0, map, bits), true);
  assert.equal(cliffCell(70, 0, map, bits), false);
  assert.equal(cliffCell(0, 0, map, null), null);
  assert.equal(cliffCell(-30, 0, map, bits), true);
});
test('sampled ground connection rejects barriers but is not native proof', () => {
  const start = { x: 0, y: 0 }, end = { x: 100, y: 100 };
  assert.equal(sampledConnection(start, end, () => false, 100, 100), true);
  assert.equal(sampledConnection(start, end, x => x === 40, 100, 100), false);
  assert.equal(sampledConnection(start, end, (x, y) => x === 40 && y !== 60, 100, 100), true);
});
test('terrain tolerance belongs to each unit footprint, not the whole camp', () => {
  assert.equal(locallyStable(500, 500, 28, x => x * .1, () => false), true);
  assert.equal(locallyStable(500, 500, 28, x => x * .3, () => false), false);
  assert.equal(locallyStable(500, 500, 28, () => 0, x => x > 520), false);
});
