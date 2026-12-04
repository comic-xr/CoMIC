#!/usr/bin/env python3
"""Independent recomputation and per-event pairing of the Week 6 held-out results (Week 7, requirement T3).

Usage:
  python3 -I paired_clip_report.py ANNOTATIONS.csv CLIPS_ROOT RUNS_ROOT REFERENCE_ROOT OUT_DIR [--published-csv PER_EVENT.csv]

RUNS_ROOT       <clip>/<run>/{stats.json, frame_events/*.jsonl} of the held-out comparison (mode=replay output).
REFERENCE_ROOT  <clip>/reference.jsonl of the all-frame offline detector run (mode=reference), one row per decoded frame.
--published-csv docs/week6-data/test/per_event.csv: the published per-event rows, compared row by row with the recomputation.

This script does NOT call tools/week5/event_metrics.py: the Week 6 definitions are re-implemented here from the raw
frame-event rows, so agreement with the published tables is an independent check of them (definitions as documented in
event_metrics.py: first event frame = first received frame with pts >= event start; correct detection = processed row with
detected=true and pts inside the event; on time = first correct result <= first-event-frame arrival + 1 s; replay origin
t0 = median(callback_ns - recorded offset)). The sensitivity of on-time counts to the origin estimator is reported too.

Writes to OUT_DIR:
  per_event_run.csv   one row per (event, policy, repeat): outcome, first correct frame, offline recognisability, run context
  per_event_paired.csv one row per event: P0/P1/P2 on-time and detected per repeat, offline recognisability
  run_context.csv     one row per run: scheduler input counts, processed counts, inference speed, compute state, lateness
  verification.json   recomputed totals, comparison with the published table, origin sensitivity
  confounders.json    per policy: scheduler input counts, processed counts, inference speed, compute state, run order, replay lateness;
                      consistency of on-time/detected across the repeats of each event
"""
import csv, glob, json, os, statistics, struct, sys
from collections import defaultdict

DEADLINE_NS = 1_000_000_000
FAST_MS, FAST_SHARE = 150.0, 0.30
MAGIC = b"RBCLIP01"
HDR = struct.Struct(">qqbiii")


def frame_table(clip_dir):
    """(offset_ns, pts_us, is_config) per record of frames.rbf, in file order (payload skipped)."""
    out = []
    with open(os.path.join(clip_dir, "frames.rbf"), "rb") as f:
        assert f.read(8) == MAGIC
        while True:
            h = f.read(HDR.size)
            if len(h) < HDR.size:
                break
            off, pts, flags, w, hh, n = HDR.unpack(h)
            f.seek(n, 1)
            out.append((off, pts, bool(flags & 1)))
    return [r for r in out if not r[2]]


def read_rows(run_dir):
    rows = []
    for p in sorted(glob.glob(os.path.join(run_dir, "frame_events", "*.jsonl"))):
        with open(p) as fh:
            rows += [json.loads(l) for l in fh if l.strip()]
    return rows


def load_events(ann_csv):
    ev = {}
    with open(ann_csv, newline="") as fh:
        for r in csv.DictReader(fh):
            if r["target"].strip() == "pos":
                ev[r["clip_id"]] = {"start": int(float(r["event_start_pts_us"])), "end": int(float(r["event_end_pts_us"])),
                                    "view": r["view"], "dur": r["duration_class"], "session": r["session"]}
    return ev


def load_reference(ref_root, clip):
    out = {}
    with open(os.path.join(ref_root, clip, "reference.jsonl")) as fh:
        for l in fh:
            if l.strip():
                r = json.loads(l)
                out[r["pts_us"]] = r
    return out


def median(xs):
    return statistics.median(xs) if xs else None


def main(argv):
    args = list(argv)
    pub = None
    if "--published-csv" in args:
        i = args.index("--published-csv"); pub = args[i + 1]; del args[i:i + 2]
    ann_csv, clips_root, runs_root, ref_root, out_dir = args
    os.makedirs(out_dir, exist_ok=True)
    events = load_events(ann_csv)
    ev_rows, run_rows = [], []
    ftab, reftab = {}, {}
    for stp in sorted(glob.glob(os.path.join(runs_root, "*", "*", "stats.json"))):
        st = json.load(open(stp)); rd = os.path.dirname(stp)
        clip, pol, rep = st["clip"], st["policy"], st["repeat"]
        rows = read_rows(rd)
        if clip not in ftab:
            ftab[clip] = frame_table(os.path.join(clips_root, clip))
            if clip in events:
                reftab[clip] = load_reference(ref_root, clip)
        offs = {p: o for o, p, _ in ftab[clip]}
        proc = [r for r in rows if r.get("outcome") == "processed" and r.get("inference_start_ns") is not None]
        inf_ms = [r["inference_ms"] for r in proc if r.get("inference_ms") is not None]
        fast = sum(1 for x in inf_ms if x < FAST_MS) / len(inf_ms) if inf_ms else None
        origins = [r["callback_ns"] - offs[r["pts_us"]] for r in rows if r.get("callback_ns") not in (None, -1) and r["pts_us"] in offs]
        t0 = median(origins)
        run_rows.append({"clip": clip, "policy": pol, "repeat": rep, "order": st.get("order"), "target": "pos" if clip in events else "neg",
                         "frames_delivered_by_replay": st["frames_delivered"], "offered_to_scheduler": st["offered"],
                         "lost_before_scheduler": st["frames_delivered"] - st["offered"], "dispatched": st["dispatched"],
                         "processed_rows": len(proc), "inference_ms_median": None if not inf_ms else round(median(inf_ms), 1),
                         "fast_share": None if fast is None else round(fast, 3),
                         "compute_state": "unknown" if fast is None else ("fast" if fast >= FAST_SHARE else "slow"),
                         "max_replay_lateness_ms": round(st["max_replay_lateness_ns"] / 1e6, 2), "git_commit": st.get("git_commit")})
        if clip not in events:
            continue
        e = events[clip]
        first = next(((o, p) for o, p, _ in ftab[clip] if p >= e["start"]), None)
        onset_med = t0 + first[0]
        # alternative origin: the first event frame's own callback time when that frame reached the scheduler
        own = next((r["callback_ns"] for r in rows if first and r["pts_us"] == first[1] and r.get("callback_ns") not in (None, -1)), None)
        onset_alt = own if own is not None else onset_med
        correct = sorted((r for r in proc if r.get("detected") and e["start"] <= r["pts_us"] <= e["end"]), key=lambda r: r["result_ns"])
        first_ok = correct[0] if correct else None
        resp = None if first_ok is None else first_ok["result_ns"] - onset_med
        resp_alt = None if first_ok is None else first_ok["result_ns"] - onset_alt
        evf = [r for r in rows if e["start"] <= r["pts_us"] <= e["end"]]
        # what the scheduler did with frames that arrived in the first second after onset
        win = [r for r in rows if r["pts_us"] >= e["start"] and r.get("callback_ns") not in (None, -1) and 0 <= r["callback_ns"] - onset_med <= DEADLINE_NS]
        win_proc = [r for r in win if r.get("inference_start_ns") is not None]
        ref = reftab[clip]
        ref_ev = [ref[p] for _, p, _ in ftab[clip] if e["start"] <= p <= e["end"] and p in ref]
        ref_win = [ref[p] for o, p, _ in ftab[clip] if p >= e["start"] and 0 <= (o - first[0]) <= DEADLINE_NS and p in ref]
        ev_rows.append({
            "clip": clip, "view": e["view"], "duration_class": e["dur"], "policy": pol, "repeat": rep, "order": st.get("order"),
            "event_frames_offered": len(evf), "event_frames_processed": sum(1 for r in evf if r.get("inference_start_ns") is not None),
            "preserved": any(r.get("inference_start_ns") is not None for r in evf),
            "detected": first_ok is not None, "on_time": resp is not None and resp <= DEADLINE_NS,
            "on_time_alt_origin": resp_alt is not None and resp_alt <= DEADLINE_NS,
            "response_ms": None if resp is None else round(resp / 1e6, 1),
            "first_correct_pts_us": None if first_ok is None else first_ok["pts_us"],
            "first_correct_ref_idx": None if first_ok is None else ref.get(first_ok["pts_us"], {}).get("idx"),
            "first_correct_frame_age_at_onset_ms": None if first_ok is None else round((first_ok["pts_us"] - e["start"]) / 1000, 1),
            "frames_arrived_first_1s": len(win), "frames_processed_first_1s": len(win_proc),
            "processed_first_1s_detected": sum(1 for r in win_proc if r.get("detected")),
            "offline_event_frames_decoded": len(ref_ev), "offline_event_frames_detected": sum(1 for r in ref_ev if r["detected"]),
            "offline_first_1s_frames": len(ref_win), "offline_first_1s_detected": sum(1 for r in ref_win if r["detected"]),
            "inference_ms_median_of_run": run_rows[-1]["inference_ms_median"], "compute_state": run_rows[-1]["compute_state"],
        })
    # ------------------------------------------------------------ write CSVs
    def wcsv(name, rows):
        with open(os.path.join(out_dir, name), "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    ev_rows.sort(key=lambda r: (r["clip"], r["policy"], r["repeat"]))
    run_rows.sort(key=lambda r: (r["clip"], r["policy"], r["repeat"]))
    wcsv("per_event_run.csv", ev_rows); wcsv("run_context.csv", run_rows)
    paired = []
    for clip in sorted({r["clip"] for r in ev_rows}):
        row = {"clip": clip, "view": events[clip]["view"], "duration_class": events[clip]["dur"]}
        sub = [r for r in ev_rows if r["clip"] == clip]
        for pol in ("P0", "P1", "P2"):
            rs = sorted((r for r in sub if r["policy"] == pol), key=lambda r: r["repeat"])
            row[f"{pol}_on_time_by_repeat"] = "".join("1" if r["on_time"] else "0" for r in rs)
            row[f"{pol}_on_time"] = sum(r["on_time"] for r in rs)
            row[f"{pol}_detected_by_repeat"] = "".join("1" if r["detected"] else "0" for r in rs)
            row[f"{pol}_detected"] = sum(r["detected"] for r in rs)
            row[f"{pol}_response_ms_by_repeat"] = ";".join("" if r["response_ms"] is None else f"{r['response_ms']:.0f}" for r in rs)
            row[f"{pol}_event_frames_processed_mean"] = round(statistics.mean(r["event_frames_processed"] for r in rs), 1)
        r0 = sub[0]
        row.update({"offline_event_frames_decoded": r0["offline_event_frames_decoded"], "offline_event_frames_detected": r0["offline_event_frames_detected"],
                    "offline_first_1s_frames": r0["offline_first_1s_frames"], "offline_first_1s_detected": r0["offline_first_1s_detected"]})
        row["P2_minus_P0_on_time"] = row["P2_on_time"] - row["P0_on_time"]
        row["P2_minus_P0_detected"] = row["P2_detected"] - row["P0_detected"]
        paired.append(row)
    wcsv("per_event_paired.csv", paired)
    # ------------------------------------------------------------ verification
    ver = {"events": len({r["clip"] for r in ev_rows}), "event_runs_per_policy": {}, "totals": {}, "origin_sensitivity": {}}
    for pol in ("P0", "P1", "P2"):
        rs = [r for r in ev_rows if r["policy"] == pol]
        ver["event_runs_per_policy"][pol] = len(rs)
        ver["totals"][pol] = {"on_time": sum(r["on_time"] for r in rs), "detected": sum(r["detected"] for r in rs),
                              "preserved": sum(r["preserved"] for r in rs), "event_runs": len(rs)}
        ver["origin_sensitivity"][pol] = {"on_time_median_origin": sum(r["on_time"] for r in rs), "on_time_own_callback_origin": sum(r["on_time_alt_origin"] for r in rs)}
    if pub:
        with open(pub, newline="") as fh:
            prow = {(r["clip"], r["policy"], r["repeat"]): r for r in csv.DictReader(fh)}
        mism = []
        for r in ev_rows:
            p = prow[(r["clip"], r["policy"], str(r["repeat"]))]
            for k in ("on_time", "detected", "preserved"):
                if (p[k] == "True") != bool(r[k]):
                    mism.append({"clip": r["clip"], "policy": r["policy"], "repeat": r["repeat"], "field": k, "published": p[k], "recomputed": r[k]})
            if p["response_ms"] != "" and r["response_ms"] is not None and abs(float(p["response_ms"]) - r["response_ms"]) > 0.15:
                mism.append({"clip": r["clip"], "policy": r["policy"], "repeat": r["repeat"], "field": "response_ms", "published": p["response_ms"], "recomputed": r["response_ms"]})
        ver["published_rows"] = len(prow); ver["rows_compared"] = len(ev_rows); ver["mismatches"] = mism
    # ------------------------------------------------------------ confounders and consistency
    conf = {}
    for pol in ("P0", "P1", "P2"):
        rr = [r for r in run_rows if r["policy"] == pol]
        meds = [r["inference_ms_median"] for r in rr if r["inference_ms_median"] is not None]
        conf[pol] = {"runs": len(rr), "frames_delivered_by_replay": sum(r["frames_delivered_by_replay"] for r in rr),
                     "offered_to_scheduler": sum(r["offered_to_scheduler"] for r in rr), "lost_before_scheduler": sum(r["lost_before_scheduler"] for r in rr),
                     "lost_before_scheduler_pct": round(100 * sum(r["lost_before_scheduler"] for r in rr) / max(1, sum(r["frames_delivered_by_replay"] for r in rr)), 2),
                     "processed_rows": sum(r["processed_rows"] for r in rr), "inference_ms_median_of_run_medians": round(median(meds), 1),
                     "runs_fast": sum(1 for r in rr if r["compute_state"] == "fast"), "runs_slow": sum(1 for r in rr if r["compute_state"] == "slow"),
                     "mean_run_order": round(statistics.mean(r["order"] for r in rr), 1), "max_replay_lateness_ms": max(r["max_replay_lateness_ms"] for r in rr)}
    cons = {}
    for pol in ("P0", "P1", "P2"):
        cnt = defaultdict(int)
        for row in paired:
            cnt[row[f"{pol}_on_time"]] += 1
        dcnt = defaultdict(int)
        for row in paired:
            dcnt[row[f"{pol}_detected"]] += 1
        cons[pol] = {"events_by_number_of_repeats_on_time": {str(k): cnt.get(k, 0) for k in range(4)},
                     "events_by_number_of_repeats_detected": {str(k): dcnt.get(k, 0) for k in range(4)}}
    with open(os.path.join(out_dir, "confounders.json"), "w") as fh:
        json.dump({"per_policy": conf, "repeat_consistency": cons}, fh, indent=1)
    with open(os.path.join(out_dir, "verification.json"), "w") as fh:
        json.dump(ver, fh, indent=1)
    print(json.dumps({k: ver[k] for k in ("events", "event_runs_per_policy", "totals", "origin_sensitivity")}))
    if pub:
        print("rows compared", ver["rows_compared"], "mismatches", len(ver["mismatches"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
