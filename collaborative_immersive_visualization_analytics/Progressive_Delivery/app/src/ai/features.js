// Per-zone features fed to the AI ranker (and to the heuristic baselines).
// tools/vpca_common.py implements EXACTLY the same formulas for training;
// tools/test_parity.py checks the two agree. Change both together.
//
//  0 visible        zone sphere intersects the view frustum (0/1)
//  1 centrality     cos(angle from the view centre)^4, 0 if not visible
//  2 closeness      1 / (1 + distance / dataset diagonal)
//  3 apparent size  zone radius / (depth * tan(fov/2)), clipped to 1; 0 if not visible
//  4 loaded         share of the zone's points already sent
//  5 goal match     share of the zone's points that satisfy the goal (0 without goal)
//  6 has goal       1 when a goal is set
//  7 outliers       10 x share of outlier points, clipped to 1
//  8 selected       zone holds selected points (0/1)
//  9 flagged        zone carries a user flag (0/1)
// 10 variability    mean over attributes of min(1, zone std / (2 * robust scale))
// 11 extremeness    max over attributes of min(1, |zone mean - median| / (6 * robust scale))
// 12 waiting        min(1, steps since the zone last received data / 50)
export const FEATURE_NAMES = ['visible', 'centrality', 'closeness', 'apparent_size', 'loaded', 'goal_match',
  'has_goal', 'outliers', 'selected', 'flagged', 'variability', 'extremeness', 'waiting'];
export const F = FEATURE_NAMES.length;

const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const norm = (a) => { const l = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };

export function cameraFrame(cam) {
  const fwd = norm(sub(cam.focal, cam.position));
  let right = cross(fwd, cam.up);
  if (Math.hypot(...right) < 1e-9) right = cross(fwd, [0, 0, 1]);
  right = norm(right);
  const up = cross(right, fwd);
  const tv = Math.tan((cam.fov * Math.PI) / 360);
  return { fwd, right, up, tv, th: tv * cam.aspect };
}

/**
 * zones: { L, center(z)->[3], radius(z), outlierShare(z), std(z,a), mean(z,a) }
 * globalStats: { diag, scale[a], med[a], A }
 * state: { loaded[z] (share), goal[z] (share) or null, selected[z], flagged[z], waiting[z] }
 * returns Float32Array(L * F)
 */
export function zoneFeatures(zones, globalStats, cam, state) {
  const { L } = zones;
  const out = new Float32Array(L * F);
  const fr = cameraFrame(cam);
  const kv = Math.sqrt(1 + fr.tv * fr.tv), kh = Math.sqrt(1 + fr.th * fr.th);
  const A = globalStats.A;
  for (let z = 0; z < L; z++) {
    const c = zones.center(z), r = zones.radius(z);
    const d = sub(c, cam.position);
    const dist = Math.hypot(d[0], d[1], d[2]);
    const zc = dot(d, fr.fwd), x = dot(d, fr.right), y = dot(d, fr.up);
    const visible = zc > -r && Math.abs(x) <= fr.th * zc + r * kh && Math.abs(y) <= fr.tv * zc + r * kv ? 1 : 0;
    const cosang = dist > 0 ? zc / dist : 1;
    let variability = 0, extremeness = 0;
    for (let a = 0; a < A; a++) {
      const s = globalStats.scale[a];
      variability += Math.min(1, zones.std(z, a) / (2 * s));
      extremeness = Math.max(extremeness, Math.min(1, Math.abs(zones.mean(z, a) - globalStats.med[a]) / (6 * s)));
    }
    const o = z * F;
    out[o] = visible;
    out[o + 1] = visible ? Math.max(0, cosang) ** 4 : 0;
    out[o + 2] = 1 / (1 + dist / globalStats.diag);
    out[o + 3] = visible ? Math.min(1, r / (Math.max(zc, 1e-6) * fr.tv)) : 0;
    out[o + 4] = state.loaded[z];
    out[o + 5] = state.goal ? state.goal[z] : 0;
    out[o + 6] = state.goal ? 1 : 0;
    out[o + 7] = Math.min(1, 10 * zones.outlierShare(z));
    out[o + 8] = state.selected[z] ? 1 : 0;
    out[o + 9] = state.flagged[z] ? 1 : 0;
    out[o + 10] = A ? variability / A : 0;
    out[o + 11] = extremeness;
    out[o + 12] = Math.min(1, state.waiting[z] / 50);
  }
  return out;
}

// Robust scale per attribute (1.4826 * MAD, falling back to range / 6).
export function robustScale(med, mad, gmin, gmax) {
  return Array.from(mad, (m, a) => {
    const s = 1.4826 * m;
    if (s > 0) return s;
    const span = gmax[a] - gmin[a];
    return span > 0 ? span / 6 : 1;
  });
}
