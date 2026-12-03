// Standalone VPCA server: the built app (app/dist), the samples folder and zone
// streaming, with the headers the app needs (cross-origin isolation for
// multi-threaded WebAssembly). Use it to serve VPCA from one computer to others
// on the network (for example a laptop serving a Quest), without the dev server.
//
//   cd app && npm run build                     (once, and after changing the app)
//   node server/stream_server.mjs                http://<this-computer>:8090
//   node server/stream_server.mjs --data D:\scans --port 8090 --mbps 20
//     --data  folder with .vtp files (and their .vpcs folders from tools/prepare_stream.mjs)
//     --mbps  pace stream answers to this many Mbit/s (try a slow link on one machine)
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const core = createRequire(import.meta.url)('./stream_core.cjs');
const args = process.argv.slice(2);
const opt = (k, d) => { const i = args.indexOf(`--${k}`); return i >= 0 ? args[i + 1] : d; };
const PORT = Number(opt('port', 8090));
const DATA = path.resolve(opt('data', path.resolve(HERE, '../samples')));
const APP = path.resolve(opt('app', path.resolve(HERE, '../app/dist')));
const MBPS = Number(opt('mbps', 0));

const ISOLATION = {
  'Cross-Origin-Opener-Policy': 'same-origin',
  'Cross-Origin-Embedder-Policy': 'require-corp',
  'Cross-Origin-Resource-Policy': 'same-origin',
};
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.wasm': 'application/wasm', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png' };

function listVtp(root, rel = '', depth = 0, out = []) {
  if (!fs.existsSync(root) || depth > 4) return out;
  for (const e of fs.readdirSync(path.join(root, rel), { withFileTypes: true })) {
    const r = rel ? `${rel}/${e.name}` : e.name;
    if (e.isDirectory() && !e.name.endsWith('.vpcs')) listVtp(root, r, depth + 1, out);
    else if (e.name.toLowerCase().endsWith('.vtp')) out.push(r);
  }
  return out;
}

function sendFile(res, root, rel) {
  const file = path.resolve(root, rel);
  if (!file.startsWith(root + path.sep) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) { res.writeHead(404, ISOLATION); return res.end('not found'); }
  res.writeHead(200, { ...ISOLATION, 'Content-Type': TYPES[path.extname(file)] || 'application/octet-stream', 'Content-Length': fs.statSync(file).size });
  fs.createReadStream(file).pipe(res);
}

const stream = core.middleware(DATA, '/stream/', { mbps: MBPS, headers: ISOLATION });
http.createServer((req, res) => {
  const u = new URL(req.url, 'http://x');
  const p = decodeURIComponent(u.pathname);
  if (p.startsWith('/stream/')) return stream(req, res);
  if (p === '/samples/index.json') {
    const files = listVtp(DATA).sort().map(f => ({ name: f, size: fs.statSync(path.join(DATA, f)).size, stream: core.hasStream(DATA, f) }));
    res.writeHead(200, { ...ISOLATION, 'Content-Type': 'application/json' });
    return res.end(JSON.stringify(files));
  }
  if (p.startsWith('/samples/')) return sendFile(res, DATA, p.slice('/samples/'.length));
  if (!fs.existsSync(path.join(APP, 'index.html'))) { res.writeHead(503, ISOLATION); return res.end('The app is not built: run "npm run build" in app/ first.'); }
  return sendFile(res, APP, p === '/' ? 'index.html' : p.slice(1));
}).listen(PORT, () => {
  console.log(`VPCA server on http://localhost:${PORT}  (data: ${DATA}${MBPS ? `, streams paced to ${MBPS} Mbit/s` : ''})`);
});
