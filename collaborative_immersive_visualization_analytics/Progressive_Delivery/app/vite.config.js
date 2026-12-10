// Dev server + build for the VPCA app.
//   npm run dev        -> http://localhost:5173   (laptop; Quest over USB with `npm run quest:usb`)
//   npm run dev:https  -> https://<laptop-ip>:5173 (Quest Browser over Wi-Fi; WebXR needs HTTPS there)
//  - COOP/COEP headers make the page "cross-origin isolated", which is what
//    enables SharedArrayBuffer and therefore multi-threaded WebAssembly.
//  - ONNX Runtime Web: its 'external wasm' build is used, and the two files it
//    loads at run time are copied to public/ort/ (one copy, not bundled twice).
//  - The repo's samples/ folder is served at /samples/ (with an index.json list).
//    Set VPCA_DATA to serve another folder instead (its .vtp files, also in
//    sub-folders), e.g. in PowerShell:  $env:VPCA_DATA="C:\DOCS\Project\dataset"; npm run dev
//  - Zone streaming: files prepared with tools/prepare_stream.mjs are served
//    zone by zone at /stream/ (see server/stream_core.cjs). VPCA_STREAM_MBPS=20
//    paces those answers to 20 Mbit/s, to try a slow link on one machine.
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { defineConfig } from 'vite';
import basicSsl from '@vitejs/plugin-basic-ssl';

const ISOLATION = {
  'Cross-Origin-Opener-Policy': 'same-origin',
  'Cross-Origin-Embedder-Policy': 'require-corp',
  'Cross-Origin-Resource-Policy': 'same-origin',
};
const SAMPLES = path.resolve(process.env.VPCA_DATA || path.resolve(__dirname, '../samples'));
const streamCore = createRequire(path.resolve(__dirname, 'vite.config.js'))('../server/stream_core.cjs');
const STREAM_MBPS = Number(process.env.VPCA_STREAM_MBPS || 0);

// every .vtp file under the folder (up to 4 levels deep), as paths relative to it
function listVtp(root, rel = '', depth = 0, out = []) {
  if (!fs.existsSync(root) || depth > 4) return out;
  for (const e of fs.readdirSync(path.join(root, rel), { withFileTypes: true })) {
    const r = rel ? `${rel}/${e.name}` : e.name;
    if (e.isDirectory()) listVtp(root, r, depth + 1, out);
    else if (e.name.toLowerCase().endsWith('.vtp')) out.push(r);
  }
  return out;
}

function copyOrtWasm() {
  const src = path.resolve(__dirname, 'node_modules/onnxruntime-web/dist');
  const dst = path.resolve(__dirname, 'public/ort');
  if (!fs.existsSync(src)) return;
  fs.mkdirSync(dst, { recursive: true });
  for (const f of ['ort-wasm-simd-threaded.asyncify.mjs', 'ort-wasm-simd-threaded.asyncify.wasm']) {
    fs.copyFileSync(path.join(src, f), path.join(dst, f));
  }
}

function samplesPlugin() {
  const handler = (req, res, next) => {
    if (!req.url.startsWith('/samples/')) return next();
    const name = decodeURIComponent(req.url.slice('/samples/'.length).split('?')[0]);
    if (name === 'index.json') {
      const files = listVtp(SAMPLES).sort();
      res.setHeader('Content-Type', 'application/json');
      return res.end(JSON.stringify(files.map(f => ({ name: f, size: fs.statSync(path.join(SAMPLES, f)).size, stream: streamCore.hasStream(SAMPLES, f) }))));
    }
    const file = path.resolve(SAMPLES, name);
    if (!file.startsWith(SAMPLES + path.sep) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) { res.statusCode = 404; return res.end('not found'); }
    res.setHeader('Content-Type', 'application/octet-stream');
    fs.createReadStream(file).pipe(res);
  };
  const stream = streamCore.middleware(SAMPLES, '/stream/', { mbps: STREAM_MBPS });
  return {
    name: 'vpca-samples',
    configureServer(s) { s.middlewares.use(handler); s.middlewares.use(stream); },
    configurePreviewServer(s) { s.middlewares.use(handler); s.middlewares.use(stream); },
  };
}


copyOrtWasm();
console.log(`  VPCA data folder: ${SAMPLES}` + (STREAM_MBPS ? ` (streams paced to ${STREAM_MBPS} Mbit/s)` : ''));

export default defineConfig(({ mode }) => ({
  base: './',
  plugins: [samplesPlugin(), ...(mode === 'https' ? [basicSsl()] : [])],
  server: { host: true, port: 5173, headers: ISOLATION },
  preview: { host: true, port: 4173, headers: ISOLATION },
  worker: { format: 'es' },
  resolve: { conditions: ['onnxruntime-web-use-extern-wasm'] },
  optimizeDeps: { exclude: ['onnxruntime-web'] },
  build: { target: 'es2022', chunkSizeWarningLimit: 4000 },
}));
