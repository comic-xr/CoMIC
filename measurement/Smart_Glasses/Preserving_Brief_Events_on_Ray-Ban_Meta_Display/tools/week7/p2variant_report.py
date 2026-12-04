#!/usr/bin/env python3
"""Side-by-side summary of the R016 P2 variant dev runs (Week 7). Descriptive counts only; no significance test.

Usage: python3 -I p2variant_report.py ANNOTATIONS CLIPS_ROOT LABEL=RUNS_ROOT=METRICS_JSON [LABEL=... ...] --out OUT.json

For every label and policy: event-runs, on time / detected / preserved, first event inference and end-to-end latency medians,
processed and dropped frames by reason, protected admissions, false reports, the share of event-runs whose first post-onset
inference used a pre-event frame, and the compute state of every run (share of inferences faster than FAST_MS; a run with a
share >= FAST_SHARE is labelled `fast`). Reads the raw frame-event rows for compute state and the onset analysis, and the
week6_metrics.json written by tools/week6/week6_metrics.py for everything else.
"""
import json, os, statistics, sys
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "week5"))
import event_metrics as em  # noqa: E402

FAST_MS = 150.0
FAST_SHARE = 0.30


def med(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.median(xs), 1) if xs else None


def compute_state(rows):
    inf = [(r["inference_end_ns"] - r["inference_start_ns"]) / 1e6 for r in rows
           if r.get("outcome") == "processed" and r.get("inference_start_ns") and r.get("inference_end_ns")]
    if not inf:
        return {"inferences": 0, "fast_share": None, "median_ms": None, "state": "unknown"}
    share = sum(1 for x in inf if x < FAST_MS) / len(inf)
    return {"inferences": len(inf), "fast_share": round(share, 3), "median_ms": round(statistics.median(inf), 1),
            "state": "fast" if share >= FAST_SHARE else "slow"}


def stale_at_onset(run, ann, clips_root):
    out = []
    clip = ann[run["clip"]]
    if not clip["events"]:
        return out
    ci = em.clip_index(clips_root, run["clip"])
    rows = em.load_rows(run["dir"])
    t0 = em.replay_origin(rows, ci["offset_by_pts"])
    proc = sorted((r for r in rows if r.get("outcome") == "processed" and r.get("inference_start_ns")), key=lambda r: r["inference_start_ns"])
    for e in clip["events"]:
        first = next((f for f in ci["frames"] if f["pts_us"] >= e["start"]), None)
        if first is None or t0 is None:
            continue
        onset = t0 + first["offset_ns"]
        r = next((x for x in proc if x["inference_start_ns"] >= onset), None)
        if r is None:
            continue
        out.append("pre_event" if r["pts_us"] < e["start"] else ("in_event" if r["pts_us"] <= e["end"] else "post_event"))
    return out


def main(argv):
    out = argv[argv.index("--out") + 1]
    args = [a for i, a in enumerate(argv) if a != "--out" and (i == 0 or argv[i - 1] != "--out")]
    ann = em.load_annotations(args[0]); clips_root = args[1]
    res = {}
    for spec in args[2:]:
        label, root, mpath = spec.split("=", 2)
        met = json.load(open(mpath))
        by = defaultdict(lambda: {"runs": 0, "event_runs": 0, "on_time": 0, "detected": 0, "preserved": 0, "first_inf_ms": [],
                                  "drops": defaultdict(int), "stale": defaultdict(int), "state": defaultdict(lambda: [0, 0, 0]),
                                  "per_run_state": []})
        for e in met["events"]:
            b = by[e["policy"]]
            b["event_runs"] += 1; b["on_time"] += bool(e["on_time"]); b["detected"] += bool(e["detected"]); b["preserved"] += bool(e["preserved"])
            b["first_inf_ms"].append(e.get("first_event_inference_ms"))
        slim = {(r["clip"], r["policy"], str(r["repeat"])): r for r in met["runs"]}
        for run in em.find_runs(root):
            b = by[run["policy"]]
            b["runs"] += 1
            r = slim[(run["clip"], run["policy"], str(run["repeat"]))]
            for k, v in (r.get("drops_by_reason") or {}).items():
                b["drops"][k] += v
            cs = compute_state(em.load_rows(run["dir"]))
            b["per_run_state"].append({"clip": run["clip"], "policy": run["policy"], "repeat": run["repeat"], "order": r.get("order"), **cs})
            for s in stale_at_onset(run, ann, clips_root):
                b["stale"][s] += 1
        # on-time by compute state, from per-event rows
        state_of = {(x["clip"], str(x["repeat"]), x["policy"]): x["state"] for p in by.values() for x in p["per_run_state"]}
        for p, b in by.items():
            for e in met["events"]:
                if e["policy"] != p:
                    continue
                k = (e["clip"], str(e["repeat"]), p)
                s = state_of.get(k, "unknown")
                cell = b["state"][s]; cell[0] += 1; cell[1] += bool(e["on_time"]); cell[2] += bool(e["detected"])
        summ = {r["policy"]: r for r in met["summary"]}
        res[label] = {}
        for p, b in sorted(by.items()):
            s = summ.get(p, {})
            res[label][p] = {
                "runs": b["runs"], "event_runs": b["event_runs"], "on_time": b["on_time"], "detected": b["detected"], "preserved": b["preserved"],
                "first_event_inference_ms_median": med(b["first_inf_ms"]), "e2e_latency_ms_median": s.get("e2e_latency_ms_median"),
                "processed": s.get("processed"), "dropped": s.get("dropped"), "drops_by_reason": dict(b["drops"]),
                "protected_admissions": s.get("protected_admissions"), "false_reports": s.get("false_reports"),
                "first_post_onset_inference": dict(b["stale"]),
                "event_runs_by_compute_state": {k: {"event_runs": v[0], "on_time": v[1], "detected": v[2]} for k, v in b["state"].items()},
                "runs_by_compute_state": {st: sum(1 for x in b["per_run_state"] if x["state"] == st) for st in ("slow", "fast", "unknown")},
                "per_run_state": sorted(b["per_run_state"], key=lambda x: (x["order"] is None, x["order"])),
            }
    json.dump(res, open(out, "w"), indent=1)
    for label, pols in res.items():
        for p, v in pols.items():
            print(label, p, {k: v[k] for k in ("runs", "event_runs", "on_time", "detected", "preserved", "first_event_inference_ms_median",
                                               "e2e_latency_ms_median", "protected_admissions", "false_reports",
                                               "first_post_onset_inference", "runs_by_compute_state")})
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
