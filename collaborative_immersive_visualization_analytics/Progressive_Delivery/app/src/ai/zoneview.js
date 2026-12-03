// Adapts a partition result to the accessor zoneFeatures() expects.
import { robustScale } from './features.js';

export function zoneAccessor(Z) {
  const { R, stats } = Z;
  return {
    L: Z.L,
    center: (z) => [stats[z * R + 7], stats[z * R + 8], stats[z * R + 9]],
    radius: (z) => 0.5 * Math.hypot(stats[z * R + 4] - stats[z * R + 1], stats[z * R + 5] - stats[z * R + 2], stats[z * R + 6] - stats[z * R + 3]),
    outlierShare: (z) => stats[z * R + 10],
    mean: (z, a) => stats[z * R + 13 + 12 * a],
    std: (z, a) => stats[z * R + 14 + 12 * a],
    count: (z) => stats[z * R],
  };
}

export function globalStats(Z) {
  return { A: Z.A, diag: Z.diag, med: Array.from(Z.med), scale: robustScale(Z.med, Z.mad, Z.gmin, Z.gmax) };
}
