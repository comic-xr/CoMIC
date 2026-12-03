// Adaptive loader: it loads only what the user needs to see.
//  - every zone the user sees (in the view widened by flags.viewMargin, so a
//    band around the edges is included, and not hidden behind nearer data)
//    gets the share of its points its distance calls for (distance table);
//  - every other zone gets flags.preview % of that (the in-zone coarse-to-fine
//    order makes any share an even sample), so the shape is there when the user turns;
//  - after the camera moves, zones that came into view and are not complete
//    are loaded; once everything needed is there the loader idles.
// Every step spends a byte budget on the needed chunks, highest score first;
// the method (random / AI) only decides the order.
//
// Two sources of points:
//  - the whole file read on this device (default): a "send" is emulated at
//    flags.bandwidth, as before;
//  - zone streaming (source = stream/source.js): chunks are really fetched from
//    the server; flags.bandwidth then caps the request rate (0 = no cap) and the
//    measured throughput sets how much is kept in flight.
// Memory limit (flags.unload 'on', with flags.pointBudget or flags.memoryLimit):
// zones the user has turned away from are cut back to their preview share, least
// recently seen first, so the points kept stay within the limit.
// Visibility runs on a Web Worker (flags.visWorker 'on'); benchmarks pass
// syncVisibility to compute it on the spot.
import { zoneFeatures, F } from '../ai/features.js';
import { zoneAccessor, globalStats } from '../ai/zoneview.js';
import { zoneScore, aiPriorities } from './methods.js';
import { computeSeen, buildSamples } from './visibility.js';
import { PF, ZF, densityAt } from '../flags.js';

const HB = 32; // histogram bins for the distribution metric
const MAX_FULL_SELECTED = 64; // selections up to this many zones load in full
const SAMPLES = 128, SAMPLES_XR = 48;

export function createLoader({ Z, view, flags, dataset, sel, log = () => {}, source = null }) {
  const L = Z.L, A = Z.A, N = Z.N;
  const size = new Uint32Array(L);
  for (let z = 0; z < L; z++) size[z] = Z.offsets[z + 1] - Z.offsets[z];
  const acc = zoneAccessor(Z), gstats = globalStats(Z);
  const streaming = !!source;
  const bytesPerPoint = streaming ? source.bytesPerPoint : 12 + 4 * dataset.arrays.length;   // x, y, z + every array as float32

  // full-data histograms of the feature attributes (for the distribution metric; not in stream mode)
  const histFull = Z.attrs ? new Float64Array(A * HB) : null;
  const binOf = (a, i) => {
    const lo = Z.gmin[a], span = Z.gmax[a] - lo;
    return span > 0 ? Math.min(HB - 1, Math.max(0, Math.floor((Z.attrs[a * N + i] - lo) / span * HB))) : 0;
  };
  if (histFull) for (let a = 0; a < A; a++) for (let i = 0; i < N; i++) histFull[a * HB + binOf(a, i)]++;

  // stream cache: how much of each zone's prefix is already in the typed arrays
  const cached = streaming ? new Uint32Array(L) : null;

  let s; // mutable state, (re)built by reset()
  let epoch = 0;
  function reset() {
    epoch++;
    s = {
      loaded: new Uint32Array(L), chunks: new Uint32Array(L), waiting: new Float32Array(L),
      zoneFlags: new Uint8Array(L), step: 0, sentPts: 0, sentBytes: 0,
      goalLoaded: 0, rareLoaded: 0, histLoaded: new Float64Array(A * HB),
      ai: null, aiLatency: [], aiFallbacks: 0, t0: performance.now(), firstView: null,
      // stream mode
      inflight: new Uint32Array(L), inflightPts: 0, inflightBytes: 0, ahead: new Map(), arrived: 0, reported: 0,
      net: { est: 0, lastArrive: 0, requests: 0, bytes: 0, errors: 0, cacheHits: 0 },
      // memory limit
      held: 0, evicted: 0, evictions: 0, lastSeen: new Int32Array(L).fill(-1),
      visMs: [],
    };
    for (let i = 0; i < N; i++) Z.pointFlags[i] &= ~PF.LOADED;
    view.reset(Math.min(N, viewCapacity()));
    view.commit();
  }
  // most points the view must hold at once
  function viewCapacity() { const lim = limitPts(); return lim ? Math.ceil(lim * 1.6) + 65536 : N; }

  const goalTotal = () => { let n = 0; for (let i = 0; i < N; i++) if (Z.pointFlags[i] & PF.GOAL) n++; return n; };
  let goalTot = 0, rareTot = 0;
  const recount = () => {
    goalTot = sel.goalPoints != null ? sel.goalPoints : goalTotal();
    rareTot = 0;
    if (dataset.label && !streaming) for (let i = 0; i < N; i++) if (dataset.label[i] > 0.5) rareTot++;
  };

  function features(camera) {
    const loadedShare = new Float32Array(L);
    for (let z = 0; z < L; z++) loadedShare[z] = size[z] ? s.loaded[z] / size[z] : 1;
    return zoneFeatures(acc, gstats, camera, {
      loaded: loadedShare, goal: sel.goalShare, selected: sel.selectedZones, flagged: sel.flaggedZones, waiting: s.waiting,
    });
  }

  // ---- visibility -------------------------------------------------------------
  // Recomputed only when the camera moves noticeably (more than 1 % of the
  // dataset diagonal or 1.5 degrees; in VR 2 % / 3 degrees, since a head is
  // never still), and with fewer samples in VR.
  const { samples, sampleCount } = buildSamples(Z, SAMPLES);
  const radius = new Float32Array(L); for (let z = 0; z < L; z++) radius[z] = acc.radius(z);
  const tol = 0.03 * (Z.diag || 1);            // depth tolerance: 3 % of the dataset diagonal
  const visBase = { L, S: SAMPLES, samples, sampleCount, radius, size, tol };
  let worker = null, pending = null, reqId = 0;
  if ((flags.visWorker || 'on') === 'on' && typeof Worker !== 'undefined') {
    try {
      worker = new Worker(new URL('./visibility.worker.js', import.meta.url), { type: 'module' });
      worker.postMessage({ type: 'init', base: visBase });
      worker.onmessage = (e) => {
        if (!pending || e.data.id !== pending.id) return;
        seenCache = e.data.seen; seenCam = pending.cam; lastOpaque = e.data.opaque; pending = null;
        if (s) s.visMs.push(e.data.ms);
      };
      worker.onerror = () => { worker = null; pending = null; };
    } catch { worker = null; }
  }
  let seenCam = null, seenCache = null, lastOpaque = 0;
  const dirOf = (c) => { const d = [c.focal[0] - c.position[0], c.focal[1] - c.position[1], c.focal[2] - c.position[2]], l = Math.hypot(...d) || 1; return [d[0] / l, d[1] / l, d[2] / l]; };
  const unit = (v) => { const l = Math.hypot(...v) || 1; return [v[0] / l, v[1] / l, v[2] / l]; };
  function sameView(a, b, xr) {
    if (!a || a.fov !== b.fov || a.aspect !== b.aspect || a.m !== b.m || a.xr !== xr || a.occ !== b.occ) return false;
    const moveTol = (xr ? 0.02 : 0.01) * (Z.diag || 1), cosTol = Math.cos((xr ? 3 : 1.5) * Math.PI / 180);
    if (Math.hypot(a.position[0] - b.position[0], a.position[1] - b.position[1], a.position[2] - b.position[2]) > moveTol) return false;
    const da = a.dir, db = dirOf(b);
    if (da[0] * db[0] + da[1] * db[1] + da[2] * db[2] < cosTol) return false;
    const ua = a.upU, ub = unit(b.up);
    return ua[0] * ub[0] + ua[1] * ub[1] + ua[2] * ub[2] >= cosTol;
  }
  // levels: the distance-table level of every zone for this camera (null = all 1)
  function seenZones(camera, levels = null, { force = false, sync = false } = {}) {
    const m = flags.viewMargin || 1.25, xr = !!view.xrActive, occ = flags.occlusion || 'sparse';
    const cam1 = { position: [...camera.position], focal: [...camera.focal], up: [...camera.up], fov: camera.fov, aspect: camera.aspect, m, occ };
    if (!force && seenCache && sameView(seenCam, cam1, xr)) return seenCache;
    const params = { camera: cam1, margin: m, useS: xr ? SAMPLES_XR : SAMPLES, levels: levels || levelsFor(camera), occlusion: occ };
    const snap = { ...cam1, dir: dirOf(camera), upU: unit(camera.up), xr };
    if (sync || !worker || !seenCache) {
      const t0 = performance.now();
      const r = computeSeen({ ...visBase, ...params });
      if (s) s.visMs.push(performance.now() - t0);
      seenCache = r.seen; seenCam = snap; lastOpaque = r.opaque;
      return seenCache;
    }
    // background thread: keep using the last answer until the new one is back
    if (!pending) { pending = { id: ++reqId, cam: snap }; worker.postMessage({ type: 'seen', id: pending.id, params }); }
    return seenCache;
  }

  // ---- how many points each zone should have ----------------------------------
  // the distance-table level of every zone (flags.density 'distance'), or 1 ('full')
  const lastLevel = new Float32Array(L);
  function levelsFor(camera) {
    const byDist = (flags.density || 'distance') === 'distance';
    // zooming in (a view angle below the 30° the table was measured at) makes zones look nearer
    const zoom = Math.min(1, Math.tan(((camera.fov || 30) * Math.PI) / 360) / Math.tan((15 * Math.PI) / 180));
    const cp = camera.position, diag = (Z.diag || 1) / zoom;
    const lv = new Float32Array(L);
    for (let z = 0; z < L; z++) {
      if (!byDist) { lv[z] = 1; continue; }
      const c = acc.center(z);
      lv[z] = densityAt(Math.hypot(c[0] - cp[0], c[1] - cp[1], c[2] - cp[2]) / diag, flags.densityTable || undefined);
    }
    lastLevel.set(lv);
    return lv;
  }
  const unloadOn = () => (flags.unload || 'on') === 'on';
  // points kept loaded at most (0 = no limit): the point budget and/or the memory limit
  function limitPts() {
    const b = Math.max(0, flags.pointBudget || 0), m = Math.max(0, flags.memoryLimit || 0);
    return b && m ? Math.min(b, m) : (b || m);
  }

  //  - in view: the share for its distance (or all of it with density 'full');
  //  - outside the view or hidden: flags.preview % of that;
  //  - a small selection: all of it, wherever it is.
  // With a limit, the zones in view are scaled by f so view + outside fit; when
  // even the outside alone does not fit, the outside zones nearest the viewer
  // keep their preview and the farthest get none. Without unloading
  // (flags.unload 'off') loading stops for good at 1.5 x the point budget.
  function targets(inView, camera, levels = null) {
    const share = Math.max(0, Math.min(100, flags.preview ?? 25)) / 100;
    const lv = levels || levelsFor(camera);
    const want = new Float32Array(L);
    for (let z = 0; z < L; z++) want[z] = inView[z] ? lv[z] : lv[z] * share;
    const budget = unloadOn() ? limitPts() : Math.max(0, flags.pointBudget || 0);
    let f = 1, outScale = null;
    if (budget) {
      let outSum = 0, inSum = 0;
      for (let z = 0; z < L; z++) if (inView[z]) inSum += want[z] * size[z]; else outSum += want[z] * size[z];
      if (inSum) f = Math.min(1, Math.max(share, (budget - outSum) / inSum));
      if (unloadOn() && outSum > 0 && f * inSum + outSum > budget) {
        // the outside does not fit: nearest first, the rest gets nothing
        let room = Math.max(0, budget - f * inSum);
        const cp = camera.position, out = [];
        for (let z = 0; z < L; z++) if (!inView[z]) { const c = acc.center(z); out.push([Math.hypot(c[0] - cp[0], c[1] - cp[1], c[2] - cp[2]), z]); }
        out.sort((a, b) => a[0] - b[0]);
        outScale = new Float32Array(L).fill(1);
        for (const [, z] of out) { const need = want[z] * size[z]; if (need <= room) room -= need; else { outScale[z] = room / need; room = 0; } }
      }
    }
    const t = new Uint32Array(L);
    for (let z = 0; z < L; z++) t[z] = Math.min(size[z], Math.ceil((inView[z] ? want[z] * f : want[z] * (outScale ? outScale[z] : 1)) * size[z]));
    if (!unloadOn() && budget && s.sentPts >= 1.5 * budget) for (let z = 0; z < L; z++) t[z] = Math.min(t[z], s.loaded[z]);
    // a SMALL selection (a picked point or zone, a few zones: up to MAX_FULL_SELECTED)
    // loads in full wherever it is. A large one (a big box, lasso or value range)
    // keeps the normal density, so it cannot swamp the GPU or the point budget;
    // it still goes first (see the scores in tick).
    if (sel.selectedZones && sel.selectedZones.length === L) {
      let nSel = 0; for (let z = 0; z < L; z++) if (sel.selectedZones[z]) nSel++;
      const full = nSel > 0 && nSel <= MAX_FULL_SELECTED && !(!unloadOn() && budget && s.sentPts >= 1.5 * budget);
      if (full) for (let z = 0; z < L; z++) if (sel.selectedZones[z]) t[z] = size[z];
    }
    return t;
  }

  // ---- delivering points ------------------------------------------------------
  // the points [loaded, loaded + c) of zone z are in the arrays: draw them
  function deliver(z, c) {
    const off = Z.offsets[z] + s.loaded[z];
    const idx = Z.perm.subarray(off, off + c);
    if (sel.onArrive) sel.onArrive(idx, c);
    view.append(idx, c, Z.positions, dataset.colorValues());
    for (let j = 0; j < c; j++) {
      const i = idx[j];
      Z.pointFlags[i] |= PF.LOADED;
      if (Z.pointFlags[i] & PF.GOAL) s.goalLoaded++;
      if (!streaming && dataset.label && dataset.label[i] > 0.5) s.rareLoaded++;
      if (histFull) for (let a = 0; a < A; a++) s.histLoaded[a * HB + binOf(a, i)]++;
    }
    s.loaded[z] += c; s.chunks[z]++; s.waiting[z] = 0; s.held += c;
    if (!streaming) { s.sentPts += c; s.sentBytes += c * bytesPerPoint; }
    s.arrived += c;
    if (s.loaded[z] >= size[z]) s.zoneFlags[z] |= ZF.COMPLETE;
  }

  // stream mode: reserve the next c points of zone z; they are fetched at the end of the step
  let plan = [], drawArrivals = true;
  function take(z, c) {
    if (!streaming) { deliver(z, c); return; }
    const rel = s.loaded[z] + s.inflight[z];
    if (rel + c <= cached[z] && s.inflight[z] === 0) {   // already in memory (seen before, then cut back)
      deliver(z, c); s.net.cacheHits += c; return;
    }
    s.inflight[z] += c; s.inflightPts += c; s.inflightBytes += c * bytesPerPoint;
    plan.push([z, Z.offsets[z] + rel, c]);
  }
  function sendPlan() {
    if (!plan.length) return;
    const mine = plan, ep = epoch, tSend = performance.now();
    plan = [];
    let bytes = 0; for (const [, , c] of mine) bytes += c * bytesPerPoint;
    if (Number.isFinite(s.net.tokens)) s.net.tokens -= bytes;
    s.net.requests++;
    source.fetch(mine.map(([, a, c]) => [a, c])).then(() => {
      if (ep !== epoch) return;   // reset meanwhile: the data stays in memory, nothing is drawn
      const now = performance.now(), dt = Math.max(1, now - Math.max(tSend, s.net.lastArrive));
      s.net.lastArrive = now;
      const rate = bytes / dt * 1000;
      s.net.est = s.net.est ? 0.7 * s.net.est + 0.3 * rate : rate;
      s.net.bytes += bytes; s.sentBytes += bytes; s.inflightBytes -= bytes;
      for (const [z, a, c] of mine) {
        s.inflight[z] -= c; s.inflightPts -= c; s.sentPts += c;
        const rel = a - Z.offsets[z];
        if (rel + c > cached[z] && rel <= cached[z]) cached[z] = rel + c;
        const q = s.ahead.get(z) || [];
        q.push([rel, c]); q.sort((x, y) => x[0] - y[0]);
        while (q.length && q[0][0] === s.loaded[z]) { const [, n] = q.shift(); deliver(z, n); }
        if (q.length) s.ahead.set(z, q); else s.ahead.delete(z);
      }
      if (drawArrivals) view.commit();   // benchmarks (render: false) leave the drawing out
      if (s.firstView === null && view.received) s.firstView = performance.now() - s.t0;
    }).catch((e) => {
      if (ep !== epoch) return;
      s.net.errors++; s.inflightBytes -= bytes;
      for (const [z, , c] of mine) { s.inflight[z] -= c; s.inflightPts -= c; }
      log('stream_error', { message: String(e.message || e) });
    });
  }

  // ---- memory limit: cut zones back ------------------------------------------
  let rankOf = null;   // position of each point in the zone order (built on first use; identity when streaming)
  function evict(target, inView, limit) {
    let over = s.held + s.inflightPts - limit;
    if (over <= 0) return 0;
    const cand = [];
    for (let z = 0; z < L; z++) {
      if (s.loaded[z] > target[z] && s.inflight[z] === 0 && !s.ahead.has(z) && !(sel.selectedZones && sel.selectedZones[z])) cand.push(z);
    }
    // turned away from longest ago first; zones in view (whose target fell) last
    cand.sort((a, b) => (inView[a] - inView[b]) || (s.lastSeen[a] - s.lastSeen[b]));
    let removed = 0;
    for (const z of cand) {
      if (over <= 0) break;
      const keep = Math.max(target[z], s.loaded[z] - over), cut = s.loaded[z] - keep;
      if (cut <= 0) continue;
      for (let k = Z.offsets[z] + keep; k < Z.offsets[z] + s.loaded[z]; k++) {
        const i = Z.perm[k];
        if (Z.pointFlags[i] & PF.GOAL) s.goalLoaded--;
        Z.pointFlags[i] &= ~PF.LOADED;
        if (histFull) for (let a = 0; a < A; a++) s.histLoaded[a * HB + binOf(a, i)]--;
      }
      s.loaded[z] = keep; s.zoneFlags[z] &= ~ZF.COMPLETE;
      s.held -= cut; over -= cut; removed += cut;
    }
    if (!removed) return 0;
    if (!streaming && !rankOf) { rankOf = new Uint32Array(N); for (let k = 0; k < N; k++) rankOf[Z.perm[k]] = k; }
    const zo = Z.zoneOf, off = Z.offsets, ld = s.loaded;
    view.compact(streaming ? (i) => i < off[zo[i]] + ld[zo[i]] : (i) => rankOf[i] < off[zo[i]] + ld[zo[i]]);
    s.evicted += removed; s.evictions++;
    log('unload', { points: removed, held: s.held, limit });
    return removed;
  }

  function metrics(X) {
    let w = 0, cov = 0;
    for (let z = 0; z < L; z++) {
      const o = z * F;
      const wz = X[o] * (0.25 + X[o + 1]) * (0.1 + X[o + 2]);
      w += wz; cov += wz * X[o + 4];
    }
    let tv = null;
    if (histFull) {
      if (A && s.held) {
        tv = 0;
        for (let a = 0; a < A; a++) {
          let d = 0;
          for (let b = 0; b < HB; b++) d += Math.abs(s.histLoaded[a * HB + b] / s.held - histFull[a * HB + b] / N);
          tv += 0.5 * d;
        }
        tv /= A;
      } else tv = 1;
    }
    return {
      step: s.step, sharePoints: s.sentPts / N, bytes: s.sentBytes,
      viewCoverage: w ? cov / w : 0, goalRecall: goalTot ? s.goalLoaded / goalTot : null,
      rareRecall: rareTot ? s.rareLoaded / rareTot : null, distributionGap: tv,
    };
  }

  /**
   * One loader step.
   *  camera          view camera {position, focal, up, fov, aspect}
   *  awaitAI         true in benchmarks: wait for the model each step (fair, slower)
   *  syncVisibility  true in benchmarks: compute visibility now, not on the worker
   */
  async function tick(method, camera, { awaitAI = false, ranker = null, render = true, syncVisibility = false } = {}) {
    drawArrivals = render;
    const stepBytes = flags.bandwidth > 0 ? flags.bandwidth * 1e6 / 8 * flags.step / 1000 : Infinity;
    const chunkBytes = flags.chunk * bytesPerPoint;
    let budget = stepBytes;
    if (streaming) {
      // real time: the cap is a rate (bytes per second, refilled since the last
      // step, up to two steps' worth); keep about 0.5 s of data (at least 1 MB)
      // in flight, from the measured throughput, so the link never waits
      const now = performance.now(), rate = flags.bandwidth > 0 ? flags.bandwidth * 1e6 / 8 / 1000 : Infinity;
      s.net.tokens = Math.min(2 * stepBytes, (s.net.tokens ?? stepBytes) + (s.net.lastTick ? (now - s.net.lastTick) * rate : 0));
      s.net.lastTick = now;
      const est = s.net.est || (Number.isFinite(rate) ? rate * 1000 : 4e6);
      budget = Math.min(s.net.tokens, Math.max(1024 * 1024, est * 0.5) - s.inflightBytes);
    }
    const X = features(camera);
    const stream = method === 'stream';
    const levels = stream ? null : levelsFor(camera);
    const inView = stream ? new Uint8Array(L) : seenZones(camera, levels, { sync: syncVisibility });
    const target = stream ? Uint32Array.from(size) : targets(inView, camera, levels);
    for (let z = 0; z < L; z++) if (inView[z]) s.lastSeen[z] = s.step;
    const limit = unloadOn() ? limitPts() : 0;
    if (limit && s.held + s.inflightPts > 1.1 * limit) evict(target, inView, limit);
    const have = (z) => s.loaded[z] + s.inflight[z];
    let needed = 0, missing = 0, viewSize = 0, viewLoaded = 0;
    for (let z = 0; z < L; z++) {
      if (have(z) < target[z]) needed++;
      if (s.loaded[z] < target[z]) missing++;
      if (inView[z]) { viewSize += target[z]; viewLoaded += Math.min(s.loaded[z], target[z]); }
    }
    const capped = !unloadOn() && !!flags.pointBudget && s.sentPts >= 1.5 * flags.pointBudget;
    const selShare = () => {
      let a = 0, b = 0;
      if (sel.selectedZones && sel.selectedZones.length === L) for (let z = 0; z < L; z++) if (sel.selectedZones[z]) { a += target[z]; b += Math.min(s.loaded[z], target[z]); }
      return a ? b / a : null;
    };
    const delivered = () => { const d = s.arrived - s.reported; s.reported = s.arrived; return d; };
    const summary = () => ({
      ...metrics(X), viewLoaded: viewSize ? viewLoaded / viewSize : 1, upToDate: missing === 0, done: s.sentPts >= N, capped,
      pointBudget: flags.pointBudget || 0, limit, held: s.held, evicted: s.evicted, selectedLoaded: selShare(),
      streaming, inflight: s.inflightPts, netMbps: streaming ? s.net.est * 8 / 1e6 : null,
    });
    if (!needed || budget < Math.min(chunkBytes, bytesPerPoint * 64)) {   // nothing to ask for (or the link is full): idle
      s.step++;
      return { ...summary(), delivered: delivered() };
    }
    for (let z = 0; z < L; z++) {
      s.zoneFlags[z] = (s.zoneFlags[z] & ~(ZF.VISIBLE | ZF.SELECTED | ZF.FLAGGED | ZF.GOAL))
        | (X[z * F] ? ZF.VISIBLE : 0) | (sel.selectedZones[z] ? ZF.SELECTED : 0)
        | (sel.flaggedZones[z] ? ZF.FLAGGED : 0) | (sel.goalShare && sel.goalShare[z] > 0 ? ZF.GOAL : 0)
        | (acc.outlierShare(z) > 0 ? ZF.OUTLIERS : 0);
    }

    // AI scores: in live mode the model runs in the background and its answer is
    // used if it is at most 3 steps old; otherwise the heuristic stands in.
    let ai = null;
    if (method === 'ai' && ranker && needed) {
      if (awaitAI) {
        const r = await ranker.score(X, L);
        if (r) { s.aiLatency.push(r.ms); ai = aiPriorities(r.scores); }
      } else {
        const stepNow = s.step;
        ranker.score(X.slice(), L).then((r) => { if (r) { s.aiLatency.push(r.ms); s.ai = { pri: aiPriorities(r.scores), step: stepNow }; } });
        if (s.ai && s.step - s.ai.step <= 3) ai = s.ai.pri;
      }
      if (!ai) s.aiFallbacks++;
    }

    // selected zones go first, whatever the method; the method orders the rest
    const FIRST = 1e6, isSel = (z) => sel.selectedZones && sel.selectedZones[z] ? FIRST : 0;
    const seed = flags.seed || 0;
    const scoreOf = (z) => zoneScore(method, X, z, s.chunks[z] + s.inflight[z], ai, seed) + isSel(z);
    const score = new Float64Array(L);
    for (let z = 0; z < L; z++) score[z] = have(z) < target[z] ? scoreOf(z) : -1;

    let left = budget;
    // starvation reserve: the longest-waiting unfinished zone gets one chunk
    let oldest = -1;
    for (let z = 0; z < L; z++) if (have(z) < target[z] && (oldest < 0 || s.waiting[z] > s.waiting[oldest])) oldest = z;
    if (oldest >= 0 && s.waiting[oldest] > 20 && left >= 0.1 * budget) {
      const c = Math.min(flags.chunk, target[oldest] - have(oldest));
      take(oldest, c); left -= c * bytesPerPoint;
      score[oldest] = have(oldest) < target[oldest] ? scoreOf(oldest) * 0.5 : -1;
    }
    while (left >= Math.min(chunkBytes, bytesPerPoint)) {
      let best = -1, bv = -1;
      for (let z = 0; z < L; z++) if (score[z] > bv) { bv = score[z]; best = z; }
      if (best < 0) break;
      const c = Math.min(flags.chunk, target[best] - have(best), Math.floor(left / bytesPerPoint));
      if (c <= 0) break;
      const before = 1 - have(best) / size[best];
      take(best, c);
      left -= c * bytesPerPoint;
      if (have(best) >= target[best]) score[best] = -1;
      else if (method === 'ai' && ai) score[best] *= 0.5;
      else if (method === 'random') score[best] = scoreOf(best);
      else score[best] *= (1 - have(best) / size[best]) / before;
    }
    for (let z = 0; z < L; z++) if (have(z) < target[z]) s.waiting[z]++;
    s.step++;
    if (streaming) sendPlan();
    if (render) {
      view.commit();
      if (s.firstView === null && view.received) s.firstView = performance.now() - s.t0;
    }
    // recount what is still needed in view after this step
    viewLoaded = 0; missing = 0;
    for (let z = 0; z < L; z++) {
      if (s.loaded[z] < target[z]) missing++;
      if (inView[z]) viewLoaded += Math.min(s.loaded[z], target[z]);
    }
    return { ...summary(), delivered: delivered() };
  }

  reset();
  recount();

  return {
    reset, tick, recount, features, seenZones, targets, levelsFor,
    get levels() { return lastLevel; },
    get state() { return s; },
    get size() { return size; },
    get opaqueZones() { return lastOpaque; },
    zoneLoadedShare: (z) => (size[z] ? s.loaded[z] / size[z] : 1),
    // forget what the stream already fetched (benchmarks: every run starts cold)
    clearCache() { if (cached) cached.fill(0); },
    dispose() { if (worker) worker.terminate(); worker = null; },
    bytesPerPoint, streaming,
  };
}

// Same orbit as tools/vpca_common.orbit_camera, so benchmarks are reproducible.
export function orbitCamera(Z, t, aspect, p = { az0: 0.6, el: 0.35, r0: 1.3, r1: 0.45, turns: 0.3 }) {
  const c = [(Z.bmin[0] + Z.bmax[0]) / 2, (Z.bmin[1] + Z.bmax[1]) / 2, (Z.bmin[2] + Z.bmax[2]) / 2];
  const az = p.az0 + p.turns * 2 * Math.PI * t, rad = (p.r0 + (p.r1 - p.r0) * t) * Z.diag;
  return {
    position: [c[0] + rad * Math.cos(az) * Math.cos(p.el), c[1] + rad * Math.sin(az) * Math.cos(p.el), c[2] + rad * Math.sin(p.el)],
    focal: c, up: [0, 0, 1], fov: 30, aspect,
  };
}
