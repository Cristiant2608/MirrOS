const test = require('node:test');
const assert = require('node:assert/strict');
const {registerDesktopIpc} = require('../desktop/ipc.cjs');

function createHarness(initialState) {
  const handlers = new Map();
  const knownWindows = new Map();
  let state = {...initialState};
  const dispatched = [];

  const ipcMain = {
    handle(channel, fn) {
      handlers.set(channel, fn);
    },
  };
  const BrowserWindow = {
    fromWebContents(webContents) {
      return knownWindows.get(webContents) || null;
    },
  };
  const readState = () => ({ok: true});
  const dispatch = (name, value) => {
    dispatched.push({name, value});
    return {dispatched: name};
  };

  registerDesktopIpc({
    ipcMain,
    BrowserWindow,
    current: () => state,
    readState,
    dispatch,
  });

  return {
    handlers,
    knownWindows,
    dispatched,
    setState(next) {
      state = next;
    },
  };
}

test('registers mirros:state and mirros:action handlers', () => {
  const active = {webContents: {id: 1}};
  const h = createHarness({window: active, switching: false, quitting: false});
  assert.equal(typeof h.handlers.get('mirros:state'), 'function');
  assert.equal(typeof h.handlers.get('mirros:action'), 'function');
  assert.deepEqual(h.handlers.get('mirros:state')(), {ok: true});
});

test('dispatches action from active window', () => {
  const active = {webContents: {id: 1}};
  const h = createHarness({window: active, switching: false, quitting: false});
  const res = h.handlers.get('mirros:action')({sender: active.webContents}, 'volume', 5);
  assert.deepEqual(res, {dispatched: 'volume'});
  assert.deepEqual(h.dispatched, [{name: 'volume', value: 5}]);
});

test('reads active window dynamically after renderer replacement', () => {
  const first = {webContents: {id: 1}};
  const second = {webContents: {id: 2}};
  const h = createHarness({window: first, switching: false, quitting: false});
  const action = h.handlers.get('mirros:action');

  h.setState({window: second, switching: false, quitting: false});
  assert.throws(() => action({sender: first.webContents}, 'home'), /Unauthorized window/);
  assert.deepEqual(action({sender: second.webContents}, 'home', true), {dispatched: 'home'});
  assert.deepEqual(h.dispatched, [{name: 'home', value: true}]);
});

test('returns null during mode switch for a known BrowserWindow sender', () => {
  const active = {webContents: {id: 2}};
  const old = {webContents: {id: 1}};
  const h = createHarness({window: active, switching: true, quitting: false});
  h.knownWindows.set(old.webContents, old);

  const res = h.handlers.get('mirros:action')({sender: old.webContents}, 'tap', {x: 1, y: 2});
  assert.equal(res, null);
  assert.equal(h.dispatched.length, 0);
});

test('throws Unauthorized window during mode switch for unknown sender', () => {
  const active = {webContents: {id: 2}};
  const outsider = {id: 99};
  const h = createHarness({window: active, switching: true, quitting: false});

  assert.throws(() => h.handlers.get('mirros:action')({sender: outsider}, 'tap'), /Unauthorized window/);
  assert.equal(h.dispatched.length, 0);
});

test('returns null when quitting or when there is no active window', () => {
  const outsider = {id: 7};
  const active = {webContents: {id: 1}};
  const h = createHarness({window: active, switching: false, quitting: true});
  assert.equal(h.handlers.get('mirros:action')({sender: outsider}, 'lock'), null);

  h.setState({window: null, switching: false, quitting: false});
  assert.equal(h.handlers.get('mirros:action')({sender: outsider}, 'lock'), null);
  assert.equal(h.dispatched.length, 0);
});

test('throws Unauthorized window for non-active sender in normal state', () => {
  const active = {webContents: {id: 1}};
  const outsider = {id: 42};
  const h = createHarness({window: active, switching: false, quitting: false});
  assert.throws(() => h.handlers.get('mirros:action')({sender: outsider}, 'reset'), /Unauthorized window/);
  assert.equal(h.dispatched.length, 0);
});
