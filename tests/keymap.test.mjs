import test from 'node:test';
import assert from 'node:assert/strict';
import {
  DEFAULT_KEYMAP_BINDINGS,
  KEYMAP_STORAGE_KEY,
  createKeymapProfile,
  deleteKeymapProfile,
  findKeyBinding,
  loadKeymapState,
  normalizeBinding,
  resolveProfileForApp,
  saveKeymapState,
  selectKeymapProfile,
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

test('legacy localStorage state migrates seamlessly into default profile', () => {
  const prevStorage = globalThis.localStorage;
  try {
    globalThis.localStorage = createMemoryStorage();
    globalThis.localStorage.setItem(
      KEYMAP_STORAGE_KEY,
      JSON.stringify({
        enabled: true,
        bindings: [{code: 'KeyF', label: 'Fire', x: 0.9, y: 0.75}],
      }),
    );

    const migrated = loadKeymapState();
    assert.equal(migrated.enabled, true);
    assert.equal(migrated.activeProfileId, 'default');
    assert.ok(migrated.profiles.default);
    assert.equal(migrated.profiles.default.id, 'default');
    assert.equal(migrated.profiles.default.name, 'Default');
    assert.equal(migrated.profiles.default.bundleId, '');
    assert.deepEqual(migrated.profiles.default.bindings, [
      {code: 'KeyF', label: 'Fire', x: 0.9, y: 0.75},
    ]);
    assert.deepEqual(migrated.bindings, migrated.profiles.default.bindings);
  } finally {
    if (prevStorage === undefined) {
      delete globalThis.localStorage;
    } else {
      globalThis.localStorage = prevStorage;
    }
  }
});

test('createKeymapProfile, selectKeymapProfile, and deleteKeymapProfile manage profiles safely', () => {
  const initial = saveKeymapState({enabled: true, bindings: [{code: 'KeyW', label: 'W', x: 0.25, y: 0.7}]});

  // Deleting the only profile is a no-op
  const unchanged = deleteKeymapProfile(initial, 'default');
  assert.equal(Object.keys(unchanged.profiles).length, 1);
  assert.equal(unchanged.activeProfileId, 'default');

  // Create a new profile and ensure bindings stay synced and original state is not mutated
  const withGame = createKeymapProfile(initial, {name: 'FPS Game', bundleId: 'com.example.fps'});
  assert.equal(Object.keys(initial.profiles).length, 1);
  assert.equal(Object.keys(withGame.profiles).length, 2);
  const gameId = withGame.activeProfileId;
  assert.equal(gameId, 'fps-game');
  assert.equal(withGame.profiles[gameId].name, 'FPS Game');
  assert.equal(withGame.profiles[gameId].bundleId, 'com.example.fps');
  assert.deepEqual(withGame.bindings, withGame.profiles[gameId].bindings);

  // Duplicate names get unique ids
  const withGame2 = createKeymapProfile(withGame, {name: 'FPS Game'});
  assert.equal(withGame2.activeProfileId, 'fps-game-2');
  assert.equal(Object.keys(withGame2.profiles).length, 3);

  // Switching back syncs top-level bindings to the selected profile
  const backToDefault = selectKeymapProfile(withGame2, 'default');
  assert.equal(backToDefault.activeProfileId, 'default');
  assert.deepEqual(backToDefault.bindings, [{code: 'KeyW', label: 'W', x: 0.25, y: 0.7}]);

  // Unknown profileId leaves state unchanged
  const missing = selectKeymapProfile(backToDefault, 'nonexistent');
  assert.equal(missing.activeProfileId, 'default');

  // Deleting the active profile falls back to the first remaining profile
  const switched = selectKeymapProfile(withGame2, 'fps-game');
  const afterDeleteActive = deleteKeymapProfile(switched, 'fps-game');
  assert.ok(!afterDeleteActive.profiles['fps-game']);
  assert.equal(afterDeleteActive.activeProfileId, 'default');
  assert.deepEqual(afterDeleteActive.bindings, afterDeleteActive.profiles.default.bindings);

  // Cannot delete down to zero profiles
  const oneLeft = deleteKeymapProfile(afterDeleteActive, 'fps-game-2');
  assert.equal(Object.keys(oneLeft.profiles).length, 1);
  const stillOne = deleteKeymapProfile(oneLeft, oneLeft.activeProfileId);
  assert.equal(Object.keys(stillOne.profiles).length, 1);
});

test('resolveProfileForApp matches bundleId or falls back to active profile', () => {
  let state = {
    enabled: true,
    activeProfileId: 'default',
    profiles: {
      default: {id: 'default', name: 'Default', bundleId: '', bindings: [{code: 'Space', label: 'Space', x: 0.8, y: 0.8}]},
      racing: {id: 'racing', name: 'Racing', bundleId: 'com.example.race', bindings: [{code: 'KeyW', label: 'Gas', x: 0.85, y: 0.85}]},
    },
  };

  assert.equal(resolveProfileForApp(state, 'com.example.race').id, 'racing');
  assert.equal(resolveProfileForApp(state, '  com.example.race  ').id, 'racing');
  assert.equal(resolveProfileForApp(state, 'com.example.unknown').id, 'default');
  assert.equal(resolveProfileForApp(state, '').id, 'default');
  assert.equal(resolveProfileForApp(state, null).id, 'default');

  state = selectKeymapProfile(state, 'racing');
  assert.equal(resolveProfileForApp(state, 'com.example.other').id, 'racing');
});
