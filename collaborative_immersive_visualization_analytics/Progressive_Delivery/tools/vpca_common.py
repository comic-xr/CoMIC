"""Shared Python reference code for VPCA training and tests.

Mirrors the app:
  partition      == app/wasm/kernel.c  (balanced k-d tree, same zones)
  zone order     == app/wasm/kernel.c  (Morton + bit-reversed order)
  zone features  == app/src/ai/features.js (checked by test_parity.py)
"""
import math
import re

import numpy as np

FEATURE_NAMES = ['visible', 'centrality', 'closeness', 'apparent_size', 'loaded', 'goal_match',
                 'has_goal', 'outliers', 'selected', 'flagged', 'variability', 'extremeness', 'waiting']
F = len(FEATURE_NAMES)
ZTHRESH = 3.5


# ---------------------------------------------------------------- data -----
def is_feature_name(name):
    n = name.lower()
    if n in {'label', 'labels', 'blocked', 'component', 'region', 'region_id', 'class',
             'classification', 'truth', 'ground_truth'}:
        return False
    if re.search(r'(^|_)(id|ids)$|originalpointid|pointid|cellid|vtkoriginal|globalid|pedigree', n):
        return False
    if re.match(r'^(normals|tubenormals|texture|tcoords)', n):
        return False
    return True


def read_points(path):
    """Read any VTK file PyVista can read -> (positions float32 Nx3, {name: float32 N})."""
    import pyvista as pv
    mesh = pv.read(path)
    if isinstance(mesh, pv.MultiBlock):
        mesh = mesh.combine()
    if mesh.cell_data.keys():
        mesh = mesh.cell_data_to_point_data(pass_cell_data=False)
    pos = np.asarray(mesh.points, dtype=np.float32)
    arrays = {}
    for name in mesh.point_data.keys():
        a = np.asarray(mesh.point_data[name])
        if not np.issubdtype(a.dtype, np.number):
            continue
        a = a.astype(np.float64)
        if a.ndim == 1:
            arrays[name] = a.astype(np.float32)
        else:
            if a.shape[1] <= 3:
                for q in range(a.shape[1]):
                    arrays[f'{name}_{"xyz"[q]}'] = a[:, q].astype(np.float32)
            arrays[f'{name}_magnitude'] = np.linalg.norm(a, axis=1).astype(np.float32)
    keep = np.isfinite(pos).all(axis=1)
    return pos[keep], {k: v[keep] for k, v in arrays.items()}


# ----------------------------------------------------------- partition -----
def kd_partition(pos, zone_size=4096):
    """Balanced k-d tree. Returns (perm, offsets, depth). Zone z = perm[offsets[z]:offsets[z+1]]."""
    n = len(pos)
    depth = max(0, math.ceil(math.log2(n / zone_size))) if n > zone_size else 0
    nodes = [np.arange(n, dtype=np.int64)]
    for _ in range(depth):
        nxt = []
        for idx in nodes:
            if len(idx) < 2:
                nxt += [idx[:len(idx) // 2], idx[len(idx) // 2:]]
                continue
            p = pos[idx]
            ext = p.max(0) - p.min(0)
            ax = 0
            if ext[1] > ext[ax]:
                ax = 1
            if ext[2] > ext[ax]:
                ax = 2
            order = np.lexsort((idx, p[:, ax]))          # (coordinate, index)
            s = idx[order]
            mid = len(s) // 2
            nxt += [s[:mid], s[mid:]]
        nodes = nxt
    nodes = [order_zone(pos, idx) for idx in nodes]
    perm = np.concatenate(nodes)
    offsets = np.zeros(len(nodes) + 1, dtype=np.int64)
    offsets[1:] = np.cumsum([len(x) for x in nodes])
    return perm, offsets, depth


def _spread10(v):
    v = v.astype(np.uint32) & 0x3ff
    v = (v | (v << 16)) & 0x030000FF
    v = (v | (v << 8)) & 0x0300F00F
    v = (v | (v << 4)) & 0x030C30C3
    v = (v | (v << 2)) & 0x09249249
    return v


def order_zone(pos, idx):
    """Morton sort + bit-reversed emission (coarse to fine), as in kernel.c."""
    m = len(idx)
    if m < 3:
        return idx
    p = pos[idx].astype(np.float32)
    mn, mx = p.min(0), p.max(0)
    sc = np.where(mx > mn, np.float32(1023.0) / np.where(mx > mn, mx - mn, 1), 0).astype(np.float32)
    q = ((p - mn) * sc).astype(np.uint32)
    code = _spread10(q[:, 0]) | (_spread10(q[:, 1]) << 1) | (_spread10(q[:, 2]) << 2)
    s = idx[np.argsort(code, kind='stable')]
    bits = max(1, math.ceil(math.log2(m)))
    rev = np.array([int(f'{i:0{bits}b}'[::-1], 2) for i in range(1 << bits)])
    return s[rev[rev < m]]


def robust(values):
    """Median and a MAD-equivalent spread, same rule as app/src/compute/engine.js:
    spread = max(1.4826 MAD, (p95 - p5) / 3.29), returned divided by 1.4826."""
    n = len(values)
    m = min(n, 200_000)
    sample = np.sort(values[(np.arange(m) * (n / m)).astype(np.int64)].astype(np.float64))
    med = sample[m >> 1]
    p5, p95 = sample[int(0.05 * (m - 1))], sample[int(0.95 * (m - 1))]
    mad = np.sort(np.abs(sample - med))[m >> 1]
    spread = max(1.4826 * mad, (p95 - p5) / 3.29)
    return float(np.float32(med)), float(np.float32(spread / 1.4826))


def zone_stats(pos, feats, perm, offsets):
    """feats: N x A float32. Returns dict of per-zone arrays + global stats."""
    L = len(offsets) - 1
    A = feats.shape[1]
    med = np.zeros(A); mad = np.zeros(A)
    for a in range(A):
        med[a], mad[a] = robust(feats[:, a])
    gmin, gmax = feats.min(0), feats.max(0)
    scale = np.array([1.4826 * mad[a] if mad[a] > 0 else ((gmax[a] - gmin[a]) / 6 if gmax[a] > gmin[a] else 1.0)
                      for a in range(A)])
    s_mad = 1.4826 * mad
    outlier_pt = np.zeros(len(pos), dtype=bool)
    for a in range(A):
        if s_mad[a] > 0:
            outlier_pt |= np.abs((feats[:, a] - med[a]) / s_mad[a]) > ZTHRESH
    center = np.zeros((L, 3)); radius = np.zeros(L); mean = np.zeros((L, A)); std = np.zeros((L, A))
    outl = np.zeros(L); bmin = np.zeros((L, 3)); bmax = np.zeros((L, 3))
    for z in range(L):
        idx = perm[offsets[z]:offsets[z + 1]]
        p = pos[idx].astype(np.float64)
        bmin[z], bmax[z] = p.min(0), p.max(0)
        center[z] = p.mean(0)
        radius[z] = 0.5 * np.linalg.norm(bmax[z] - bmin[z])
        f = feats[idx].astype(np.float64)
        mean[z] = f.mean(0)
        std[z] = f.std(0)
        outl[z] = outlier_pt[idx].mean()
    lo, hi = pos.min(0), pos.max(0)
    return dict(L=L, A=A, center=center, radius=radius, mean=mean, std=std, outlier_share=outl,
                bmin=bmin, bmax=bmax, med=med, mad=mad, scale=scale, outlier_pt=outlier_pt,
                diag=float(np.linalg.norm(hi - lo)) or 1.0, gmin=gmin, gmax=gmax)


# ------------------------------------------------------------- camera -----
def camera_frame(cam):
    fwd = np.asarray(cam['focal'], float) - np.asarray(cam['position'], float)
    fwd /= np.linalg.norm(fwd) or 1
    right = np.cross(fwd, cam['up'])
    if np.linalg.norm(right) < 1e-9:
        right = np.cross(fwd, [0, 0, 1])
    right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    tv = math.tan(math.radians(cam['fov']) / 2)
    return fwd, right, up, tv, tv * cam['aspect']


def zone_features(S, cam, loaded, goal, selected, flagged, waiting):
    """Same formulas as app/src/ai/features.js. Returns L x F float32."""
    fwd, right, up, tv, th = camera_frame(cam)
    kv, kh = math.sqrt(1 + tv * tv), math.sqrt(1 + th * th)
    d = S['center'] - np.asarray(cam['position'], float)
    dist = np.linalg.norm(d, axis=1)
    zc, x, y = d @ fwd, d @ right, d @ up
    r = S['radius']
    vis = ((zc > -r) & (np.abs(x) <= th * zc + r * kh) & (np.abs(y) <= tv * zc + r * kv)).astype(float)
    cosang = np.where(dist > 0, zc / np.where(dist > 0, dist, 1), 1)
    A = S['A']
    out = np.zeros((S['L'], F), dtype=np.float64)
    out[:, 0] = vis
    out[:, 1] = vis * np.maximum(0, cosang) ** 4
    out[:, 2] = 1 / (1 + dist / S['diag'])
    out[:, 3] = vis * np.minimum(1, r / (np.maximum(zc, 1e-6) * tv))
    out[:, 4] = loaded
    out[:, 5] = goal if goal is not None else 0
    out[:, 6] = 1.0 if goal is not None else 0.0
    out[:, 7] = np.minimum(1, 10 * S['outlier_share'])
    out[:, 8] = selected
    out[:, 9] = flagged
    if A:
        out[:, 10] = np.minimum(1, S['std'] / (2 * S['scale'])).mean(1)
        out[:, 11] = np.minimum(1, np.abs(S['mean'] - S['med']) / (6 * S['scale'])).max(1)
    out[:, 12] = np.minimum(1, waiting / 50)
    return out.astype(np.float32)


def orbit_camera(center, diag, t, rng_params, aspect=1.6, fov=30.0):
    """A smooth camera path: orbit + slow zoom toward a target near the centre."""
    az0, el, r0, r1, tx, ty, tz, turns = rng_params
    az = az0 + turns * 2 * math.pi * t
    rad = (r0 + (r1 - r0) * t) * diag
    target = np.asarray(center) + np.array([tx, ty, tz]) * diag
    pos = target + rad * np.array([math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el)])
    return dict(position=pos.tolist(), focal=target.tolist(), up=[0, 0, 1], fov=fov, aspect=aspect)
