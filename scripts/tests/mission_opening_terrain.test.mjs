import assert from 'node:assert/strict';
import test from 'node:test';
import { footprintRadius, footprintSamples, survey } from '../archipelago_survey_mission_openings.mjs';

test('footprints include the full box, offset and unknown shapes', () => {
  assert.equal(footprintRadius({ Geometry: 'BOX', GeometryMajorRadius: '30', GeometryMinorRadius: '40' }), 50);
  assert.equal(footprintRadius({ Geometry: 'CYLINDER', GeometryMajorRadius: '10', GeometryOffset: 'X: 3 Y: 4 Z: 0' }), 15);
  assert.equal(footprintRadius({ Geometry: 'SPHERE', GeometryMajorRadius: '10', AdditionalGeometry: 'BOX' }), null);
  for (const value of ['bad', 'Infinity', '-3', '10000000'])
    assert.equal(footprintRadius({ Geometry: 'CYLINDER', GeometryMajorRadius: value }), null);
});

test('sampling reports wet, cliffs, unknowns, bounds and slope without granting acceptance', () => {
  const sample = (x, y) => ({ height: x, wet: x < 20, cliff: y > 55 ? null : x > 50 });
  const result = footprintSamples({ x: 40, y: 40 }, 30, sample, 60, 60);
  assert.ok(result.outOfBounds > 0);
  assert.ok(result.wetSamples > 0);
  assert.ok(result.cliffSamples > 0);
  assert.ok(result.unknownCliffSamples > 0);
  assert.ok(result.heightVariation > 0);
  assert.equal(result.nativePlacementProved, false);
  assert.equal(footprintSamples({ x: 0, y: 0 }, 1e9, sample, 100, 100), null);
  assert.equal(footprintSamples({ x: NaN, y: 0 }, 30, sample, 100, 100), null);
});

test('unrecognized audit input fails before loading any map', async () => {
  await assert.rejects(() => survey({ kind: 'other', schemaVersion: 1 }, 'nonexistent'), /source-only/);
  await assert.rejects(() => survey({ kind: 'generalsap_mission_opening_source_audit', schemaVersion: 1, launchedGame: true }, 'nonexistent'), /source-only/);
});
