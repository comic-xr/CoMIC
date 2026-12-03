// Parses a VTP file off the main thread and transfers the arrays back.
import { parseVTP } from './parse.js';

self.onmessage = async (ev) => {
  const { buffer, maxPoints } = ev.data;
  try {
    const r = await parseVTP(buffer, {
      maxPoints,
      onProgress: (m) => self.postMessage({ type: 'progress', message: m }),
      onPreview: (xyz) => self.postMessage({ type: 'preview', xyz }, [xyz.buffer]),
    });
    self.postMessage({ type: 'done', result: r }, [r.positions.buffer, ...r.arrays.map(a => a.data.buffer)]);
  } catch (e) {
    self.postMessage({ type: 'error', message: e.message });
  }
};
