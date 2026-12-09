#!/usr/bin/env python3
"""Timeline figure of representative event-runs (Week 7, requirement T2).

Usage:
  python3 -I plot_failure_timelines.py ANNOTATIONS.csv CLIPS_ROOT RUNS_ROOT REFERENCE_ROOT OUT.png CASE [CASE ...]
  CASE = clip_id:policy:repeat[:title]

One panel per case, time since the first labelled visible frame (replay clock, as in the Week 6 metrics).
Row 1  every frame of the clip in the window: dropped (grey tick, drop reason in the legend), dispatched (blue = detector
       said no bottle, green = detector said bottle), lost before the scheduler (hollow). A red triangle above a frame marks
       a frame the all-frame offline reference recognised.
Row 2  inference of each dispatched frame: bar from dispatch to result (green = bottle reported).
Lines  0 = first visible frame, 1000 ms = deadline, dotted = last labelled visible frame.
"""
import csv, glob, json, os, statistics, struct, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

MAGIC = b"RBCLIP01"
HDR = struct.Struct(">qqbiii")


def frame_table(clip_dir):
    out = []
    with open(os.path.join(clip_dir, "frames.rbf"), "rb") as f:
        assert f.read(8) == MAGIC
        while True:
            h = f.read(HDR.size)
            if len(h) < HDR.size:
                break
            off, pts, flags, w, hh, n = HDR.unpack(h)
            f.seek(n, 1)
            out.append((off, pts, bool(flags & 1)))
    return [r for r in out if not r[2]]


def rows_of(run_dir):
    rows = []
    for p in sorted(glob.glob(os.path.join(run_dir, "frame_events", "*.jsonl"))):
        with open(p) as fh:
            rows += [json.loads(l) for l in fh if l.strip()]
    return rows


def main(argv):
    ann_csv, clips_root, runs_root, ref_root, out = argv[:5]
    cases = [c.split(":", 3) for c in argv[5:]]
    ev = {}
    with open(ann_csv, newline="") as fh:
        for r in csv.DictReader(fh):
            if r["target"].strip() == "pos":
                ev[r["clip_id"]] = (int(float(r["event_start_pts_us"])), int(float(r["event_end_pts_us"])))
    fig, axes = plt.subplots(len(cases), 1, figsize=(11, 2.6 * len(cases)), sharex=True)
    if len(cases) == 1:
        axes = [axes]
    for ax, c in zip(axes, cases):
        clip, pol, rep = c[0], c[1], c[2]
        title = c[3] if len(c) > 3 else f"{clip} {pol} repeat {rep}"
        run_dir = glob.glob(os.path.join(runs_root, clip, f"{pol}*-r{rep}"))[0]
        rows = rows_of(run_dir)
        by_pts = {r["pts_us"]: r for r in rows}
        ft = frame_table(os.path.join(clips_root, clip))
        offs = {p: o for o, p, _ in ft}
        ref = {}
        with open(os.path.join(ref_root, clip, "reference.jsonl")) as fh:
            for l in fh:
                if l.strip():
                    r = json.loads(l); ref[r["pts_us"]] = r
        t0 = statistics.median(r["callback_ns"] - offs[r["pts_us"]] for r in rows if r.get("callback_ns") not in (None, -1) and r["pts_us"] in offs)
        es, ee = ev[clip]
        first = next(o for o, p, _ in ft if p >= es)
        onset = t0 + first
        ms = lambda ns: (ns - onset) / 1e6
        lo, hi = -500, 2200
        for o, p, _ in ft:
            t = ms(t0 + o)
            if not lo <= t <= hi:
                continue
            r = by_pts.get(p)
            if r is None:
                ax.plot([t], [1], marker="x", color="#999999", ms=4)
            elif r.get("inference_start_ns") is not None:
                col = "#2ca02c" if r.get("detected") else "#1f77b4"
                ax.plot([t, t], [0.78, 1.22], color=col, lw=2.2)
                ax.barh(0.25, (r["result_ns"] - r["inference_start_ns"]) / 1e6, left=ms(r["inference_start_ns"]), height=0.28, color=col, alpha=0.55)
            else:
                ax.plot([t, t], [0.88, 1.12], color="#bbbbbb", lw=1)
            if ref.get(p, {}).get("detected"):
                ax.plot([t], [1.38], marker="v", color="#d62728", ms=5)
        ax.axvline(0, color="k", lw=1); ax.axvline(1000, color="#d62728", lw=1.2, ls="--")
        if (ee - es) / 1000 < hi:
            ax.axvline((ee - es) / 1000, color="k", lw=0.8, ls=":")
        ax.set_xlim(lo, hi); ax.set_ylim(0, 1.6); ax.set_yticks([0.25, 1.0]); ax.set_yticklabels(["inference", "frames"], fontsize=8)
        ax.set_title(title, fontsize=9, loc="left")
        ax.spines[["top", "right"]].set_visible(False)
    axes[-1].set_xlabel("ms since the first labelled visible frame (replay clock); dashed red = 1 s deadline; dotted = last visible frame")
    leg = [Line2D([0], [0], color="#bbbbbb", lw=1, label="frame dropped by scheduler"), Line2D([0], [0], color="#1f77b4", lw=2.2, label="dispatched, no bottle reported"),
           Line2D([0], [0], color="#2ca02c", lw=2.2, label="dispatched, bottle reported"), Line2D([0], [0], marker="x", color="#999999", lw=0, label="lost before scheduler"),
           Line2D([0], [0], marker="v", color="#d62728", lw=0, label="recognised by offline reference")]
    axes[0].legend(handles=leg, loc="upper right", fontsize=7, ncol=3, frameon=False)
    fig.tight_layout()
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    fig.savefig(out, dpi=130)
    print("wrote", out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
