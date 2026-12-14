// Only the backend knows whether a shortcut was sent. Its per-phone marker
// survives a worker crash and is removed on successful restore, never on timeout.
const {createHash} = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const {deviceRequest} = require('./device-request.cjs');

function createBrightness({directory, publish, writeLog, fetchRequest = fetch}) {
  const folder = path.join(directory, 'brightness');
  process.env.MIRROS_BRIGHTNESS_DIR = folder;
  const recoveries = new Map();
  const file = device => path.join(folder, createHash('sha256').update(device.udid).digest('hex') + '.pending');
  const pending = device => Boolean(device?.udid && fs.existsSync(file(device)));
  function report(device, recovering) {
    const waiting = pending(device);
    publish({brightnessPending: waiting, brightnessRecovering: recovering});
    if (waiting && !recovering) writeLog('Brightness recovery pending. Reconnect this iPhone or run its restore shortcut.\n');
  }

  async function restore(device, port) {
    await recoveries.get(device.udid);
    if (!pending(device)) return;
    report(device, true);
    try {
      const restoreShortcut = fs.readFileSync(file(device), 'utf8');
      await deviceRequest(fetchRequest, port, '/screen-dim', {action: 'restore', force: true, restoreShortcut});
    } finally { report(device, false); }
  }

  async function recover(device, workerResult, enabled = true) {
    if (!pending(device)) return;
    if (recoveries.has(device.udid)) return recoveries.get(device.udid);
    if (!enabled) {
      try { fs.rmSync(file(device), {force: true}); }
      catch { writeLog('Could not clear the brightness recovery marker.\n'); }
      report(device, false);
      return;
    }
    report(device, true);
    const attempt = Promise.resolve().then(() => workerResult(['restore-wifi', device.udid], 18000))
      .catch(() => { /* The phone may be offline. The next connection will retry. */ })
      .finally(() => { recoveries.delete(device.udid); report(device, false); });
    recoveries.set(device.udid, attempt);
    return attempt;
  }

  return {pending, recover, restore};
}
module.exports = {createBrightness};
