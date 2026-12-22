const {test} = require('node:test');
const assert = require('node:assert/strict');
const {EventEmitter} = require('node:events');
const {PassThrough} = require('node:stream');
const {
  CONNECTION_METHOD_RANK,
  recoveryAction,
  recommendConnectionMethod,
} = require('../desktop/connection-policy.cjs');
const {createSession} = require('../desktop/session.cjs');

test('recoveryAction evaluates USB candidate immediately during Wi-Fi reconnect backoff', () => {
  const lostWifi = {device: {udid: 'phone', connection: 'Wi-Fi'}, recordingActive: false};
  const usbCandidate = {udid: 'phone', connection: 'USB', paired: true};

  assert.equal(recoveryAction(lostWifi, usbCandidate, {onUsbInsert: 'switch'}, true), 'switch');
  assert.equal(recoveryAction(lostWifi, usbCandidate, {onUsbInsert: 'ask'}, true), 'ask');
  assert.equal(recoveryAction(lostWifi, usbCandidate, {}, true), 'ask');
  assert.equal(recoveryAction(lostWifi, usbCandidate, {onUsbInsert: 'stay'}, true), 'disconnect');
});

test('recoveryAction always asks during active recording even when USB is plugged in during Wi-Fi backoff', () => {
  const lostRecording = {device: {udid: 'phone', connection: 'Wi-Fi'}, recordingActive: true};
  const usbCandidate = {udid: 'phone', connection: 'USB', paired: true};

  assert.equal(recoveryAction(lostRecording, usbCandidate, {onUsbInsert: 'switch'}, true), 'ask');
  assert.equal(recoveryAction(lostRecording, usbCandidate, {onUsbInsert: 'stay'}, true), 'ask');
  assert.equal(recoveryAction(lostRecording, usbCandidate, {onUsbInsert: 'ask'}, true), 'ask');
});

test('recoveryAction preserves wait during Wi-Fi backoff when no alternate transport is present', () => {
  const lostWifi = {device: {udid: 'phone', connection: 'Wi-Fi'}, recordingActive: false};
  const wifiCandidate = {udid: 'phone', connection: 'Wi-Fi', paired: true};

  assert.equal(recoveryAction(lostWifi, null, {autoReconnect: true}, true), 'wait');
  assert.equal(recoveryAction(lostWifi, wifiCandidate, {autoReconnect: true}, true), 'wait');
  assert.equal(recoveryAction(lostWifi, wifiCandidate, {autoReconnect: true}, false), 'reconnect');
  assert.equal(recoveryAction(lostWifi, null, {autoReconnect: true}, false), 'discover');
});

test('recommendConnectionMethod ranks available methods in strict priority order', () => {
  const shuffled = [
    'usb-quicktime-view',
    'airplay-bluetooth',
    'coredevice-wifi',
    'airplay-view',
    'coredevice-usb',
    'usb-quicktime-bluetooth',
    'coredevice-wifi',
    'unknown-method',
  ];
  const result = recommendConnectionMethod(shuffled);
  assert.deepEqual(CONNECTION_METHOD_RANK, [
    'coredevice-usb',
    'coredevice-wifi',
    'airplay-bluetooth',
    'usb-quicktime-bluetooth',
    'airplay-view',
    'usb-quicktime-view',
  ]);
  assert.equal(result.recommended, 'coredevice-usb');
  assert.deepEqual(result.alternatives, [
    'coredevice-wifi',
    'airplay-bluetooth',
    'usb-quicktime-bluetooth',
    'airplay-view',
    'usb-quicktime-view',
  ]);
  assert.equal(result.requiresConfirmation, false);
  assert.equal(result.reason, 'best_available');

  const empty = recommendConnectionMethod([]);
  assert.deepEqual(empty, {
    recommended: null,
    alternatives: [],
    requiresConfirmation: false,
    reason: 'no_available_methods',
  });
});

test('recommendConnectionMethod requires confirmation on method switch, downgrade to view-only, and active recording', () => {
  // Switching away from currentMethod
  const switchResult = recommendConnectionMethod(
    ['coredevice-usb', 'coredevice-wifi'],
    {currentMethod: 'coredevice-wifi'},
  );
  assert.equal(switchResult.recommended, 'coredevice-usb');
  assert.deepEqual(switchResult.alternatives, ['coredevice-wifi']);
  assert.equal(switchResult.requiresConfirmation, true);
  assert.equal(switchResult.reason, 'switch_method');

  // Staying on currentMethod (no recording, no downgrade)
  const stayResult = recommendConnectionMethod(
    ['coredevice-usb', 'coredevice-wifi'],
    {currentMethod: 'coredevice-usb'},
  );
  assert.equal(stayResult.recommended, 'coredevice-usb');
  assert.equal(stayResult.requiresConfirmation, false);
  assert.equal(stayResult.reason, 'stay_current_method');

  // Downgrade from control intent to view-only
  const downgradeIntent = recommendConnectionMethod(
    ['usb-quicktime-view', 'airplay-view'],
    {intent: 'control'},
  );
  assert.equal(downgradeIntent.recommended, 'airplay-view');
  assert.deepEqual(downgradeIntent.alternatives, ['usb-quicktime-view']);
  assert.equal(downgradeIntent.requiresConfirmation, true);
  assert.equal(downgradeIntent.reason, 'downgrade_to_view_only');

  // Downgrade from control currentMethod to view-only even with view intent
  const downgradeFromControl = recommendConnectionMethod(
    ['usb-quicktime-view'],
    {intent: 'view', currentMethod: 'coredevice-wifi'},
  );
  assert.equal(downgradeFromControl.recommended, 'usb-quicktime-view');
  assert.equal(downgradeFromControl.requiresConfirmation, true);
  assert.equal(downgradeFromControl.reason, 'downgrade_to_view_only');

  // View intent without prior control method needs no confirmation
  const viewOnlyInitial = recommendConnectionMethod(['airplay-view'], {intent: 'view'});
  assert.equal(viewOnlyInitial.recommended, 'airplay-view');
  assert.equal(viewOnlyInitial.requiresConfirmation, false);
  assert.equal(viewOnlyInitial.reason, 'best_available');

  // Recording protection always requires confirmation
  const recordingStay = recommendConnectionMethod(
    ['coredevice-usb'],
    {currentMethod: 'coredevice-usb', recordingActive: true},
  );
  assert.equal(recordingStay.requiresConfirmation, true);
  assert.equal(recordingStay.reason, 'recording_active');

  const recordingInitial = recommendConnectionMethod(
    ['coredevice-usb', 'coredevice-wifi'],
    {recordingActive: true},
  );
  assert.equal(recordingInitial.requiresConfirmation, true);
  assert.equal(recordingInitial.reason, 'recording_active');
});

function sessionFixture({state: initialState = {}, now, discovery}) {
  let state = {phase: 'buscando', ...initialState};
  let healthy = true;
  let serves = 0;
  const stopWorker = async child => {
    if (!child || child.exitCode !== null) return;
    child.exitCode = 0;
    child.emit('exit', 0);
  };
  const session = createSession({
    now,
    workerArgs: args => ['fake-worker', args],
    spawnProcess: (_file, args) => {
      const child = Object.assign(new EventEmitter(), {
        stdout: new PassThrough(),
        stderr: new PassThrough(),
        pid: 1,
        exitCode: null,
      });
      if (args[0] === 'serve') {
        serves++;
        healthy = true;
      } else {
        queueMicrotask(() => {
          if (args[0] === 'status') {
            child.stdout.write(JSON.stringify(discovery()));
          }
          stopWorker(child);
        });
      }
      return child;
    },
    fetchRequest: async url => ({
      ok: true,
      json: async () => url.endsWith('/health')
        ? {healthy, reason: healthy ? 'ok' : 'transport_closed'}
        : {codec: 'fixture', description: 'fixture'},
    }),
    stopWorker,
    endSession: stopWorker,
    publish: patch => { state = {...state, ...patch}; },
    getState: () => state,
    writeLog: () => {},
  });
  return {
    session,
    state: () => state,
    serves: () => serves,
    loseTunnel: () => { healthy = false; },
  };
}

test('session switches immediately to USB during Wi-Fi reconnect backoff without waiting 30s', async () => {
  const clock = 100000;
  const wifi = {udid: 'phone', connection: 'Wi-Fi', hostname: '192.168.1.50', port: 49153, paired: true};
  const usb = {udid: 'phone', connection_type: 'USB', paired: true};
  let devices = [wifi];
  const f = sessionFixture({
    now: () => clock,
    state: {autoConnectWifi: true, onUsbInsert: 'switch'},
    discovery: () => ({devices}),
  });
  try {
    await f.session.scan();
    assert.equal(f.state().phase, 'conectado');
    assert.equal(f.state().device.connection, 'Wi-Fi');

    // Wi-Fi drops and enters reconnect backoff (clock does NOT advance).
    f.loseTunnel();
    await f.session.scan();
    assert.equal(f.state().phase, 'buscando');
    assert.equal(f.state().reconnecting, true);

    // Even if stale Wi-Fi is still listed before USB, USB triggers immediate switch.
    devices = [wifi, usb];
    await f.session.scan();
    assert.equal(f.state().phase, 'conectado');
    assert.equal(f.state().device.connection, 'USB');
    assert.equal(f.serves(), 2);
  } finally {
    await f.session.close();
  }
});

test('session asks immediately when USB is plugged in during Wi-Fi reconnect backoff while recording', async () => {
  const clock = 100000;
  const wifi = {udid: 'phone', connection: 'Wi-Fi', hostname: '192.168.1.50', port: 49153, paired: true};
  const usb = {udid: 'phone', connection_type: 'USB', paired: true};
  let devices = [wifi];
  const f = sessionFixture({
    now: () => clock,
    state: {autoConnectWifi: true, onUsbInsert: 'switch', recordingActive: true},
    discovery: () => ({devices}),
  });
  try {
    await f.session.scan();
    assert.equal(f.state().phase, 'conectado');

    f.loseTunnel();
    await f.session.scan();
    assert.equal(f.state().phase, 'buscando');

    devices = [wifi, usb];
    await f.session.scan();
    assert.equal(f.state().phase, 'seleccion');
    assert.equal(f.state().transportPrompt, 'USB');
    assert.equal(f.serves(), 1);
  } finally {
    await f.session.close();
  }
});
