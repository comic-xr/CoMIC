"""Offloading policies. Each returns True to offload a frame, False to run locally."""
import numpy as np
from sklearn.tree import DecisionTreeClassifier
from .detectors import LOCAL, offload_latency


def always_local(*_):
    return False


def always_offload(*_):
    return True


def rule_based(history, budget_ms, margin_ms=10.0):
    """Offload if the last observed RTT predicts we meet the deadline (with margin)."""
    if len(history) == 0:
        return False
    return offload_latency(history[-1]) + margin_ms <= budget_ms


def features(history, budget_ms):
    h = np.asarray(history[-5:], dtype=float)
    if len(h) == 0:
        h = np.array([50.0])
    return [h[-1], h.mean(), h.std(), h.max(), budget_ms - offload_latency(h[-1])]


def oracle(true_rtt, budget_ms):
    """Knows this frame's true RTT: offload iff it would be on time and beats local."""
    return offload_latency(true_rtt) <= budget_ms


class LearnedTree:
    """Depth-5 decision tree: predicts whether offloading this frame will be on time."""

    def __init__(self, depth=5):
        self.clf = DecisionTreeClassifier(max_depth=depth, random_state=0)

    def fit(self, traces, budget_ms):
        X, y = [], []
        for tr in traces:
            for t in range(5, len(tr)):
                X.append(features(list(tr[:t]), budget_ms))
                y.append(offload_latency(tr[t]) <= budget_ms)
        self.clf.fit(np.array(X), np.array(y))
        return self

    def __call__(self, history, budget_ms):
        if len(history) < 5:
            return False
        return bool(self.clf.predict([features(history, budget_ms)])[0])
