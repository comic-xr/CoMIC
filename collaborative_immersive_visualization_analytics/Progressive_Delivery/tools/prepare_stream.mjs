// Prepares a .vtp file for zone streaming: reads it, divides it into equal
// zones with the SAME WebAssembly kernel the app uses, and writes a folder
// <name>.vpcs next to it (see server/stream_core.cjs for the layout). After
// this, the app (with "Stream zones" on) downloads only the zones it needs,
// instead of the whole file.
//
//   node tools/prepare_stream.mjs samples/snail_fossil_2_5M.vtp            (one file)
//   node tools/prepare_stream.mjs samples                                  (every .vtp in the folder)
//   node tools/prepare_stream.mjs samples/waldeck.vtp --zoneSize 4096
//   --partMB 384   points files larger than this are split into points.0.bin, points.1.bin, ...
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseVTP } from '../app/src/vtp/parse.js';
import { partitionDataset, isFeatureName } from '../app/src/compute/engine.js';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const WASM = path.resolve(HERE, '../app/public/wasm');
const S = 128;          // sample points per zone (the start of its coarse-to-fine order), for the visibility test
const HB = 16;          // bins of each zone's value histograms (goal estimates)
const NQ = 1001;        // quantiles kept per array (0 %, 0.1 %, ... 100 %)

const args = process.argv.slice(2);
const opt = (k, d) => { const i = args.indexOf(`--${k}`); return i >= 0 ? args[i + 1] : d; };
const zoneSize = Number(opt('zoneSize', 4096));
const partBytes = Number(opt('partMB', 384)) * 1024 * 1024;
const targets = args.filter((a, i) => !a.startsWith('--') && !(i > 0 && args[i - 1].startsWith('--')));
if (!targets.length) { console.log('usage: node tools/prepare_stream.mjs <file.vtp | folder> [--zoneSize 4096]'); process.exit(1); }

const files = [];
for (const t of targets) {
  if (fs.statSync(t).isDirectory()) for (const f of fs.readdirSync(t)) { if (f.toLowerCase().endsWith('.vtp')) files.push(path.join(t, f)); }
  else files.push(t);
}

for (const file of files) await prepare(file);

async function prepare(file) {
  const t0 = performance.now();
  const b = fs.readFileSync(file);
  const D = await parseVTP(b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength));
  const tRead = performance.now();
  const N = D.n, K = D.arrays.length;
  const featureArrays = D.arrays.filter(a => isFeatureName(a.name));
  const Z = await partitionDataset({
    positions: D.positions, featureArrays, zoneSize, mode: 'kdtree', threads: 1,
    env: { sharedOK: false, loadWasm: async (n) => { const x = fs.readFileSync(path.join(WASM, n)); return x.buffer.slice(x.byteOffset, x.byteOffset + x.byteLength); } },
  });
  const tPart = performance.now();
  const { L, R, perm, offsets } = Z;
  const dir = file.replace(/\.vtp$/i, '') + '.vpcs';
  fs.mkdirSync(dir, { recursive: true });

  // ---- points.bin: every point, zone after zone, coarse to fine
  // (split into parts of at most --partMB, so each file stays easy to copy)
  const bpp = 4 * (3 + K);
  for (const f of fs.readdirSync(dir)) if (/^points(\.\d+)?\.bin$/.test(f)) fs.unlinkSync(path.join(dir, f));
  const perPart = Math.max(1, Math.floor(partBytes / bpp)), nParts = Math.ceil(N / perPart);
  const parts = [];
  for (let q = 0; q < nParts; q++) parts.push({ file: nParts === 1 ? 'points.bin' : `points.${q}.bin`, first: q * perPart, count: Math.min(perPart, N - q * perPart) });
  const BLK = 65536, buf = new Float32Array(BLK * (3 + K));
  const P = D.positions, cols = D.arrays.map(a => a.data);
  for (const part of parts) {
    const fd = fs.openSync(path.join(dir, part.file + '.tmp'), 'w');
    for (let k0 = part.first; k0 < part.first + part.count; k0 += BLK) {
      const n = Math.min(BLK, part.first + part.count - k0);
      for (let j = 0; j < n; j++) {
        const i = perm[k0 + j], o = j * (3 + K);
        buf[o] = P[3 * i]; buf[o + 1] = P[3 * i + 1]; buf[o + 2] = P[3 * i + 2];
        for (let a = 0; a < K; a++) buf[o + 3 + a] = cols[a][i];
      }
      fs.writeSync(fd, new Uint8Array(buf.buffer, 0, n * bpp));
    }
    fs.closeSync(fd);
    fs.renameSync(path.join(dir, part.file + '.tmp'), path.join(dir, part.file));
  }

  // ---- per array: range, quantiles (from the same even sample the app uses), colour range
  const arrays = D.arrays.map((a) => {
    const d = a.data; let lo = Infinity, hi = -Infinity;
    for (let i = 0; i < N; i++) { const v = d[i]; if (v < lo) lo = v; if (v > hi) hi = v; }
    // colour range as the app computes it: 1st..99th percentile of an even sample of 100,000
    const s1 = []; const st1 = Math.max(1, Math.floor(N / 100000));
    for (let i = 0; i < N; i += st1) s1.push(d[i]);
    s1.sort((x, y) => x - y);
    const c0 = s1[Math.floor(0.01 * (s1.length - 1))], c1raw = s1[Math.floor(0.99 * (s1.length - 1))];
    let rgbMax = 0; for (let i = 0; i < N; i += 97) if (d[i] > rgbMax) rgbMax = d[i];
    return { name: a.name, source: a.source, feature: isFeatureName(a.name), min: lo, max: hi, colorLo: c0, colorHi: c1raw > c0 ? c1raw : s1[s1.length - 1], max97: rgbMax };
  });
  // quantiles from an even sample of 200,000 (as the app's goal threshold)
  const quant = new Float32Array(K * NQ);
  D.arrays.forEach((a, k) => {
    const d = a.data, smp = []; const st = Math.max(1, Math.floor(N / 200000));
    for (let i = 0; i < N; i += st) smp.push(d[i]);
    smp.sort((x, y) => x - y);
    for (let q = 0; q < NQ; q++) quant[k * NQ + q] = smp[Math.min(smp.length - 1, Math.floor((q / (NQ - 1)) * smp.length))];
  });

  // ---- per zone: samples (first S points), value range and histogram of every array
  const samples = new Float32Array(L * S * 3);
  const zmin = new Float32Array(L * K).fill(Infinity), zmax = new Float32Array(L * K).fill(-Infinity);
  const zhist = new Float32Array(L * K * HB);
  for (let z = 0; z < L; z++) {
    const s0 = offsets[z], s1 = offsets[z + 1], n = s1 - s0;
    for (let j = 0; j < Math.min(S, n); j++) { const i = perm[s0 + j]; samples.set(P.subarray(3 * i, 3 * i + 3), (z * S + j) * 3); }
    for (let a = 0; a < K; a++) {
      const d = cols[a], lo = arrays[a].min, span = arrays[a].max - lo, ho = (z * K + a) * HB;
      let mn = Infinity, mx = -Infinity;
      for (let k = s0; k < s1; k++) {
        const v = d[perm[k]];
        if (v < mn) mn = v; if (v > mx) mx = v;
        zhist[ho + (span > 0 ? Math.min(HB - 1, Math.max(0, Math.floor((v - lo) / span * HB))) : 0)]++;
      }
      zmin[z * K + a] = mn; zmax[z * K + a] = mx;
      for (let h = 0; h < HB; h++) zhist[ho + h] /= Math.max(1, n);
    }
  }

  // ---- index.bin: sections back to back, 4-byte aligned
  const sec = { offsets: Uint32Array.from(offsets), stats: Float32Array.from(Z.stats), samples, zmin, zmax, zhist, quantiles: quant };
  const sections = {}; let pos = 0;
  for (const [k, v] of Object.entries(sec)) { sections[k] = { byteOffset: pos, length: v.length, type: v.constructor.name }; pos += v.byteLength; }
  const index = Buffer.alloc(pos);
  for (const [k, v] of Object.entries(sec)) Buffer.from(v.buffer, v.byteOffset, v.byteLength).copy(index, sections[k].byteOffset);
  fs.writeFileSync(path.join(dir, 'index.bin'), index);

  const meta = {
    format: 'vpcs', version: 1, source: path.basename(file), prepared: new Date().toISOString(),
    N, L, A: Z.A, R, K, zoneSize, depth: Z.depth, featureNames: Z.featureNames,
    arrays, layout: ['x', 'y', 'z', ...D.arrays.map(a => a.name)], bytesPerPoint: bpp,
    bmin: Z.bmin, bmax: Z.bmax, diag: Z.diag, minSize: Z.minSize, maxSize: Z.maxSize,
    med: Array.from(Z.med), mad: Array.from(Z.mad), gmin: Array.from(Z.gmin), gmax: Array.from(Z.gmax),
    samples: S, histBins: HB, quantiles: NQ, sections, parts, info: D.info,
  };
  fs.writeFileSync(path.join(dir, 'meta.json'), JSON.stringify(meta));
  Z.engine.dispose();
  const mbOut = (parts.reduce((t, p) => t + fs.statSync(path.join(dir, p.file)).size, 0) + index.length) / 1e6;
  console.log(`${path.basename(file)}: ${N.toLocaleString()} points, ${L} zones, ${K} arrays -> ${path.basename(dir)} (${mbOut.toFixed(1)} MB; points ${(N * bpp / 1e6).toFixed(1)} MB in ${parts.length} file${parts.length > 1 ? 's' : ''}, index ${(index.length / 1e6).toFixed(1)} MB) ` +
    `read ${((tRead - t0) / 1000).toFixed(1)} s, zones ${((tPart - tRead) / 1000).toFixed(1)} s, total ${((performance.now() - t0) / 1000).toFixed(1)} s`);
}
