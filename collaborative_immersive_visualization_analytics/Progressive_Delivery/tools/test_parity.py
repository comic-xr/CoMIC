"""Check that the Python reference and the app compute the same zones and features.

    python test_parity.py          (needs Node; run from the tools folder)
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

from vpca_common import kd_partition, zone_stats, zone_features, F

APP = Path(__file__).resolve().parent.parent / 'app'


def main():
    rng = np.random.default_rng(3)
    N, A, zone_size = 60_007, 3, 512
    pos = (rng.normal(size=(N, 3)) * [5, 2, 1]).astype(np.float32)
    pos[::7, 0] = np.round(pos[::7, 0])                       # duplicates
    feats = np.stack([rng.normal(300, 5, N), rng.random(N), rng.exponential(2, N)], 1).astype(np.float32)
    feats[::500, 0] += 200                                      # outliers
    perm, offsets, depth = kd_partition(pos, zone_size)
    S = zone_stats(pos, feats, perm, offsets)
    L = S['L']
    state = dict(loaded=rng.random(L).round(3).tolist(), goal=rng.random(L).round(3).tolist(),
                 selected=(rng.random(L) < .1).astype(int).tolist(), flagged=(rng.random(L) < .05).astype(int).tolist(),
                 waiting=rng.integers(0, 80, L).tolist())
    cam = dict(position=[30.0, -12.0, 8.0], focal=[0.5, 0.2, 0.0], up=[0, 0, 1], fov=30.0, aspect=1.6)
    with tempfile.TemporaryDirectory() as d:
        pos.tofile(f'{d}/pos.bin')
        np.ascontiguousarray(feats.T).tofile(f'{d}/feats.bin')
        json.dump(dict(A=A, zoneSize=zone_size, camera=cam, state=state), open(f'{d}/meta.json', 'w'))
        r = subprocess.run(['node', str(APP / 'tests/parity_node.mjs'), d], capture_output=True, text=True)
        if r.returncode:
            print(r.stderr); sys.exit(1)
        zone_js = np.fromfile(f'{d}/zoneOf.bin', dtype=np.uint32)
        X_js = np.fromfile(f'{d}/X.bin', dtype=np.float32).reshape(L, F)
    zone_py = np.zeros(N, dtype=np.uint32)
    for z in range(L):
        zone_py[perm[offsets[z]:offsets[z + 1]]] = z
    X_py = zone_features(S, cam, np.array(state['loaded']), np.array(state['goal']), np.array(state['selected']),
                         np.array(state['flagged']), np.array(state['waiting']))
    same_zones = (zone_js == zone_py).mean()
    diff = np.abs(X_js - X_py).max(0)
    print(f'zones identical for {same_zones:.2%} of points ({L} zones)')
    for i, name in enumerate(__import__('vpca_common').FEATURE_NAMES):
        print(f'  {name:14s} max |app - python| = {diff[i]:.2e}')
    ok = same_zones == 1.0 and diff.max() < 1e-4
    print('PASS' if ok else 'FAIL')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
