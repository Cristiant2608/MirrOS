const childProcess = require('node:child_process');

const DEFAULT_SERVER_NAME = 'MirrOS AirPlay';
const DETECT_TIMEOUT_MS = 2000;
const INSTALL_HINT =
  'UxPlay is not installed or not in PATH. Install it separately (e.g. `sudo apt install uxplay` on Debian/Ubuntu, `brew install uxplay` on macOS, or see https://github.com/FDH2/UxPlay) and try again.';

function firstNonEmptyLine(text) {
  if (typeof text !== 'string') return null;
  for (const line of text.split(/\r?\n/)) {
    const trimmed = line.trim();
    if (trimmed) return trimmed;
  }
  return null;
}

function sanitizeServerName(rawName) {
  if (typeof rawName !== 'string') return DEFAULT_SERVER_NAME;
  const cleaned = rawName
    .replace(/[\x00-\x1f\x7f]/g, ' ')
    .replace(/[^A-Za-z0-9 _().-]/g, '')
    .replace(/\s+/g, ' ')
    .trim()
    .replace(/^-+/, '')
    .trim()
    .slice(0, 64)
    .trim();
  return cleaned || DEFAULT_SERVER_NAME;
}

function detectUxPlay({spawnSyncImpl = childProcess.spawnSync, platform = process.platform} = {}) {
  const opts = {encoding: 'utf8', timeout: DETECT_TIMEOUT_MS, windowsHide: true};
  const locator = platform === 'win32' ? 'where' : 'which';
  let binary = null;

  try {
    const found = spawnSyncImpl(locator, ['uxplay'], opts);
    if (found && !found.error && found.status === 0) {
      binary = firstNonEmptyLine(found.stdout);
    }
  } catch {}

  const candidate = binary || 'uxplay';
  try {
    const ver = spawnSyncImpl(candidate, ['-v'], opts);
    if (ver && !ver.error && ver.status === 0) {
      const version = firstNonEmptyLine(ver.stdout) || firstNonEmptyLine(ver.stderr);
      return {available: true, binary: candidate, version};
    }
    if (binary) {
      const version = firstNonEmptyLine(ver?.stdout) || firstNonEmptyLine(ver?.stderr);
      return {available: true, binary, version};
    }
  } catch {
    if (binary) {
      return {available: true, binary, version: null};
    }
  }

  return {available: false, binary: null, version: null};
}

function createAirPlayRunner({spawnImpl = childProcess.spawn, detectImpl = () => detectUxPlay()} = {}) {
  let child = null;
  let running = false;
  let name = DEFAULT_SERVER_NAME;
  let pid = null;
  let error = null;
  let available = false;
  let binary = null;

  function refreshDetection() {
    try {
      const detected = detectImpl();
      available = Boolean(detected?.available);
      binary = available ? (detected?.binary || 'uxplay') : null;
      if (available && error === INSTALL_HINT) {
        error = null;
      }
    } catch {
      available = false;
      binary = null;
    }
  }

  function snapshot() {
    return {
      available,
      running,
      name,
      pid,
      error,
      mode: 'view-only',
    };
  }

  function getStatus() {
    if (!running) {
      refreshDetection();
    }
    return snapshot();
  }

  function start(options = {}) {
    if (running && child) {
      return snapshot();
    }

    const rawName = options && typeof options === 'object' ? options.name : undefined;
    const serverName = sanitizeServerName(rawName);
    refreshDetection();

    if (!available || !binary) {
      running = false;
      pid = null;
      child = null;
      name = serverName;
      error = INSTALL_HINT;
      return snapshot();
    }

    error = null;
    let proc;
    try {
      proc = spawnImpl(binary, ['-n', serverName], {
        stdio: 'ignore',
        shell: false,
        windowsHide: true,
      });
    } catch (spawnError) {
      running = false;
      pid = null;
      child = null;
      name = serverName;
      error = spawnError?.message || 'Failed to launch UxPlay.';
      return snapshot();
    }

    child = proc;
    running = true;
    name = serverName;
    pid = typeof proc?.pid === 'number' ? proc.pid : null;

    if (typeof proc?.once === 'function') {
      proc.once('error', err => {
        if (child !== proc) return;
        child = null;
        running = false;
        pid = null;
        error = err?.message || 'Failed to run UxPlay.';
      });

      proc.once('exit', (code, signal) => {
        if (child !== proc) return;
        child = null;
        running = false;
        pid = null;
        if (code && code !== 0) {
          error = `UxPlay exited with code ${code}.`;
        } else if (signal) {
          error = `UxPlay stopped by signal ${signal}.`;
        }
      });
    }

    return snapshot();
  }

  function stop() {
    const proc = child;
    child = null;
    running = false;
    pid = null;
    error = null;

    if (proc && typeof proc.kill === 'function') {
      try {
        proc.kill('SIGTERM');
      } catch {}
    }

    refreshDetection();
    return snapshot();
  }

  refreshDetection();

  return {
    getStatus,
    start,
    stop,
  };
}

module.exports = {
  DEFAULT_SERVER_NAME,
  INSTALL_HINT,
  sanitizeServerName,
  detectUxPlay,
  createAirPlayRunner,
};
