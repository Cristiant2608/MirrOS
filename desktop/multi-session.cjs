// Independent per-iPhone session registry for multi-window mirroring.
const DEFAULT_MAX_SESSIONS = 4;

function normalizeUdid(device) {
  if (!device || typeof device !== 'object') {
    throw new Error('A valid device with device.udid is required.');
  }
  const udid = typeof device.udid === 'string' ? device.udid.trim() : '';
  if (!udid) {
    throw new Error('A valid non-empty device.udid is required.');
  }
  return udid;
}

function resolveSessionState(slot) {
  const session = slot.session;
  if (session && typeof session.getState === 'function') {
    const current = session.getState();
    if (typeof current === 'string' && current) return current;
    if (current && typeof current.phase === 'string' && current.phase) return current.phase;
  }
  if (session && typeof session.state === 'string' && session.state) {
    return session.state;
  }
  return slot.state;
}

async function stopSlotSession(session) {
  if (!session || typeof session !== 'object') return;
  if (typeof session.stop === 'function') {
    await session.stop();
    return;
  }
  if (typeof session.close === 'function') {
    await session.close();
    return;
  }
  if (typeof session.disconnect === 'function') {
    await session.disconnect();
  }
}

function createMultiSessionManager({
  createSlotSession,
  maxSessions = DEFAULT_MAX_SESSIONS,
  onChange = () => {},
  now = Date.now,
} = {}) {
  if (typeof createSlotSession !== 'function') {
    throw new TypeError('createSlotSession must be a function.');
  }
  if (!Number.isInteger(maxSessions) || maxSessions < 1) {
    throw new RangeError('maxSessions must be a positive integer.');
  }

  const slots = new Map();
  const pending = new Map();
  let generation = 0;

  function list() {
    const items = [];
    for (const slot of slots.values()) {
      items.push(
        Object.freeze({
          udid: slot.udid,
          windowId: slot.windowId,
          createdAt: slot.createdAt,
          state: resolveSessionState(slot),
        })
      );
    }
    return Object.freeze(items);
  }

  function notify() {
    if (typeof onChange === 'function') {
      onChange(list());
    }
  }

  async function openDevice(device, options = {}) {
    const udid = normalizeUdid(device);
    const existing = slots.get(udid);
    if (existing) {
      return existing;
    }

    const inFlight = pending.get(udid);
    if (inFlight) {
      return inFlight;
    }

    if (slots.size + pending.size >= maxSessions) {
      throw new Error(`Maximum concurrent iPhone sessions (${maxSessions}) reached.`);
    }

    const openGeneration = generation;
    const creation = (async () => {
      const normalizedDevice = device.udid === udid ? device : {...device, udid};
      const created = await createSlotSession(normalizedDevice, options);
      const isWrapper = created && typeof created === 'object' && 'session' in created;
      const session = isWrapper ? created.session : created;
      if (!session || typeof session !== 'object') {
        throw new Error(`createSlotSession did not return a valid session for ${udid}.`);
      }

      const windowId = isWrapper && created.windowId !== undefined
        ? created.windowId
        : (options?.windowId ?? session.windowId ?? null);

      const initialState = isWrapper && typeof created.state === 'string'
        ? created.state
        : (typeof session.state === 'string' ? session.state : 'starting');

      const slot = {
        udid,
        session,
        windowId,
        createdAt: now(),
        state: initialState,
      };

      if (openGeneration !== generation) {
        await stopSlotSession(session);
        slot.state = 'closed';
        return slot;
      }

      if (typeof session.start === 'function' && options?.autoStart !== false) {
        await session.start(normalizedDevice, options);
        if (openGeneration !== generation) {
          await stopSlotSession(session);
          slot.state = 'closed';
          return slot;
        }
        if (slot.state === 'starting') {
          slot.state = resolveSessionState(slot) === 'starting' ? 'active' : resolveSessionState(slot);
        }
      } else if (slot.state === 'starting') {
        slot.state = 'active';
      }

      slots.set(udid, slot);
      notify();
      return slot;
    })();

    pending.set(udid, creation);
    try {
      return await creation;
    } finally {
      if (pending.get(udid) === creation) {
        pending.delete(udid);
      }
    }
  }

  async function closeDevice(udid) {
    const key = typeof udid === 'string' ? udid.trim() : '';
    if (!key) return false;
    const slot = slots.get(key);
    if (!slot) return false;

    slots.delete(key);
    slot.state = 'closing';
    try {
      await stopSlotSession(slot.session);
      slot.state = 'closed';
      return true;
    } finally {
      notify();
    }
  }

  async function closeByWindow(windowId) {
    if (windowId === undefined || windowId === null) return false;
    for (const slot of slots.values()) {
      if (slot.windowId === windowId) {
        return closeDevice(slot.udid);
      }
    }
    return false;
  }

  async function stopAll() {
    generation += 1;
    const inFlightEntries = Array.from(pending.entries());
    const activeSlots = Array.from(slots.values());
    if (activeSlots.length === 0 && inFlightEntries.length === 0) {
      return {stopped: 0, failed: 0, results: []};
    }

    slots.clear();
    for (const slot of activeSlots) {
      slot.state = 'closing';
    }

    const pendingSettled = inFlightEntries.length > 0
      ? await Promise.allSettled(inFlightEntries.map(([, promise]) => promise))
      : [];

    const settled = await Promise.allSettled(
      activeSlots.map(async slot => {
        await stopSlotSession(slot.session);
        slot.state = 'closed';
        return slot.udid;
      })
    );

    let stopped = 0;
    let failed = 0;
    const results = settled.map((outcome, index) => {
      const udid = activeSlots[index].udid;
      if (outcome.status === 'fulfilled') {
        stopped += 1;
        return {udid, status: 'fulfilled'};
      }
      failed += 1;
      return {udid, status: 'rejected', reason: outcome.reason};
    });

    for (let i = 0; i < pendingSettled.length; i += 1) {
      const udid = inFlightEntries[i][0];
      if (pendingSettled[i].status === 'fulfilled') {
        stopped += 1;
        results.push({udid, status: 'fulfilled'});
      } else {
        failed += 1;
        results.push({udid, status: 'rejected', reason: pendingSettled[i].reason});
      }
    }

    notify();
    return {stopped, failed, results};
  }

  return {
    openDevice,
    closeDevice,
    closeByWindow,
    list,
    stopAll,
    get(udid) {
      const key = typeof udid === 'string' ? udid.trim() : '';
      return key ? slots.get(key) : undefined;
    },
    has(udid) {
      const key = typeof udid === 'string' ? udid.trim() : '';
      return key ? slots.has(key) : false;
    },
    get size() {
      return slots.size;
    },
    get maxSessions() {
      return maxSessions;
    },
  };
}

module.exports = {
  DEFAULT_MAX_SESSIONS,
  createMultiSessionManager,
};
