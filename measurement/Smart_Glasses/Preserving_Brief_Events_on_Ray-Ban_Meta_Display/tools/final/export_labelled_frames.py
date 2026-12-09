#!/usr/bin/env python3
"""Exports labelled real frames of one replayed glasses clip for each policy (no rendering of anything that did not happen).

Usage (repository root):  python3 -I tools/final/export_labelled_frames.py [RAW_ROOT] OUT_DIR
For clip live-1793315581044 (held-out, bottle visible 3.32 s), repeat 1 of P0, P1 and P2: every received frame from -400 ms to +3600 ms (time since the first labelled
visible frame, replay clock) is copied from the offline-reference thumbnails and named with its time, its frame index and what the policy did with it:
PROCESSED_BOTTLE, PROCESSED_no-bottle, DROPPED_<reason> (latest_replaced / queue_full / fallback_replaced) or LOST_before_scheduler (no ledger row).
Also writes the ledger rows of that window as CSV and one labelled contact sheet per policy. Source of every label: the frame ledger of the run.
"""
import csv, glob, json, os, shutil, statistics, struct, sys
from PIL import Image, ImageDraw, ImageFont

args = [a for a in sys.argv[1:]]
RAW = os.path.expanduser(args[0]) if len(args) > 1 else os.path.expanduser("~/Downloads")
OUT = os.path.expanduser(args[-1])
CLIP = "live-1793315581044"
RUNS = [("P0", "P0-r1", "keep-latest"), ("P1", "P1-r1", "FIFO of 3"), ("P2", "P2-t0.003121-r1", "change-triggered")]
LO, HI = -400.0, 3600.0
HDR = struct.Struct(">qqbiii")


def frame_table(d):
    out = []
    with open(os.path.join(d, "frames.rbf"), "rb") as f:
        assert f.read(8) == b"RBCLIP01"
        while True:
            h = f.read(HDR.size)
            if len(h) < HDR.size:
                break
            off, pts, flags, w, hh, n = HDR.unpack(h)
            f.seek(n, 1)
            out.append((off, pts, bool(flags & 1)))
    return [r for r in out if not r[2]]


def font(sz, bold=False):
    for p in ("/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf",):
        if os.path.exists(p):
            return ImageFont.truetype(p, sz)
    return ImageFont.load_default()


ann = [r for r in csv.DictReader(open("docs/week6-data/annotations_frame_exact.csv")) if r["clip_id"] == CLIP][0]
es, ee = int(ann["event_start_pts_us"]), int(ann["event_end_pts_us"])
ft = frame_table(f"{RAW}/week5_work/clips/{CLIP}")
offs = {p: o for o, p, _ in ft}
first_off = next(o for o, p, _ in ft if p >= es)
ref_dir = f"{RAW}/week5_work/phone/reference_all/{CLIP}"
ref = {}
for l in open(f"{ref_dir}/reference.jsonl"):
    if l.strip():
        r = json.loads(l)
        ref[r["pts_us"]] = r
thumbs = {int(os.path.basename(p)[1:6]): p for p in glob.glob(ref_dir + "/thumbs/f*.jpg")}
published = {(r["policy"], r["repeat"]): r for r in csv.DictReader(open("docs/week6-data/test/per_event.csv")) if r["clip"] == CLIP}

COL = {"PROCESSED_BOTTLE": (40, 170, 90), "PROCESSED_no-bottle": (60, 120, 210), "DROPPED": (215, 70, 60), "LOST": (130, 130, 130)}
os.makedirs(os.path.join(OUT, "ledger_tables"), exist_ok=True)
summary = []
for name, run, desc in RUNS:
    d = glob.glob(f"{RAW}/week6_work/phone/week6_test/{CLIP}/{run}")[0]
    rows = [json.loads(l) for fp in sorted(glob.glob(d + "/frame_events/*.jsonl")) for l in open(fp) if l.strip()]
    by_pts = {r["pts_us"]: r for r in rows}
    t0 = statistics.median(r["callback_ns"] - offs[r["pts_us"]] for r in rows if r.get("callback_ns") not in (None, -1) and r["pts_us"] in offs)
    onset = t0 + first_off
    ms = lambda ns: None if ns is None else round((ns - onset) / 1e6, 1)
    pdir = os.path.join(OUT, "labelled_frames", f"{name}_{desc.replace(' ', '_')}")
    os.makedirs(pdir, exist_ok=True)
    items, csv_rows, first_correct = [], [], None
    for o, p, _ in ft:
        t = (o - first_off) / 1e6
        r = by_pts.get(p)
        if r is not None and r["outcome"] == "processed" and r.get("detected") and es <= p <= ee and r.get("result_ns") is not None:
            first_correct = r["result_ns"] if first_correct is None else min(first_correct, r["result_ns"])
        if not LO <= t <= HI:
            continue
        i = ref.get(p, {}).get("idx")
        j = i
        while j is not None and j >= 0 and j not in thumbs:
            j -= 1
        if r is None:
            status, lab = "LOST_before_scheduler", "LOST"
        elif r["outcome"] == "processed":
            status = "PROCESSED_BOTTLE" if r.get("detected") else "PROCESSED_no-bottle"; lab = status
        else:
            status = "DROPPED_" + str(r.get("drop_reason")); lab = "DROPPED"
        in_event = es <= p <= ee
        fname = f"t{t:+07.0f}ms__frame{i if i is not None else 'NA'}__{status}{'__bottle-visible' if in_event else ''}.jpg"
        if j is not None and j >= 0:
            shutil.copy(thumbs[j], os.path.join(pdir, fname))
        items.append((t, i, status, lab, in_event, thumbs.get(j)))
        csv_rows.append(dict(policy=name, time_ms_since_first_visible_frame=round(t, 1), frame_index=i, bottle_visible_in_frame=in_event, status=status,
                             arrival_ms=None if r is None else ms(r["arrival_ns"]), dispatch_ms=None if r is None else ms(r.get("dispatch_ns")),
                             result_ms=None if r is None else ms(r.get("result_ns")), detector_reported_bottle=None if r is None else r.get("detected"),
                             confidence=None if r is None else r.get("confidence"), replaced_by_frame_seq=None if r is None else r.get("replaced_by")))
    with open(os.path.join(OUT, "ledger_tables", f"{name}_ledger_window.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(csv_rows[0].keys())); w.writeheader(); w.writerows(csv_rows)
    resp = (first_correct - onset) / 1e6
    pub = float(published[(name, "1")]["response_ms"])
    assert abs(resp - pub) <= 0.15, (name, resp, pub)
    cnt = {k: sum(1 for x in items if x[2].startswith(k)) for k in ("PROCESSED_BOTTLE", "PROCESSED_no-bottle", "DROPPED", "LOST")}
    summary.append(dict(policy=name, rule=desc, frames_in_window=len(items), processed_with_bottle=cnt["PROCESSED_BOTTLE"], processed_no_bottle=cnt["PROCESSED_no-bottle"],
                        dropped_by_policy=cnt["DROPPED"], lost_before_scheduler=cnt["LOST"], first_correct_result_ms=round(resp, 1), within_1s=resp <= 1000))
    # contact sheet
    cols, tw, th = 10, 96, 171
    rowsn = (len(items) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * (tw + 6) + 6, 110 + rowsn * (th + 40) + 6), (250, 250, 250))
    dr = ImageDraw.Draw(sheet)
    dr.text((8, 6), f"{name} ({desc}): every received frame of one replayed glasses clip, -400 ms to +3600 ms", font=font(17, True), fill=(20, 20, 20))
    dr.text((8, 30), "t = ms since the first frame that shows the bottle (replay clock). Border: green = processed, bottle reported; blue = processed, no bottle;", font=font(13), fill=(60, 60, 60))
    dr.text((8, 48), "red = dropped by the policy; grey = lost before the scheduler. Source: frame ledger of the run. Thumbnails come from the offline all-frame reference.", font=font(13), fill=(60, 60, 60))
    dr.text((8, 68), f"First correct result (bottle in an event frame): {resp:,.0f} ms after that frame. Totals: processed+bottle {cnt['PROCESSED_BOTTLE']}, processed no bottle {cnt['PROCESSED_no-bottle']}, "
                     f"dropped {cnt['DROPPED']}, lost {cnt['LOST']}.", font=font(13, True), fill=(20, 20, 20))
    for k, (t, i, status, lab, in_ev, path) in enumerate(items):
        x, y = 6 + (k % cols) * (tw + 6), 100 + (k // cols) * (th + 40)
        if path:
            sheet.paste(Image.open(path).convert("RGB").resize((tw, th)), (x, y))
        dr.rectangle([x - 2, y - 2, x + tw + 1, y + th + 1], outline=COL[lab], width=3)
        dr.text((x, y + th + 3), f"{t:+.0f} ms", font=font(12, True), fill=(20, 20, 20))
        dr.text((x, y + th + 18), {"latest_replaced": "dropped: replaced", "queue_full": "dropped: full", "fallback_replaced": "dropped: replaced"}.get(status.replace("DROPPED_", ""), status.replace("PROCESSED_", "").replace("_before_scheduler", "")), font=font(11), fill=COL[lab])
        if in_ev:
            dr.text((x + tw - 26, y + 2), "B", font=font(12, True), fill=(255, 255, 255))
    sheet.save(os.path.join(OUT, "labelled_frames", f"{name}_contact_sheet.png"))

with open(os.path.join(OUT, "ledger_tables", "summary_of_this_clip.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(summary[0].keys())); w.writeheader(); w.writerows(summary)
print(json.dumps(summary, indent=1))
