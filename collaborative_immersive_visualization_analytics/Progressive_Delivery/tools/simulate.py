"""Generate training data for the AI ranker.

For each dataset, play several episodes: a camera path, maybe a goal, maybe a
selection or a user flag. At every step record
  X     the features of every zone (exactly as the app computes them)
  gain  the oracle's value of sending each zone's next chunk now
  mask  zones that still have points to send
then advance the state by sending a budget of chunks (mostly the oracle's
choice, sometimes a heuristic or random one, so the model sees varied states).

The oracle's utility (TRAINING objective):
  0.30 x view coverage    (how complete the zones in view are, weighted by centrality and closeness)
+ 0.25 x goal recall      (share of goal points delivered)
+ 0.10 x selection        (share of points in selected / flagged zones delivered)
+ 0.20 x anomaly coverage (share of statistical outlier points delivered; the outlier
                           flag comes from the data alone - robust z-score > 3.5)
- 0.15 x distribution gap (total-variation distance between the histogram of
                           delivered values and the full data, averaged over attributes)
The rare-feature 'label' is NOT used here: rare-feature recall is the held-out
evaluation metric.

    python simulate.py                       # train/*.vtp -> data/train.npz, samples/*.vtp -> data/val.npz
"""
import argparse
import math
from pathlib import Path

import numpy as np

from vpca_common import (F, is_feature_name, kd_partition, orbit_camera, read_points, zone_features,
                         zone_stats)

ROOT = Path(__file__).resolve().parent.parent
W_VIEW, W_GOAL, W_SEL, W_ANOM, W_DIST = .30, .25, .10, .20, .15
BINS = 8


class Episode:
    def __init__(self, ds, rng, steps, chunk, budget):
        self.ds, self.rng, self.steps, self.chunk, self.budget = ds, rng, steps, chunk, budget
        S, L = ds['S'], ds['S']['L']
        self.cam_params = (rng.uniform(0, 2 * math.pi), rng.uniform(-.3, .9), rng.uniform(.9, 1.6),
                           rng.uniform(.25, .7), *rng.normal(0, .12, 3), rng.uniform(-.4, .4))
        # goal: an attribute above its 95th or below its 5th percentile
        self.goal_pt = None
        if rng.random() < .7 and ds['A']:
            a = rng.integers(ds['A'])
            v = ds['feats'][:, a]
            self.goal_pt = v > np.quantile(v, .95) if rng.random() < .75 else v < np.quantile(v, .05)
        self.selected = np.zeros(L); self.flagged = np.zeros(L)
        if rng.random() < .25:
            self.selected[rng.choice(L, int(rng.integers(1, 4)), replace=False)] = 1
        if rng.random() < .15:
            self.flagged[rng.integers(L)] = 1
        self.loaded = np.zeros(L, dtype=np.int64)              # points sent per zone
        self.waiting = np.zeros(L)
        self.H_L = np.zeros((ds['A'], BINS))
        self.n_loaded = 0
        sizes = ds['sizes']
        self.goal_zone = None if self.goal_pt is None else ds['zone_cum'](self.goal_pt)
        self.goal_tot = 0 if self.goal_pt is None else max(1, int(self.goal_pt.sum()))
        sel = np.maximum(self.selected, self.flagged)
        self.sel_tot = max(1, int((sizes * sel).sum()))
        self.anom_zone = ds['zone_cum'](ds['S']['outlier_pt'])
        self.anom_tot = max(1, int(ds['S']['outlier_pt'].sum()))

    def tv(self, H_L, n):
        if n == 0:
            return 1.0
        return float((0.5 * np.abs(H_L / n - self.ds['H_F']).sum(1)).mean()) if self.ds['A'] else 0.0

    def gains(self, feats_now):
        ds = self.ds
        sizes = ds['sizes']
        L = len(sizes)
        vis, cen, clo = feats_now[:, 0], feats_now[:, 1], feats_now[:, 2]
        w = vis * (0.25 + cen) * (0.1 + clo)
        wsum = w.sum() or 1.0
        g = np.zeros(L)
        base_tv = self.tv(self.H_L, self.n_loaded)
        sel = np.maximum(self.selected, self.flagged)
        for z in range(L):
            k = self.loaded[z]
            if k >= sizes[z]:
                continue
            c = min(self.chunk, sizes[z] - k)
            dv = w[z] * c / sizes[z] / wsum
            dg = 0.0 if self.goal_zone is None else (self.goal_zone[z][k + c] - self.goal_zone[z][k]) / self.goal_tot
            ds_ = sel[z] * c / self.sel_tot
            da = (self.anom_zone[z][k + c] - self.anom_zone[z][k]) / self.anom_tot
            h = ds['chunk_hist'](z, k, c)
            dd = base_tv - self.tv(self.H_L + h, self.n_loaded + c)
            g[z] = W_VIEW * dv + W_GOAL * dg + W_SEL * ds_ + W_ANOM * da + W_DIST * dd
        return g

    def run(self):
        ds, rng = self.ds, self.rng
        S, sizes = ds['S'], ds['sizes']
        out = []
        for step in range(self.steps):
            cam = orbit_camera(S['center'].mean(0), S['diag'], step / max(1, self.steps - 1), self.cam_params)
            goal_share = None if self.goal_zone is None else np.array([gz[-1] for gz in self.goal_zone]) / sizes
            X = zone_features(S, cam, self.loaded / sizes, goal_share, self.selected, self.flagged, self.waiting)
            mask = self.loaded < sizes
            if not mask.any():
                break
            g = self.gains(X)
            out.append((X, g.astype(np.float32), mask))
            # behaviour policy
            r = rng.random()
            sent = set()
            for _ in range(self.budget):
                avail = np.where(self.loaded < sizes)[0]
                if not len(avail):
                    break
                if r < .6:
                    z = avail[np.argmax(g[avail])]
                elif r < .85:
                    h = X[avail, 0] * (0.2 + X[avail, 1]) * (1 + 3 * X[avail, 5]) * (1 - X[avail, 4])
                    z = avail[np.argmax(h + 1e-6 * rng.random(len(avail)))]
                else:
                    z = rng.choice(avail)
                k = self.loaded[z]; c = min(self.chunk, sizes[z] - k)
                self.H_L += ds['chunk_hist'](z, k, c); self.n_loaded += c
                self.loaded[z] += c; sent.add(z)
                g[z] *= 0.5                                   # diminishing value inside one step
            self.waiting += 1
            self.waiting[list(sent)] = 0
        return out


def prepare(path, zone_size, rng):
    pos, arrays = read_points(path)
    names = [k for k in arrays if is_feature_name(k)]
    feats = np.stack([arrays[k] for k in names], 1).astype(np.float32) if names else np.zeros((len(pos), 0), np.float32)
    perm, offsets, _ = kd_partition(pos, zone_size)
    S = zone_stats(pos, feats, perm, offsets)
    L = S['L']; A = feats.shape[1]
    sizes = np.diff(offsets)
    # histogram bin of every point (global min/max per attribute), in zone order
    bins = np.zeros((len(pos), A), dtype=np.int64)
    for a in range(A):
        lo, hi = feats[:, a].min(), feats[:, a].max()
        bins[:, a] = np.clip(((feats[:, a] - lo) / (hi - lo) * BINS).astype(np.int64), 0, BINS - 1) if hi > lo else 0
    zb = bins[perm]                                            # zone order
    H_F = np.stack([np.bincount(bins[:, a], minlength=BINS) for a in range(A)]) / len(pos) if A else np.zeros((0, BINS))

    def chunk_hist(z, k, c):
        rows = zb[offsets[z] + k: offsets[z] + k + c]
        return np.stack([np.bincount(rows[:, a], minlength=BINS) for a in range(A)]) if A else np.zeros((0, BINS))

    def zone_cum(flag):
        f = flag[perm]
        return [np.r_[0, np.cumsum(f[offsets[z]:offsets[z + 1]])] for z in range(L)]

    return dict(pos=pos, feats=feats, names=names, S=S, sizes=sizes, A=A, H_F=H_F,
                chunk_hist=chunk_hist, zone_cum=zone_cum, label=arrays.get('label'))


def build(files, out, episodes, steps, zone_size, chunk, budget, seed):
    rng = np.random.default_rng(seed)
    Xs, Gs, Ms, sets = [], [], [], []
    for f in files:
        ds = prepare(f, zone_size, rng)
        n0 = len(Xs)
        for e in range(episodes):
            for X, g, m in Episode(ds, rng, steps, chunk, budget).run():
                Xs.append(X); Gs.append(g); Ms.append(m)
        sets.append(len(Xs) - n0)
        print(f'{Path(f).name:28s} zones {ds["S"]["L"]:4d}  attributes {ds["A"]}  steps {len(Xs) - n0}')
    lens = np.array([len(x) for x in Xs])
    np.savez_compressed(out, X=np.concatenate(Xs), G=np.concatenate(Gs), M=np.concatenate(Ms), lens=lens)
    print(f'-> {out}: {len(Xs)} steps, {lens.sum():,} zone rows')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--episodes', type=int, default=6)
    ap.add_argument('--steps', type=int, default=60)
    ap.add_argument('--zone-size', type=int, default=1024)
    ap.add_argument('--chunk', type=int, default=256)
    ap.add_argument('--budget', type=int, default=6, help='chunks sent per step')
    a = ap.parse_args()
    (ROOT / 'data').mkdir(exist_ok=True)
    build(sorted((ROOT / 'train').glob('*.vtp')), ROOT / 'data/train.npz', a.episodes, a.steps, a.zone_size, a.chunk, a.budget, 1)
    build(sorted((ROOT / 'samples').glob('*.vtp')), ROOT / 'data/val.npz', 3, a.steps, a.zone_size, a.chunk, a.budget, 2)


if __name__ == '__main__':
    main()
