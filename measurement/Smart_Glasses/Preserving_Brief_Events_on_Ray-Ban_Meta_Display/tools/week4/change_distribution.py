#!/usr/bin/env python3
"""Change-score distributions from DEVELOPMENT footage and candidate thresholds (Week 4, step 4).

Usage:
  python3 -I change_distribution.py [--out summary.json] [--csv scores.csv] SCENARIO=FRAME_EVENTS.jsonl [SCENARIO=FILE ...]
Several files may share a scenario (repeat the label). Inputs are per-frame ledger files written with the
`log_change_score` marker; rows carry change_score (null for the first frame of a session), w and h.

Definitions (fixed before any footage was inspected):
  * Frames are taken in arrival order (arrival_ns) within a file; the score is the one the app logged for EVERY
    arriving decoded frame, so scheduling (P0/P1 drops) does not affect it. Rows with null score are excluded.
  * Percentiles use nearest rank: sorted[ceil(p*n)-1].
  * Candidate thresholds (proposal: 70th, 85th, 95th percentile of the development difference distribution) are taken
    from the POOLED distribution of all development scenarios given. This script only reports them; selecting one
    is a separate, recorded decision made on development data only.
  * Exceedance = fraction of a scenario's frames with score > candidate threshold. For no-bottle scenarios this is the
    rate at which a threshold WOULD trigger protection without any target (false protection candidates).
  * Units: change_score is in gray levels (0..255, Week 4 step 3). The proposal's P2 score and the app's
    `p2_threshold` file use change = change_score / 255 (0..1); candidate thresholds are reported in both.
  * --csv writes every scored frame (scenario, file, session, frame_seq, arrival_ns, change_score, change) for
    external analysis; it selects nothing.
  * Size switches: frames whose (w, h) differ from the previous frame's are listed with their scores, to show whether a
    stream resolution switch produces a spike.
"""
import json, math, sys

PCTS = (0.50, 0.70, 0.85, 0.90, 0.95, 0.99)

def pct(sorted_xs, p):
    return sorted_xs[max(0, math.ceil(p * len(sorted_xs)) - 1)] if sorted_xs else None

def load(path):
    with open(path) as f:
        rows = [json.loads(l) for l in f if l.strip()]
    rows.sort(key=lambda r: r["arrival_ns"])
    return rows

def analyze(files_by_scenario):
    scen, switches = {}, []
    for name, paths in files_by_scenario.items():
        scores = []
        frames = 0
        for path in paths:
            prev_size = None
            for r in load(path):
                frames += 1
                size = (r.get("w"), r.get("h"))
                s = r.get("change_score")
                if prev_size is not None and size != prev_size:
                    switches.append({"scenario": name, "file": path.split("/")[-1], "from": list(prev_size), "to": list(size), "score": s})
                prev_size = size
                if s is not None:
                    scores.append(s)
        scores.sort()
        scen[name] = {"frames": frames, "scored": len(scores), "scores": scores}
    pooled = sorted(s for v in scen.values() for s in v["scores"])
    thr = {"p%d" % round(p * 100): pct(pooled, p) for p in (0.70, 0.85, 0.95)}
    thr_norm = {k: (None if v is None else v / 255.0) for k, v in thr.items()}
    out = {"pooled": {"scored": len(pooled), **{"p%d" % round(p * 100): pct(pooled, p) for p in PCTS}, "max": pooled[-1] if pooled else None},
           "candidate_thresholds": thr, "candidate_thresholds_normalized": thr_norm, "scenarios": {}, "size_switches": switches}
    for name, v in scen.items():
        sc = v["scores"]
        out["scenarios"][name] = {
            "frames": v["frames"], "scored": v["scored"],
            "mean": (sum(sc) / len(sc)) if sc else None, "max": sc[-1] if sc else None,
            **{"p%d" % round(p * 100): pct(sc, p) for p in PCTS},
            "exceed": {k: (sum(1 for x in sc if x > t) / len(sc) if sc else None) for k, t in thr.items()},
        }
    return out

def export_csv(files_by_scenario, path):
    """One line per scored frame; returns the number of rows written."""
    import csv
    n = 0
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["scenario", "file", "session", "frame_seq", "arrival_ns", "w", "h", "change_score", "change"])
        for name, paths in files_by_scenario.items():
            for path_in in paths:
                for r in load(path_in):
                    s = r.get("change_score")
                    if s is None:
                        continue
                    w.writerow([name, path_in.split("/")[-1], r["session"], r["frame_seq"], r["arrival_ns"],
                                r.get("w"), r.get("h"), s, "%.6f" % (s / 255.0)])
                    n += 1
    return n

def main(argv):
    out_path = None
    csv_path = None
    if "--out" in argv:
        i = argv.index("--out"); out_path = argv[i + 1]; argv = argv[:i] + argv[i + 2:]
    if "--csv" in argv:
        i = argv.index("--csv"); csv_path = argv[i + 1]; argv = argv[:i] + argv[i + 2:]
    files = {}
    for a in argv:
        name, path = a.split("=", 1)
        files.setdefault(name, []).append(path)
    res = analyze(files)
    p = res["pooled"]
    f = lambda v: "n/a" if v is None else "%.3f" % v
    print("POOLED development scores: n=%d  median %s  p70 %s  p85 %s  p90 %s  p95 %s  p99 %s  max %s"
          % (p["scored"], f(p["p50"]), f(p["p70"]), f(p["p85"]), f(p["p90"]), f(p["p95"]), f(p["p99"]), f(p["max"])))
    print("CANDIDATE THRESHOLDS (pooled percentiles, gray levels):", {k: f(v) for k, v in res["candidate_thresholds"].items()})
    print("CANDIDATE THRESHOLDS (normalized 0..1, p2_threshold file units):",
          {k: ("n/a" if v is None else "%.6f" % v) for k, v in res["candidate_thresholds_normalized"].items()})
    for name, s in res["scenarios"].items():
        print("%-18s frames %5d scored %5d  mean %s median %s p95 %s max %s | frames above p70/p85/p95: %s / %s / %s"
              % (name, s["frames"], s["scored"], f(s["mean"]), f(s["p50"]), f(s["p95"]), f(s["max"]),
                 *("n/a" if s["exceed"][k] is None else "%.1f%%" % (100 * s["exceed"][k]) for k in ("p70", "p85", "p95"))))
    for sw in res["size_switches"]:
        print("size switch in %s (%s): %s -> %s, score %s" % (sw["file"], sw["scenario"], sw["from"], sw["to"], f(sw["score"])))
    if out_path:
        with open(out_path, "w") as fh:
            json.dump(res, fh, indent=1)
    if csv_path:
        print("wrote %d scored frames to %s" % (export_csv(files, csv_path), csv_path))
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
