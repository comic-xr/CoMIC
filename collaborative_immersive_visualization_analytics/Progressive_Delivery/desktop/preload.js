// Exposes a small, safe API to the page as window.vpcaDesktop.
const { contextBridge, ipcRenderer } = require('electron');

const arg = process.argv.find(a => a.startsWith('--vpca-flags='));
let flags = {};
try { flags = arg ? JSON.parse(arg.slice('--vpca-flags='.length)) : {}; } catch { flags = {}; }

contextBridge.exposeInMainWorld('vpcaDesktop', {
  flags,
  openFile: () => ipcRenderer.invoke('open-file'),
  openProject: () => ipcRenderer.invoke('open-project'),
  saveFile: (name, data) => ipcRenderer.invoke('save-file', name, data),
  listSamples: () => ipcRenderer.invoke('list-samples'),
  readSample: (name) => ipcRenderer.invoke('read-sample', name),
  setFlags: (f) => ipcRenderer.invoke('set-flags', f),
});
