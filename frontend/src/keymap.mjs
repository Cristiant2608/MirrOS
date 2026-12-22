export const KEYMAP_STORAGE_KEY = 'mirros.keymap';

export const DEFAULT_KEYMAP_BINDINGS = [
  {code: 'KeyW', label: 'W', x: 0.25, y: 0.70},
  {code: 'KeyA', label: 'A', x: 0.15, y: 0.80},
  {code: 'KeyS', label: 'S', x: 0.25, y: 0.88},
  {code: 'KeyD', label: 'D', x: 0.35, y: 0.80},
  {code: 'Space', label: 'Space', x: 0.82, y: 0.80},
];

function clampCoord(value, fallback = 0.5) {
  const num = Number(value);
  if (!Number.isFinite(num)) return fallback;
  return Math.min(0.98, Math.max(0.02, num));
}

function defaultLabelForCode(code) {
  if (code.startsWith('Key') && code.length === 4) return code.slice(3);
  if (code.startsWith('Digit') && code.length === 6) return code.slice(5);
  return code;
}

export function normalizeBinding(raw) {
  if (!raw || typeof raw !== 'object') return null;
  const code = typeof raw.code === 'string' ? raw.code.trim() : '';
  if (!code) return null;
  const labelRaw = typeof raw.label === 'string' ? raw.label.trim() : '';
  const label = labelRaw || defaultLabelForCode(code);
  const x = clampCoord(raw.x, 0.5);
  const y = clampCoord(raw.y, 0.5);
  return {code, label, x, y};
}

function cloneDefaultBindings() {
  return DEFAULT_KEYMAP_BINDINGS.map(binding => ({...binding}));
}

function cloneBindings(list) {
  return list.map(binding => ({...binding}));
}

function sanitizeBindings(list) {
  if (!Array.isArray(list)) return cloneDefaultBindings();
  const seen = new Set();
  const out = [];
  for (const item of list) {
    const normalized = normalizeBinding(item);
    if (!normalized || seen.has(normalized.code)) continue;
    seen.add(normalized.code);
    out.push(normalized);
  }
  return out;
}

function makeDefaultProfile(bindings = cloneDefaultBindings()) {
  return {
    id: 'default',
    name: 'Default',
    bundleId: '',
    bindings: sanitizeBindings(bindings),
  };
}

function normalizeState(raw) {
  const enabled = Boolean(raw?.enabled);
  const rawProfiles = raw?.profiles;
  const hasProfiles = rawProfiles && typeof rawProfiles === 'object' && !Array.isArray(rawProfiles);

  const profiles = {};
  if (hasProfiles) {
    for (const [key, value] of Object.entries(rawProfiles)) {
      if (!value || typeof value !== 'object') continue;
      const id = (typeof value.id === 'string' && value.id.trim()) || key.trim();
      if (!id) continue;
      const name = (typeof value.name === 'string' && value.name.trim()) || id;
      const bundleId = typeof value.bundleId === 'string' ? value.bundleId.trim() : '';
      const bindings = Array.isArray(value.bindings)
        ? sanitizeBindings(value.bindings)
        : cloneDefaultBindings();
      profiles[id] = {id, name, bundleId, bindings};
    }
  }

  const profileIds = Object.keys(profiles);
  if (profileIds.length === 0) {
    const fallbackBindings = Array.isArray(raw?.bindings)
      ? sanitizeBindings(raw.bindings)
      : cloneDefaultBindings();
    const defaultProfile = makeDefaultProfile(fallbackBindings);
    profiles[defaultProfile.id] = defaultProfile;
  }

  const finalIds = Object.keys(profiles);
  const requestedActive = typeof raw?.activeProfileId === 'string' ? raw.activeProfileId.trim() : '';
  const activeProfileId = requestedActive && profiles[requestedActive] ? requestedActive : finalIds[0];
  const activeBindings = cloneBindings(profiles[activeProfileId].bindings);

  return {
    enabled,
    bindings: activeBindings,
    activeProfileId,
    profiles,
  };
}

function makeProfileId(name, existingProfiles) {
  const slug = String(name || '')
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '') || 'profile';
  if (!existingProfiles[slug]) return slug;
  let index = 2;
  while (existingProfiles[`${slug}-${index}`]) {
    index += 1;
  }
  return `${slug}-${index}`;
}

export function createKeymapProfile(state, {name, bundleId = ''} = {}) {
  const current = normalizeState(state);
  const count = Object.keys(current.profiles).length;
  const trimmedName = (typeof name === 'string' && name.trim()) || `Profile ${count + 1}`;
  const trimmedBundleId = typeof bundleId === 'string' ? bundleId.trim() : '';
  const id = makeProfileId(trimmedName, current.profiles);
  const bindings = cloneDefaultBindings();
  const nextProfiles = {
    ...current.profiles,
    [id]: {
      id,
      name: trimmedName,
      bundleId: trimmedBundleId,
      bindings,
    },
  };
  return {
    enabled: current.enabled,
    bindings: cloneBindings(bindings),
    activeProfileId: id,
    profiles: nextProfiles,
  };
}

export function selectKeymapProfile(state, profileId) {
  const current = normalizeState(state);
  if (typeof profileId !== 'string' || !current.profiles[profileId]) {
    return current;
  }
  return {
    enabled: current.enabled,
    bindings: cloneBindings(current.profiles[profileId].bindings),
    activeProfileId: profileId,
    profiles: current.profiles,
  };
}

export function deleteKeymapProfile(state, profileId) {
  const current = normalizeState(state);
  const ids = Object.keys(current.profiles);
  if (ids.length <= 1 || typeof profileId !== 'string' || !current.profiles[profileId]) {
    return current;
  }
  const nextProfiles = {...current.profiles};
  delete nextProfiles[profileId];
  const remainingIds = Object.keys(nextProfiles);
  const nextActiveId = current.activeProfileId === profileId
    ? remainingIds[0]
    : current.activeProfileId;
  return {
    enabled: current.enabled,
    bindings: cloneBindings(nextProfiles[nextActiveId].bindings),
    activeProfileId: nextActiveId,
    profiles: nextProfiles,
  };
}

export function resolveProfileForApp(state, bundleId) {
  const current = normalizeState(state);
  const target = typeof bundleId === 'string' ? bundleId.trim() : '';
  if (target) {
    for (const profile of Object.values(current.profiles)) {
      if (profile.bundleId && profile.bundleId === target) {
        return profile;
      }
    }
  }
  return current.profiles[current.activeProfileId];
}

export function loadKeymapState() {
  const fallback = normalizeState({enabled: false, bindings: cloneDefaultBindings()});
  try {
    const storage = globalThis?.localStorage;
    if (!storage || typeof storage.getItem !== 'function') return fallback;
    const raw = storage.getItem(KEYMAP_STORAGE_KEY);
    if (!raw) return fallback;
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object') return fallback;
    return normalizeState(parsed);
  } catch {
    return fallback;
  }
}

export function saveKeymapState(state) {
  const normalized = normalizeState(state);
  try {
    const storage = globalThis?.localStorage;
    if (storage && typeof storage.setItem === 'function') {
      storage.setItem(KEYMAP_STORAGE_KEY, JSON.stringify(normalized));
    }
  } catch {}
  return normalized;
}

export function findKeyBinding(bindings, code) {
  if (!Array.isArray(bindings) || typeof code !== 'string' || !code) return null;
  return bindings.find(binding => binding && binding.code === code) || null;
}
