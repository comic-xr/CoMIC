#!/usr/bin/env python3
"""Week 5: propose bottle-event labels for the recorded clips and make sheets for the human check.

Usage:
  python3 -I make_labels.py propose CLIPS_LOG.csv CLIPS_ROOT REFERENCE_ROOT OUT_DIR
  python3 -I make_labels.py apply OUT_DIR/proposed.csv CORRECTIONS.csv CLIPS_ROOT ANNOTATIONS.csv

propose  CLIPS_LOG.csv is written by run_week5_record.sh (one row per kept clip, with the Mac times of the
         "in"/"out" cues and the phone's clip start time created_wall_ms). REFERENCE_ROOT holds the
         Week5ReplayTest mode=reference output (<clip>/reference.jsonl and thumbs/).
         For a positive clip the cue window in clip time is (cue - created_wall_ms); the proposal is
           * label_source=detector: first..last detector hit within [cue_in - 1.0 s, cue_out + 2.0 s], or
           * label_source=cue: the frames nearest the cue times when the detector found nothing there.
         Both are PROPOSALS: the label is the first/last frame where the bottle is actually visible, decided by
         a person on the sheet. The detector usually sees less than is visible; the cue only says when the
         person was told to move. OUT_DIR gets proposed.csv, sheets/<clip>.png (frames of the window, blue
         border = proposed span, red * = detector hit) and, for negative clips, an overview sheet; detector hits
         in a negative clip are listed (bottle accidentally in view, or a detector false positive to keep).
apply    Writes the final dataset_split.py annotation table. CORRECTIONS.csv: clip_id,start_idx,end_idx for every
         positive clip whose proposal was changed (others keep the proposal); a row with
         status=reject drops the clip (to be re-recorded). Frame indices are converted to SDK pts.
"""
import csv, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clip_tool  # noqa: E402

COLS = ["clip_id", "session", "target", "duration_class", "view", "event_start_pts_us", "event_end_pts_us"]


def safe_sheet(*a, **k):
    """Contact sheets need Pillow; without it the labels are still proposed (sheets can be made elsewhere)."""
    try:
        clip_tool.sheet(*a, **k)
    except ImportError:
        print("note: Pillow not installed, sheet skipped:", a[1])


def load_reference(ref_root, clip):
    p = os.path.join(ref_root, clip, "reference.jsonl")
    if not os.path.exists(p):
        return []
    with open(p) as fh:
        return [json.loads(l) for l in fh if l.strip()]


def nearest_idx(frames, t_ns):
    return min(range(len(frames)), key=lambda i: abs(frames[i]["offset_ns"] - t_ns))


def propose(log_path, clips_root, ref_root, out_dir, pre_s=1.0, post_s=2.0):
    os.makedirs(os.path.join(out_dir, "sheets"), exist_ok=True)
    with open(log_path, newline="") as fh:
        log = [{k: (v or "").strip() for k, v in r.items()} for r in csv.DictReader(fh)]
    out = []
    for r in log:
        cid = r["clip_id"]
        frames = clip_tool.read_clip(os.path.join(clips_root, cid))
        t0 = frames[0]["offset_ns"]
        ref = load_reference(ref_root, cid)
        hits = sorted(x["idx"] for x in ref if x.get("detected"))
        thumbs = os.path.join(ref_root, cid, "thumbs")
        row = {k: r.get(k, "") for k in ("clip_id", "session", "target", "duration_class", "view")}
        row.update({"event_start_pts_us": "", "event_end_pts_us": "", "start_idx": "", "end_idx": "",
                    "label_source": "", "detector_hits_in_window": 0, "cue_in_s": "", "cue_out_s": "", "note": ""})
        if r["target"] == "pos":
            cw = int(r["clip_created_wall_ms"])
            cin = (int(r["cue_in_ms"]) - cw) / 1000.0
            cout = (int(r["cue_out_ms"]) - cw) / 1000.0
            lo, hi = t0 + (cin - pre_s) * 1e9, t0 + (cout + post_s) * 1e9
            win = [i for i in hits if lo <= frames[i]["offset_ns"] <= hi]
            if win:
                a, b, src = win[0], win[-1], "detector"
            else:
                a, b, src = nearest_idx(frames, t0 + cin * 1e9), nearest_idx(frames, t0 + cout * 1e9), "cue"
            row.update({"start_idx": a, "end_idx": b, "label_source": src, "detector_hits_in_window": len(win),
                        "cue_in_s": round(cin, 2), "cue_out_s": round(cout, 2),
                        "event_start_pts_us": frames[a]["pts_us"], "event_end_pts_us": frames[b]["pts_us"]})
            extra = [i for i in hits if i not in win]
            if extra:
                row["note"] = f"{len(extra)} detector hits outside the cue window (first idx {extra[0]})"
            if os.path.isdir(thumbs):
                s = nearest_idx(frames, lo - 0.5e9)
                e = nearest_idx(frames, hi + 0.5e9)
                safe_sheet(thumbs, os.path.join(out_dir, "sheets", f"{cid}.png"), s, e, cols=12, step=1, highlight=(a, b))
        else:
            if hits:
                row["note"] = f"NEGATIVE clip with {len(hits)} detector hits (first idx {hits[0]}): check the sheet"
            if os.path.isdir(thumbs):
                safe_sheet(thumbs, os.path.join(out_dir, "sheets", f"{cid}.png"), 0, len(frames) - 1, cols=16, step=8)
        out.append(row)
    fields = COLS + ["start_idx", "end_idx", "label_source", "detector_hits_in_window", "cue_in_s", "cue_out_s", "note"]
    with open(os.path.join(out_dir, "proposed.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fields)
        w.writeheader()
        w.writerows(out)
    for r in out:
        print(f"{r['clip_id']:22s} {r['target']} {r['duration_class'] or '-':3s} {r['view']:10s} "
              f"{r['label_source'] or '-':8s} idx {r['start_idx']}-{r['end_idx']} hits {r['detector_hits_in_window']} {r['note']}")
    return out


def apply(proposed_path, corrections_path, clips_root, out_path):
    with open(proposed_path, newline="") as fh:
        prop = list(csv.DictReader(fh))
    corr = {}
    if corrections_path and os.path.exists(corrections_path):
        with open(corrections_path, newline="") as fh:
            for r in csv.DictReader(fh):
                corr[r["clip_id"].strip()] = r
    rows = []
    for p in prop:
        c = corr.get(p["clip_id"])
        if c and (c.get("status") or "").strip() == "reject":
            print(f"dropped {p['clip_id']} (rejected)")
            continue
        r = {k: p[k] for k in COLS}
        if p["target"] == "pos":
            a = int(c["start_idx"]) if c and c.get("start_idx") else int(p["start_idx"])
            b = int(c["end_idx"]) if c and c.get("end_idx") else int(p["end_idx"])
            if b < a:
                raise SystemExit(f"{p['clip_id']}: end_idx < start_idx")
            frames = clip_tool.read_clip(os.path.join(clips_root, p["clip_id"]))
            r["event_start_pts_us"], r["event_end_pts_us"] = frames[a]["pts_us"], frames[b]["pts_us"]
        rows.append(r)
    with open(out_path, "w", newline="") as fh:
        w = csv.DictWriter(fh, COLS)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} clips -> {out_path}")
    return rows


def main(argv):
    if not argv or argv[0] not in ("propose", "apply"):
        print(__doc__)
        return 2
    if argv[0] == "propose" and len(argv) == 5:
        propose(*argv[1:])
    elif argv[0] == "apply" and len(argv) == 5:
        apply(*argv[1:])
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
