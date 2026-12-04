#!/usr/bin/env python3
"""Week 5 clip helper: inspect recorded glasses clips and prepare them for manual labelling.

Usage:
  python3 -I clip_tool.py info CLIP_DIR [CLIP_DIR ...]
  python3 -I clip_tool.py frames CLIP_DIR OUT_DIR [--width 168]
  python3 -I clip_tool.py sheet FRAMES_DIR OUT.png --from IDX --to IDX [--cols 12] [--step 1]
           (FRAMES_DIR = OUT_DIR of `frames`, or the thumbs/ folder of a phone reference run; * = detector hit)
  python3 -I clip_tool.py suggest CLIP_DIR REFERENCE.jsonl [--gap 6]

A clip is the directory the app writes under files/clips/<id>/ (frames.rbf + manifest.json, see ClipFormat.kt).
frames.rbf = b"RBCLIP01" then per frame: arrivalOffsetNs(int64) ptsUs(int64) flags(int8) w(int32) h(int32)
len(int32) bytes, big-endian. Frame index i below is the position in frames.rbf (0 = first received frame).

info     frame count, duration, size, pts range and mean rate of each clip.
frames   decodes the clip with ffmpeg (needs ffmpeg on PATH) and writes one small JPEG per DECODED frame,
         OUT_DIR/f<idx>.jpg, plus OUT_DIR/index.csv (idx, pts_us, offset_ms, decoded). The SDK stream sometimes has
         frames ffmpeg cannot decode (reference errors); they are listed with decoded=0 and have no image. Mapping
         decoded frames back to their index uses ffmpeg's packet timestamps (one packet per frame), so a failed
         frame leaves a gap instead of shifting later frames. Images are for human labelling only; the app's own
         decoder and the phone detector are what the experiment measures.
sheet    contact sheet of frames IDX..IDX with each tile labelled "idx  t=seconds", for finding the first and
         last frame where the bottle is visible. --step N shows every Nth frame (overview of a whole clip).
suggest  candidate event spans from an offline-reference run (every frame through the detector, see
         Week5ReplayTest mode=reference): runs of detected=true frames, merged when separated by <= --gap frames.
         Suggestions only: the label is the human-checked first/last VISIBLE frame, which the detector may miss.
"""
import csv, json, os, re, shutil, struct, subprocess, sys, tempfile

MAGIC = b"RBCLIP01"
HDR = struct.Struct(">qqbiii")


def read_clip(clip_dir, with_data=False):
    """List of dicts (idx, offset_ns, pts_us, config, w, h, size[, data]) in recorded order."""
    out = []
    with open(os.path.join(clip_dir, "frames.rbf"), "rb") as f:
        if f.read(len(MAGIC)) != MAGIC:
            raise ValueError(f"{clip_dir}: not a clip file (bad magic)")
        while True:
            h = f.read(HDR.size)
            if len(h) < HDR.size:
                break
            off, pts, flags, w, hh, n = HDR.unpack(h)
            if not 0 <= n <= 32 * 1024 * 1024:
                raise ValueError(f"{clip_dir}: implausible frame length {n}")
            d = f.read(n)
            if len(d) < n:
                break  # record cut short at the end
            rec = {"idx": len(out), "offset_ns": off, "pts_us": pts, "config": bool(flags & 1), "w": w, "h": hh, "size": n}
            if with_data:
                rec["data"] = d
            out.append(rec)
    return out


def manifest(clip_dir):
    p = os.path.join(clip_dir, "manifest.json")
    return json.load(open(p)) if os.path.exists(p) else {}


def info(clip_dirs):
    rows = []
    for d in clip_dirs:
        fr = read_clip(d)
        m = manifest(d)
        dur = (fr[-1]["offset_ns"] - fr[0]["offset_ns"]) / 1e9 if len(fr) > 1 else 0.0
        r = {"clip": os.path.basename(os.path.normpath(d)), "frames": len(fr), "duration_s": round(dur, 2),
             "fps": round((len(fr) - 1) / dur, 2) if dur > 0 else None,
             "size": f"{fr[0]['w']}x{fr[0]['h']}" if fr else None,
             "pts_first_us": fr[0]["pts_us"] if fr else None, "pts_last_us": fr[-1]["pts_us"] if fr else None,
             "truncated": m.get("truncated"), "git_commit": m.get("git_commit")}
        rows.append(r)
        print(json.dumps(r))
    return rows


def decode_frames(clip_dir, out_dir, width=168):
    if shutil.which("ffmpeg") is None:
        raise SystemExit("ffmpeg not found on PATH")
    fr = read_clip(clip_dir, with_data=True)
    os.makedirs(out_dir, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        es = os.path.join(tmp, "clip.h265")
        with open(es, "wb") as fh:
            for r in fr:
                fh.write(r["data"])
        # Decoded images are written in decode order (o1.jpg, o2.jpg, ...). showinfo prints each output frame's
        # "pos", the byte offset of its packet in the elementary stream; frame k of the clip starts at the sum of the
        # sizes of frames 0..k-1 (ffmpeg reports start + 1), so pos identifies the clip index exactly. A frame that fails to decode simply has
        # no image (no shifting of later frames).
        cmd = ["ffmpeg", "-v", "info", "-i", es, "-vf", f"scale={width}:-2,showinfo",
               "-vsync", "0", "-q:v", "4", os.path.join(tmp, "o%d.jpg")]
        res = subprocess.run(cmd, capture_output=True, text=True)
        shown = [int(m.group(1)) for m in re.finditer(r"\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:\S+\s+pos:\s*(-?\d+)", res.stderr)]
        files = sorted((int(n[1:-4]), n) for n in os.listdir(tmp) if re.fullmatch(r"o\d+\.jpg", n))
        if not files or len(shown) != len(files):
            raise SystemExit(f"ffmpeg decode/mapping failed ({len(files)} images, {len(shown)} positions)\n" + res.stderr[-2000:])
        import bisect
        starts, acc = [], 0
        for r in fr:
            starts.append(acc)
            acc += r["size"]
        decoded, unmapped = {}, 0
        for (_, name), pos in zip(files, shown):
            k = bisect.bisect_right(starts, pos) - 1
            # ffmpeg reports the position of the 3-byte start code inside the 4-byte one, i.e. frame start + 1
            idx = fr[k]["idx"] if k >= 0 and pos - starts[k] <= 4 else None
            if idx is None:
                unmapped += 1
            elif idx not in decoded:
                decoded[idx] = os.path.join(tmp, name)
        if unmapped:
            print(f"note: {unmapped} decoded images did not map to a frame start and were skipped")
        for idx, src in decoded.items():
            shutil.move(src, os.path.join(out_dir, f"f{idx:05d}.jpg"))
    t0 = fr[0]["offset_ns"] if fr else 0
    with open(os.path.join(out_dir, "index.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["idx", "pts_us", "offset_ms", "decoded"])
        for r in fr:
            w.writerow([r["idx"], r["pts_us"], round((r["offset_ns"] - t0) / 1e6, 1), int(r["idx"] in decoded)])
    print(f"{len(decoded)}/{len(fr)} frames decoded -> {out_dir}")
    return len(decoded), len(fr)


def load_index(frames_dir):
    """index.csv written by `frames`, or (phone thumbnails from Week5ReplayTest mode=reference) ../reference.jsonl."""
    p = os.path.join(frames_dir, "index.csv")
    if os.path.exists(p):
        with open(p) as fh:
            return {int(r["idx"]): r for r in csv.DictReader(fh)}
    ref = os.path.join(os.path.dirname(os.path.normpath(frames_dir)), "reference.jsonl")
    out = {}
    with open(ref) as fh:
        for line in fh:
            if line.strip():
                r = json.loads(line)
                out[r["idx"]] = {"idx": r["idx"], "pts_us": r["pts_us"], "offset_ms": r["offset_ms"],
                                 "decoded": 1, "detected": r.get("detected")}
    return out


def sheet(frames_dir, out_png, start, end, cols=12, step=1, highlight=None):
    from PIL import Image, ImageDraw
    idx = load_index(frames_dir)
    ids = [i for i in range(start, end + 1, max(1, step)) if i in idx]
    tiles = []
    for i in ids:
        p = os.path.join(frames_dir, f"f{i:05d}.jpg")
        im = Image.open(p).convert("RGB") if os.path.exists(p) else None
        tiles.append((i, im))
    tw, th = next(((im.width, im.height) for _, im in tiles if im), (168, 300))
    lab = 18
    rows = (len(tiles) + cols - 1) // cols
    W = Image.new("RGB", (cols * tw, rows * (th + lab)), "white")
    d = ImageDraw.Draw(W)
    for k, (i, im) in enumerate(tiles):
        x, y = (k % cols) * tw, (k // cols) * (th + lab)
        if im:
            W.paste(im, (x, y + lab))
            if highlight and highlight[0] <= i <= highlight[1]:
                d.rectangle([x, y + lab, x + tw - 1, y + lab + th - 1], outline="blue", width=3)
        else:
            d.rectangle([x, y + lab, x + tw - 1, y + lab + th - 1], outline="red")
            d.text((x + 4, y + lab + th // 2), "not decoded", fill="red")
        hit = " *" if idx[i].get("detected") in (True, "True") else ""
        d.text((x + 3, y + 3), f"{i}  t={float(idx[i]['offset_ms']) / 1000:.2f}{hit}", fill="red" if hit else "black")
    W.save(out_png)
    print(f"sheet {start}..{end} ({len(tiles)} frames) -> {out_png}")


def suggest(clip_dir, ref_jsonl, gap=6):
    fr = read_clip(clip_dir)
    by_pts = {r["pts_us"]: r for r in fr}
    rows = [json.loads(l) for l in open(ref_jsonl) if l.strip()]
    # reference.jsonl rows (decoded=true) or pipeline frame-event rows (outcome=processed)
    processed = [r for r in rows if r.get("decoded") or r.get("outcome") == "processed"]
    hits = sorted(by_pts[r["pts_us"]]["idx"] for r in processed if r.get("detected") and r["pts_us"] in by_pts)
    spans = []
    for i in hits:
        if spans and i - spans[-1][1] <= gap + 1:
            spans[-1][1] = i
        else:
            spans.append([i, i])
    t0 = fr[0]["offset_ns"] if fr else 0
    out = []
    for a, b in spans:
        n_hit = sum(1 for i in hits if a <= i <= b)
        out.append({"first_idx": a, "last_idx": b, "frames": b - a + 1, "detected_frames": n_hit,
                    "t_start_s": round((fr[a]["offset_ns"] - t0) / 1e9, 2), "t_end_s": round((fr[b]["offset_ns"] - t0) / 1e9, 2),
                    "start_pts_us": fr[a]["pts_us"], "end_pts_us": fr[b]["pts_us"]})
    coverage = len(processed) / len(fr) if fr else 0.0
    print(json.dumps({"clip": os.path.basename(os.path.normpath(clip_dir)), "frames": len(fr),
                      "reference_processed_frames": len(processed), "reference_coverage": round(coverage, 3),
                      "suggested_events": out}, indent=1))
    return out, coverage


def _opt(args, flag, default, cast=str):
    if flag in args:
        i = args.index(flag)
        v = cast(args[i + 1])
        del args[i:i + 2]
        return v
    return default


def main(argv):
    if not argv or argv[0] not in ("info", "frames", "sheet", "suggest"):
        print(__doc__)
        return 2
    cmd, args = argv[0], list(argv[1:])
    if cmd == "info":
        info(args)
    elif cmd == "frames":
        width = _opt(args, "--width", 168, int)
        decode_frames(args[0], args[1], width)
    elif cmd == "sheet":
        a = _opt(args, "--from", None, int)
        b = _opt(args, "--to", None, int)
        cols = _opt(args, "--cols", 12, int)
        step = _opt(args, "--step", 1, int)
        sheet(args[0], args[1], a, b, cols, step)
    else:
        gap = _opt(args, "--gap", 6, int)
        suggest(args[0], args[1], gap)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
