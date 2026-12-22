import test from 'node:test';
import assert from 'node:assert/strict';
import {
  DEFAULT_KEYMAP_BINDINGS,
  KEYMAP_STORAGE_KEY,
  findKeyBinding,
  loadKeymapState,
  normalizeBinding,
  saveKeymapState,
} from '../frontend/src/keymap.mjs';

function createMemoryStorage() {
  const store = new Map();
  return {
    getItem(key) {
      return store.has(key) ? store.get(key) : null;
    },
    setItem(key, value) {
      store.set(key, String(value));
    },
    removeItem(key) {
      store.delete(key);
    },
    clear() {
      store.clear();
    },
  };
}

test('DEFAULT_KEYMAP_BINDINGS exposes standard WASD + Space bindings in valid range', () => {
  assert.ok(Array.isArray(DEFAULT_KEYMAP_BINDINGS));
  assert.ok(DEFAULT_KEYMAP_BINDINGS.length >= 5);
  const codes = DEFAULT_KEYMAP_BINDINGS.map(b => b.code);
  for (const code of ['KeyW', 'KeyA', 'KeyS', 'KeyD', 'Space']) {
    assert.ok(codes.includes(code), `Missing default binding ${code}`);
  }
  for (const b of DEFAULT_KEYMAP_BINDINGS) {
    assert.ok(b.x >= 0.02 && b.x <= 0.98);
    assert.ok(b.y >= 0.02 && b.y <= 0.98);
    assert.equal(typeof b.label, 'string');
    assert.ok(b.label.length > 0);
  }
});

test('normalizeBinding clamps coordinates to [0.02, 0.98] and rejects empty code', () => {
  assert.equal(normalizeBinding(null), null);
  assert.equal(normalizeBinding({code: '', x: 0.5, y: 0.5}), null);
  assert.equal(normalizeBinding({code: '   ', x: 0.5, y: 0.5}), null);

  const low = normalizeBinding({code: 'KeyQ', x: -0.5, y: 0});
  assert.deepEqual(low, {code: 'KeyQ', label: 'Q', x: 0.02, y: 0.02});

  const high = normalizeBinding({code: 'KeyE', label: 'Action', x: 1.5, y: 99});
  assert.deepEqual(high, {code: 'KeyE', label: 'Action', x: 0.98, y: 0.98});

  const fallbackCoords = normalizeBinding({code: 'Digit1', x: Number.NaN, y: 'bad'});
  assert.deepEqual(fallbackCoords, {code: 'Digit1', label: '1', x: 0.5, y: 0.5});
});

test('findKeyBinding returns matching binding or null', () => {
  const hit = findKeyBinding(DEFAULT_KEYMAP_BINDINGS, 'Space');
  assert.ok(hit);
  assert.equal(hit.code, 'Space');
  assert.equal(findKeyBinding(DEFAULT_KEYMAP_BINDINGS, 'KeyZ'), null);
  assert.equal(findKeyBinding(null, 'Space'), null);
  assert.equal(findKeyBinding(DEFAULT_KEYMAP_BINDINGS, ''), null);
});

test('loadKeymapState and saveKeymapState persist safely to localStorage', () => {
  const prevStorage = globalThis.localStorage;
  try {
    globalThis.localStorage = createMemoryStorage();

    const initial = loadKeymapState();
    assert.equal(initial.enabled, false);
    assert.deepEqual(initial.bindings, DEFAULT_KEYMAP_BINDINGS);

    saveKeymapState({
      enabled: true,
      bindings: [
        {code: 'KeyJ', label: 'Jump', x: 1.2, y: -0.1},
        {code: '', x: 0.5, y: 0.5},
      ],
    });

    const raw = globalThis.localStorage.getItem(KEYMAP_STORAGE_KEY);
    assert.ok(raw);
    const loaded = loadKeymapState();
    assert.equal(loaded.enabled, true);
    assert.deepEqual(loaded.bindings, [{code: 'KeyJ', label: 'Jump', x: 0.98, y: 0.02}]);

    // Corrupted JSON falls back cleanly
    globalThis.localStorage.setItem(KEYMAP_STORAGE_KEY, '{broken-json');
    const recovered = loadKeymapState();
    assert.equal(recovered.enabled, false);
    assert.deepEqual(recovered.bindings, DEFAULT_KEYMAP_BINDINGS);

    // Throwing storage does not crash
    globalThis.localStorage = {
      getItem() { throw new Error('blocked'); },
      setItem() { throw new Error('quota'); },
    };
    assert.equal(loadKeymapState().enabled, false);
    assert.doesNotThrow(() => saveKeymapState({enabled: true, bindings: []}));
  } finally {
    if (prevStorage === undefined) {
      delete globalThis.localStorage;
    } else {
      globalThis.localStorage = prevStorage;
    }
  }
});
