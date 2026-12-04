#!/usr/bin/env python3
"""Event-level metrics for replays of labelled glasses clips (Week 5 calibration, Week 6 comparison).

Usage:
  python3 -I event_metrics.py ANNOTATIONS.csv CLIPS_ROOT RUNS_ROOT [--json out.json] [--clips id,id,...]

ANNOTATIONS.csv  dataset_split.py columns (clip_id, session, target, duration_class, view, event_start_pts_us,
                 event_end_pts_us). One row per clip; a clip used for pipeline dry runs may have several pos rows
                 (one per event) when --allow-multi is given.
CLIPS_ROOT       folder holding the recorded clips (<clip_id>/frames.rbf), used for each frame's recorded offset.
RUNS_ROOT        output of Week5ReplayTest mode=replay: <clip_id>/<run_name>/{stats.json, frame_events/*.jsonl}.

Definitions (fixed before any Week 5 footage was recorded; proposal section 5):
  first event frame  the first RECEIVED frame of the clip with pts >= event_start_pts_us. Its replay arrival time is
                     t0 + offset(first frame), where offset is the recorded callback offset and t0 the run's replay
                     origin, estimated as the median of (callback_ns - offset) over the run's rows (rows exist only for
                     frames that reached the scheduler; this recovers the time of frames that did not).
  correct detection  a PROCESSED row with detected=true whose frame pts lies in [event_start, event_end].
  on-time            first correct result_ns <= first-event-frame arrival + 1 s (the project deadline).
  response time      first correct result_ns - first-event-frame arrival, for detected events (late ones included,
                     flagged); missed events are counted separately, never averaged in.
  preserved          >= 1 event frame reached inference (scheduling outcome, independent of recognition).
  false report       a processed detected=true row whose frame lies OUTSIDE every annotated event interval of its clip
                     (whole negative clips, and before/after the event in positive clips). Reports are grouped by
                     result time: a report within 0.5 s of the previous counted report of the same run is not counted
                     again. Rates are per minute of footage: `neg_clip_minutes` (negative clips only, the proposal's
                     denominator) and `absent_minutes` (all target-absent time).
  overhead           P2 feature CPU time per frame (feature_cpu_ns), scheduler admission time (sched_ns), inference
                     starts, queue wait (dispatch_ns - arrival_ns), max owned images / pixel bytes.
Percentiles: nearest rank, sorted[ceil(p*n)-1]. Runs are grouped by (policy, threshold); repeats are pooled per event
and also reported per repeat.
"""
import csv, glob, json, math, os, statistics, sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from clip_tool import read_clip  # noqa: E402

DEADLINE_NS = 1_000_000_000
GROUP_NS = 500_000_000


def pct(xs, p):
    if not xs:
        return None
    s = sorted(xs)
    return s[max(0, math.ceil(p * len(s)) - 1)]


def med(xs):
    return statistics.median(xs) if xs else None


def load_annotations(path, allow_multi=False):
    with open(path, newline="") as fh:
        rows = [{k: (v or "").strip() for k, v in r.items()} for r in csv.DictReader(fh)]
    clips = defaultdict(lambda: {"target": None, "events": [], "rows": []})
    for r in rows:
        c = clips[r["clip_id"]]
        if c["rows"] and not allow_multi:
            raise ValueError(f"duplicate clip_id {r['clip_id']} (use --allow-multi only for dry runs)")
        if c["target"] and c["target"] != r["target"]:
            raise ValueError(f"{r['clip_id']}: mixed pos/neg rows")
        c["target"] = r["target"]
        c["rows"].append(r)
        if r["target"] == "pos":
            c["events"].append({"start": int(r["event_start_pts_us"]), "end": int(r["event_end_pts_us"]),
                                "duration_class": r.get("duration_class", ""), "view": r.get("view", ""),
                                "session": r.get("session", "")})
    return dict(clips)


def load_rows(run_dir):
    rows = []
    for f in sorted(glob.glob(os.path.join(run_dir, "frame_events", "*.jsonl"))):
        with open(f) as fh:
            rows += [json.loads(l) for l in fh if l.strip()]
    return rows


def find_runs(runs_root):
    out = []
    for st in sorted(glob.glob(os.path.join(runs_root, "*", "*", "stats.json"))):
        with open(st) as fh:
            s = json.load(fh)
        out.append({"dir": os.path.dirname(st), "clip": s["clip"], "policy": s["policy"],
                    "threshold": s.get("threshold"), "repeat": s.get("repeat"), "stats": s})
    return out


def clip_index(clips_root, clip_id, cache={}):
    key = (clips_root, clip_id)
    if key not in cache:
        fr = [r for r in read_clip(os.path.join(clips_root, clip_id)) if not r["config"]]
        cache[key] = {"frames": fr, "offset_by_pts": {r["pts_us"]: r["offset_ns"] for r in fr},
                      "duration_ns": (fr[-1]["offset_ns"] - fr[0]["offset_ns"]) if len(fr) > 1 else 0}
    return cache[key]


def replay_origin(rows, offset_by_pts):
    d = [r["callback_ns"] - offset_by_pts[r["pts_us"]] for r in rows
         if r.get("callback_ns") not in (None, -1) and r["pts_us"] in offset_by_pts]
    return med(d)


def in_any(pts, events):
    return any(e["start"] <= pts <= e["end"] for e in events)


def analyze_run(run, ann, clips_root):
    ci = clip_index(clips_root, run["clip"])
    rows = load_rows(run["dir"])
    t0 = replay_origin(rows, ci["offset_by_pts"])
    clip = ann[run["clip"]]
    proc_det = sorted((r for r in rows if r.get("outcome") == "processed" and r.get("detected")),
                      key=lambda r: r["result_ns"])
    events = []
    for k, e in enumerate(clip["events"]):
        first = next((f for f in ci["frames"] if f["pts_us"] >= e["start"]), None)
        arrive = None if (first is None or t0 is None) else t0 + first["offset_ns"]
        ev_rows = [r for r in rows if e["start"] <= r["pts_us"] <= e["end"]]
        correct = [r for r in proc_det if e["start"] <= r["pts_us"] <= e["end"]]
        first_ok = correct[0]["result_ns"] if correct else None
        resp = None if (first_ok is None or arrive is None) else first_ok - arrive
        events.append({"clip": run["clip"], "event": k, "duration_class": e["duration_class"], "view": e["view"],
                       "visible_ms": round((e["end"] - e["start"]) / 1000, 1),
                       "frames_offered": len(ev_rows),
                       "preserved": any(r.get("inference_start_ns") is not None for r in ev_rows),
                       "detected": bool(correct), "on_time": resp is not None and resp <= DEADLINE_NS,
                       "response_ms": None if resp is None else round(resp / 1e6, 1),
                       "detected_frames": len(correct)})
    fr_rows = [r for r in proc_det if not in_any(r["pts_us"], clip["events"])]
    reports, last = 0, None
    for r in fr_rows:
        if last is None or r["result_ns"] - last > GROUP_NS:
            reports += 1
            last = r["result_ns"]
    dur = ci["duration_ns"]
    if clip["events"]:
        vis = sum(max(0, e["end"] - e["start"]) * 1000 for e in clip["events"])
        absent_ns = max(0, dur - vis)
    else:
        absent_ns = dur
    waits = [r["dispatch_ns"] - r["arrival_ns"] for r in rows if r.get("dispatch_ns") is not None]
    return {
        "clip": run["clip"], "policy": run["policy"], "threshold": run["threshold"], "repeat": run["repeat"],
        "target": clip["target"], "rows": len(rows), "replay_origin_found": t0 is not None, "events": events,
        "false_reports": reports, "false_report_rows": len(fr_rows),
        "neg_clip_ns": dur if clip["target"] == "neg" else 0, "absent_ns": absent_ns,
        "inference_starts": sum(1 for r in rows if r.get("inference_start_ns") is not None),
        "queue_wait_ns": waits,
        "feature_cpu_ns": [r["feature_cpu_ns"] for r in rows if r.get("feature_cpu_ns") not in (None, -1)],
        "sched_ns": [r["sched_ns"] for r in rows if r.get("sched_ns") is not None],
        "max_owned_images": max((r.get("owned_images") or 0 for r in rows), default=0),
        "max_pixel_bytes": max((r.get("pixel_bytes") or 0 for r in rows), default=0),
        "protected": sum(1 for r in rows if r.get("p2_slot") == "protected"),
    }


def summarize(results):
    groups = defaultdict(list)
    for r in results:
        groups[(r["policy"], r["threshold"])].append(r)
    out = []
    for (pol, thr), rs in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1] or 0)):
        evs = [e for r in rs for e in r["events"]]
        n = len(evs)
        cond = defaultdict(lambda: [0, 0])
        for e in evs:
            for key in (f"dur={e['duration_class']}", f"view={e['view']}"):
                cond[key][0] += e["on_time"]
                cond[key][1] += 1
        neg_min = sum(r["neg_clip_ns"] for r in rs) / 60e9
        abs_min = sum(r["absent_ns"] for r in rs) / 60e9
        fr = sum(r["false_reports"] for r in rs)
        fr_neg = sum(r["false_reports"] for r in rs if r["target"] == "neg")
        resp = [e["response_ms"] for e in evs if e["response_ms"] is not None]
        feat = [x for r in rs for x in r["feature_cpu_ns"]]
        waits = [x for r in rs for x in r["queue_wait_ns"]]
        reps = defaultdict(list)
        for e in ({**e, "repeat": r["repeat"]} for r in rs for e in r["events"]):
            reps[e["repeat"]].append(e["on_time"])
        out.append({
            "policy": pol, "threshold": thr, "runs": len(rs), "events": n,
            "on_time": sum(e["on_time"] for e in evs), "on_time_recall": (sum(e["on_time"] for e in evs) / n) if n else None,
            "detected": sum(e["detected"] for e in evs), "preserved": sum(e["preserved"] for e in evs),
            "missed": sum(not e["detected"] for e in evs),
            "late": sum(e["detected"] and not e["on_time"] for e in evs),
            "response_ms_median": med(resp), "response_ms_p95": pct(resp, 0.95),
            "recall_by_condition": {k: f"{a}/{b}" for k, (a, b) in sorted(cond.items())},
            "recall_by_repeat": {str(k): f"{sum(v)}/{len(v)}" for k, v in sorted(reps.items(), key=lambda kv: str(kv[0]))},
            "false_reports": fr, "false_reports_in_neg_clips": fr_neg,
            "false_reports_per_neg_min": (fr_neg / neg_min) if neg_min > 0 else None,
            "false_reports_per_absent_min": (fr / abs_min) if abs_min > 0 else None,
            "neg_clip_minutes": round(neg_min, 3), "absent_minutes": round(abs_min, 3),
            "inference_starts": sum(r["inference_starts"] for r in rs),
            "queue_wait_ms_median": None if not waits else med(waits) / 1e6,
            "queue_wait_ms_p95": None if not waits else pct(waits, 0.95) / 1e6,
            "feature_cpu_ms_median": None if not feat else med(feat) / 1e6,
            "feature_cpu_ms_p95": None if not feat else pct(feat, 0.95) / 1e6,
            "max_owned_images": max(r["max_owned_images"] for r in rs),
            "max_pixel_mib": round(max(r["max_pixel_bytes"] for r in rs) / 2**20, 2),
            "protected_admissions": sum(r["protected"] for r in rs),
            "runs_without_origin": sum(not r["replay_origin_found"] for r in rs),
        })
    return out


def evaluate(ann_path, clips_root, runs_root, clip_filter=None, allow_multi=False):
    ann = load_annotations(ann_path, allow_multi)
    results = []
    for run in find_runs(runs_root):
        if clip_filter and run["clip"] not in clip_filter:
            continue
        if run["clip"] not in ann:
            print(f"WARNING: {run['clip']} has no annotation; skipped", file=sys.stderr)
            continue
        results.append(analyze_run(run, ann, clips_root))
    return results, summarize(results)


def main(argv):
    args = list(argv)
    out, filt, multi = None, None, False
    if "--json" in args:
        i = args.index("--json"); out = args[i + 1]; del args[i:i + 2]
    if "--clips" in args:
        i = args.index("--clips"); filt = set(args[i + 1].split(",")); del args[i:i + 2]
    if "--allow-multi" in args:
        args.remove("--allow-multi"); multi = True
    if len(args) != 3:
        print(__doc__)
        return 2
    results, summary = evaluate(args[0], args[1], args[2], filt, multi)
    for s in summary:
        print(json.dumps(s))
    if out:
        with open(out, "w") as fh:
            json.dump({"summary": summary, "runs": [{k: v for k, v in r.items() if k not in ("queue_wait_ns", "feature_cpu_ns", "sched_ns")}
                                                    for r in results]}, fh, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
