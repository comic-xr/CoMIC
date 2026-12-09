#!/usr/bin/env python3
"""Annotation and inventory files for the Week 7 image-insertion dataset (requirement T1).

Usage:  python3 -I insertion_annotations.py PLAN.json META_DIR OUT_DIR

Reads the per-clip provenance records written by insert_event.py (<META_DIR>/<clip>.insertion.json) and writes
  annotations_insertion.csv   same columns as docs/week6-data/annotations_frame_exact.csv so tools/week6/week6_metrics.py reads it:
                              bottle clips = pos, event interval = first/last REPLACED frame (frame-exact by construction),
                              view = insertion mode, duration_class = frames / 24 s; control and re-encode clips = neg.
  insertion_manifest.csv      one row per clip: base segment, mode, content, replaced frames, interval (pts and ms), hashes,
                              source frame; control clips carry their edit interval here (annotations treat them as target-absent).
The original annotations_frame_exact.csv is never read or written.
"""
import csv, json, os, sys

DUR = {6: "0.25", 12: "0.5", 24: "1.0", 36: "1.5"}


def main(argv):
    plan_path, meta_dir, out_dir = argv
    plan = json.load(open(plan_path))
    metas = [json.load(open(os.path.join(meta_dir, f))) for f in sorted(os.listdir(meta_dir)) if f.endswith(".insertion.json")]
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "annotations_insertion.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["clip_id", "session", "target", "duration_class", "view", "event_start_pts_us", "event_end_pts_us"])
        for m in metas:
            if m["content"] == "bottle":
                w.writerow([m["clip_id"], "W7INS", "pos", DUR[m["replaced_frames"]], m["mode"], m["start_pts_us"], m["end_pts_us"]])
            else:
                w.writerow([m["clip_id"], "W7INS", "neg", "", m["mode"], "", ""])
    cols = ["clip_id", "base_clip", "base_first_record", "base_record_count", "mode", "content", "replaced_frames", "start_idx", "end_idx",
            "start_pts_us", "end_pts_us", "interval_ms", "frames_total", "source_clip", "source_idx", "output_frames_rbf_sha256", "base_frames_rbf_sha256"]
    with open(os.path.join(out_dir, "insertion_manifest.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for m in metas:
            src = m.get("source") or {}
            w.writerow([m["clip_id"], m["base_clip"], m["base_first_record"], m["base_record_count"], m["mode"], m["content"], m["replaced_frames"],
                        m["start_idx"], m["end_idx"], m["start_pts_us"], m["end_pts_us"], m["interval_ms"], m["frames_total"],
                        src.get("clip", ""), src.get("idx", ""), m["output_frames_rbf_sha256"], m["base_frames_rbf_sha256"]])
    print(f"{len(metas)} clips: {sum(1 for m in metas if m['content'] == 'bottle')} pos, {sum(1 for m in metas if m['content'] != 'bottle')} neg")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
