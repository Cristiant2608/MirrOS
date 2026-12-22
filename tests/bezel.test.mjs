import test from 'node:test';
import assert from 'node:assert/strict';
import {resolveCornerRatio, bezelCornerRadius} from '../frontend/src/bezel.mjs';

test('resolveCornerRatio maps home-button models to 0', () => {
  for (const model of [
    'iPhone SE',
    'iPhone SE (3rd generation)',
    'iPhone 8',
    'iPhone 8 Plus',
    'iPhone 7',
    'iPhone 6',
    'iPhone 6s',
    'iPhone12,8',
    'iPhone14,6',
    'iPhone10,1',
    'iPhone10,4',
  ]) {
    assert.equal(resolveCornerRatio(model), 0, `Expected 0 for ${model}`);
  }
});

test('resolveCornerRatio maps notch models to ~0.115', () => {
  for (const model of [
    'iPhone X',
    'iPhone XR',
    'iPhone XS Max',
    'iPhone 11',
    'iPhone 12 mini',
    'iPhone 13 Pro',
    'iPhone 14',
    'iPhone 14 Plus',
    'iPhone10,3',
    'iPhone12,1',
    'iPhone14,5',
    'iPhone14,7',
    'iPhone14,8',
  ]) {
    assert.equal(resolveCornerRatio(model), 0.115, `Expected 0.115 for ${model}`);
  }
});

test('resolveCornerRatio maps Dynamic Island models to ~0.14', () => {
  for (const model of [
    'iPhone 14 Pro',
    'iPhone 14 Pro Max',
    'iPhone 15',
    'iPhone 15 Pro Max',
    'iPhone 16',
    'iPhone 16 Pro',
    'iPhone 17',
    'iPhone Air',
    'iPhone15,2',
    'iPhone15,3',
    'iPhone16,1',
    'iPhone17,1',
    'iPhone18,2',
  ]) {
    assert.equal(resolveCornerRatio(model), 0.14, `Expected 0.14 for ${model}`);
  }
});

test('resolveCornerRatio falls back to 0.13 for unknown or empty models', () => {
  for (const model of ['', '   ', null, undefined, 'Unknown Device', 'iPad Pro']) {
    assert.equal(resolveCornerRatio(model), 0.13, `Expected 0.13 for ${String(model)}`);
  }
});

test('bezelCornerRadius computes authentic clamped integer px values', () => {
  assert.equal(bezelCornerRadius('iPhone SE', 393), 0);
  assert.equal(bezelCornerRadius('iPhone14,6', 393), 0);
  assert.equal(bezelCornerRadius('iPhone 13', 393), 45);
  assert.equal(bezelCornerRadius('iPhone14,8', 393), 45);
  assert.equal(bezelCornerRadius('iPhone 15 Pro', 393), 55);
  assert.equal(bezelCornerRadius('iPhone16,1', 393), 55);
  assert.equal(bezelCornerRadius('', 393), 51);

  // Clamping to [0, 64]
  assert.equal(bezelCornerRadius('iPhone 16 Pro', 1000), 64);
  assert.equal(bezelCornerRadius('iPhone 15', 200), 28);

  // Invalid / non-positive widths return 0
  assert.equal(bezelCornerRadius('iPhone 15', 0), 0);
  assert.equal(bezelCornerRadius('iPhone 15', -100), 0);
  assert.equal(bezelCornerRadius('iPhone 15', Number.NaN), 0);
  assert.equal(bezelCornerRadius('iPhone 15', Number.POSITIVE_INFINITY), 0);
  assert.equal(bezelCornerRadius('iPhone 15', undefined), 0);
});
