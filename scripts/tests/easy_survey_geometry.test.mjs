import test from 'node:test';
import assert from 'node:assert/strict';
import { insidePolygon, nativeWaterHeight, roadEndpointOnly, staticallyClear } from '../easy_survey_geometry.mjs';
const square = {xs: [0, 10, 10, 0], ys: [0, 0, 10, 10], zs: [5, 100, 100, 100], water: true};
test('native water uses first vertex, not highest vertex or terrain scale', () => {
  assert.equal(nativeWaterHeight(3, 3, [square]), 5);
});
test('highest containing first-vertex level wins; outside is dry', () => {
  assert.equal(nativeWaterHeight(3, 3, [square, {...square, zs: [9, 9, 9, 9]}]), 9);
  assert.equal(nativeWaterHeight(15, 3, [square]), -Infinity);
});
test('river-only and non-water camera polygons do not invent native water', () => {
  assert.equal(nativeWaterHeight(3, 3, [{...square, water: false, river: true}]), -Infinity);
});
test('road markers are excluded but bridge flags remain', () => {
  assert.equal(roadEndpointOnly(2), true);
  assert.equal(roadEndpointOnly(4), true);
  assert.equal(roadEndpointOnly(0x12), false);
  assert.equal(roadEndpointOnly(0x20), false);
});
test('concave polygon excludes its notch', () => {
  const polygon = {xs: [0, 10, 10, 4, 4, 0], ys: [0, 0, 4, 4, 10, 10]};
  assert.equal(insidePolygon(2, 7, polygon), true);
  assert.equal(insidePolygon(7, 7, polygon), false);
});
test('clearance cannot pass with wet or uneven surrounding ground', () => {
  const dry = {heightVariation: 3, nearestDistance: 700, wetSamples: 0};
  assert.equal(staticallyClear(dry), true);
  assert.equal(staticallyClear({...dry, wetSamples: 1}), false);
  assert.equal(staticallyClear({...dry, heightVariation: 6}), false);
  assert.equal(staticallyClear({...dry, nearestDistance: 649}), false);
});
