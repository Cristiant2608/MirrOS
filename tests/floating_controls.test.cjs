const test = require('node:test');
const assert = require('node:assert/strict');
const {createFloatingControls} = require('../desktop/floating-controls.cjs');

function makeScreen(workArea = {x: 0, y: 0, width: 1920, height: 1080}) {
  return {
    getPrimaryDisplay: () => ({workArea, workAreaSize: {width: workArea.width, height: workArea.height}}),
    getDisplayMatching: () => ({workArea, workAreaSize: {width: workArea.width, height: workArea.height}}),
  };
}

function makeWindow(initial = {x: 100, y: 100, width: 340, height: 620}) {
  let bounds = {...initial};
  return {
    isDestroyed: () => false,
    getBounds: () => ({...bounds}),
    setBounds: next => { bounds = {...next}; },
    setSize: (width, height) => { bounds = {...bounds, width, height}; },
    maximize: () => { bounds = {x: 0, y: 0, width: 1920, height: 1080}; },
  };
}

test('floatingSize respects size presets and controlsVisible inset', () => {
  const fc = createFloatingControls();
  const screen = makeScreen();
  const win = makeWindow();
  const prefs = {mode: 'phone', size: 'mediano', controlsVisible: true, floatingBounds: null};

  const [wExpanded, hExpanded] = fc.floatingSize(win, screen, prefs, 'mediano');
  const [wCollapsed, hCollapsed] = fc.floatingSize(win, screen, {...prefs, controlsVisible: false}, 'mediano');
  const [, hSmall] = fc.floatingSize(win, screen, prefs, 'pequeño');
  const [, hLarge] = fc.floatingSize(win, screen, prefs, 'grande');

  assert.equal(hExpanded, hCollapsed);
  assert.ok(wExpanded > wCollapsed);
  assert.ok(hSmall < hExpanded && hExpanded < hLarge);
});

test('apply controls toggles rail width and updates floatingBounds', () => {
  const fc = createFloatingControls();
  const screen = makeScreen();
  const win = makeWindow({x: 10, y: 10, width: 350, height: 620});
  const prefs = {mode: 'phone', size: 'mediano', controlsVisible: true, floatingBounds: {width: 350, height: 620}};

  assert.equal(fc.apply(win, screen, prefs, 'controls', false), true);
  assert.equal(prefs.controlsVisible, false);
  assert.equal(win.getBounds().width, 350 - (78 - 42));
  assert.deepEqual(prefs.floatingBounds, {width: win.getBounds().width, height: 620});
});

test('apply dimensions switches orientation when aspect ratio changes significantly', () => {
  const fc = createFloatingControls();
  const screen = makeScreen();
  const win = makeWindow({x: 100, y: 100, width: 350, height: 620});
  const prefs = {mode: 'phone', size: 'mediano', controlsVisible: true, floatingBounds: null};

  assert.equal(fc.apply(win, screen, prefs, 'dimensions', {width: 2752, height: 1264}), true);
  assert.ok(win.getBounds().width > win.getBounds().height);
  assert.equal(fc.apply(win, screen, prefs, 'dimensions', {width: -1, height: 100}), false);
});

test('fitHeight fills workArea height and centers horizontally', () => {
  const fc = createFloatingControls();
  const screen = makeScreen({x: 0, y: 0, width: 1920, height: 1000});
  const win = makeWindow({x: 0, y: 0, width: 340, height: 620});
  const prefs = {mode: 'phone', size: 'mediano', controlsVisible: true, floatingBounds: null};

  assert.equal(fc.apply(win, screen, prefs, 'fitHeight'), true);
  assert.equal(win.getBounds().height, 1000);
  assert.equal(win.getBounds().y, 0);
  assert.ok(win.getBounds().x > 0);
});

test('resizeStart, resizeMove, and resizeEnd preserve bounds persistence cleanly', () => {
  const fc = createFloatingControls();
  const screen = makeScreen();
  const win = makeWindow({x: 100, y: 100, width: 350, height: 620});
  const prefs = {mode: 'phone', size: 'mediano', controlsVisible: true, floatingBounds: null};

  assert.equal(fc.apply(win, screen, prefs, 'resizeStart', {edge: 'se', x: 450, y: 720}), false);
  assert.equal(fc.apply(win, screen, prefs, 'resizeMove', {x: 500, y: 800}), false);
  assert.equal(fc.apply(win, screen, prefs, 'resizeEnd'), true);
  assert.deepEqual(prefs.floatingBounds, {width: win.getBounds().width, height: win.getBounds().height});
  assert.equal(fc.apply(win, screen, prefs, 'resizeEnd'), false);
});
