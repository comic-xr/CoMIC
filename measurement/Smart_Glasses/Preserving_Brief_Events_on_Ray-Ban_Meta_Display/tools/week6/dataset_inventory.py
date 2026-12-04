#!/usr/bin/env python3
"""Week 6 dataset integrity check and inventory of the 24 Week 5 clips (read-only).

Usage:
  python3 -I dataset_inventory.py CLIPS_LOG.csv SPLIT.json ANNOTATIONS.csv CORRECTIONS.csv CLIPS_ROOT REFERENCE_ROOT \
      --csv inventory.csv --json inventory.json

Per clip: frames.rbf readable, manifest frame count == records in the file, arrival offsets non-decreasing, SDK pts
unique, session in the log == session in the annotations, clip in exactly one of development/test, annotation present,
positive clips have start <= end with both ends on received frames, negative clips have no event, frame-index labels
(corrections) map to the same pts as the annotations, offline reference summary present. Nothing is modified.
Exit status 1 if any clip fails a check.
"""
import csv, hashlib, json, os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "week5"))
from clip_tool import manifest, read_clip  # noqa: E402


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def check_clip(row, split_set, ann, cor, clips_root, ref_root):
    cid = row["clip_id"]
    d = os.path.join(clips_root, cid)
    problems = []
    rec = {"n": int(row["n"]), "clip_id": cid, "session": row["session"], "set": split_set, "target": row["target"],
           "view": row["view"], "duration_class": row["duration_class"]}
    rbf = os.path.join(d, "frames.rbf")
    if not os.path.isfile(rbf):
        rec.update(status="FAIL", problems="frames.rbf missing")
        return rec
    frames = read_clip(d)
    data = [f for f in frames if not f["config"]]
    man = manifest(d)
    offs = [f["offset_ns"] for f in frames]
    pts = [f["pts_us"] for f in data]
    rec.update(bytes=os.path.getsize(rbf), sha256=sha256(rbf), records=len(frames), frames=len(data),
               manifest_frames=man.get("frame_count"), duration_s=round((offs[-1] - offs[0]) / 1e9, 3) if offs else 0,
               truncated=man.get("truncated"), width=data[0]["w"] if data else None, height=data[0]["h"] if data else None)
    if man.get("frame_count") != len(frames):
        problems.append(f"manifest frame_count {man.get('frame_count')} != records {len(frames)}")
    if str(man.get("frame_count")) != row["frames"]:
        problems.append(f"clips_log frames {row['frames']} != manifest {man.get('frame_count')}")
    if any(b < a for a, b in zip(offs, offs[1:])):
        problems.append("arrival offsets decrease")
    if len(set(pts)) != len(pts):
        problems.append("duplicate pts")
    if man.get("truncated"):
        problems.append("truncated")
    a = ann.get(cid)
    if a is None:
        problems.append("no annotation row")
    else:
        if a["session"] != row["session"] or a["target"] != row["target"]:
            problems.append("annotation session/target differs from clips_log")
        if a["target"] == "pos":
            s, e = int(a["event_start_pts_us"]), int(a["event_end_pts_us"])
            idx = {p: i for i, p in enumerate(f["pts_us"] for f in frames)}
            rec.update(event_start_pts_us=s, event_end_pts_us=e, visible_s=round((e - s) / 1e6, 3))
            if not s <= e:
                problems.append("event start > end")
            if s not in idx or e not in idx:
                problems.append("event end not on a received frame")
            else:
                rec.update(event_start_idx=idx[s], event_end_idx=idx[e], event_frames=idx[e] - idx[s] + 1)
                c = cor.get(cid)
                if c is None:
                    problems.append("positive clip without frame-index label")
                elif (int(c["start_idx"]), int(c["end_idx"])) != (idx[s], idx[e]):
                    problems.append("frame-index label does not match annotation pts")
        elif a["event_start_pts_us"] or a["event_end_pts_us"] or cid in cor:
            problems.append("negative clip has an event")
    ref = os.path.join(ref_root, cid, "summary.json")
    if os.path.isfile(ref):
        r = json.load(open(ref))
        rec.update(ref_decoded=r["decoded_frames"], ref_missing=r["missing_frames"], ref_detected_frames=r["detected_frames"])
        if r["frames"] != len(data):
            problems.append(f"reference frames {r['frames']} != clip frames {len(data)}")
    else:
        problems.append("offline reference summary missing")
    rec.update(status="FAIL" if problems else "OK", problems="; ".join(problems))
    return rec


def main(argv):
    args = list(argv)
    opts = {}
    for k in ("--csv", "--json"):
        if k in args:
            i = args.index(k); opts[k] = args[i + 1]; del args[i:i + 2]
    if len(args) != 6:
        print(__doc__)
        return 2
    log_p, split_p, ann_p, cor_p, clips_root, ref_root = args
    log = list(csv.DictReader(open(log_p)))
    split = json.load(open(split_p))
    ann = {r["clip_id"]: r for r in csv.DictReader(open(ann_p))}
    cor = {r["clip_id"]: r for r in csv.DictReader(open(cor_p))}
    dev, test = set(split["development"]), set(split["test"])
    split_problems = []
    if dev & test:
        split_problems.append(f"clips in both sets: {sorted(dev & test)}")
    ids = [r["clip_id"] for r in log]
    if len(set(ids)) != len(ids):
        split_problems.append("duplicate clip ids in clips_log")
    if set(ids) != dev | test:
        split_problems.append("split does not cover exactly the logged clips")
    dev_sessions = sorted({r["session"] for r in log if r["clip_id"] in dev})
    test_sessions = sorted({r["session"] for r in log if r["clip_id"] in test})
    if set(dev_sessions) & set(test_sessions):
        split_problems.append("a session appears in both sets")
    rows = []
    for r in sorted(log, key=lambda r: int(r["n"])):
        s = "development" if r["clip_id"] in dev else "test" if r["clip_id"] in test else "none"
        rows.append(check_clip(r, s, ann, cor, clips_root, ref_root))
    hashes = [r.get("sha256") for r in rows if r.get("sha256")]
    if len(set(hashes)) != len(hashes):
        split_problems.append("two clips have identical frames.rbf (duplicate recording)")
    summary = {
        "clips": len(rows), "ok": sum(r["status"] == "OK" for r in rows), "fail": sum(r["status"] != "OK" for r in rows),
        "frames": sum(r.get("frames", 0) for r in rows), "ref_decoded": sum(r.get("ref_decoded", 0) for r in rows),
        "pos": sum(r["target"] == "pos" for r in rows), "neg": sum(r["target"] == "neg" for r in rows),
        "development": len(dev), "test": len(test), "dev_sessions": dev_sessions, "test_sessions": test_sessions,
        "test_pos": sum(r["target"] == "pos" and r["set"] == "test" for r in rows),
        "dev_pos": sum(r["target"] == "pos" and r["set"] == "development" for r in rows),
        "split_problems": split_problems, "unique_recordings": len(set(hashes)),
    }
    cols = ["n", "clip_id", "session", "set", "target", "view", "duration_class", "frames", "manifest_frames", "records",
            "duration_s", "width", "height", "bytes", "sha256", "truncated", "event_start_idx", "event_end_idx",
            "event_frames", "visible_s", "event_start_pts_us", "event_end_pts_us", "ref_decoded", "ref_missing",
            "ref_detected_frames", "status", "problems"]
    if "--csv" in opts:
        with open(opts["--csv"], "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)
    if "--json" in opts:
        with open(opts["--json"], "w") as fh:
            json.dump({"summary": summary, "clips": rows}, fh, indent=1)
    print(json.dumps(summary))
    for r in rows:
        if r["status"] != "OK":
            print(f"FAIL {r['n']} {r['clip_id']}: {r['problems']}")
    return 0 if summary["fail"] == 0 and not split_problems else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
