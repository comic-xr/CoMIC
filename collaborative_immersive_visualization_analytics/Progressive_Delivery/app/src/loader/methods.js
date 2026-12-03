// Scores used by the adaptive loader. Every method runs through the SAME
// loader with the SAME byte budget and the SAME target (what is in view in
// full + a sparse preview of the rest); the method only decides the ORDER.
// X: zone features (see ai/features.js), F columns per zone.
import { F } from '../ai/features.js';

export const METHODS = {
  random: 'Random: needed chunks in random order (baseline)',
  ai: 'AI ranker (ours): learned model on WebGPU',
};
// Benchmark only: 'stream' is plain random streaming (the usual baseline): the
// whole file in random order, every zone in full, no view test and no distance
// table. The loader handles it in tick (targets = full size).
// Not in the menu: the hand-tuned 'heuristic' score below is kept as the AI's
// backup, used for a step whenever the AI's answer arrives too late.

const hash = (a, b) => {
  let h = (a * 374761393 + b * 668265263) >>> 0;
  h = Math.imul(h ^ (h >>> 13), 1274126177) >>> 0;
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
};

// score for one zone; chunksSent = chunks already sent to that zone
// seed: changes the random order (benchmarks repeat runs with seeds 0, 1, 2, ...)
export function zoneScore(method, X, z, chunksSent, aiScores, seed = 0) {
  const o = z * F;
  const vis = X[o], cen = X[o + 1], clo = X[o + 2], loaded = X[o + 4], goal = X[o + 5];
  const need = 1 - loaded;
  switch (method) {
    case 'random': case 'stream': return hash(z + seed * 7919, chunksSent);
    case 'ai': if (aiScores) return aiScores[z];
    // falls through to the heuristic when no AI answer is available
    case 'heuristic': {
      const pri = 1 + 3 * X[o + 8] + 2 * X[o + 9] + 3 * goal;
      return (0.05 + vis * (0.25 + cen) * (0.1 + clo)) * pri * need;
    }
    default: return 0;
  }
}

// turn raw model outputs into positive priorities
export function aiPriorities(raw) {
  let mx = -Infinity;
  for (const v of raw) if (v > mx) mx = v;
  const out = new Float32Array(raw.length);
  for (let i = 0; i < raw.length; i++) out[i] = Math.exp(raw[i] - mx);
  return out;
}
