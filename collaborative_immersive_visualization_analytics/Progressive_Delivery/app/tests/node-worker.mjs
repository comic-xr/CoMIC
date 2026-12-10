// Runs src/compute/pool.worker.js inside a Node worker_thread (web-style self).
import { parentPort } from 'node:worker_threads';
globalThis.self = globalThis;
globalThis.postMessage = (m) => parentPort.postMessage(m);
parentPort.on('message', (data) => globalThis.onmessage && globalThis.onmessage({ data }));
await import('../src/compute/pool.worker.js');
