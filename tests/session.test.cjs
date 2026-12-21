const {test} = require('node:test');
const assert = require('node:assert/strict');
const {createSession} = require('../desktop/session.cjs');
const {EventEmitter} = require('node:events');
const {PassThrough} = require('node:stream');

function fixture(code) {
  let state = {phase:'buscando'}, calls = 0;
  const session = createSession({
    workerArgs: args => {
      calls++;
      assert.deepEqual(args, ['status']);
      return [process.execPath, ['-e', code]];
    },
    publish: patch => {state = {...state, ...patch};},
    getState: () => state,
    writeLog: () => {},
  });
  return {session, state: () => state, calls: () => calls};
}

test('paused session never reconnects from a background scan', async () => {
  const f = fixture('console.log(JSON.stringify({devices:[]}))');
  try {
    await f.session.scan();
    assert.equal(f.calls(), 1);
    await f.session.disconnect();
    await f.session.scan();
    assert.equal(f.state().phase, 'pausado');
    assert.equal(f.calls(), 1);
    await f.session.retry();
    assert.equal(f.calls(), 2);
  } finally {await f.session.close();}
});

test('multiple phones require selection and reject an unknown device', async () => {
  const f = fixture('console.log(JSON.stringify({devices:[{udid:"one"},{udid:"two"}]}))');
  try {
    await f.session.scan();
    assert.equal(f.state().phase, 'seleccion');
    await f.session.select('unknown');
    assert.equal(f.calls(), 1);
    assert.equal(f.session.port, null);
  } finally {await f.session.close();}
});

test('closing cancels an outstanding scan and prevents future workers', async () => {
  const f = fixture('setTimeout(()=>console.log(JSON.stringify({devices:[]})),10000)');
  const scan = f.session.scan();
  await f.session.close();
  await scan;
  await f.session.scan();
  assert.equal(f.calls(), 1);
  assert.equal(f.session.port, null);
});

function connectedFixture(options = {}) {
  let state = {phase:'buscando', ...(options.state || {})}, healthy = true, serves = 0;
  let healthReply;
  const active = new Set();
  const stopWorker = async child => {
    if (!child || child.exitCode !== null) return;
    active.delete(child); child.exitCode = 0; child.emit('exit', 0);
  };
  const session = createSession({
    now: options.now,
    brightness: options.brightness,
    getDevicePrefs: options.getDevicePrefs,
    workerArgs: args => ['fake-worker', args],
    spawnProcess: (_file, args) => {
      const child = Object.assign(new EventEmitter(), {stdout:new PassThrough(), stderr:new PassThrough(), pid:1, exitCode:null});
      active.add(child);
      options.onSpawn?.(args);
      if (args[0] === 'serve') {serves++; healthy = true;}
      else queueMicrotask(() => {
        if (args[0] === 'verify-wifi') child.stdout.write(JSON.stringify(options.verified || {}));
        if (args[0] === 'prepare' && options.prepareExit?.()) {
          child.exitCode = 1; active.delete(child); child.emit('exit', 1); return;
        }
        if (args[0] === 'diagnostics') child.stdout.write('{}');
        if (args[0] === 'status') child.stdout.write(JSON.stringify(options.discovery?.() ?? {devices:[{udid:'same-phone'}]}));
        stopWorker(child);
      });
      return child;
    },
    fetchRequest: async (url, fetchOptions) => {
      if (options.onFetch) options.onFetch(url, fetchOptions);
      if (url.endsWith('/health') && healthReply) return await healthReply();
      return {ok:true, json:async () => url.endsWith('/health') ? {healthy, reason:healthy ? 'ok' : 'transport_closed'} : {codec:'fixture', description:'fixture'}};
    },
    stopWorker,
    endSession: stopWorker,
    publish: patch => {state = {...state, ...patch};},
    getState: () => state,
    writeLog: () => {},
  });
  return {session, state:() => state, serves:() => serves, active,
    loseTunnel:() => {healthy = false;}, deferHealth:callback => {healthReply = callback;}};
}

test('Wi-Fi uses RemotePairing and a missing advertisement does not tear down a healthy session', async () => {
  let visible = true;
  const calls = [];
  const f = connectedFixture({
    state:{autoConnectWifi:true},
    onSpawn: args => calls.push(args),
    discovery: () => ({devices: visible ? [{udid:'same-phone', connection:'Wi-Fi'}] : []}),
  });
  try {
    await f.session.scan();
    assert.match(f.state().message, /Wi-Fi/);
    for (const command of ['prepare', 'serve']) {
      const args = calls.find(args => args[0] === command);
      assert.ok(args.includes('--remotepairing'));
      assert.ok(!args.includes('--userspace'));
    }
    visible = false;
    await f.session.scan();
    assert.equal(f.state().phase, 'conectado');
    assert.equal(f.active.size, 1);
    f.loseTunnel();
    await f.session.scan();
    assert.equal(f.active.size, 0);
    assert.equal(f.state().phase, 'buscando');
  } finally {await f.session.close();}
});

test('both Wi-Fi workers reuse the discovered address and port without another browse', async () => {
  for (const [hostname, target] of [['192.0.2.4', '192.0.2.4:49153'], ['fe80::1%eth0', '[fe80::1%eth0]:49153']]) {
    const calls = [];
    const f = connectedFixture({
      state:{autoConnectWifi:true},
      onSpawn: args => calls.push(args),
      discovery: () => ({devices: [{udid:'phone', connection:'Wi-Fi', hostname, port:49153}]}),
    });
    try {
      await f.session.scan();
      for (const command of ['prepare', 'serve']) {
        const args = calls.find(args => args[0] === command);
        assert.equal(args[args.indexOf('--remotepairing-host') + 1], target);
      }
    } finally {await f.session.close();}
  }
});

test('a trusted cable takes over Wi-Fi for the same phone after media resumes', async () => {
  const calls = [], dims = [];
  let devices = [{udid:'phone',connection:'Wi-Fi'}];
  const f = connectedFixture({
    state: {autoDimOnConnect:true, autoConnectWifi:true, onUsbInsert:'switch'},
    onSpawn: args => calls.push(args),
    onFetch: url => { if (url.endsWith('/screen-dim')) dims.push(url); },
    discovery: () => ({devices}),
  });
  try {
    await f.session.scan();
    devices = [{udid:'other', connection_type:'USB', paired:true}];
    await f.session.scan();
    assert.deepEqual(calls.at(-1), ['status','--usb-only']);
    assert.equal(f.serves(), 1);
    devices = [{udid:'phone', connection_type:'USB', paired:false}];
    await f.session.scan();
    assert.equal(f.serves(), 1);
    devices[0].paired = true;
    f.deferHealth(async () => ({ok:true,json:async()=>({healthy:true,reason:'media_paused'})}));
    await f.session.scan();
    assert.equal(f.serves(), 1);
    f.deferHealth(null);
    await f.session.scan();
    assert.equal(f.serves(), 2);
    assert.equal(f.state().device.connection_type, 'USB');
    assert.ok(calls.at(-1).includes('--userspace'));
    assert.equal(dims.length, 2);
    await f.session.scan();
    assert.equal(f.serves(), 2);
  } finally {await f.session.close();}
});

test('a lost tunnel restarts even when USB discovery sees the same reconnected phone', async () => {
  const f = connectedFixture();
  try {
    await f.session.scan(); assert.equal(f.state().phase, 'conectado');
    f.loseTunnel();
    await f.session.scan();
    assert.equal(f.serves(), 2);
    assert.equal(f.state().phase, 'conectado');
    assert.equal(f.active.size, 1);
  } finally {await f.session.close();}
  assert.equal(f.active.size, 0);
});

test('an obsolete health result cannot reconnect after the user pauses', async () => {
  const f = connectedFixture();
  try {
    await f.session.scan();
    let begin, finish;
    const began = new Promise(resolve => {begin = resolve;});
    f.deferHealth(() => new Promise(resolve => {finish = resolve; begin();}));
    const scan = f.session.scan();
    await began;
    await f.session.disconnect();
    finish({ok:false});
    await scan;
    assert.equal(f.state().phase, 'pausado');
    assert.equal(f.serves(), 1);
    assert.equal(f.active.size, 0);
  } finally {await f.session.close();}
});


test('failed discovery cannot reconnect after a manual pause', async()=>{
  const f=fixture('setTimeout(()=>process.exit(1),30)');
  try {const scan=f.session.scan();await f.session.disconnect();await scan;assert.equal(f.state().phase,'pausado');await f.session.scan();assert.equal(f.calls(),1);}
  finally {await f.session.close();}
});


test('manual pause stays authoritative if an external status snapshot is stale', async()=>{
  const f=fixture('console.log(JSON.stringify({devices:[]}))');
  try {await f.session.scan();await f.session.disconnect();f.state().phase='buscando';await f.session.scan();assert.equal(f.calls(),1);await f.session.retry();assert.equal(f.calls(),2);}
  finally {await f.session.close();}
});

test('session applies preferred aod displayMode upon connection', async () => {
  let displayModeSent = null;
  const f = connectedFixture({
    state: {displayMode: 'aod'},
    onFetch: (url, fetchOptions) => {
      if (url.endsWith('/display-mode')) {
        displayModeSent = JSON.parse(fetchOptions.body);
      }
    },
  });
  try {
    await f.session.scan();
    assert.equal(f.state().phase, 'conectado');
    assert.deepEqual(displayModeSent, {mode: 'aod'});
  } finally {
    await f.session.close();
  }
});

test('diagnostics worker returns allowlisted JSON without altering session state', async () => {
  let state = {phase: 'buscando'};
  const session = createSession({
    workerArgs: args => {
      assert.deepEqual(args, ['diagnostics']);
      return [process.execPath, ['-e', 'console.log(JSON.stringify({schema_version:1,usb:{status:"ok",device_count:1}}))']];
    },
    publish: patch => { state = {...state, ...patch}; },
    getState: () => state,
    writeLog: () => {},
  });
  try {
    const report = await session.diagnostics();
    assert.equal(report.schema_version, 1);
    assert.deepEqual(report.usb, {status:'ok', device_count:1});
    assert.deepEqual(report.wifi, {discovery:{status:'not_probed'}, pairing:null});
    assert.equal(report.session.disconnects, 0);
    assert.equal(state.phase, 'buscando');
  } finally {
    await session.close();
  }
});

test('brief Wi-Fi health failures recover without restarting and successful probes reset the count', async () => {
  const f = connectedFixture({state:{autoConnectWifi:true}, discovery:() => ({devices:[{udid:'phone',connection:'Wi-Fi'}]})});
  try {
    await f.session.scan();
    const stalled = async () => ({ok:false,status:503,json:async()=>({healthy:false,reason:'video_stalled'})});
    f.deferHealth(stalled);
    await f.session.scan(); await f.session.scan();
    assert.equal(f.state().phase, 'conectado');
    assert.equal(f.serves(), 1);
    f.deferHealth(null); await f.session.scan();
    f.deferHealth(stalled); await f.session.scan(); await f.session.scan();
    assert.equal(f.state().phase, 'conectado');
    await f.session.scan();
    assert.equal(f.state().phase, 'buscando');
    assert.equal(f.active.size, 0);
    const report = await f.session.diagnostics();
    assert.equal(report.session.lastReason, 'video_stalled');
    assert.equal(report.session.disconnects, 1);
  } finally { await f.session.close(); }
});

test('local health timeouts tolerate two probes but a confirmed 503 closed tunnel disconnects immediately', async () => {
  const f = connectedFixture({state:{autoConnectWifi:true}, discovery:() => ({devices:[{udid:'phone',connection:'Wi-Fi'}]})});
  try {
    await f.session.scan();
    f.deferHealth(async () => { throw new Error('temporary local timeout'); });
    await f.session.scan(); await f.session.scan();
    assert.equal(f.state().phase, 'conectado');
    f.deferHealth(async () => ({ok:false,status:503,json:async()=>({healthy:false,reason:'transport_closed'})}));
    await f.session.scan();
    assert.equal(f.state().phase, 'buscando');
    assert.equal(f.active.size, 0);
  } finally { await f.session.close(); }
});

test('Wi-Fi reconnect verifies the same cached address without Bonjour and respects pause', async () => {
  let clock = 100000, visible = true;
  const wifi = {udid:'phone',connection:'Wi-Fi',hostname:'192.168.1.50',port:49153,paired:true};
  const calls = [];
  const f = connectedFixture({now:() => clock, state:{autoConnectWifi:true}, verified:{device:wifi},
    onSpawn:args => calls.push(args), discovery:() => ({devices:visible ? [wifi] : []})});
  try {
    await f.session.scan(); visible = false; f.loseTunnel(); await f.session.scan();
    await f.session.scan(); assert.equal(f.serves(), 1);
    clock += 2100; await f.session.scan();
    assert.equal(f.serves(), 2);
    assert.deepEqual(calls.find(args => args[0] === 'verify-wifi'), ['verify-wifi',wifi.hostname,'49153','phone']);
    assert.equal(f.state().phase, 'conectado');
    await f.session.disconnect(); clock += 60000; await f.session.scan();
    assert.equal(f.serves(), 2);
    assert.equal(f.state().phase, 'pausado');
  } finally { await f.session.close(); }
});

test('failed wireless recovery remains retryable with backoff instead of sticking in error', async () => {
  let clock = 100000, fail = false;
  const wifi = {udid:'phone',connection:'Wi-Fi',hostname:'192.168.1.50',port:49153,paired:true};
  let prepares = 0;
  const f = connectedFixture({now:() => clock, state:{autoConnectWifi:true},
    prepareExit:() => fail, onSpawn:args => {if (args[0] === 'prepare') prepares++;}, discovery:() => ({devices:[wifi]})});
  try {
    await f.session.scan(); f.loseTunnel(); await f.session.scan();
    fail = true; clock += 2100; await f.session.scan();
    assert.equal(f.state().phase, 'buscando'); assert.equal(f.state().reconnecting, true);
    assert.equal(prepares, 2);
    clock += 2000; await f.session.scan(); assert.equal(prepares, 2);
    fail = false; clock += 2100; await f.session.scan();
    assert.equal(prepares, 3); assert.equal(f.state().phase, 'conectado');
  } finally { await f.session.close(); }
});

test('unpaired or developer-mode-disabled phones report actionable instructions without spawning prepare', async () => {
  for (const [device, expectedText] of [
    [{udid: 'unpaired', paired: false}, 'Trust'],
    [{udid: 'no-dev', paired: true, developer_mode: false, developer_mode_revealed: true}, 'Developer Mode'],
  ]) {
    let state = {phase: 'buscando'};
    const spawned = [];
    const session = createSession({
      workerArgs: args => ['fake-worker', args],
      spawnProcess: (_file, args) => {
        spawned.push(args);
        const child = Object.assign(new EventEmitter(), {stdout: new PassThrough(), stderr: new PassThrough(), pid: 1, exitCode: null});
        queueMicrotask(() => {
          if (args[0] === 'prepare' && options.prepareExit?.()) {
          child.exitCode = 1; active.delete(child); child.emit('exit', 1); return;
        }
        if (args[0] === 'diagnostics') child.stdout.write('{}');
        if (args[0] === 'status') child.stdout.write(JSON.stringify({devices: [device]}));
          child.exitCode = 0;
          child.emit('exit', 0);
        });
        return child;
      },
      publish: patch => { state = {...state, ...patch}; },
      getState: () => state,
      writeLog: () => {},
    });
    try {
      await session.scan();
      assert.equal(state.phase, 'buscando');
      assert.match(state.message, new RegExp(expectedText));
      assert.deepEqual(spawned, [['status']]);
    } finally {
      await session.close();
    }
  }
});

test('iOS below 17.4 falls back from --userspace to --tunnel udid', async () => {
  let state = {phase: 'buscando'};
  const spawned = [];
  const stopWorker = async child => {
    if (!child || child.exitCode !== null) return;
    child.exitCode = 0;
    child.emit('exit', 0);
  };
  const session = createSession({
    workerArgs: args => ['fake-worker', args],
    spawnProcess: (_file, args) => {
      spawned.push(args);
      const child = Object.assign(new EventEmitter(), {stdout: new PassThrough(), stderr: new PassThrough(), pid: 1, exitCode: null});
      if (args[0] !== 'serve') {
        queueMicrotask(() => {
          if (args[0] === 'status') {
            child.stdout.write(JSON.stringify({devices: [{udid: 'ios17-2', version: '17.2', userspace_supported: false}]}));
          }
          stopWorker(child);
        });
      }
      return child;
    },
    fetchRequest: async () => ({ok: true, json: async () => ({codec: 'hev1', description: 'fixture'})}),
    stopWorker,
    endSession: stopWorker,
    publish: patch => { state = {...state, ...patch}; },
    getState: () => state,
    writeLog: () => {},
  });
  try {
    await session.scan();
    assert.equal(state.phase, 'conectado');
    assert.deepEqual(spawned[1], ['prepare', '--tunnel', 'ios17-2']);
    assert.ok(spawned[2].includes('--tunnel') && spawned[2].includes('ios17-2'));
    assert.ok(!spawned[2].includes('--userspace'));
  } finally {
    await session.close();
  }
});

test('serve exiting with CoreDevice 9022 reports camera or microphone in use', async () => {
  let state = {phase: 'buscando'};
  const stopWorker = async child => {
    if (!child || child.exitCode !== null) return;
    child.exitCode = 0;
    child.emit('exit', 0);
  };
  const session = createSession({
    workerArgs: args => ['fake-worker', args],
    spawnProcess: (_file, args) => {
      const child = Object.assign(new EventEmitter(), {stdout: new PassThrough(), stderr: new PassThrough(), pid: 1, exitCode: null});
      queueMicrotask(() => {
        if (args[0] === 'status') {
          child.stdout.write(JSON.stringify({devices: [{udid: 'cam-busy'}]}));
          stopWorker(child);
        } else if (args[0] === 'prepare') {
          stopWorker(child);
        } else if (args[0] === 'serve') {
          child.stderr.write('CoreDeviceError: Camera or microphone is in use (9022)\n');
          child.exitCode = 1;
          child.emit('exit', 1);
        }
      });
      return child;
    },
    fetchRequest: async () => { throw new Error('offline'); },
    stopWorker,
    endSession: stopWorker,
    publish: patch => { state = {...state, ...patch}; },
    getState: () => state,
    writeLog: () => {},
  });
  try {
    await session.scan();
    assert.equal(state.phase, 'error');
    assert.match(state.message, /camera or microphone/i);
  } finally {
    await session.close();
  }
});

const wifi = {udid:'phone', connection:'Wi-Fi', hostname:'192.168.1.21', port:49152, paired:true};
const usb = {udid:'phone', connection_type:'USB', paired:true};

test('Wi-Fi is opt-in, even when usbmux reports a single Network phone; retry is explicit', async () => {
  const f = connectedFixture({discovery: () => ({devices:[{udid:'phone', connection_type:'Network'}]})});
  try {
    await f.session.scan();
    assert.equal(f.state().phase, 'seleccion');
    assert.equal(f.serves(), 0);
    await f.session.select('phone');
    assert.equal(f.state().device.connection,'Wi-Fi');
    assert.ok(f.state().connectedAt);
    await f.session.disconnect();
    await f.session.search();
    assert.equal(f.state().phase, 'pausado');
    assert.equal(f.serves(), 1);
    await f.session.retry();
    assert.equal(f.serves(), 2);
    await f.session.forget('phone');
    assert.equal(f.state().device, null);
    assert.deepEqual(f.state().devices, []);
  } finally { await f.session.close(); }
});

test('offer a trusted cable once per insertion and keep Wi-Fi running until accepted', async () => {
  let devices = [wifi];
  const f = connectedFixture({discovery: () => ({devices})});
  try {
    await f.session.scan();
    await f.session.select('phone');
    devices = [usb];
    await f.session.scan();
    assert.equal(f.state().transportPrompt, 'USB');
    assert.equal(f.state().device.connection, 'Wi-Fi');
    await f.session.switchTransport('stay');
    await f.session.scan();
    assert.equal(f.state().transportPrompt, null);
    assert.equal(f.serves(), 1);
    devices = [];
    await f.session.scan();
    devices = [usb];
    await f.session.scan();
    await f.session.switchTransport('USB');
    assert.equal(f.state().device.connection, 'USB');
    assert.equal(f.state().transportPrompt, null);
    assert.equal(f.serves(), 2);
  } finally { await f.session.close(); }
});

test('USB loss recovers brightness, asks about Wi-Fi and never re-dims the phone on handover', async () => {
  let devices = [usb], dims = 0;
  const recovered = [];
  const f = connectedFixture({
    state:{autoDimOnConnect:true, autoConnectWifi:true},
    discovery: () => ({devices}),
    onFetch:url => { if (url.endsWith('/screen-dim')) dims++; },
    brightness:{pending:() => false, recover:async (device, worker, enabled) => recovered.push([device.udid, enabled])},
  });
  try {
    await f.session.scan();
    devices = [];
    f.loseTunnel();
    await f.session.scan();
    assert.deepEqual(recovered, [['phone',true]]);
    assert.equal(f.state().reconnecting,true);
    devices = [wifi];
    await f.session.scan();
    assert.equal(f.state().transportPrompt,'Wi-Fi');
    assert.equal(f.serves(),1);
    await f.session.switchTransport('Wi-Fi');
    assert.equal(f.state().device.connection,'Wi-Fi');
    assert.equal(dims,1);
  } finally { await f.session.close(); }
});

test('a recording overrides an automatic cable switch and blocks direct selection', async () => {
  let devices = [wifi];
  const f = connectedFixture({state:{recordingActive:true, autoConnectWifi:true, onUsbInsert:'switch'}, discovery:() => ({devices})});
  try {
    await f.session.scan();
    devices = [usb];
    await f.session.scan();
    assert.equal(f.state().transportPrompt, 'USB');
    await f.session.switchTransport('USB');
    await f.session.select('phone');
    assert.equal(f.serves(), 1);
  } finally { await f.session.close(); }
});

test('cancelling reconnect never starts a stream from discovery, even on another phone', async () => {
  let devices = [usb];
  const f = connectedFixture({discovery:() => ({devices})});
  try {
    await f.session.scan();
    f.loseTunnel();
    devices = [{...usb, udid:'other'}];
    await f.session.scan();
    await f.session.scan();
    assert.equal(f.serves(), 1);
    await f.session.disconnect();
    devices = [usb];
    await f.session.scan();
    assert.equal(f.state().phase, 'pausado');
    assert.equal(f.serves(),1);
  } finally { await f.session.close(); }
});

test('manual Wi-Fi verifies a paired endpoint before opening a stream and refuses mismatched phones', async () => {
  const calls = [];
  const f = connectedFixture({verified:{device:wifi},onSpawn:args => calls.push(args)});
  try {
    assert.equal((await f.session.connectIp({ip:'not-an-IP'})).ok, false);
    assert.equal((await f.session.connectIp({ip:wifi.hostname,port:0})).ok, false);
    assert.equal(calls.length,0);
    assert.equal((await f.session.connectIp({ip:wifi.hostname,udid:'other'})).ok, false);
    assert.equal(f.serves(),0);
    assert.equal((await f.session.connectIp({ip:wifi.hostname})).ok,true);
    assert.deepEqual(calls[1],['verify-wifi',wifi.hostname,'49152','']);
    assert.equal(f.state().device.hostname,wifi.hostname);
    assert.equal(f.serves(),1);
  } finally { await f.session.close(); }
});

test('successive Wi-Fi interruptions leave exactly one active worker and respect final disconnect', async () => {
  let clock = 100000;
  const f = connectedFixture({now:() => clock, state:{autoConnectWifi:true}, discovery:() => ({devices:[wifi]})});
  try {
    await f.session.scan();
    for (let n = 1; n <= 20; n++) {
      f.loseTunnel();
      await f.session.scan();
      clock += 30000;
      await Promise.all([f.session.scan(), f.session.scan()]);
      assert.equal(f.state().phase, 'conectado');
      assert.equal(f.serves(), n + 1);
      assert.equal(f.active.size, 1);
    }
    await f.session.disconnect();
    clock += 60000;
    await f.session.scan();
    assert.equal(f.state().phase, 'pausado');
    assert.equal(f.active.size, 0);
    assert.equal(f.session.port, null);
  } finally { await f.session.close(); }
});
