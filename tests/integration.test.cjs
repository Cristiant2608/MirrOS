const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {shortcutKeys, startup, createTray} = require('../desktop/integration.cjs');

test('shortcutKeys validates distinct A-Z keys and falls back to defaults on invalid input', () => {
  const defaults = {text: 'T', record: 'R', dim: 'D'};
  assert.deepEqual(shortcutKeys(), defaults);
  assert.deepEqual(shortcutKeys(null), defaults);
  assert.deepEqual(shortcutKeys({}), defaults);
  assert.deepEqual(shortcutKeys({text: 't', record: 'r', dim: 'd'}), defaults);
  assert.deepEqual(shortcutKeys({text: '1', record: 'R', dim: 'D'}), defaults);
  assert.deepEqual(shortcutKeys({text: 'TT', record: 'R', dim: 'D'}), defaults);
  assert.deepEqual(shortcutKeys({text: 'A', record: 'A', dim: 'D'}), defaults);
  assert.deepEqual(shortcutKeys({text: 'A', record: 'B'}), defaults);

  assert.deepEqual(
    shortcutKeys({text: 'K', record: 'M', dim: 'B', extra: 'ignored'}),
    {text: 'K', record: 'M', dim: 'B'},
  );
});

test('startup returns null when unpackaged, unsupported platform, or unsafe executable path', () => {
  const packagedApp = {isPackaged: true, getPath: () => '/tmp'};
  assert.equal(startup({app: {isPackaged: false}, platform: 'linux', executable: '/usr/bin/mirros'}), null);
  assert.equal(startup({app: packagedApp, platform: 'darwin', executable: '/Applications/MirrOS'}), null);
  assert.equal(startup({app: packagedApp, platform: 'linux', env: {}, executable: 'relative/mirros'}), null);
  assert.equal(startup({app: packagedApp, platform: 'linux', env: {}, executable: '/opt/mirros\nExec=bad'}), null);
  assert.equal(startup({app: packagedApp, platform: 'win32', env: {}}), null);
});

test('startup manages Linux XDG autostart desktop entry cleanly', () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'mirros-startup-'));
  try {
    const xdgHome = path.join(tmpDir, 'xdg-config');
    const appImage = '/opt/MirrOS/MirrOS-1.0.AppImage';
    const login = startup({
      app: {isPackaged: true, getPath: () => tmpDir},
      platform: 'linux',
      env: {XDG_CONFIG_HOME: xdgHome, APPIMAGE: appImage},
      executable: '/usr/bin/ignored',
    });
    assert.ok(login);
    assert.equal(login.get(), false);

    login.set(true);
    assert.equal(login.get(), true);
    const desktopFile = path.join(xdgHome, 'autostart', 'mirros-desktop.desktop');
    const content = fs.readFileSync(desktopFile, 'utf8');
    assert.match(content, /^\[Desktop Entry\]/m);
    assert.match(content, /^Type=Application$/m);
    assert.match(content, /^Name=MirrOS$/m);
    assert.match(content, new RegExp(`^Exec="${appImage}"$`, 'm'));
    assert.match(content, /^Terminal=false$/m);

    login.set(false);
    assert.equal(login.get(), false);
    assert.equal(fs.existsSync(desktopFile), false);

    // Fallback to ~/.config when XDG_CONFIG_HOME is not set.
    const fallbackLogin = startup({
      app: {isPackaged: true, getPath: () => tmpDir},
      platform: 'linux',
      env: {},
      executable: '/usr/bin/mirros',
    });
    assert.ok(fallbackLogin);
    fallbackLogin.set(true);
    assert.equal(fallbackLogin.get(), true);
    assert.equal(fs.existsSync(path.join(tmpDir, '.config', 'autostart', 'mirros-desktop.desktop')), true);
    fallbackLogin.set(false);
    assert.equal(fallbackLogin.get(), false);
  } finally {
    fs.rmSync(tmpDir, {recursive: true, force: true});
  }
});

test('startup delegates to Electron login item API on Windows', () => {
  const portablePath = path.resolve('MirrOS.exe');
  let openAtLogin = false;
  const calls = [];
  const mockApp = {
    isPackaged: true,
    getLoginItemSettings(opts) {
      calls.push(['get', opts]);
      return {openAtLogin};
    },
    setLoginItemSettings(opts) {
      calls.push(['set', opts]);
      openAtLogin = Boolean(opts.openAtLogin);
    },
  };

  const login = startup({
    app: mockApp,
    platform: 'win32',
    env: {PORTABLE_EXECUTABLE_FILE: portablePath},
    executable: '/ignored',
  });
  assert.ok(login);
  assert.equal(login.get(), false);
  login.set(true);
  assert.equal(login.get(), true);
  login.set(false);
  assert.equal(login.get(), false);
  assert.deepEqual(calls, [
    ['get', {path: portablePath}],
    ['set', {path: portablePath, openAtLogin: true}],
    ['get', {path: portablePath}],
    ['set', {path: portablePath, openAtLogin: false}],
    ['get', {path: portablePath}],
  ]);
});

test('createTray builds localized menus, deduplicates updates, invokes callbacks, and destroys cleanly', () => {
  const events = [];
  let menuBuilds = 0;
  let lastMenu = null;
  let clickHandler = null;
  let destroyed = false;

  class FakeTray {
    constructor(icon) { this.icon = icon; events.push(['new', icon]); }
    setToolTip(tip) { events.push(['tooltip', tip]); }
    on(event, fn) { events.push(['on', event]); if (event === 'click') clickHandler = fn; }
    setContextMenu(menu) { lastMenu = menu; }
    destroy() { destroyed = true; }
  }
  const FakeMenu = {
    buildFromTemplate(template) { menuBuilds += 1; return template; },
  };

  const calls = [];
  const tray = createTray({
    Tray: FakeTray,
    Menu: FakeMenu,
    icon: '/path/icon.png',
    show: openConn => calls.push(['show', openConn]),
    mode: next => calls.push(['mode', next]),
    disconnect: () => calls.push(['disconnect']),
    quit: () => calls.push(['quit']),
    locale: 'es-ES',
  });

  assert.deepEqual(events, [['new', '/path/icon.png'], ['tooltip', 'MirrOS'], ['on', 'click']]);
  clickHandler();
  assert.deepEqual(calls, [['show', false]]);

  // Disconnected in studio mode
  tray.update({phase: 'buscando', mode: 'studio', recordingActive: false});
  assert.equal(menuBuilds, 1);
  assert.equal(lastMenu[0].label, 'Abrir MirrOS');
  assert.equal(lastMenu[1].label, 'Conexiones');
  assert.equal(lastMenu[2].label, 'Ventana flotante');
  assert.equal(lastMenu[2].enabled, true);
  assert.equal(lastMenu[3].label, 'Desconectar');
  assert.equal(lastMenu[3].enabled, false);
  assert.equal(lastMenu[4].type, 'separator');
  assert.equal(lastMenu[5].label, 'Salir');
  assert.equal(lastMenu[5].enabled, true);

  // Same state signature does not rebuild menu
  tray.update({phase: 'buscando', mode: 'studio', recordingActive: false});
  assert.equal(menuBuilds, 1);

  // Connected in phone mode, not recording
  tray.update({phase: 'conectado', mode: 'phone', recordingActive: false});
  assert.equal(menuBuilds, 2);
  assert.equal(lastMenu[2].label, 'Estudio');
  assert.equal(lastMenu[2].enabled, true);
  assert.equal(lastMenu[3].enabled, true);
  assert.equal(lastMenu[5].enabled, true);

  // Trigger menu actions
  lastMenu[1].click();
  lastMenu[2].click();
  lastMenu[3].click();
  lastMenu[5].click();
  assert.deepEqual(calls, [
    ['show', false],
    ['show', true],
    ['mode', 'studio'],
    ['disconnect'],
    ['quit'],
  ]);

  // Recording active disables mode switch, disconnect, and quit
  tray.update({phase: 'conectado', mode: 'phone', recordingActive: true});
  assert.equal(menuBuilds, 3);
  assert.equal(lastMenu[2].enabled, false);
  assert.equal(lastMenu[3].enabled, false);
  assert.equal(lastMenu[5].enabled, false);

  tray.destroy();
  assert.equal(destroyed, true);
});

test('desktop/main.cjs wires integration.cjs tray, startup, and shortcuts cleanly', () => {
  const mainSrc = fs.readFileSync(path.resolve('desktop/main.cjs'), 'utf8');
  assert.match(mainSrc, /require\('\.\/integration\.cjs'\)/);
  assert.match(mainSrc, /createTray/);
  assert.match(mainSrc, /startup\(\{app\}\)/);
  assert.match(mainSrc, /shortcutKeys/);
  assert.match(mainSrc, /case 'startAtLogin':/);
  assert.match(mainSrc, /case 'shortcuts':/);
  assert.match(mainSrc, /tray\?\.update\(state\)/);
  assert.match(mainSrc, /tray\?\.destroy\(\)/);
});
