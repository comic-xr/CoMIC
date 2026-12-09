#!/usr/bin/env python3
"""P2 protected-slot blocking analysis on the Week 6 held-out runs (Week 7, R004). Read-only.

Usage: python3 -I p2_blocking.py ANNOTATIONS CLIPS_ROOT RUNS_ROOT OUT.json

For every P2 run and labelled event, looks at the first 1000 ms after the first visible frame (the deadline window) and
counts the frames whose change score exceeds the frozen threshold ("qualifying", strict >) and what happened to them:
admitted to the protected slot, or sent to the fallback slot because the protected slot was already occupied
("blocked"). For a blocked frame, the occupant is the most recently admitted protected frame that is still waiting; it is
classified as a pre-event frame (pts before the labelled start) or an in-event frame. Counts come from the per-frame
rows (p2_slot, p2_protected_occupied, change); nothing is modelled.
"""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "week5"))
import event_metrics as em  # noqa: E402


def main(argv):
    ann_path, clips_root, runs_root, out = argv
    ann = em.load_annotations(ann_path)
    res = []
    for run in em.find_runs(runs_root):
        if run["policy"] != "P2":
            continue
        clip = ann[run["clip"]]
        if not clip["events"]:
            continue
        ci = em.clip_index(clips_root, run["clip"])
        rows = sorted(em.load_rows(run["dir"]), key=lambda r: r["arrival_ns"])
        t0 = em.replay_origin(rows, ci["offset_by_pts"])
        thr = run["threshold"]
        for e in clip["events"]:
            first = next((f for f in ci["frames"] if f["pts_us"] >= e["start"]), None)
            if first is None or t0 is None:
                continue
            ref = t0 + first["offset_ns"]
            occupant = None  # (pts_us, dispatch_ns or None) of the protected frame currently waiting
            q = prot = blocked = blocked_pre = blocked_in = scored = 0
            first_q_t = None; first_prot_in_event_t = None
            for r in rows:
                t = (r["arrival_ns"] - ref) / 1e6
                # release the occupant once it has been dispatched
                if occupant and occupant[1] is not None and r["arrival_ns"] >= occupant[1]:
                    occupant = None
                if r.get("p2_slot") == "protected":
                    occupant = (r["pts_us"], r.get("dispatch_ns"))
                    if 0 <= t <= 1000 and e["start"] <= r["pts_us"] <= e["end"]:
                        prot += 1
                        if first_prot_in_event_t is None:
                            first_prot_in_event_t = t
                if not (0 <= t <= 1000) or r.get("change") is None or r.get("p2_slot") not in ("protected", "fallback"):
                    continue
                scored += 1
                if r["change"] > thr:
                    q += 1
                    if first_q_t is None:
                        first_q_t = t
                    if r["p2_slot"] == "fallback" and r.get("p2_protected_occupied"):
                        blocked += 1
                        if occupant and occupant[0] < e["start"]:
                            blocked_pre += 1
                        else:
                            blocked_in += 1
            res.append({"clip": run["clip"], "repeat": run["repeat"], "view": e.get("view"), "scored_frames_first_1s": scored, "qualifying_first_1s": q,
                        "protected_in_event_first_1s": prot, "blocked_first_1s": blocked, "blocked_by_pre_event_frame": blocked_pre,
                        "blocked_by_in_event_frame": blocked_in, "first_qualifying_ms": first_q_t,
                        "first_protected_in_event_ms": first_prot_in_event_t})
    tot = lambda k: sum(r[k] for r in res)
    summary = {"event_runs": len(res), "scored_frames_first_1s": tot("scored_frames_first_1s"), "qualifying_first_1s": tot("qualifying_first_1s"), "protected_in_event_first_1s": tot("protected_in_event_first_1s"),
               "blocked_first_1s": tot("blocked_first_1s"), "blocked_by_pre_event_frame": tot("blocked_by_pre_event_frame"),
               "blocked_by_in_event_frame": tot("blocked_by_in_event_frame"),
               "event_runs_with_no_protected_in_event_first_1s": sum(1 for r in res if r["protected_in_event_first_1s"] == 0),
               "event_runs_with_a_block_by_pre_event_frame": sum(1 for r in res if r["blocked_by_pre_event_frame"] > 0)}
    json.dump({"summary": summary, "runs": res}, open(out, "w"), indent=1)
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
