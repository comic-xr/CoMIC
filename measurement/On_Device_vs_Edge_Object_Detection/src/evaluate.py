"""On-time mAP: a frame's detection counts only if it arrives within the deadline;
late frames count as no detection (score 0)."""
import numpy as np
from .detectors import LOCAL, EDGE, offload_latency


def on_time_map(decisions, rtts, budget_ms):
    scores = []
    for off, rtt in zip(decisions, rtts):
        if off:
            on_time = offload_latency(rtt) <= budget_ms
            scores.append(EDGE["map50_95"] if on_time else 0.0)
        else:
            on_time = LOCAL["latency_ms"] <= budget_ms
            scores.append(LOCAL["map50_95"] if on_time else 0.0)
    return float(np.mean(scores))
