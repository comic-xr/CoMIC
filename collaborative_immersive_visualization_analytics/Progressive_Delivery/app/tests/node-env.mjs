import fs from 'node:fs';
import { Worker } from 'node:worker_threads';
const here = new URL('.', import.meta.url);
export const nodeEnv = {
  sharedOK: true,
  loadWasm: async (name) => fs.readFileSync(new URL(`../public/wasm/${name}`, here)),
  makeWorker: () => {
    const w = new Worker(new URL('./node-worker.mjs', here));
    const shim = { onmessage: null, onerror: null, postMessage: (m) => w.postMessage(m), terminate: () => w.terminate() };
    w.on('message', (data) => shim.onmessage && shim.onmessage({ data }));
    w.on('error', (e) => shim.onerror && shim.onerror(e));
    return shim;
  },
};
