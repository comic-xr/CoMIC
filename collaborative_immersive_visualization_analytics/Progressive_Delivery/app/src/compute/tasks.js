// Work items run against the WebAssembly kernel. The same function is used by
// the worker pool (multi-threaded), the main-thread fallback and the tests.
export function runTask(ex, mem, t) {
  switch (t.fn) {
    case 'kd_nodes':
      ex.kd_nodes(t.pos, t.perm, t.bounds, t.axes, t.s, t.e);
      return;
    case 'order_zones': {
      const off = new Uint32Array(mem.buffer, t.offsets, t.zones + 1);
      for (let z = t.s; z < t.e; z++) ex.order_zone(t.pos, t.perm, off[z], off[z + 1], t.scratch);
      return;
    }
    case 'zone_stats':
      ex.zone_stats(t.pos, t.attrs, t.N, t.A, t.perm, t.offsets, t.s, t.e,
        t.med, t.mad, t.gmin, t.gmax, t.zthresh, t.out, t.flags);
      return;
    default:
      throw new Error(`Unknown task ${t.fn}`);
  }
}
