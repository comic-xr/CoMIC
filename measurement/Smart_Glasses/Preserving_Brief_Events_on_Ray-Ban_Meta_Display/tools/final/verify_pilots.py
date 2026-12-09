#!/usr/bin/env python3
"""Independent verification of one image-insertion pilot (final QA, Phase 1.1). Does not import the build tools.

Usage: python3 -I verify_pilots.py NAME INSERTION_DIR CLIPS_DIR RUNS_DIR OUT.json
INSERTION_DIR holds insertion_manifest.csv and annotations_insertion.csv; CLIPS_DIR the generated clips; RUNS_DIR the raw replay logs.
Checks per clip: record count equals the manifest; arrival offsets lie on the regular 24-fps grid (floor(i*1e9/24)); pts strictly increasing;
replaced frames equal the declared length (6/12/24/36); the arrival-offset span of the edit equals (n-1) frame periods; annotation pts equal the pts of the first and last replaced frame;
output hash equals the recorded one. Checks over runs: every planned run has stats.json; per clip every policy was delivered the same frames;
threshold is set only for P2 and is 0.003121; one detector/stream configuration string over all runs; no failed inferences.
"""
import csv, glob, hashlib, json, os, struct, sys
from collections import defaultdict

HDR = struct.Struct(">qqbiii")


def read_rbf(path):
    out = []
    with open(path, "rb") as f:
        assert f.read(8) == b"RBCLIP01"
        while True:
            h = f.read(HDR.size)
            if len(h) < HDR.size:
                break
            off, pts, flags, w, hh, n = HDR.unpack(h)
            f.seek(n, 1)
            if not flags & 1:
                out.append((off, pts))
    return out


def main(a):
    name, ins, clips, runs, outp = a
    man = {r["clip_id"]: r for r in csv.DictReader(open(os.path.join(ins, "insertion_manifest.csv")))}
    ann = {r["clip_id"]: r for r in csv.DictReader(open(os.path.join(ins, "annotations_insertion.csv")))}
    prob, per = [], []
    for c, m in sorted(man.items()):
        p = os.path.join(clips, c, "frames.rbf")
        rec = read_rbf(p)
        offs = [o for o, _ in rec]; pts = [t for _, t in rec]
        ok = {"records": len(rec) == int(m["frames_total"]),
              "grid_24fps": max(abs(o - (i * 10**9) // 24) for i, o in enumerate(offs)) <= 1,
              "pts_increasing": all(b > a for a, b in zip(pts, pts[1:])),
              "hash": hashlib.sha256(open(p, "rb").read()).hexdigest() == m["output_frames_rbf_sha256"]}
        n = int(m["replaced_frames"])
        if n:
            ok["replaced_count"] = int(m["end_idx"]) - int(m["start_idx"]) + 1 == n
            si, ei = int(m["start_idx"]), int(m["end_idx"])
            # the replay timeline is the arrival-offset grid: the edit lasts exactly (n-1) frame periods between its first and last frame
            ok["interval_ms_offsets"] = abs((offs[ei] - offs[si]) / 1e6 - (n - 1) * 1000 / 24) < 0.01
            # the annotation pts are the pts of those two frames (pts keep the base footage's own jitter, at most about 9 ms over 36 frames)
            ok["annotation_pts_are_frame_pts"] = pts[si] == int(m["start_pts_us"]) and pts[ei] == int(m["end_pts_us"])
            if m["content"] == "bottle":
                ok["annotation_pos"] = ann[c]["target"] == "pos" and int(ann[c]["event_start_pts_us"]) == int(m["start_pts_us"]) and int(ann[c]["event_end_pts_us"]) == int(m["end_pts_us"])
            else:
                ok["annotation_neg"] = ann[c]["target"] == "neg"
        else:
            ok["annotation_neg"] = ann[c]["target"] == "neg"
        per.append({"clip": c, **ok})
        prob += [f"{c}: {k}" for k, v in ok.items() if not v]
    stats = [json.load(open(p)) for p in glob.glob(os.path.join(runs, "*", "*", "stats.json"))]
    rj = [json.load(open(p)) for p in glob.glob(os.path.join(runs, "*", "*", "run-*.json"))]
    by = defaultdict(dict)
    for s in stats:
        by[s["clip"]].setdefault(s["policy"], []).append(s)
    runs_ok = {"run_count": len(stats) == 9 * len(man), "per_clip_policy_repeats": all(len(by[c].get(p, [])) == 3 for c in man for p in ("P0", "P1", "P2")),
               "frames_equal_across_policies": all(len({s["frames_delivered"] for pol in by[c].values() for s in pol}) == 1 for c in by),
               "threshold_only_p2": all((s["threshold"] is not None) == (s["policy"] == "P2") for s in stats) and {s["threshold"] for s in stats if s["policy"] == "P2"} == {0.003121},
               "one_config": len({r["config"] for r in rj}) == 1, "no_failed_inferences": all(s["failed"] == 0 for s in stats),
               "all_completed": all(s["completed"] == s["dispatched"] for s in stats)}
    prob += [f"runs: {k}" for k, v in runs_ok.items() if not v]
    res = {"name": name, "clips": len(man), "clip_checks_failed": sum(1 for p in per if not all(v for k, v in p.items() if k != "clip")), "runs": len(stats), "runs_checks": runs_ok,
           "configs": sorted({r["config"] for r in rj}), "git_commits": sorted({s["git_commit"] for s in stats}), "problems": prob, "all_ok": not prob}
    json.dump(res, open(outp, "w"), indent=1)
    print(json.dumps({k: res[k] for k in ("name", "clips", "clip_checks_failed", "runs", "runs_checks", "git_commits", "all_ok")}))
    for p in prob[:10]:
        print("PROBLEM", p)
    return 0 if not prob else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
