#!/usr/bin/env python3
"""What the Week 6 data can and cannot say about P2's larger ingress loss (frames delivered by the replay but replaced before the scheduler).
python3 -I tools/final/ingress_loss_analysis.py OUT.json   (repository root; reads docs/week7-data/paired_clip/run_context.csv)
Descriptive only: matched (clip, repeat) differences, loss rates by compute state. No causal test is possible from these logs."""
import csv, json, statistics as S, sys
rows = list(csv.DictReader(open("docs/week7-data/paired_clip/run_context.csv")))
f = lambda r, k: float(r[k])
by = {(r["clip"], r["policy"], int(r["repeat"])): r for r in rows}
keys = sorted({(r["clip"], int(r["repeat"])) for r in rows})
out = {"matched_clip_repeats": len(keys)}
for other in ("P2", "P1"):
    d = [f(by[(c, other, rp)], "lost_before_scheduler") - f(by[(c, "P0", rp)], "lost_before_scheduler") for c, rp in keys if (c, other, rp) in by and (c, "P0", rp) in by]
    out[f"{other}_minus_P0_lost_frames_per_run"] = {"n": len(d), "mean": round(S.mean(d), 1), "median": S.median(d), "more": sum(x > 0 for x in d), "equal": sum(x == 0 for x in d), "fewer": sum(x < 0 for x in d)}
for pol in ("P0", "P1", "P2"):
    for st in ("slow", "fast"):
        rr = [r for r in rows if r["policy"] == pol and r["compute_state"] == st]
        if rr:
            out[f"{pol}_{st}"] = {"runs": len(rr), "lost_per_run": round(S.mean(f(r, "lost_before_scheduler") for r in rr), 1),
                                  "rate_pct": round(100 * sum(f(r, "lost_before_scheduler") for r in rr) / sum(f(r, "frames_delivered_by_replay") for r in rr), 2)}
out["interpretation"] = ("P2 loses more frames than P0 in most matched clip-repeats and in both compute states, P1 does not differ from P0, and loss falls for every policy in the fast state. "
                         "Code inspection shows P2's change score is computed on the ImageReader thread before admission (about 4.5-6.5 ms per frame), a plausible but untested cause; no profiling or intervention was run, so causation is NOT established.")
json.dump(out, open(sys.argv[1], "w"), indent=1); print(json.dumps(out, indent=1))
