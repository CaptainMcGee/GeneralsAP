import test from 'node:test';
import assert from 'node:assert/strict';
import { centerCheck, desiredRoots } from '../tank_check_placement_math.mjs';

test('native center ring differs from a per-unit local terrain check', () => {
  const center = { x: 500, y: 500 };
  assert.equal(centerCheck(center, 225, x => x * .05, () => false, () => false).every(p => p.passed), true);
  assert.equal(centerCheck(center, 225, x => x * .1, () => false, () => false).every(p => p.passed), false);
  assert.equal(centerCheck(center, 225, () => 0, () => true, () => false).every(p => p.passed), false);
  assert.equal(centerCheck(center, 225, () => 0, () => false, () => null).every(p => p.passed), false);
});
test('seeded root hash uses unsigned native overflow, not floating multiplication', () => {
  const roots = desiredRoots({ x: 1000, y: 1000 }, 225, 6);
  roots.forEach((root, ordinal) => {
    const expected = Number(((BigInt(77 ^ 0x9e3779b9) * 31n + 1024n + BigInt(ordinal)) * 2654435761n) & 0xffffffffn);
    assert.equal(root.hash, expected);
    assert.ok(Math.hypot(root.x - 1000, root.y - 1000) <= 225 * .7);
  });
  assert.deepEqual(roots, desiredRoots({ x: 1000, y: 1000 }, 225, 6));
  assert.throws(() => desiredRoots({ x: 0, y: 0 }, 225, 0));
});
