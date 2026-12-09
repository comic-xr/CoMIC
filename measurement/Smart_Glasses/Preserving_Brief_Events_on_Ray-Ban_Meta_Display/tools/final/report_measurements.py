#!/usr/bin/env python3
"""Extra measurements cited by the revised report (feature cost, ingress loss, cap-run compute state, any-time detection gap,
measured event durations, strict-P2 development results across experiments).

Usage (repository root):  python3 -I tools/final/report_measurements.py [RAW_ROOT] [OUT.json]
RAW_ROOT defaults to ~/Downloads and must hold week5_work/, week6_work/, week7_work/ (raw per-run logs, kept outside git).
Output default: docs/final/data/report_measurements.json (committed; it is derived data only).
Everything is descriptive. Definitions: feature_cpu_ns = thread CPU time of ChangeScorer.score on the ImageReader thread (per frame);
feature_ns = its wall time; sched_ns = time inside the scheduler's offer() from entry to the end of admission (lock wait + admission);
lost before scheduler = frames the replay delivered minus frames offered to the scheduler (stats.json); compute state: a run is `fast`
when >= 30 % of its inferences took < 150 ms (docs/week7-data/run_compute_state_week6.json).
"""
import csv, glob, json, os, statistics as S, sys, collections

RAW = os.path.expanduser(sys.argv[1]) if len(sys.argv) > 1 else os.path.expanduser("~/Downloads")
OUT = sys.argv[2] if len(sys.argv) > 2 else "docs/final/data/report_measurements.json"
med = lambda x: S.median(x) if x else None
def pct(x, p):
    x = sorted(x); return x[max(0, -(-int(p * 1000) * len(x) // 1000) - 1)] if x else None
ms = lambda ns: None if ns is None else round(ns / 1e6, 3)
out = {}

# ---- 1. change-score cost in the held-out replays (Week 6, P2) ---------------------------------------------------------------
state = {(r["clip"], r["name"]): r for r in json.load(open("docs/week7-data/run_compute_state_week6.json"))}
fc, fw, sc = [], [], []
by_state = collections.defaultdict(list); by_size = collections.defaultdict(list); first50 = []; later = []
for run in sorted(glob.glob(f"{RAW}/week6_work/phone/week6_test/live-*/P2-*")):
    clip, name = run.split("/")[-2:]
    fast = state[(clip, name)]["frac"] >= 0.3
    rows = sorted((json.loads(l) for f in glob.glob(run + "/frame_events/*.jsonl") for l in open(f)), key=lambda r: r["arrival_ns"])
    for i, r in enumerate(rows):
        if r.get("feature_cpu_ns") is None:
            continue
        fc.append(r["feature_cpu_ns"]); fw.append(r["feature_ns"])
        by_state["fast" if fast else "slow"].append(r["feature_cpu_ns"]); by_size[f'{r["w"]}x{r["h"]}'].append(r["feature_cpu_ns"])
        (first50 if i < 50 else later).append(r["feature_cpu_ns"])
        if r.get("sched_ns") is not None and r["sched_ns"] >= 0:
            sc.append(r["sched_ns"])
out["feature_cost_heldout_p2"] = {
    "frames": len(fc), "feature_cpu_ms_median": ms(med(fc)), "feature_cpu_ms_p90": ms(pct(fc, .9)), "feature_wall_ms_median": ms(med(fw)),
    "admission_under_lock_ms_median": ms(med(sc)), "admission_under_lock_ms_p90": ms(pct(sc, .9)),
    "by_compute_state_cpu_ms_median": {k: ms(med(v)) for k, v in by_state.items()},
    "by_frame_size_cpu_ms_median": {k: {"frames": len(v), "ms": ms(med(v))} for k, v in by_size.items()},
    "first_50_frames_vs_later_cpu_ms_median": [ms(med(first50)), ms(med(later))],
    "isolated_benchmark_wall_ms_504x896": 0.834,
    "note": "Isolated benchmark = ChangeScoreDeviceTest (synthetic frames, tight loop, wall time); replay values are per-frame thread CPU time during replay.",
}

# ---- 2. frames lost before the scheduler, all datasets ------------------------------------------------------------------------
loss = collections.defaultdict(list)
for lab, root in (("week5", f"{RAW}/week5_work/phone"), ("week6", f"{RAW}/week6_work/phone"), ("week7", f"{RAW}/week7_work/phone")):
    for sub in sorted(os.listdir(root)):
        for f in glob.glob(f"{root}/{sub}/**/stats.json", recursive=True):
            try:
                s = json.load(open(f))
            except Exception:
                continue
            if "frames_delivered" in s and "offered" in s:
                loss[(f"{lab}/{sub}", s["policy"], bool(s.get("log_change")))].append((s["frames_delivered"], s["offered"], f.split("/")[-3]))
tab = []
for (ds, pol, feat), v in sorted(loss.items()):
    if len(v) >= 4 or (ds == "week5/score_dev"):
        dl = sum(x[0] for x in v); lost = [x[0] - x[1] for x in v]
        tab.append({"dataset": ds, "policy": pol, "score_on_decoder_thread": feat or pol == "P2", "runs": len(v), "delivered_per_run": round(dl / len(v), 1),
                    "lost_per_run": round(S.mean(lost), 1), "lost_pct": round(100 * sum(lost) / dl, 2)})
out["ingress_loss_by_dataset"] = tab
w5 = {r[2]: r[0] - r[1] for r in loss[("week5/score_dev", "P0", True)]}
w6 = {p: {r[2]: r[0] - r[1] for r in loss[("week6/week6_dev", p, False)]} for p in ("P0", "P1", "P2")}
clips = sorted(w5)
out["ingress_loss_dev_natural_experiment"] = {
    "note": "Week 5 score_dev = P0 with the change score logged on the ImageReader thread (1 run per development clip, build 6ce86e7); Week 6 dev = P0/P1/P2, 1 run per clip, build db36b96. Different sessions and builds: observational, not a controlled test.",
    "per_clip_lost_frames": {c[-9:]: {"P0_with_score_w5": w5[c], "P0_w6": w6["P0"][c], "P1_w6": w6["P1"][c], "P2_w6": w6["P2"][c]} for c in clips},
    "totals": {"P0_with_score_w5": sum(w5.values()), "P0_w6": sum(w6["P0"].values()), "P1_w6": sum(w6["P1"].values()), "P2_w6": sum(w6["P2"].values())},
    "clips_where_P0_with_score_loses_more_than_P0": sum(w5[c] > w6["P0"][c] for c in clips), "clips": len(clips),
}

# ---- 3. compute state of the 1000 ms cap runs --------------------------------------------------------------------------------
meds, nfast = [], 0
for run in glob.glob(f"{RAW}/week7_work/phone/week7_cap1000_test/live-*/*"):
    rows = [json.loads(l) for f in glob.glob(run + "/frame_events/*.jsonl") for l in open(f)]
    inf = [r["inference_ms"] for r in rows if r.get("outcome") == "processed" and r.get("inference_ms")]
    if inf:
        meds.append(S.median(inf)); nfast += sum(x < 150 for x in inf) / len(inf) >= 0.3
out["cap1000_compute_state"] = {"runs": len(meds), "runs_with_ge30pct_fast_inferences": nfast,
                                "per_run_median_inference_ms": {"min": round(min(meds)), "median": round(S.median(meds)), "max": round(max(meds))}}

# ---- 4. any-time detection gap (offline reference vs runtime) ------------------------------------------------------------------
fcsv = list(csv.DictReader(open("docs/week7-data/failure_analysis/failure_classification.csv")))
g = {}
for p in ("P0", "P1", "P2"):
    rs = [r for r in fcsv if r["policy"] == p]; nd = [r for r in rs if r["detected"] != "True"]
    z = [r for r in nd if int(r["offline_recognisable_event_frames"]) == 0]
    g[p] = {"event_runs": len(rs), "not_detected": len(nd), "no_recognisable_frame_in_whole_event": len(z),
            "recognisable_frames_existed_but_none_detected": len(nd) - len(z),
            "recognisable_frames_in_those_events": sorted(int(r["offline_recognisable_event_frames"]) for r in nd if int(r["offline_recognisable_event_frames"]) > 0)}
d = {(r["clip"], r["policy"], r["repeat"]): r for r in fcsv}
g["detected_by_P0_not_P2"] = sum(r["detected"] == "True" and d[(c, "P2", rp)]["detected"] != "True" for (c, p, rp), r in d.items() if p == "P0")
g["detected_by_P2_not_P0"] = sum(r["detected"] == "True" and d[(c, "P0", rp)]["detected"] != "True" for (c, p, rp), r in d.items() if p == "P2")
out["any_time_detection_gap"] = g

# ---- 5. measured visible durations of the labelled events, by design class and view -------------------------------------------
split = json.load(open("docs/week5-data/split.json")); test = set(split["test"])
cls = collections.defaultdict(list)
for r in csv.DictReader(open("docs/week6-data/annotations_frame_exact.csv")):
    if r["target"] == "pos" and r["clip_id"] in test:
        cls[f'{r["view"]}|{r["duration_class"]}'].append(round((int(r["event_end_pts_us"]) - int(r["event_start_pts_us"])) / 1e6, 2))
out["heldout_event_visible_seconds"] = {k: sorted(v) for k, v in sorted(cls.items())}
alld = sorted(x for v in cls.values() for x in v)
out["heldout_event_visible_seconds_range"] = [alld[0], alld[-1]]

# ---- 6. strict P2 on-time results on the five development events, by experiment ------------------------------------------------
cal = json.load(open("docs/week5-data/calib_dev_metrics.json"))["summary"]
p70 = [r for r in cal if abs(float(r["threshold"]) - 0.003121) < 1e-6][0]
ts = {r["threshold"]: r for r in csv.DictReader(open("docs/week7-data/threshold_sensitivity/summary.csv"))}
w6d = {r["policy"]: r for r in csv.DictReader(open("docs/week6-data/dev/summary.csv"))}
pv = json.load(open("docs/week7-data/p2variant_report.json"))
out["strict_p2_dev_on_time"] = [
    {"experiment": "Week 5 calibration, labels v1", "event_runs": int(p70["events"]), "p2_on_time": int(p70["on_time"]), "p0_on_time": None},
    {"experiment": "same 72 calibration runs, frame-exact labels (R006)", "event_runs": int(ts["0.003121"]["event_runs"]), "p2_on_time": int(ts["0.003121"]["on_time"]), "p0_on_time": None,
     "p2_by_repeat_fraction": ts["0.003121"]["on_time_recall_by_repeat"]},
    {"experiment": "Week 6 dev replay (1 repeat), frame-exact labels", "event_runs": int(w6d["P2"]["event_runs"]), "p2_on_time": int(w6d["P2"]["on_time"]), "p0_on_time": int(w6d["P0"]["on_time"])},
    {"experiment": "R016 strict P2 (new session), frame-exact labels", "event_runs": pv["strict"]["P2"]["event_runs"], "p2_on_time": pv["strict"]["P2"]["on_time"], "p0_on_time": pv["strict"]["P0"]["on_time"]},
]
# ---- 7. which P2 slot produced the first correct result ---------------------------------------------------------------------------
ann = {r["clip_id"]: (int(r["event_start_pts_us"]), int(r["event_end_pts_us"])) for r in csv.DictReader(open("docs/week6-data/annotations_frame_exact.csv")) if r["target"] == "pos"}
slot_tab = collections.Counter()
for r in (x for x in csv.DictReader(open("docs/week6-data/test/per_event.csv")) if x["policy"] == "P2"):
    run = glob.glob(f"{RAW}/week6_work/phone/week6_test/{r['clip']}/P2-*-r{r['repeat']}")[0]
    rows = [json.loads(l) for f in glob.glob(run + "/frame_events/*.jsonl") for l in open(f)]
    es, ee = ann[r["clip"]]
    cor = [x for x in rows if x.get("outcome") == "processed" and x.get("detected") and es <= x["pts_us"] <= ee]
    key = "none" if not cor else min(cor, key=lambda x: x["result_ns"]).get("p2_dispatch_slot")
    slot_tab[(key, "on_time" if r["on_time"] == "True" else "not_on_time")] += 1
out["p2_slot_of_first_correct_frame"] = {f"{k[0]}|{k[1]}": v for k, v in sorted(slot_tab.items())}
# ---- 8. worker timing components, loss by compute state and matched pairs (held-out replay) and live sessions --------------------------------
comp = {}
runs = {}
missing_dispatch = 0
for run in glob.glob(f"{RAW}/week6_work/phone/week6_test/live-*/*"):
    clip, name = run.split("/")[-2:]
    pol = name[:2]; fast = state[(clip, name)]["frac"] >= 0.3
    st = json.load(open(run + "/stats.json"))
    runs[(clip, st["policy"], st["repeat"])] = (st["frames_delivered"], st["offered"], fast)
    for f in glob.glob(run + "/frame_events/*.jsonl"):
        for l in open(f):
            r = json.loads(l)
            if r.get("outcome") != "processed":
                continue
            if r.get("dispatch_ns") is None:
                missing_dispatch += 1; continue
            a = comp.setdefault((pol, "fast" if fast else "slow"), {"convert_ms": [], "inference_ms": [], "service_ms": [], "queue_wait_ms": []})
            a["convert_ms"].append(r["convert_ms"]); a["inference_ms"].append(r["inference_ms"])
            a["service_ms"].append((r["result_ns"] - r["dispatch_ns"]) / 1e6); a["queue_wait_ms"].append((r["dispatch_ns"] - r["arrival_ns"]) / 1e6)
out["heldout_worker_timing_median_ms"] = {
    "note": "convert_ms = YUV->bitmap; inference_ms = detector call; service = dispatch->result (convert + inference + overhead); queue wait = scheduler arrival->dispatch. 2 processed rows without dispatch_ns skipped.",
    "by_policy_and_state": {f"{k[0]}|{k[1]}": {"frames": len(v["inference_ms"]), **{m: round(med(x), 1) for m, x in v.items()}} for k, v in sorted(comp.items())}}
live = {"convert_ms": [], "inference_ms": [], "service_ms": [], "queue_wait_ms": []}
for d in sorted(glob.glob(f"{RAW}/week7_work/live/s0?-P?")):
    for f in glob.glob(d + "/ledger/*.jsonl"):
        for l in open(f):
            r = json.loads(l)
            if r.get("outcome") == "processed" and r.get("dispatch_ns") is not None:
                live["convert_ms"].append(r["convert_ms"]); live["inference_ms"].append(r["inference_ms"])
                live["service_ms"].append((r["result_ns"] - r["dispatch_ns"]) / 1e6); live["queue_wait_ms"].append((r["dispatch_ns"] - r["arrival_ns"]) / 1e6)
out["live_worker_timing_median_ms"] = {"frames": len(live["inference_ms"]), **{m: round(med(x), 1) for m, x in live.items()}}
d2 = [(v[0] - v[1]) - (runs[(c, "P0", r)][0] - runs[(c, "P0", r)][1]) for (c, p, r), v in runs.items() if p == "P2"]
d1 = [(v[0] - v[1]) - (runs[(c, "P0", r)][0] - runs[(c, "P0", r)][1]) for (c, p, r), v in runs.items() if p == "P1"]
out["heldout_loss_matched_pairs"] = {"pairs": len(d2), "P2_more_than_P0": sum(x > 0 for x in d2), "equal": sum(x == 0 for x in d2), "P2_fewer": sum(x < 0 for x in d2),
                                     "mean_P2_minus_P0_frames_per_run": round(S.mean(d2), 1), "mean_P1_minus_P0_frames_per_run": round(S.mean(d1), 1)}
ls = {}
for pol in ("P0", "P1", "P2"):
    for stt in (False, True):
        v = [x for (c, p, r), x in runs.items() if p == pol and x[2] == stt]
        ls[f"{pol}|{'fast' if stt else 'slow'}"] = {"runs": len(v), "lost_pct": round(100 * sum(a - b for a, b, _ in v) / sum(a for a, _, _ in v), 2)}
out["heldout_loss_by_compute_state"] = ls
os.makedirs(os.path.dirname(OUT), exist_ok=True)
json.dump(out, open(OUT, "w"), indent=1)
print(json.dumps(out, indent=1)[:4500])
