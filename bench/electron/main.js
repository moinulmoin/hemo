const { app, BrowserWindow, ipcMain } = require('electron');
const path = require('node:path');
const fs = require('node:fs/promises');

app.whenReady().then(() => {
  const file = path.join(app.getPath('userData'), 'notes.json');
  ipcMain.handle('load', async () => {
    try { return await fs.readFile(file, 'utf8'); }
    catch (e) { if (e.code === 'ENOENT') return null; throw e; }
  });
  ipcMain.handle('save', async (_, data) => {
    await fs.writeFile(file + '.tmp', data, { flush: true });
    await fs.rename(file + '.tmp', file);
    if (process.platform !== 'win32') {
      const dir = await fs.open(path.dirname(file), 'r');
      try { await dir.sync(); } finally { await dir.close(); }
    }
  });
  const win = new BrowserWindow({
    width: 900, height: 600, useContentSize: true, autoHideMenuBar: true,
    webPreferences: { preload: path.join(__dirname, 'preload.js') }
  });
  win.loadFile('web/index.html');
});
app.on('window-all-closed', () => app.quit());
