"""Generate sample datasets as .vtp point clouds.

  samples/   six named scientific datasets used for EVALUATION and demos
  train/     procedurally generated datasets used to TRAIN the AI ranker

Each file has a 'label' array (1 = the small important feature). The app never
uses 'label' for ranking (it is an excluded name); it is only ground truth for
measuring rare-feature recall.

    python make_samples.py             # both folders
    python make_samples.py --train 16  # number of training datasets
"""
import argparse
from pathlib import Path

import numpy as np
import pyvista as pv

ROOT = Path(__file__).resolve().parent.parent
rng = np.random.default_rng(7)


def save(path, pos, arrays):
    cloud = pv.PolyData(np.asarray(pos, dtype=np.float32))
    for k, v in arrays.items():
        cloud.point_data[k] = np.asarray(v)
    cloud.save(path)                      # binary, appended, zlib-compressed VTP
    return cloud.n_points


def synthetic(n=200_000):
    n_rare = n // 100
    centers = np.array([[-3.0, 0, 0], [3, 0, 0], [0, 3, 2]]); scales = np.array([1.2, .8, 1.0])
    blob = rng.choice(3, size=n, p=[.5, .3, .2])
    pos = centers[blob] + rng.normal(size=(n, 3)) * scales[blob, None]
    label = np.zeros(n, np.int32); label[:n_rare] = 1
    temp = 300 + 20 * pos[:, 0] + rng.normal(0, 5, n) + 250 * label
    pres = 100 + 5 * pos[:, 1] + rng.normal(0, 2, n) + 60 * label
    vel = np.linalg.norm(pos, axis=1) * 2 + rng.normal(0, .5, n)
    return pos, dict(temperature=temp, pressure=pres, speed=vel, label=label)


def vortex(n=72):
    g = np.linspace(0, 2 * np.pi, n)
    x, y, z = [a.ravel() for a in np.meshgrid(g, g, g, indexing='ij')]
    u = np.sin(x) * np.cos(y) * np.cos(z); v = -np.cos(x) * np.sin(y) * np.cos(z); w = .2 * np.sin(z) * np.cos(x)
    pressure = (np.cos(2 * x) + np.cos(2 * y)) * (np.cos(2 * z) + 2) / 16
    plume = np.exp(-((x - 4.5) ** 2 + (y - 1.8) ** 2 + (z - 3.2) ** 2) / .65)
    temp = 300 + 2 * pressure + 400 * plume
    return np.c_[x, y, z], dict(velocity=np.c_[u, v, w], pressure=pressure, temperature=temp,
                                label=(temp > 500).astype(np.int32))


def galaxy(n=400_000):
    nb, nh = int(n * .15), int(n * .005); nd = n - nb - nh
    r = rng.exponential(3, nd) + .3; arm = rng.integers(0, 2, nd)
    th = .9 * np.log(r) * 2.5 + arm * np.pi + rng.normal(0, .35, nd)
    disk = np.c_[r * np.cos(th), r * np.sin(th), rng.normal(0, .15, nd)]
    bulge = rng.normal(0, .8, (nb, 3)) * [1, 1, .6]
    knots = []
    for k in range(12):
        rk = rng.uniform(2, 9); tk = .9 * np.log(rk) * 2.5 + (k % 2) * np.pi
        knots.append([rk * np.cos(tk), rk * np.sin(tk), 0])
    hot = np.array(knots)[rng.integers(0, 12, nh)] + rng.normal(0, .12, (nh, 3))
    pos = np.vstack([disk, bulge, hot])
    temp = np.concatenate([rng.normal(8000, 1500, nd), rng.normal(5000, 800, nb), rng.normal(30000, 4000, nh)])
    dens = np.concatenate([np.exp(-r / 3) + rng.normal(0, .02, nd), 1.5 + rng.normal(0, .1, nb), 3 + rng.normal(0, .3, nh)])
    label = np.r_[np.zeros(nd + nb, np.int32), np.ones(nh, np.int32)]
    return pos, dict(temperature=temp, density=dens, label=label)


def hurricane(n=350_000):
    r = np.sqrt(rng.uniform(0, 1, n)) * 10; th = rng.uniform(0, 2 * np.pi, n); z = rng.uniform(0, 3, n)
    rmax = 2.0
    speed = np.where(r < rmax, 60 * r / rmax, 60 * (rmax / np.maximum(r, 1e-3)) ** .6)
    up = .5 * np.exp(-((r - rmax) ** 2) / .5) + rng.normal(0, .1, n)
    for ct in rng.uniform(0, 2 * np.pi, 5):
        d2 = (r - rmax) ** 2 + (np.angle(np.exp(1j * (th - ct))) * rmax) ** 2 + (z - 1.8) ** 2
        up += 25 * np.exp(-d2 / .27)
    wind = np.c_[-np.sin(th) * speed, np.cos(th) * speed, up]
    pres = 1010 - 60 * np.exp(-(r / 3) ** 2) + rng.normal(0, 1, n)
    temp = 290 - 6 * z + 8 * np.exp(-(r / 1.5) ** 2) + rng.normal(0, .5, n)
    return np.c_[r * np.cos(th), r * np.sin(th), z], dict(wind=wind, pressure=pres, temperature=temp,
                                                         label=(up > 10).astype(np.int32))


def terrain(n=300):
    x, y = np.meshgrid(np.linspace(0, 20, n), np.linspace(0, 20, n))
    h = 2 * np.sin(x / 3) * np.cos(y / 4) + 1.5 * np.exp(-((x - 12) ** 2 + (y - 8) ** 2) / 10) + .2 * rng.normal(0, 1, x.shape)
    river = np.exp(-((y - (10 + 3 * np.sin(x / 2.5))) ** 2) / .08)
    h -= 1.2 * river
    gy, gx = np.gradient(h)
    return np.c_[x.ravel(), y.ravel(), h.ravel()], dict(elevation=h.ravel(), slope=np.hypot(gx, gy).ravel(),
                                                        water_depth=1.2 * river.ravel(),
                                                        label=(1.2 * river.ravel() > .5).astype(np.int32))


def pipes():
    pts, pres, temp, vel, lab = [], [], [], [], []

    def pipe(p0, p1, rad, pr0, pr1, sp, t0, blocked=False):
        p0, p1 = np.array(p0, float), np.array(p1, float)
        L = np.linalg.norm(p1 - p0); n_len = int(L * 60); n_ring = 48
        t = np.repeat(np.linspace(0, 1, n_len), n_ring); a = np.tile(np.linspace(0, 2 * np.pi, n_ring, endpoint=False), n_len)
        d = (p1 - p0) / L; o1 = np.cross(d, [0, 0, 1] if abs(d[2]) < .9 else [1, 0, 0]); o1 /= np.linalg.norm(o1); o2 = np.cross(d, o1)
        P = p0 + np.outer(t * L, d) + rad * (np.outer(np.cos(a), o1) + np.outer(np.sin(a), o2))
        pr = pr0 + (pr1 - pr0) * t + rng.normal(0, .5, len(t)); sp_ = sp * (1 + .1 * np.sin(8 * np.pi * t))
        te = t0 + 5 * t + rng.normal(0, .3, len(t))
        if blocked:
            pr = pr + 80 * np.exp(-((t - .7) ** 2) / .01); sp_ = sp_ * .2; te = te + 15
        pts.append(P); pres.append(pr); temp.append(te); vel.append(sp_); lab.append(np.full(len(t), int(blocked)))
    pipe((0, 0, 0), (12, 0, 0), .6, 200, 120, 3, 60)
    for x in (2, 5, 8, 10.5):
        pipe((x, 0, 0), (x, 4, 0), .25, 170 - 7 * x, 100 - 5 * x, 1.5, 58)
        pipe((x, 0, 0), (x, -3, 1), .2, 165 - 7 * x, 105 - 5 * x, 1.2, 57)
    pipe((6.5, 0, 0), (6.5, 1.5, 3), .12, 150, 140, .8, 75, blocked=True)
    lab = np.concatenate(lab); pres_ = np.concatenate(pres)
    return np.vstack(pts), dict(pressure=pres_, temperature=np.concatenate(temp), speed=np.concatenate(vel),
                                label=((lab == 1) & (pres_ > 180)).astype(np.int32))


def procedural(seed, n=None):
    """Random blobs + 1-3 small rare clusters with extreme values in some attributes."""
    r = np.random.default_rng(1000 + seed)
    n = n or int(r.integers(80_000, 250_000))
    k = int(r.integers(2, 7)); A = int(r.integers(2, 6))
    centers = r.uniform(-10, 10, (k, 3)); scales = r.uniform(.5, 3, (k, 3))
    w = r.dirichlet(np.ones(k)); blob = r.choice(k, n, p=w)
    pos = centers[blob] + r.normal(size=(n, 3)) * scales[blob]
    base = r.normal(size=(k, A)) * 3
    attrs = base[blob] + r.normal(size=(n, A)) + pos[:, :1] * r.normal(0, .2, A)
    label = np.zeros(n, np.int32)
    for _ in range(int(r.integers(1, 4))):
        m = int(n * r.uniform(.002, .015)); idx = r.choice(n, m, replace=False)
        c = pos[r.integers(n)]
        pos[idx] = c + r.normal(size=(m, 3)) * r.uniform(.1, .6)
        which = r.choice(A, int(r.integers(1, A + 1)), replace=False)
        attrs[np.ix_(idx, which)] += r.choice([-1, 1], len(which)) * r.uniform(6, 15, len(which))
        label[idx] = 1
    out = {f'attr{a}': attrs[:, a] for a in range(A)}
    out['label'] = label
    return pos, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--train', type=int, default=16)
    a = ap.parse_args()
    s = ROOT / 'samples'; s.mkdir(exist_ok=True)
    for name, fn in [('synthetic', synthetic), ('vortex_flow', vortex), ('galaxy_particles', galaxy),
                     ('hurricane', hurricane), ('terrain', terrain), ('pipe_network', pipes)]:
        pos, arrays = fn()
        n = save(s / f'{name}.vtp', pos, arrays)
        print(f'samples/{name}.vtp  {n:,} points  rare {int(arrays["label"].sum()):,}')
    t = ROOT / 'train'; t.mkdir(exist_ok=True)
    for i in range(a.train):
        pos, arrays = procedural(i)
        n = save(t / f'proc_{i:02d}.vtp', pos, arrays)
    print(f'train/  {a.train} procedural datasets')


if __name__ == '__main__':
    main()
