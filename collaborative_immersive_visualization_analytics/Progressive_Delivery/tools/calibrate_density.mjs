// Builds the distance -> point-density table the way ViVo does (Han et al.,
// MobiCom 2020, "Distance Visibility"): offline, per dataset, render the data
// from many distances at 5 density levels (100/80/60/40/20 % of the points,
// sampled at random) and keep, for every distance, the LOWEST level whose
// picture still has SSIM >= THRESH against the full-density picture from the
// same place (ViVo: 0.98, "visually lossless"; default here 0.95). Distances are in units of the dataset
// diagonal D, so the table also holds in VR at any size. Writes <file>.density.json
// next to the data (upTo null = no upper limit), which the app loads with that sample.
//   node tools/calibrate_density.mjs samples/waldeck.vtp out.json 0.95
import fs from 'fs';
import { parseVTP } from '../app/src/vtp/parse.js';
import { splat, luma, ssim, colorMap } from '../app/src/render/quality.js';

const STOPS = [[0, 0.23, 0.30, 0.75], [0.25, 0.30, 0.70, 0.95], [0.5, 0.85, 0.85, 0.85], [0.75, 0.96, 0.60, 0.30], [1, 0.70, 0.02, 0.15]];
const LEVELS = [1, 0.8, 0.6, 0.4, 0.2], W = 640, H = 480, FOV = 30;
const THRESH = Number(process.argv[4] || 0.95);   // lowest SSIM allowed (ViVo uses 0.98; we use 0.95)
const DISTS = [0.5, 0.625, 0.75, 0.875, 1, 1.125, 1.25, 1.375, 1.5, 1.625, 1.75, 2, 2.5, 3];
const AZ = [0, 90, 180, 270], EL = 20;

const file = process.argv[2];
const b = fs.readFileSync(file);
const D = await parseVTP(b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength));
const N = D.n, P = D.positions;
const arr = D.arrays.find(a => !/originalpointid|label/i.test(a.name)) || D.arrays[0];
const lo3 = [Infinity, Infinity, Infinity], hi3 = [-Infinity, -Infinity, -Infinity];
for (let i = 0; i < N; i++) for (let a = 0; a < 3; a++) { const v = P[3 * i + a]; if (v < lo3[a]) lo3[a] = v; if (v > hi3[a]) hi3[a] = v; }
const C = [0, 1, 2].map(a => (lo3[a] + hi3[a]) / 2), diag = Math.hypot(...[0, 1, 2].map(a => hi3[a] - lo3[a]));
// colour range as the app: 1st..99th percentile of a sample
const smp = []; for (let i = 0; i < N; i += Math.max(1, Math.floor(N / 100000))) smp.push(arr.data[i]); smp.sort((x, y) => x - y);
const cmap = colorMap(STOPS, smp[Math.floor(0.01 * (smp.length - 1))], smp[Math.floor(0.99 * (smp.length - 1))]);
// a fixed random number per point: level l keeps the points with u < l (nested samples, like ViVo's random sampling)
let seed = 12345; const u = new Float32Array(N); for (let i = 0; i < N; i++) { seed = (seed * 1664525 + 1013904223) >>> 0; u[i] = seed / 4294967296; }
const idxFor = (l) => { const out = []; for (let i = 0; i < N; i++) if (u[i] < l) out.push(i); return Uint32Array.from(out); };
const subsets = LEVELS.map(l => (l === 1 ? null : idxFor(l)));

console.log(`${file}: ${N} points, diagonal ${diag.toFixed(3)}, colour ${arr.name}, ${W}x${H}, fov ${FOV}`);
const rows = [];
for (const d of DISTS) {
  const worst = LEVELS.map(() => 1);
  for (const az of AZ) {
    const a = az * Math.PI / 180, e = EL * Math.PI / 180;
    const pos = [C[0] + d * diag * Math.cos(e) * Math.sin(a), C[1] - d * diag * Math.cos(e) * Math.cos(a), C[2] + d * diag * Math.sin(e)];
    const cam = { position: pos, focal: C, up: [0, 0, 1], fov: FOV, aspect: W / H };
    const full = luma(splat(cam, W, H, N, P, null, arr.data, cmap), W, H);
    LEVELS.forEach((l, k) => {
      if (l === 1) return;
      const img = luma(splat(cam, W, H, subsets[k].length, P, subsets[k], arr.data, cmap), W, H);
      worst[k] = Math.min(worst[k], ssim(img, full, W, H));
    });
  }
  let pick = 1; LEVELS.forEach((l, k) => { if (worst[k] >= THRESH && l < pick) pick = l; });
  rows.push({ d, pick, worst });
  console.log(`d = ${d.toFixed(3)} D: lowest SSIM per level ${LEVELS.map((l, k) => `${Math.round(100 * l)}%=${worst[k].toFixed(4)}`).join('  ')}  -> ${Math.round(100 * pick)} % (threshold ${THRESH})`);
}
// the table the app reads: band i runs from DISTS[i] to DISTS[i+1] at the level picked at its start
// (its nearest, hardest point); below the first distance everything is kept; a band never gets a
// lower level than any band further away (keeps the table monotone and on the safe side)
const lv = rows.map(r => r.pick);
for (let i = lv.length - 2; i >= 0; i--) lv[i] = Math.max(lv[i], lv[i + 1]);
const table = [];
const push = (upTo, level) => { if (table.length && table[table.length - 1].level === level) table[table.length - 1].upTo = upTo; else table.push({ upTo, level }); };
push(rows[0].d, 1);
rows.forEach((r, i) => push(i + 1 < rows.length ? rows[i + 1].d : null, lv[i]));
const result = { file, N, diag, W, H, fov: FOV, threshold: THRESH, table, rows };
fs.writeFileSync(process.argv[3] || 'density_calibration.json', JSON.stringify(result, null, 1));
// next to the data: the app loads <file>.density.json when that sample is opened
const side = file.replace(/\.vtp$/i, '') + '.density.json';
try { fs.writeFileSync(side, JSON.stringify({ threshold: THRESH, table }, null, 1)); console.log('table ->', side, JSON.stringify(table)); } catch (e) { console.log('could not write', side, e.message); }
