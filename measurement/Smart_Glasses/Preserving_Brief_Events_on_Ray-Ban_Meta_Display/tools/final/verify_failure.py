#!/usr/bin/env python3
"""Second, independent implementation of the failure classification (final QA, Phase 1.4); compares with failure_classification.csv.

Usage: python3 -I verify_failure.py ANNOTATIONS.csv CLIPS_ROOT RUNS_ROOT REFERENCE_ROOT CLASSIFICATION.csv OUT.json
Written separately from tools/week7/failure_classify.py (different data flow: rows indexed by frame position, onset from the run's own replay origin).
Rules: on time = first processed frame with detected=true and pts inside the event whose result_ns <= onset + 1 s. Otherwise, with W = event frames
arriving within 1 s of the first event frame: no W frame recognised by the reference -> detector_limitation (uncertain if a W frame has no reference row);
no recognisable W frame dispatched -> scheduler_selection; dispatched but runtime says no bottle -> reference_runtime_mismatch; else late_detection.
"""
import csv, glob, json, os, statistics, struct, sys

HDR = struct.Struct(">qqbiii")


def frames(path):
    out = []
    with open(os.path.join(path, "frames.rbf"), "rb") as f:
        f.read(8)
        while True:
            h = f.read(HDR.size)
            if len(h) < HDR.size:
                break
            off, pts, fl, w, hh, n = HDR.unpack(h); f.seek(n, 1)
            if not fl & 1:
                out.append((off, pts))
    return out


def main(a):
    ann_p, clips, runs, refs, cls_p, outp = a
    ev = {r["clip_id"]: (int(float(r["event_start_pts_us"])), int(float(r["event_end_pts_us"]))) for r in csv.DictReader(open(ann_p)) if r["target"].strip() == "pos"}
    want = {(r["clip"], r["policy"], int(r["repeat"])): r["class"] for r in csv.DictReader(open(cls_p))}
    got, bad = {}, []
    for stp in glob.glob(os.path.join(runs, "*", "*", "stats.json")):
        st = json.load(open(stp)); clip = st["clip"]
        if clip not in ev:
            continue
        rows = [json.loads(l) for p in glob.glob(os.path.join(os.path.dirname(stp), "frame_events", "*.jsonl")) for l in open(p) if l.strip()]
        fr = frames(os.path.join(clips, clip)); off = {t: o for o, t in fr}
        ref = {}
        for l in open(os.path.join(refs, clip, "reference.jsonl")):
            if l.strip():
                r = json.loads(l); ref[r["pts_us"]] = r["detected"]
        t0 = statistics.median(r["callback_ns"] - off[r["pts_us"]] for r in rows if r.get("callback_ns") not in (None, -1) and r["pts_us"] in off)
        s, e = ev[clip]
        inside = [(o, t) for o, t in fr if s <= t <= e]
        o1 = inside[0][0]; onset = t0 + o1
        done = [r for r in rows if r.get("outcome") == "processed" and r.get("detected") and s <= r["pts_us"] <= e]
        first = min((r["result_ns"] for r in done), default=None)
        W = [(o, t) for o, t in inside if o - o1 <= 10**9]
        disp = {r["pts_us"]: r for r in rows if r.get("inference_start_ns") is not None}
        rec = [t for o, t in W if ref.get(t)]
        if first is not None and first - onset <= 10**9:
            c = "on_time"
        elif not rec:
            c = "uncertain" if any(t not in ref for o, t in W) else "detector_limitation"
        else:
            d = [t for t in rec if t in disp]
            c = "scheduler_selection" if not d else ("reference_runtime_mismatch" if not any(disp[t].get("detected") for t in d) else "late_detection")
        got[(clip, st["policy"], st["repeat"])] = c
    for k, v in want.items():
        if got.get(k) != v:
            bad.append({"event_run": list(k), "tool": v, "independent": got.get(k)})
    res = {"event_runs": len(want), "recomputed": len(got), "disagreements": bad, "all_ok": not bad and len(got) == len(want)}
    json.dump(res, open(outp, "w"), indent=1); print(json.dumps({k: res[k] for k in ("event_runs", "recomputed", "all_ok")}), "disagreements", len(bad))
    return 0 if res["all_ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
