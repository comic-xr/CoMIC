// Image quality of what is loaded, compared with the picture of ALL points
// (as in ViVo, which scores a frame against the frame drawn from the full
// point cloud). Both pictures are drawn here on the CPU for the current
// camera: every point is projected and kept if it is the nearest one in its
// pixel (a 1-pixel splat with a depth test), coloured with the same colour
// map as the view. Then
//   SSIM  structural similarity of the brightness, 8 x 8 windows, step 4 (1 = identical)
//   PSNR  peak signal-to-noise ratio of the colours, in dB (higher = closer; ∞ = identical)
// Being independent of the GPU, it gives the same answer on WebGPU, WebGL and in VR.
import { cameraFrame } from '../ai/features.js';

const BG = [0.07, 0.07, 0.08];

export function colorMap(stops, lo, hi) {
  const span = hi > lo ? hi - lo : 1;
  return (v) => {
    let t = (v - lo) / span; t = t < 0 ? 0 : t > 1 ? 1 : t;
    for (let k = 1; k < stops.length; k++) {
      if (t <= stops[k][0]) {
        const a = stops[k - 1], b = stops[k], u = (t - a[0]) / (b[0] - a[0] || 1);
        return [a[1] + u * (b[1] - a[1]), a[2] + u * (b[2] - a[2]), a[3] + u * (b[3] - a[3])];
      }
    }
    const l = stops[stops.length - 1]; return [l[1], l[2], l[3]];
  };
}

// draw count points; pos(i) -> [x, y, z] via the arrays given; returns RGB float image
// rgb (optional): [r, g, b] 0-255 arrays: the points' real colours instead of the colour map
export function splat(cam, W, H, n, P, idx, vals, cmap, rgb = null) {
  const fr = cameraFrame(cam), c = cam.position;
  const depth = new Float32Array(W * H).fill(Infinity), val = new Float32Array(W * H).fill(NaN);
  const who = rgb ? new Int32Array(W * H).fill(-1) : null;
  const fx = fr.right, fy = fr.up, fz = fr.fwd;
  for (let r = 0; r < n; r++) {
    const i = idx ? idx[r] : r;
    const dx = P[3 * i] - c[0], dy = P[3 * i + 1] - c[1], dz = P[3 * i + 2] - c[2];
    const zc = dx * fz[0] + dy * fz[1] + dz * fz[2];
    if (zc <= 1e-9) continue;
    const u = (dx * fx[0] + dy * fx[1] + dz * fx[2]) / (zc * fr.th), v = (dx * fy[0] + dy * fy[1] + dz * fy[2]) / (zc * fr.tv);
    if (u < -1 || u >= 1 || v < -1 || v >= 1) continue;
    const px = ((u + 1) * 0.5 * W) | 0, py = ((1 - v) * 0.5 * H) | 0, k = py * W + px;
    if (zc < depth[k]) { depth[k] = zc; if (who) who[k] = i; else val[k] = vals[i]; }
  }
  const img = new Float32Array(W * H * 3);
  if (who) {
    for (let k = 0; k < W * H; k++) {
      const i = who[k];
      if (i < 0) { img[3 * k] = BG[0]; img[3 * k + 1] = BG[1]; img[3 * k + 2] = BG[2]; continue; }
      img[3 * k] = rgb[0][i] / 255; img[3 * k + 1] = rgb[1][i] / 255; img[3 * k + 2] = rgb[2][i] / 255;
    }
    return img;
  }
  for (let k = 0; k < W * H; k++) {
    const col = Number.isNaN(val[k]) ? BG : cmap(val[k]);
    img[3 * k] = col[0]; img[3 * k + 1] = col[1]; img[3 * k + 2] = col[2];
  }
  return img;
}

export function luma(img, W, H) {
  const y = new Float32Array(W * H);
  for (let k = 0; k < W * H; k++) y[k] = 0.299 * img[3 * k] + 0.587 * img[3 * k + 1] + 0.114 * img[3 * k + 2];
  return y;
}

export function ssim(a, b, W, H, win = 8, step = 4) {
  const C1 = 0.01 ** 2, C2 = 0.03 ** 2, m = win * win;
  let sum = 0, cnt = 0;
  for (let y0 = 0; y0 + win <= H; y0 += step) {
    for (let x0 = 0; x0 + win <= W; x0 += step) {
      let sa = 0, sb = 0, saa = 0, sbb = 0, sab = 0;
      for (let y = y0; y < y0 + win; y++) {
        for (let x = x0; x < x0 + win; x++) {
          const p = a[y * W + x], q = b[y * W + x];
          sa += p; sb += q; saa += p * p; sbb += q * q; sab += p * q;
        }
      }
      const ma = sa / m, mb = sb / m, va = saa / m - ma * ma, vb = sbb / m - mb * mb, cov = sab / m - ma * mb;
      sum += ((2 * ma * mb + C1) * (2 * cov + C2)) / ((ma * ma + mb * mb + C1) * (va + vb + C2));
      cnt++;
    }
  }
  return cnt ? sum / cnt : 1;
}

export function psnr(a, b) {
  let se = 0;
  for (let k = 0; k < a.length; k++) { const d = a[k] - b[k]; se += d * d; }
  const mse = se / a.length;
  return mse === 0 ? Infinity : 10 * Math.log10(1 / mse);
}

/**
 * Z: zones (positions, N); view: received/arrival/positions/colorStops/colorRange/camera
 * values: colour attribute of every dataset point
 * Returns {ssim, psnr, ms, W, H}. The picture of all points is cached per camera and colouring.
 */
export function createQuality({ Z, view }) {
  let cacheKey = '', fullImg = null;
  // refPositions / refValues: the picture of ALL points (zone streaming: a copy of
  // the whole dataset fetched once for this measure); loadedCount: draw only the
  // first points that arrived (benchmarks rebuild the picture at earlier moments)
  // rgb / refRgb: [r, g, b] 0-255 arrays when the view shows the real colours
  return function measure(values, { width = 640, camera = view.camera(), refPositions = Z.positions, refValues = values, loadedCount = view.received, rgb = null, refRgb = rgb } = {}) {
    const t0 = performance.now();
    const W = width, H = Math.max(16, Math.round(width / Math.max(0.25, Math.min(4, camera.aspect || 1))));
    const [lo, hi] = view.colorRange(), cmap = colorMap(view.colorStops, lo, hi);
    const key = [...camera.position, ...camera.focal, ...camera.up, camera.fov, camera.aspect, W, lo, hi, values.length, refPositions === Z.positions ? 0 : 1, rgb ? 1 : 0].map(v => Number(v).toPrecision(7)).join(',');
    if (key !== cacheKey) { fullImg = splat(camera, W, H, Z.N, refPositions, null, refValues, cmap, refRgb); cacheKey = key; }
    const loadedImg = splat(camera, W, H, Math.min(loadedCount, view.received), Z.positions, view.arrival, values, cmap, rgb);
    const s = ssim(luma(loadedImg, W, H), luma(fullImg, W, H), W, H), p = psnr(loadedImg, fullImg);
    return { ssim: s, psnr: p, ms: performance.now() - t0, W, H };
  };
}
