// Runs the visibility test (visibility.js) on a background thread, so a big
// turn of the camera or the headset never stalls a frame on the main thread.
// 'init' hands over the per-zone samples once; every 'seen' message carries a
// camera (and the density levels) and is answered with the zones seen.
import { computeSeen } from './visibility.js';

let base = null;
self.onmessage = (e) => {
  const m = e.data;
  if (m.type === 'init') { base = m.base; return; }
  if (m.type === 'seen' && base) {
    const t0 = performance.now();
    const { seen, opaque } = computeSeen({ ...base, ...m.params });
    self.postMessage({ type: 'seen', id: m.id, seen, opaque, ms: performance.now() - t0 }, [seen.buffer]);
  }
};
