import { partitionDataset, zoneRecord } from '../src/compute/engine.js';
import { nodeEnv } from './node-env.mjs';

function makeData(N, seed = 1) {
  let s = seed;
  const rnd = () => ((s = (s * 1664525 + 1013904223) >>> 0) / 2 ** 32);
  const pos = new Float32Array(N * 3), temp = new Float32Array(N), pres = new Float32Array(N);
  for (let i = 0; i < N; i++) {
    const g = i % 3;
    pos[3 * i] = g === 0 ? Math.round(rnd() * 20) : rnd() * 50;        // many exact duplicates on x
    pos[3 * i + 1] = g === 1 ? i / N : rnd() * 10;                          // already-sorted run on y
    pos[3 * i + 2] = g === 2 ? 0 : rnd();                                   // flat on z
    temp[i] = 300 + rnd() * 10 + (i % 997 === 0 ? 500 : 0);                // a few hot outliers
    pres[i] = 100 + rnd();
  }
  return { pos, feats: [{ name: 'temperature', data: temp }, { name: 'pressure', data: pres }] };
}

// Independent reference: sort each node by (coord, index), split at floor(n/2).
function reference(pos, N, depth) {
  let nodes = [Uint32Array.from({ length: N }, (_, i) => i)];
  for (let l = 0; l < depth; l++) {
    const next = [];
    for (const idx of nodes) {
      const mn = [Infinity, Infinity, Infinity], mx = [-Infinity, -Infinity, -Infinity];
      for (const i of idx) for (let a = 0; a < 3; a++) { mn[a] = Math.min(mn[a], pos[3 * i + a]); mx[a] = Math.max(mx[a], pos[3 * i + a]); }
      let ax = 0, best = mx[0] - mn[0];
      if (mx[1] - mn[1] > best) { ax = 1; best = mx[1] - mn[1]; }
      if (mx[2] - mn[2] > best) ax = 2;
      const sorted = Array.from(idx).sort((a, b) => pos[3 * a + ax] - pos[3 * b + ax] || a - b);
      const mid = Math.floor(sorted.length / 2);
      next.push(Uint32Array.from(sorted.slice(0, mid)), Uint32Array.from(sorted.slice(mid)));
    }
    nodes = next;
  }
  const zoneOf = new Uint32Array(N);
  nodes.forEach((idx, z) => { for (const i of idx) zoneOf[i] = z; });
  return zoneOf;
}

let fail = 0;
const check = (name, ok, extra = '') => { console.log(`${ok ? 'ok  ' : 'FAIL'} ${name} ${extra}`); if (!ok) fail++; };

const N = 200_003, zoneSize = 1000;
const { pos, feats } = makeData(N);
const runs = {};
for (const threads of [1, 2, 4, 8]) {
  const env = threads === 1 ? { ...nodeEnv, sharedOK: false } : nodeEnv;
  const Z = await partitionDataset({ positions: pos, featureArrays: feats, zoneSize, threads, env });
  runs[threads] = Z;
  const t = Z.timings;
  console.log(`threads=${threads} mode=${t.mode} zones=${Z.L} sizes ${Z.minSize}..${Z.maxSize}  split ${t.split.toFixed(0)} ms, order ${t.order.toFixed(0)} ms, stats ${t.stats.toFixed(0)} ms`);
}
const Z1 = runs[1];
check('equal sizes (spread <= 1)', Z1.maxSize - Z1.minSize <= 1, `${Z1.minSize}..${Z1.maxSize}`);
check('zone size <= target', Z1.maxSize <= zoneSize);
check('every point in exactly one zone', Z1.offsets[Z1.L] === N && new Set(Z1.perm).size === N);
for (const t of [2, 4, 8]) {
  const Zt = runs[t];
  let same = Zt.perm.length === Z1.perm.length;
  for (let i = 0; same && i < N; i++) if (Zt.perm[i] !== Z1.perm[i]) same = false;
  check(`identical result on ${t} threads (zones and order)`, same);
}
const ref = reference(pos, N, Z1.depth);
let agree = 0;
for (let i = 0; i < N; i++) if (ref[i] === Z1.zoneOf[i]) agree++;
check('matches independent reference implementation', agree === N, `${agree}/${N}`);

// stats against plain JS for a few zones
let statsOK = true;
for (const z of [0, 7, Z1.L - 1]) {
  const r = zoneRecord(Z1, z);
  let sum = 0, mn = Infinity, mx = -Infinity, cnt = 0;
  for (let k = Z1.offsets[z]; k < Z1.offsets[z + 1]; k++) { const v = feats[0].data[Z1.perm[k]]; sum += v; mn = Math.min(mn, v); mx = Math.max(mx, v); cnt++; }
  const a = r.attr(0);
  if (Math.abs(a.mean - sum / cnt) > 1e-3 * Math.abs(sum / cnt) || a.min !== mn || a.max !== mx || r.count !== cnt) statsOK = false;
  const h = Array.from(a.hist).reduce((s, v) => s + v, 0);
  if (Math.abs(h - 1) > 1e-4) statsOK = false;
}
check('zone statistics match plain JS', statsOK);
let outl = 0; for (let i = 0; i < N; i++) if (Z1.pointFlags[i] & 16) outl++;
check('hot outliers flagged', outl >= Math.floor(N / 997) && outl < N / 50, `${outl} flagged, ${Math.ceil(N / 997)} planted`);

// coarse-to-fine: first 10% of a zone spans most of its box
let spread = 0, tested = 0;
for (let z = 0; z < Z1.L; z += 17) {
  const lo = Z1.offsets[z], hi = Z1.offsets[z + 1], k = lo + Math.max(2, Math.floor((hi - lo) / 10));
  const fullMn = [Infinity, Infinity, Infinity], fullMx = [-Infinity, -Infinity, -Infinity], mn = [...fullMn], mx = [...fullMx];
  for (let j = lo; j < hi; j++) for (let a = 0; a < 3; a++) { const v = pos[3 * Z1.perm[j] + a]; fullMn[a] = Math.min(fullMn[a], v); fullMx[a] = Math.max(fullMx[a], v); if (j < k) { mn[a] = Math.min(mn[a], v); mx[a] = Math.max(mx[a], v); } }
  let cov = 0, dims = 0;
  for (let a = 0; a < 3; a++) if (fullMx[a] > fullMn[a]) { cov += (mx[a] - mn[a]) / (fullMx[a] - fullMn[a]); dims++; }
  spread += dims ? cov / dims : 1; tested++;
}
check('first 10% of each zone covers its box (coarse-to-fine)', spread / tested > 0.75, `mean coverage ${(100 * spread / tested).toFixed(0)}%`);

const G = await partitionDataset({ positions: pos, featureArrays: feats, mode: 'grid', threads: 4, env: nodeEnv });
check('grid mode runs (unequal zones)', G.offsets[G.L] === N, `${G.L} cells, sizes ${G.minSize}..${G.maxSize}`);
Object.values(runs).forEach(Z => Z.engine.dispose()); G.engine.dispose();
process.exit(fail ? 1 : 0);
