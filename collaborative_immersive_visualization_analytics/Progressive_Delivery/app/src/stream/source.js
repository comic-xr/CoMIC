// Zone streaming, browser side. Opens a dataset prepared by
// tools/prepare_stream.mjs from the server (/stream/<file.vtp>/...): it
// downloads only the small index (zone layout, statistics, a few sample points
// per zone for the visibility test) and then fetches point ranges on demand.
//
// It returns the same shapes the rest of the app uses for a file read whole:
//   Z (zones) and D (dataset), with full-length typed arrays that are filled as
//   points arrive (point i = the i-th point of the stream, zone after zone, so
//   the zone order is the identity: Z.perm[k] = k).
// Parts that never arrive are never written, so the operating system usually
// backs those pages with memory only when data lands there. What arrives stays
// in these arrays (a zone cut back by the memory limit is taken from here when it
// is needed again); the limit frees the view's copy and the GPU buffers.

const MAX_RANGES = 400;                 // per request (keeps the address short)
const MAX_REQUEST_BYTES = 32 * 1024 * 1024;

export async function openStream(name, { base = 'stream/', onProgress = () => {} } = {}) {
  const url = base + name.split('/').map(encodeURIComponent).join('/') + '/';
  const t0 = performance.now();
  const r = await fetch(url + 'meta.json');
  if (!r.ok) throw new Error(r.status === 404 ? `${name} has not been prepared for streaming (node tools/prepare_stream.mjs)` : `HTTP ${r.status}`);
  const meta = await r.json();
  onProgress(`Streaming ${name}: reading the zone index…`);
  const ir = await fetch(url + 'index.bin');
  if (!ir.ok) throw new Error(`index: HTTP ${ir.status}`);
  const idx = await ir.arrayBuffer();
  const sec = (k) => { const s = meta.sections[k]; return new globalThis[s.type](idx, s.byteOffset, s.length); };
  const { N, L, K } = meta, S = meta.samples;
  const offsets = Uint32Array.from(sec('offsets'));
  const positions = new Float32Array(3 * N);
  const arrays = meta.arrays.map((a) => ({ name: a.name, source: a.source, data: new Float32Array(N), meta: a }));
  const perm = new Uint32Array(N); for (let k = 0; k < N; k++) perm[k] = k;
  const zoneOf = L <= 65535 ? new Uint16Array(N) : new Uint32Array(N);
  for (let z = 0; z < L; z++) zoneOf.fill(z, offsets[z], offsets[z + 1]);
  // the sample points (start of each zone) are known up front: the visibility test needs them
  const samples = sec('samples');
  for (let z = 0; z < L; z++) {
    const n = Math.min(S, offsets[z + 1] - offsets[z]);
    positions.set(samples.subarray(z * S * 3, (z * S + n) * 3), 3 * offsets[z]);
  }
  const indexMs = performance.now() - t0;
  const Z = {
    mode: 'stream', N, A: meta.A, L, R: meta.R, depth: meta.depth, gridDims: null,
    featureNames: meta.featureNames,
    engine: { dispose() {} },
    positions, attrs: null, perm, offsets, stats: Float32Array.from(sec('stats')),
    pointFlags: new Uint8Array(N), zoneOf,
    med: Float32Array.from(meta.med), mad: Float32Array.from(meta.mad), gmin: Float32Array.from(meta.gmin), gmax: Float32Array.from(meta.gmax),
    bmin: meta.bmin, bmax: meta.bmax, diag: meta.diag, minSize: meta.minSize, maxSize: meta.maxSize,
    timings: { total: indexMs, copy: 0, split: 0, order: 0, stats: 0, mode: 'server', threads: 0, indexMs, indexBytes: idx.byteLength },
    stream: { meta, url, S, zmin: sec('zmin'), zmax: sec('zmax'), zhist: sec('zhist'), quantiles: sec('quantiles') },
  };
  const D = { name, n: N, positions, arrays, info: { ...(meta.info || {}), stream: true }, stream: true };
  const src = createSource({ url, meta, Z, D });
  return { meta, Z, D, source: src };
}

// fetch point ranges [[start, count], ...] and write them into Z.positions / D.arrays
function createSource({ url, meta, Z, D }) {
  const K = meta.K, stride = 3 + K, bpp = meta.bytesPerPoint;
  let onWrite = null;   // (start, count) after values are written (e.g. real colours)
  let totalBytes = 0, requests = 0;

  function write(ranges, buf) {
    const f = new Float32Array(buf);
    const P = Z.positions, cols = D.arrays.map(a => a.data);
    let o = 0;
    for (const [a, n] of ranges) {
      for (let j = 0; j < n; j++, o += stride) {
        const i = a + j;
        P[3 * i] = f[o]; P[3 * i + 1] = f[o + 1]; P[3 * i + 2] = f[o + 2];
        for (let k = 0; k < K; k++) cols[k][i] = f[o + 3 + k];
      }
      if (onWrite) onWrite(a, n);
    }
  }

  // one request (ranges already merged and within the limits)
  async function get(ranges, signal) {
    const q = ranges.map(([a, n]) => `${a}:${n}`).join(',');
    const r = await fetch(`${url}points?r=${q}`, { signal, cache: 'no-store' });
    if (!r.ok) throw new Error(`points: HTTP ${r.status} ${await r.text()}`);
    const buf = await r.arrayBuffer();
    let want = 0; for (const [, n] of ranges) want += n * bpp;
    if (buf.byteLength !== want) throw new Error(`points: got ${buf.byteLength} bytes, expected ${want}`);
    totalBytes += buf.byteLength; requests++;
    return buf;
  }

  // merge touching ranges, then split into requests within the limits
  function plan(ranges) {
    const sorted = ranges.slice().sort((x, y) => x[0] - y[0]);
    const merged = [];
    for (const [a, n] of sorted) {
      const last = merged[merged.length - 1];
      if (last && last[0] + last[1] === a) last[1] += n; else merged.push([a, n]);
    }
    const out = []; let cur = [], bytes = 0;
    const maxPts = Math.floor(MAX_REQUEST_BYTES / bpp);
    for (let [a, n] of merged) {
      while (n > 0) {
        const take = Math.min(n, maxPts - Math.floor(bytes / bpp));
        if (take <= 0 || cur.length >= MAX_RANGES) { out.push(cur); cur = []; bytes = 0; continue; }
        cur.push([a, take]); bytes += take * bpp; a += take; n -= take;
      }
    }
    if (cur.length) out.push(cur);
    return out;
  }

  return {
    bytesPerPoint: bpp,
    get totalBytes() { return totalBytes; },
    get requests() { return requests; },
    set onWrite(fn) { onWrite = fn; },
    // fetch and write; resolves with the byte count
    async fetch(ranges, signal) {
      let bytes = 0;
      for (const part of plan(ranges)) { const buf = await get(part, signal); write(part, buf); bytes += buf.byteLength; }
      return bytes;
    },
    // every point, into separate arrays (not drawn): the reference picture for
    // the image-quality measure. onProgress(doneBytes, totalBytes)
    async fetchAll(onProgress = () => {}) {
      const N = meta.N, pos = new Float32Array(3 * N), cols = meta.arrays.map(() => new Float32Array(N));
      const step = Math.max(1, Math.floor(MAX_REQUEST_BYTES / bpp));
      for (let a = 0; a < N; a += step) {
        const n = Math.min(step, N - a);
        const f = new Float32Array(await get([[a, n]]));
        for (let j = 0, o = 0; j < n; j++, o += stride) {
          const i = a + j;
          pos[3 * i] = f[o]; pos[3 * i + 1] = f[o + 1]; pos[3 * i + 2] = f[o + 2];
          for (let k = 0; k < K; k++) cols[k][i] = f[o + 3 + k];
        }
        onProgress((a + n) * bpp, N * bpp);
      }
      return { positions: pos, arrays: meta.arrays.map((m, k) => ({ name: m.name, data: cols[k] })) };
    },
  };
}

// ---- estimates from the index (stream mode has no full data on the client) ----

// value of array k at quantile q (0..1), from the prepared quantile table
export function quantileOf(Z, k, q) {
  const NQ = Z.stream.meta.quantiles, t = Z.stream.quantiles;
  return t[k * NQ + Math.max(0, Math.min(NQ - 1, Math.round(q * (NQ - 1))))];
}

// share of each zone's points with array k above (dir 'above') or below thr, from the zone histograms
export function zoneShareBeyond(Z, k, thr, dir) {
  const { meta, zhist } = Z.stream, K = meta.K, HB = meta.histBins, a = meta.arrays[k];
  const lo = a.min, span = a.max - lo, out = new Float32Array(Z.L);
  const x = span > 0 ? Math.max(0, Math.min(HB, (thr - lo) / span * HB)) : (thr < lo ? 0 : HB);
  const full = Math.floor(x), frac = x - full;
  for (let z = 0; z < Z.L; z++) {
    const h = (z * K + k) * HB;
    let below = 0;
    for (let b = 0; b < full && b < HB; b++) below += zhist[h + b];
    if (full < HB) below += frac * zhist[h + full];
    out[z] = dir === 'above' ? Math.max(0, 1 - below) : below;
  }
  return out;
}
