"""Train the zone ranker (NumPy only) and export it to ONNX for the app.

Model (a DeepSets set model: every zone sees a summary of all zones):
    h_i   = relu(x_i W1 + b1)                    per zone
    g     = mean_i h_i                            context of the whole view
    s_i   = relu(h_i W2a + g W2b + b2) w3 + b3    score per zone
Loss: listwise cross-entropy between softmax(scores) and softmax(oracle gain / tau)
over the zones that still have data to send.

    python train_ranker.py                  # data/train.npz + data/val.npz -> app/public/models/ranker.onnx
"""
import argparse
import json
from pathlib import Path

import numpy as np

from vpca_common import F, FEATURE_NAMES

ROOT = Path(__file__).resolve().parent.parent
TAU = 0.1        # target sharpness: tau = TAU x max gain of the step


def load(path):
    d = np.load(path)
    X, G, M, lens = d['X'], d['G'], d['M'], d['lens']
    starts = np.r_[0, np.cumsum(lens)[:-1]]
    return [(X[s:s + n], G[s:s + n], M[s:s + n]) for s, n in zip(starts, lens)]


def init(H, rng):
    s = lambda a, b: rng.normal(0, np.sqrt(2 / a), (a, b))
    return dict(W1=s(F, H), b1=np.zeros(H), W2a=s(H, H), W2b=s(H, H) * .5, b2=np.zeros(H), w3=s(H, 1) * .5, b3=np.zeros(1))


def forward(p, X):
    pre1 = X @ p['W1'] + p['b1']; h1 = np.maximum(pre1, 0)
    g = h1.mean(0, keepdims=True)
    pre2 = h1 @ p['W2a'] + g @ p['W2b'] + p['b2']; h2 = np.maximum(pre2, 0)
    s = (h2 @ p['w3'] + p['b3'])[:, 0]
    return s, (X, pre1, h1, g, pre2, h2)


def target(G, M):
    g = np.where(M, G, -np.inf)
    t = TAU * max(g[M].max(), 1e-12)
    e = np.exp((g - g[M].max()) / t); e[~M] = 0
    return e / e.sum()


def loss_grad(p, X, G, M):
    s, (X, pre1, h1, g, pre2, h2) = forward(p, X)
    z = np.where(M, s, -np.inf); z = z - z[M].max()
    q = np.exp(z); q[~M] = 0; q /= q.sum()
    t = target(G, M)
    loss = -(t[M] * np.log(q[M] + 1e-12)).sum()
    ds = (q - t)[:, None]                                      # d loss / d s
    gr = {}
    gr['w3'] = h2.T @ ds; gr['b3'] = ds.sum(0)
    dpre2 = (ds @ p['w3'].T) * (pre2 > 0)
    gr['W2a'] = h1.T @ dpre2; gr['b2'] = dpre2.sum(0)
    gr['W2b'] = g.T @ dpre2.sum(0, keepdims=True)
    dh1 = dpre2 @ p['W2a'].T + (dpre2.sum(0, keepdims=True) @ p['W2b'].T) / len(X)
    dpre1 = dh1 * (pre1 > 0)
    gr['W1'] = X.T @ dpre1; gr['b1'] = dpre1.sum(0)
    return loss, gr


def grad_check(rng):
    p = init(8, rng)
    X = rng.random((20, F)); G = rng.random(20); M = rng.random(20) > .2
    _, gr = loss_grad(p, X, G, M)
    worst = 0
    for k in p:
        for idx in [tuple(rng.integers(0, s) for s in p[k].shape) for _ in range(3)]:
            old = p[k][idx]; e = 1e-6
            p[k][idx] = old + e; lp, _ = loss_grad(p, X, G, M)
            p[k][idx] = old - e; lm, _ = loss_grad(p, X, G, M)
            p[k][idx] = old
            num = (lp - lm) / (2 * e)
            worst = max(worst, abs(num - gr[k][idx]) / max(1e-8, abs(num) + abs(gr[k][idx])))
    return worst


def heuristic(X):
    """The app's hand-written baseline score (same formula as app/src/loader/methods.js)."""
    vis, cen, clo, loaded, goal = X[:, 0], X[:, 1], X[:, 2], X[:, 4], X[:, 5]
    pri = 1 + 3 * X[:, 8] + 2 * X[:, 9] + 3 * goal
    return (0.05 + vis * (0.25 + cen) * (0.1 + clo)) * pri * (1 - loaded)


def evaluate(score_fn, sets, k=6):
    """top-1 = model's best zone is the oracle's best; capture = oracle value of model's
    top-k picks / oracle value of the oracle's top-k picks (1.0 = as good as the oracle)."""
    top1 = cap = 0
    for X, G, M in sets:
        s = np.where(M, score_fn(X), -np.inf)
        g = np.where(M, G, -np.inf)
        top1 += int(np.argmax(s) == np.argmax(g))
        kk = min(k, int(M.sum()))
        best = np.sort(G[M])[::-1][:kk].sum()
        mine = G[np.argsort(-s)[:kk]].sum()
        cap += mine / best if best > 0 else 1
    return top1 / len(sets), cap / len(sets)


def export_onnx(p, path):
    import onnx
    from onnx import TensorProto, helper, numpy_helper
    H = p['W1'].shape[1]
    init_ = [numpy_helper.from_array(np.asarray(v, np.float32), name=k) for k, v in
             dict(W1=p['W1'], b1=p['b1'], W2a=p['W2a'], W2b=p['W2b'], b2=p['b2'], w3=p['w3'], b3=p['b3']).items()]
    nodes = [
        helper.make_node('MatMul', ['features', 'W1'], ['m1']), helper.make_node('Add', ['m1', 'b1'], ['a1']),
        helper.make_node('Relu', ['a1'], ['h1']),
        helper.make_node('ReduceMean', ['h1'], ['g'], axes=[0], keepdims=1),
        helper.make_node('MatMul', ['h1', 'W2a'], ['m2a']), helper.make_node('MatMul', ['g', 'W2b'], ['m2b']),
        helper.make_node('Add', ['m2a', 'm2b'], ['s2']), helper.make_node('Add', ['s2', 'b2'], ['a2']),
        helper.make_node('Relu', ['a2'], ['h2']),
        helper.make_node('MatMul', ['h2', 'w3'], ['m3']), helper.make_node('Add', ['m3', 'b3'], ['scores']),
    ]
    graph = helper.make_graph(nodes, 'vpca_zone_ranker',
                              [helper.make_tensor_value_info('features', TensorProto.FLOAT, ['zones', F])],
                              [helper.make_tensor_value_info('scores', TensorProto.FLOAT, ['zones', 1])], init_)
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid('', 17)], producer_name='vpca')
    model.ir_version = 8
    model.metadata_props.append(onnx.StringStringEntryProto(key='features', value=','.join(FEATURE_NAMES)))
    onnx.checker.check_model(model)
    onnx.save(model, path)
    return model


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--hidden', type=int, default=32)
    ap.add_argument('--epochs', type=int, default=12)
    ap.add_argument('--lr', type=float, default=3e-3)
    ap.add_argument('--batch', type=int, default=16)
    a = ap.parse_args()
    rng = np.random.default_rng(0)
    print(f'gradient check: max relative error {grad_check(rng):.1e}')
    train, val = load(ROOT / 'data/train.npz'), load(ROOT / 'data/val.npz')
    p = init(a.hidden, rng)
    m = {k: np.zeros_like(v) for k, v in p.items()}; v = {k: np.zeros_like(x) for k, x in p.items()}
    t = 0
    best = (-1, None)
    for ep in range(a.epochs):
        order = rng.permutation(len(train)); tot = 0
        for b in range(0, len(order), a.batch):
            acc = {k: np.zeros_like(x) for k, x in p.items()}
            for i in order[b:b + a.batch]:
                l, gr = loss_grad(p, *train[i]); tot += l
                for k in acc: acc[k] += gr[k]
            t += 1
            lr = a.lr * (0.5 * (1 + np.cos(np.pi * ep / a.epochs)))
            for k in p:
                gk = acc[k] / a.batch
                m[k] = .9 * m[k] + .1 * gk; v[k] = .999 * v[k] + .001 * gk * gk
                p[k] -= lr * (m[k] / (1 - .9 ** t)) / (np.sqrt(v[k] / (1 - .999 ** t)) + 1e-8)
        top1, cap = evaluate(lambda X: forward(p, X)[0], val)
        print(f'epoch {ep + 1:2d}  train loss {tot / len(train):.3f}   held-out: top-1 {top1:.1%}  capture {cap:.1%}')
        if cap > best[0]:
            best = (cap, {k: x.copy() for k, x in p.items()})
    p = best[1]
    h1, hc = evaluate(heuristic, val)
    m1, mc = evaluate(lambda X: forward(p, X)[0], val)
    print(f'\nheld-out datasets (never seen in training):')
    print(f'  heuristic baseline : top-1 {h1:.1%}  capture {hc:.1%}')
    print(f'  learned ranker     : top-1 {m1:.1%}  capture {mc:.1%}')

    out = ROOT / 'app/public/models'; out.mkdir(parents=True, exist_ok=True)
    export_onnx(p, out / 'ranker.onnx')
    import onnxruntime as ort
    sess = ort.InferenceSession(str(out / 'ranker.onnx'))
    X = val[0][0]
    diff = np.abs(sess.run(None, {'features': X})[0][:, 0] - forward(p, X)[0]).max()
    print(f'exported {out / "ranker.onnx"}  (ONNX Runtime vs NumPy max diff {diff:.1e})')
    json.dump(dict(features=FEATURE_NAMES, hidden=a.hidden, heldout=dict(heuristic_top1=float(h1), heuristic_capture=float(hc),
                                                                          ranker_top1=float(m1), ranker_capture=float(mc))),
              open(out / 'ranker.json', 'w'), indent=2)


if __name__ == '__main__':
    main()
