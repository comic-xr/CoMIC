#!/usr/bin/env python3
"""Classify every missed or late event-run against the all-frame offline detector reference (Week 7, requirement T2).

Usage:
  python3 -I failure_classify.py ANNOTATIONS.csv CLIPS_ROOT RUNS_ROOT REFERENCE_ROOT OUT_DIR

Inputs: the held-out replay runs (Week 6, RUNS_ROOT) and the offline reference (REFERENCE_ROOT/<clip>/reference.jsonl: every
decoded frame of the clip through the same app decode path and detector, no scheduling). Definitions as in Week 6
(see paired_clip_report.py). Per event-run, the deadline window is the first second after the first labelled visible frame.

A frame is "recognisable" if the offline reference detected the bottle in it. Questions answered per event-run:
  Q1 was a recognisable frame available?   (recognisable event frames arriving inside the deadline window)
  Q2 did the scheduler select it?          (a recognisable window frame was dispatched to inference in this run)
  Q3 did inference detect it?              (that frame's runtime verdict = detected)
  Q4 did the result arrive on time?        (result_ns <= first-visible-frame arrival + 1 s)

Classes (first matching rule):
  on_time                 on-time detection.
  uncertain               not on time, no recognisable window frame, but >= 1 window frame has no reference row (decoder dropped
                          it), so Q1 cannot be answered.
  detector_limitation     not on time and no recognisable frame arrived in the deadline window (Q1 = no).
  scheduler_selection     recognisable window frame(s) existed, none was dispatched (Q2 = no).
  reference_runtime_mismatch  a recognisable window frame was dispatched but the runtime detector did not report it (Q3 = no).
  late_detection          a recognisable window frame was dispatched and detected at runtime but its result arrived after the
                          deadline (Q4 = no).
Also reported: agreement of the runtime detector with the reference on every processed frame of every held-out run, and the
sources of every drop of a recognisable window frame. Frame identity is matched on pts_us (unique per frame in a clip).
"""
import csv, glob, json, os, statistics, struct, sys
from collections import Counter, defaultdict

DEADLINE_NS = 1_000_000_000
MAGIC = b"RBCLIP01"
HDR = struct.Struct(">qqbiii")


def frame_table(clip_dir):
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


def main(argv):
    ann_csv, clips_root, runs_root, ref_root, out_dir = argv
    os.makedirs(out_dir, exist_ok=True)
    events = {}
    with open(ann_csv, newline="") as fh:
        for r in csv.DictReader(fh):
            if r["target"].strip() == "pos":
                events[r["clip_id"]] = (int(float(r["event_start_pts_us"])), int(float(r["event_end_pts_us"])), r["view"], r["duration_class"])
    ref_cache, ft_cache = {}, {}
    out, agree = [], Counter()
    score_diffs, ref_missing_rows = [], 0
    for stp in sorted(glob.glob(os.path.join(runs_root, "*", "*", "stats.json"))):
        st = json.load(open(stp)); rd = os.path.dirname(stp)
        clip, pol, rep = st["clip"], st["policy"], st["repeat"]
        if clip not in ft_cache:
            ft_cache[clip] = frame_table(os.path.join(clips_root, clip))
            ref = {}
            with open(os.path.join(ref_root, clip, "reference.jsonl")) as fh:
                for l in fh:
                    if l.strip():
                        r = json.loads(l); ref[r["pts_us"]] = r
            ref_cache[clip] = ref
        ft, ref = ft_cache[clip], ref_cache[clip]
        offs = {p: o for o, p, _ in ft}
        rows = read_rows(rd)
        by_pts = {r["pts_us"]: r for r in rows}
        # --- reference vs runtime agreement on every processed frame (all held-out runs, pos and neg clips)
        for r in rows:
            if r.get("outcome") != "processed" or r.get("inference_start_ns") is None:
                continue
            rr = ref.get(r["pts_us"])
            if rr is None:
                ref_missing_rows += 1
                continue
            agree[(bool(rr["detected"]), bool(r.get("detected")))] += 1
            if rr["detected"] and r.get("detected") and rr.get("score") is not None and r.get("confidence") is not None:
                score_diffs.append(abs(rr["score"] - r["confidence"]))
        if clip not in events:
            continue
        es, ee, view, dur = events[clip]
        t0 = statistics.median(r["callback_ns"] - offs[r["pts_us"]] for r in rows if r.get("callback_ns") not in (None, -1) and r["pts_us"] in offs)
        first = next(((o, p) for o, p, _ in ft if p >= es), None)
        onset = t0 + first[0]
        ev_frames = [(o, p) for o, p, _ in ft if es <= p <= ee]
        win = [(o, p) for o, p in ev_frames if o - first[0] <= DEADLINE_NS]
        recog = [(o, p) for o, p in win if ref.get(p, {}).get("detected")]
        no_ref = [p for o, p in win if p not in ref]
        recog_all = [(o, p) for o, p in ev_frames if ref.get(p, {}).get("detected")]
        sel = [(o, p, by_pts[p]) for o, p in recog if p in by_pts and by_pts[p].get("inference_start_ns") is not None]
        drops = Counter((by_pts[p].get("drop_reason") if p in by_pts else "lost_before_scheduler") for o, p in recog
                        if not (p in by_pts and by_pts[p].get("inference_start_ns") is not None))
        proc_det = sorted((r for r in rows if r.get("outcome") == "processed" and r.get("detected") and es <= r["pts_us"] <= ee), key=lambda r: r["result_ns"])
        first_ok = proc_det[0] if proc_det else None
        resp = None if first_ok is None else first_ok["result_ns"] - onset
        on_time = resp is not None and resp <= DEADLINE_NS
        sel_det = [x for x in sel if x[2].get("detected")]
        if on_time:
            cls, why = "on_time", "first correct result within 1 s"
        elif not recog:
            if no_ref:
                cls, why = "uncertain", f"no recognisable window frame, but {len(no_ref)} window frame(s) have no reference row"
            else:
                cls, why = "detector_limitation", "no frame inside the 1 s window was recognised by the offline reference"
        elif not sel:
            cls, why = "scheduler_selection", "recognisable window frame(s) existed but none was dispatched; drops: " + ", ".join(f"{k}={v}" for k, v in sorted(drops.items()))
        elif not sel_det:
            cls, why = "reference_runtime_mismatch", "recognisable window frame was dispatched but the runtime detector did not report it"
        else:
            late = min(x[2]["result_ns"] for x in sel_det) - onset
            cls, why = "late_detection", f"recognisable window frame dispatched and detected, result {late / 1e6:.0f} ms after onset"
        proc_first_sec = sorted(((by_pts[p]["inference_start_ns"], o, p, by_pts[p]) for o, p in win if p in by_pts and by_pts[p].get("inference_start_ns") is not None))
        # frames dispatched in the first second (any pts, incl. pre-event frames served late)
        rows_sorted = sorted((r for r in rows if r.get("inference_start_ns") is not None and onset <= r["inference_start_ns"] <= onset + DEADLINE_NS), key=lambda r: r["inference_start_ns"])
        out.append({
            "clip": clip, "view": view, "duration_class": dur, "policy": pol, "repeat": rep, "order": st.get("order"),
            "class": cls, "why": why,
            "event_start_pts_us": es, "event_end_pts_us": ee, "event_frames": len(ev_frames), "window_frames": len(win),
            "offline_recognisable_event_frames": len(recog_all), "offline_recognisable_window_frames": len(recog),
            "first_recognisable_pts_us": recog_all[0][1] if recog_all else None,
            "first_recognisable_ref_idx": ref[recog_all[0][1]]["idx"] if recog_all else None,
            "first_recognisable_offset_ms": None if not recog_all else round((recog_all[0][0] - first[0]) / 1e6, 1),
            "window_frames_dispatched": sum(1 for o, p in win if p in by_pts and by_pts[p].get("inference_start_ns") is not None),
            "recognisable_window_frames_dispatched": len(sel),
            "recognisable_window_frames_detected_at_runtime": len(sel_det),
            "recognisable_window_drop_reasons": ";".join(f"{k}={v}" for k, v in sorted(drops.items())),
            "dispatched_in_first_second_pts_age_ms": ";".join(f"{(r['pts_us'] - es) / 1000:.0f}" for r in rows_sorted),
            "dispatched_in_first_second_runtime_detected": ";".join("1" if r.get("detected") else "0" for r in rows_sorted),
            "first_correct_pts_us": None if first_ok is None else first_ok["pts_us"],
            "first_correct_ref_idx": None if first_ok is None else ref.get(first_ok["pts_us"], {}).get("idx"),
            "response_ms": None if resp is None else round(resp / 1e6, 1),
            "on_time": on_time, "detected": first_ok is not None,
        })
    out.sort(key=lambda r: (r["clip"], r["policy"], r["repeat"]))
    with open(os.path.join(out_dir, "failure_classification.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
    tab = defaultdict(Counter)
    for r in out:
        tab[r["policy"]][r["class"]] += 1
    tot = sum(agree.values())
    summary = {"event_runs": len(out), "classes_by_policy": {p: dict(c) for p, c in sorted(tab.items())},
               "reference_runtime_agreement": {
                   "processed_frames_compared": tot, "processed_frames_without_reference_row": ref_missing_rows,
                   "ref_detected_runtime_detected": agree[(True, True)], "ref_detected_runtime_not": agree[(True, False)],
                   "ref_not_runtime_detected": agree[(False, True)], "neither": agree[(False, False)],
                   "verdict_agreement": round((agree[(True, True)] + agree[(False, False)]) / tot, 4) if tot else None,
                   "score_abs_diff_median_where_both_detected": None if not score_diffs else round(statistics.median(score_diffs), 4),
                   "score_abs_diff_max_where_both_detected": None if not score_diffs else round(max(score_diffs), 4)}}
    with open(os.path.join(out_dir, "failure_summary.json"), "w") as fh:
        json.dump(summary, fh, indent=1)
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
