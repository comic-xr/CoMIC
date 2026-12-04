#!/usr/bin/env python3
"""Detector-bound null model for on-time recall (Week 7, R004). Descriptive, not a hypothesis test.

Usage: python3 -I detector_bound.py PER_EVENT.csv HIT_RATE.csv OUT.csv

For each policy and event run, k = number of inference results that reached the app before the 1 s deadline
(`event_results_by_deadline`, Week 6) and h = the offline-reference hit rate of that event's first 1000 ms
(`window_hit_rate`, detector_hit_rate.py). If the k frames were independent draws, P(on time) = 1 - (1-h)^k. Consecutive
frames are strongly correlated (same scene), so this OVERSTATES the chance for stationary scenes; it is a reference
level for how much of the on-time shortfall the detector alone explains, not a prediction.
"""
import csv, sys, collections

pe = list(csv.DictReader(open(sys.argv[1])))
hr = {r["clip"]: float(r["window_hit_rate"]) for r in csv.DictReader(open(sys.argv[2]))}
agg = collections.defaultdict(lambda: [0, 0.0, 0, 0])  # runs, expected on-time, observed on-time, sum k
for r in pe:
    k = int(float(r["event_results_by_deadline"] or 0)); h = hr[r["clip"]]
    a = agg[r["policy"]]
    a[0] += 1; a[1] += 1 - (1 - h) ** k; a[2] += r["on_time"] in ("True", "true", "1"); a[3] += k
with open(sys.argv[3], "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["policy", "event_runs", "mean_results_by_deadline", "expected_on_time_independent_draws", "observed_on_time"])
    for p in sorted(agg):
        n, e, o, k = agg[p]
        w.writerow([p, n, round(k / n, 2), round(e, 2), o]); print(p, n, "mean k %.2f" % (k / n), "expected %.2f" % e, "observed", o)
