import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {connectionLabel, connectionStats, manualTarget} from '../frontend/src/connections.mjs';

test('connection phases and in-flight retries remain visible in all five locales', () => {
  for (const lang of ['es', 'en', 'de', 'pt', 'fr']) {
    const t = JSON.parse(readFileSync(new URL(`../frontend/src/locales/${lang}.json`, import.meta.url)));
    const labels = ['buscando', 'seleccion', 'preparando', 'conectando', 'conectado', 'cerrando', 'pausado', 'error'].map(phase => connectionLabel({phase}, t));
    assert.ok(labels.every(Boolean), lang);
    assert.equal(new Set(labels).size, labels.length, lang);
    assert.equal(connectionLabel({phase: 'pausado', searching: true}, t), t.connections.searching);
    assert.equal(connectionLabel({phase: 'buscando', reconnecting: true}, t), t.connections.retrying);
  }
});

test('stats exclude acknowledgements and failures from the previous connection', () => {
  const initial = {acknowledged: 10, failures: 6, lastRoundTripMs: 3};
  assert.deepEqual(connectionStats(initial, initial), {latency: null, failures: 0});
  assert.deepEqual(connectionStats(initial, {...initial, failures: 7}), {latency: null, failures: 1});
  assert.deepEqual(connectionStats(initial, {...initial, acknowledged: 11, lastRoundTripMs: 3.7}), {latency: 4, failures: 0});
});

test('manual connection preserves the paired device and defaults unspecified fields in the worker', () => {
  assert.deepEqual(manualTarget(' 192.168.0.3 ', '', undefined), {ip: '192.168.0.3'});
  assert.deepEqual(manualTarget('fd00::9', '50000', 'phone'), {ip: 'fd00::9', port: 50000, udid: 'phone'});
});
