const {test} = require('node:test');
const assert = require('node:assert/strict');
const {EventEmitter} = require('node:events');
const fs = require('node:fs');
const path = require('node:path');
const {
  DEFAULT_SERVER_NAME,
  INSTALL_HINT,
  sanitizeServerName,
  detectUxPlay,
  createAirPlayRunner,
} = require('../desktop/airplay-runner.cjs');

function createMockChild(pid = 4242) {
  const child = new EventEmitter();
  child.pid = pid;
  child.killedSignals = [];
  child.kill = signal => {
    child.killedSignals.push(signal);
    return true;
  };
  return child;
}

test('detectUxPlay discovers uxplay via which on POSIX and extracts version', () => {
  const calls = [];
  const spawnSyncImpl = (cmd, args, opts) => {
    calls.push({cmd, args, opts});
    if (cmd === 'which') {
      return {status: 0, stdout: '/usr/local/bin/uxplay\n', stderr: ''};
    }
    if (cmd === '/usr/local/bin/uxplay' && args[0] === '-v') {
      return {status: 0, stdout: 'UxPlay 1.69\n', stderr: ''};
    }
    return {status: 1, stdout: '', stderr: ''};
  };

  const result = detectUxPlay({spawnSyncImpl, platform: 'linux'});
  assert.deepEqual(result, {
    available: true,
    binary: '/usr/local/bin/uxplay',
    version: 'UxPlay 1.69',
  });
  assert.equal(calls.length, 2);
  assert.equal(calls[0].opts.timeout, 2000);
  assert.equal(calls[1].opts.timeout, 2000);
});

test('detectUxPlay uses where on Windows', () => {
  const commands = [];
  const spawnSyncImpl = (cmd, args) => {
    commands.push([cmd, args]);
    if (cmd === 'where') {
      return {status: 0, stdout: 'C:\\Tools\\uxplay.exe\r\n', stderr: ''};
    }
    return {status: 0, stdout: 'UxPlay 1.70\r\n', stderr: ''};
  };

  const result = detectUxPlay({spawnSyncImpl, platform: 'win32'});
  assert.deepEqual(result, {
    available: true,
    binary: 'C:\\Tools\\uxplay.exe',
    version: 'UxPlay 1.70',
  });
  assert.deepEqual(commands[0], ['where', ['uxplay']]);
});

test('detectUxPlay falls back to uxplay -v when locator fails', () => {
  const spawnSyncImpl = cmd => {
    if (cmd === 'which') {
      return {status: 1, stdout: '', stderr: ''};
    }
    if (cmd === 'uxplay') {
      return {status: 0, stdout: 'UxPlay 1.68\n', stderr: ''};
    }
    return {status: 1, stdout: '', stderr: ''};
  };

  const result = detectUxPlay({spawnSyncImpl, platform: 'linux'});
  assert.deepEqual(result, {
    available: true,
    binary: 'uxplay',
    version: 'UxPlay 1.68',
  });
});

test('detectUxPlay returns unavailable when uxplay is not found', () => {
  const spawnSyncImpl = () => ({status: 1, stdout: '', stderr: '', error: new Error('ENOENT')});
  const result = detectUxPlay({spawnSyncImpl, platform: 'linux'});
  assert.deepEqual(result, {available: false, binary: null, version: null});
});

test('sanitizeServerName strips unsafe characters and leading dashes', () => {
  assert.equal(sanitizeServerName(), DEFAULT_SERVER_NAME);
  assert.equal(sanitizeServerName('   '), DEFAULT_SERVER_NAME);
  assert.equal(sanitizeServerName('---'), DEFAULT_SERVER_NAME);
  assert.equal(sanitizeServerName('--evil; rm -rf /'), 'evil rm -rf');
  assert.equal(sanitizeServerName('My\nLiving\tRoom (iPhone)'), 'My Living Room (iPhone)');
  assert.equal(sanitizeServerName('A'.repeat(100)).length, 64);
});

test('createAirPlayRunner refuses cleanly with install hint when uxplay is unavailable', () => {
  let spawnCount = 0;
  const runner = createAirPlayRunner({
    detectImpl: () => ({available: false, binary: null, version: null}),
    spawnImpl: () => {
      spawnCount += 1;
      return createMockChild();
    },
  });

  const initial = runner.getStatus();
  assert.deepEqual(initial, {
    available: false,
    running: false,
    name: DEFAULT_SERVER_NAME,
    pid: null,
    error: null,
    mode: 'view-only',
  });

  const afterStart = runner.start({name: 'Studio iPhone'});
  assert.equal(spawnCount, 0);
  assert.equal(afterStart.available, false);
  assert.equal(afterStart.running, false);
  assert.equal(afterStart.pid, null);
  assert.equal(afterStart.mode, 'view-only');
  assert.equal(afterStart.error, INSTALL_HINT);
});

test('createAirPlayRunner starts with sanitized name, shell: false, and prevents duplicates', () => {
  const spawned = [];
  const child = createMockChild(9001);
  const runner = createAirPlayRunner({
    detectImpl: () => ({available: true, binary: '/usr/bin/uxplay', version: 'UxPlay 1.69'}),
    spawnImpl: (bin, args, opts) => {
      spawned.push({bin, args, opts});
      return child;
    },
  });

  const started = runner.start({name: '--Desk; `whoami` AirPlay'});
  assert.equal(spawned.length, 1);
  assert.equal(spawned[0].bin, '/usr/bin/uxplay');
  assert.deepEqual(spawned[0].args, ['-n', 'Desk whoami AirPlay']);
  assert.equal(spawned[0].opts.shell, false);
  assert.deepEqual(started, {
    available: true,
    running: true,
    name: 'Desk whoami AirPlay',
    pid: 9001,
    error: null,
    mode: 'view-only',
  });

  // Duplicate start must not spawn a second process
  const duplicate = runner.start({name: 'Another Name'});
  assert.equal(spawned.length, 1);
  assert.equal(duplicate.running, true);
  assert.equal(duplicate.pid, 9001);
  assert.equal(duplicate.name, 'Desk whoami AirPlay');
});

test('createAirPlayRunner tracks child exit and error events', () => {
  const children = [];
  const runner = createAirPlayRunner({
    detectImpl: () => ({available: true, binary: '/usr/bin/uxplay', version: 'UxPlay 1.69'}),
    spawnImpl: () => {
      const child = createMockChild(1000 + children.length);
      children.push(child);
      return child;
    },
  });

  runner.start({name: 'MirrOS TV'});
  children[0].emit('exit', 2, null);

  let status = runner.getStatus();
  assert.equal(status.running, false);
  assert.equal(status.pid, null);
  assert.match(status.error, /code 2/);

  runner.start({name: 'MirrOS TV'});
  children[1].emit('error', new Error('spawn ENOENT'));

  status = runner.getStatus();
  assert.equal(status.running, false);
  assert.equal(status.pid, null);
  assert.equal(status.error, 'spawn ENOENT');
});

test('createAirPlayRunner stop terminates process with SIGTERM and clears state', () => {
  const child = createMockChild(7777);
  const runner = createAirPlayRunner({
    detectImpl: () => ({available: true, binary: '/usr/bin/uxplay', version: 'UxPlay 1.69'}),
    spawnImpl: () => child,
  });

  runner.start({name: 'Demo AirPlay'});
  const stopped = runner.stop();
  assert.deepEqual(child.killedSignals, ['SIGTERM']);
  assert.deepEqual(stopped, {
    available: true,
    running: false,
    name: 'Demo AirPlay',
    pid: null,
    error: null,
    mode: 'view-only',
  });

  // Late exit event from stopped child does not re-introduce an error
  child.emit('exit', null, 'SIGTERM');
  assert.equal(runner.getStatus().error, null);

  // Calling stop again is a safe no-op
  const stoppedAgain = runner.stop();
  assert.equal(stoppedAgain.running, false);
  assert.deepEqual(child.killedSignals, ['SIGTERM']);
});

test('desktop main.cjs and preload.cjs wire routes and AirPlay IPC', () => {
  const mainSrc = fs.readFileSync(path.join(__dirname, '..', 'desktop', 'main.cjs'), 'utf8');
  const preloadSrc = fs.readFileSync(path.join(__dirname, '..', 'desktop', 'preload.cjs'), 'utf8');

  assert.ok(mainSrc.includes("'/location'"), "main.cjs routes must include '/location'");
  assert.ok(mainSrc.includes("'/text-size'"), "main.cjs routes must include '/text-size'");
  assert.ok(mainSrc.includes("case 'airplay-status':"), "main.cjs must handle 'airplay-status'");
  assert.ok(mainSrc.includes("case 'airplay-start':"), "main.cjs must handle 'airplay-start'");
  assert.ok(mainSrc.includes("case 'airplay-stop':"), "main.cjs must handle 'airplay-stop'");
  assert.ok(mainSrc.includes('airplay?.stop()'), 'main.cjs must stop airplay on before-quit');

  assert.ok(preloadSrc.includes("airplayStatus: () => ipcRenderer.invoke('mirros:action', 'airplay-status')"));
  assert.ok(preloadSrc.includes("startAirPlay: opts => ipcRenderer.invoke('mirros:action', 'airplay-start', opts)"));
  assert.ok(preloadSrc.includes("stopAirPlay: () => ipcRenderer.invoke('mirros:action', 'airplay-stop')"));
});
