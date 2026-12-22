/**
 * Authentic iPhone screen corner-radius helper.
 *
 * Ratios are normalized relative to a ~393px logical screen width:
 * - Home-button models: 0
 * - Notch models: 0.115 (~45px at 393px)
 * - Dynamic Island models: 0.14 (~55px at 393px)
 * - Unknown / empty model: 0.13 (subtle modern rounded bezel)
 */

const RATIO_HOME_BUTTON = 0;
const RATIO_NOTCH = 0.115;
const RATIO_DYNAMIC_ISLAND = 0.14;
const RATIO_DEFAULT = 0.13;

const HOME_BUTTON_PRODUCT_TYPES = new Set([
  'iphone7,1',
  'iphone7,2',
  'iphone8,1',
  'iphone8,2',
  'iphone8,4',
  'iphone9,1',
  'iphone9,2',
  'iphone9,3',
  'iphone9,4',
  'iphone10,1',
  'iphone10,2',
  'iphone10,4',
  'iphone10,5',
  'iphone12,8',
  'iphone14,6',
]);

const PRODUCT_TYPE_RE = /^iphone(\d+),(\d+)$/;

/**
 * Resolve the screen corner-radius ratio for a given iPhone marketing name
 * or product_type identifier (e.g. "iPhone 15 Pro", "iPhone16,1").
 *
 * @param {string | null | undefined} model
 * @returns {number}
 */
export function resolveCornerRatio(model) {
  if (typeof model !== 'string') {
    return RATIO_DEFAULT;
  }
  const normalized = model.trim().toLowerCase();
  if (!normalized) {
    return RATIO_DEFAULT;
  }

  // Exact product_type identifier (e.g. "iPhone14,6", "iPhone15,2")
  const ptMatch = normalized.match(PRODUCT_TYPE_RE);
  if (ptMatch) {
    const major = Number(ptMatch[1]);
    const minor = Number(ptMatch[2]);
    if (HOME_BUTTON_PRODUCT_TYPES.has(normalized) || major < 10) {
      return RATIO_HOME_BUTTON;
    }
    if (major >= 16 || (major === 15 && minor >= 2)) {
      return RATIO_DYNAMIC_ISLAND;
    }
    // iPhone10,3 through iPhone14,8 (excluding SE models handled above)
    return RATIO_NOTCH;
  }

  // Home-button marketing names (checked before notch/island)
  if (/\bse\b/.test(normalized) || /\biphone\s*[4-8]s?\b/.test(normalized)) {
    return RATIO_HOME_BUTTON;
  }

  // Dynamic Island marketing names (check 14 Pro before generic 14)
  if (
    /\biphone\s*14\s*pro\b/.test(normalized) ||
    /\biphone\s*(?:1[5-9]|[2-9]\d)\b/.test(normalized) ||
    /\biphone\s*air\b/.test(normalized)
  ) {
    return RATIO_DYNAMIC_ISLAND;
  }

  // Notch marketing names
  if (/\biphone\s*(?:x[rs]?|1[1-4])\b/.test(normalized)) {
    return RATIO_NOTCH;
  }

  return RATIO_DEFAULT;
}

/**
 * Compute the screen corner radius in integer pixels, clamped to [0, 64].
 * Returns 0 for non-positive or invalid widths.
 *
 * @param {string | null | undefined} model
 * @param {number} phoneWidth
 * @returns {number}
 */
export function bezelCornerRadius(model, phoneWidth) {
  if (typeof phoneWidth !== 'number' || !Number.isFinite(phoneWidth) || phoneWidth <= 0) {
    return 0;
  }
  const ratio = resolveCornerRatio(model);
  if (ratio <= 0) {
    return 0;
  }
  return Math.max(0, Math.min(64, Math.round(phoneWidth * ratio)));
}
