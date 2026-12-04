#!/usr/bin/env python3
"""Event-level and policy-behaviour metrics for the controlled labelled image-sequence workload.

Usage: python3 -I coco_event_metrics.py RUN_DIR [RUN_DIR ...] [--json out.json]
Each RUN_DIR holds inputs.jsonl, truth.jsonl, frame_events/*.jsonl, reference.json, env.json (see
CocoWorkloadExperimentTest). Definitions are fixed here, before any experiment result was inspected:

  event preserved   >= 1 frame of the ground-truth event reached inference (row has inference_start_ns).
  event detected    >= 1 PROCESSED frame of the event has detected=true (bottle score >= 0.5).
                    Preservation is a scheduling outcome; detection also needs the model to recognise the image.
  on-time detected  as 'detected', and that result_ns <= first event frame's actual arrival_ns + 1 s
                    (the proposal's one-second deadline; a project setting, not a universal requirement).
  reference         the same fixed detector run once on the event's source image (offline, no scheduling):
                    events whose image the model cannot recognise are reported separately.
  admitted          frame was dispatched or retained on arrival (admission in {dispatched, pending}).
                    P0 may still replace a retained frame later; P1 drops the NEW frame when full.
Percentiles use nearest rank: sorted[ceil(p*n)-1]. Arrival->dispatch is over dispatched frames, arrival->result
over processed frames. Queue occupancy is the pending depth sampled at each frame's arrival.
"""
import glob, json, math, os, statistics, sys

def pct(xs, p):
    if not xs:
        return None
    s = sorted(xs)
    return s[max(0, math.ceil(p * len(s)) - 1)]

def med(xs):
    return statistics.median(xs) if xs else None

def load_jsonl(path):
    with open(path) as f:
        return [json.loads(l) for l in f if l.strip()]

def analyze_run(d):
    truth = load_jsonl(os.path.join(d, "truth.jsonl"))
    inputs = load_jsonl(os.path.join(d, "inputs.jsonl"))
    rows = [r for f in sorted(glob.glob(os.path.join(d, "frame_events", "*.jsonl"))) for r in load_jsonl(f)]
    ref = {r["image_id"]: r for r in load_jsonl(os.path.join(d, "reference.json"))}
    with open(os.path.join(d, "env.json")) as f:
        env = json.load(f)
    by_pts = {r["pts_us"]: r for r in rows}
    policy = env["policy"]
    events = {}
    for t in truth:
        if t["event_id"] > 0:
            events.setdefault(t["event_id"], []).append(t)
    ev_out = []
    for eid, frames in sorted(events.items()):
        frames.sort(key=lambda t: t["frame_index"])
        rs = [by_pts[t["pts_us"]] for t in frames]
        first_arr = rs[0]["arrival_ns"]
        reached = [r for r in rs if r.get("inference_start_ns") is not None]
        det = [r for r in rs if r["outcome"] == "processed" and r.get("detected")]
        first_det = min((r["result_ns"] for r in det), default=None)
        img = frames[0]["image_id"]
        ev_out.append({
            "event_id": eid, "duration_class": frames[0]["duration_class"], "image_id": img, "frames": len(frames),
            "preserved": bool(reached), "frames_reaching_inference": len(reached),
            "detected": bool(det),
            "on_time": first_det is not None and first_det - first_arr <= 1_000_000_000,
            "response_ms": None if first_det is None else (first_det - first_arr) / 1e6,
            "reference_detected": bool(ref[img]["detected"]),
        })
    n = len(rows)
    dispatched = [r for r in rows if r.get("dispatch_ns") is not None]
    processed = [r for r in rows if r["outcome"] == "processed"]
    a2d = [(r["dispatch_ns"] - r["arrival_ns"]) / 1e6 for r in dispatched]
    a2r = [(r["result_ns"] - r["arrival_ns"]) / 1e6 for r in processed]
    inf = [r["inference_ms"] for r in processed if r.get("inference_ms") is not None]
    conv = [r["convert_ms"] for r in processed if r.get("convert_ms") is not None]
    depth = [r["depth_at_arrival"] for r in rows]
    late = [i["lateness_ns"] / 1e6 for i in inputs]
    drops = {}
    for r in rows:
        if r["outcome"] == "dropped":
            drops[r["drop_reason"]] = drops.get(r["drop_reason"], 0) + 1
    hist = {}
    for x in depth:
        hist[x] = hist.get(x, 0) + 1
    return {
        "dir": d, "policy": policy, "run": env["run"], "input_frames": len(inputs), "ledger_rows": n,
        "admitted": sum(r["admission"] in ("dispatched", "pending") for r in rows),
        "dispatched": len(dispatched), "processed": len(processed),
        "outcomes": {k: sum(r["outcome"] == k for r in rows) for k in sorted({r["outcome"] for r in rows})},
        "drop_reasons": drops, "latest_replaced": drops.get("latest_replaced", 0), "queue_full": drops.get("queue_full", 0),
        "fallback_replaced": drops.get("fallback_replaced", 0),
        "completion_rate": len(processed) / len(dispatched) if dispatched else None,
        "a2d_median_ms": med(a2d), "a2d_p95_ms": pct(a2d, 0.95), "a2r_median_ms": med(a2r), "a2r_p95_ms": pct(a2r, 0.95),
        "inference_median_ms": med(inf), "inference_p95_ms": pct(inf, 0.95), "convert_median_ms": med(conv),
        "depth_hist": dict(sorted(hist.items())), "depth_max": max(depth) if depth else None,
        "depth_mean": statistics.mean(depth) if depth else None,
        "lateness_max_ms": max(late) if late else None, "lateness_over_10ms": sum(x > 10 for x in late),
        "events": ev_out,
        "_a2d": a2d, "_a2r": a2r, "_inf": inf,
    }

def input_equality(dirs):
    """True if truth and scheduler input (minus measured lateness) are identical in every run."""
    def norm(path, strip):
        out = []
        with open(path) as f:
            for l in f:
                if l.strip():
                    o = json.loads(l)
                    for k in strip:
                        o.pop(k, None)
                    out.append(o)
        return out
    t = [norm(os.path.join(d, "truth.jsonl"), []) for d in dirs]
    i = [norm(os.path.join(d, "inputs.jsonl"), ["lateness_ns"]) for d in dirs]
    return all(x == t[0] for x in t) and all(x == i[0] for x in i), len(t[0]), len({o["pixel_crc"] for o in i[0]})

def rate(k, n):
    return "%d/%d (%.1f%%)" % (k, n, 100.0 * k / n) if n else "n/a"

def summarize(runs):
    out = {}
    for pol in sorted({r["policy"] for r in runs}):
        rs = [r for r in runs if r["policy"] == pol]
        evs = [e for r in rs for e in r["events"]]
        def ev_rates(sub):
            return {"events": len(sub), "preserved": sum(e["preserved"] for e in sub), "detected": sum(e["detected"] for e in sub),
                    "on_time": sum(e["on_time"] for e in sub)}
        out[pol] = {
            "runs": len(rs), "all": ev_rates(evs),
            "0.5s": ev_rates([e for e in evs if e["duration_class"] == "0.5s"]),
            "1.5s": ev_rates([e for e in evs if e["duration_class"] == "1.5s"]),
            "reference_detectable": ev_rates([e for e in evs if e["reference_detected"]]),
            "reference_not_detectable": ev_rates([e for e in evs if not e["reference_detected"]]),
            "per_run_preserved": [sum(e["preserved"] for e in r["events"]) for r in rs],
            "per_run_detected": [sum(e["detected"] for e in r["events"]) for r in rs],
            "pooled_a2d_median_ms": med(sum((r["_a2d"] for r in rs), [])), "pooled_a2d_p95_ms": pct(sum((r["_a2d"] for r in rs), []), 0.95),
            "pooled_a2r_median_ms": med(sum((r["_a2r"] for r in rs), [])), "pooled_a2r_p95_ms": pct(sum((r["_a2r"] for r in rs), []), 0.95),
            "pooled_inference_median_ms": med(sum((r["_inf"] for r in rs), [])),
            "pooled_inference_p95_ms": pct(sum((r["_inf"] for r in rs), []), 0.95),
        }
    return out

def fmt(v, nd=1):
    return "n/a" if v is None else ("%.*f" % (nd, v) if isinstance(v, float) else str(v))

def main(argv):
    jpath = None
    if "--json" in argv:
        k = argv.index("--json"); jpath = argv[k + 1]; argv = argv[:k] + argv[k + 2:]
    dirs = argv
    runs = sorted((analyze_run(d) for d in dirs), key=lambda r: (r["policy"], r["run"]))
    same, nframes, ncrc = input_equality(dirs)
    print("INPUT EQUALITY across %d runs (truth + inputs minus lateness): %s  [%d frames, %d distinct pixel CRCs]" % (len(dirs), "PASS" if same else "FAIL", nframes, ncrc))
    print("\nPER RUN")
    for r in runs:
        ev = r["events"]
        print("%s run%s: input %d admitted %d dispatched %d processed %d | replaced %d queue_full %d fallback_replaced %d | completion %s | events preserved %d/%d detected %d/%d on-time %d/%d"
              % (r["policy"], r["run"], r["input_frames"], r["admitted"], r["dispatched"], r["processed"], r["latest_replaced"], r["queue_full"], r["fallback_replaced"],
                 fmt(r["completion_rate"], 3), sum(e["preserved"] for e in ev), len(ev), sum(e["detected"] for e in ev), len(ev), sum(e["on_time"] for e in ev), len(ev)))
        print("   a2d med/p95 %s/%s ms | a2r med/p95 %s/%s ms | inference med/p95 %s/%s ms | convert med %s ms"
              % (fmt(r["a2d_median_ms"]), fmt(r["a2d_p95_ms"]), fmt(r["a2r_median_ms"]), fmt(r["a2r_p95_ms"]), fmt(r["inference_median_ms"]), fmt(r["inference_p95_ms"]), fmt(r["convert_median_ms"])))
        print("   depth@arrival hist %s max %s mean %s | replay lateness max %s ms, >10ms: %d | outcomes %s"
              % (r["depth_hist"], r["depth_max"], fmt(r["depth_mean"], 2), fmt(r["lateness_max_ms"], 2), r["lateness_over_10ms"], r["outcomes"]))
    summ = summarize(runs)
    print("\nPER POLICY (events pooled over runs; each run has the same events)")
    for pol, s in summ.items():
        print("%s (%d runs)" % (pol, s["runs"]))
        for k in ("all", "0.5s", "1.5s", "reference_detectable", "reference_not_detectable"):
            e = s[k]
            print("   %-24s events %3d  preserved %s  detected %s  on-time %s" % (k, e["events"], rate(e["preserved"], e["events"]), rate(e["detected"], e["events"]), rate(e["on_time"], e["events"])))
        print("   per-run preserved %s detected %s" % (s["per_run_preserved"], s["per_run_detected"]))
        print("   pooled a2d med/p95 %s/%s ms | a2r med/p95 %s/%s ms | inference med/p95 %s/%s ms"
              % (fmt(s["pooled_a2d_median_ms"]), fmt(s["pooled_a2d_p95_ms"]), fmt(s["pooled_a2r_median_ms"]), fmt(s["pooled_a2r_p95_ms"]), fmt(s["pooled_inference_median_ms"]), fmt(s["pooled_inference_p95_ms"])))
    if jpath:
        json.dump({"input_equality": same, "runs": [{k: v for k, v in r.items() if not k.startswith("_")} for r in runs], "summary": summ}, open(jpath, "w"), indent=1)
    return 0 if same else 1

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
