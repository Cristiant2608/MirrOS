import assert from 'node:assert/strict';
import test from 'node:test';
import {connectionQuality} from '../frontend/src/connections.mjs';

test('connectionQuality classifies USB and Wi-Fi latency tiers with bounded 0..100 scores', () => {
  const usbFast = connectionQuality({latency: 12, failures: 0, stalls250ms: 0, transport: 'USB'});
  assert.equal(usbFast.tier, 'excellent');
  assert.equal(usbFast.score, 100);

  const usbMid = connectionQuality({latency: 95, failures: 0, stalls250ms: 0, transport: 'USB'});
  assert.equal(usbMid.tier, 'good');
  assert.ok(usbMid.score >= 65 && usbMid.score < 85);

  const wifiModerate = connectionQuality({latency: 95, failures: 0, stalls250ms: 0, transport: 'Wi-Fi'});
  assert.ok(wifiModerate.score > usbMid.score, 'Wi-Fi baseline tolerates slightly higher RTT than USB');

  const wifiFair = connectionQuality({latency: 190, failures: 0, stalls250ms: 1, transport: 'Wi-Fi'});
  assert.equal(wifiFair.tier, 'fair');
  assert.ok(wifiFair.score >= 40 && wifiFair.score < 65);

  const degraded = connectionQuality({latency: 260, failures: 2, stalls250ms: 3, transport: 'Wi-Fi'});
  assert.equal(degraded.tier, 'poor');
  assert.ok(degraded.score >= 0 && degraded.score < 40);
});

test('connectionQuality penalizes failures and stalls even when latency is unmeasured', () => {
  const idle = connectionQuality({latency: null, failures: 0, stalls250ms: 0, transport: 'USB'});
  assert.deepEqual(idle, {tier: 'excellent', score: 100});

  const withStalls = connectionQuality({latency: null, failures: 0, stalls250ms: 3, transport: 'Wi-Fi'});
  assert.equal(withStalls.tier, 'good');
  assert.equal(withStalls.score, 70);

  const extreme = connectionQuality({latency: 9999, failures: 50, stalls250ms: 50, transport: 'USB'});
  assert.deepEqual(extreme, {tier: 'poor', score: 0});
});
