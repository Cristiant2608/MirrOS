// Read the active window at dispatch time. A mode switch replaces the renderer.
function registerDesktopIpc({ipcMain, BrowserWindow, current, readState, dispatch}) {
  ipcMain.handle('mirros:state', readState);
  ipcMain.handle('mirros:action', (event, name, value) => {
    const {window, switching, quitting} = current();
    if (event.sender !== window?.webContents) {
      if ((switching && BrowserWindow.fromWebContents(event.sender)) || quitting || !window) return null;
      throw new Error('Unauthorized window');
    }
    return dispatch(name, value);
  });
}

module.exports = {registerDesktopIpc};
