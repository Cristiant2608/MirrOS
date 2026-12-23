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

test('Wave 2 telemetry, System Doctor, collapsible inspector, and usePhoneVideo contracts are wired', () => {
  const hookSrc = readFileSync(new URL('../frontend/src/hooks/usePhoneVideo.js', import.meta.url), 'utf8');
  const centerSrc = readFileSync(new URL('../frontend/src/components/ConnectionCenter.jsx', import.meta.url), 'utf8');
  const inspectorSrc = readFileSync(new URL('../frontend/src/components/InspectorContent.jsx', import.meta.url), 'utf8');
  const helpTabSrc = readFileSync(new URL('../frontend/src/components/InspectorHelpTab.jsx', import.meta.url), 'utf8');

  assert.ok(hookSrc.includes('onMetrics:') && hookSrc.includes('videoMetrics'), 'usePhoneVideo must expose videoMetrics from onMetrics');
  assert.ok(centerSrc.includes('connectionQuality') && centerSrc.includes('videoMetrics'), 'ConnectionCenter must consume videoMetrics and connectionQuality');
  assert.ok(centerSrc.includes('p95LatencyMs') && centerSrc.includes('stalls250ms') && centerSrc.includes('droppedFrames'), 'SessionMetrics must render video telemetry fields');
  assert.ok(centerSrc.includes('recommended-badge') && centerSrc.includes('s.recommended'), 'ConnectionCenter must mark optimal transport with Recommended badge');
  assert.ok(centerSrc.includes('onOpenDoctor') && centerSrc.includes('s.runDoctor'), 'ConnectionCenter must wire Run Doctor button');
  assert.ok(inspectorSrc.includes('<InspectorHelpTab') && helpTabSrc.includes('system-doctor') && helpTabSrc.includes("'/diagnostics'") && helpTabSrc.includes('s.copyFix'), 'InspectorContent must render interactive System Doctor via InspectorHelpTab');
  assert.ok(inspectorSrc.includes('inspector-collapsible'), 'InspectorContent must use collapsible details cards for secondary phone sections');
  assert.ok(inspectorSrc.includes('className="inspector-select"'), 'InspectorContent must use inspector-select class instead of inline select style');
});
