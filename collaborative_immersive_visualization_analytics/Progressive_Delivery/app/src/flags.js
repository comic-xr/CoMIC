// Three kinds of flags.
//
// 1. FEATURE FLAGS (settings for experiments). Read from, in order of priority:
//      URL query            ?renderer=webgpu&threads=8
//      desktop command line npm run desktop -- --renderer=webgpu --threads=8
//      defaults below
// 2. STATE FLAGS: one bit each, per point (Uint8) and per zone.
// 3. USER FLAGS: named markers on zones/points (see project.js).

export const DEFAULTS = {
  renderer: 'webgpu',     // webgpu | webgl   (webgpu falls back to webgl when unavailable)
  threads: 8,             // WebAssembly worker threads; 0 = number of CPU cores (max 8); 1 = single-threaded
  ai: 'webgpu',           // webgpu | wasm | off   (where the AI ranker runs)
  partition: 'kdtree',    // kdtree (equal zones) | grid (8x8x8 boxes, for comparison)
  zoneSize: 4096,         // points per zone (k-d tree)
  chunk: 512,             // points per chunk sent by the loader
  bandwidth: 20,          // emulated link in megabits per second
  step: 100,              // loader step in milliseconds
  method: 'ai',           // random | ai
  density: 'distance',    // distance (ViVo-style table below: nearer = denser) | full (everything in view at 100 %)
  preview: 25,            // zones OUTSIDE the view (or hidden behind nearer data) get this % of their table density
  viewMargin: 1.25,       // the view is widened by this factor, so a band around the edges loads in full
  pointBudget: -1,        // most points drawn at once: 0 = no limit, -1 = auto (3 M in the Quest Browser, else no limit)
  maxPoints: 15000000,    // larger files are evenly subsampled while reading
  stream: 'auto',         // auto: samples prepared with tools/prepare_stream.mjs stream zone by zone from the server | off: always read the whole file
  unload: 'on',           // on: with a point budget or memory limit, zones the user turned away from are cut back (least recently seen first) | off: stop loading at 1.5 x the budget
  memoryLimit: 0,         // most points kept loaded (0 = no limit; the point budget also limits)
  occlusion: 'sparse',    // sparse: only zones dense enough to cover the screen hide what is behind them | all: every zone does
  visWorker: 'on',        // on: the visibility test runs on a background thread | off: on the main thread
  seed: 0,                // random order seed (benchmarks repeat runs with several seeds)
  pointSize: 2,
};

export const DESCRIPTIONS = {
  renderer: 'Rendering backend for vtk.js',
  threads: 'WebAssembly worker threads (default 8; 0 = all cores)',
  ai: 'Where the AI ranker runs',
  partition: 'How points are divided into zones',
  zoneSize: 'Points per zone',
  chunk: 'Points per chunk sent by the loader',
  bandwidth: 'Emulated bandwidth (Mbit/s)',
  step: 'Loader step (ms)',
  method: 'Default loading method',
  density: 'Point density in view: by distance (table) or full',
  preview: 'Outside the view: % of the density in the table',
  viewMargin: 'Widen the view by this factor for the edge band',
  pointBudget: 'Most points drawn at once (0 = no limit, -1 = auto: 3 M on the Quest)',
  maxPoints: 'Subsample files larger than this',
  stream: 'Stream prepared samples zone by zone (auto) or read whole files (off)',
  unload: 'Cut back zones out of view to stay within the limit (on/off)',
  memoryLimit: 'Most points kept loaded (0 = no limit)',
  occlusion: 'Which zones may hide others: sparse (dense ones only) or all',
  visWorker: 'Run the visibility test on a background thread (on/off)',
  seed: 'Random order seed',
  pointSize: 'Point size in pixels (WebGL only)',
};

// Point density by distance, as in ViVo's "distance visibility" (Han et al.,
// MobiCom 2020): the further a zone is from the viewer, the fewer of its points
// are needed. Distance = viewer to zone centre, in units of the dataset
// diagonal D (so it also holds in VR at any size); when the desktop camera is
// zoomed in (view angle below 30°) the distance is scaled down by the zoom, since
// zooming makes everything look nearer. Calibrated on Waldeck with
// tools/calibrate_density.mjs: for each distance, the lowest of 5 levels whose
// picture keeps SSIM >= 0.95 against all points (ViVo uses 0.98).
export const DENSITY_SSIM = 0.95;
export const DENSITY_TABLE = [
  { upTo: 0.875, level: 1.0 },
  { upTo: 1.25, level: 0.8 },
  { upTo: 1.5, level: 0.6 },
  { upTo: 1.75, level: 0.4 },
  { upTo: Infinity, level: 0.2 },
];
// table: this dataset's own table (from <file>.density.json, see tools/calibrate_density.mjs)
// or the Waldeck table above; upTo null or Infinity = no upper limit
export const densityAt = (dOverDiag, table = DENSITY_TABLE) => {
  for (const r of table) if (r.upTo == null || dOverDiag < r.upTo) return r.level;
  return table[table.length - 1].level;
};

// the Quest Browser draws on the headset's own (phone-class) GPU
export const QUEST_BUDGET = 3_000_000;
export const isQuestBrowser = () => typeof navigator !== 'undefined' && /OculusBrowser|Quest/i.test(navigator.userAgent || '');

export function readFeatureFlags() {
  const flags = { ...DEFAULTS };
  const apply = (k, v) => {
    if (!(k in DEFAULTS) || v == null || v === '') return;
    flags[k] = typeof DEFAULTS[k] === 'number' ? Number(v) : String(v);
  };
  const desktop = (typeof window !== 'undefined' && window.vpcaDesktop && window.vpcaDesktop.flags) || {};
  for (const [k, v] of Object.entries(desktop)) apply(k, v);
  if (typeof location !== 'undefined') for (const [k, v] of new URLSearchParams(location.search)) apply(k, v);
  if (flags.pointBudget < 0) flags.pointBudget = isQuestBrowser() ? QUEST_BUDGET : 0;
  if (!flags.threads) flags.threads = Math.min(8, (typeof navigator !== 'undefined' && navigator.hardwareConcurrency) || 4);
  return flags;
}

export function flagsToQuery(flags) {
  const q = new URLSearchParams();
  for (const k of Object.keys(DEFAULTS)) if (String(flags[k]) !== String(DEFAULTS[k])) q.set(k, flags[k]);
  return q.toString();
}

// ---- state flags (bits) -------------------------------------------------------
export const PF = { LOADED: 1, SELECTED: 4, FLAGGED: 8, OUTLIER: 16, GOAL: 32 };   // per point
export const ZF = { COMPLETE: 1, VISIBLE: 2, SELECTED: 4, FLAGGED: 8, OUTLIERS: 16, GOAL: 32 }; // per zone
export const POINT_FLAG_NAMES = { LOADED: 'loaded', SELECTED: 'selected', FLAGGED: 'user-flagged', OUTLIER: 'outlier', GOAL: 'matches goal' };
export const ZONE_FLAG_NAMES = { COMPLETE: 'fully loaded', VISIBLE: 'in view', SELECTED: 'selected', FLAGGED: 'user-flagged', OUTLIERS: 'has outliers', GOAL: 'matches goal' };
