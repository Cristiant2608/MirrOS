const {contextBridge, ipcRenderer} = require('electron');
contextBridge.exposeInMainWorld('mirros', {
  state: () => ipcRenderer.invoke('mirros:state'),
  action: (name, value) => ipcRenderer.invoke('mirros:action', name, value),
  setOpacity: value => ipcRenderer.invoke('mirros:action', 'window-opacity', value),
  airplayStatus: () => ipcRenderer.invoke('mirros:action', 'airplay-status'),
  startAirPlay: opts => ipcRenderer.invoke('mirros:action', 'airplay-start', opts),
  stopAirPlay: () => ipcRenderer.invoke('mirros:action', 'airplay-stop'),
  subscribe: callback => {
    const listener = (_event, state) => callback(state);
    ipcRenderer.on('mirros:state', listener);
    return () => ipcRenderer.removeListener('mirros:state', listener);
  },
});
