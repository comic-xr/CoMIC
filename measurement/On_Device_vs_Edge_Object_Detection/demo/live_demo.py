"""Live demo: on-device vs edge-offloaded object detection under changing networks.

Streams frames at 10 Hz (adjustable) and shows, for each frame, where each policy
ran the detector (LOCAL / EDGE), whether the result was on time, and the running
on-time mAP. Uses the same simulator and policies as src/run_experiments.py.

Usage (from the repo folder):
  python demo/live_demo.py --network cellular --deadline 150
  python demo/live_demo.py --network jittery_wifi --speed 2 --frames 200
  python demo/live_demo.py --switch          # stable -> jittery -> cellular mid-run
"""
import argparse, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from src.network import PROFILES, rtt_trace
from src.policies import always_local, always_offload, rule_based, oracle, LearnedTree
from src.detectors import LOCAL, EDGE, offload_latency

G, R, Y, B, D, X = "\033[92m", "\033[91m", "\033[93m", "\033[1m", "\033[90m", "\033[0m"
NAMES = ["always_local", "always_offload", "rule_based", "learned_tree", "oracle"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--network", default="cellular", choices=list(PROFILES))
    ap.add_argument("--deadline", type=float, default=150.0, help="deadline in ms")
    ap.add_argument("--frames", type=int, default=150)
    ap.add_argument("--speed", type=float, default=1.0, help="1 = real time (10 Hz)")
    ap.add_argument("--switch", action="store_true", help="change network every third of the run")
    ap.add_argument("--seed", type=int, default=3)
    a = ap.parse_args()

    order = ["stable_wifi", "jittery_wifi", "cellular"]
    if a.switch:
        n = a.frames // 3
        trace = np.concatenate([rtt_trace(p, n, a.seed + i) for i, p in enumerate(order)])
        net_at = lambda t: order[min(t // n, 2)]
    else:
        trace = rtt_trace(a.network, a.frames, a.seed)
        net_at = lambda t: a.network
    print("Training the decision tree on simulated traces...")
    train = [rtt_trace(p, 1024, 100 + s) for p in order for s in range(3)]
    tree = LearnedTree().fit(train, a.deadline)

    hist = {p: [] for p in NAMES}; age = {p: 0 for p in NAMES}
    score = {p: [] for p in NAMES}
    print(f"\n{B}Live demo{X}: deadline {a.deadline:.0f} ms | local YOLOv8n {LOCAL['latency_ms']:.0f} ms "
          f"mAP {LOCAL['map50_95']} | edge YOLOv8x mAP {EDGE['map50_95']}\n")
    print(f"{'frame':>5} {'network':<13}{'RTT':>6}  " + "".join(f"{p:<16}" for p in NAMES))
    for t, rtt in enumerate(trace):
        cells = []
        for p in NAMES:
            probe = p in ("rule_based", "learned_tree") and (not hist[p] or age[p] >= 5)
            if probe or p == "always_offload":
                off = True
            elif p == "always_local":
                off = False
            elif p == "rule_based":
                off = rule_based(hist[p], a.deadline)
            elif p == "learned_tree":
                off = tree(hist[p], a.deadline)
            else:
                off = oracle(rtt, a.deadline)
            lat = offload_latency(rtt) if off else LOCAL["latency_ms"]
            ok = lat <= a.deadline
            score[p].append((EDGE if off else LOCAL)["map50_95"] if ok else 0.0)
            if off:
                hist[p].append(rtt); age[p] = 0
            else:
                age[p] += 1
                if hist[p]: hist[p].append(hist[p][-1])
            tag = ("EDGE " if off else "LOCAL") + f" {lat:4.0f}ms"
            cells.append(f"{G if ok else R}{tag}{X} {'✓' if ok else '✗'}  ")
        print(f"{t:>5} {net_at(t):<13}{rtt:6.0f}  " + "".join(cells), flush=True)
        if (t + 1) % 25 == 0 or t == len(trace) - 1:
            print(f"{D}   running on-time mAP: " + "  ".join(f"{p}={np.mean(score[p]):.3f}" for p in NAMES) + X, flush=True)
        time.sleep(0.1 / a.speed)
    print(f"\n{B}Final on-time mAP (deadline {a.deadline:.0f} ms){X}")
    for p in sorted(NAMES, key=lambda q: -np.mean(score[q])):
        print(f"  {p:<15} {np.mean(score[p]):.3f}")


if __name__ == "__main__":
    main()
