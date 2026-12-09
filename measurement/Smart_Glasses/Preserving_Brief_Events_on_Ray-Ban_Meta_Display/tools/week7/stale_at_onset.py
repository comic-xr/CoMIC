#!/usr/bin/env python3
"""How often is the first inference that starts after an event's onset a STALE (pre-event) frame? (Week 7, R004/R005)

Usage: python3 -I stale_at_onset.py ANNOTATIONS CLIPS_ROOT RUNS_ROOT [RUNS_ROOT ...] --out OUT.json

For every run and labelled event: onset = replay time of the first labelled visible frame. The first processed frame whose
inference START is at or after the onset is classified by its own timestamp: `pre_event` (its pts is before the labelled
start: the frame showed no bottle), `in_event`, or `post_event`. Also reports the age of that frame at inference start
(inference_start - callback time, ms) and the delay from onset to that inference start. Counts only; no model.
"""
import json, os, statistics, sys
from collections import defaultdict
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "week5"))
import event_metrics as em  # noqa: E402


def main(argv):
    out = argv[argv.index("--out") + 1]
    args = [a for i, a in enumerate(argv) if a != "--out" and (i == 0 or argv[i - 1] != "--out")]
    ann = em.load_annotations(args[0]); clips_root = args[1]
    res = {}
    for root in args[2:]:
        agg = defaultdict(lambda: {"event_runs": 0, "pre_event": 0, "in_event": 0, "post_event": 0, "age_ms": [], "delay_ms": []})
        for run in em.find_runs(root):
            clip = ann[run["clip"]]
            if not clip["events"]:
                continue
            ci = em.clip_index(clips_root, run["clip"])
            rows = em.load_rows(run["dir"])
            t0 = em.replay_origin(rows, ci["offset_by_pts"])
            proc = sorted((r for r in rows if r.get("outcome") == "processed" and r.get("inference_start_ns")), key=lambda r: r["inference_start_ns"])
            for e in clip["events"]:
                first = next((f for f in ci["frames"] if f["pts_us"] >= e["start"]), None)
                if first is None or t0 is None:
                    continue
                onset = t0 + first["offset_ns"]
                r = next((x for x in proc if x["inference_start_ns"] >= onset), None)
                if r is None:
                    continue
                a = agg[run["policy"]]
                a["event_runs"] += 1
                a["pre_event" if r["pts_us"] < e["start"] else "in_event" if r["pts_us"] <= e["end"] else "post_event"] += 1
                if r.get("callback_ns") not in (None, -1):
                    a["age_ms"].append((r["inference_start_ns"] - r["callback_ns"]) / 1e6)
                a["delay_ms"].append((r["inference_start_ns"] - onset) / 1e6)
        res[os.path.basename(root.rstrip("/"))] = {
            p: {"event_runs": a["event_runs"], "pre_event": a["pre_event"], "in_event": a["in_event"], "post_event": a["post_event"],
                "age_ms_median": round(statistics.median(a["age_ms"]), 1) if a["age_ms"] else None,
                "delay_from_onset_ms_median": round(statistics.median(a["delay_ms"]), 1) if a["delay_ms"] else None}
            for p, a in sorted(agg.items())}
    json.dump(res, open(out, "w"), indent=1)
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
