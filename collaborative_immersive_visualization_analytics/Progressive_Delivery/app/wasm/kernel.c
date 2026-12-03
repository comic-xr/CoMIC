/*
 * VPCA compute kernel, compiled to WebAssembly (no libc, no allocator).
 *
 * JavaScript owns the memory layout: it places positions, attributes, the
 * permutation and scratch space in the (shared) wasm memory and passes byte
 * offsets here. Every exported function works on a disjoint slice, so many
 * Web Workers can call them at the same time on one shared memory.
 *
 *  kd_nodes     one level of the balanced k-d tree for a range of nodes
 *  order_zone   coarse-to-fine order of the points inside one zone
 *  zone_stats   per-zone statistics (box, centre, attribute stats, histogram, outliers)
 *
 * Determinism: every comparison is on (coordinate, point index), a strict
 * total order, so the set of points in each zone is unique - the same on any
 * number of threads, on every run, and the same as tools/kdtree.py.
 *
 * Build: see wasm/build.sh
 */

typedef unsigned int u32;
typedef unsigned char u8;

#define EXPORT(name) __attribute__((export_name(#name)))

/* (value, index) strict ordering on one axis */
static inline int lt(const float *pos, int ax, u32 a, u32 b) {
  float va = pos[a * 3 + ax], vb = pos[b * 3 + ax];
  return va < vb || (va == vb && a < b);
}

static inline void swap(u32 *p, u32 i, u32 j) { u32 t = p[i]; p[i] = p[j]; p[j] = t; }

/* Quickselect: afterwards perm[lo..k) < perm[k] < perm(k..hi) in (coord, idx) order. */
static void select_kth(const float *pos, u32 *perm, u32 lo, u32 hi, u32 k, int ax) {
  hi -= 1; /* inclusive */
  while (hi > lo) {
    if (hi - lo < 16) { /* insertion sort for tiny ranges */
      for (u32 i = lo + 1; i <= hi; i++) {
        u32 v = perm[i], j = i;
        while (j > lo && lt(pos, ax, v, perm[j - 1])) { perm[j] = perm[j - 1]; j--; }
        perm[j] = v;
      }
      return;
    }
    u32 mid = lo + (hi - lo) / 2;
    /* median of three -> perm[mid] */
    if (lt(pos, ax, perm[mid], perm[lo])) swap(perm, mid, lo);
    if (lt(pos, ax, perm[hi], perm[lo])) swap(perm, hi, lo);
    if (lt(pos, ax, perm[hi], perm[mid])) swap(perm, hi, mid);
    u32 pivot = perm[mid];
    u32 i = lo, j = hi;
    while (i <= j) {
      while (lt(pos, ax, perm[i], pivot)) i++;
      while (lt(pos, ax, pivot, perm[j])) j--;
      if (i <= j) { swap(perm, i, j); i++; if (j == 0) break; j--; }
    }
    /* now [lo..j] <= pivot <= [i..hi] */
    if (k <= j) hi = j;
    else if (k >= i) lo = i;
    else return;
  }
}

/* Process nodes [nstart, nend) of one tree level.
 * bounds: u32 pairs (lo, hi) per node.  axes: u8 per node (written).
 * Each node's range is split at lo + floor(n/2) along its widest axis. */
EXPORT(kd_nodes)
void kd_nodes(const float *pos, u32 *perm, const u32 *bounds, u8 *axes, u32 nstart, u32 nend) {
  for (u32 node = nstart; node < nend; node++) {
    u32 lo = bounds[2 * node], hi = bounds[2 * node + 1];
    if (hi - lo < 2) { axes[node] = 0; continue; }
    float mn[3], mx[3];
    for (int a = 0; a < 3; a++) { mn[a] = pos[perm[lo] * 3 + a]; mx[a] = mn[a]; }
    for (u32 i = lo + 1; i < hi; i++) {
      const float *p = pos + perm[i] * 3;
      for (int a = 0; a < 3; a++) {
        if (p[a] < mn[a]) mn[a] = p[a];
        if (p[a] > mx[a]) mx[a] = p[a];
      }
    }
    int ax = 0;
    float best = mx[0] - mn[0];
    if (mx[1] - mn[1] > best) { ax = 1; best = mx[1] - mn[1]; }
    if (mx[2] - mn[2] > best) { ax = 2; }
    axes[node] = (u8)ax;
    select_kth(pos, perm, lo, hi, lo + (hi - lo) / 2, ax);
  }
}

/* ---- coarse-to-fine order inside a zone ---------------------------------- */

static inline u32 spread10(u32 v) { /* 10 bits -> every 3rd bit */
  v &= 0x3ff;
  v = (v | (v << 16)) & 0x030000FF;
  v = (v | (v << 8)) & 0x0300F00F;
  v = (v | (v << 4)) & 0x030C30C3;
  v = (v | (v << 2)) & 0x09249249;
  return v;
}

static inline u32 bitrev(u32 x, int bits) {
  u32 r = 0;
  for (int i = 0; i < bits; i++) { r = (r << 1) | (x & 1); x >>= 1; }
  return r;
}

/* scratch must hold 4 * (hi - lo) u32 values.
 * Points are sorted along a Morton (Z-order) curve, then emitted in
 * bit-reversed index order: the first k points of the zone are spread
 * evenly along the curve for every k, so any prefix is a fair preview. */
EXPORT(order_zone)
void order_zone(const float *pos, u32 *perm, u32 lo, u32 hi, u32 *scratch) {
  u32 m = hi - lo;
  if (m < 3) return;
  float mn[3], mx[3];
  for (int a = 0; a < 3; a++) { mn[a] = pos[perm[lo] * 3 + a]; mx[a] = mn[a]; }
  for (u32 i = lo; i < hi; i++) {
    const float *p = pos + perm[i] * 3;
    for (int a = 0; a < 3; a++) { if (p[a] < mn[a]) mn[a] = p[a]; if (p[a] > mx[a]) mx[a] = p[a]; }
  }
  float sc[3];
  for (int a = 0; a < 3; a++) sc[a] = (mx[a] > mn[a]) ? 1023.0f / (mx[a] - mn[a]) : 0.0f;

  u32 *ka = scratch, *va = scratch + m, *kb = scratch + 2 * m, *vb = scratch + 3 * m;
  for (u32 i = 0; i < m; i++) {
    u32 idx = perm[lo + i];
    const float *p = pos + idx * 3;
    u32 x = (u32)((p[0] - mn[0]) * sc[0]), y = (u32)((p[1] - mn[1]) * sc[1]), z = (u32)((p[2] - mn[2]) * sc[2]);
    ka[i] = spread10(x) | (spread10(y) << 1) | (spread10(z) << 2);
    va[i] = idx;
  }
  /* LSD radix sort, 4 passes of 8 bits, stable -> ties keep index order */
  for (int pass = 0; pass < 4; pass++) {
    u32 count[256];
    for (int b = 0; b < 256; b++) count[b] = 0;
    int shift = pass * 8;
    for (u32 i = 0; i < m; i++) count[(ka[i] >> shift) & 255]++;
    u32 sum = 0;
    for (int b = 0; b < 256; b++) { u32 c = count[b]; count[b] = sum; sum += c; }
    for (u32 i = 0; i < m; i++) {
      u32 d = count[(ka[i] >> shift) & 255]++;
      kb[d] = ka[i]; vb[d] = va[i];
    }
    u32 *t = ka; ka = kb; kb = t; t = va; va = vb; vb = t;
  }
  /* after 4 passes the sorted values are back in scratch+m (va) */
  int bits = 0;
  while ((1u << bits) < m) bits++;
  u32 P = 1u << bits, j = 0;
  for (u32 i = 0; i < P; i++) {
    u32 r = bitrev(i, bits);
    if (r < m) perm[lo + j++] = va[r];
  }
}

/* ---- per-zone statistics -------------------------------------------------
 * attrs: A columns of N floats (column-major).  med, mad, gmin, gmax: A floats.
 * out (per zone, R = 11 + 12*A floats):
 *   [0] count  [1..3] box min  [4..6] box max  [7..9] centre  [10] outlier share
 *   then per attribute a: min, max, mean, std, hist[8]
 * A point is an outlier when any attribute's robust z = |x - med| / (1.4826 mad)
 * exceeds zthresh. */
EXPORT(zone_stats)
void zone_stats(const float *pos, const float *attrs, u32 N, u32 A, const u32 *perm,
                const u32 *offsets, u32 zstart, u32 zend,
                const float *med, const float *mad, const float *gmin, const float *gmax,
                float zthresh, float *out, u8 *pointflags) {
  u32 R = 11 + 12 * A;
  for (u32 z = zstart; z < zend; z++) {
    u32 lo = offsets[z], hi = offsets[z + 1];
    float *o = out + z * R;
    for (u32 r = 0; r < R; r++) o[r] = 0.0f;
    u32 m = hi - lo;
    o[0] = (float)m;
    if (m == 0) continue;
    double cx = 0, cy = 0, cz = 0;
    for (int a = 0; a < 3; a++) { o[1 + a] = pos[perm[lo] * 3 + a]; o[4 + a] = o[1 + a]; }
    for (u32 i = lo; i < hi; i++) {
      const float *p = pos + perm[i] * 3;
      for (int a = 0; a < 3; a++) {
        if (p[a] < o[1 + a]) o[1 + a] = p[a];
        if (p[a] > o[4 + a]) o[4 + a] = p[a];
      }
      cx += p[0]; cy += p[1]; cz += p[2];
    }
    o[7] = (float)(cx / m); o[8] = (float)(cy / m); o[9] = (float)(cz / m);

    u32 outliers = 0;
    for (u32 i = lo; i < hi; i++) {
      u32 idx = perm[i];
      int isout = 0;
      for (u32 a = 0; a < A; a++) {
        float v = attrs[a * N + idx];
        float s = 1.4826f * mad[a];
        if (s > 0.0f) {
          float zz = (v - med[a]) / s;
          if (zz < 0) zz = -zz;
          if (zz > zthresh) isout = 1;
        }
      }
      if (isout) { outliers++; pointflags[idx] |= 16; }
    }
    o[10] = (float)outliers / (float)m;

    for (u32 a = 0; a < A; a++) {
      float *s = o + 11 + 12 * a;
      double sum = 0, sum2 = 0;
      float mn = attrs[a * N + perm[lo]], mx = mn;
      float lo_g = gmin[a], span = gmax[a] - gmin[a];
      for (u32 i = lo; i < hi; i++) {
        float v = attrs[a * N + perm[i]];
        if (v < mn) mn = v;
        if (v > mx) mx = v;
        sum += v; sum2 += (double)v * v;
        int b = span > 0 ? (int)((v - lo_g) / span * 8.0f) : 0;
        if (b < 0) b = 0;
        if (b > 7) b = 7;
        s[4 + b] += 1.0f;
      }
      double mean = sum / m, var = sum2 / m - mean * mean;
      s[0] = mn; s[1] = mx; s[2] = (float)mean; s[3] = (float)(var > 0 ? __builtin_sqrt(var) : 0);
      for (int b = 0; b < 8; b++) s[4 + b] /= (float)m;
    }
  }
}
