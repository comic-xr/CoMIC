// vtk.js view. Uses WebGPU when asked and available, otherwise WebGL.
// For VR the view can switch its drawing to WebGL and back (useWebGL /
// usePrimary): the scene (actors, points, camera) is shared, only the
// GPU back end changes, so nothing is reloaded.
// Points arrive in any order and are appended into fixed batches of BATCH
// points, each with its own actor: a full batch is never uploaded again, so
// appending stays cheap even at 14 million points. Only the batch that is still
// filling is re-uploaded, at most every UPLOAD_MS (longer in VR), so the GPU and
// the main thread are not flooded while data streams in.
import '@kitware/vtk.js/Rendering/Profiles/Geometry';   // registers WebGL and WebGPU
import vtkFullScreenRenderWindow from '@kitware/vtk.js/Rendering/Misc/FullScreenRenderWindow';
import vtkActor from '@kitware/vtk.js/Rendering/Core/Actor';
import vtkMapper from '@kitware/vtk.js/Rendering/Core/Mapper';
import vtkPolyData from '@kitware/vtk.js/Common/DataModel/PolyData';
import vtkDataArray from '@kitware/vtk.js/Common/Core/DataArray';
import vtkColorTransferFunction from '@kitware/vtk.js/Rendering/Core/ColorTransferFunction';

const BATCH = 262_144;                 // smaller batches: each re-upload is 4x cheaper than with 1 M
const UPLOAD_MS = 150, UPLOAD_MS_XR = 400;

export async function createView(container, wantWebGPU) {
  let api = 'WebGL', note = '';
  if (wantWebGPU) {
    if (!navigator.gpu) note = 'WebGPU is not available here; using WebGL';
    else {
      try { if (await navigator.gpu.requestAdapter()) api = 'WebGPU'; else note = 'No WebGPU adapter; using WebGL'; }
      catch (e) { note = `WebGPU failed (${e.message}); using WebGL`; }
    }
  }
  const fsrw = vtkFullScreenRenderWindow.newInstance({ rootContainer: container, background: [0.07, 0.07, 0.08], viewAPI: api });
  const renderer = fsrw.getRenderer();
  const renderWindow = fsrw.getRenderWindow();
  let apiView = fsrw.getApiSpecificRenderWindow();
  const primaryView = apiView, primaryApi = api;
  let glView = api === 'WebGL' ? apiView : null;
  if (api === 'WebGPU' && apiView.getInitialized && !apiView.getInitialized()) {
    // the WebGPU device is created asynchronously; wait for it before drawing
    await new Promise((res) => { const t = setInterval(() => { if (apiView.getInitialized()) { clearInterval(t); res(); } }, 20); setTimeout(() => { clearInterval(t); res(); }, 5000); });
  }

  // colour map: blue = low, red = high
  const lut = vtkColorTransferFunction.newInstance();
  const setRange = (lo, hi) => {
    lut.removeAllPoints();
    const stops = [[0, 0.23, 0.30, 0.75], [0.25, 0.30, 0.70, 0.95], [0.5, 0.85, 0.85, 0.85], [0.75, 0.96, 0.60, 0.30], [1, 0.70, 0.02, 0.15]];
    for (const [t, r, g, b] of stops) lut.addRGBPoint(lo + t * (hi - lo), r, g, b);
  };
  setRange(0, 1);
  const STOPS = [[0, 0.23, 0.30, 0.75], [0.25, 0.30, 0.70, 0.95], [0.5, 0.85, 0.85, 0.85], [0.75, 0.96, 0.60, 0.30], [1, 0.70, 0.02, 0.15]];

  // quick preview while a file is still being read: an even sample coloured by height
  let preview = null;
  function setPreview(xyz) {
    if (!preview) {
      const pd = vtkPolyData.newInstance(), plut = vtkColorTransferFunction.newInstance();
      const mapper = vtkMapper.newInstance({ scalarVisibility: true, interpolateScalarsBeforeMapping: false });
      mapper.setInputData(pd); mapper.setLookupTable(plut); mapper.setUseLookupTableScalarRange(false);
      const actor = vtkActor.newInstance(); actor.setMapper(mapper);
      actor.getProperty().setPointSize(pointSize); actor.getProperty().setLighting?.(false);
      renderer.addActor(actor); own.add(actor);
      preview = { pd, plut, mapper, actor };
    }
    const n = xyz.length / 3, h = new Float32Array(n), v = new Uint32Array(2 * n);
    let lo = Infinity, hi = -Infinity;
    for (let i = 0; i < n; i++) { const z = xyz[3 * i + 2]; h[i] = z; if (z < lo) lo = z; if (z > hi) hi = z; v[2 * i] = 1; v[2 * i + 1] = i; }
    if (!(hi > lo)) hi = lo + 1e-6;
    preview.plut.removeAllPoints();
    for (const [t, r, g, b] of STOPS) preview.plut.addRGBPoint(lo + t * (hi - lo), r, g, b);
    preview.mapper.setScalarRange(lo, hi);
    preview.pd.getPoints().setData(xyz, 3); preview.pd.getVerts().setData(v);
    preview.pd.getPointData().setScalars(vtkDataArray.newInstance({ name: 'h', values: h, numberOfComponents: 1 }));
    preview.pd.modified(); preview.actor.setVisibility(true);
    let b = [Infinity, -Infinity, Infinity, -Infinity, Infinity, -Infinity];
    for (let i = 0; i < n; i++) for (let a = 0; a < 3; a++) { const x = xyz[3 * i + a]; if (x < b[2 * a]) b[2 * a] = x; if (x > b[2 * a + 1]) b[2 * a + 1] = x; }
    return b;
  }
  function hidePreview() {
    if (!preview) return;
    renderer.removeActor(preview.actor); preview = null;
  }

  let positions, scalars, arrival, verts, batches = [], received = 0, pointSize = 2, generation = 0;
  // real colours (scans with an RGB array): rgbSrc = [r, g, b] arrays, 0-255; rgb = per received point
  let rgbSrc = null, rgb = null;
  let lastUpload = 0, uploadTimer = null, frameQueued = false;
  // draw once on the next frame (several requests in one frame cost one draw).
  // In VR the headset loop draws every frame anyway, so nothing extra is drawn.
  function render() {
    if (view.xrActive || frameQueued) return;
    frameQueued = true;
    requestAnimationFrame(() => { frameQueued = false; if (!view.xrActive) renderWindow.render(); });
  }
  let range = [0, 1];

  // every actor the app itself adds (VR cleanup removes only the others, e.g. controller rays)
  const own = new WeakSet();
  function newBatch(k) {
    const pd = vtkPolyData.newInstance();
    const mapper = vtkMapper.newInstance({ scalarVisibility: true, interpolateScalarsBeforeMapping: false });
    mapper.setInputData(pd);
    mapper.setLookupTable(lut);
    mapper.setUseLookupTableScalarRange(false);
    mapper.setScalarRange(...range);
    if (rgbSrc) mapper.setColorModeToDirectScalars(); else mapper.setColorModeToDefault();
    const actor = vtkActor.newInstance();
    actor.setMapper(mapper);
    actor.getProperty().setPointSize(pointSize);
    actor.getProperty().setLighting?.(false);
    renderer.addActor(actor); own.add(actor);
    return { k, pd, mapper, actor, count: 0, dirty: false };
  }

  // move the canvas/interactor to another back end of the same scene
  function activate(next, nextApi) {
    if (next === apiView) return;
    const size = apiView.getSize();
    apiView.setContainer(null);
    renderWindow.removeView(apiView);
    next.setContainer(fsrw.getContainer());
    renderWindow.addView(next);
    next.setSize(...size);
    fsrw.getInteractor().setView(next);
    apiView = next; view.api = nextApi;
    renderWindow.render();
  }
  window.addEventListener('resize', () => {
    if (apiView === primaryView) return;   // the primary view is resized by vtk.js itself
    const r = fsrw.getContainer().getBoundingClientRect(), d = window.devicePixelRatio || 1;
    apiView.setSize(Math.floor(r.width * d), Math.floor(r.height * d));
  });

  // more room than reset() gave (the memory limit sizes it; a selection may need more)
  function grow(need) {
    const cap = Math.max(need, Math.ceil(arrival.length * 1.5));
    const p = new Float32Array(cap * 3); p.set(positions.subarray(0, 3 * received)); positions = p;
    const sc = new Float32Array(cap); sc.set(scalars.subarray(0, received)); scalars = sc;
    const ar = new Uint32Array(cap); ar.set(arrival.subarray(0, received)); arrival = ar;
    if (rgb) { const g = new Uint8Array(cap * 3); g.set(rgb.subarray(0, 3 * received)); rgb = g; }
    if (verts.length / 2 < Math.min(cap, BATCH)) {
      verts = new Uint32Array(Math.min(cap, BATCH) * 2);
      for (let i = 0; i < verts.length / 2; i++) { verts[2 * i] = 1; verts[2 * i + 1] = i; }
    }
  }

  const view = {
    api, note, renderer, renderWindow, fsrw,
    primaryApi,
    xrActive: false,
    isOwn: (a) => own.has(a),
    render,
    setPreview, hidePreview,
    get hasPreview() { return !!preview; },
    colorStops: STOPS,
    colorRange: () => range.slice(),
    // WebGL back end (for VR); returns the WebGL api view
    useWebGL() {
      if (!glView) glView = renderWindow.newAPISpecificView('WebGL');
      activate(glView, 'WebGL');
      return glView;
    },
    // back to the back end chosen at start (WebGPU when available)
    usePrimary() { activate(primaryView, primaryApi); fsrw.resize(); },
    get received() { return received; },
    // changes whenever points were removed (compact): highlights rebuild then
    get generation() { return generation; },
    get arrival() { return arrival; },
    get positions() { return positions; },
    canvas: () => apiView.getCanvas(),
    size: () => apiView.getSize(),

    reset(capacity) {
      clearTimeout(uploadTimer); uploadTimer = null;
      for (const b of batches) renderer.removeActor(b.actor);
      batches = [];
      positions = new Float32Array(capacity * 3);
      scalars = new Float32Array(capacity);
      rgb = rgbSrc ? new Uint8Array(capacity * 3) : null;
      arrival = new Uint32Array(capacity);
      verts = new Uint32Array(Math.min(capacity, BATCH) * 2);
      for (let i = 0; i < verts.length / 2; i++) { verts[2 * i] = 1; verts[2 * i + 1] = i; }
      received = 0; generation++;
    },

    // keep only the received points for which keep(datasetIndex) is true (the
    // memory limit cuts zones back); every batch is uploaded again
    compact(keep) {
      let w = 0;
      for (let r = 0; r < received; r++) {
        const i = arrival[r];
        if (!keep(i)) continue;
        if (w !== r) {
          positions[3 * w] = positions[3 * r]; positions[3 * w + 1] = positions[3 * r + 1]; positions[3 * w + 2] = positions[3 * r + 2];
          scalars[w] = scalars[r]; arrival[w] = i;
          if (rgb) { rgb[3 * w] = rgb[3 * r]; rgb[3 * w + 1] = rgb[3 * r + 1]; rgb[3 * w + 2] = rgb[3 * r + 2]; }
        }
        w++;
      }
      const removed = received - w;
      received = w; generation++;
      const nb = Math.ceil(received / BATCH);
      for (let k = nb; k < batches.length; k++) if (batches[k]) renderer.removeActor(batches[k].actor);
      batches.length = nb;
      for (const b of batches) { b.count = Math.min(BATCH, received - b.k * BATCH); b.dirty = true; }
      view.commit(true);
      return removed;
    },

    // copy points (dataset indices) into the view; values = colour attribute
    append(indices, count, srcPos, values) {
      if (received + count > arrival.length) grow(received + count);
      for (let j = 0; j < count; j++) {
        const i = indices[j], r = received + j;
        positions[3 * r] = srcPos[3 * i]; positions[3 * r + 1] = srcPos[3 * i + 1]; positions[3 * r + 2] = srcPos[3 * i + 2];
        scalars[r] = values[i];
        if (rgb) { rgb[3 * r] = rgbSrc[0][i]; rgb[3 * r + 1] = rgbSrc[1][i]; rgb[3 * r + 2] = rgbSrc[2][i]; }
        arrival[r] = i;
      }
      const end = received + count;
      for (let k = Math.floor(received / BATCH); k * BATCH < end; k++) {
        if (!batches[k]) batches[k] = newBatch(k);
        batches[k].count = Math.min(BATCH, end - k * BATCH);
        batches[k].dirty = true;
      }
      received = end;
    },

    // push dirty batches to vtk.js and draw. The batch that is still filling is
    // uploaded at most every UPLOAD_MS; full batches go up at once (last time).
    // force: upload everything now (recolouring, reset, tests)
    commit(force = false) {
      const now = performance.now(), wait = (view.xrActive ? UPLOAD_MS_XR : UPLOAD_MS) - (now - lastUpload);
      const tail = Math.floor(Math.max(0, received - 1) / BATCH);
      let deferred = false, uploaded = false;
      for (const b of batches) {
        if (!b.dirty) continue;
        if (!force && b.k === tail && b.count < BATCH && wait > 0) { deferred = true; continue; }
        const s = b.k * BATCH, n = b.count;
        b.pd.getPoints().setData(positions.subarray(3 * s, 3 * (s + n)), 3);
        b.pd.getVerts().setData(verts.subarray(0, 2 * n));
        b.pd.getPointData().setScalars(rgb
          ? vtkDataArray.newInstance({ name: 'rgb', values: rgb.subarray(3 * s, 3 * (s + n)), numberOfComponents: 3 })
          : vtkDataArray.newInstance({ name: 'c', values: scalars.subarray(s, s + n), numberOfComponents: 1 }));
        b.pd.modified();
        b.dirty = false; uploaded = true;
      }
      if (uploaded) lastUpload = now;
      if (deferred && !uploadTimer) uploadTimer = setTimeout(() => { uploadTimer = null; view.commit(); }, Math.max(10, wait));
      if (uploaded || force) render();
    },

    // real colours from three 0-255 arrays (null = back to the colour map)
    setTrueColor(r, g, b) {
      rgbSrc = r ? [r, g, b] : null;
      if (rgbSrc) {
        rgb = new Uint8Array(scalars.length * 3);
        for (let k = 0; k < received; k++) { const i = arrival[k]; rgb[3 * k] = r[i]; rgb[3 * k + 1] = g[i]; rgb[3 * k + 2] = b[i]; }
      } else rgb = null;
      batches.forEach(bt => { if (rgbSrc) bt.mapper.setColorModeToDirectScalars(); else bt.mapper.setColorModeToDefault(); bt.dirty = true; });
      view.commit(true);
    },
    get trueColor() { return !!rgbSrc; },

    // recolour every received point from a dataset attribute
    recolor(values, lo, hi) {
      if (rgbSrc) view.setTrueColor(null);
      for (let r = 0; r < received; r++) scalars[r] = values[arrival[r]];
      range = [lo, hi > lo ? hi : lo + 1e-6];
      setRange(...range);
      batches.forEach(b => { b.mapper.setScalarRange(...range); b.dirty = true; });
      view.commit(true);
    },

    setPointSize(px) {
      pointSize = px;
      batches.forEach(b => b.actor.getProperty().setPointSize(px));
      render();
    },

    resetCamera() {
      const cam = renderer.getActiveCamera();
      cam.setFocalPoint(0, 0, 0); cam.setPosition(0, -1, 0.35); cam.setViewUp(0, 0, 1);
      renderer.resetCamera(); renderWindow.render();
    },

    camera() {
      const c = renderer.getActiveCamera();
      const [w, h] = apiView.getSize();
      // in VR the headset pose sets position/focal/up; a Quest eye sees about 90 degrees, square
      if (view.xrActive) return { position: c.getPosition(), focal: c.getFocalPoint(), up: c.getViewUp(), fov: 90, aspect: 1 };
      return { position: c.getPosition(), focal: c.getFocalPoint(), up: c.getViewUp(), fov: c.getViewAngle(), aspect: w / Math.max(1, h) };
    },

    setCamera({ position, focal, up }) {
      const c = renderer.getActiveCamera();
      c.setPosition(...position); c.setFocalPoint(...focal); c.setViewUp(...up);
      renderer.resetCameraClippingRange();
    },

    // extra overlay actors (highlights, boxes); returns a handle with update()
    overlayPoints(color, size) {
      const pd = vtkPolyData.newInstance();
      const mapper = vtkMapper.newInstance({ scalarVisibility: false });
      mapper.setInputData(pd);
      const actor = vtkActor.newInstance();
      actor.setMapper(mapper);
      actor.getProperty().setColor(...color);
      actor.getProperty().setPointSize(size);
      actor.setVisibility(false);
      renderer.addActor(actor); own.add(actor);
      return {
        set(xyz) {
          const n = xyz.length / 3;
          const v = new Uint32Array(2 * n);
          for (let i = 0; i < n; i++) { v[2 * i] = 1; v[2 * i + 1] = i; }
          pd.getPoints().setData(xyz, 3); pd.getVerts().setData(v); pd.modified();
          actor.setVisibility(n > 0);
        },
        setSize(s) { actor.getProperty().setPointSize(s); },
        hide() { actor.setVisibility(false); },
      };
    },

    overlayBoxes(color) {
      const pd = vtkPolyData.newInstance();
      const mapper = vtkMapper.newInstance({ scalarVisibility: false });
      mapper.setInputData(pd);
      const actor = vtkActor.newInstance({ pickable: false });
      actor.setMapper(mapper);
      actor.getProperty().setColor(...color);
      actor.setVisibility(false);
      renderer.addActor(actor); own.add(actor);
      const E = [[0, 1], [1, 3], [3, 2], [2, 0], [4, 5], [5, 7], [7, 6], [6, 4], [0, 4], [1, 5], [2, 6], [3, 7]];
      return {
        set(boxes) { // [[minx,miny,minz,maxx,maxy,maxz], ...]
          const pts = new Float32Array(boxes.length * 24), lines = new Uint32Array(boxes.length * 36);
          boxes.forEach((b, i) => {
            for (let c = 0; c < 8; c++) {
              pts[i * 24 + c * 3] = c & 1 ? b[3] : b[0]; pts[i * 24 + c * 3 + 1] = c & 2 ? b[4] : b[1]; pts[i * 24 + c * 3 + 2] = c & 4 ? b[5] : b[2];
            }
            E.forEach(([a, c], e) => { lines[i * 36 + e * 3] = 2; lines[i * 36 + e * 3 + 1] = i * 8 + a; lines[i * 36 + e * 3 + 2] = i * 8 + c; });
          });
          pd.getPoints().setData(pts, 3); pd.getLines().setData(lines); pd.modified();
          actor.setVisibility(boxes.length > 0);
        },
        hide() { actor.setVisibility(false); },
      };
    },
  };
  return view;
}
