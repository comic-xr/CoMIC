#!/usr/bin/env python3
"""Per-event detector hit rate from the offline reference (every decoded frame, no scheduling) - Week 7, R004.

Usage: python3 -I detector_hit_rate.py ANNOTATIONS REFERENCE_ROOT OUT.csv [--clips id,id,...]

For each labelled bottle event: frames in the labelled interval, frames in the first 1000 ms after the first visible
frame, how many of each the fixed detector recognised, and the first detected frame's delay. The in-window hit rate is the
chance that ONE frame chosen without knowledge of the detector's verdict is recognised; a scheduler that can only choose
among frames cannot beat what the detector gives for those frames.
"""
import csv, json, os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "week5"))
import event_metrics as em  # noqa: E402


def main(argv):
    ann = em.load_annotations(argv[0])
    ref_root, out = argv[1], argv[2]
    only = set(argv[4].split(",")) if len(argv) > 4 and argv[3] == "--clips" else None
    rows_out = []
    for clip_id, clip in sorted(ann.items()):
        if only and clip_id not in only:
            continue
        path = os.path.join(ref_root, clip_id, "reference.jsonl")
        if not os.path.exists(path) or not clip["events"]:
            continue
        fr = [json.loads(l) for l in open(path) if l.strip()]
        for e in clip["events"]:
            inside = [f for f in fr if e["start"] <= f["pts_us"] <= e["end"]]
            if not inside:
                continue
            t_first = min(f["pts_us"] for f in inside)
            win = [f for f in inside if f["pts_us"] - t_first <= 1_000_000]
            det = [f for f in inside if f["detected"]]
            dwin = [f for f in win if f["detected"]]
            first_det = min((f["pts_us"] - t_first) / 1000 for f in det) if det else None
            rows_out.append({"clip": clip_id, "view": e.get("view"), "interval_frames": len(inside),
                             "window_frames": len(win), "window_detected": len(dwin),
                             "window_hit_rate": round(len(dwin) / len(win), 3) if win else None,
                             "interval_detected": len(det),
                             "interval_hit_rate": round(len(det) / len(inside), 3),
                             "first_detected_ms": None if first_det is None else round(first_det, 1)})
    with open(out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows_out[0]))
        w.writeheader(); w.writerows(rows_out)
    for r in rows_out:
        print(r)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
