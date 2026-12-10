// Zone streaming: serves a dataset that tools/prepare_stream.mjs divided ONCE
// into zones, so a viewer downloads only the parts it needs instead of the
// whole .vtp file. Used by the Vite dev server (app/vite.config.js), the
// desktop app (desktop/main.js) and the standalone server (server/stream_server.mjs).
//
// A prepared dataset is a folder <name>.vpcs next to <name>.vtp:
//   meta.json    sizes, array names and ranges, layout of index.bin
//   index.bin    per-zone data: offsets, statistics, sample points, value ranges
//   points.bin   every point as float32 [x, y, z, array0, array1, ...], zone after
//                zone, each zone in its coarse-to-fine order (large datasets: split
//                into points.0.bin, points.1.bin, ..., listed in meta.parts)
//
// Routes (relative to the stream root, e.g. /stream/):
//   <file.vtp>/meta.json
//   <file.vtp>/index.bin
//   <file.vtp>/points?r=start:count,start:count,...   (point ranges, in file order)
// The points route answers with the requested ranges back to back.
'use strict';
const fs = require('fs');
const path = require('path');

const MAX_BYTES = 64 * 1024 * 1024;   // largest answer to one points request

const folderOf = (root, vtpRel) => path.resolve(root, vtpRel.replace(/\.vtp$/i, '') + '.vpcs');

// true when a prepared folder exists for this .vtp (relative to root)
function hasStream(root, vtpRel) {
  return fs.existsSync(path.join(folderOf(root, vtpRel), 'meta.json'));
}

const metaCache = new Map();
function readMeta(dir) {
  const f = path.join(dir, 'meta.json');
  const st = fs.statSync(f);
  const c = metaCache.get(dir);
  if (c && c.mtime === st.mtimeMs) return c.meta;
  const meta = JSON.parse(fs.readFileSync(f, 'utf8'));
  metaCache.set(dir, { mtime: st.mtimeMs, meta });
  return meta;
}

// rel: '<file.vtp>/<route>' (no leading slash), query: URLSearchParams
// returns {status, type, body: Buffer|string}
function handle(root, rel, query) {
  const m = rel.match(/^(.+\.vtp)\/(meta\.json|index\.bin|points)$/i);
  if (!m) return { status: 404, type: 'text/plain', body: 'not found' };
  const dir = folderOf(root, m[1]);
  if (!dir.startsWith(path.resolve(root) + path.sep) || !fs.existsSync(path.join(dir, 'meta.json'))) {
    return { status: 404, type: 'text/plain', body: 'this file has not been prepared for streaming (run tools/prepare_stream.mjs)' };
  }
  if (m[2] === 'meta.json') return { status: 200, type: 'application/json', body: fs.readFileSync(path.join(dir, 'meta.json')) };
  if (m[2] === 'index.bin') return { status: 200, type: 'application/octet-stream', body: fs.readFileSync(path.join(dir, 'index.bin')) };

  const meta = readMeta(dir);
  const bpp = meta.bytesPerPoint, N = meta.N;
  const spec = String(query.get('r') || '');
  const ranges = [];
  let total = 0;
  for (const part of spec.split(',')) {
    if (!part) continue;
    const [a, b] = part.split(':').map(Number);
    if (!Number.isInteger(a) || !Number.isInteger(b) || a < 0 || b <= 0 || a + b > N) return { status: 400, type: 'text/plain', body: `bad range ${part}` };
    ranges.push([a, b]); total += b * bpp;
  }
  if (!ranges.length) return { status: 400, type: 'text/plain', body: 'no ranges (r=start:count,...)' };
  if (total > MAX_BYTES) return { status: 413, type: 'text/plain', body: `too much in one request (${total} bytes, at most ${MAX_BYTES})` };
  const out = Buffer.allocUnsafe(total);
  const parts = meta.parts || [{ file: 'points.bin', first: 0, count: N }];
  const fds = new Map();
  const fdOf = (p) => { if (!fds.has(p.file)) fds.set(p.file, fs.openSync(path.join(dir, p.file), 'r')); return fds.get(p.file); };
  try {
    let o = 0;
    for (const [a, b] of ranges) {
      // a range may run across two parts
      for (const p of parts) {
        const s0 = Math.max(a, p.first), s1 = Math.min(a + b, p.first + p.count);
        if (s1 <= s0) continue;
        fs.readSync(fdOf(p), out, o + (s0 - a) * bpp, (s1 - s0) * bpp, (s0 - p.first) * bpp);
      }
      o += b * bpp;
    }
  } finally { for (const fd of fds.values()) fs.closeSync(fd); }
  return { status: 200, type: 'application/octet-stream', body: out };
}

// Connect/Express-style middleware for Node HTTP servers (Vite, standalone).
// mbps > 0 paces every answer to that many megabits per second (a slow link on
// one machine, for demos and measurements); 0 = as fast as the machine allows.
function middleware(root, prefix = '/stream/', { mbps = 0, headers = {} } = {}) {
  return (req, res, next) => {
    if (!req.url.startsWith(prefix)) return next ? next() : undefined;
    const u = new URL(req.url, 'http://x');
    const rel = decodeURIComponent(u.pathname.slice(prefix.length));
    let r;
    try { r = handle(root, rel, u.searchParams); } catch (e) { r = { status: 500, type: 'text/plain', body: String(e.message) }; }
    for (const [k, v] of Object.entries(headers)) res.setHeader(k, v);
    res.statusCode = r.status;
    res.setHeader('Content-Type', r.type);
    res.setHeader('Cache-Control', 'no-store');
    const body = Buffer.isBuffer(r.body) ? r.body : Buffer.from(String(r.body));
    res.setHeader('Content-Length', body.length);
    if (!(mbps > 0) || body.length < 16384) return res.end(body);
    // paced: 64 KB pieces, each after the time the link would need for it
    const piece = 65536, bytesPerMs = mbps * 1e6 / 8 / 1000, t0 = Date.now();
    let o = 0;
    const pump = () => {
      while (o < body.length) {
        const due = t0 + (o + piece) / bytesPerMs;
        if (Date.now() < due) return setTimeout(pump, Math.max(1, due - Date.now()));
        res.write(body.subarray(o, Math.min(body.length, o + piece))); o += piece;
      }
      res.end();
    };
    pump();
  };
}

module.exports = { handle, middleware, hasStream, folderOf };
