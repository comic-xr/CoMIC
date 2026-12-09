#!/usr/bin/env python3
"""Host-side replica of the app's P2 change score (ChangeScorer / LumaThumbnail), for artefact analysis of generated clips.

score = mean |thumb_t - thumb_{t-1}| / 255 over 96 x 72 luma thumbnails; the whole frame is stretched to 96 x 72 by integer-floor cell
mapping (x * 96 / width, y * 72 / height) with the rounded mean of each cell ((sum + n/2) / n), exactly as LumaThumbnail.kt.
Input = the Y plane of the clip decoded by ffmpeg (libavcodec); the phone decodes with its hardware HEVC decoder, so values can differ
slightly from the logged ones: `compare` quantifies that on an original clip before the replica is relied upon.

Usage:
  python3 -I change_score_host.py scores CLIP_DIR OUT.json          per-record change score (None where the record is undecodable)
  python3 -I change_score_host.py compare CLIP_DIR RUN_DIR          host score vs the `change` logged by a Week 6 P2 replay of the same clip
  python3 -I change_score_host.py edit-table META_DIR CLIPS_ROOT OUT.csv
        per generated clip: host change score at the first replaced frame (onset), at the first frame after the edit (offset), the
        maximum within +-3 frames of each, the clip's median and 95th percentile (baseline), the share of frames above the frozen
        threshold 0.003121 and whether onset / offset exceed it. Host values are an APPROXIMATION of the logged ones (see `compare`).
"""
import glob, json, os, subprocess, sys, tempfile
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import insert_event as ie  # noqa: E402

W_T, H_T = 96, 72


def thumb(y):
    h, w = y.shape
    col = (np.arange(w, dtype=np.int64) * W_T // w)
    row = (np.arange(h, dtype=np.int64) * H_T // h)
    sums = np.zeros((H_T, W_T), np.int64)
    np.add.at(sums, (row[:, None], col[None, :]), y.astype(np.int64))
    cnt = np.zeros((H_T, W_T), np.int64)
    np.add.at(cnt, (row[:, None], col[None, :]), 1)
    return ((sums + cnt // 2) // cnt).astype(np.int64)


def luma_frames(clip_dir, tmp):
    """-> (Y planes [N,h,w] by record index (None where undecodable), records)."""
    import bisect
    recs = ie.ct.read_clip(clip_dir, with_data=True)
    es = os.path.join(tmp, "in.h265")
    with open(es, "wb") as fh:
        for r in recs:
            fh.write(r["data"])
    w, h = recs[0]["w"], recs[0]["h"]
    raw = os.path.join(tmp, "dec.y")
    subprocess.run(["ffmpeg", "-v", "error", "-i", es, "-vsync", "0", "-f", "rawvideo", "-pix_fmt", "gray", raw], check=True, stderr=subprocess.DEVNULL)
    pos = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "frame=pkt_pos", "-of", "csv=p=0", es], capture_output=True, text=True).stdout.split()
    n_out = os.path.getsize(raw) // (w * h)
    if n_out != len(pos):
        raise SystemExit("decode mapping failed")
    out = np.memmap(raw, dtype=np.uint8, mode="r", shape=(n_out, h, w))
    starts, acc = [], 0
    for r in recs:
        starts.append(acc); acc += r["size"]
    by_idx = {}
    for k, p_ in enumerate(pos):
        i = bisect.bisect_right(starts, int(p_.split(",")[0])) - 1
        by_idx.setdefault(i, k)
    return [None if i not in by_idx else np.asarray(out[by_idx[i]]) for i in range(len(recs))], recs


def scores(clip_dir):
    with tempfile.TemporaryDirectory() as t:
        ys, recs = luma_frames(clip_dir, t)
        th = [None if y is None else thumb(y) for y in ys]
    res = []
    for i in range(len(th)):
        if i == 0 or th[i] is None or th[i - 1] is None:
            res.append(None)
        else:
            res.append(float(np.abs(th[i] - th[i - 1]).sum()) / (W_T * H_T) / 255.0)
    return res, recs


def main(argv):
    if len(argv) == 3 and argv[0] == "scores":
        s, recs = scores(argv[1])
        json.dump({"pts_us": [r["pts_us"] for r in recs], "change": s}, open(argv[2], "w"))
        return 0
    if len(argv) == 3 and argv[0] == "compare":
        s, recs = scores(argv[1])
        logged = {}
        for f in glob.glob(os.path.join(argv[2], "frame_events", "*.jsonl")):
            for l in open(f):
                if l.strip():
                    r = json.loads(l)
                    if r.get("change") is not None and r["change"] >= 0:
                        logged[r["pts_us"]] = r["change"]
        pts = [r["pts_us"] for r in recs]
        pairs = [(s[i], logged[pts[i]]) for i in range(1, len(recs)) if s[i] is not None and pts[i] in logged and pts[i - 1] in logged]
        d = np.array([abs(a - b) for a, b in pairs])
        thr = 0.003121
        agree = sum(1 for a, b in pairs if (a > thr) == (b > thr))
        print(json.dumps({"frames_compared": len(pairs), "abs_diff_median": float(np.median(d)), "abs_diff_p95": float(np.percentile(d, 95)), "abs_diff_max": float(d.max()),
                          "above_threshold_agreement": f"{agree}/{len(pairs)}", "logged_median": float(np.median([b for a, b in pairs])), "host_median": float(np.median([a for a, b in pairs]))}))
        return 0
    if len(argv) == 4 and argv[0] == "edit-table":
        import csv
        meta_dir, clips_root, out = argv[1:]
        rows = []
        for f in sorted(os.listdir(meta_dir)):
            if not f.endswith(".insertion.json"):
                continue
            m = json.load(open(os.path.join(meta_dir, f)))
            sc, _ = scores(os.path.join(clips_root, m["clip_id"]))
            vals = [x for x in sc if x is not None]
            row = {"clip_id": m["clip_id"], "mode": m["mode"], "content": m["content"], "frames": m["replaced_frames"], "base": m["base_clip"],
                   "median": round(float(np.median(vals)), 5), "p95": round(float(np.percentile(vals, 95)), 5), "max": round(max(vals), 5),
                   "share_above_threshold": round(sum(1 for x in vals if x > 0.003121) / len(vals), 3)}
            if m["replaced_frames"]:
                a, b = m["start_idx"], m["end_idx"] + 1
                near = lambda i: [sc[j] for j in range(max(1, i - 3), min(len(sc), i + 4)) if sc[j] is not None]
                row.update({"onset": round(sc[a], 5), "offset": round(sc[b], 5), "onset_max_pm3": round(max(near(a)), 5), "offset_max_pm3": round(max(near(b)), 5),
                            "onset_above_threshold": sc[a] > 0.003121, "offset_above_threshold": sc[b] > 0.003121,
                            "inside_edit_max": round(max(x for x in sc[a + 1:b] if x is not None), 5) if b - a > 1 else None})
            rows.append(row)
            print(m["clip_id"], row.get("onset"), row.get("offset"))
        keys = ["clip_id", "mode", "content", "frames", "base", "median", "p95", "max", "share_above_threshold", "onset", "offset", "onset_max_pm3", "offset_max_pm3",
                "onset_above_threshold", "offset_above_threshold", "inside_edit_max"]
        with open(out, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=keys); w.writeheader(); w.writerows(rows)
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
