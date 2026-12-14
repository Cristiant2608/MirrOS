// Desktop session lifecycle is independent of Electron windows.
const {spawn} = require('node:child_process');
const net = require('node:net');
const {deviceRequest} = require('./device-request.cjs');
const {stopProcess: stop, stopSession} = require('./runtime.cjs');

function createSession({workerArgs, publish, getState, writeLog, getDevicePrefs = getState, brightness, fetchRequest = fetch, spawnProcess = spawn, stopWorker = stop, endSession = stopSession, now = Date.now}) {
  let backendPort = null, backend = null, preparing = null;
  let quitting = false, scanning = false, connecting = false, generation = 0;
  const workers = new Set();
  let paused = false, lost = null, declinedCable = false, stopping = null;
  const forgotten = new Set();
  let healthFailures = 0, reconnectAfter = 0, reconnectAttempts = 0;
  let wifiDiscovery = {status:'not_probed'}, wifiPairing = null;
  const monitorStatus = {checks:0, transientFailures:0, disconnects:0, lastReason:null};
  function delayReconnect() {
    reconnectAfter = now() + Math.min(30000, 2000 * 2 ** Math.min(reconnectAttempts++, 4));
  }
  const prefs = device => getDevicePrefs(device.udid) || {};
  const stale = token => token !== generation || quitting;
  const normalize = device => ({...device,
    connection: device.connection === 'Wi-Fi' || device.connection_type === 'Network' ? 'Wi-Fi' : 'USB',
  });
  const publishState = publish;
  // A manual pause is user intent, independent of late worker/UI status updates.
  publish = patch => {
    if (paused && patch.phase && !['pausado', 'cerrando'].includes(patch.phase)) return;
    publishState(patch);
  };
  function spawnWorker(args, udid) {
    const [file, argv] = workerArgs(args);
    const child = spawnProcess(file, argv, {windowsHide: true, detached: process.platform !== 'win32', env: {...process.env, MIRROS_RESTORE_ON_DISCONNECT: getState().restoreOnDisconnect === false ? '0' : '1', PYTHONUTF8: '1', PYTHONUNBUFFERED: '1', ...(udid ? {PYMOBILEDEVICE3_UDID: udid} : {})}});
    child.mirrosProcessGroup = process.platform !== 'win32';
    child.stderr.on('data', data => writeLog(data));
    child.on('error', error => writeLog(error.stack + '\n'));
    return child;
  }
  function workerResult(args, timeout = 30000) {
    return new Promise((resolve, reject) => {
      const child = spawnWorker(args);
      workers.add(child); child.once('exit', () => workers.delete(child));
      let output = '';
      const deadline = setTimeout(() => { stopWorker(child).catch(error => writeLog(String(error))); reject(new Error('Request timed out')); }, timeout);
      child.stdout.on('data', data => { output += data; });
      child.on('error', error => { clearTimeout(deadline); reject(error); });
      child.on('exit', code => {
        clearTimeout(deadline);
        if (code !== 0) return reject(new Error('Could not query the iPhone'));
        try { resolve(JSON.parse(output.trim())); } catch { reject(new Error('Invalid USB response')); }
      });
    });
  }
  async function freePort() {
    return new Promise((resolve, reject) => { const server = net.createServer(); server.on('error', reject); server.listen(0, '127.0.0.1', () => { const port = server.address().port; server.close(() => resolve(port)); }); });
  }
  async function connectDevice(device, {skipDim = false, reconnecting = false} = {}) {
    if (quitting || paused || connecting) return;
    if (device?.paired === false) {
      publish({phase: 'buscando', device, message: 'Unlock your iPhone and tap "Trust" to authorize this computer.'});
      return;
    }
    if (device?.developer_mode === false) {
      const suffix = device.developer_mode_revealed ? ' (option is now visible on your iPhone).' : '.';
      publish({phase: 'buscando', device, message: 'Enable Developer Mode in Settings > Privacy & Security' + suffix});
      return;
    }
    const wireless = device.connection === 'Wi-Fi';
    let tunnelArgs = device.userspace_supported === false ? ['--tunnel', device.udid] : ['--userspace'];
    if (wireless) {
      // Reuse the authenticated endpoint for both workers. A second Bonjour
      // lookup can miss the phone even when its tunnel is reachable.
      const family = net.isIP(device.hostname);
      const host = family === 6 ? `[${device.hostname}]` : device.hostname;
      const validPort = Number.isInteger(device.port) && device.port > 0 && device.port <= 65535;
      tunnelArgs = family && validPort
        ? ['--remotepairing-host', `${host}:${device.port}`]
        : ['--remotepairing'];
    }
    connecting = true;
    declinedCable = false;
    const recovery = reconnecting ? lost : null;
    lost = null;
    healthFailures = 0;
    const token = ++generation;
    publish({phase: 'preparando', transportPrompt:null, connectedAt:null, searching:false, message: 'Preparing your iPhone. The first connection may take a few minutes.', device});
    try {
      preparing = spawnWorker(['prepare', ...tunnelArgs], device.udid);
      preparing.stdout.on('data', data => writeLog(data));
      const child = preparing;
      const code = await new Promise((resolve, reject) => {
        const timeout = setTimeout(() => { stopWorker(child).catch(error => writeLog(String(error))); reject(new Error('Preparation took too long. Check the connection and try again.')); }, wireless ? 45000 : 600000);
        child.once('exit', code => { clearTimeout(timeout); resolve(code); });
        child.once('error', error => { clearTimeout(timeout); reject(error); });
      });
      if (preparing === child) preparing = null;
      if (quitting || token !== generation) return;
      if (code !== 0) throw new Error('Could not prepare iPhone. Unlock it, tap "Trust", and verify Developer Mode.');
      const port = await freePort();
      if (quitting || token !== generation) return;
      publish({phase:'conectando', message:wireless ? 'Connecting via Wi-Fi…' : 'Connecting via USB…'});
      backendPort = port;
      backend = spawnWorker(['serve', '--bind', '127.0.0.1', '--http-port', String(backendPort), ...tunnelArgs, '--no-audio'], device.udid);
      const server = backend;
      let serverOutput = '';
      server.stdout.on('data', data => { serverOutput += data; writeLog(data); });
      server.stderr.on('data', data => { serverOutput += data; });
      server.once('exit', () => {
        if (backend === server && !connecting && !quitting) {
          void loseConnection().catch(error => writeLog(String(error)));
        }
      });
      const deadline = Date.now() + 90000;
      while (Date.now() < deadline && token === generation && !quitting) {
        if (server.exitCode !== null || server.signalCode) {
          if (/camera or microphone is in use|9022/i.test(serverOutput)) {
            throw new Error('iPhone camera or microphone is in use. Close Camera or Voice Memos and click Retry.');
          }
          throw new Error('Could not start iPhone screen stream.');
        }
        try {
          const response = await fetchRequest(`http://127.0.0.1:${backendPort}/codec`, {signal: AbortSignal.timeout(8000)});
          if (response.ok) {
            const codec = await response.json();
            if (codec.codec && codec.description && token === generation && !quitting) {
              let displayWarning = '';
              const current = getState();
              if (brightness?.pending(device)) {
                try { await brightness.restore(device, port); }
                catch { displayWarning = ' Run MirrOS Restore on your iPhone.'; }
              } else if (current.displayMode === 'aod') {
                try {
                  await deviceRequest(fetchRequest, backendPort, '/display-mode', {mode:'aod'});
                } catch {
                  displayWarning = ' Could not enable AOD standby mode.';
                  writeLog('Failed to apply AOD standby mode on connect.\n');
                }
              } else if (!skipDim && current.autoDimOnConnect === true) {
                try {
                  await deviceRequest(fetchRequest, backendPort, '/screen-dim', {
                    action: 'dim',
                    dimShortcut: current.dimShortcutName || 'MirrOS Dim',
                    restoreShortcut: current.restoreShortcutName || 'MirrOS Restore',
                  });
                } catch {
                  displayWarning = ' Could not run the iPhone dim shortcut.';
                  writeLog('Failed to apply physical screen dim shortcut on connect.\n');
                }
              }
              if (token !== generation || quitting) return;
              if (server.exitCode !== null || server.signalCode) continue;
              publish({phase: 'conectado', connectedAt:Date.now(), reconnecting:false, message: (wireless ? 'iPhone connected via Wi-Fi.' : 'iPhone connected via USB.') + displayWarning});
              return;
            }
          }
        } catch {}
        await new Promise(resolve => setTimeout(resolve, 500));
      }
      throw new Error('No video stream arrived yet. Keep the iPhone unlocked and close Camera before retrying.');
    } catch (error) {
      if (!stale(token)) {
        await stopBackend();
        if (!stale(token)) {
          if (recovery) {
            lost = recovery;
            delayReconnect();
            publish({phase:'buscando', reconnecting:true, message:'Waiting for your iPhone to reconnect…'});
          } else publish({phase: 'error', reconnecting:false, message: error.message});
        }
      }
    } finally { if (token === generation) connecting = false; }
  }
  async function stopBackend() {
    if (stopping) return stopping;
    const child = backend, port = backendPort;
    if (!child) return;
    backend = null; backendPort = null;
    const {device, restoreOnDisconnect = true} = getState();
    stopping = (async () => {
      try { await endSession(child, port, {restoreOnDisconnect}); }
      finally { await brightness?.recover(device, workerResult, restoreOnDisconnect); }
    })();
    try { await stopping; }
    finally { stopping = null; }
  }

  async function loseConnection(reason = 'backend_exited') {
    const {device, recordingActive, connectedAt} = getState();
    if (connectedAt && now() - connectedAt >= 30000) reconnectAttempts = 0;
    if (device.connection === 'Wi-Fi') delayReconnect();
    monitorStatus.disconnects++;
    monitorStatus.lastReason = reason;
    writeLog(`Session interrupted: ${reason}.\n`);
    const token = ++generation;
    connecting = true;
    lost = {device, recordingActive};
    publish({phase:'buscando', transportPrompt:null, connectedAt:null,
      reconnecting:prefs(device).autoReconnect !== false, message:'Connection interrupted. Waiting for your iPhone…'});
    try { await stopBackend(); }
    finally { if (!stale(token)) connecting = false; }
  }

  async function monitor(devices, usbError, token) {
    const {device} = getState();
    let health;
    try {
      const response = await fetchRequest(`http://127.0.0.1:${backendPort}/health`, {signal: AbortSignal.timeout(3000)});
      // Unhealthy responses use HTTP 503 and still carry the reason we need.
      if (response.ok || response.status === 503) health = await response.json();
    } catch {}
    if (stale(token)) return;
    monitorStatus.checks++;
    // A missing Bonjour announcement alone does not imply the stream was lost.
    if (!health?.healthy) {
      const reason = ['transport_closed','input_unresponsive','video_stalled'].includes(health?.reason)
        ? health.reason : 'health_unavailable';
      monitorStatus.lastReason = reason;
      // A short local HTTP/video stall must not kill a usable wireless tunnel.
      // A closed transport or repeatedly failed HID is conclusive.
      healthFailures++;
      if (!['transport_closed','input_unresponsive'].includes(reason) && healthFailures < 3) {
        monitorStatus.transientFailures++;
        publish({devices});
        return;
      }
      await loseConnection(reason);
      if (quitting || paused || !lost || connecting) return;
      if (device.connection === 'USB' && devices.some(d => d.udid === device.udid)) {
        await consider(devices);
      }
      return;
    }
    healthFailures = 0;
    if (usbError) return;
    if (device.connection !== 'Wi-Fi') return publish({devices});
    const cable = devices.find(d => d.udid === device.udid && d.connection === 'USB');
    if (!cable) declinedCable = false;
    if (declinedCable || !cable?.paired || cable.developer_mode === false || health.reason === 'media_paused') {
      publish({devices, transportPrompt:null});
      return;
    }
    const policy = getState().recordingActive ? 'ask' : prefs(device).onUsbInsert;
    if (policy === 'switch') return start(cable);
    publish({devices, transportPrompt:policy === 'stay' ? null : 'USB'});
  }

  async function consider(devices) {
    if (lost) {
      // Reconnect only the same phone and transport. A new transport needs a decision.
      const {device, recordingActive} = lost;
      const candidate = devices.find(item => item.udid === device.udid);
      const settings = prefs(device);
      const reconnect = settings.autoReconnect !== false;
      if (reconnect && device.connection === 'Wi-Fi' && now() < reconnectAfter) {
        publish({devices});
        return;
      }
      if (candidate && candidate.connection !== device.connection) {
        const policy = recordingActive ? 'ask'
          : candidate.connection === 'USB' ? settings.onUsbInsert : settings.onUsbRemove;
        if (policy === 'switch') return start(candidate, {skipDim:true});
        if (policy === 'stay') return disconnect();
        publish({phase:'seleccion', devices, transportPrompt:candidate.connection, reconnecting:false,
          message:candidate.connection === 'USB' ? 'USB cable detected.' : 'USB disconnected. Wi-Fi is available.'});
      } else if (candidate && reconnect) {
        publish({devices});
        await start(candidate, {skipDim:true, reconnecting:true});
      } else if (!reconnect) {
        await disconnect();
      } else {
        // Bonjour can disappear while a known paired address remains reachable.
        // Authenticate that address before reusing it; never pair another phone.
        if (device.connection === 'Wi-Fi' && net.isIP(device.hostname) && Number.isInteger(device.port)) {
          const token = generation;
          let verified;
          try { verified = await workerResult(['verify-wifi', device.hostname, String(device.port), device.udid], 12000); }
          catch { /* Keep the reconnect loop alive after a failed address probe. */ }
          if (stale(token)) return;
          if (verified?.device?.paired && verified.device.udid === device.udid) {
            return start({...device, ...verified.device}, {skipDim:true, reconnecting:true});
          }
          delayReconnect();
        }
        publish({phase:'buscando', devices, transportPrompt:null, reconnecting:true, message:'Waiting for your iPhone to reconnect…'});
      }
      return;
    }
    if (devices.length === 1) {
      const device = devices[0];
      const settings = prefs(device);
      const auto = device.connection === 'Wi-Fi' ? settings.autoConnectWifi === true : settings.autoConnectUsb !== false;
      if (auto && !forgotten.has(device.udid)) {
        publish({devices});
        return connectDevice(device);
      }
    }
    if (devices.length) {
      publish({phase:'seleccion', devices, device:devices.length === 1 ? devices[0] : null, message:'Select the iPhone you want to use.'});
    } else {
      publish({phase:'buscando', device:null, devices, message:'Connect your iPhone via USB and unlock it.'});
    }
  }

  async function scan(manual = false, retryTarget = null) {
    if (quitting || scanning || connecting || (!manual && (paused || ['error','pausado','cerrando'].includes(getState().phase)))) return;
    const token = generation;
    scanning = true;
    if (manual) publish({searching:true});
    try {
      // No second authenticated Bonjour session is needed when already connected.
      const result = await workerResult(backend ? ['status', '--usb-only'] : ['status']);
      if (stale(token)) return;
      if (!backend) wifiDiscovery = result.wifi || {status:'unknown'};
      const devices = Array.isArray(result.devices) ? result.devices.filter(d => d?.udid).map(normalize) : [];
      if (backend) return await monitor(devices, result.usb_error, token);
      if (retryTarget) {
        const target = devices.find(d => d.udid === retryTarget.udid && d.connection === retryTarget.connection);
        if (target) {
          publish({devices});
          return await start(target);
        }
        if (retryTarget.connection === 'Wi-Fi' && retryTarget.hostname) {
          return await connectIp({udid:retryTarget.udid, ip:retryTarget.hostname, port:retryTarget.port});
        }
        paused = true;
        publish({phase:'pausado', devices, message:'The previous connection is unavailable. Select a connection.'});
      } else if (manual) {
        // A user-requested refresh must neither cancel pause nor start a stream.
        publish({devices, transportPrompt:null, message:devices.length ? 'Select the iPhone you want to use.' : 'No iPhone found.'});
      } else if (result.usb_error && !lost) {
        publish({phase:'buscando', devices, message:process.platform === 'win32' ? 'Check Apple Mobile Device Service via Apple Devices or iTunes.' : 'usbmuxd is not responding. Check the USB service.'});
      } else {
        await consider(devices);
      }
    } catch (error) {
      if (!stale(token)) {
        writeLog(String(error));
        if (!backend) publish({message:'Could not find your iPhone. Check USB or Wi-Fi and retry.'});
      }
    } finally {
      scanning = false;
      if (manual && !stale(token)) publish({searching:false});
    }
  }

  async function disconnect() {
    paused = true; lost = null;
    healthFailures = 0; reconnectAfter = 0; reconnectAttempts = 0;
    const token = ++generation;
    connecting = true;
    publish({phase:'cerrando', searching:false, reconnecting:false, connectedAt:null, transportPrompt:null,
      message:'Releasing keyboard and ending session…'});
    try { await stopWorker(preparing); preparing = null; await stopBackend(); }
    finally { if (!stale(token)) connecting = false; }
    if (!stale(token)) publish({phase:'pausado', message:'Session ended. You may unplug the cable or click Retry to reconnect.'});
  }

  async function retry() {
    const target = getState().device;
    await disconnect();
    if (quitting || connecting) return;
    paused = false;
    publish({phase:'buscando', message:'Reconnecting…'});
    await scan(false, target);
  }

  async function start(device, options) {
    if (quitting || connecting || !device) return;
    const token = ++generation;
    paused = false;
    forgotten.delete(device.udid);
    if (backend) {
      connecting = true;
      publish({phase:'cerrando', connectedAt:null, transportPrompt:null, message:'Switching connection…'});
      try { await stopBackend(); }
      finally { if (!stale(token)) connecting = false; }
      if (stale(token)) return;
    }
    await connectDevice(device, options);
  }

  async function select(udid) {
    const current = getState();
    if (!udid || typeof udid !== 'string') return;
    const device = current.devices?.find(item => item.udid === udid);
    if (backend && (current.recordingActive || (current.device?.udid === udid && current.device.connection === device?.connection))) return;
    await start(device, {skipDim:!!lost});
  }

  async function switchTransport(choice) {
    const {transportPrompt, devices, device, recordingActive} = getState();
    if (!transportPrompt || connecting || quitting) return;
    if (choice === 'stay') {
      if (!backend) return disconnect();
      declinedCable = true;
      publish({transportPrompt:null});
    } else if (choice === transportPrompt && !recordingActive) {
      const target = devices.find(item => item.udid === device.udid && item.connection === choice);
      await start(target, {skipDim:!!lost});
    }
  }

  async function forget(udid) {
    forgotten.add(udid);
    const current = getState().device?.udid === udid;
    if (current) await disconnect();
    publish({devices:getState().devices.filter(d => d.udid !== udid), ...(current && {device:null})});
  }

  async function connectIp(value) {
    const ip = typeof value?.ip === 'string' ? value.ip.trim() : '';
    const port = Number(value?.port ?? 49152);
    const udid = typeof value?.udid === 'string' ? value.udid : '';
    if (!net.isIP(ip) || !Number.isInteger(port) || port < 1 || port > 65535 || udid.length > 128) {
      return {ok:false, error:'Enter the local IP address and port of your iPhone.'};
    }
    if (quitting || connecting || backend) return {ok:false, error:'Another connection is in progress.'};
    const token = ++generation;
    connecting = true;
    publish({searching:true});
    let result;
    try {
      result = await workerResult(['verify-wifi', ip, String(port), udid], 12000);
    } catch (error) { writeLog(String(error)); }
    finally {
      if (!stale(token)) {
        connecting = false;
        publish({searching:false});
      }
    }
    if (stale(token)) return {ok:false, error:'Connection canceled.'};
    const target = result?.device;
    if (!target?.paired || !target.udid || (udid && udid !== target.udid)) {
      return {ok:false, error:'Could not verify this iPhone. Pair it over USB first and check the Wi-Fi address.'};
    }
    const active = getState().device;
    if (active?.udid === target.udid && active.name) target.name = active.name;
    publish({devices:[target]});
    await start(target, {skipDim:!!lost});
    return {ok:getState().phase === 'conectado'};
  }
  async function close() {
    quitting = true; ++generation;
    await Promise.allSettled([stopWorker(preparing), stopBackend(), ...[...workers].map(child => stopWorker(child))]);
  }
  async function diagnostics() {
    const report = await workerResult(['diagnostics'], 15000);
    if (backendPort) {
      try {
        const response = await fetchRequest(`http://127.0.0.1:${backendPort}/diagnostics`, {signal:AbortSignal.timeout(8000)});
        if (response.ok) Object.assign(report, await response.json());
      } catch { report.live_backend = 'unavailable'; }
    }
    report.wifi = {discovery:wifiDiscovery, pairing:wifiPairing};
    report.session = {...monitorStatus, consecutiveHealthFailures:healthFailures, reconnectAttempts};
    return report;
  }
  async function enableWifi(udid) {
    if (!udid) return {ok: false, error: 'No USB device selected.'};
    try {
      const result = await workerResult(['enable-wifi', String(udid)], 55000);
      wifiPairing = {ok:result.ok === true, reachable:result.reachable === true, code:result.code || null, at:new Date().toISOString()};
      writeLog(`Wi-Fi pairing: ${wifiPairing.ok ? 'complete' : 'failed'}.\n`);
      return result;
    } catch (error) {
      wifiPairing = {ok:false, code:'worker_unavailable', at:new Date().toISOString()};
      throw error;
    }
  }
  return {scan, search:() => scan(true), connectIp, switchTransport, forget, disconnect, retry, select, close, diagnostics, enableWifi, get port() {return backendPort;}};
}
module.exports = {createSession};
