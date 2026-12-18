const fs = require('node:fs');
const path = require('node:path');

function shortcutKeys(input) {
  const result = {text:'T', record:'R', dim:'D'};
  if (!Object.keys(result).every(key => typeof input?.[key] === 'string' && /^[A-Z]$/.test(input[key]))) return result;
  if (new Set(Object.keys(result).map(key => input[key])).size !== 3) return result;
  return {text:input.text, record:input.record, dim:input.dim};
}

function startup({app, platform = process.platform, env = process.env, executable = process.execPath}) {
  const target = platform === 'win32' ? env.PORTABLE_EXECUTABLE_FILE : env.APPIMAGE || executable;
  if (!app.isPackaged || !target || !path.isAbsolute(target) || /[\r\n]/.test(target)) return null;
  if (platform === 'win32') return {
    get: () => app.getLoginItemSettings({path:target}).openAtLogin,
    set: enabled => app.setLoginItemSettings({path:target, openAtLogin:enabled}),
  };
  if (platform !== 'linux') return null;
  const root = env.XDG_CONFIG_HOME || path.join(app.getPath('home'), '.config');
  const file = path.join(root, 'autostart', 'mirros-desktop.desktop');
  const escaped = target.replaceAll('%','%%').replace(/["$`\\]/g, '\\$&').replaceAll('\\','\\\\');
  return {
    get: () => fs.existsSync(file),
    set(enabled) {
      if (!enabled) return fs.rmSync(file,{force:true});
      fs.mkdirSync(path.dirname(file),{recursive:true});
      fs.writeFileSync(file, '[Desktop Entry]\nType=Application\nName=MirrOS\nExec="' + escaped + '"\nTerminal=false\n',{mode:0o600});
    },
  };
}

function createTray({Tray, Menu, icon, show, mode, disconnect, quit, locale}) {
  const labels = ({
    es:['Abrir MirrOS','Conexiones','Ventana flotante','Estudio','Desconectar','Salir'],
    pt:['Abrir MirrOS','Conexões','Janela flutuante','Estúdio','Desconectar','Sair'],
    de:['MirrOS öffnen','Verbindungen','Schwebendes Fenster','Studio','Trennen','Beenden'],
    fr:['Ouvrir MirrOS','Connexions','Fenêtre flottante','Studio','Déconnecter','Quitter'],
  })[(locale || '').split('-')[0]] || ['Open MirrOS','Connections','Floating window','Studio','Disconnect','Quit'];
  const tray = new Tray(icon);
  tray.setToolTip('MirrOS');
  tray.on('click', () => show(false));
  let last;
  return {
    destroy: () => tray.destroy(),
    update(state) {
      const connected = state.phase === 'conectado', floating = state.mode === 'phone';
      const signature = [connected,floating,state.recordingActive].join();
      if (last === signature) return;
      last = signature;
      tray.setContextMenu(Menu.buildFromTemplate([
        {label:labels[0], click:() => show(false)},
        {label:labels[1], click:() => show(true)},
        {label:labels[floating ? 3 : 2], enabled:!state.recordingActive, click:() => mode(floating ? 'studio' : 'phone')},
        {label:labels[4], enabled:connected && !state.recordingActive, click:disconnect},
        {type:'separator'},
        {label:labels[5], enabled:!state.recordingActive, click:quit},
      ]));
    },
  };
}
module.exports = {startup, shortcutKeys, createTray};
