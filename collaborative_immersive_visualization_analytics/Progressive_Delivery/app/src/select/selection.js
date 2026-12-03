// Selecting points and zones: click a point, click a zone, drag a box, draw a
// lasso, or pick a value range. Picking is done by projecting points with the
// camera (the same maths as the AI features), so it works the same on WebGPU
// and WebGL and on every loaded point, not only the ones a GPU buffer exposes.
import { cameraFrame } from '../ai/features.js';
import { PF } from '../flags.js';

export function createSelection({ Z, view, loader, sel, dataset, onChange }) {
  const L = Z.L, N = Z.N, R = Z.R;
  const hiSelected = view.overlayPoints([1, 0.85, 0.1], 4);
  const hiPicked = view.overlayPoints([1, 0.15, 0.75], 12);
  const selBoxes = view.overlayBoxes([1, 0.85, 0.1]);
  const flagBoxes = view.overlayBoxes([1, 0.45, 0.1]);
  const allBoxes = view.overlayBoxes([0.45, 0.5, 0.6]);
  // "Go to" on a flag: its loaded points and zone boxes in cyan (selection is yellow)
  const FOCUS = [0.15, 0.9, 1];
  const hiFocus = view.overlayPoints(FOCUS, 4);
  const focusBoxes = view.overlayBoxes(FOCUS);
  let picked = -1, focusZones = null;
  // stream mode: a value range also applies to points that arrive later, and its
  // zones (from the per-zone value ranges in the index) get priority
  let rangeRule = null;

  const box = (z) => { const o = z * R; return [Z.stats[o + 1], Z.stats[o + 2], Z.stats[o + 3], Z.stats[o + 4], Z.stats[o + 5], Z.stats[o + 6]]; };

  function projector() {
    const cam = view.camera();
    const fr = cameraFrame(cam);
    const [W, H] = view.size();
    return (x, y, z) => {
      const dx = x - cam.position[0], dy = y - cam.position[1], dz = z - cam.position[2];
      const zc = dx * fr.fwd[0] + dy * fr.fwd[1] + dz * fr.fwd[2];
      if (zc <= 1e-9) return null;
      const sx = (dx * fr.right[0] + dy * fr.right[1] + dz * fr.right[2]) / (zc * fr.th);
      const sy = (dx * fr.up[0] + dy * fr.up[1] + dz * fr.up[2]) / (zc * fr.tv);
      return [(sx + 1) / 2 * W, (1 - sy) / 2 * H, zc];
    };
  }

  function zoneRect(proj, z) {
    const b = box(z);
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (let c = 0; c < 8; c++) {
      const p = proj(c & 1 ? b[3] : b[0], c & 2 ? b[4] : b[1], c & 4 ? b[5] : b[2]);
      if (!p) return [-Infinity, -Infinity, Infinity, Infinity]; // straddles the camera: keep
      x0 = Math.min(x0, p[0]); y0 = Math.min(y0, p[1]); x1 = Math.max(x1, p[0]); y1 = Math.max(y1, p[1]);
    }
    return [x0, y0, x1, y1];
  }

  // visit loaded points of zones whose screen box overlaps [x0,y0,x1,y1]
  function forLoadedIn(proj, rect, fn) {
    for (let z = 0; z < L; z++) {
      const r = zoneRect(proj, z);
      if (r[2] < rect[0] || r[0] > rect[2] || r[3] < rect[1] || r[1] > rect[3]) continue;
      const off = Z.offsets[z], n = loader.state.loaded[z];
      for (let k = 0; k < n; k++) {
        const i = Z.perm[off + k];
        const p = proj(Z.positions[3 * i], Z.positions[3 * i + 1], Z.positions[3 * i + 2]);
        if (p) fn(i, p, z);
      }
    }
  }

  function pickAt(x, y, tol = 8) {
    const proj = projector();
    let best = -1, bd = Infinity, bz = Infinity;
    forLoadedIn(proj, [x - tol, y - tol, x + tol, y + tol], (i, p) => {
      const d = Math.hypot(p[0] - x, p[1] - y);
      if (d <= tol && (d < bd - 1 || (Math.abs(d - bd) <= 1 && p[2] < bz))) { best = i; bd = d; bz = p[2]; }
    });
    return best;
  }

  function clearSelected() { for (let i = 0; i < N; i++) Z.pointFlags[i] &= ~PF.SELECTED; rangeRule = null; }

  // Highlights are kept up to date incrementally: the full scan over all points
  // runs only when the selection itself changed (changed = true); while data
  // streams in (changed = false) only the newly arrived points are checked, and
  // nothing at all is scanned when there is no selection and no focus.
  const grow = () => ({ a: new Float32Array(3 * 1024), n: 0 });
  const push = (g, i) => {
    if (g.n + 3 > g.a.length) { const b = new Float32Array(g.a.length * 2); b.set(g.a); g.a = b; }
    g.a[g.n++] = Z.positions[3 * i]; g.a[g.n++] = Z.positions[3 * i + 1]; g.a[g.n++] = Z.positions[3 * i + 2];
  };
  let gSel = grow(), gFocus = grow(), scanned = 0, focusDirty = true, boxKey = '', pickedShown = -2, gen = -1;
  const HL_SMALL = 200_000, HL_MS = 1000;
  let hlSelAt = 0, hlFocusAt = 0, hlTimer = null;
  function trailing() {
    if (hlTimer) return;
    hlTimer = setTimeout(() => {
      hlTimer = null;
      if (gSel.n) hiSelected.set(gSel.a.slice(0, gSel.n)); else hiSelected.hide();
      if (gFocus.n) hiFocus.set(gFocus.a.slice(0, gFocus.n)); else hiFocus.hide();
      hlSelAt = hlFocusAt = performance.now(); view.render();
    }, HL_MS);
  }
  function recount() {
    sel.selectedZones.fill(0);
    let count = 0;
    for (let i = 0; i < N; i++) if (Z.pointFlags[i] & PF.SELECTED) { sel.selectedZones[Z.zoneOf[i]] = 1; count++; }
    if (rangeRule && Z.stream) {
      const K = Z.stream.meta.K, { k, lo, hi } = rangeRule;
      for (let z = 0; z < L; z++) if (Z.stream.zmax[z * K + k] >= lo && Z.stream.zmin[z * K + k] <= hi) sel.selectedZones[z] = 1;
    }
    sel.selectedPoints = count;
  }
  function refresh(changed = true) {
    if (changed) recount();
    const rescan = changed || focusDirty || view.received < scanned || gen !== view.generation;
    gen = view.generation;
    if (rescan) { gSel.n = 0; gFocus.n = 0; scanned = 0; }
    const wantSel = sel.selectedPoints > 0, wantFocus = !!focusZones;
    const before = [gSel.n, gFocus.n];
    if (wantSel || wantFocus) {
      for (let r = scanned; r < view.received; r++) {
        const i = view.arrival[r];
        if (wantSel && (Z.pointFlags[i] & PF.SELECTED)) push(gSel, i);
        if (wantFocus && focusZones[Z.zoneOf[i]]) push(gFocus, i);
      }
    }
    scanned = view.received;
    // a big highlight is re-uploaded at most every HL_MS while data streams in
    // (a selection change always shows at once); a trailing update follows
    const now = performance.now();
    const due = (g, last) => rescan || g.n < HL_SMALL || now - last >= HL_MS;
    if (gSel.n !== before[0] || rescan) {
      if (due(gSel, hlSelAt)) { if (gSel.n) hiSelected.set(gSel.a.slice(0, gSel.n)); else hiSelected.hide(); hlSelAt = now; } else trailing();
    }
    if (gFocus.n !== before[1] || rescan) {
      if (due(gFocus, hlFocusAt)) { if (gFocus.n) hiFocus.set(gFocus.a.slice(0, gFocus.n)); else hiFocus.hide(); hlFocusAt = now; } else trailing();
    }
    // zone boxes: rebuilt only when the set of boxed zones changes
    const sz = [], fz = [], cz = [];
    for (let z = 0; z < L; z++) {
      if (sel.selectedZones[z]) sz.push(z);
      if (sel.flaggedZones[z] && !(focusZones && focusZones[z])) fz.push(z);
      if (focusZones && focusZones[z]) cz.push(z);
    }
    const key = sz.join(',') + '|' + fz.join(',') + '|' + cz.join(',');
    if (key !== boxKey) {
      boxKey = key;
      selBoxes.set(sz.map(box)); flagBoxes.set(fz.map(box));
      if (cz.length) focusBoxes.set(cz.map(box)); else focusBoxes.hide();
    }
    if (picked !== pickedShown) {
      pickedShown = picked;
      if (picked >= 0) hiPicked.set(Float32Array.from([Z.positions[3 * picked], Z.positions[3 * picked + 1], Z.positions[3 * picked + 2]]));
      else hiPicked.hide();
    }
    focusDirty = false;
    view.render();
    if (changed) onChange();
  }

  function describe(i) {
    const z = Z.zoneOf[i];
    const values = dataset.arrays.map(a => [a.name, a.data[i]]);
    const id = dataset.arrays.find(a => /originalpointid/i.test(a.name));
    return {
      index: i, originalId: id ? id.data[i] : i, idSource: id ? id.name : 'file order', zone: z,
      position: [Z.positions[3 * i], Z.positions[3 * i + 1], Z.positions[3 * i + 2]],
      zoneSize: Z.offsets[z + 1] - Z.offsets[z], zoneLoaded: loader.state.loaded[z], values,
    };
  }

  return {
    // mode 'point': select one point;  'zone': select every point of its zone
    click(x, y, mode, add) {
      const i = pickAt(x, y);
      if (i < 0) return null;
      if (!add) clearSelected();
      picked = i;
      if (mode === 'zone') {
        const z = Z.zoneOf[i];
        for (let k = Z.offsets[z]; k < Z.offsets[z + 1]; k++) Z.pointFlags[Z.perm[k]] |= PF.SELECTED;
      } else Z.pointFlags[i] |= PF.SELECTED;
      refresh();
      return describe(i);
    },
    rect(x0, y0, x1, y1, add) {
      const proj = projector();
      if (!add) clearSelected();
      const r = [Math.min(x0, x1), Math.min(y0, y1), Math.max(x0, x1), Math.max(y0, y1)];
      let n = 0;
      forLoadedIn(proj, r, (i, p) => { if (p[0] >= r[0] && p[0] <= r[2] && p[1] >= r[1] && p[1] <= r[3]) { Z.pointFlags[i] |= PF.SELECTED; n++; } });
      picked = -1; refresh();
      return n;
    },
    lasso(poly, add) {
      const proj = projector();
      if (!add) clearSelected();
      const xs = poly.map(p => p[0]), ys = poly.map(p => p[1]);
      const r = [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
      const inside = (x, y) => {
        let c = false;
        for (let a = 0, b = poly.length - 1; a < poly.length; b = a++) {
          if ((poly[a][1] > y) !== (poly[b][1] > y) && x < (poly[b][0] - poly[a][0]) * (y - poly[a][1]) / (poly[b][1] - poly[a][1]) + poly[a][0]) c = !c;
        }
        return c;
      };
      let n = 0;
      forLoadedIn(proj, r, (i, p) => { if (inside(p[0], p[1])) { Z.pointFlags[i] |= PF.SELECTED; n++; } });
      picked = -1; refresh();
      return n;
    },
    // value range over ALL points (also not yet loaded): their zones get priority.
    // Streaming: the points loaded so far, those that arrive later, and the zones
    // whose value range (from the index) overlaps it
    valueRange(arrayIndex, lo, hi, add) {
      if (!add) clearSelected();
      const d = dataset.arrays[arrayIndex].data;
      let n = 0;
      if (Z.stream) {
        for (let i = 0; i < N; i++) if ((Z.pointFlags[i] & PF.LOADED) && d[i] >= lo && d[i] <= hi) { Z.pointFlags[i] |= PF.SELECTED; n++; }
        rangeRule = { k: arrayIndex, lo, hi };
      } else for (let i = 0; i < N; i++) if (d[i] >= lo && d[i] <= hi) { Z.pointFlags[i] |= PF.SELECTED; n++; }
      picked = -1; refresh();
      return n;
    },
    // stream mode: points that just arrived (dataset indices); a value range selects them too
    arrive(idx, count) {
      if (!rangeRule) return;
      const d = dataset.arrays[rangeRule.k].data, { lo, hi } = rangeRule;
      for (let j = 0; j < count; j++) { const i = idx[j]; if (d[i] >= lo && d[i] <= hi && !(Z.pointFlags[i] & PF.SELECTED)) { Z.pointFlags[i] |= PF.SELECTED; sel.selectedPoints++; } }
    },
    clear() { clearSelected(); picked = -1; refresh(); },
    // VR: pick along a ray (world coordinates, d normalised): the nearest loaded
    // point within 1.5 degrees of the ray; mode 'point' or 'zone'
    pickRay(o, d, mode, add) {
      const tol = Math.tan(1.5 * Math.PI / 180);
      let best = -1, bestT = Infinity;
      for (let z = 0; z < L; z++) {
        const b = box(z), c = [(b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2];
        const r = Math.hypot(b[3] - b[0], b[4] - b[1], b[5] - b[2]) / 2;
        const v = [c[0] - o[0], c[1] - o[1], c[2] - o[2]], t = v[0] * d[0] + v[1] * d[1] + v[2] * d[2];
        if (t < -r) continue;
        const perp2 = v[0] * v[0] + v[1] * v[1] + v[2] * v[2] - t * t, allow = r + Math.max(t, 0) * tol;
        if (perp2 > allow * allow) continue;
        const off = Z.offsets[z], n = loader.state.loaded[z];
        for (let k = 0; k < n; k++) {
          const i = Z.perm[off + k];
          const w0 = Z.positions[3 * i] - o[0], w1 = Z.positions[3 * i + 1] - o[1], w2 = Z.positions[3 * i + 2] - o[2];
          const ti = w0 * d[0] + w1 * d[1] + w2 * d[2];
          if (ti <= 0 || ti >= bestT) continue;
          const p0 = w0 - ti * d[0], p1 = w1 - ti * d[1], p2 = w2 - ti * d[2];
          if (p0 * p0 + p1 * p1 + p2 * p2 <= ti * ti * tol * tol) { best = i; bestT = ti; }
        }
      }
      if (best < 0) return null;
      if (!add) clearSelected();
      picked = best;
      if (mode === 'zone') {
        const z = Z.zoneOf[best];
        for (let k = Z.offsets[z]; k < Z.offsets[z + 1]; k++) Z.pointFlags[Z.perm[k]] |= PF.SELECTED;
      } else Z.pointFlags[best] |= PF.SELECTED;
      refresh();
      return describe(best);
    },
    // VR box / lasso: rays swept from the controller (world origin o, unit
    // directions dirs, room up). Points are seen from o in a frame whose forward
    // is the mean ray (the same frame the VR outline is drawn in); a box is the
    // rectangle between the first and last ray, a lasso the polygon of all rays.
    regionRay(kind, o, dirs, up, add) {
      const nrm = (a) => { const l = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };
      const dt = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
      const cr = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
      let f = [0, 0, 0]; for (const d of dirs) { f[0] += d[0]; f[1] += d[1]; f[2] += d[2]; } f = nrm(f);
      let r = cr(f, up); if (Math.hypot(...r) < 1e-6) r = cr(f, [0, 0, 1]); r = nrm(r);
      const u = cr(r, f);
      const uv = (d) => { const z = dt(d, f) || 1e-6; return [dt(d, r) / z, dt(d, u) / z]; };
      const proj = (x, y, z) => {
        const w = [x - o[0], y - o[1], z - o[2]], zc = dt(w, f);
        return zc <= 1e-9 ? null : [dt(w, r) / zc, dt(w, u) / zc, zc];
      };
      let rect, inside;
      if (kind === 'box') {
        const [a0, b0] = uv(dirs[0]), [a1, b1] = uv(dirs[dirs.length - 1]);
        rect = [Math.min(a0, a1), Math.min(b0, b1), Math.max(a0, a1), Math.max(b0, b1)];
        inside = (x, y) => x >= rect[0] && x <= rect[2] && y >= rect[1] && y <= rect[3];
      } else {
        const poly = dirs.map(uv);
        const xs = poly.map(p => p[0]), ys = poly.map(p => p[1]);
        rect = [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
        inside = (x, y) => {
          let c = false;
          for (let a = 0, b = poly.length - 1; a < poly.length; b = a++) {
            if ((poly[a][1] > y) !== (poly[b][1] > y) && x < (poly[b][0] - poly[a][0]) * (y - poly[a][1]) / (poly[b][1] - poly[a][1]) + poly[a][0]) c = !c;
          }
          return c;
        };
      }
      if (!add) clearSelected();
      let n = 0;
      forLoadedIn(proj, rect, (i, p) => { if (inside(p[0], p[1])) { Z.pointFlags[i] |= PF.SELECTED; n++; } });
      picked = -1; refresh();
      return n;
    },
    refresh,
    showAllBoxes(on) {
      if (!on) { allBoxes.hide(); view.render(); return; }
      const all = [];
      for (let z = 0; z < L; z++) all.push(box(z));
      allBoxes.set(all); view.render();
    },
    zoneBox: box,
    // highlight these zones (array of zone ids) in the focus colour; null = off
    focus(zones) {
      if (!zones) focusZones = null;
      else { focusZones = new Uint8Array(L); for (const z of zones) focusZones[z] = 1; }
      focusDirty = true;
      refresh(false);
    },
    describe,
    setPointSize(px) { hiSelected.setSize(px + 2); hiFocus.setSize(px + 2); },
  };
}
