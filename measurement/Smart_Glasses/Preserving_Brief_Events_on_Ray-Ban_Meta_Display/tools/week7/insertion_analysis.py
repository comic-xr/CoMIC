#!/usr/bin/env python3
"""Summaries of the Week 7 image-insertion pilot replays (T1), judged against the predictions in D-W7-10.

Usage: python3 -I insertion_analysis.py PILOT_METRICS_DIR RUNS_ROOT INSERTION_DIR OUT_DIR

Inputs: PILOT_METRICS_DIR = output of week6_metrics.py on annotations_insertion.csv (per_event.csv, per_run.csv);
RUNS_ROOT = raw replay logs; INSERTION_DIR = docs/week7-data/insertion (insertion_manifest.csv, annotations_insertion.csv).
Outputs: by_condition.csv (policy x mode x duration, bottle clips: on time / detected / preserved of N event-runs),
edit_interval_p2.csv (P2: share of edit-interval frames whose change score is above threshold and how many were admitted to
the protected slot, bottle vs control), false_reports.csv, summary.json.
Unit = base clip x condition; the 3 repeats are not independent; no significance test is computed (pre-registered reading rule).
"""
import csv, glob, json, os, sys
from collections import defaultdict


def main(argv):
    met, runs_root, ins, out = argv
    os.makedirs(out, exist_ok=True)
    man = {r["clip_id"]: r for r in csv.DictReader(open(os.path.join(ins, "insertion_manifest.csv")))}
    ev = list(csv.DictReader(open(os.path.join(met, "per_event.csv"))))
    cond = defaultdict(lambda: [0, 0, 0, 0])  # n, on_time, detected, preserved
    for r in ev:
        m = man[r["clip"]]
        k = (r["policy"], m["mode"], int(m["replaced_frames"]))
        c = cond[k]; c[0] += 1; c[1] += r["on_time"] == "True"; c[2] += r["detected"] == "True"; c[3] += r["preserved"] == "True"
    with open(os.path.join(out, "by_condition.csv"), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["policy", "mode", "frames", "event_ms", "event_runs", "on_time", "detected", "preserved"])
        for (p, mo, f), c in sorted(cond.items(), key=lambda x: (x[0][1], x[0][2], x[0][0])):
            w.writerow([p, mo, f, round(f * 1000 / 24), *c])
    # per base too (to show base-specific detectability)
    base = defaultdict(lambda: [0, 0, 0])
    for r in ev:
        m = man[r["clip"]]
        k = (r["policy"], m["base_clip"], m["mode"])
        b = base[k]; b[0] += 1; b[1] += r["on_time"] == "True"; b[2] += r["detected"] == "True"
    with open(os.path.join(out, "by_base.csv"), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["policy", "base_clip", "mode", "event_runs", "on_time", "detected"])
        for k, b in sorted(base.items(), key=lambda x: (x[0][1], x[0][2], x[0][0])):
            w.writerow([*k, *b])
    # edit-interval behaviour of P2: change score vs threshold, protected admissions
    rows_out, agg = [], defaultdict(lambda: [0, 0, 0, 0])  # (mode, content) -> frames, above, admitted_protected, runs
    for stp in sorted(glob.glob(os.path.join(runs_root, "*", "P2*", "stats.json"))):
        st = json.load(open(stp)); clip = st["clip"]; m = man.get(clip)
        if m is None or m["content"] not in ("bottle", "control"):
            continue
        lo, hi = int(m["start_pts_us"]), int(m["end_pts_us"])
        fr = [json.loads(l) for p in glob.glob(os.path.join(os.path.dirname(stp), "frame_events", "*.jsonl")) for l in open(p) if l.strip()]
        inside = [r for r in fr if lo <= r["pts_us"] <= hi and r.get("change") is not None]
        above = sum(1 for r in inside if r["change"] > r["change_threshold"])
        prot = sum(1 for r in inside if r.get("p2_slot") == "protected")
        rows_out.append({"clip": clip, "mode": m["mode"], "content": m["content"], "frames": int(m["replaced_frames"]), "repeat": st["repeat"],
                         "edit_frames_seen": len(inside), "above_threshold": above, "admitted_protected": prot})
        a = agg[(m["mode"], m["content"])]; a[0] += len(inside); a[1] += above; a[2] += prot; a[3] += 1
    with open(os.path.join(out, "edit_interval_p2.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows_out[0])); w.writeheader(); w.writerows(rows_out)
    # false reports on neg clips
    fr_rows = list(csv.DictReader(open(os.path.join(met, "per_run.csv"))))
    fps = defaultdict(lambda: [0, 0])
    for r in fr_rows:
        if r["target"] == "neg":
            kind = man[r["clip"]]["content"] if r["clip"] in man else "?"
            f = fps[(r["policy"], kind)]; f[0] += 1; f[1] += int(r["false_reports"])
    with open(os.path.join(out, "false_reports.csv"), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["policy", "clip_kind", "runs", "false_reports"])
        for k, v in sorted(fps.items()):
            w.writerow([*k, *v])
    summ = {"edit_interval_p2": {f"{k[0]}/{k[1]}": {"edit_frames": v[0], "above_threshold": v[1], "admitted_protected": v[2], "runs": v[3],
                                                    "above_share": round(v[1] / v[0], 3) if v[0] else None} for k, v in sorted(agg.items())},
            "false_reports": {f"{k[0]}/{k[1]}": {"runs": v[0], "false_reports": v[1]} for k, v in sorted(fps.items())}}
    json.dump(summ, open(os.path.join(out, "summary.json"), "w"), indent=1)
    print(json.dumps(summ, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
