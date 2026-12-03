// WebAssembly engine: memory, worker pool, and the partition pipeline.
//
//   multi-threaded : SharedArrayBuffer memory + N Web Workers (needs the page to be
//                    cross-origin isolated: COOP/COEP headers, which the desktop
//                    app and the dev server both send)
//   single-thread  : fallback, the same kernel without shared memory, on the main thread
import { runTask } from './tasks.js';

export const BASE = 1 << 20;          // bytes below this belong to the kernel itself
const STACK = 256 * 1024;             // per-thread stack
export const ZTHRESH = 3.5;           // robust z-score for "outlier"

export async function createEngine({ totalBytes, threads, loadWasm, makeWorker, sharedOK }) {
  const mt = !!(sharedOK && threads > 1 && makeWorker);
  const nThreads = mt ? threads : 1;
  const bytes = BASE + totalBytes + nThreads * STACK + 65536;
  const pages = Math.ceil(bytes / 65536);
  if (pages > 65536) throw new Error(`This dataset needs ${(bytes / 2 ** 30).toFixed(1)} GB of WebAssembly memory (limit 4 GB). Use the max-points flag to subsample.`);
  let memory;
  try {
    memory = new WebAssembly.Memory({ initial: pages, maximum: 65536, shared: mt });
  } catch (e) {
    throw new Error(`Could not reserve ${(bytes / 2 ** 20).toFixed(0)} MB for the dataset: ${e.message}`);
  }
  const module = await WebAssembly.compile(await loadWasm(mt ? 'kernel_mt.wasm' : 'kernel_st.wasm'));

  let next = BASE;
  const alloc = (n, align = 16) => { next = Math.ceil(next / align) * align; const p = next; next += n; return p; };

  const engine = { memory, mode: mt ? 'threads' : 'single', threads: nThreads, alloc, workers: [], taskMs: 0 };

  if (mt) {
    const ready = [];
    let seq = 0;
    for (let i = 0; i < nThreads; i++) {
      const stackBase = alloc(STACK);
      const w = makeWorker();
      const pending = new Map();
      ready.push(new Promise((res, rej) => {
        w.onmessage = (ev) => {
          const d = ev.data;
          if (d.type === 'ready') return res();
          const p = pending.get(d.id);
          if (!p) return d.type === 'error' && rej(new Error(d.message));
          pending.delete(d.id);
          d.type === 'done' ? p.res(d.ms) : p.rej(new Error(d.message));
        };
        w.onerror = (e) => rej(new Error(e.message || 'worker failed to start'));
      }));
      w.postMessage({ type: 'init', module, memory, stackTop: stackBase + STACK });
      engine.workers.push({ w, pending });
    }
    await Promise.all(ready);
    engine.run = (sliceList) => Promise.all(sliceList.map((tasks, i) => new Promise((res, rej) => {
      const { w, pending } = engine.workers[i % nThreads];
      const id = ++seq;
      pending.set(id, { res, rej });
      w.postMessage({ type: 'task', id, tasks });
    })));
    engine.dispose = () => engine.workers.forEach(({ w }) => w.terminate());
  } else {
    const inst = await WebAssembly.instantiate(module, { env: { memory } });
    const ex = inst.exports;
    if (ex.__heap_base.value >= BASE) throw new Error('kernel data overlaps engine memory');
    engine.run = async (slices) => { for (const tasks of slices) for (const t of tasks) runTask(ex, memory, t); };
    engine.dispose = () => {};
  }
  return engine;
}

// Split [0, count) into `parts` contiguous slices.
function slices(count, parts) {
  const out = [];
  const k = Math.min(parts, count);
  for (let i = 0; i < k; i++) out.push([Math.floor(i * count / k), Math.floor((i + 1) * count / k)]);
  return out;
}

function robust(values, n) {
  // median and a robust spread from a deterministic sample. The spread is the
  // larger of 1.4826 x MAD and (p95 - p5) / 3.29, so multi-peaked data (where
  // MAD collapses) does not flag a third of the points as outliers.
  // Returned as a MAD-equivalent (spread / 1.4826) because the kernel multiplies by 1.4826.
  const m = Math.min(n, 200_000), step = n / m;
  const s = new Float64Array(m);
  for (let i = 0; i < m; i++) s[i] = values[Math.floor(i * step)];
  s.sort();
  const med = s[m >> 1];
  const p5 = s[Math.floor(0.05 * (m - 1))], p95 = s[Math.floor(0.95 * (m - 1))];
  const d = new Float64Array(m);
  for (let i = 0; i < m; i++) d[i] = Math.abs(s[i] - med);
  d.sort();
  const spread = Math.max(1.4826 * d[m >> 1], (p95 - p5) / 3.29);
  return [med, spread / 1.4826];
}

/**
 * Partition a point set into zones.
 *  mode 'kdtree' : balanced k-d tree, zones of equal size (floor or ceil of N/L)
 *  mode 'grid'   : 8 x 8 x 8 spatial grid (unequal sizes; for comparison)
 * featureArrays: [{name, data Float32Array(N)}] used for statistics and outliers.
 */
export async function partitionDataset({ positions, featureArrays, zoneSize = 4096, mode = 'kdtree', threads = 4, env, onProgress = () => {} }) {
  const N = positions.length / 3, A = featureArrays.length;
  const t = { start: performance.now() };

  // global box
  const bmin = [Infinity, Infinity, Infinity], bmax = [-Infinity, -Infinity, -Infinity];
  for (let i = 0; i < N; i++) for (let a = 0; a < 3; a++) {
    const v = positions[3 * i + a];
    if (v < bmin[a]) bmin[a] = v;
    if (v > bmax[a]) bmax[a] = v;
  }

  let depth = 0, L, gridCell = null, gridDims = null, maxZone;
  if (mode === 'grid') {
    gridDims = [0, 1, 2].map(a => (bmax[a] > bmin[a] ? 8 : 1));
    L = gridDims[0] * gridDims[1] * gridDims[2];
    gridCell = new Uint32Array(N);
    const counts = new Uint32Array(L);
    for (let i = 0; i < N; i++) {
      let id = 0, mul = 1;
      for (let a = 0; a < 3; a++) {
        const span = bmax[a] - bmin[a];
        const q = span > 0 ? Math.min(gridDims[a] - 1, Math.max(0, Math.floor((positions[3 * i + a] - bmin[a]) / span * gridDims[a]))) : 0;
        id += q * mul; mul *= gridDims[a];
      }
      gridCell[i] = id; counts[id]++;
    }
    maxZone = Math.max(...counts);
  } else {
    depth = Math.max(0, Math.ceil(Math.log2(N / zoneSize)));
    L = 2 ** depth;
    maxZone = Math.ceil(N / L);
  }
  const R = 11 + 12 * A;
  const total = 12 * N + 4 * A * N + 4 * N + N + 8 * L + L + 4 * (L + 1) + 4 * L * R + 16 * A + threads * 16 * (maxZone + 4) + 64 * 16;

  const engine = await createEngine({ totalBytes: total, threads, ...env });
  const mem = engine.memory;
  const P = {
    pos: engine.alloc(12 * N), attrs: engine.alloc(4 * A * N + 4), perm: engine.alloc(4 * N), flags: engine.alloc(N + 4),
    bounds: engine.alloc(8 * L), axes: engine.alloc(L + 4), offsets: engine.alloc(4 * (L + 1)),
    out: engine.alloc(4 * L * R), med: engine.alloc(4 * A + 4), mad: engine.alloc(4 * A + 4),
    gmin: engine.alloc(4 * A + 4), gmax: engine.alloc(4 * A + 4),
  };
  const scratch = [];
  for (let i = 0; i < engine.threads; i++) scratch.push(engine.alloc(16 * (maxZone + 4)));

  const buf = () => mem.buffer;
  new Float32Array(buf(), P.pos, 3 * N).set(positions);
  const attrsView = new Float32Array(buf(), P.attrs, A * N);
  const med = new Float32Array(buf(), P.med, A), mad = new Float32Array(buf(), P.mad, A);
  const gmin = new Float32Array(buf(), P.gmin, A), gmax = new Float32Array(buf(), P.gmax, A);
  featureArrays.forEach((f, a) => {
    attrsView.set(f.data, a * N);
    let lo = Infinity, hi = -Infinity;
    for (let i = 0; i < N; i++) { const v = f.data[i]; if (v < lo) lo = v; if (v > hi) hi = v; }
    gmin[a] = lo; gmax[a] = hi;
    const [m, d] = robust(f.data, N);
    med[a] = m; mad[a] = d;
  });
  const perm = new Uint32Array(buf(), P.perm, N);
  const offsets = new Uint32Array(buf(), P.offsets, L + 1);
  t.copy = performance.now();

  if (mode === 'grid') {
    // counting sort by cell, index order inside a cell
    const counts = new Uint32Array(L + 1);
    for (let i = 0; i < N; i++) counts[gridCell[i] + 1]++;
    for (let z = 0; z < L; z++) counts[z + 1] += counts[z];
    offsets.set(counts);
    const fill = counts.slice(0, L);
    for (let i = 0; i < N; i++) perm[fill[gridCell[i]]++] = i;
  } else {
    for (let i = 0; i < N; i++) perm[i] = i;
    const bounds = new Uint32Array(buf(), P.bounds, 2 * L);
    bounds[0] = 0; bounds[1] = N;
    for (let level = 0; level < depth; level++) {
      const nodes = 2 ** level;
      onProgress(`Equal-count split, level ${level + 1} of ${depth}`);
      await engine.run(slices(nodes, engine.threads).map(([s, e]) => [{ fn: 'kd_nodes', pos: P.pos, perm: P.perm, bounds: P.bounds, axes: P.axes, s, e }]));
      // children of node i are 2i and 2i+1 (work backwards to reuse the array)
      for (let i = nodes - 1; i >= 0; i--) {
        const lo = bounds[2 * i], hi = bounds[2 * i + 1], mid = lo + Math.floor((hi - lo) / 2);
        bounds[4 * i] = lo; bounds[4 * i + 1] = mid; bounds[4 * i + 2] = mid; bounds[4 * i + 3] = hi;
      }
    }
    for (let z = 0; z < L; z++) offsets[z] = bounds[2 * z];
    offsets[L] = N;
  }
  t.split = performance.now();

  onProgress('Ordering points inside zones (coarse to fine)');
  await engine.run(slices(L, engine.threads).map(([s, e], i) => [{ fn: 'order_zones', pos: P.pos, perm: P.perm, offsets: P.offsets, zones: L, s, e, scratch: scratch[i % engine.threads] }]));
  t.order = performance.now();

  onProgress('Zone statistics and outliers');
  await engine.run(slices(L, engine.threads).map(([s, e]) => [{ fn: 'zone_stats', pos: P.pos, attrs: P.attrs, N, A, perm: P.perm, offsets: P.offsets, s, e, med: P.med, mad: P.mad, gmin: P.gmin, gmax: P.gmax, zthresh: ZTHRESH, out: P.out, flags: P.flags }]));
  t.stats = performance.now();

  const zoneOf = new Uint32Array(N);
  for (let z = 0; z < L; z++) for (let k = offsets[z]; k < offsets[z + 1]; k++) zoneOf[perm[k]] = z;
  let minSize = Infinity, maxSize = 0;
  for (let z = 0; z < L; z++) { const s = offsets[z + 1] - offsets[z]; if (s < minSize) minSize = s; if (s > maxSize) maxSize = s; }
  t.end = performance.now();

  return {
    mode, N, A, L, R, depth, gridDims,
    featureNames: featureArrays.map(f => f.name),
    engine, positions: new Float32Array(buf(), P.pos, 3 * N), attrs: attrsView,
    perm, offsets: Uint32Array.from(offsets), stats: new Float32Array(buf(), P.out, L * R),
    pointFlags: new Uint8Array(buf(), P.flags, N), zoneOf,
    med: Float32Array.from(med), mad: Float32Array.from(mad), gmin: Float32Array.from(gmin), gmax: Float32Array.from(gmax),
    bmin, bmax, diag: Math.hypot(bmax[0] - bmin[0], bmax[1] - bmin[1], bmax[2] - bmin[2]) || 1,
    minSize, maxSize,
    timings: {
      total: t.end - t.start, copy: t.copy - t.start, split: t.split - t.copy,
      order: t.order - t.split, stats: t.stats - t.order, mode: engine.mode, threads: engine.threads,
    },
  };
}

// zone record helpers
export function zoneRecord(Z, z) {
  const o = Z.stats.subarray(z * Z.R, (z + 1) * Z.R);
  return {
    count: o[0], min: [o[1], o[2], o[3]], max: [o[4], o[5], o[6]], center: [o[7], o[8], o[9]], outlierShare: o[10],
    attr: (a) => ({ min: o[11 + 12 * a], max: o[12 + 12 * a], mean: o[13 + 12 * a], std: o[14 + 12 * a], hist: o.subarray(15 + 12 * a, 23 + 12 * a) }),
  };
}

// Names never used as features: identifiers, labels / answer keys, helper arrays.
export function isFeatureName(name) {
  const n = name.toLowerCase();
  if (['label', 'labels', 'blocked', 'component', 'region', 'region_id', 'class', 'classification', 'truth', 'ground_truth'].includes(n)) return false;
  if (/(^|_)(id|ids)$|originalpointid|pointid|cellid|vtkoriginal|globalid|pedigree/.test(n)) return false;
  if (/^(normals|tubenormals|texture|tcoords)/.test(n)) return false;
  return true;
}
