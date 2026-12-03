// VPCA Viewer: wires the reader, the WebAssembly engine, the renderer, the AI
// ranker, the loader, selection and flags into one interface.
import { createQuality } from './render/quality.js';
import { readFeatureFlags, flagsToQuery, DEFAULTS, DESCRIPTIONS, PF, ZF } from './flags.js';
import { partitionDataset, isFeatureName } from './compute/engine.js';
import { createView } from './render/view.js';
import { createXR, xrSupport } from './render/xr.js';
import { createVRMenu } from './render/vrmenu.js';
import { createRanker } from './ai/ranker.js';
import { createLoader } from './loader/loader.js';
import { METHODS } from './loader/methods.js';
import { createSelection } from './select/selection.js';
import { createFlags, projectJSON } from './project.js';
import { openStream, quantileOf, zoneShareBeyond } from './stream/source.js';

const $ = (id) => document.getElementById(id);
const flags = readFeatureFlags();
const desktop = window.vpcaDesktop || null;
const fmt = (n) => Number(n).toLocaleString();
const mb = (b) => `${(b / 1e6).toFixed(1)} MB`;
const logLines = [];
const log = (event, data = {}) => logLines.push(JSON.stringify({ t: Math.round(performance.now()), event, ...data }));

// ------------------------------------------------------------------ status --
const status = { renderer: '…', threads: '…', ai: '…', isolated: self.crossOriginIsolated };
function chip(label, value, cls = '') { return `<span class="chip ${cls}">${label} <b>${value}</b></span>`; }
function drawStatus() {
  $('statusbar').innerHTML = [
    chip('Renderer', status.vr ? 'WebGL (VR)' : status.renderer, status.renderer === 'WebGPU' || status.vr ? 'good' : 'warn'),
    chip('WASM', status.threads, /thread/.test(status.threads) ? 'good' : 'warn'),
    chip('AI', status.ai, status.ai === 'WebGPU' ? 'good' : status.ai === 'off' ? '' : 'warn'),
    status.render ? chip('Draw', status.render) : '',
    status.vr ? chip('VR', 'in headset', 'good') : status.vrState ? chip('VR', status.vrState, status.vrState === 'headset found' ? 'good' : 'warn') : '',
  ].join('');
}

// ---------------------------------------------------------------- settings --
const SETTINGS_SHOWN = ['threads'];   // the other flags keep their defaults (address / command line still work, e.g. ?renderer=webgl)
function buildSettings() {
  const rows = SETTINGS_SHOWN.map((k) => {
    const v = flags[k];
    const choices = { renderer: ['webgpu', 'webgl'], ai: ['webgpu', 'wasm', 'off'], partition: ['kdtree', 'grid'], method: Object.keys(METHODS) }[k];
    const input = choices
      ? `<select data-flag="${k}">${choices.map(c => `<option ${c === String(v) ? 'selected' : ''}>${c}</option>`).join('')}</select>`
      : `<input data-flag="${k}" type="number" value="${v}" />`;
    return `<label>${k} <span style="opacity:.7">— ${DESCRIPTIONS[k]}</span></label>${input}`;
  });
  $('settings').innerHTML = rows.join('');
}
$('applySettings').onclick = () => {
  const next = { ...flags };
  document.querySelectorAll('[data-flag]').forEach((el) => { next[el.dataset.flag] = typeof DEFAULTS[el.dataset.flag] === 'number' ? Number(el.value) : el.value; });
  if (desktop && desktop.setFlags) desktop.setFlags(next);
  const q = flagsToQuery(next);
  location.search = q ? `?${q}` : '';
};

// -------------------------------------------------------------------- app ---
let view, ranker = null;
let D = null;          // current dataset: {name, n, positions, arrays, info}
let Z = null;          // zones (partition result)
let loader = null, selection = null, userFlags = null;
const sel = { selectedZones: new Uint8Array(0), flaggedZones: new Uint8Array(0), goalShare: null, selectedPoints: 0 };
let goal = null;       // {array, dir, pct, threshold, points}
let colorIndex = 0, trueColor = false, timer = null, running = false, busy = false, lastStats = null;
let streamSrc = null, streamRef = null, refLoading = false;   // zone streaming: the source, and every point once (quality reference)
let goalRule = null;   // stream mode: marks arriving points that match the goal
const sampleInfo = new Map();
let mode = 'rotate';
let xr = null;

async function boot() {
  buildSettings();
  $('zoneSize').value = flags.zoneSize; $('partition').value = flags.partition;
  $('bandwidth').value = flags.bandwidth; $('chunk').value = flags.chunk;
  $('pointSize').value = flags.pointSize; $('psVal').textContent = flags.pointSize;
  $('method').innerHTML = Object.entries(METHODS).map(([k, v]) => `<option value="${k}" ${k === flags.method ? 'selected' : ''}>${v}</option>`).join('');

  view = await createView($('view'), flags.renderer === 'webgpu');
  status.renderer = view.api;
  if (view.note) $('fileInfo').innerHTML = `<span class="err">${view.note}</span>\nOr drag a .vtp file onto the view.`;
  $('psNote').textContent = view.api === 'WebGPU' ? '(WebGPU draws 1-pixel points)' : '';
  status.threads = self.crossOriginIsolated && flags.threads > 1 ? `${flags.threads} threads` : 'single thread';
  drawStatus();

  createRanker(flags.ai, () => {}).then((r) => {
    ranker = r;
    status.ai = r ? (r.backend === 'webgpu' ? 'WebGPU' : 'WASM (CPU)') : 'off';
    if (r && r.note) console.warn('AI:', r.note);
    drawStatus();
  }).catch((e) => { status.ai = 'failed'; console.error(e); drawStatus(); });

  xr = createXR(view);
  vrMenu = makeVRMenu();
  setupVR();
  listSamples();
  log('boot', { flags, renderer: view.api, isolated: self.crossOriginIsolated, ua: navigator.userAgent });
}

// ---------------------------------------------------------------- loading ---
async function listSamples() {
  try {
    const list = desktop ? await desktop.listSamples() : await (await fetch('samples/index.json')).json();
    sampleInfo.clear(); for (const s of list) sampleInfo.set(s.name, s);
    const streams = (s) => s.stream && flags.stream !== 'off';
    $('sampleList').innerHTML = '<option value="">Samples…</option>' + list.map(s => `<option value="${s.name}">${s.name} (${mb(s.size)}${streams(s) ? ', streams by zone' : ''})</option>`).join('');
  } catch { /* no samples folder */ }
}

$('openFile').onclick = async () => {
  if (desktop) { const f = await desktop.openFile(); if (f) openBuffer(f.name, f.buffer); }
  else $('fileInput').click();
};
$('fileInput').onchange = async (e) => { const f = e.target.files[0]; if (f) openBuffer(f.name, await f.arrayBuffer()); e.target.value = ''; };
$('loadSample').onclick = async () => {
  const name = $('sampleList').value;
  if (!name) return;
  const info = sampleInfo.get(name);
  if (info && info.stream && flags.stream !== 'off') { await loadDensityTable(name); return openStreamed(name); }
  $('fileInfo').textContent = `Loading sample ${name}…`;
  const buf = desktop ? await desktop.readSample(name) : await download(`samples/${encodeURIComponent(name)}`, name);
  await loadDensityTable(name);
  openBuffer(name, buf);
};
// a dataset's own distance-density table (calibrated like ViVo, per dataset), if one sits next to it
async function loadDensityTable(name) {
  flags.densityTable = null;
  const json = name.replace(/\.vtp$/i, '') + '.density.json';
  try {
    let text;
    if (desktop) text = new TextDecoder().decode(await desktop.readSample(json));
    else { const r = await fetch(`samples/${encodeURIComponent(json)}`); if (!r.ok) return; text = await r.text(); }
    const t = JSON.parse(text);
    if (Array.isArray(t.table) && t.table.length) { flags.densityTable = t.table; log('density_table', { file: json, threshold: t.threshold, table: t.table }); }
  } catch { /* no table: the default (Waldeck) table is used */ }
}

// download with a progress line (the Quest reads the file over USB or Wi-Fi)
async function download(url, name) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const total = Number(res.headers.get('content-length')) || 0;
  if (!res.body || !total) return res.arrayBuffer();
  const out = new Uint8Array(total), rd = res.body.getReader();
  let got = 0, shown = 0;
  for (;;) {
    const { done, value } = await rd.read();
    if (done) break;
    out.set(value, got); got += value.length;
    if (got - shown > total / 50) { shown = got; $('fileInfo').textContent = `Downloading ${name}: ${mb(got)} of ${mb(total)}`; }
  }
  return out.buffer;
}
const stage = $('stage');
stage.addEventListener('dragover', (e) => { e.preventDefault(); });
stage.addEventListener('drop', async (e) => { e.preventDefault(); const f = e.dataTransfer.files[0]; if (f) openBuffer(f.name, await f.arrayBuffer()); });

// a new file: clear everything that described the previous one
function clearPanels() {
  stopLive();
  ['zoneInfo', 'loadInfo', 'selInfo', 'flagList', 'stateFlags'].forEach(id => { $(id).textContent = ''; });
  $('goalInfo').textContent = 'No goal: the AI ranks by view, selection and flags only.';
  ['repartition', 'start', 'pause', 'reset', 'setGoal', 'clearGoal', 'selectRange', 'clearSel', 'addFlag', 'saveProject', 'openProject', 'measureQuality'].forEach(id => { $(id).disabled = true; });
  $('qualityInfo').textContent = '';
  if (loader) { loader.dispose(); view.reset(1); view.commit(true); }   // the previous file leaves the view
  view.hidePreview();
  streamSrc = null; streamRef = null; goalRule = null; rangeCache = { k: -1, lo: 0, hi: 1 };
}

// attribute pickers for the open dataset
function setupPickers() {
  const opts = D.arrays.map((a, k) => `<option value="${k}">${a.name}</option>`).join('');
  D.rgb = findRGB(D.arrays);
  $('colorBy').innerHTML = (D.rgb ? `<option value="rgb">Real colour (${D.rgb.name})</option>` : '') + opts; $('rangeAttr').innerHTML = opts;
  $('goalAttr').innerHTML = D.arrays.map((a, k) => isFeatureName(a.name) ? `<option value="${k}">${a.name}</option>` : '').join('');
  colorIndex = Math.max(0, D.arrays.findIndex(a => isFeatureName(a.name)));
  trueColor = !!D.rgb;
  $('colorBy').value = trueColor ? 'rgb' : colorIndex;
}

// Zone streaming: a sample prepared with tools/prepare_stream.mjs. Only the zone
// index is downloaded now; the points come zone by zone as the view needs them.
async function openStreamed(name) {
  clearPanels();
  $('fileInfo').textContent = `Streaming ${name}…`;
  const t0 = performance.now();
  let st;
  try { st = await openStream(name, { onProgress: (m) => { $('fileInfo').textContent = m; } }); }
  catch (e) { $('fileInfo').innerHTML = `<span class="err">Could not stream ${name}: ${e.message}</span>`; return; }
  D = st.D; streamSrc = st.source;
  if (Z) Z.engine.dispose();
  Z = st.Z;
  const ms = performance.now() - t0;
  $('fileInfo').innerHTML = `<b>${name}</b>: ${fmt(D.n)} points, ${D.arrays.length} arrays · <b>streamed by zone</b>\n` +
    `Index ${mb(Z.timings.indexBytes)} in ${ms.toFixed(0)} ms; the ${mb(D.n * st.meta.bytesPerPoint)} of points come only as needed.`;
  $('dropHint').style.display = 'none';
  log('file_streamed', { name, points: D.n, arrays: D.arrays.map(a => a.name), indexBytes: Z.timings.indexBytes, ms });
  setupPickers();
  setupZones();
}

async function openBuffer(name, buffer) {
  clearPanels();
  $('fileInfo').textContent = `Reading ${name} (${mb(buffer.byteLength)})…`;
  const t0 = performance.now();
  try {
    D = await new Promise((res, rej) => {
      const w = new Worker(new URL('./vtp/reader.worker.js', import.meta.url), { type: 'module' });
      w.onmessage = (ev) => {
        if (ev.data.type === 'progress') $('fileInfo').textContent = ev.data.message;
        else if (ev.data.type === 'preview') showPreview(ev.data.xyz, t0);
        else { w.terminate(); ev.data.type === 'done' ? res(ev.data.result) : rej(new Error(ev.data.message)); }
      };
      w.onerror = (e) => { w.terminate(); rej(new Error(e.message)); };
      w.postMessage({ buffer, maxPoints: flags.maxPoints }, [buffer]);
    });
  } catch (e) {
    $('fileInfo').innerHTML = `<span class="err">Could not read ${name}: ${e.message}</span>`;
    return;
  }
  D.name = name;
  const readMs = performance.now() - t0;
  const i = D.info;
  $('fileInfo').innerHTML = `<b>${name}</b>: ${fmt(D.n)} points, ${D.arrays.length} arrays (read in ${readMs.toFixed(0)} ms)` +
    (i.droppedPoints ? `\n${fmt(i.droppedPoints)} points with invalid coordinates were dropped` : '') +
    (i.subsampled ? `\nSubsampled from ${fmt(i.pointsInFile)} points (maxPoints flag)` : '');
  $('dropHint').style.display = 'none';
  log('file_loaded', { name, points: D.n, arrays: D.arrays.map(a => a.name), readMs, info: D.info });

  setupPickers();
  await divide();
}

// an even sample of the positions, drawn while the rest of the file is read and
// divided; it gives way to the real points once adaptive loading has caught up
let previewCount = 0, previewShownAt = null;
function showPreview(xyz, t0) {
  const b = view.setPreview(xyz);
  previewCount = xyz.length / 3; previewShownAt = performance.now() - t0;
  $('dropHint').style.display = 'none';
  if (!xr || !xr.active) {
    const r = view.renderer, c = r.getActiveCamera(), ctr = [(b[0] + b[1]) / 2, (b[2] + b[3]) / 2, (b[4] + b[5]) / 2];
    const d = Math.hypot(b[1] - b[0], b[3] - b[2], b[5] - b[4]);
    c.setFocalPoint(...ctr); c.setPosition(ctr[0], ctr[1] - d, ctr[2] + 0.35 * d); c.setViewUp(0, 0, 1);
    r.resetCamera(b);
  } else xr.replace({ bmin: [b[0], b[2], b[4]], bmax: [b[1], b[3], b[5]] });
  view.render();
  log('preview', { points: previewCount, ms: previewShownAt });
}

async function divide() {
  if (!D) return;
  stopLive();
  if (D.stream) { setupZones(); return; }   // streamed: the zones were made once on the server
  if (Z) Z.engine.dispose();
  flags.zoneSize = Number($('zoneSize').value) || DEFAULTS.zoneSize;
  flags.partition = $('partition').value;
  const featureArrays = D.arrays.filter(a => isFeatureName(a.name));
  $('zoneInfo').textContent = 'Dividing into zones…';
  try {
    Z = await partitionDataset({
      positions: D.positions, featureArrays, zoneSize: flags.zoneSize, mode: flags.partition, threads: flags.threads,
      env: {
        sharedOK: self.crossOriginIsolated,
        loadWasm: async (n) => (await fetch(new URL(`wasm/${n}`, document.baseURI))).arrayBuffer(),
        makeWorker: () => new Worker(new URL('./compute/pool.worker.js', import.meta.url), { type: 'module' }),
      },
      onProgress: (m) => { $('zoneInfo').textContent = m; },
    });
  } catch (e) {
    $('zoneInfo').innerHTML = `<span class="err">${e.message}</span>`;
    return;
  }
  setupZones();
}

// everything that works on the zones (same for a file read whole and a stream)
function setupZones() {
  const t = Z.timings;
  if (Z.stream) {
    $('zoneInfo').innerHTML = `Zones made once on the server: ${fmt(Z.L)} zones of ${fmt(Z.minSize)}–${fmt(Z.maxSize)} points\n` +
      `Features from ${Z.A} arrays: ${Z.featureNames.join(', ') || 'none'}`;
  } else {
    status.threads = t.mode === 'threads' ? `${t.threads} threads` : 'single thread';
    drawStatus();
    $('zoneInfo').innerHTML =
      `WebAssembly on ${t.mode === 'threads' ? `${t.threads} threads` : '1 thread'}: split ${t.split.toFixed(0)} ms, order ${t.order.toFixed(0)} ms, stats ${t.stats.toFixed(0)} ms\n` +
      `Features from ${Z.A} arrays: ${Z.featureNames.join(', ') || 'none'}`;
  }
  log('partition', { mode: Z.mode, zones: Z.L, minSize: Z.minSize, maxSize: Z.maxSize, timings: t });
  if (loader) loader.dispose();

  sel.selectedZones = new Uint8Array(Z.L); sel.flaggedZones = new Uint8Array(Z.L); sel.goalShare = null; sel.selectedPoints = 0; sel.goalPoints = null;
  goal = null; goalRule = null;
  const dataset = {
    arrays: D.arrays,
    colorValues: () => D.arrays[colorIndex].data,
    // ground truth for "rare recall": an array named "label" if the file has one
    get label() { const a = D.arrays.find(x => /^label$/i.test(x.name)); return a ? a.data : null; },
  };
  loader = createLoader({ Z, view, flags, dataset, sel, log, source: D.stream ? streamSrc : null });
  selection = createSelection({ Z, view, loader, sel, dataset, onChange: updateSelectionInfo });
  // stream mode: points that arrive later are checked against a value range and the goal
  sel.onArrive = D.stream ? (idx, c) => { selection.arrive(idx, c); if (goalRule) goalRule(idx, c); } : null;
  userFlags = createFlags({ Z, sel });
  focusedFlag = null;
  applyColor(false);
  if (!view.hasPreview) fitView();            // with a preview on screen, keep the camera the user may already have turned
  if (xr && xr.active) xr.replace({ bmin: Z.bmin, bmax: Z.bmax });   // a file opened from the VR menu: place it in the room
  ['repartition', 'start', 'reset', 'setGoal', 'clearGoal', 'selectRange', 'clearSel', 'addFlag', 'saveProject', 'openProject', 'saveLog'].forEach(id => { $(id).disabled = false; });
  $('repartition').disabled = !!D.stream;   // streamed zones are fixed by the server
  $('pause').disabled = true;
  $('goalInfo').textContent = 'No goal: the AI ranks by view, selection and flags only.';
  renderFlagList(); updateSelectionInfo(); updateLoadInfo(null);
  if ($('showBoxes').checked) selection.showAllBoxes(true);
  $('measureQuality').disabled = false; $('qualityInfo').textContent = '';
  quality = createQuality({ Z, view });
  // keep drawing: adaptive loading starts by itself (in VR only when "Start loading when VR starts" is on)
  if (!(xr && xr.active) || $('vrAutoStart').checked) setTimeout(() => { if (!running) $('start').click(); }, 0);
}
let quality = null;
function measureQuality(reason = 'button') {
  if (!quality || !D) return null;
  if (D.stream && !streamRef) {
    // streamed: the picture of ALL points needs every point once; fetched only when asked for
    if (reason === 'button' || reason === 'api') fetchReference(reason);
    return null;
  }
  // compare the pictures in the colours the view shows (real colours or the colour map)
  const rgb = trueColor && D.rgb ? [D.rgb.r, D.rgb.g, D.rgb.b] : null;
  const q = D.stream
    ? quality(D.arrays[colorIndex].data, { refPositions: streamRef.positions, refValues: streamRef.arrays[colorIndex].data, rgb, refRgb: rgb ? refRGB() : null })
    : quality(D.arrays[colorIndex].data, { rgb });
  const ps = Number.isFinite(q.psnr) ? `${q.psnr.toFixed(1)} dB` : '∞ (identical)';
  $('qualityInfo').innerHTML = `Image vs all points: SSIM <b>${q.ssim.toFixed(3)}</b> · PSNR <b>${ps}</b> (${fmt(view.received)} of ${fmt(Z.N)} points drawn, ${q.ms.toFixed(0)} ms)`;
  log('quality', { reason, ssim: q.ssim, psnr: Number.isFinite(q.psnr) ? q.psnr : null, drawn: view.received, ms: q.ms, W: q.W, H: q.H });
  return q;
}
$('measureQuality').onclick = () => measureQuality('button');
// real colours of the stream's reference copy (every point), made once
function refRGB() {
  if (streamRef.rgb) return streamRef.rgb;
  const by = new Map(streamRef.arrays.map(a => [a.name, a.data]));
  const keys = D.rgb.name.includes('/') ? ['red', 'green', 'blue'] : ['_x', '_y', '_z'].map(x => D.rgb.name + x);
  let mx = 0; for (const k of keys) mx = Math.max(mx, D.arrays.find(a => a.name === k).meta.max97);
  const scale = mx <= 1.0001 ? 255 : mx <= 255.5 ? 1 : 255 / 65535;
  streamRef.rgb = keys.map(k => { const s = by.get(k), u = new Uint8Array(s.length); for (let i = 0; i < s.length; i++) u[i] = Math.max(0, Math.min(255, Math.round(s[i] * scale))); return u; });
  return streamRef.rgb;
}
async function fetchReference(reason) {
  if (refLoading || !streamSrc) return;
  refLoading = true;
  const src = streamSrc;
  try {
    const ref = await src.fetchAll((d, t) => { $('qualityInfo').textContent = `The measure compares with every point: downloading them once (${mb(d)} of ${mb(t)})…`; });
    if (src === streamSrc) { streamRef = ref; measureQuality(reason); }
  } catch (e) { $('qualityInfo').innerHTML = `<span class="err">${e.message}</span>`; }
  refLoading = false;
}

function fitView() {
  const r = view.renderer, c = r.getActiveCamera();
  const ctr = [0, 1, 2].map(a => (Z.bmin[a] + Z.bmax[a]) / 2);
  c.setFocalPoint(...ctr); c.setPosition(ctr[0], ctr[1] - Z.diag, ctr[2] + 0.35 * Z.diag); c.setViewUp(0, 0, 1);
  r.resetCamera([Z.bmin[0], Z.bmax[0], Z.bmin[1], Z.bmax[1], Z.bmin[2], Z.bmax[2]]);
  view.renderWindow.render();
}

// -------------------------------------------------------------------- VR ---
// Easiest: open the app in the Quest Browser on the headset (USB: `npm run dev`
// + `npm run quest:usb`, then http://localhost:5173; Wi-Fi: `npm run dev:https`,
// then https://<laptop-ip>:5173). Chrome/Edge on the PC with Quest Link also works.
// Enter VR switches the drawing to WebGL by itself and back on exit; "Switch to
// WebGL (reload)" runs the whole page on WebGL instead (lighter on the Quest).
// The headset pose then drives the loader's camera.
const inQuest = /OculusBrowser|Quest/i.test(navigator.userAgent);
let vrReady = false;
async function setupVR() {
  const info = (t) => { $('vrInfo').innerHTML = t; };
  vrReady = false;
  if (desktop) {
    status.vrState = 'use a browser'; drawStatus();
    info('The desktop window cannot drive a headset (Electron has no WebXR).\nFor VR open the app in the <b>Quest Browser</b> (see the README, section 5b).');
    $('enterVR').disabled = true; return;
  }
  const s = await xrSupport();
  if (s === 'no-webxr') {
    status.vrState = 'no WebXR';
    info(location.protocol === 'http:' && location.hostname !== 'localhost' && location.hostname !== '127.0.0.1'
      ? 'VR needs a secure page: open <b>http://localhost:5173</b> (USB, after <b>npm run quest:usb</b>) or <b>https://&lt;laptop-ip&gt;:5173</b> (Wi-Fi, after <b>npm run dev:https</b>).'
      : 'This browser has no WebXR. Use the Quest Browser on the headset, or Chrome/Edge on the PC with Quest Link.');
  } else if (s === 'no-headset') {
    status.vrState = 'no headset';
    info('No VR headset found. Easiest: open this page in the <b>Quest Browser</b> on the headset (README, section 5b). On the PC: start Quest Link first, then reload.');
  } else {
    vrReady = true; status.vrState = 'headset found';
    info(`Headset found${inQuest ? ' (Quest Browser)' : ''}. Open a file, then press Enter VR.\nIn VR: hold the right trigger to fly where the right controller points.`);
  }
  drawStatus();
}


$('enterVR').onclick = () => {
  if (desktop) return;
  if (!Z) { $('vrInfo').textContent = 'Open a file first (panel 1).'; return; }
  if (!vrReady || !xr) { setupVR(); return; }
  // requestSession must run inside this click, so no await before xr.enter
  xr.enter({ bmin: Z.bmin, bmax: Z.bmax, sizeM: Number($('vrSize').value), up: $('vrUp').value }, () => {
    vrMenu.stop();
    status.vr = null; status.renderer = view.api; drawStatus();
    $('exitVR').disabled = true; $('enterVR').disabled = false;
    fitView(); log('vr-exit');
  }).then(() => {
    vrMenu.start(xr.session);
    status.vr = 'on'; drawStatus();
    $('exitVR').disabled = false; $('enterVR').disabled = true;
    log('vr-enter', { size: $('vrSize').value, up: $('vrUp').value });
    if ($('vrAutoStart').checked && loader && !running) $('start').click();
  }).catch((e) => {
    const hint = e.name === 'NotSupportedError'
      ? ' This browser cannot reach the headset right now. Open the page in the <b>Quest Browser</b> on the headset, or start Quest Link before opening it on the PC.'
      : '';
    $('vrInfo').innerHTML = `<span class="err">Could not start VR: ${e.message}.</span>${hint}`; console.error(e);
  });
};
$('exitVR').onclick = () => xr && xr.exit();

// ------------------------------------------------------------ VR menu ---
// Everything the panels do, on a floating panel inside the headset. Each button
// drives the same page controls, so desktop and VR behave the same.
let vrPick = 'still', vrNote = '', vrFlagIdx = 0, vrSampleIdx = -1;
const fire = (id, type = 'change') => $(id).dispatchEvent(new Event(type));
function cycleSelect(id, step) {
  const s = $(id), n = s.options.length;
  if (!n) return;
  let i = s.selectedIndex;
  for (let k = 0; k < n; k++) { i = (i + step + n) % n; if (s.options[i].value !== '') break; }
  s.selectedIndex = i; fire(id);
}
function stepValue(id, list, dir) {
  const v = Number($(id).value);
  let i = list.findIndex(x => x >= v); if (i < 0) i = list.length - 1;
  if (dir > 0 && list.at(i) <= v) i = Math.min(list.length - 1, i + 1);
  if (dir < 0) i = Math.max(0, (list.at(i) >= v ? i : i + 1) - 1);
  $(id).value = list.at(i);
}
function restartIfRunning() { if (running) { stopLive(); $('start').click(); } }
const optText = (id) => { const s = $(id); return s.selectedIndex >= 0 ? s.options[s.selectedIndex].text : '–'; };
function flagBounds(zones) {
  const bx = zones.map(selection.zoneBox);
  return { bmin: [0, 1, 2].map(a => Math.min(...bx.map(q => q[a]))), bmax: [0, 1, 2].map(a => Math.max(...bx.map(q => q[a + 3]))) };
}
function vrStatusLine() {
  if (!Z) return 'Open a file (Open tab)';
  const s = lastStats;
  const load = s ? `${(100 * s.sharePoints).toFixed(0)} % loaded · in view ${(100 * s.viewLoaded).toFixed(0)} %${s.upToDate ? ' · up to date' : ''}` : (running ? 'loading…' : 'not loading');
  return vrNote ? `${load} · ${vrNote}` : load;
}
// one tab per web panel, same controls and the same live text
let vrPage = 'load', vrFlagPage = 0;
const VR_TABS = [['open', 'Open'], ['zones', 'Zones'], ['load', 'Loading'], ['goal', 'Goal'], ['select', 'Select'],
  ['flags', 'Flags'], ['view', 'View'], ['vr', 'VR'], ['settings', 'Settings']];
const txt = (id) => ($(id).textContent || '').trim();
const chipsText = () => [...document.querySelectorAll('#statusbar .chip')].map(c => c.textContent.trim()).join(' · ');
let rangeCache = { k: -1, lo: 0, hi: 1 };
function rangeOf(k) {
  if (rangeCache.k === k) return rangeCache;
  if (D.stream) { rangeCache = { k, lo: D.arrays[k].meta.min, hi: D.arrays[k].meta.max }; return rangeCache; }
  const d = D.arrays[k].data; let lo = Infinity, hi = -Infinity;
  for (let i = 0; i < d.length; i++) { if (d[i] < lo) lo = d[i]; if (d[i] > hi) hi = d[i]; }
  rangeCache = { k, lo, hi }; return rangeCache;
}
function nudgeRange(which, dir) {
  const k = Number($('rangeAttr').value); if (!Number.isFinite(k) || !D.arrays[k]) return;
  const { lo, hi } = rangeOf(k), step = (hi - lo) / 20 || 1;
  const id = which === 'lo' ? 'rangeLo' : 'rangeHi';
  const cur = $(id).value === '' ? (which === 'lo' ? lo : hi) : Number($(id).value);
  $(id).value = Number(Math.min(hi, Math.max(lo, cur + dir * step)).toPrecision(5));
}
const fmtNum = (v) => (v === '' || v === undefined) ? '–' : Number(v).toPrecision(4);
function vrRows() {
  vrMenu.setStatus(vrStatusLine());
  const has = !!Z, flagsList = userFlags ? userFlags.list : [];
  const samples = [...$('sampleList').options].filter(o => o.value);
  if (vrSampleIdx < 0 || vrSampleIdx >= samples.length) vrSampleIdx = Math.max(0, samples.findIndex(o => D && o.value === D.name));
  const sample = samples[vrSampleIdx];
  const tab = ([id, t]) => ({ text: t, on: vrPage === id, action: () => { vrPage = id; vrNote = ''; } });
  const rows = [
    { wide: true, small: true, items: VR_TABS.slice(0, 5).map(tab) },
    { wide: true, small: true, items: VR_TABS.slice(5).map(tab) },
    { gap: 8 },
  ];
  const push = (...r) => rows.push(...r);
  switch (vrPage) {
    case 'open':
      push({ label: 'File', items: [
        { text: '◀', disabled: samples.length < 2, action: () => { vrSampleIdx = (vrSampleIdx - 1 + samples.length) % samples.length; } },
        { text: sample ? sample.value : 'no samples', w: 3.4 },
        { text: '▶', disabled: samples.length < 2, action: () => { vrSampleIdx = (vrSampleIdx + 1) % samples.length; } },
        { text: 'Load', w: 1.1, disabled: !sample, action: () => { $('sampleList').value = sample.value; $('loadSample').click(); vrNote = `loading ${sample.value}`; } } ] },
      { info: txt('fileInfo') || 'No file open.' });
      break;
    case 'zones':
      push({ label: 'Zone size', items: [
        { text: '−', action: () => stepValue('zoneSize', [512, 1024, 2048, 4096, 8192, 16384], -1) },
        { text: `${$('zoneSize').value} points`, w: 2.2 },
        { text: '+', action: () => stepValue('zoneSize', [512, 1024, 2048, 4096, 8192, 16384], 1) } ] },
      { label: 'Partition', items: [
        { text: 'Equal (k-d tree)', w: 2, on: $('partition').value === 'kdtree', action: () => { $('partition').value = 'kdtree'; } },
        { text: 'Grid 8×8×8', w: 1.6, on: $('partition').value === 'grid', action: () => { $('partition').value = 'grid'; } } ] },
      { label: '', items: [
        { text: 'Divide again', w: 1.6, disabled: !has, action: () => { $('repartition').click(); vrNote = 'dividing…'; } },
        { text: 'Show zone boxes', w: 1.8, on: $('showBoxes').checked, disabled: !has, action: () => { $('showBoxes').checked = !$('showBoxes').checked; fire('showBoxes'); } } ] },
      { info: txt('zoneInfo') || 'Open a file first.' });
      break;
    case 'load':
      push({ label: 'Method', items: [
        { text: 'Random', on: $('method').value === 'random', action: () => { $('method').value = 'random'; restartIfRunning(); } },
        { text: 'AI', on: $('method').value === 'ai', action: () => { $('method').value = 'ai'; restartIfRunning(); } } ] },
      { label: 'Bandwidth', items: [
        { text: '−', action: () => { stepValue('bandwidth', [5, 10, 20, 50, 100, 200, 500], -1); restartIfRunning(); } },
        { text: `${$('bandwidth').value} Mbit/s`, w: 2.2 },
        { text: '+', action: () => { stepValue('bandwidth', [5, 10, 20, 50, 100, 200, 500], 1); restartIfRunning(); } } ] },
      { label: 'Chunk', items: [
        { text: '−', action: () => { stepValue('chunk', [128, 256, 512, 1024, 2048, 4096], -1); restartIfRunning(); } },
        { text: `${$('chunk').value} points`, w: 2.2 },
        { text: '+', action: () => { stepValue('chunk', [128, 256, 512, 1024, 2048, 4096], 1); restartIfRunning(); } } ] },
      { label: '', items: [
        { text: running ? 'Running' : 'Start', on: running, disabled: !has || running, action: () => $('start').click() },
        { text: 'Pause', disabled: !running, action: () => $('pause').click() },
        { text: 'Reset', disabled: !has, action: () => { $('reset').click(); vrNote = 'loading reset'; } },
        { text: 'Save log', disabled: $('saveLog').disabled, action: () => { $('saveLog').click(); vrNote = 'log saved to Downloads'; } } ] },
      { label: 'Quality', items: [
        { text: 'Measure image quality', w: 3, disabled: !has, action: () => { $('measureQuality').click(); vrNote = 'image quality measured'; } } ] },
      { info: [txt('loadInfo') || 'Open a file first.', txt('qualityInfo')].filter(Boolean).join('\n'), maxLines: 6 });
      break;
    case 'goal':
      push({ label: 'Attribute', items: [
        { text: '◀', disabled: !has, action: () => cycleSelect('goalAttr', -1) },
        { text: has ? optText('goalAttr') : '–', w: 3 },
        { text: '▶', disabled: !has, action: () => cycleSelect('goalAttr', 1) } ] },
      { label: 'Where', items: [
        { text: 'above', on: $('goalDir').value === 'above', action: () => { $('goalDir').value = 'above'; } },
        { text: 'below', on: $('goalDir').value === 'below', action: () => { $('goalDir').value = 'below'; } } ] },
      { label: 'Percentile', items: [
        { text: '−', action: () => { $('goalPct').value = Math.max(1, (Number($('goalPct').value) || 95) - 5); } },
        { text: `${$('goalPct').value || 95}th`, w: 2.2 },
        { text: '+', action: () => { $('goalPct').value = Math.min(99, (Number($('goalPct').value) || 95) + 5); } } ] },
      { label: '', items: [
        { text: 'Set goal', w: 1.4, disabled: !has, on: !!goal, action: () => $('setGoal').click() },
        { text: 'Clear goal', w: 1.4, disabled: !has || !goal, action: () => $('clearGoal').click() } ] },
      { info: txt('goalInfo') || 'No goal set.' });
      break;
    case 'select': {
      const k = Number($('rangeAttr').value);
      push({ label: 'Trigger does', items: [
        { text: 'Still', on: vrPick === 'still', action: () => { vrPick = 'still'; vrNote = 'data stays put'; } },
        { text: 'Fly', on: vrPick === 'fly', action: () => { vrPick = 'fly'; vrNote = 'hold trigger to fly'; } },
        { text: 'Point', on: vrPick === 'point', disabled: !has, action: () => { vrPick = 'point'; vrNote = 'aim at a point, pull trigger'; } },
        { text: 'Zone', on: vrPick === 'zone', disabled: !has, action: () => { vrPick = 'zone'; vrNote = 'aim at the data, pull trigger'; } } ] },
      { label: '', items: [
        { text: 'Add to selection', w: 2, on: $('addSel').checked, action: () => { $('addSel').checked = !$('addSel').checked; } },
        { text: 'Clear selection', w: 2, disabled: !has, action: () => { $('clearSel').click(); vrNote = 'selection cleared'; } } ] },
      { label: 'Value range', items: [
        { text: '◀', disabled: !has, action: () => { cycleSelect('rangeAttr', -1); $('rangeLo').value = ''; $('rangeHi').value = ''; } },
        { text: has ? optText('rangeAttr') : '–', w: 3 },
        { text: '▶', disabled: !has, action: () => { cycleSelect('rangeAttr', 1); $('rangeLo').value = ''; $('rangeHi').value = ''; } } ] },
      { label: 'Min · max', items: [
        { text: '−', disabled: !has, action: () => nudgeRange('lo', -1) },
        { text: has ? fmtNum($('rangeLo').value === '' ? rangeOf(k).lo : $('rangeLo').value) : '–', w: 1.4 },
        { text: '+', disabled: !has, action: () => nudgeRange('lo', 1) },
        { text: '−', disabled: !has, action: () => nudgeRange('hi', -1) },
        { text: has ? fmtNum($('rangeHi').value === '' ? rangeOf(k).hi : $('rangeHi').value) : '–', w: 1.4 },
        { text: '+', disabled: !has, action: () => nudgeRange('hi', 1) } ] },
      { label: '', items: [
        { text: 'Select range', w: 2, disabled: !has, action: () => {
          const r = rangeOf(k);
          if ($('rangeLo').value === '') $('rangeLo').value = r.lo;
          if ($('rangeHi').value === '') $('rangeHi').value = r.hi;
          $('selectRange').click(); vrNote = 'range selected'; } } ] },
      { info: [txt('selInfo'), 'Selected zones load first and in full.'].filter(Boolean).join('\n'), maxLines: 5 });
      break;
    }
    case 'flags': {
      const per = 4, pages = Math.max(1, Math.ceil(flagsList.length / per));
      if (vrFlagPage >= pages) vrFlagPage = pages - 1;
      push({ label: '', items: [
        { text: 'Flag selected zones', w: 2.4, disabled: !has, action: () => {
          $('flagName').value = `Flag ${flagsList.length + 1}`; $('addFlag').click();
          vrNote = txt('stateFlags') ? 'select something first' : 'flag added'; vrFlagPage = Math.floor((userFlags.list.length - 1) / per); } },
        { text: 'Save project', w: 1.6, disabled: !has, action: () => { $('saveProject').click(); vrNote = 'project saved to Downloads'; } } ] });
      for (const f of flagsList.slice(vrFlagPage * per, vrFlagPage * per + per)) {
        push({ label: `⚑ ${f.name}`, items: [
          { text: `${f.zones.length} zone${f.zones.length > 1 ? 's' : ''}`, w: 1.3 },
          { text: 'Go to', w: 1.2, on: focusedFlag === f.id, action: () => {
            if (focusedFlag === f.id) { focusedFlag = null; selection.focus(null); renderFlagList(); xr.replace({ bmin: Z.bmin, bmax: Z.bmax }); vrNote = 'highlight off'; return; }
            focusedFlag = f.id; selection.focus(f.zones); renderFlagList(); xr.replace(flagBounds(f.zones)); vrNote = `at ${f.name}`; } },
          { text: '✕', w: 0.6, action: () => { const b = $('flagList').querySelector(`[data-del="${f.id}"]`); if (b) b.click(); vrNote = `${f.name} deleted`; } } ] });
      }
      if (pages > 1) push({ label: `Page ${vrFlagPage + 1} of ${pages}`, items: [
        { text: '◀', disabled: vrFlagPage === 0, action: () => { vrFlagPage--; } },
        { text: '▶', disabled: vrFlagPage >= pages - 1, action: () => { vrFlagPage++; } } ] });
      push({ info: flagsList.length ? (txt('stateFlags') || 'Go to zooms to a flag and highlights it; press again to go back.') : (txt('stateFlags') || 'No flags yet: select zones (Select tab), then flag them.'), maxLines: 3 });
      break;
    }
    case 'view':
      push({ label: 'Color by', items: [
        { text: '◀', disabled: !has, action: () => cycleSelect('colorBy', -1) },
        { text: has ? optText('colorBy') : '–', w: 3 },
        { text: '▶', disabled: !has, action: () => cycleSelect('colorBy', 1) } ] },
      { label: 'Point size', items: [
        { text: '−', action: () => { $('pointSize').value = Math.max(1, Number($('pointSize').value) - 1); fire('pointSize', 'input'); } },
        { text: `${$('pointSize').value} px`, w: 2.2 },
        { text: '+', action: () => { $('pointSize').value = Math.min(10, Number($('pointSize').value) + 1); fire('pointSize', 'input'); } } ] },
      { label: '', items: [
        { text: 'Reset view (whole data)', w: 2.6, disabled: !has, action: () => { xr.replace({ bmin: Z.bmin, bmax: Z.bmax }); vrNote = 'view reset'; } } ] },
      { info: txt('psNote') || 'Colour and point size apply in VR as on the page.', maxLines: 3 });
      break;
    case 'vr':
      push({ label: 'Size in VR', items: [['0.6', '0.6 m'], ['2.5', '2.5 m'], ['8', '8 m']].map(([v, t]) => ({ text: t, on: $('vrSize').value === v, action: () => { $('vrSize').value = v; fire('vrSize'); } })) },
      { label: 'Up axis', items: ['z', 'y', 'x'].map(v => ({ text: v.toUpperCase(), on: $('vrUp').value === v, action: () => { $('vrUp').value = v; fire('vrUp'); } })) },
      { label: '', items: [
        { text: 'Start loading on enter', w: 2.4, on: $('vrAutoStart').checked, action: () => { $('vrAutoStart').checked = !$('vrAutoStart').checked; } },
        { text: 'Exit VR', w: 1.3, action: () => xr.exit() } ] },
      { info: txt('vrInfo'), maxLines: 4 });
      break;
    case 'settings': {
      const tEl = document.querySelector('[data-flag="threads"]');
      push({ label: 'Threads', items: [
        { text: '−', action: () => { if (tEl) tEl.value = Math.max(0, Number(tEl.value) - 1); } },
        { text: tEl ? (Number(tEl.value) === 0 ? 'all cores' : `${tEl.value}`) : '–', w: 2.2 },
        { text: '+', action: () => { if (tEl) tEl.value = Math.min(8, Number(tEl.value) + 1); } } ] },
      { label: '', items: [
        { text: 'Apply and reload (leaves VR)', w: 3, action: () => { xr.exit(); setTimeout(() => $('applySettings').click(), 300); } } ] },
      { info: chipsText(), maxLines: 3 });
      break;
    }
  }
  return rows;
}
let vrMenu = null;
const makeVRMenu = () => createVRMenu({
  view,
  rows: vrRows,
  pickMode: () => vrPick,
  onPick: (o, d) => {
    if (!selection) return;
    const r = selection.pickRay(o, d, vrPick, $('addSel').checked);
    vrNote = r ? `selected ${vrPick === 'zone' ? `zone ${r.zone}` : `point ${r.originalId}`}` : 'nothing under the ray';
    if (r) log('vr_pick', { mode: vrPick, index: r.index, zone: r.zone });
    updateSelectionInfo();
  },
  onRegion: (kind, o, dirs, up) => {
    if (!selection) return;
    const n = selection.regionRay(kind, o, dirs, up, $('addSel').checked);
    vrNote = n ? `${fmt(n)} points selected (${kind})` : `no loaded points inside the ${kind}`;
    log('vr_select', { mode: kind, points: n });
    updateSelectionInfo();
  },
});
$('vrSize').onchange = () => xr && xr.replace({ sizeM: Number($('vrSize').value) });
$('vrUp').onchange = () => xr && xr.replace({ up: $('vrUp').value });

// ---------------------------------------------------------- live loading ---
function stopLive() { if (timer) clearInterval(timer); timer = null; running = false; $('pause').disabled = true; $('start').disabled = !Z; }

// Adaptive loading keeps running: it loads what is in view (plus a band around
// the edges) in full and a sparse preview of the rest, then idles. When the
// camera (or the headset) turns, the newly visible zones are checked and
// whatever is missing is loaded. Pause stops following the view.
$('start').onclick = () => {
  if (!loader) return;
  flags.bandwidth = Number($('bandwidth').value) || flags.bandwidth;
  flags.chunk = Number($('chunk').value) || flags.chunk;
  running = true; $('start').disabled = true; $('pause').disabled = false;
  const method = $('method').value;
  log('start', { method, bandwidth: flags.bandwidth, chunk: flags.chunk, density: flags.density, preview: flags.preview, viewMargin: flags.viewMargin });
  let wasUpToDate = false;
  timer = setInterval(async () => {
    if (busy || !running) return;
    busy = true;
    const t0 = performance.now();
    lastStats = await loader.tick(method, view.camera(), { ranker });
    if (lastStats.delivered) {
      status.render = `${(performance.now() - t0).toFixed(0)} ms/step`;
      drawStatus();
      selection.refresh(false);
      log('step', { method, ...lastStats, ms: performance.now() - t0 });
    }
    if (view.hasPreview && (lastStats.upToDate || view.received >= previewCount)) { view.hidePreview(); view.render(); }
    if (lastStats.upToDate !== wasUpToDate) {
      log(lastStats.upToDate ? 'view_complete' : 'view_changed', { method, viewLoaded: lastStats.viewLoaded, sharePoints: lastStats.sharePoints });
      wasUpToDate = lastStats.upToDate;
      // like ViVo: how close is the picture to the one with all points? (on the laptop only: it takes a moment)
      if (lastStats.upToDate && !(xr && xr.active)) measureQuality('view_complete');
    }
    updateLoadInfo(lastStats);
    busy = false;
  }, flags.step);
};
$('pause').onclick = () => { stopLive(); log('pause'); };
$('reset').onclick = () => { stopLive(); loader.reset(); selection.refresh(false); updateLoadInfo(null); updateStateFlags(); log('reset'); };
$('repartition').onclick = divide;
$('showBoxes').onchange = (e) => selection && selection.showAllBoxes(e.target.checked);

function updateLoadInfo(st) {
  if (!loader) return;
  const s = loader.state;
  $('loadBar').value = st ? st.viewLoaded : 0;
  if (!st) { $('loadInfo').textContent = `Ready: loads what you see, nearer parts denser and far parts sparser (file: ${fmt(Z.N)} points).`; return; }
  // first view, distribution gap and AI timing are still written to the session log
  $('loadInfo').innerHTML = [
    `Points <b>${fmt(s.sentPts)}</b> of ${fmt(Z.N)} (${(100 * st.sharePoints).toFixed(1)}%), ${mb(s.sentBytes)} sent`,
    `In view: <b>${(100 * st.viewLoaded).toFixed(0)}%</b> loaded` + (st.upToDate ? ' · <b>up to date</b>' : ' · loading…') +
      (st.goalRecall !== null ? ` · goal recall ${(100 * st.goalRecall).toFixed(0)}%` : '') +
      (st.rareRecall !== null ? ` · rare recall ${(100 * st.rareRecall).toFixed(0)}%` : ''),
    ...(st.selectedLoaded !== null && st.selectedLoaded !== undefined ? [`Selected zones: <b>${(100 * st.selectedLoaded).toFixed(0)}%</b> loaded (they go first${sel.selectedZones && countZones(sel.selectedZones) <= 64 ? ', in full' : ''})`] : []),
    ...(st.streaming ? [`Streaming: ${mb(s.net.bytes)} fetched in ${fmt(s.net.requests)} requests` + (st.netMbps ? ` · about <b>${st.netMbps.toFixed(0)} Mbit/s</b>` : '') + (s.net.cacheHits ? ` · ${fmt(s.net.cacheHits)} points reused from memory` : '') + (s.net.errors ? ` · <span class="err">${s.net.errors} failed</span>` : '')] : []),
    ...(st.limit ? [`Kept ${fmt(st.held)} of at most ${fmt(st.limit)} points` + (st.evicted ? ` · ${fmt(st.evicted)} cut back from zones out of view` : '')] : []),
    ...(st.pointBudget && !st.limit ? [`Point budget ${fmt(st.pointBudget)} (keeps the headset smooth)` + (st.capped ? ' · <b>reached</b>: turn less or raise pointBudget in Settings' : '')] : []),
  ].join('\n');
}

$('saveLog').onclick = () => save(`vpca-log-${Date.now()}.jsonl`, logLines.join('\n'));

// -------------------------------------------------------------------- goal ---
$('setGoal').onclick = () => {
  const k = Number($('goalAttr').value), dir = $('goalDir').value, pct = Number($('goalPct').value) || 95;
  const d = D.arrays[k].data;
  if (D.stream) return setGoalStreamed(k, dir, pct);
  const sample = []; const step = Math.max(1, Math.floor(d.length / 200000));
  for (let i = 0; i < d.length; i += step) sample.push(d[i]);
  sample.sort((a, b) => a - b);
  const q = dir === 'above' ? pct / 100 : 1 - pct / 100;
  const thr = sample[Math.min(sample.length - 1, Math.floor(q * sample.length))];
  const share = new Float32Array(Z.L);
  let n = 0;
  for (let i = 0; i < Z.N; i++) {
    const hit = dir === 'above' ? d[i] > thr : d[i] < thr;
    if (hit) { Z.pointFlags[i] |= PF.GOAL; share[Z.zoneOf[i]]++; n++; } else Z.pointFlags[i] &= ~PF.GOAL;
  }
  for (let z = 0; z < Z.L; z++) share[z] /= Math.max(1, Z.offsets[z + 1] - Z.offsets[z]);
  sel.goalShare = share;
  goal = { array: D.arrays[k].name, dir, pct, threshold: thr, points: n };
  loader.recount();
  let zones = 0; for (let z = 0; z < Z.L; z++) if (share[z] > 0) zones++;
  $('goalInfo').innerHTML = `Goal: <b>${goal.array} ${dir} ${thr.toPrecision(5)}</b> (${dir === 'above' ? '' : 'bottom '}${pct}th percentile)\n${fmt(n)} points in ${fmt(zones)} zones match.`;
  log('goal', goal); updateStateFlags();
};
// stream mode: the threshold and each zone's share come from the zone index; points
// loaded now and arriving later are checked exactly
function setGoalStreamed(k, dir, pct) {
  const d = D.arrays[k].data, q = dir === 'above' ? pct / 100 : 1 - pct / 100;
  const thr = quantileOf(Z, k, q), hit = dir === 'above' ? (v) => v > thr : (v) => v < thr;
  const share = zoneShareBeyond(Z, k, thr, dir);
  let est = 0, zones = 0;
  for (let z = 0; z < Z.L; z++) { est += share[z] * (Z.offsets[z + 1] - Z.offsets[z]); if (share[z] > 0) zones++; }
  for (let i = 0; i < Z.N; i++) {
    if (!(Z.pointFlags[i] & PF.LOADED)) continue;
    if (hit(d[i])) Z.pointFlags[i] |= PF.GOAL; else Z.pointFlags[i] &= ~PF.GOAL;
  }
  goalRule = (idx, c) => { for (let j = 0; j < c; j++) { const i = idx[j]; if (hit(d[i])) Z.pointFlags[i] |= PF.GOAL; else Z.pointFlags[i] &= ~PF.GOAL; } };
  sel.goalShare = share; sel.goalPoints = Math.round(est);
  goal = { array: D.arrays[k].name, dir, pct, threshold: thr, points: Math.round(est), estimated: true };
  loader.recount();
  $('goalInfo').innerHTML = `Goal: <b>${goal.array} ${dir} ${thr.toPrecision(5)}</b> (${dir === 'above' ? '' : 'bottom '}${pct}th percentile)\n` +
    `About ${fmt(goal.points)} points in ${fmt(zones)} zones match (estimated from the zone index; checked exactly as points arrive).`;
  log('goal', goal); updateStateFlags();
}
$('clearGoal').onclick = () => {
  for (let i = 0; i < Z.N; i++) Z.pointFlags[i] &= ~PF.GOAL;
  sel.goalShare = null; sel.goalPoints = null; goal = null; goalRule = null; loader.recount();
  $('goalInfo').textContent = 'No goal: the AI ranks by view, selection and flags only.';
  log('goal_cleared'); updateStateFlags();
};

// --------------------------------------------------------------- selection ---
document.querySelectorAll('.modes button').forEach((b) => {
  b.onclick = () => {
    mode = b.dataset.mode;
    document.querySelectorAll('.modes button').forEach(x => x.classList.toggle('on', x === b));
    $('view').style.cursor = mode === 'rotate' ? '' : 'crosshair';
  };
});

const overlay = $('overlay');
const octx = overlay.getContext('2d');
function sizeOverlay() { const r = stage.getBoundingClientRect(); overlay.width = r.width; overlay.height = r.height; }
window.addEventListener('resize', sizeOverlay); sizeOverlay();
const toView = (e) => {
  const r = view.canvas().getBoundingClientRect(), [W, H] = view.size();
  return [(e.clientX - r.left) * W / r.width, (e.clientY - r.top) * H / r.height];
};
const toOverlay = (e) => { const r = overlay.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
let drag = null;

$('view').addEventListener('pointerdown', (e) => {
  if (mode === 'rotate' || !selection || e.button !== 0) return;
  e.preventDefault(); e.stopImmediatePropagation();
  if (mode === 'point' || mode === 'zone') {
    const info = selection.click(...toView(e), mode, $('addSel').checked);
    if (!info) $('selInfo').textContent = 'No loaded point there. Click directly on a point.';
    else showPicked(info);
    log('select', { mode, point: info ? info.index : null });
    return;
  }
  drag = { mode, start: toView(e), o0: toOverlay(e), path: [toView(e)], opath: [toOverlay(e)] };
}, true);
window.addEventListener('pointermove', (e) => {
  if (!drag) return;
  drag.path.push(toView(e)); drag.opath.push(toOverlay(e));
  octx.clearRect(0, 0, overlay.width, overlay.height);
  octx.strokeStyle = '#ffd84d'; octx.lineWidth = 1.5; octx.setLineDash([5, 4]);
  if (drag.mode === 'box') { const [a, b] = drag.o0, [c, d] = toOverlay(e); octx.strokeRect(a, b, c - a, d - b); }
  else { octx.beginPath(); drag.opath.forEach(([x, y], k) => (k ? octx.lineTo(x, y) : octx.moveTo(x, y))); octx.closePath(); octx.stroke(); }
});
window.addEventListener('pointerup', (e) => {
  if (!drag) return;
  octx.clearRect(0, 0, overlay.width, overlay.height);
  const add = $('addSel').checked;
  const n = drag.mode === 'box' ? selection.rect(...drag.start, ...toView(e), add) : selection.lasso(drag.path, add);
  log('select', { mode: drag.mode, points: n });
  drag = null;
});

$('selectRange').onclick = () => {
  const lo = Number($('rangeLo').value), hi = Number($('rangeHi').value);
  if (!Number.isFinite(lo) || !Number.isFinite(hi) || $('rangeLo').value === '' || $('rangeHi').value === '') { $('selInfo').textContent = 'Enter a min and a max.'; return; }
  const n = selection.valueRange(Number($('rangeAttr').value), lo, hi, $('addSel').checked);
  log('select', { mode: 'range', array: D.arrays[Number($('rangeAttr').value)].name, lo, hi, points: n });
};
$('rangeAttr').onchange = () => {
  const { lo, hi } = rangeOf(Number($('rangeAttr').value));
  $('rangeLo').placeholder = `min ${lo.toPrecision(4)}`; $('rangeHi').placeholder = `max ${hi.toPrecision(4)}`;
};
$('clearSel').onclick = () => { selection.clear(); log('select_clear'); };

function showPicked(p) {
  const vals = p.values.slice(0, 8).map(([k, v]) => `${k} = ${Number(v).toPrecision(5)}`).join('\n');
  $('selInfo').innerHTML = `Point <b>${fmt(p.originalId)}</b> (${p.idSource}) in zone <b>${p.zone}</b>\n` +
    `Position ${p.position.map(v => v.toFixed(3)).join(', ')}\nZone: ${fmt(p.zoneLoaded)} of ${fmt(p.zoneSize)} points loaded\n${vals}`;
}
function countZones(arr) { let n = 0; for (const v of arr) if (v) n++; return n; }
function updateSelectionInfo() {
  // the selected-points count is no longer shown; picked-point details and messages still are
  if (!/^Point/.test($('selInfo').textContent)) $('selInfo').textContent = '';
}

// ------------------------------------------------------------------ flags ---
$('addFlag').onclick = () => {
  const zones = []; for (let z = 0; z < Z.L; z++) if (sel.selectedZones[z]) zones.push(z);
  if (!zones.length) { $('stateFlags').textContent = 'Select some points or zones first.'; return; }
  const f = userFlags.add($('flagName').value.trim(), zones);
  $('flagName').value = ''; $('stateFlags').textContent = '';
  log('flag_added', { id: f.id, name: f.name, zones: f.zones.length });
  selection.refresh(false); renderFlagList(); updateStateFlags();
};
let focusedFlag = null;   // id of the flag whose region is highlighted (Go to)
function renderFlagList() {
  $('flagList').innerHTML = userFlags.list.map(f => `<div class="flagitem"><span>⚑ <b>${f.name}</b> · ${f.zones.length} zone${f.zones.length > 1 ? 's' : ''}</span><button data-go="${f.id}" class="${f.id === focusedFlag ? 'on' : ''}" title="${f.id === focusedFlag ? 'Click again to remove the highlight' : 'Fly there and highlight it'}">Go to</button><button data-del="${f.id}">✕</button></div>`).join('');
  $('flagList').querySelectorAll('[data-del]').forEach(b => {
    b.onclick = () => {
      const id = Number(b.dataset.del);
      if (id === focusedFlag) { focusedFlag = null; selection.focus(null); }
      userFlags.remove(id); selection.refresh(false); renderFlagList();
    };
  });
  $('flagList').querySelectorAll('[data-go]').forEach(b => {
    b.onclick = () => {
      const id = Number(b.dataset.go);
      if (id === focusedFlag) {            // second click: remove the highlight
        focusedFlag = null; selection.focus(null); renderFlagList(); log('flag_highlight_off', { id });
        return;
      }
      const f = userFlags.list.find(x => x.id === id);
      focusedFlag = id;
      selection.focus(f.zones);            // highlight this flag's points and boxes
      const bx = f.zones.map(selection.zoneBox);
      const lo = [0, 1, 2].map(a => Math.min(...bx.map(q => q[a]))), hi = [0, 1, 2].map(a => Math.max(...bx.map(q => q[a + 3])));
      view.renderer.resetCamera([lo[0], hi[0], lo[1], hi[1], lo[2], hi[2]]); view.renderWindow.render();
      renderFlagList(); log('flag_goto', { id, name: f.name });
    };
  });
}
// state-flag counts are no longer displayed; the flags still steer loading and the AI
function updateStateFlags() {}
$('saveProject').onclick = () => save(`${(D.name || 'dataset').replace(/\.vtp$/i, '')}.vpca.json`, projectJSON({ fileName: D.name, flags, goal, userFlags: userFlags.list, Z }));
$('openProject').onclick = async () => {
  if (desktop) { const f = await desktop.openProject(); if (f) applyProject(f.text); }
  else $('projectInput').click();
};
$('projectInput').onchange = async (e) => { const f = e.target.files[0]; if (f) applyProject(await f.text()); e.target.value = ''; };
function applyProject(text) {
  const p = JSON.parse(text);
  if (p.points !== Z.N || p.zones !== Z.L) { $('stateFlags').innerHTML = `<span class="err">This project was saved for ${p.file} with ${fmt(p.points)} points and ${p.zones} zones; the open file differs.</span>`; return; }
  userFlags.load(p.userFlags || []);
  for (let i = 0; i < Z.N; i++) Z.pointFlags[i] &= ~PF.SELECTED;
  for (const i of p.selectedPoints || []) Z.pointFlags[i] |= PF.SELECTED;
  if (p.goal) {
    $('goalAttr').value = D.arrays.findIndex(a => a.name === p.goal.array); $('goalDir').value = p.goal.dir; $('goalPct').value = p.goal.pct; $('setGoal').click();
  }
  selection.refresh(); renderFlagList();
  log('project_opened', { file: p.file, flags: (p.userFlags || []).length });
}

async function save(name, text) {
  if (desktop) return desktop.saveFile(name, text);
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([text], { type: 'application/octet-stream' }));
  a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

// -------------------------------------------------------------------- view ---
// a colour array in the file (RGB, Colors, ...; split by the reader into _x/_y/_z),
// turned into three 0-255 byte arrays so the scan shows its real colours
function findRGB(arrays) {
  const by = new Map(arrays.map(a => [a.name, a.data]));
  const metaOf = new Map(arrays.map(a => [a.name, a.meta]));
  const bases = arrays.map(a => a.name.match(/^(.*)_x$/)).filter(Boolean).map(m => m[1])
    .filter(b => /^(rgba?|colou?rs?|diffuse_?colou?r|scalars_?rgb)$/i.test(b) || /rgb/i.test(b));
  const pairs = bases.length ? bases.map(b => [b, [`${b}_x`, `${b}_y`, `${b}_z`]])
    : (by.has('red') && by.has('green') && by.has('blue') ? [['red/green/blue', ['red', 'green', 'blue']]] : []);
  for (const [name, keys] of pairs) {
    if (!keys.every(k => by.has(k))) continue;
    const src = keys.map(k => by.get(k));
    let mx = 0;
    if (D && D.stream) for (const k of keys) mx = Math.max(mx, metaOf.get(k).max97);
    else for (const a of src) for (let i = 0; i < a.length; i += 97) if (a[i] > mx) mx = a[i];
    if (!(mx > 0)) continue;
    const scale = mx <= 1.0001 ? 255 : mx <= 255.5 ? 1 : 255 / 65535;
    if (D && D.stream && streamSrc) {
      // streamed: the colour bytes are filled as points arrive
      const out = src.map(a => new Uint8Array(a.length));
      streamSrc.onWrite = (a0, n) => {
        for (let c = 0; c < 3; c++) { const s = src[c], u = out[c]; for (let i = a0; i < a0 + n; i++) u[i] = Math.max(0, Math.min(255, Math.round(s[i] * scale))); }
      };
      return { name, r: out[0], g: out[1], b: out[2] };
    }
    const out = src.map(a => { const u = new Uint8Array(a.length); for (let i = 0; i < a.length; i++) u[i] = Math.max(0, Math.min(255, Math.round(a[i] * scale))); return u; });
    return { name, r: out[0], g: out[1], b: out[2] };
  }
  return null;
}

function applyColor(render = true) {
  if (trueColor && D.rgb) { view.setTrueColor(D.rgb.r, D.rgb.g, D.rgb.b); if (render) view.renderWindow.render(); return; }
  const d = D.arrays[colorIndex].data;
  if (D.stream) {   // the colour range comes with the index (same 1st..99th percentile as below)
    const m = D.arrays[colorIndex].meta;
    view.recolor(d, m.colorLo, m.colorHi);
    if (render) view.renderWindow.render();
    return;
  }
  const s = []; const step = Math.max(1, Math.floor(d.length / 100000));
  for (let i = 0; i < d.length; i += step) s.push(d[i]);
  s.sort((a, b) => a - b);
  const lo = s[Math.floor(0.01 * (s.length - 1))], hi = s[Math.floor(0.99 * (s.length - 1))];
  view.recolor(d, lo, hi > lo ? hi : s[s.length - 1]);
  if (render) view.renderWindow.render();
}
$('colorBy').onchange = (e) => { trueColor = e.target.value === 'rgb'; if (!trueColor) colorIndex = Number(e.target.value); applyColor(); };
$('pointSize').oninput = (e) => { $('psVal').textContent = e.target.value; view.setPointSize(Number(e.target.value)); selection && selection.setPointSize(Number(e.target.value)); };
$('resetView').onclick = () => (Z ? fitView() : view.resetCamera());

boot();
// for the browser console / automated tests
window.vpca = { measureQuality: () => measureQuality('api'), get D() { return D; }, get streamSrc() { return streamSrc; }, get quality() { return quality; }, openStreamed, get Z() { return Z; }, get lastStats() { return lastStats; }, get loader() { return loader; }, get view() { return view; }, get ranker() { return ranker; }, get vrMenu() { return vrMenu; }, get selection() { return selection; }, flags, status, openBuffer };
