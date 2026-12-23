const {app, BrowserWindow, ipcMain, screen, dialog, shell, clipboard, ClipboardItem, nativeImage, Tray, Menu} = require('electron');
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const {attachControlProxy} = require('./control-proxy.cjs');
const {waylandClipboard} = require('./wayland-clipboard.cjs');
const systemClipboard = waylandClipboard(clipboard, ClipboardItem);
const {shareClipboard, clipboardShortcut} = require('./clipboard.cjs');
const {createUpdateManager} = require('./update-manager.cjs');
const {saveCapture} = require('./capture.cjs');
const {saveRecording} = require('./recording.cjs');
const {registerDesktopIpc} = require('./ipc.cjs');
const {createFloatingControls} = require('./floating-controls.cjs');
const {createSession} = require('./session.cjs');
const {deviceRequest} = require('./device-request.cjs');
const {createBrightness} = require('./brightness.cjs');
const {CONNECTION_DEFAULTS, connectionPrefs, sanitizeDevicePrefs, sanitizeDevicePrefsMap, loadDevicePrefs, saveDevicePrefs, clearDevicePrefs, normalizeUdid} = require('./device-prefs.cjs');
const {createTray, startup, shortcutKeys} = require('./integration.cjs');
const {workerArgs: buildWorkerArgs} = require('./runtime.cjs');
const {createAirPlayRunner} = require('./airplay-runner.cjs');

const hevcFeatures = process.platform === 'linux'
  ? 'PlatformHEVCDecoderSupport,VaapiVideoDecoder,VaapiVideoDecodeLinuxGL,AcceleratedVideoDecodeLinuxGL,AcceleratedVideoDecodeLinuxZeroCopyGL'
  : 'PlatformHEVCDecoderSupport';
app.commandLine.appendSwitch('enable-features', hevcFeatures);
if (process.platform === 'linux') app.commandLine.appendSwitch('ignore-gpu-blocklist');
app.commandLine.appendSwitch('autoplay-policy', 'no-user-gesture-required');
app.commandLine.appendSwitch('disable-backgrounding-occluded-windows');
app.commandLine.appendSwitch('disable-renderer-backgrounding');
app.commandLine.appendSwitch('disable-background-timer-throttling');
if (process.env.MIRROS_DEBUG_PORT) app.commandLine.appendSwitch('remote-debugging-port', process.env.MIRROS_DEBUG_PORT);
if (process.env.MIRROS_TEST_PROFILE) app.setPath('userData', process.env.MIRROS_TEST_PROFILE);
if (!app.requestSingleInstanceLock()) { app.quit(); }
else { app.whenReady().then(start).catch(error => { exitCode = 1; dialog.showErrorBox('Could not open MirrOS', error.message); app.quit(); }); }

let window, proxyServer, guiPort, logStream, timer, session, tray, loginItem, airplay;
let quitting = false, switching = false;
let exitCode = 0;
let globalPreferences = {...CONNECTION_DEFAULTS, alwaysOnTop: false, mode: 'studio', size: 'mediano', theme: 'claro', floatingBounds: null, controlsVisible: true, displayMode: 'dual', autoDimOnConnect: false, dimShortcutName: 'MirrOS Dim', restoreShortcutName: 'MirrOS Restore', shortcuts: shortcutKeys(), setupComplete: false};
let preferences = {...globalPreferences};
let devicePreferences = {};
let activeDeviceUdid = null;
const floatingControls = createFloatingControls();
const version = app.getVersion();
let state = {phase: 'buscando', message: 'Connect your iPhone via USB', device: null, devices: [], hasDevicePreset: false, startAtLogin: false, startupSupported: false, version:app.getVersion(), update:{phase:'inactivo',message:'Updates from GitHub'}, ...preferences};
const root = path.resolve(__dirname, '..');
const routes = new Set(['/codec', '/stream.bin', '/frames.bin', '/frames.yuv', '/audio.bin', '/battery', '/info', '/lock-state', '/touch', '/pinch', '/key', '/button', '/rotate', '/orientation', '/restart', '/pli', '/clipboard', '/display-mode', '/screen-dim', '/media-state', '/style', '/accessibility', '/accessibility/set', '/accessibility/reset', '/wake', '/app-switcher', '/pc-only-audio', '/apps', '/apps/icon', '/apps/launch', '/diagnostics', '/camera-frame', '/camera-shutter', '/location', '/text-size', '/files', '/files/download', '/files/upload', '/ocr', '/screenshot', '/bluetooth/status', '/bluetooth/connect', '/bluetooth/disconnect', '/bluetooth/calibrate', '/bluetooth/mouse', '/bluetooth/keyboard']);
const assets = new Map([['/', ['index.html', 'text/html']], ['/viewer.js', ['viewer.js', 'application/javascript']], ['/viewer.css', ['viewer.css', 'text/css']], ['/audio-worklet.js', ['audio-worklet.js', 'application/javascript']]]);
const chunkAssetRe = /^\/assets\/([A-Za-z0-9._-]+\.(?:js|css))$/;

function applyActiveDevicePrefs(nextUdid) {
  if (nextUdid === activeDeviceUdid) return;
  activeDeviceUdid = nextUdid;
  if (nextUdid) state = {...state, brightnessPending:false, brightnessRecovering:false};
  const previousAlwaysOnTop = preferences.alwaysOnTop;
  preferences = nextUdid
    ? loadDevicePrefs(devicePreferences, nextUdid, globalPreferences)
    : {...globalPreferences};
  if (window && !window.isDestroyed() && preferences.alwaysOnTop !== previousAlwaysOnTop) {
    window.setAlwaysOnTop(preferences.alwaysOnTop, 'floating');
  }
}
function publish(patch = {}) {
  const hasDevicePatch = Object.prototype.hasOwnProperty.call(patch, 'device');
  if (hasDevicePatch) {
    applyActiveDevicePrefs(normalizeUdid(patch.device?.udid));
  }
  const effectiveUdid = hasDevicePatch ? normalizeUdid(patch.device?.udid) : normalizeUdid(state.device?.udid);
  const hasDevicePreset = Boolean(effectiveUdid && Object.prototype.hasOwnProperty.call(devicePreferences, effectiveUdid));
  let startAtLogin = false;
  try { startAtLogin = Boolean(loginItem?.get()); } catch {}
  const startupSupported = Boolean(loginItem);
  const shortcuts = shortcutKeys(preferences.shortcuts);
  state = {...state, ...patch, ...preferences, shortcuts, setupComplete: Boolean(globalPreferences.setupComplete), hasDevicePreset, startAtLogin, startupSupported};
  try { tray?.update(state); } catch {}
  for (const win of BrowserWindow.getAllWindows()) win.webContents.send('mirros:state', state);
}
function writePreferencesFile() {
  fs.writeFileSync(path.join(app.getPath('userData'), 'preferencias.json'), JSON.stringify({...globalPreferences, devicePreferences}));
}
function savePreferences() {
  const udid = normalizeUdid(state.device?.udid);
  if (udid) {
    globalPreferences.mode = preferences.mode;
    globalPreferences.shortcuts = shortcutKeys(preferences.shortcuts);
    devicePreferences = saveDevicePrefs(devicePreferences, udid, preferences);
  } else {
    globalPreferences = {...preferences, shortcuts: shortcutKeys(preferences.shortcuts)};
  }
  writePreferencesFile();
}
function createWindow() {
  const floating = preferences.mode === 'phone';
  const workArea = screen.getPrimaryDisplay().workAreaSize;
  const saved = preferences.floatingBounds;
  const [width, height] = floating ? (saved ? [Math.max(240, Math.min(saved.width, workArea.width - 16)), Math.max(360, Math.min(saved.height, workArea.height - 16))] : floatingControls.floatingSize(window, screen, preferences)) : [Math.min(1120, workArea.width - 32), Math.min(800, workArea.height - 32)];
  const previous = window;
  switching = true;
  const win = new BrowserWindow({width, height, minWidth: floating ? 240 : 760, minHeight: floating ? 360 : 540,
    title: 'Mirros', icon: path.join(__dirname, process.platform === 'win32' ? 'icon.ico' : 'icon.png'), frame: false, transparent: floating,
    backgroundColor: floating ? '#00000000' : '#edf0f5', hasShadow: process.platform !== 'linux' && !floating, resizable: !floating,
    alwaysOnTop: preferences.alwaysOnTop, show: false, autoHideMenuBar: true,
    webPreferences: {preload: path.join(__dirname, 'preload.cjs'), nodeIntegration: false, contextIsolation: true, sandbox: true, backgroundThrottling: false}});
  window = win;
  floatingControls.reset();
  let resizeTimer;
  win.on('resize', () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => {
      if (window !== win || win.isDestroyed() || preferences.mode !== 'phone') return;
      const {width, height} = win.getBounds(); preferences.floatingBounds = {width, height}; savePreferences(); publish();
    }, 200);
  });
  win.once('closed', () => clearTimeout(resizeTimer));
  win.setMenu(null);
  win.webContents.setWindowOpenHandler(() => ({action: 'deny'}));
  win.webContents.on('before-input-event', (event, input) => {
    if (input.type === 'keyDown' && input.key === 'F11') {
      event.preventDefault();
      win.setFullScreen(!win.isFullScreen());
    }
  });
  win.webContents.on('will-navigate', (event, url) => { if (!url.startsWith(`http://127.0.0.1:${guiPort}/`)) event.preventDefault(); });
  win.webContents.session.setPermissionRequestHandler((_contents, _permission, callback) => callback(false));
  win.once('ready-to-show', () => { win.show(); if (previous && !previous.isDestroyed()) previous.destroy(); switching = false; publish(); });
  win.on('minimize', () => { if (window === win) publish({minimized: true}); });
  win.on('restore', () => { if (window === win) publish({minimized: false}); });
  win.on('show', () => { if (window === win && state.minimized) publish({minimized: false}); });
  win.on('closed', () => { if (window === win) { window = null; if (!switching) app.quit(); } });
  win.loadURL(`http://127.0.0.1:${guiPort}/`);
}
async function start() {
  fs.mkdirSync(app.getPath('userData'), {recursive: true});
  try {
    const saved = JSON.parse(fs.readFileSync(path.join(app.getPath('userData'), 'preferencias.json')));
    const sanitized = sanitizeDevicePrefs(saved);
    globalPreferences = {
      ...globalPreferences,
      ...sanitized,
      mode: saved.mode === 'phone' ? 'phone' : 'studio',
      shortcuts: shortcutKeys(saved.shortcuts),
    };
    devicePreferences = sanitizeDevicePrefsMap(saved.devicePreferences);
    preferences = {...globalPreferences};
    state = {...state, ...preferences};
  } catch {}
  loginItem = startup({app});
  let startAtLogin = false;
  try { startAtLogin = Boolean(loginItem?.get()); } catch {}
  state = {...state, startAtLogin, startupSupported: Boolean(loginItem), shortcuts: shortcutKeys(preferences.shortcuts)};
  logStream = fs.createWriteStream(path.join(app.getPath('userData'), 'mirros.log'), {flags: 'a'});
  const writeLog = data => logStream.write(data);
  const brightness = createBrightness({directory: app.getPath('userData'), publish, writeLog});
  airplay = createAirPlayRunner();
  session = createSession({
    brightness,
    getDevicePrefs: udid => loadDevicePrefs(devicePreferences, udid, globalPreferences),
    workerArgs: args => buildWorkerArgs({packaged: app.isPackaged, resourcesPath: process.resourcesPath, root, desktopPath: __dirname}, args),
    publish, getState: () => state, writeLog,
  });
  const webRoot = app.isPackaged ? path.join(process.resourcesPath, 'web') : path.join(root, 'src', 'mirros', 'web');
  if (!fs.existsSync(path.join(webRoot, 'index.html'))) throw new Error('UI build is missing. Run pnpm run build before opening MirrOS.');
  proxyServer = http.createServer((req, res) => {
    let pathname;
    try { pathname = new URL(req.url, 'http://localhost').pathname; }
    catch { res.writeHead(400); res.end(); return; }
    const host = `127.0.0.1:${guiPort}`;
    if (req.headers.host !== host || (req.headers.origin && req.headers.origin !== `http://${host}`)) { res.writeHead(403); res.end(); return; }
    if (assets.has(pathname) && req.method === 'GET') {
      const [file, type] = assets.get(pathname);
      res.writeHead(200, {'Content-Type': type + '; charset=utf-8', 'Cache-Control': 'no-store', 'Content-Security-Policy': "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"});
      const asset = fs.createReadStream(path.join(webRoot, file));
      asset.on('error', () => res.destroy()); asset.pipe(res); return;
    }
    const chunkMatch = req.method === 'GET' && chunkAssetRe.exec(pathname);
    if (chunkMatch && !chunkMatch[1].includes('..')) {
      const chunkFile = path.join(webRoot, 'assets', chunkMatch[1]);
      if (!fs.existsSync(chunkFile)) { res.writeHead(404); res.end(); return; }
      const type = chunkMatch[1].endsWith('.js') ? 'application/javascript' : 'text/css';
      res.writeHead(200, {'Content-Type': type + '; charset=utf-8', 'Cache-Control': 'public, max-age=31536000, immutable', 'Content-Security-Policy': "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"});
      const asset = fs.createReadStream(chunkFile);
      asset.on('error', () => res.destroy()); asset.pipe(res); return;
    }
    if (!routes.has(pathname)) { res.writeHead(404); res.end(); return; }
    const backendPort = session.port;
    if (!backendPort) { res.writeHead(503); res.end('Waiting for iPhone'); return; }
    const headers = {...req.headers, host: `127.0.0.1:${backendPort}`}; delete headers.origin;
    const proxy = http.request({hostname: '127.0.0.1', port: backendPort, path: req.url, method: req.method, headers}, upstream => {
      if (pathname === '/screen-dim' && req.method === 'POST' && upstream.statusCode === 200
          && session.port === backendPort && state.brightnessPending && !brightness.pending(state.device)) {
        publish({brightnessPending:false, brightnessRecovering:false});
      }
      res.writeHead(upstream.statusCode, upstream.headers);
      upstream.pipe(res);
    });
    proxy.on('error', () => { if (!res.headersSent) res.writeHead(502); res.end(); });
    res.on('close', () => proxy.destroy()); req.pipe(proxy);
  });
  attachControlProxy(proxyServer, () => session.port);
  await new Promise((resolve, reject) => { proxyServer.once('error', reject); proxyServer.listen(0, '127.0.0.1', resolve); });
  guiPort = proxyServer.address().port;
  const updater = createUpdateManager({
    version, directory:path.join(app.getPath('userData'), 'updates'), home:app.getPath('home'),
    packaged:app.isPackaged, publish, recording:() => state.recordingActive, quit:() => app.quit(),
    openRelease:() => shell.openExternal('https://github.com/Cristiant2608/MirrOS/releases/latest'),
  });
  registerDesktopIpc({
    ipcMain, BrowserWindow,
    current: () => ({window, switching, quitting}),
    readState: () => ({...state, alwaysOnTop: window?.isAlwaysOnTop() ?? preferences.alwaysOnTop}),
    dispatch: handleAction,
  });

  async function handleAction(name, value) {
    switch (name) {
      case 'updatesCheck': return updater.check();
      case 'updatesDownload': return updater.download();
      case 'updatesInstall': return updater.install();
      case 'updatesReleases': return updater.releases();
      case 'airplay-status': return airplay.getStatus();
      case 'airplay-start': return airplay.start(value || {});
      case 'airplay-stop': return airplay.stop();
      case 'pin': preferences.alwaysOnTop = value === true; window.setAlwaysOnTop(preferences.alwaysOnTop, 'floating'); break;
      case 'theme': if (['claro', 'oscuro', 'lavanda', 'oceano', 'sistema'].includes(value)) preferences.theme = value; break;
      case 'mode': preferences.mode = value === 'phone' ? 'phone' : 'studio'; createWindow(); break;
      case 'startAtLogin': {
        if (!loginItem) return false;
        loginItem.set(value === true);
        publish();
        return Boolean(loginItem.get());
      }
      case 'shortcuts': {
        preferences.shortcuts = shortcutKeys(value);
        break;
      }
      case 'size':
      case 'controls':
      case 'fitHeight':
      case 'dimensions':
      case 'resizeStart':
      case 'resizeMove':
      case 'resizeEnd':
        if (!floatingControls.apply(window, screen, preferences, name, value)) return;
        break;
      case 'setupComplete': {
        globalPreferences.setupComplete = value !== false;
        preferences.setupComplete = globalPreferences.setupComplete;
        writePreferencesFile();
        publish();
        return;
      }
      case 'minimize': window.minimize(); return;
      case 'maximize': window.isMaximized() ? window.unmaximize() : window.maximize(); return;
      case 'fullscreen': if (window && !window.isDestroyed()) window.setFullScreen(!window.isFullScreen()); return;
      case 'window-opacity': {
        const numeric = Number(value);
        if (!Number.isFinite(numeric)) return;
        const clamped = Math.min(1.0, Math.max(0.35, numeric));
        if (window && !window.isDestroyed()) {
          try { window.setOpacity(clamped); } catch {}
        }
        return clamped;
      }
      case 'close': app.quit(); return;
      case 'clipboard': {
        try { return await shareClipboard({clipboard:systemClipboard, ClipboardItem, nativeImage, fetch, backendPort: state.phase === 'conectado' ? session.port : null}, value); }
        catch (error) { logStream.write(`[clipboard] ${value}: ${error.message}\n`); throw error; }
      }
      case 'clipboardShortcut': {
        try { return await clipboardShortcut({clipboard:systemClipboard, ClipboardItem, nativeImage, fetch, backendPort: state.phase === 'conectado' ? session.port : null}, value); }
        catch (error) { logStream.write(`[clipboard-shortcut] ${value}: ${error.message}\n`); throw error; }
      }
      case 'saveCapture': return saveCapture({dialog, window}, value);
      case 'saveRecording': return saveRecording({dialog, window}, value);
      case 'displayMode': {
        if (['dual', 'aod'].includes(value)) {
          if (session?.port) {
            await deviceRequest(fetch, session.port, '/display-mode', {mode:value});
          }
          preferences.displayMode = value;
        }
        break;
      }
      case 'autoDim': {
        preferences.autoDimOnConnect = Boolean(value);
        break;
      }
      case 'dimShortcuts': {
        if (value && typeof value === 'object') {
          if (typeof value.dimShortcutName === 'string' && value.dimShortcutName.trim() && value.dimShortcutName.trim().length <= 80) {
            preferences.dimShortcutName = value.dimShortcutName.trim();
          }
          if (typeof value.restoreShortcutName === 'string' && value.restoreShortcutName.trim() && value.restoreShortcutName.trim().length <= 80) {
            preferences.restoreShortcutName = value.restoreShortcutName.trim();
          }
        }
        break;
      }
      case 'wake': {
        await deviceRequest(fetch, session?.port, '/wake');
        if (preferences.displayMode === 'aod') {
          preferences.displayMode = 'dual';
          savePreferences();
          publish();
        }
        return 'Waking iPhone…';
      }
      case 'recordingActive': publish({recordingActive: value === true}); return;
      case 'search': return session.search();
      case 'connectIp': return session.connectIp(value);
      case 'connectionPrefs': {
        Object.assign(preferences, connectionPrefs(value));
        break;
      }
      case 'switchTransport': {
        const target = state.transportPrompt;
        const choice = value?.transport;
        if (!['USB', 'Wi-Fi'].includes(target) || ![target, 'stay'].includes(choice)) return;
        if (value.remember === true && activeDeviceUdid) {
          preferences[target === 'USB' ? 'onUsbInsert' : 'onUsbRemove'] = choice === 'stay' ? 'stay' : 'switch';
          savePreferences();
          publish();
        }
        return session.switchTransport(choice);
      }
      case 'forget': {
        const id = normalizeUdid(value);
        if (!id || (id !== activeDeviceUdid && !state.devices?.some(d => d.udid === id))) return;
        await session.forget(id);
        // Retain only an opt-out so restarting cannot silently reconnect the forgotten phone.
        devicePreferences = saveDevicePrefs(devicePreferences, id, {autoConnectUsb:false, autoConnectWifi:false});
        writePreferencesFile();
        publish();
        return;
      }
      case 'disconnect': await session.disconnect(); return;
      case 'retry': await session.retry(); return;
      case 'enableWifi': return await session.enableWifi(state.device?.udid);
      case 'device': await session.select(value); return;
      case 'resetDevicePreset': {
        const udid = normalizeUdid(state.device?.udid);
        if (!udid) return;
        const previousAlwaysOnTop = preferences.alwaysOnTop;
        const previousDisplayMode = preferences.displayMode;
        devicePreferences = clearDevicePrefs(devicePreferences, udid);
        preferences = loadDevicePrefs(devicePreferences, udid, globalPreferences);
        if (window && !window.isDestroyed() && preferences.alwaysOnTop !== previousAlwaysOnTop) {
          window.setAlwaysOnTop(preferences.alwaysOnTop, 'floating');
        }
        if (session?.port && preferences.displayMode !== previousDisplayMode) {
          try { await deviceRequest(fetch, session.port, '/display-mode', {mode: preferences.displayMode}); } catch {}
        }
        writePreferencesFile();
        publish();
        return;
      }
      case 'logs': shell.showItemInFolder(path.join(app.getPath('userData'), 'mirros.log')); return;
      case 'diagnostics': {
        const report = await session.diagnostics();
        const {canceled, filePath} = await dialog.showSaveDialog(window, {
          title: 'Export diagnostics', defaultPath: 'mirros-diagnostics.json', filters: [{name: 'JSON', extensions: ['json']}],
        });
        if (canceled || !filePath) return null;
        fs.writeFileSync(filePath, JSON.stringify(report, null, 2) + '\n', {encoding: 'utf8', mode: 0o600});
        return 'Diagnostics exported.';
      }
      default: throw new Error('Invalid action');
    }
    savePreferences(); publish();
  }
  try {
    tray = createTray({
      Tray,
      Menu,
      icon: path.join(__dirname, 'icon.png'),
      show: openConnections => {
        if (!window || window.isDestroyed()) return;
        if (window.isMinimized()) window.restore();
        window.show();
        window.focus();
        if (openConnections) publish({connectionsRequest: Date.now()});
      },
      mode: nextMode => {
        if (state.recordingActive) return;
        preferences.mode = nextMode === 'phone' ? 'phone' : 'studio';
        savePreferences();
        createWindow();
        publish();
      },
      disconnect: () => { if (!state.recordingActive) session?.disconnect(); },
      quit: () => { if (!state.recordingActive) app.quit(); },
      locale: app.getLocale?.() || 'en',
    });
    tray.update(state);
  } catch (error) {
    tray = null;
    logStream?.write(`[tray] ${error.message}\n`);
  }
  createWindow(); session.scan(); timer = setInterval(() => session.scan(), 5000); setTimeout(updater.check, 5000).unref(); setInterval(updater.check, 6*60*60*1000).unref();
}
app.on('second-instance', () => { if (window) { if (window.isMinimized()) window.restore(); window.show(); window.focus(); } });
app.on('before-quit', event => {
  if (quitting) return;
  event.preventDefault(); quitting = true; clearInterval(timer);
  try { airplay?.stop(); } catch {}
  try { tray?.destroy(); } catch {}
  tray = null;
  Promise.resolve(session?.close()).finally(() => { proxyServer?.close(); logStream?.end(); app.exit(exitCode); });
});
