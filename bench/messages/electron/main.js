const { app, BrowserWindow } = require('electron');
const path = require('node:path');

app.whenReady().then(() => {
  const mac = process.platform === 'darwin';
  const win = new BrowserWindow({
    width: mac ? 820 : 900,
    height: mac ? 580 : 600,
    useContentSize: true,
    title: 'Messages',
    backgroundColor: '#111318',
    autoHideMenuBar: true,
    titleBarStyle: mac ? 'hiddenInset' : 'default',
    webPreferences: { contextIsolation: true, nodeIntegration: false, sandbox: true },
  });
  win.loadFile(path.join(__dirname, 'web', 'index.html'));
});
app.on('window-all-closed', () => app.quit());
