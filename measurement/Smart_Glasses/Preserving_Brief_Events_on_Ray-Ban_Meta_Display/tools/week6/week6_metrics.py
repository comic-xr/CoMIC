#!/usr/bin/env python3
"""Week 6 policy comparison metrics (P0 / P1 / P2) for replays of the labelled glasses clips.

Usage:
  python3 -I week6_metrics.py ANNOTATIONS.csv CLIPS_ROOT RUNS_ROOT OUT_DIR [--clips id,...] [--reference REF_ROOT]
      [--expect-runs N]

Builds on tools/week5/event_metrics.py and keeps its definitions unchanged (first event frame, 1 s deadline with
`<=`, correct detection = processed detected row with pts inside the labelled interval, false reports grouped within
0.5 s, nearest-rank percentiles). Adds, per run:
  frame accounting   frames delivered by the replay (stats.json), rows logged, processed, dropped by reason, failed,
                     stale; inference starts; completed inferences per second of replayed footage;
                     lost_before_scheduler = delivered - offered (decoded images replaced at the shared ImageReader
                     ingress before admission; the decoder itself outputs every frame).
  latency            end-to-end per processed frame = result_ns - callback_ns (the frame's replayed SDK callback,
                     i.e. its recorded arrival at the phone; includes decode, queueing, conversion and inference);
                     scheduler latency = result_ns - arrival_ns (arrival at the scheduler, after decode).
  failure class      per event: on_time, late (correct detection after the deadline), not_preserved (no event frame
                     reached inference), processed_not_recognized (>= 1 event frame was inferred, none detected),
                     replay_error (no replay origin, so no deadline can be computed).
  reference          with --reference, whether the offline reference (detector on EVERY decoded frame) detects the
                     event at all and within 1 s of the first event frame (recorded offsets), i.e. the ceiling.
  P2                 protected admissions in total, inside / outside the labelled interval; processed event frames
                     that were dispatched from the protected slot.
  scheduling delay   first_event_inference_ms = earliest inference start of any event frame - replay arrival of the
                     first event frame (how long the policy took to put the event in front of the detector).
  miss cause         (added after the held-out results were first read; attribution only, no primary metric
                     changes) for an event that is not on time: "detector" if >= 1 event frame had its result by the
                     deadline but none of those was a detection, "scheduler" if no event frame had a result by the
                     deadline. Also P2 protected admissions per minute of footage by clip type.
No confidence is inferred for frames without a qualifying detection (the detector reports only scores >= 0.5).

Writes OUT_DIR/{week6_metrics.json, summary.csv, per_run.csv, per_event.csv, per_clip.csv}. Exit status 1 when
--expect-runs is given and a policy does not have exactly that many complete runs, or a run has no replay origin.
"""
import csv, json, math, os, statistics, sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "week5"))
import event_metrics as em  # noqa: E402

POLICIES = ("P0", "P1", "P2")


def pct(xs, p):
    return em.pct(xs, p)


def ms(ns):
    return None if ns is None else ns / 1e6


def classify(ev, origin_found):
    if not origin_found:
        return "replay_error"
    if ev["on_time"]:
        return "on_time"
    if ev["detected"]:
        return "late"
    if not ev["preserved"]:
        return "not_preserved"
    return "processed_not_recognized"


def reference_ceiling(ref_root, clip_id, events, ci):
    """Offline reference outcome per event: detected at all, and first detection within 1 s (recorded offsets)."""
    path = os.path.join(ref_root, clip_id, "reference.jsonl")
    if not os.path.isfile(path):
        return [None] * len(events)
    rows = [json.loads(l) for l in open(path) if l.strip()]
    first_off = ci["frames"][0]["offset_ns"] if ci["frames"] else 0
    out = []
    for e in events:
        first = next((f for f in ci["frames"] if f["pts_us"] >= e["start"]), None)
        hits = sorted(r["offset_ms"] for r in rows if r.get("detected") and e["start"] <= r["pts_us"] <= e["end"])
        if not hits or first is None:
            out.append({"ref_detected": bool(hits), "ref_on_time": False, "ref_response_ms": None})
            continue
        resp = hits[0] - (first["offset_ns"] - first_off) / 1e6
        out.append({"ref_detected": True, "ref_on_time": resp <= em.DEADLINE_NS / 1e6, "ref_response_ms": round(resp, 1)})
    return out


def analyze(run, ann, clips_root, ref_root=None):
    base = em.analyze_run(run, ann, clips_root)
    rows = em.load_rows(run["dir"])
    st = run["stats"]
    clip = ann[run["clip"]]
    ci = em.clip_index(clips_root, run["clip"])
    proc = [r for r in rows if r.get("outcome") == "processed"]
    e2e = [r["result_ns"] - r["callback_ns"] for r in proc if r.get("callback_ns") not in (None, -1) and r.get("result_ns")]
    sched = [r["result_ns"] - r["arrival_ns"] for r in proc if r.get("result_ns") and r.get("arrival_ns")]
    drops = defaultdict(int)
    for r in rows:
        if r.get("outcome") == "dropped":
            drops[r.get("drop_reason") or "unknown"] += 1
    prot = [r for r in rows if r.get("p2_slot") == "protected"]
    prot_in = sum(1 for r in prot if em.in_any(r["pts_us"], clip["events"]))
    span_s = ci["duration_ns"] / 1e9 if ci["duration_ns"] else None
    refs = reference_ceiling(ref_root, run["clip"], clip["events"], ci) if ref_root else [None] * len(clip["events"])
    t0 = em.replay_origin(rows, ci["offset_by_pts"])
    for ev, ref, e in zip(base["events"], refs, clip["events"]):
        ev["failure_class"] = classify(ev, base["replay_origin_found"])
        ev_proc = [r for r in proc if e["start"] <= r["pts_us"] <= e["end"]]
        ev["event_frames_processed"] = len(ev_proc)
        ev["event_frames_from_protected"] = sum(1 for r in ev_proc if r.get("p2_dispatch_slot") == "protected") if run["policy"] == "P2" else None
        first = next((f for f in ci["frames"] if f["pts_us"] >= e["start"]), None)
        starts = [r["inference_start_ns"] for r in ev_proc if r.get("inference_start_ns") is not None]
        ev["first_event_inference_ms"] = (round((min(starts) - (t0 + first["offset_ns"])) / 1e6, 1)
                                          if starts and t0 is not None and first is not None else None)
        deadline = None if (t0 is None or first is None) else t0 + first["offset_ns"] + em.DEADLINE_NS
        ev["event_results_by_deadline"] = (sum(1 for r in ev_proc if r.get("result_ns") and r["result_ns"] <= deadline)
                                           if deadline is not None else None)
        if ev["failure_class"] in ("late", "processed_not_recognized", "not_preserved"):
            ev["miss_cause"] = "detector" if ev["event_results_by_deadline"] else "scheduler"
        else:
            ev["miss_cause"] = None
        ev["repeat"] = run["repeat"]
        ev["policy"] = run["policy"]
        ev["threshold"] = run["threshold"]
        if ref:
            ev.update(ref)
    base.update({
        "frames_delivered": st.get("frames_delivered"), "offered": st.get("offered"), "dispatched": st.get("dispatched"),
        "completed": st.get("completed"), "failed_inferences": st.get("failed"), "max_pending": st.get("max_pending"),
        "max_inflight": st.get("max_inflight"), "order": st.get("order"), "git_commit": st.get("git_commit"),
        "max_replay_lateness_ms": ms(st.get("max_replay_lateness_ns")), "late_over_10ms_frames": st.get("late_over_10ms_frames"),
        "suspect_dropped": st.get("suspect_dropped"),
        "processed": len(proc), "dropped": sum(drops.values()), "drops_by_reason": dict(drops),
        "lost_before_scheduler": (st["frames_delivered"] - st["offered"]) if st.get("frames_delivered") is not None and st.get("offered") is not None else None,
        "failed_rows": sum(1 for r in rows if r.get("outcome") == "failed"),
        "stale_rows": sum(1 for r in rows if r.get("outcome") == "stale"),
        "e2e_ns": e2e, "sched_latency_ns": sched,
        "e2e_ms_median": ms(em.med(e2e)), "e2e_ms_p90": ms(pct(e2e, 0.90)),
        "negative_latency_rows": sum(1 for x in e2e + sched if x < 0),
        "processing_rate_fps": (len(proc) / span_s) if span_s else None,
        "protected_in_event": prot_in, "protected_outside_event": len(prot) - prot_in,
        "clip_ns": ci["duration_ns"],
        "view": clip["events"][0]["view"] if clip["events"] else "neg-" + (clip["rows"][0].get("view") or ""),
    })
    return base


def summarize(results):
    out = []
    groups = defaultdict(list)
    for r in results:
        groups[(r["policy"], r["threshold"])].append(r)
    for (pol, thr), rs in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1] or 0)):
        evs = [e for r in rs for e in r["events"]]
        n = len(evs)
        reps = sorted({r["repeat"] for r in rs}, key=str)
        per_rep = []
        for k in reps:
            ek = [e for r in rs if r["repeat"] == k for e in r["events"]]
            per_rep.append(sum(e["on_time"] for e in ek) / len(ek) if ek else None)
        e2e = [x for r in rs for x in r["e2e_ns"]]
        sch = [x for r in rs for x in r["sched_latency_ns"]]
        waits = [x for r in rs for x in r["queue_wait_ns"]]
        resp = [e["response_ms"] for e in evs if e["response_ms"] is not None]
        neg_min = sum(r["neg_clip_ns"] for r in rs) / 60e9
        abs_min = sum(r["absent_ns"] for r in rs) / 60e9
        fr = sum(r["false_reports"] for r in rs)
        fr_neg = sum(r["false_reports"] for r in rs if r["target"] == "neg")
        feat = [x for r in rs for x in r["feature_cpu_ns"]]
        fc = defaultdict(int)
        for e in evs:
            fc[e["failure_class"]] += 1
        drops = defaultdict(int)
        for r in rs:
            for k, v in r["drops_by_reason"].items():
                drops[k] += v
        cond = defaultdict(lambda: [0, 0])
        for e in evs:
            for key in (f"dur={e['duration_class']}", f"view={e['view']}"):
                cond[key][0] += e["on_time"]
                cond[key][1] += 1
        valid_rep = [x for x in per_rep if x is not None]
        out.append({
            "policy": pol, "threshold": thr, "runs": len(rs), "repeats": len(reps), "event_runs": n,
            "on_time": sum(e["on_time"] for e in evs), "on_time_recall": (sum(e["on_time"] for e in evs) / n) if n else None,
            "on_time_recall_by_repeat": per_rep,
            "on_time_recall_repeat_min": min(valid_rep) if valid_rep else None,
            "on_time_recall_repeat_max": max(valid_rep) if valid_rep else None,
            "on_time_recall_repeat_sd": statistics.stdev(valid_rep) if len(valid_rep) > 1 else None,
            "preserved": sum(e["preserved"] for e in evs), "preservation_rate": (sum(e["preserved"] for e in evs) / n) if n else None,
            "detected": sum(e["detected"] for e in evs), "detected_rate": (sum(e["detected"] for e in evs) / n) if n else None,
            "late": fc["late"], "not_preserved": fc["not_preserved"], "processed_not_recognized": fc["processed_not_recognized"],
            "replay_error": fc["replay_error"],
            "event_frames_processed_mean": statistics.mean(e["event_frames_processed"] for e in evs) if evs else None,
            "first_event_inference_ms_median": em.med([e["first_event_inference_ms"] for e in evs if e["first_event_inference_ms"] is not None]),
            "first_event_inference_ms_p90": pct([e["first_event_inference_ms"] for e in evs if e["first_event_inference_ms"] is not None], 0.90),
            "event_frames_from_protected": sum(e["event_frames_from_protected"] or 0 for e in evs) if pol == "P2" else None,
            "not_on_time_detector_limited": sum(1 for e in evs if e.get("miss_cause") == "detector"),
            "not_on_time_scheduler_limited": sum(1 for e in evs if e.get("miss_cause") == "scheduler"),
            "event_minutes": round((sum(r["clip_ns"] for r in rs) - sum(r["absent_ns"] for r in rs)) / 60e9, 3),
            "footage_minutes": round(sum(r["clip_ns"] for r in rs) / 60e9, 3),
            "protected_per_min_by_view": ({v: round(sum(r["protected"] for r in rs if r["view"] == v) /
                                                    (sum(r["clip_ns"] for r in rs if r["view"] == v) / 60e9), 1)
                                           for v in sorted({r["view"] for r in rs})} if pol == "P2" else None),
            "response_ms_median": em.med(resp), "response_ms_p90": pct(resp, 0.90), "response_ms_p95": pct(resp, 0.95),
            "e2e_latency_ms_median": ms(em.med(e2e)), "e2e_latency_ms_p90": ms(pct(e2e, 0.90)), "e2e_latency_ms_p95": ms(pct(e2e, 0.95)),
            "sched_latency_ms_median": ms(em.med(sch)), "sched_latency_ms_p90": ms(pct(sch, 0.90)),
            "queue_wait_ms_median": ms(em.med(waits)), "queue_wait_ms_p90": ms(pct(waits, 0.90)), "queue_wait_ms_p95": ms(pct(waits, 0.95)),
            "false_reports": fr, "false_reports_in_neg_clips": fr_neg,
            "false_reports_per_neg_min": (fr_neg / neg_min) if neg_min > 0 else None,
            "false_reports_per_absent_min": (fr / abs_min) if abs_min > 0 else None,
            "neg_clip_minutes": round(neg_min, 3), "absent_minutes": round(abs_min, 3),
            "frames_delivered": sum(r["frames_delivered"] or 0 for r in rs), "offered": sum(r["offered"] or 0 for r in rs),
            "inference_starts": sum(r["inference_starts"] for r in rs), "processed": sum(r["processed"] for r in rs),
            "dropped": sum(r["dropped"] for r in rs), "drops_by_reason": dict(drops),
            "lost_before_scheduler": sum(r["lost_before_scheduler"] or 0 for r in rs),
            "failed": sum(r["failed_rows"] for r in rs), "stale": sum(r["stale_rows"] for r in rs),
            "processing_rate_fps_median": em.med([r["processing_rate_fps"] for r in rs if r["processing_rate_fps"]]),
            "max_pending": max(r["max_pending"] or 0 for r in rs), "max_inflight": max(r["max_inflight"] or 0 for r in rs),
            "max_owned_images": max(r["max_owned_images"] for r in rs), "max_pixel_mib": round(max(r["max_pixel_bytes"] for r in rs) / 2**20, 2),
            "protected_admissions": sum(r["protected"] for r in rs) if pol == "P2" else None,
            "protected_in_event": sum(r["protected_in_event"] for r in rs) if pol == "P2" else None,
            "protected_outside_event": sum(r["protected_outside_event"] for r in rs) if pol == "P2" else None,
            "feature_cpu_ms_median": ms(em.med(feat)) if pol == "P2" else None,
            "recall_by_condition": {k: f"{a}/{b}" for k, (a, b) in sorted(cond.items())},
            "negative_latency_rows": sum(r["negative_latency_rows"] for r in rs),
            "runs_without_origin": sum(not r["replay_origin_found"] for r in rs),
            "max_replay_lateness_ms": max((r["max_replay_lateness_ms"] or 0) for r in rs),
            "git_commits": sorted({str(r["git_commit"]) for r in rs}),
        })
    return out


def per_clip(results):
    """Clip x policy pairing: on-time / preserved / detected counts over repeats, per positive event."""
    cells = defaultdict(lambda: defaultdict(list))
    for r in results:
        for e in r["events"]:
            cells[(r["clip"], e["event"], e["view"], e["duration_class"], e["visible_ms"])][r["policy"]].append(e)
    rows = []
    for (clip, k, view, dur, vis), byp in sorted(cells.items()):
        row = {"clip_id": clip, "event": k, "view": view, "duration_class": dur, "visible_ms": vis}
        for p in POLICIES:
            es = byp.get(p, [])
            row[f"{p}_on_time"] = f"{sum(e['on_time'] for e in es)}/{len(es)}" if es else ""
            row[f"{p}_preserved"] = f"{sum(e['preserved'] for e in es)}/{len(es)}" if es else ""
            row[f"{p}_detected"] = f"{sum(e['detected'] for e in es)}/{len(es)}" if es else ""
            resp = [e["response_ms"] for e in es if e["response_ms"] is not None]
            row[f"{p}_response_ms_median"] = em.med(resp)
            row[f"{p}_classes"] = ",".join(e["failure_class"] for e in sorted(es, key=lambda e: str(e["repeat"])))
        any_e = next(iter(byp.values()))[0]
        row["ref_detected"] = any_e.get("ref_detected")
        row["ref_on_time"] = any_e.get("ref_on_time")
        row["ref_response_ms"] = any_e.get("ref_response_ms")
        rows.append(row)
    return rows


def write_csv(path, rows, cols=None):
    cols = cols or (list(rows[0].keys()) if rows else [])
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in r.items()})


def main(argv):
    args = list(argv)
    opts = {}
    for k in ("--clips", "--reference", "--expect-runs"):
        if k in args:
            i = args.index(k); opts[k] = args[i + 1]; del args[i:i + 2]
    if len(args) != 4:
        print(__doc__)
        return 2
    ann_p, clips_root, runs_root, out_dir = args
    os.makedirs(out_dir, exist_ok=True)
    ann = em.load_annotations(ann_p)
    filt = set(opts["--clips"].split(",")) if "--clips" in opts else None
    results = []
    for run in em.find_runs(runs_root):
        if filt and run["clip"] not in filt:
            continue
        if run["clip"] not in ann:
            print(f"WARNING: {run['clip']} has no annotation; skipped", file=sys.stderr)
            continue
        results.append(analyze(run, ann, clips_root, opts.get("--reference")))
    summary = summarize(results)
    pc = per_clip(results)
    events = [dict(e, clip=r["clip"]) for r in results for e in r["events"]]
    slim = [{k: v for k, v in r.items() if k not in ("queue_wait_ns", "feature_cpu_ns", "sched_ns", "e2e_ns", "sched_latency_ns", "events")}
            for r in results]
    with open(os.path.join(out_dir, "week6_metrics.json"), "w") as fh:
        json.dump({"summary": summary, "per_clip": pc, "runs": slim, "events": events}, fh, indent=1)
    write_csv(os.path.join(out_dir, "summary.csv"), summary)
    write_csv(os.path.join(out_dir, "per_run.csv"), sorted(slim, key=lambda r: (r["clip"], r["policy"], str(r["repeat"]))))
    write_csv(os.path.join(out_dir, "per_event.csv"), sorted(events, key=lambda e: (e["clip"], e["policy"], str(e["repeat"]))))
    write_csv(os.path.join(out_dir, "per_clip.csv"), pc)
    for s in summary:
        print(json.dumps({k: s[k] for k in ("policy", "threshold", "runs", "event_runs", "on_time", "on_time_recall",
                                            "preserved", "detected", "e2e_latency_ms_median", "false_reports", "processed",
                                            "dropped", "protected_admissions")}))
    ok = True
    if "--expect-runs" in opts:
        want = int(opts["--expect-runs"])
        for p in POLICIES:
            got = sum(1 for r in results if r["policy"] == p)
            if got != want:
                print(f"INCOMPLETE: {p} has {got} runs, expected {want}")
                ok = False
    if any(not r["replay_origin_found"] for r in results):
        print("ERROR: runs without replay origin")
        ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
