const {test} = require('node:test');
const assert = require('node:assert/strict');
const {
  DEFAULT_MAX_SESSIONS,
  createMultiSessionManager,
} = require('../desktop/multi-session.cjs');

function createFakeSession(udid, {stopImpl, startImpl, initialState = 'starting', useCloseOnly = false} = {}) {
  const session = {
    udid,
    state: initialState,
    startCalls: [],
    stopCalls: 0,
    async start(device, options) {
      session.startCalls.push({device, options});
      if (startImpl) await startImpl(device, options);
      session.state = 'connected';
    },
  };
  if (useCloseOnly) {
    session.close = async () => {
      session.stopCalls += 1;
      if (stopImpl) await stopImpl();
      session.state = 'closed';
    };
  } else {
    session.stop = async () => {
      session.stopCalls += 1;
      if (stopImpl) await stopImpl();
      session.state = 'closed';
    };
  }
  return session;
}

test('constructor validates createSlotSession and maxSessions', () => {
  assert.throws(() => createMultiSessionManager(), TypeError);
  assert.throws(() => createMultiSessionManager({createSlotSession: null}), TypeError);
  assert.throws(
    () => createMultiSessionManager({createSlotSession: () => ({}), maxSessions: 0}),
    RangeError
  );
  assert.throws(
    () => createMultiSessionManager({createSlotSession: () => ({}), maxSessions: 1.5}),
    RangeError
  );

  const manager = createMultiSessionManager({createSlotSession: () => ({})});
  assert.equal(manager.maxSessions, DEFAULT_MAX_SESSIONS);
  assert.equal(manager.maxSessions, 4);
  assert.deepEqual(manager.list(), []);
});

test('openDevice validates device.udid', async () => {
  const manager = createMultiSessionManager({
    createSlotSession: device => createFakeSession(device.udid),
  });

  await assert.rejects(() => manager.openDevice(null), /device\.udid/i);
  await assert.rejects(() => manager.openDevice({}), /device\.udid/i);
  await assert.rejects(() => manager.openDevice({udid: '   '}), /device\.udid/i);
  assert.equal(manager.size, 0);
});

test('opens 2+ independent iPhones with isolated sessions and read-only list snapshots', async () => {
  let clock = 1000;
  const changes = [];
  const createdSessions = new Map();

  const manager = createMultiSessionManager({
    now: () => (clock += 100),
    onChange: snapshot => changes.push(snapshot),
    createSlotSession: (device, options) => {
      const session = createFakeSession(device.udid);
      createdSessions.set(device.udid, session);
      return {session, windowId: options.windowId};
    },
  });

  const slotA = await manager.openDevice({udid: 'iphone-15-pro', name: 'iPhone 15 Pro'}, {windowId: 'win-1'});
  const slotB = await manager.openDevice({udid: 'iphone-16', name: 'iPhone 16'}, {windowId: 'win-2'});
  const slotC = await manager.openDevice({udid: 'iphone-se', name: 'iPhone SE'}, {windowId: 'win-3'});

  assert.equal(manager.size, 3);
  assert.notEqual(slotA.session, slotB.session);
  assert.notEqual(slotB.session, slotC.session);
  assert.equal(createdSessions.get('iphone-15-pro').startCalls.length, 1);
  assert.equal(createdSessions.get('iphone-16').startCalls.length, 1);
  assert.equal(createdSessions.get('iphone-se').startCalls.length, 1);

  const entries = manager.list();
  assert.equal(Object.isFrozen(entries), true);
  assert.equal(Object.isFrozen(entries[0]), true);
  assert.deepEqual(entries, [
    {udid: 'iphone-15-pro', windowId: 'win-1', createdAt: 1100, state: 'connected'},
    {udid: 'iphone-16', windowId: 'win-2', createdAt: 1200, state: 'connected'},
    {udid: 'iphone-se', windowId: 'win-3', createdAt: 1300, state: 'connected'},
  ]);
  assert.equal('session' in entries[0], false);
  assert.equal(changes.length, 3);
  assert.equal(changes[2].length, 3);
});

test('deduplicates repeated and concurrent openDevice calls for the same udid', async () => {
  let createCalls = 0;
  let onChangeCalls = 0;

  const manager = createMultiSessionManager({
    maxSessions: 1,
    onChange: () => {
      onChangeCalls += 1;
    },
    createSlotSession: async (device, options) => {
      createCalls += 1;
      await new Promise(resolve => setTimeout(resolve, 10));
      return {
        session: createFakeSession(device.udid),
        windowId: options.windowId,
      };
    },
  });

  // Concurrent calls for the same UDID should share a single creation.
  const [first, second] = await Promise.all([
    manager.openDevice({udid: 'dup-iphone'}, {windowId: 10}),
    manager.openDevice({udid: 'dup-iphone'}, {windowId: 20}),
  ]);

  assert.strictEqual(first, second);
  assert.equal(first.windowId, 10);
  assert.equal(createCalls, 1);
  assert.equal(onChangeCalls, 1);

  // Subsequent call for the same UDID still returns the existing slot even at maxSessions.
  const third = await manager.openDevice({udid: '  dup-iphone  '}, {windowId: 30});
  assert.strictEqual(third, first);
  assert.equal(createCalls, 1);
  assert.equal(onChangeCalls, 1);
});

test('enforces maxSessions cap and allows opening a new device after closing one', async () => {
  let createCalls = 0;
  const manager = createMultiSessionManager({
    maxSessions: 2,
    createSlotSession: (device, options) => {
      createCalls += 1;
      return {session: createFakeSession(device.udid), windowId: options.windowId};
    },
  });

  await manager.openDevice({udid: 'dev-1'}, {windowId: 1});
  await manager.openDevice({udid: 'dev-2'}, {windowId: 2});

  await assert.rejects(
    () => manager.openDevice({udid: 'dev-3'}, {windowId: 3}),
    /Maximum concurrent iPhone sessions \(2\) reached/
  );
  assert.equal(createCalls, 2);
  assert.equal(manager.size, 2);

  await manager.closeDevice('dev-1');
  assert.equal(manager.size, 1);

  const slot3 = await manager.openDevice({udid: 'dev-3'}, {windowId: 3});
  assert.equal(slot3.udid, 'dev-3');
  assert.equal(manager.size, 2);
});

test('closeDevice stops only the target iPhone and leaves sibling sessions untouched', async () => {
  const sessions = new Map();
  const changes = [];

  const manager = createMultiSessionManager({
    onChange: snapshot => changes.push(snapshot),
    createSlotSession: (device, options) => {
      const session = createFakeSession(device.udid, {
        useCloseOnly: device.udid === 'dev-b',
      });
      sessions.set(device.udid, session);
      return {session, windowId: options.windowId};
    },
  });

  await manager.openDevice({udid: 'dev-a'}, {windowId: 'w-a'});
  await manager.openDevice({udid: 'dev-b'}, {windowId: 'w-b'});
  await manager.openDevice({udid: 'dev-c'}, {windowId: 'w-c'});

  const closed = await manager.closeDevice('dev-b');
  assert.equal(closed, true);
  assert.equal(sessions.get('dev-b').stopCalls, 1);
  assert.equal(sessions.get('dev-a').stopCalls, 0);
  assert.equal(sessions.get('dev-c').stopCalls, 0);
  assert.equal(sessions.get('dev-a').state, 'connected');
  assert.equal(sessions.get('dev-c').state, 'connected');

  assert.equal(manager.has('dev-b'), false);
  assert.equal(manager.has('dev-a'), true);
  assert.equal(manager.has('dev-c'), true);
  assert.deepEqual(
    manager.list().map(item => item.udid),
    ['dev-a', 'dev-c']
  );

  // Closing an unknown or already-closed UDID is a clean no-op.
  const changeCountBefore = changes.length;
  assert.equal(await manager.closeDevice('dev-b'), false);
  assert.equal(await manager.closeDevice('unknown'), false);
  assert.equal(await manager.closeDevice(''), false);
  assert.equal(changes.length, changeCountBefore);
});

test('closeByWindow closes only the slot bound to that windowId', async () => {
  const sessions = new Map();
  const manager = createMultiSessionManager({
    createSlotSession: (device, options) => {
      const session = createFakeSession(device.udid);
      sessions.set(device.udid, session);
      return {session, windowId: options.windowId};
    },
  });

  await manager.openDevice({udid: 'dev-1'}, {windowId: 101});
  await manager.openDevice({udid: 'dev-2'}, {windowId: 202});

  assert.equal(await manager.closeByWindow(999), false);
  assert.equal(await manager.closeByWindow(null), false);
  assert.equal(manager.size, 2);

  assert.equal(await manager.closeByWindow(101), true);
  assert.equal(sessions.get('dev-1').stopCalls, 1);
  assert.equal(sessions.get('dev-2').stopCalls, 0);
  assert.deepEqual(
    manager.list().map(item => ({udid: item.udid, windowId: item.windowId})),
    [{udid: 'dev-2', windowId: 202}]
  );
});

test('stopAll concurrently stops all sessions with Promise.allSettled even when one fails', async () => {
  const stopOrder = [];
  const changes = [];
  let releaseFirst;
  const firstGate = new Promise(resolve => {
    releaseFirst = resolve;
  });

  const sessions = new Map();
  const manager = createMultiSessionManager({
    onChange: snapshot => changes.push(snapshot),
    createSlotSession: (device, options) => {
      const session = createFakeSession(device.udid, {
        stopImpl: async () => {
          stopOrder.push(`start:${device.udid}`);
          if (device.udid === 'dev-1') {
            await firstGate;
          } else if (device.udid === 'dev-2') {
            throw new Error('simulated disconnect failure');
          } else if (device.udid === 'dev-3') {
            // Proves dev-3 runs concurrently while dev-1 is still awaiting firstGate.
            releaseFirst();
          }
          stopOrder.push(`done:${device.udid}`);
        },
      });
      sessions.set(device.udid, session);
      return {session, windowId: options.windowId};
    },
  });

  await manager.openDevice({udid: 'dev-1'}, {windowId: 1});
  await manager.openDevice({udid: 'dev-2'}, {windowId: 2});
  await manager.openDevice({udid: 'dev-3'}, {windowId: 3});

  const summary = await manager.stopAll();

  assert.equal(summary.stopped, 2);
  assert.equal(summary.failed, 1);
  assert.equal(summary.results.length, 3);
  assert.equal(summary.results[0].status, 'fulfilled');
  assert.equal(summary.results[1].status, 'rejected');
  assert.match(summary.results[1].reason.message, /simulated disconnect failure/);
  assert.equal(summary.results[2].status, 'fulfilled');

  // Registry is completely cleared and onChange was notified with an empty list.
  assert.equal(manager.size, 0);
  assert.deepEqual(manager.list(), []);
  assert.deepEqual(changes[changes.length - 1], []);

  // All 3 sessions were invoked concurrently before dev-1 completed.
  assert.equal(sessions.get('dev-1').stopCalls, 1);
  assert.equal(sessions.get('dev-2').stopCalls, 1);
  assert.equal(sessions.get('dev-3').stopCalls, 1);
  assert.deepEqual(stopOrder.slice(0, 3), ['start:dev-1', 'start:dev-2', 'start:dev-3']);

  // Calling stopAll on an empty registry is a clean no-op.
  const emptySummary = await manager.stopAll();
  assert.deepEqual(emptySummary, {stopped: 0, failed: 0, results: []});
});

test('supports MirrOS createSession-style getState().phase and close() interface', async () => {
  let phase = 'preparando';
  let closeCalls = 0;

  const manager = createMultiSessionManager({
    createSlotSession: () => ({
      getState: () => ({phase}),
      close: async () => {
        closeCalls += 1;
        phase = 'pausado';
      },
    }),
  });

  await manager.openDevice({udid: 'mirros-udid'}, {windowId: 42});
  assert.equal(manager.list()[0].state, 'preparando');

  phase = 'conectado';
  assert.equal(manager.list()[0].state, 'conectado');

  await manager.closeDevice('mirros-udid');
  assert.equal(closeCalls, 1);
  assert.equal(manager.size, 0);
});

test('stopAll waits for pending opens and stops them without leaving live slots', async () => {
  let releaseCreate;
  const createGate = new Promise(resolve => {
    releaseCreate = resolve;
  });
  let createdSession = null;

  const manager = createMultiSessionManager({
    createSlotSession: async (device, options) => {
      await createGate;
      createdSession = createFakeSession(device.udid);
      return {session: createdSession, windowId: options.windowId};
    },
  });

  const openPromise = manager.openDevice({udid: 'pending-1'}, {windowId: 77});
  const stopPromise = manager.stopAll();

  releaseCreate();
  const [slot, summary] = await Promise.all([openPromise, stopPromise]);

  assert.equal(slot.state, 'closed');
  assert.equal(summary.stopped, 1);
  assert.equal(summary.failed, 0);
  assert.equal(createdSession.startCalls.length, 0);
  assert.equal(createdSession.stopCalls, 1);
  assert.equal(manager.size, 0);
  assert.deepEqual(manager.list(), []);
});
