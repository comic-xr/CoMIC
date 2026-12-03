// The AI zone ranker, running in the app with ONNX Runtime Web.
// 'webgpu' runs the model on the GPU through WebGPU; if WebGPU is not
// available it falls back to WebAssembly (CPU) and says so.
import * as ort from 'onnxruntime-web/webgpu';
import { F } from './features.js';

export async function createRanker(mode, onStatus = () => {}) {
  if (mode === 'off') return null;
  ort.env.wasm.wasmPaths = new URL('ort/', document.baseURI).href;
  ort.env.wasm.numThreads = self.crossOriginIsolated ? Math.min(4, navigator.hardwareConcurrency || 2) : 1;
  ort.env.logLevel = 'error';
  const url = new URL('models/ranker.onnx', document.baseURI).href;
  const model = new Uint8Array(await (await fetch(url)).arrayBuffer());

  let session = null, backend = null, note = '';
  if (mode === 'webgpu') {
    if (!navigator.gpu) note = 'WebGPU not available in this browser';
    else {
      try {
        session = await ort.InferenceSession.create(model, { executionProviders: ['webgpu'] });
        backend = 'webgpu';
      } catch (e) { note = `WebGPU failed: ${e.message}`; }
    }
  }
  if (!session) {
    session = await ort.InferenceSession.create(model, { executionProviders: ['wasm'] });
    backend = 'wasm';
  }
  onStatus({ backend, note });

  let busy = false;
  return {
    backend, note,
    // features: Float32Array(L * F) -> Float32Array(L) scores, or null if a run is still busy
    async score(features, L) {
      if (busy) return null;
      busy = true;
      const t0 = performance.now();
      try {
        const out = await session.run({ features: new ort.Tensor('float32', features, [L, F]) });
        const data = out.scores.data instanceof Float32Array ? out.scores.data : Float32Array.from(out.scores.data);
        return { scores: data, ms: performance.now() - t0 };
      } finally { busy = false; }
    },
  };
}
