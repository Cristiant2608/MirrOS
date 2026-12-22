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

export function loadKeymapState() {
  const fallback = {enabled: false, bindings: cloneDefaultBindings()};
  try {
    const storage = globalThis?.localStorage;
    if (!storage || typeof storage.getItem !== 'function') return fallback;
    const raw = storage.getItem(KEYMAP_STORAGE_KEY);
    if (!raw) return fallback;
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object') return fallback;
    return {
      enabled: Boolean(parsed.enabled),
      bindings: Array.isArray(parsed.bindings)
        ? sanitizeBindings(parsed.bindings)
        : cloneDefaultBindings(),
    };
  } catch {
    return fallback;
  }
}

export function saveKeymapState(state) {
  const normalized = {
    enabled: Boolean(state?.enabled),
    bindings: sanitizeBindings(state?.bindings),
  };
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
