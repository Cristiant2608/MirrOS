const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const {createHash} = require('node:crypto');
const {createBrightness} = require('../desktop/brightness.cjs');

function setup(t, fetchRequest) {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'mirros-brightness-'));
  const previous = process.env.MIRROS_BRIGHTNESS_DIR;
  t.after(() => {
    fs.rmSync(directory, {recursive: true, force: true});
    if (previous) process.env.MIRROS_BRIGHTNESS_DIR = previous;
    else delete process.env.MIRROS_BRIGHTNESS_DIR;
  });
  const states = [];
  const manager = createBrightness({directory, publish: state => states.push(state), writeLog() {}, fetchRequest});
  const device = {udid: 'test-phone'};
  const dir = process.env.MIRROS_BRIGHTNESS_DIR;
  fs.mkdirSync(dir);
  const file = path.join(dir, createHash('sha256').update(device.udid).digest('hex') + '.pending');
  fs.writeFileSync(file, 'My Restore');
  return {manager, device, file, states};
}

test('USB loss attempts one recovery for the affected phone without starting a stream', async t => {
  const {manager, device, file, states} = setup(t);
  const calls = [];
  const run = async args => { calls.push(args); fs.unlinkSync(file); };
  await manager.recover({udid: 'other'}, run);
  await Promise.all([manager.recover(device, run), manager.recover(device, run)]);
  assert.deepEqual(calls, [['restore-wifi', device.udid]]);
  assert.equal(manager.pending(device), false);
  assert.deepEqual(states.map(s => s.brightnessRecovering), [true, false]);
  assert.equal(states.at(-1).brightnessPending, false);
});

test('unreachable phone retains the restore name for a forced retry on reconnect', async t => {
  const calls = [];
  const {manager, device, file, states} = setup(t, async (url, request) => {
    calls.push([url, JSON.parse(request.body)]);
    fs.unlinkSync(file);
    return {ok: true, json: async () => ({status: 'ok'})};
  });
  await manager.recover(device, async () => {throw new Error('offline');});
  assert.equal(states.at(-1).brightnessPending, true);
  await manager.restore(device, 1234);
  assert.deepEqual(calls, [['http://127.0.0.1:1234/screen-dim', {action: 'restore', force: true, restoreShortcut: 'My Restore'}]]);
  assert.equal(states.at(-1).brightnessPending, false);
});

test('disabled recovery does not use the network or schedule a later restore', async t => {
  const {manager, device} = setup(t);
  let attempted = false;
  await manager.recover(device, async () => {attempted = true;}, false);
  assert.equal(attempted, false);
  assert.equal(manager.pending(device), false);
});
