"""Policy sweep: 3 networks x 5 policies x 5 deadlines x 10 seeds = 750 runs,
1,024 frames each at 10 Hz. Writes results/summary.csv and results/runs.csv.

Usage:  python -m src.run_experiments
"""
import csv, os
import numpy as np
from .network import PROFILES, rtt_trace
from .policies import always_local, always_offload, rule_based, oracle, LearnedTree
from .evaluate import on_time_map

N_FRAMES, SEEDS = 1024, range(10)
BUDGETS = [100, 125, 150, 200, 250]  # deadline sweep in ms (100-250 as in the report; exact grid assumed)
PROBE_EVERY = 5  # frames between forced probes when running locally
POLICIES = ["always_local", "always_offload", "rule_based", "learned_tree", "oracle"]


def run_policy(name, trace, budget, tree=None):
    hist, decisions, age = [], [], 0   # age = frames since the last RTT observation
    for t, rtt in enumerate(trace):
        probe = name in ("rule_based", "learned_tree") and (not hist or age >= PROBE_EVERY)
        if probe:
            d = True  # offload one frame to refresh the RTT estimate
        elif name == "always_local":
            d = always_local()
        elif name == "always_offload":
            d = always_offload()
        elif name == "rule_based":
            d = rule_based(hist, budget)
        elif name == "learned_tree":
            d = tree(hist, budget)
        else:
            d = oracle(rtt, budget)
        decisions.append(d)
        if d:
            hist.append(rtt)  # RTT is only observed when we actually offload
            age = 0
        else:
            age += 1
            if hist:
                hist.append(hist[-1])  # no new info: carry last estimate forward
    return on_time_map(decisions, trace, budget)


def main(out_dir="results"):
    os.makedirs(out_dir, exist_ok=True)
    rows = []
    for net in PROFILES:
        # Train the tree on separate seeds (100+) so test seeds are unseen.
        train = [rtt_trace(net, N_FRAMES, 100 + s) for s in range(5)]
        for budget in BUDGETS:
            tree = LearnedTree().fit(train, budget)
            for seed in SEEDS:
                trace = rtt_trace(net, N_FRAMES, seed)
                for pol in POLICIES:
                    rows.append(dict(network=net, budget_ms=budget, seed=seed, policy=pol,
                                     on_time_map=run_policy(pol, trace, budget, tree)))
    with open(f"{out_dir}/runs.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows)
    # mean over seeds
    agg = {}
    for r in rows:
        agg.setdefault((r["network"], r["budget_ms"], r["policy"]), []).append(r["on_time_map"])
    with open(f"{out_dir}/summary.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["network", "budget_ms", "policy", "mean_on_time_map"])
        for k, v in agg.items():
            w.writerow([*k, round(float(np.mean(v)), 3)])
    print(f"{len(rows)} runs written to {out_dir}/")
    for net in PROFILES:
        print(net, {p: round(float(np.mean(agg[(net, 150, p)])), 3) for p in POLICIES})


if __name__ == "__main__":
    main()
