// Drag state belongs to one BrowserWindow. Orientation survives a mode switch.
const {resizeBounds, orientedBounds} = require('./runtime.cjs');

function createFloatingControls() {
  let aspectRatio = 1264 / 2752;
  let resizing = null;

  function floatingInsets(preferences) { return {insetX: preferences.controlsVisible ? 78 : 42, insetY: 28}; }
  function floatingSize(window, screen, preferences, size = preferences.size) {
    const {insetX, insetY} = floatingInsets(preferences);
    const area = (window && !window.isDestroyed() ? screen.getDisplayMatching(window.getBounds()) : screen.getPrimaryDisplay()).workAreaSize;
    const height = Math.floor(Math.min({pequeño: 460, mediano: 620, grande: 820}[size] || 620, area.height - 32, (area.width - insetX - 32) / aspectRatio + insetY));
    return [Math.max(240, Math.ceil((height - insetY) * aspectRatio + insetX)), Math.max(360, height)];
  }

  // Return true only when the updated preferences should be saved and published.
  function apply(window, screen, preferences, name, value) {
    switch (name) {
      case 'size': if (['pequeño', 'mediano', 'grande'].includes(value)) { preferences.size = value; preferences.floatingBounds = null; if (preferences.mode === 'phone') window.setSize(...floatingSize(window, screen, preferences)); } break;
      case 'controls': {
        const previous = floatingInsets(preferences).insetX; preferences.controlsVisible = value !== false;
        if (preferences.mode === 'phone') {
          const bounds = window.getBounds();
          window.setSize(Math.max(240, bounds.width + floatingInsets(preferences).insetX - previous), bounds.height);
          const {width, height} = window.getBounds(); preferences.floatingBounds = {width, height};
        }
        break;
      }
      case 'fitHeight': {
        if (preferences.mode !== 'phone') { window.maximize(); return false; }
        const area = screen.getDisplayMatching(window.getBounds()).workArea;
        const {insetX, insetY} = floatingInsets(preferences);
        const phoneHeight = Math.min(area.height - insetY, (area.width - insetX) / aspectRatio);
        const width = Math.max(240, Math.round(phoneHeight * aspectRatio + insetX)), height = Math.round(phoneHeight + insetY);
        window.setBounds({x: Math.round(area.x + (area.width - width) / 2), y: area.y, width, height});
        preferences.floatingBounds = {width, height}; break;
      }
      case 'dimensions': {
        if (!value || !Number.isFinite(value.width) || !Number.isFinite(value.height) || value.width <= 0 || value.height <= 0 || value.width / value.height <= 0.2 || value.width / value.height >= 5) return false;
        const previousRatio = aspectRatio; aspectRatio = value.width / value.height;
        if (preferences.mode === 'phone' && !resizing && Math.abs(aspectRatio - previousRatio) > .01) {
          const bounds = window.getBounds(), area = screen.getDisplayMatching(bounds).workArea;
          window.setBounds(orientedBounds(bounds, previousRatio, aspectRatio, area, floatingInsets(preferences).insetX, floatingInsets(preferences).insetY));
          const {width, height} = window.getBounds(); preferences.floatingBounds = {width, height}; break;
        }
        return false;
      }
      case 'resizeStart': {
        if (preferences.mode !== 'phone' || !value || !['n','s','e','w','ne','nw','se','sw'].includes(value.edge) || !Number.isFinite(value.x) || !Number.isFinite(value.y)) return false;
        resizing = {edge: value.edge, x: value.x, y: value.y, bounds: window.getBounds()}; return false;
      }
      case 'resizeMove': {
        if (!resizing || !value || !Number.isFinite(value.x) || !Number.isFinite(value.y)) return false;
        const area = screen.getDisplayMatching(resizing.bounds).workArea;
        window.setBounds(resizeBounds(resizing.bounds, resizing.edge, value.x - resizing.x, value.y - resizing.y, {aspectRatio, ...floatingInsets(preferences), maxWidth: area.width, maxHeight: area.height, minX: area.x, minY: area.y, maxX: area.x + area.width, maxY: area.y + area.height})); return false;
      }
      case 'resizeEnd': {
        if (resizing && preferences.mode === 'phone') {
          resizing = null;
          const {width, height} = window.getBounds(); preferences.floatingBounds = {width, height}; break;
        }
        resizing = null; return false;
      }
      default: throw new Error('Invalid floating action');
    }
    return true;
  }

  return {floatingSize, apply, reset() { resizing = null; }};
}
module.exports = {createFloatingControls};
