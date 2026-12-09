#!/usr/bin/env python3
"""The final comparison table (Phase 3). python3 -I tools/final/make_table.py   (repository root)
Primary table = Week 6 held-out replay (docs/week6-data/test/summary.csv, per_event.csv); numerators re-counted from per_event.csv and asserted equal.
Writes docs/final/comparison_table.md and .csv. Units are stated in every row label. Supplementary insertion results are a separate table."""
import csv, json
S = {r["policy"]: r for r in csv.DictReader(open("docs/week6-data/test/summary.csv"))}
E = list(csv.DictReader(open("docs/week6-data/test/per_event.csv")))
P = ["P0", "P1", "P2"]
for p in P:
    rows = [r for r in E if r["policy"] == p]
    assert len(rows) == 33 and sum(r["on_time"] == "True" for r in rows) == int(S[p]["on_time"]) and sum(r["detected"] == "True" for r in rows) == int(S[p]["detected"])
    assert sum(r["preserved"] == "True" for r in rows) == int(S[p]["preserved"])
f = lambda p, k, d=0: "n/a" if S[p][k] == "" else f"{float(S[p][k]):.{d}f}"
i = lambda p, k: S[p][k]
drops = {p: json.loads(S[p]["drops_by_reason"]) for p in P}
rows = [
 ("Pending capacity (frames)", ["1", "3", "2 (1 protected + 1 fallback)"]),
 ("Drop rule", ["replace pending with newest", "drop newest when full", "replace fallback; protected kept"]),
 ("Event preservation (event-runs with >= 1 event frame run through the detector, of 33)", [f"{i(p,'preserved')}/33" for p in P]),
 ("On-time detection within 1 s (event-runs, of 33)", [f"{i(p,'on_time')}/33" for p in P]),
 ("Detected at any time (event-runs, of 33)", [f"{i(p,'detected')}/33" for p in P]),
 ("Detected but late (event-runs)", [i(p, "late") for p in P]),
 ("Never detected although frames were processed (event-runs)", [i(p, "processed_not_recognized") for p in P]),
 ("Response time, detected event-runs, median / p90 (ms)", [f"{f(p,'response_ms_median')} / {f(p,'response_ms_p90')}" for p in P]),
 ("Arrival-to-result latency of processed frames, median (ms)", [f(p, "e2e_latency_ms_median") for p in P]),
 ("Queue wait of dispatched frames, median / p90 (ms)", [f"{f(p,'queue_wait_ms_median',1)} / {f(p,'queue_wait_ms_p90',1)}" for p in P]),
 ("False reports (count; per bottle-absent minute, 20.9 min)", [f"{i(p,'false_reports')}; {f(p,'false_reports_per_absent_min',2)}" for p in P]),
 ("Frames offered to the scheduler (of 32,595 delivered, 48 runs)", [f"{int(i(p,'offered')):,}" for p in P]),
 ("Frames lost before the scheduler (ingress)", [i(p, "lost_before_scheduler") for p in P]),
 ("Inference starts = frames processed (48 runs)", [f"{int(i(p,'inference_starts')):,}" for p in P]),
 ("Frames dropped / replaced by the policy, by reason", [f"{int(i(p,'dropped')):,} ({list(drops[p])[0]})" for p in P]),
 ("P2 protected-slot admissions (all / during an event)", ["n/a", "n/a", f"{i('P2','protected_admissions')} / {i('P2','protected_in_event')}"]),
 ("P2 change-score CPU time per frame on the ImageReader thread (feature_cpu_ns), median (ms)", ["n/a", "n/a", f(P[2], "feature_cpu_ms_median", 1)]),
 ("Max app-owned images / max pixel memory (MiB)", [f"{i(p,'max_owned_images')} / {f(p,'max_pixel_mib',2)}" for p in P]),
 ("Max in-flight inferences / failed inferences", [f"{i(p,'max_inflight')} / {i(p,'failed')}" for p in P]),
 ("Max replay lateness (ms)", [f(p, "max_replay_lateness_ms", 1) for p in P]),
]
with open("docs/final/comparison_table.csv", "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["measure"] + P); w.writerows(rows)
md = ["| Measure (unit) | P0 keep-latest | P1 FIFO(3) | P2 change-triggered |", "|---|---|---|---|"] + [f"| {m} | " + " | ".join(v) + " |" for m, v in rows]
open("docs/final/comparison_table.md", "w").write("\n".join(md) + "\n")
print("\n".join(md))
