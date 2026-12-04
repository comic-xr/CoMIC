#!/usr/bin/env python3
"""Markdown tables for the three supplementary image-insertion pilots (report section 4.2). python3 -I tools/final/summarize_pilots.py OUT.md
Reads docs/week7-data/{insertion,photo,scene2}/pilot_metrics/{per_event,per_run}.csv and the clip manifests; counts full-frame bottle event-runs by event length, composite totals, false reports on controls."""
import csv, os, sys
from collections import defaultdict
V = [("insertion", "Stand-in stills"), ("photo", "Own photographs"), ("scene2", "Second scene")]
B = lambda v: v == "True"
out = []
rd = lambda p: list(csv.DictReader(open(p)))
out.append("| Dataset | Mode | Event | P0 on time | P1 on time | P2 on time | P0 detected | P1 detected | P2 detected |")
out.append("|---|---|---|---:|---:|---:|---:|---:|---:|")
fr = ["| Dataset | Policy | false reports on control and re-encode clips | negative-clip runs |", "|---|---|---|---|"]
for v, title in V:
    base = f"docs/week7-data/{v}"
    if not os.path.exists(f"{base}/pilot_metrics/per_event.csv"):
        out.append(f"| {title} | not run | | | | | | | |"); continue
    man = {r["clip_id"]: r for r in rd(f"{base}/insertion_manifest.csv")}
    c = defaultdict(lambda: [0, 0, 0])
    for r in rd(f"{base}/pilot_metrics/per_event.csv"):
        m = man[r["clip"]]
        k = (m["mode"], int(m["replaced_frames"]), r["policy"]); c[k][0] += 1; c[k][1] += B(r["on_time"]); c[k][2] += B(r["detected"])
    for mode in ("full_frame", "composite_box"):
        for n in (6, 12, 24, 36):
            cells = [c[(mode, n, p)] for p in ("P0", "P1", "P2")]
            out.append(f"| {title} | {mode} | {n} f ({n/24:.2f} s) | " + " | ".join(f"{x[1]}/{x[0]}" for x in cells) + " | " + " | ".join(f"{x[2]}/{x[0]}" for x in cells) + " |")
    runs = rd(f"{base}/pilot_metrics/per_run.csv")
    for p in ("P0", "P1", "P2"):
        neg = [r for r in runs if r["policy"] == p and r["target"] == "neg"]
        fr.append(f"| {title} | {p} | {sum(int(r['false_reports']) for r in neg)} | {len(neg)} |")
open(sys.argv[1], "w").write("\n".join(out) + "\n\n" + "\n".join(fr) + "\n")
print("\n".join(out[:12])); print("\n".join(fr[:8]))
