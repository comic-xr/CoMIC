// VPCA desktop app (Electron).
//
// - Serves the built web app (app/dist) over a private app:// protocol and adds
//   the COOP/COEP headers, so the page is cross-origin isolated:
//   SharedArrayBuffer -> multi-threaded WebAssembly works.
// - Turns WebGPU on (it is on by default on Windows and macOS; on Linux it
//   needs flags, added below).
// - Passes feature flags from the command line to the page:
//     npm start -- --renderer=webgl --threads=4 --ai=wasm
// - Gives the page native Open/Save dialogs and access to the samples folder.
//
//   npm start          uses ../app/dist (run `npm run build` in app/ first)
//   npm run dev        loads the Vite dev server at http://localhost:5173
const { app, BrowserWindow, protocol, net, ipcMain, dialog, Menu, shell } = require('electron');
const path = require('node:path');
const fs = require('node:fs');
const { pathToFileURL } = require('node:url');

const FLAG_KEYS = ['renderer', 'threads', 'ai', 'partition', 'zoneSize', 'chunk', 'bandwidth', 'step', 'method', 'maxPoints', 'pointSize'];
const argv = process.argv.slice(1);
const DEV = argv.includes('--dev');
const flags = {};
for (const a of argv) {
  const m = a.match(/^--([A-Za-z]+)=(.*)$/);
  if (m && FLAG_KEYS.includes(m[1])) flags[m[1]] = m[2];
}

// WebGPU: enabled by default in Chromium on Windows/macOS/ChromeOS.
// On Linux (and as an override with --force-webgpu) these switches enable it.
if (process.platform === 'linux' || argv.includes('--force-webgpu')) {
  app.commandLine.appendSwitch('enable-unsafe-webgpu');
  app.commandLine.appendSwitch('enable-features', 'Vulkan');
}
if (argv.includes('--ignore-gpu-blocklist')) app.commandLine.appendSwitch('ignore-gpu-blocklist');

// Locations: packaged app keeps app + samples in resources/, the repo uses ../app/dist and ../samples
const resources = app.isPackaged ? process.resourcesPath : path.resolve(__dirname, '..');
const APP_DIR = app.isPackaged ? path.join(resources, 'app') : path.join(resources, 'app', 'dist');
const SAMPLES_DIR = path.join(resources, 'samples');
// zone streaming (files prepared with tools/prepare_stream.mjs): the same server code as the browser mode
const streamCore = require(path.join(resources, 'server', 'stream_core.cjs'));

protocol.registerSchemesAsPrivileged([{
  scheme: 'app',
  privileges: { standard: true, secure: true, supportFetchAPI: true, corsEnabled: true, stream: true },
}]);

const ISOLATION = {
  'Cross-Origin-Opener-Policy': 'same-origin',
  'Cross-Origin-Embedder-Policy': 'require-corp',
  'Cross-Origin-Resource-Policy': 'same-origin',
};
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.wasm': 'application/wasm', '.json': 'application/json', '.onnx': 'application/octet-stream', '.vtp': 'application/octet-stream', '.svg': 'image/svg+xml', '.png': 'image/png' };

function serve(root, rel) {
  const file = path.normalize(path.join(root, rel));
  if (!file.startsWith(root) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) return new Response('not found', { status: 404, headers: ISOLATION });
  return net.fetch(pathToFileURL(file).toString()).then(async (r) => new Response(await r.arrayBuffer(), {
    status: 200, headers: { ...ISOLATION, 'Content-Type': TYPES[path.extname(file)] || 'application/octet-stream' },
  }));
}

function createWindow() {
  const win = new BrowserWindow({
    width: 1500, height: 920, backgroundColor: '#121315', title: 'VPCA Viewer',
    webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: true, nodeIntegration: false, additionalArguments: [`--vpca-flags=${JSON.stringify(flags)}`] },
  });
  if (DEV) {
    win.loadURL('http://localhost:5173/');
  } else {
    if (!fs.existsSync(path.join(APP_DIR, 'index.html'))) {
      dialog.showErrorBox('App not built', `Could not find ${APP_DIR}\\index.html.\n\nRun this first:\n  cd app\n  npm run build`);
      app.quit(); return;
    }
    win.loadURL('app://local/index.html');
  }
  const menu = Menu.buildFromTemplate([
    { label: 'File', submenu: [{ role: 'reload' }, { role: 'toggleDevTools' }, { type: 'separator' }, { label: 'Open logs folder', click: () => shell.openPath(logsDir()) }, { role: 'quit' }] },
    { label: 'View', submenu: [{ role: 'resetZoom' }, { role: 'zoomIn' }, { role: 'zoomOut' }, { role: 'togglefullscreen' }] },
    { label: 'GPU', submenu: [{ label: 'GPU report (chrome://gpu)', click: () => { const w = new BrowserWindow({ width: 1000, height: 800 }); w.loadURL('chrome://gpu'); } }] },
  ]);
  Menu.setApplicationMenu(menu);
}

const logsDir = () => { const d = path.join(app.getPath('documents'), 'VPCA', 'logs'); fs.mkdirSync(d, { recursive: true }); return d; };

app.whenReady().then(() => {
  protocol.handle('app', (req) => {
    const url = new URL(req.url);
    const rel = decodeURIComponent(url.pathname).replace(/^\/+/, '');
    if (rel.startsWith('samples/')) return serve(SAMPLES_DIR, rel.slice('samples/'.length));
    if (rel.startsWith('stream/')) {
      const r = streamCore.handle(SAMPLES_DIR, rel.slice('stream/'.length), url.searchParams);
      return new Response(r.body, { status: r.status, headers: { ...ISOLATION, 'Content-Type': r.type, 'Cache-Control': 'no-store' } });
    }
    return serve(APP_DIR, rel || 'index.html');
  });

  ipcMain.handle('open-file', async () => {
    const r = await dialog.showOpenDialog({ title: 'Open VTP file', filters: [{ name: 'VTK PolyData', extensions: ['vtp'] }], properties: ['openFile'] });
    if (r.canceled || !r.filePaths[0]) return null;
    const buf = await fs.promises.readFile(r.filePaths[0]);
    return { name: path.basename(r.filePaths[0]), buffer: buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength) };
  });
  ipcMain.handle('open-project', async () => {
    const r = await dialog.showOpenDialog({ title: 'Open project', filters: [{ name: 'VPCA project', extensions: ['json'] }], properties: ['openFile'] });
    if (r.canceled || !r.filePaths[0]) return null;
    return { name: path.basename(r.filePaths[0]), text: await fs.promises.readFile(r.filePaths[0], 'utf8') };
  });
  ipcMain.handle('save-file', async (_e, name, data) => {
    const isLog = /\.(jsonl|csv)$/.test(name) || /benchmark/.test(name);
    const r = await dialog.showSaveDialog({ defaultPath: path.join(isLog ? logsDir() : app.getPath('documents'), name) });
    if (r.canceled || !r.filePath) return null;
    await fs.promises.writeFile(r.filePath, typeof data === 'string' ? data : Buffer.from(data));
    return r.filePath;
  });
  ipcMain.handle('list-samples', async () => {
    if (!fs.existsSync(SAMPLES_DIR)) return [];
    return fs.readdirSync(SAMPLES_DIR).filter(f => f.endsWith('.vtp')).sort().map(f => ({ name: f, size: fs.statSync(path.join(SAMPLES_DIR, f)).size, stream: streamCore.hasStream(SAMPLES_DIR, f) }));
  });
  ipcMain.handle('read-sample', async (_e, name) => {
    const buf = await fs.promises.readFile(path.join(SAMPLES_DIR, path.basename(name)));
    return buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength);
  });
  ipcMain.handle('set-flags', async (_e, next) => {
    // remembered for this session; relaunch picks them up from the page URL
    Object.assign(flags, next);
    return true;
  });

  createWindow();
  app.on('activate', () => { if (BrowserWindow.getAllWindows().length === 0) createWindow(); });
});

app.on('window-all-closed', () => { if (process.platform !== 'darwin') app.quit(); });
