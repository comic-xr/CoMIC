// One thread of the WebAssembly pool. It shares the kernel's memory with the
// main thread and every other worker; each worker has its own stack region.
import { runTask } from './tasks.js';

let ex = null, memory = null;

self.onmessage = async (ev) => {
  const msg = ev.data;
  try {
    if (msg.type === 'init') {
      memory = msg.memory;
      const inst = await WebAssembly.instantiate(msg.module, { env: { memory } });
      ex = inst.exports;
      ex.__stack_pointer.value = msg.stackTop; // private stack for this thread
      self.postMessage({ type: 'ready' });
    } else if (msg.type === 'task') {
      const t0 = performance.now();
      for (const t of msg.tasks) runTask(ex, memory, t);
      self.postMessage({ type: 'done', id: msg.id, ms: performance.now() - t0 });
    }
  } catch (e) {
    self.postMessage({ type: 'error', id: msg.id, message: e.message });
  }
};
