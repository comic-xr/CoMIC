#!/usr/bin/env python3
"""Short-event recording plan and annotation validator (Week 7, R007). Prepares physical recordings; makes no data.

  python3 -I short_event_protocol.py plan OUT.csv [--seed 692]
      Cue sheet for 3 recording sessions x 10 clips: per session every target visible duration (0.25, 0.5, 1.0, 1.5 s) in
      both views (stationary, head_turn) once = 8 positive clips, plus 2 target-absent controls (hand, lighting). Order is
      shuffled inside each session (seed + session). Session S1 is the development session, S2 and S3 are held-out.
  python3 -I short_event_protocol.py validate ANNOTATIONS.csv CLIPS_ROOT [--tol 0.25]
      Reads frame-exact annotations (clip_id,session,target,duration_class,view,event_start_pts_us,event_end_pts_us, the
      Week 6 format) and the recorded clips; reports, per (duration, view), how many clips achieved a LABELLED visible
      duration within +-tol (relative) of the target plus one frame period, and lists clips to re-record. Exit 0 only when
      every class has at least 2 held-out and 1 development clip inside tolerance and no clip is truncated.

Durations are measured on the labelled frames (first to last frame in which the bottle is visible), never on the cue time.
Week 5 showed why: cued 0.5 s / 1.5 s events were visible 1.7-5.9 s.
"""
import argparse, csv, json, os, random, sys

DURATIONS = (0.25, 0.5, 1.0, 1.5)
VIEWS = ("stationary", "head_turn")
SESSIONS = ("S1", "S2", "S3")
CONTROLS = (("neg", "hand"), ("neg", "lighting"))
HELDOUT = ("S2", "S3")


def plan(out, seed=692):
    rows = []
    for s in SESSIONS:
        items = [("pos", d, v) for d in DURATIONS for v in VIEWS] + [("neg", "-", c[1]) for c in CONTROLS]
        random.Random(seed + int(s[1:])).shuffle(items)
        for i, (target, d, v) in enumerate(items, 1):
            rows.append({"session": s, "n_in_session": i, "role": "development" if s == "S1" else "held-out", "target": target,
                         "target_duration_s": d, "view": v,
                         "cue": ("bottle visible for %s s" % d) if target == "pos" else "no bottle in view"})
    with open(out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)
    return rows


def validate(ann_path, clips_root, tol=0.25):
    ann = list(csv.DictReader(open(ann_path)))
    res, problems = [], []
    for a in ann:
        if a["target"] != "pos" or not a.get("event_start_pts_us"):
            continue
        m = json.load(open(os.path.join(clips_root, a["clip_id"], "manifest.json")))
        fps = m["frame_count"] / (m["duration_ns"] / 1e9)
        visible = (int(a["event_end_pts_us"]) - int(a["event_start_pts_us"])) / 1e6 + 1.0 / fps
        target = float(a["duration_class"])
        ok = abs(visible - (target + 1.0 / fps)) <= tol * (target + 1.0 / fps)
        if m.get("truncated"):
            problems.append("%s truncated" % a["clip_id"])
        res.append({"clip": a["clip_id"], "session": a["session"], "view": a["view"], "target_s": target,
                    "visible_s": round(visible, 3), "within_tolerance": ok, "rerecord": not ok})
    classes = {}
    for r in res:
        c = classes.setdefault((r["target_s"], r["view"]), {"dev": 0, "held_out": 0})
        if r["within_tolerance"]:
            c["dev" if r["session"] == "S1" else "held_out"] += 1
    missing = [k for k in ((d, v) for d in DURATIONS for v in VIEWS)
               if classes.get(k, {"dev": 0})["dev"] < 1 or classes.get(k, {"held_out": 0})["held_out"] < 2]
    for r in res:
        print("%s %s %-10s target %.2fs visible %.3fs %s" % (r["clip"], r["session"], r["view"], r["target_s"], r["visible_s"],
                                                           "ok" if r["within_tolerance"] else "RE-RECORD"))
    for k in missing:
        problems.append("class %s s %s has too few in-tolerance clips: %s" % (k[0], k[1], classes.get(k, {"dev": 0, "held_out": 0})))
    for p in problems:
        print("PROBLEM:", p)
    return not problems


def main(argv):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan"); p.add_argument("out"); p.add_argument("--seed", type=int, default=692)
    v = sub.add_parser("validate"); v.add_argument("annotations"); v.add_argument("clips_root"); v.add_argument("--tol", type=float, default=0.25)
    a = ap.parse_args(argv)
    if a.cmd == "plan":
        rows = plan(a.out, a.seed)
        print("%d clips (%d positive) -> %s" % (len(rows), sum(r["target"] == "pos" for r in rows), a.out))
        return 0
    return 0 if validate(a.annotations, a.clips_root, a.tol) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
