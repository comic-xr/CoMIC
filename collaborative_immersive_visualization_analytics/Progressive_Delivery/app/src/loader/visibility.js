// Which zones the user actually SEES: inside the (widened) view AND not hidden
// behind nearer data. Shared by the loader (main thread) and
// visibility.worker.js (background thread), so both give the same answer.
//
// A coarse depth grid is built from up to S evenly spread sample points per
// zone (the start of each zone's coarse-to-fine order); a zone counts as seen
// when one of its samples is at the front of its cell (within tol).
//
// occlusion 'sparse' (default): only zones whose points will cover the screen
// densely enough are allowed to hide what is behind them. A sparse cloud (a
// vortex, a hurricane) is see-through: the points behind it show between its
// points, so it must not hide them. Density = points the zone will draw (its
// size x its density level) per pixel of its footprint in a reference image
// REF_W pixels wide (the size the image-quality measure uses).
// occlusion 'all': every zone hides what is behind it (the earlier behaviour).
import { cameraFrame } from '../ai/features.js';

export const GRID = 128;
export const REF_W = 640;
export const OPAQUE = 1.0;   // points per reference pixel needed to hide what is behind

// samples: Float32Array(L * S * 3), sampleCount: Uint16Array(L) (<= S)
export function buildSamples(Z, S) {
  const L = Z.L, samples = new Float32Array(L * S * 3), sampleCount = new Uint16Array(L);
  for (let z = 0; z < L; z++) {
    const off = Z.offsets[z], k = Math.min(S, Z.offsets[z + 1] - off);
    sampleCount[z] = k;
    for (let j = 0; j < k; j++) {
      const i = Z.perm[off + j], o = (z * S + j) * 3;
      samples[o] = Z.positions[3 * i]; samples[o + 1] = Z.positions[3 * i + 1]; samples[o + 2] = Z.positions[3 * i + 2];
    }
  }
  return { samples, sampleCount };
}

/**
 * p: {L, S, samples, sampleCount, radius Float32Array(L), size Uint32Array(L),
 *     levels Float32Array(L) | null, camera {position, focal, up, fov, aspect},
 *     margin, useS (samples to use, <= S), tol, occlusion 'sparse' | 'all'}
 * returns {seen Uint8Array(L), opaque (zones allowed to hide others)}
 */
export function computeSeen(p) {
  const { L, S, samples, sampleCount, radius, size, levels, camera, tol } = p;
  const m = p.margin || 1.25, useS = Math.min(S, p.useS || S);
  const sparse = (p.occlusion || 'sparse') === 'sparse';
  const fr = cameraFrame({ ...camera, fov: Math.min(170, camera.fov * m) });
  const aspect = camera.aspect || 1;
  const W = Math.max(8, Math.round(GRID * Math.min(4, aspect))), H = GRID;
  // reference image: REF_W wide; one unit of the widened frame = k x the real one
  const tv0 = Math.tan((camera.fov * Math.PI) / 360), k = fr.tv / tv0;
  const refHalfW = REF_W / 2, refHalfH = REF_W / aspect / 2;
  const depth = new Float32Array(W * H).fill(Infinity);
  const proj = new Float32Array(L * useS * 3);
  const opaqueZone = new Uint8Array(L);
  const cam = camera.position;
  let opaque = 0;
  for (let z = 0; z < L; z++) {
    const kz = Math.min(useS, sampleCount[z]), r = radius[z];
    const spacing = (2 * r) / Math.sqrt(Math.max(1, kz));   // typical gap between this zone's samples
    let u0 = Infinity, u1 = -Infinity, v0 = Infinity, v1 = -Infinity, inside = 0;
    for (let j = 0; j < kz; j++) {
      const s = (z * S + j) * 3, o = (z * useS + j) * 3;
      const dx = samples[s] - cam[0], dy = samples[s + 1] - cam[1], dz = samples[s + 2] - cam[2];
      const zc = dx * fr.fwd[0] + dy * fr.fwd[1] + dz * fr.fwd[2];
      proj[o + 2] = -1;
      if (zc <= 1e-9) continue;
      const u = (dx * fr.right[0] + dy * fr.right[1] + dz * fr.right[2]) / (zc * fr.th);
      const v = (dx * fr.up[0] + dy * fr.up[1] + dz * fr.up[2]) / (zc * fr.tv);
      if (u < u0) u0 = u; if (u > u1) u1 = u; if (v < v0) v0 = v; if (v > v1) v1 = v;
      if (u < -1 || u > 1 || v < -1 || v > 1) continue;
      inside++;
      proj[o] = Math.min(W - 1, Math.floor((u + 1) / 2 * W)); proj[o + 1] = Math.min(H - 1, Math.floor((v + 1) / 2 * H)); proj[o + 2] = zc;
    }
    if (!inside) continue;
    // may this zone hide what is behind it?
    let canHide = true;
    if (sparse) {
      const pts = size[z] * (levels ? levels[z] : 1);
      const areaPx = Math.max(1, (u1 - u0) * k * refHalfW) * Math.max(1, (v1 - v0) * k * refHalfH);
      canHide = pts / areaPx >= OPAQUE;
    }
    if (!canHide) continue;
    opaqueZone[z] = 1; opaque++;
    for (let j = 0; j < kz; j++) {
      const o = (z * useS + j) * 3, zc = proj[o + 2];
      if (zc < 0) continue;
      const cx = proj[o], cy = proj[o + 1];
      // splat: each sample covers the gap to its neighbours, so hidden data cannot show through
      const rc = Math.max(1, Math.min(2, Math.ceil(spacing / (zc * 2 * fr.tv) * H / 2)));   // small, so near data does not bleed over visible edges
      for (let yy = Math.max(0, cy - rc); yy <= Math.min(H - 1, cy + rc); yy++) {
        for (let xx = Math.max(0, cx - rc); xx <= Math.min(W - 1, cx + rc); xx++) {
          const c = yy * W + xx; if (zc < depth[c]) depth[c] = zc;
        }
      }
    }
  }
  const seen = new Uint8Array(L);
  for (let z = 0; z < L; z++) {
    for (let j = 0, kz = Math.min(useS, sampleCount[z]); j < kz; j++) {
      const o = (z * useS + j) * 3;
      if (proj[o + 2] < 0) continue;
      if (proj[o + 2] <= depth[proj[o + 1] * W + proj[o]] + tol) { seen[z] = 1; break; }
    }
  }
  return { seen, opaque };
}
