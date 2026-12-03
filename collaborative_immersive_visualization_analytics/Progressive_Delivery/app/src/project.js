// User flags (named markers on zones) and project files.
// A project file (.vpca.json) stores: which VTP it belongs to, feature flags,
// the goal, user flags, and the current selection (as zone ids + point ids).
import { PF } from './flags.js';

export function createFlags({ Z, sel }) {
  let list = [], nextId = 1;
  const sync = () => {
    sel.flaggedZones.fill(0);
    for (let i = 0; i < Z.N; i++) Z.pointFlags[i] &= ~PF.FLAGGED;
    for (const f of list) for (const z of f.zones) {
      sel.flaggedZones[z] = 1;
      for (let k = Z.offsets[z]; k < Z.offsets[z + 1]; k++) Z.pointFlags[Z.perm[k]] |= PF.FLAGGED;
    }
  };
  return {
    get list() { return list; },
    add(name, zones, note = '') {
      if (!zones.length) return null;
      const f = { id: nextId++, name: name || `Flag ${nextId - 1}`, zones: [...new Set(zones)].sort((a, b) => a - b), note, created: new Date().toISOString() };
      list.push(f); sync(); return f;
    },
    remove(id) { list = list.filter(f => f.id !== id); sync(); },
    load(saved) { list = saved.map(f => ({ ...f })); nextId = 1 + Math.max(0, ...list.map(f => f.id)); sync(); },
  };
}

export function projectJSON({ fileName, flags, goal, userFlags, Z }) {
  const selectedPoints = [];
  for (let i = 0; i < Z.N && selectedPoints.length < 1_000_000; i++) if (Z.pointFlags[i] & PF.SELECTED) selectedPoints.push(i);
  return JSON.stringify({
    vpca: 3, file: fileName, savedAt: new Date().toISOString(),
    settings: { partition: flags.partition, zoneSize: flags.zoneSize, chunk: flags.chunk, bandwidth: flags.bandwidth, method: flags.method },
    zones: Z.L, points: Z.N, goal, userFlags, selectedPoints,
  }, null, 1);
}
