#!/usr/bin/env python3
"""Image-insertion pipeline for genuinely short events (Week 7, supervisor requirement T1).

Builds SUPPLEMENTARY clips in the app's clip format (frames.rbf + manifest.json, see ClipFormat.kt) by replacing N consecutive
frames of a real, bottle-absent glasses recording with a still image. The original recordings are never modified.

Base footage = a contiguous SEGMENT of a development recording whose every frame ffmpeg (libavcodec) decodes cleanly: the SDK stream
has transport losses, so ~1/3 of the frames of every recording are undecodable by libavcodec (the phone's hardware decoder
conceals them, which would bake concealment artefacts into the new clips). Segments are listed in the plan with their frame range.

Usage:
  python3 -I insert_event.py build PLAN.json OUT_CLIPS_ROOT OUT_META_DIR [--only CLIP_ID,...]
  python3 -I insert_event.py validate PLAN.json CLIPS_ROOT META_DIR OUT_JSON
  python3 -I insert_event.py preview PLAN.json OUT.png          the stills with the composite box drawn (check a new photograph's box)

A plan source is {"clip", "idx", "box"} (a frame of a recording) or {"image", "box"} (a user photograph, cover-cropped to the footage size).

What is inserted (two modes; they are NOT equivalent and are always labelled as such):
  full_frame     the still replaces the WHOLE frame (scene cut). Strong global change at the first and last inserted frame, so a
                 change-triggered policy can fire there whatever the picture shows. The negative control uses a bottle-absent still.
  composite_box  only the rectangular region `box` of the still (the bottle's detector box) is blended into the original frame at the
                 same position, with a feathered edge. Local change only. The control blends the same region from a bottle-absent still.
  reencode_only  no insertion; the base clip goes through the same decode -> encode path (isolates codec effects).
Insertion REPLACES frames (it does not lengthen the clip): frame count and pts stay those of the base segment; arrival offsets are either the recorded ones re-based to 0
(plan "timing": "recorded") or a regular 24-fps grid, frame i at floor(i * 1e9 / 24) ns ("timing": "regular_24fps", the default), so that 6 / 12 / 24 / 36 frames last exactly
0.25 / 0.5 / 1.0 / 1.5 s (the recorded glasses stream is jittery: 6 frames lasted 183-255 ms). Either way
every policy receives the same frames at the same times as in a normal replay. Inserted frames are consecutive recorded frames
(the nominal 24-FPS durations 6/12/24/36 frames = 0.25/0.5/1.0/1.5 s).

Pipeline: HEVC access units -> ffmpeg decode (frames the decoder cannot output are replaced by the previous output frame and listed in
the manifest) -> insertion -> libx265 (no B-frames, IDR every 48 frames, parameter sets repeated at each IDR) -> access-unit split -> frames.rbf with the
base clip's arrival offsets and pts. Labels are frame-exact BY CONSTRUCTION (first / last replaced frame). Provenance of every input
(hashes, source clip/frame, ffmpeg and x265 versions) goes to <META_DIR>/<clip>.insertion.json.
"""
import hashlib, json, os, re, shutil, struct, subprocess, sys, tempfile
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "week5"))
import clip_tool as ct  # noqa: E402

FEATHER_PX = 12
X265_PARAMS = "keyint=48:min-keyint=48:scenecut=0:bframes=0:repeat-headers=1:log-level=error"
CRF = "16"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def tool_versions():
    v = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True).stdout.splitlines()[0]
    return {"ffmpeg": v}


def decode_clip(clip_dir, tmp):
    """-> (frames uint8 [N,H,W,3] memmap in clip record order, substituted record indices, (W,H), records).

    Frames libavcodec cannot decode (missing references) are NOT output by ffmpeg; each output frame is mapped back to its clip record
    through the byte position of its packet (ffprobe pkt_pos; ffmpeg >= 7 no longer prints it in showinfo). Undecodable records are
    filled with the previous decoded frame and listed in `substituted`; callers that need clean footage reject those ranges."""
    import bisect
    recs = ct.read_clip(clip_dir, with_data=True)
    es = os.path.join(tmp, "in.h265")
    with open(es, "wb") as fh:
        for r in recs:
            fh.write(r["data"])
    w, h = recs[0]["w"], recs[0]["h"]
    raw = os.path.join(tmp, "dec.rgb")
    res = subprocess.run(["ffmpeg", "-v", "error", "-i", es, "-vsync", "0", "-f", "rawvideo", "-pix_fmt", "rgb24", raw], capture_output=True, text=True)
    pos = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "frame=pkt_pos", "-of", "csv=p=0", es], capture_output=True, text=True).stdout.split()
    size = w * h * 3
    n_out = os.path.getsize(raw) // size
    if n_out != len(pos):
        raise SystemExit(f"decode mapping failed for {clip_dir}: {n_out} decoded frames vs {len(pos)} packet positions")
    out = np.memmap(raw, dtype=np.uint8, mode="r", shape=(n_out, h, w, 3))
    starts, acc = [], 0
    for r in recs:
        starts.append(acc); acc += r["size"]
    by_idx = {}
    for k, p_ in enumerate(pos):
        i = bisect.bisect_right(starts, int(p_.split(",")[0])) - 1
        if i not in by_idx:
            by_idx[i] = k
    frames = np.memmap(os.path.join(tmp, "aligned.rgb"), dtype=np.uint8, mode="w+", shape=(len(recs), h, w, 3))
    subst, last = [], None
    first_ok = min(by_idx)
    for i in range(len(recs)):
        if i in by_idx:
            frames[i] = out[by_idx[i]]; last = i
        else:
            subst.append(i)
            frames[i] = frames[last] if last is not None else out[by_idx[first_ok]]
    return frames, subst, (w, h), recs


def fit_cover(img, w, h):
    from PIL import Image
    im = Image.fromarray(img)
    s = max(w / im.width, h / im.height)
    im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    l, t = (im.width - w) // 2, (im.height - h) // 2
    return np.asarray(im.crop((l, t, l + w, t + h)))


def feather_mask(h, w, box, feather):
    l, t, r, b = [int(round(x)) for x in box]
    m = np.zeros((h, w), np.float32)
    m[t:b, l:r] = 1.0
    if feather > 0:
        import cv2
        k = feather * 2 + 1
        m = cv2.GaussianBlur(m, (k, k), feather / 2.0)
        m[t + feather:b - feather, l + feather:r - feather] = 1.0
    return m[..., None]


def composite(base, still, box, feather=FEATHER_PX):
    m = feather_mask(base.shape[0], base.shape[1], box, feather)
    return np.clip(base.astype(np.float32) * (1 - m) + still.astype(np.float32) * m, 0, 255).astype(np.uint8)


def split_access_units(es):
    """Split an Annex-B HEVC stream into access units (one coded picture each; parameter sets/SEI stay with the picture they precede)."""
    nals = []
    i, n = 0, len(es)
    while True:
        j = es.find(b"\x00\x00\x01", i)
        if j < 0:
            break
        start = j - 1 if j > 0 and es[j - 1] == 0 else j
        nals.append((start, j + 3))
        i = j + 3
    units, cur_start, seen_vcl, pending = [], None, False, None
    info = []
    for k, (s, p) in enumerate(nals):
        t = (es[p] >> 1) & 0x3F
        first = bool(es[p + 2] & 0x80) if t < 32 else None
        info.append((s, t, first))
    au_starts = []
    run_start = None
    for k, (s, t, first) in enumerate(info):
        if t < 32:  # VCL
            if first:
                au_starts.append(run_start if run_start is not None else s)
            run_start = None
        elif t in (32, 33, 34, 35, 39):  # VPS SPS PPS AUD prefix-SEI start a new picture's header run
            if run_start is None:
                run_start = s
        else:
            pass
    au_starts.append(len(es))
    return [es[au_starts[i]:au_starts[i + 1]] for i in range(len(au_starts) - 1)]


def encode(frames_iter, w, h, n, tmp):
    out = os.path.join(tmp, "out.h265")
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", "24", "-i", "pipe:0",
           "-c:v", "libx265", "-crf", CRF, "-preset", "fast", "-pix_fmt", "yuv420p", "-x265-params", X265_PARAMS, "-f", "hevc", out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in frames_iter:
        p.stdin.write(np.ascontiguousarray(f).tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise SystemExit("ffmpeg encode failed")
    with open(out, "rb") as fh:
        units = split_access_units(fh.read())
    if len(units) != n:
        raise SystemExit(f"encoder produced {len(units)} access units for {n} frames")
    return units


def write_clip(out_dir, clip_id, recs, units, notes, git_commit):
    os.makedirs(out_dir, exist_ok=True)
    payload = 0
    with open(os.path.join(out_dir, "frames.rbf"), "wb") as f:
        f.write(ct.MAGIC)
        for r, u in zip(recs, units):
            f.write(ct.HDR.pack(r["offset_ns"], r["pts_us"], 0, r["w"], r["h"], len(u)))
            f.write(u); payload += len(u)
    dur = recs[-1]["offset_ns"] - recs[0]["offset_ns"]
    man = {"version": 1, "clip_id": clip_id, "source": "insert", "created_wall_ms": 0, "git_commit": git_commit, "frame_count": len(recs),
           "payload_bytes": payload, "duration_ns": dur, "width": recs[0]["w"], "height": recs[0]["h"], "truncated": False, "notes": notes}
    with open(os.path.join(out_dir, "manifest.json"), "w") as f:
        json.dump(man, f, separators=(",", ":"))


def git_head():
    try:
        return subprocess.check_output(["git", "-C", os.path.dirname(os.path.abspath(__file__)), "rev-parse", "--short", "HEAD"], text=True).strip()
    except Exception:
        return "unknown"


def seg_id(base):
    return f"{base['clip'][-6:]}"


def clip_specs(plan):
    """All clips the plan describes: dicts with clip_id, base (plan entry), mode, content, frames."""
    out = []
    for base in plan["bases"]:
        out.append({"clip_id": f"ins-{seg_id(base)}-reencode", "base": base, "mode": "reencode_only", "content": "none", "frames": 0})
        for mode in plan["modes"]:
            for content in ("bottle", "control"):
                for n in plan["frames"]:
                    out.append({"clip_id": f"ins-{seg_id(base)}-{mode}-{content}-{n}f", "base": base, "mode": mode, "content": content, "frames": n})
    return out


def load_photo(path):
    """RGB array of a user photograph with its EXIF orientation applied (phone photos are often stored rotated)."""
    from PIL import Image, ImageOps
    return np.asarray(ImageOps.exif_transpose(Image.open(os.path.expanduser(path))).convert("RGB"))


def load_still(src, clips_root, tmp, tag, base0):
    """A source still at the base footage's resolution: a frame of a recording ({"clip", "idx"}) or a user photograph ({"image"}).
    Photographs are cover-cropped (aspect kept, centre crop) to the footage size."""
    brecs = ct.read_clip(os.path.join(clips_root, base0["clip"]))
    w, h = brecs[0]["w"], brecs[0]["h"]
    if "image" in src:
        path = os.path.expanduser(src["image"])
        img = fit_cover(load_photo(path), w, h)
        return {"img": img, "src": {k: v for k, v in src.items()}, "src_sha": sha256(path), "origin": "user-supplied photograph",
                "fit": "cover-crop to %dx%d" % (w, h)}
    d = os.path.join(tmp, "src_" + tag); os.makedirs(d)
    fr, sub, (w2, h2), _ = decode_clip(os.path.join(clips_root, src["clip"]), d)
    if src["idx"] in sub:
        raise SystemExit(f"source frame {src['clip']}#{src['idx']} is not decodable by ffmpeg")
    img = np.array(fr[src["idx"]])
    return {"img": img if (w2, h2) == (w, h) else fit_cover(img, w, h), "src": {k: v for k, v in src.items()},
            "src_sha": sha256(os.path.join(clips_root, src["clip"], "frames.rbf")),
            "origin": "frame of an existing REAL glasses recording (stand-in; NOT a new photograph)",
            "fit": "none (same resolution as the base footage)" if (w2, h2) == (w, h) else "cover-crop"}


def preview(plan_path, out_png):
    """Writes the stills with the composite box drawn, side by side, for checking a plan (and a photograph's box) by eye."""
    from PIL import Image, ImageDraw
    plan = json.load(open(plan_path))
    clips_root = os.path.expanduser(plan["clips_root"])
    tiles = []
    with tempfile.TemporaryDirectory() as tmp:
        for tag, src in plan["sources"].items():
            st = load_still(src, clips_root, tmp, tag, plan["bases"][0])
            im = Image.fromarray(st["img"]); dr = ImageDraw.Draw(im)
            dr.rectangle(plan["sources"]["bottle"]["box"], outline=(255, 0, 0), width=3)
            dr.text((8, 8), f"{tag}: {st['origin']}", fill=(255, 0, 0))
            tiles.append(im)
    canvas = Image.new("RGB", (sum(t.width for t in tiles), max(t.height for t in tiles)))
    x = 0
    for t in tiles:
        canvas.paste(t, (x, 0)); x += t.width
    canvas.save(out_png)
    return 0


def segment(recs, base, timing="regular_24fps"):
    """Records a..a+count of a base clip, offsets re-based (recorded timing) or replaced by the regular 24-fps grid; payload dropped."""
    a, c = base["first"], base["count"]
    seg = [dict(r) for r in recs[a:a + c]]
    o0 = seg[0]["offset_ns"]
    for i, r in enumerate(seg):
        r["offset_ns"] = i * 1_000_000_000 // 24 if timing == "regular_24fps" else r["offset_ns"] - o0
        r.pop("data", None)
    return seg


def build(plan_path, out_root, meta_dir, only=None):
    plan = json.load(open(plan_path))
    clips_root = os.path.expanduser(plan["clips_root"])
    os.makedirs(meta_dir, exist_ok=True)
    specs = [s for s in clip_specs(plan) if not only or s["clip_id"] in only]
    head = git_head()
    s0 = plan["start_rel"]
    with tempfile.TemporaryDirectory() as tmp:
        stills = {}
        for content, src in plan["sources"].items():
            stills[content] = load_still(src, clips_root, tmp, content, plan["bases"][0])
        by_base = {}
        for s in specs:
            by_base.setdefault(s["base"]["clip"], []).append(s)
        for bclip, group in by_base.items():
            base = group[0]["base"]
            d = os.path.join(tmp, "base_" + bclip); os.makedirs(d)
            frames_all, subst, (w, h), recs_all = decode_clip(os.path.join(clips_root, bclip), d)
            a, c = base["first"], base["count"]
            bad = [i for i in subst if a <= i < a + c]
            if bad:
                raise SystemExit(f"{bclip}: segment {a}..{a + c - 1} contains {len(bad)} undecodable frames (first {bad[0]})")
            recs = segment(recs_all, base, plan.get("timing", "regular_24fps"))
            frames = frames_all[a:a + c]
            base_sha = sha256(os.path.join(clips_root, bclip, "frames.rbf"))
            for s in group:
                n = s["frames"]
                still = None if s["mode"] == "reencode_only" else stills[s["content"]]["img"]

                def gen():
                    for i in range(len(recs)):
                        f = frames[i]
                        if s["mode"] == "full_frame" and s0 <= i < s0 + n:
                            yield still
                        elif s["mode"] == "composite_box" and s0 <= i < s0 + n:
                            yield composite(np.asarray(f), still, plan["sources"]["bottle"]["box"])
                        else:
                            yield f
                units = encode(gen(), w, h, len(recs), tmp)
                notes = f"supplementary insertion clip; base={bclip}[{a}:{a + c}]; mode={s['mode']}; content={s['content']}; replaced_frames={n}; start_rel={s0}"
                write_clip(os.path.join(out_root, s["clip_id"]), s["clip_id"], recs, units, notes, head)
                nxt = recs[s0 + n]["offset_ns"] if n else None
                meta = {"clip_id": s["clip_id"], "dataset": plan["dataset"], "base_clip": bclip, "base_first_record": a, "base_record_count": c,
                        "base_frames_rbf_sha256": base_sha, "timing": plan.get("timing", "regular_24fps"), "mode": s["mode"], "content": s["content"], "replaced_frames": n,
                        "start_idx": s0 if n else None, "end_idx": s0 + n - 1 if n else None,
                        "start_pts_us": recs[s0]["pts_us"] if n else None, "end_pts_us": recs[s0 + n - 1]["pts_us"] if n else None,
                        "interval_ms": None if not n else round((nxt - recs[s0]["offset_ns"]) / 1e6, 1),
                        "frames_total": len(recs),
                        "source": None if still is None else {**stills[s["content"]]["src"], "source_sha256": stills[s["content"]]["src_sha"],
                                                              "origin": stills[s["content"]]["origin"], "fit": stills[s["content"]]["fit"]},
                        "composite_feather_px": FEATHER_PX if s["mode"] == "composite_box" else None,
                        "encoder": {"codec": "libx265", "crf": CRF, "preset": "fast", "x265_params": X265_PARAMS, **tool_versions()},
                        "output_frames_rbf_sha256": sha256(os.path.join(out_root, s["clip_id"], "frames.rbf")), "built_at_commit": head}
                json.dump(meta, open(os.path.join(meta_dir, s["clip_id"] + ".insertion.json"), "w"), indent=1)
                print("built", s["clip_id"])
    return 0


def psnr(a, b):
    mse = np.mean((a.astype(np.float32) - b.astype(np.float32)) ** 2)
    return 99.0 if mse == 0 else float(10 * np.log10(255.0 ** 2 / mse))


def validate(plan_path, clips_root_new, meta_dir, out_json):
    plan = json.load(open(plan_path))
    base_root = os.path.expanduser(plan["clips_root"])
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        base_cache = {}
        for s in clip_specs(plan):
            cid, base = s["clip_id"], s["base"]
            cdir = os.path.join(clips_root_new, cid)
            if not os.path.exists(os.path.join(cdir, "frames.rbf")):
                results.append({"clip_id": cid, "ok": False, "problems": ["missing clip"]}); continue
            meta = json.load(open(os.path.join(meta_dir, cid + ".insertion.json")))
            problems = []
            new_recs = ct.read_clip(cdir, with_data=True)
            if base["clip"] not in base_cache:
                d = os.path.join(tmp, "b_" + base["clip"]); os.makedirs(d)
                bf, bsub, _, brecs = decode_clip(os.path.join(base_root, base["clip"]), d)
                base_cache[base["clip"]] = (bf, bsub, brecs)
            bf, bsub, brecs = base_cache[base["clip"]]
            a, c = base["first"], base["count"]
            seg = segment(brecs, base, plan.get("timing", "regular_24fps"))
            if len(new_recs) != len(seg):
                problems.append(f"frame count {len(new_recs)} != base segment {len(seg)}")
            if any((x["offset_ns"], x["pts_us"], x["w"], x["h"]) != (y["offset_ns"], y["pts_us"], y["w"], y["h"]) for x, y in zip(new_recs, seg)):
                problems.append("offsets/pts/size differ from the base segment")
            if meta["output_frames_rbf_sha256"] != sha256(os.path.join(cdir, "frames.rbf")):
                problems.append("frames.rbf hash differs from the provenance record")
            if sha256(os.path.join(base_root, base["clip"], "frames.rbf")) != meta["base_frames_rbf_sha256"]:
                problems.append("base recording changed since the build")
            if [i for i in bsub if a <= i < a + c]:
                problems.append("base segment contains undecodable frames")
            d1 = os.path.join(tmp, cid + "_new"); os.makedirs(d1)
            nf, nsub, (w, h), _ = decode_clip(cdir, d1)
            if nsub:
                problems.append(f"{len(nsub)} output frames did not decode")
            n = s["frames"]; s0 = plan["start_rel"]
            outside = [i for i in range(len(new_recs)) if not (n and s0 <= i < s0 + n)]
            ps_out = [psnr(np.asarray(nf[i]), np.asarray(bf[a + i])) for i in outside[::4]]
            row = {"clip_id": cid, "mode": s["mode"], "content": s["content"], "frames": n, "frame_count": len(new_recs), "undecodable_output_frames": len(nsub),
                   "psnr_outside_edit_vs_base_min_db": round(min(ps_out), 2), "psnr_outside_edit_vs_base_median_db": round(float(np.median(ps_out)), 2)}
            if n:
                ins = list(range(s0, s0 + n))
                if s["mode"] == "full_frame":
                    ref = np.asarray(nf[ins[0]]).astype(np.int16)
                    row["inserted_frames_max_abs_diff_between_frames"] = int(max(np.abs(np.asarray(nf[i]).astype(np.int16) - ref).max() for i in ins))
                else:
                    l, t, r_, b = [int(x) for x in plan["sources"]["bottle"]["box"]]
                    mid = ins[len(ins) // 2]
                    row["box_region_psnr_vs_original_db"] = round(psnr(np.asarray(nf[mid])[t:b, l:r_], np.asarray(bf[a + mid])[t:b, l:r_]), 2)
                row["interval_ms"] = meta["interval_ms"]
                if (new_recs[s0]["pts_us"], new_recs[s0 + n - 1]["pts_us"]) != (meta["start_pts_us"], meta["end_pts_us"]):
                    problems.append("annotation pts do not match inserted frame pts")
            row["ok"] = not problems; row["problems"] = problems
            results.append(row)
            print(cid, "OK" if not problems else problems)
            shutil.rmtree(d1, ignore_errors=True)
    json.dump({"plan": plan_path, "clips": results, "all_ok": all(r["ok"] for r in results)}, open(out_json, "w"), indent=1)
    return 0 if all(r["ok"] for r in results) else 1


def main(argv):
    if len(argv) >= 4 and argv[0] == "build":
        only = None
        if "--only" in argv:
            only = set(argv[argv.index("--only") + 1].split(","))
        return build(argv[1], argv[2], argv[3], only)
    if len(argv) == 3 and argv[0] == "preview":
        return preview(argv[1], argv[2])
    if len(argv) == 5 and argv[0] == "validate":
        return validate(argv[1], argv[2], argv[3], argv[4])
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
