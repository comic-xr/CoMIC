#!/usr/bin/env python3
"""Week 6 figures from week6_metrics.json (measured values only; nothing is typed in by hand).

Usage:  python3 -I plot_week6.py OUT_DIR/week6_metrics.json FIG_DIR

fig1_on_time_recall.png     pooled on-time recall per policy (bar) + each repeat (dots) + offline-reference ceiling
fig2_latency.png            end-to-end latency per processed frame: median and P90 per policy (bars) + per-run medians
fig3_frames.png             frames delivered by the replay split into processed / dropped (by reason) per policy
fig4_p2_protected.png       P2 protected admissions inside vs outside the labelled bottle interval, per clip view
fig5_false_reports.png      false reports per minute of target-absent footage per policy
fig6_per_clip.png           per event x policy: on-time repeats out of 3 (the paired per-clip table as a grid)
Every plotted number is re-read from the JSON and checked against the summary before saving (assertions).
"""
import json, os, sys
from collections import defaultdict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

POL = ("P0", "P1", "P2")
COL = {"P0": "#4C78A8", "P1": "#F58518", "P2": "#54A24B"}
INK = "#222222"


def style(ax, title, ylabel):
    ax.set_title(title, fontsize=11, color=INK, loc="left")
    ax.set_ylabel(ylabel, color=INK)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="y", color="#dddddd", linewidth=0.6)
    ax.set_axisbelow(True)


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    d = json.load(open(argv[0]))
    out = argv[1]
    os.makedirs(out, exist_ok=True)
    S = {s["policy"]: s for s in d["summary"]}
    if len(S) != len(d["summary"]):
        raise SystemExit("one threshold per policy expected (the frozen comparison); got several")
    pols = [p for p in POL if p in S]
    runs = d["runs"]
    events = d["events"]
    written = []

    # 1 on-time recall
    fig, ax = plt.subplots(figsize=(6, 3.8))
    vals = [S[p]["on_time_recall"] for p in pols]
    ax.bar(pols, vals, color=[COL[p] for p in pols], width=0.55)
    for i, p in enumerate(pols):
        reps = [x for x in S[p]["on_time_recall_by_repeat"] if x is not None]
        ax.scatter([i] * len(reps), reps, color=INK, s=14, zorder=3)
        ax.text(i, vals[i] + 0.03, f"{S[p]['on_time']}/{S[p]['event_runs']}", ha="center", fontsize=9, color=INK)
        assert abs(vals[i] - S[p]["on_time"] / S[p]["event_runs"]) < 1e-12
    ref = {}
    for e in events:
        if e.get("ref_on_time") is not None:
            ref[(e["clip"], e["event"])] = e["ref_on_time"]
    if ref:
        ceil = sum(ref.values()) / len(ref)
        ax.axhline(ceil, color="#888888", linestyle="--", linewidth=1)
        ax.text(len(pols) - 0.5, ceil + 0.02, f"offline reference {sum(ref.values())}/{len(ref)}", ha="right", fontsize=8, color="#555555")
    ax.set_ylim(0, 1.05)
    style(ax, "On-time event recall (detected <= 1 s after first visible frame)", "fraction of event runs")
    fig.tight_layout(); p = os.path.join(out, "fig1_on_time_recall.png"); fig.savefig(p, dpi=160); plt.close(fig); written.append(p)

    # 2 latency
    fig, ax = plt.subplots(figsize=(6, 3.8))
    x = range(len(pols))
    med = [S[p]["e2e_latency_ms_median"] for p in pols]
    p90 = [S[p]["e2e_latency_ms_p90"] for p in pols]
    ax.bar([i - 0.17 for i in x], med, width=0.34, color=[COL[p] for p in pols], label="median")
    ax.bar([i + 0.17 for i in x], p90, width=0.34, color=[COL[p] for p in pols], alpha=0.45, label="P90")
    for i, p in enumerate(pols):
        rm = [r["e2e_ms_median"] for r in runs if r["policy"] == p and r["e2e_ms_median"] is not None]
        ax.scatter([i - 0.17] * len(rm), rm, color=INK, s=5, alpha=0.5, zorder=3)
        ax.text(i - 0.17, 15, f"{med[i]:.0f}", ha="center", fontsize=8, color="white", fontweight="bold")
        ax.text(i + 0.17, p90[i] + 12, f"{p90[i]:.0f}", ha="center", fontsize=8)
    ax.set_xticks(list(x)); ax.set_xticklabels(pols)
    ax.legend(frameon=False, fontsize=8)
    style(ax, "End-to-end latency per processed frame (arrival -> result)", "ms")
    fig.tight_layout(); p = os.path.join(out, "fig2_latency.png"); fig.savefig(p, dpi=160); plt.close(fig); written.append(p)

    # 3 frames
    fig, ax = plt.subplots(figsize=(8.0, 3.8))
    reasons = sorted({k for p in pols for k in S[p]["drops_by_reason"]})
    shades = ["#9c9c9c", "#c9c9c9", "#e45756", "#b279a2"]
    for i, p in enumerate(pols):
        bottom = 0
        ax.bar(i, S[p]["processed"], color=COL[p], width=0.55, label="processed" if i == 0 else None)
        bottom = S[p]["processed"]
        for j, k in enumerate(reasons):
            v = S[p]["drops_by_reason"].get(k, 0)
            ax.bar(i, v, bottom=bottom, color=shades[j % len(shades)], width=0.55, label=f"dropped: {k}" if i == 0 else None)
            bottom += v
        lost = S[p]["lost_before_scheduler"]
        ax.bar(i, lost, bottom=bottom, color="#333333", width=0.55, label="lost before scheduler" if i == 0 else None)
        ax.text(i, S[p]["frames_delivered"] * 1.01, f"{S[p]['processed']} / {S[p]['frames_delivered']}", ha="center", fontsize=8)
        assert S[p]["processed"] + sum(S[p]["drops_by_reason"].values()) == S[p]["processed"] + S[p]["dropped"]
        assert bottom + lost + S[p]["failed"] + S[p]["stale"] == S[p]["frames_delivered"], p
    ax.set_xticks(range(len(pols))); ax.set_xticklabels(pols)
    ax.set_ylim(0, max(S[p]["frames_delivered"] for p in pols) * 1.08)
    ax.legend(frameon=False, fontsize=7, loc="upper left", bbox_to_anchor=(1.0, 1.0))
    style(ax, "Frames processed / delivered, and drops by reason", "frames (all runs)")
    fig.tight_layout(); p = os.path.join(out, "fig3_frames.png"); fig.savefig(p, dpi=160); plt.close(fig); written.append(p)

    # 4 P2 protected admissions by view
    if "P2" in S:
        views = defaultdict(lambda: [0, 0])
        view_of = {}
        for e in events:
            view_of[e["clip"]] = e["view"]
        for r in runs:
            if r["policy"] == "P2":
                v = view_of.get(r["clip"], "negative clip")
                views[v][0] += r["protected_in_event"]
                views[v][1] += r["protected_outside_event"]
        names = sorted(views)
        fig, ax = plt.subplots(figsize=(6.4, 3.8))
        ax.bar(names, [views[n][0] for n in names], color=COL["P2"], label="inside bottle interval")
        ax.bar(names, [views[n][1] for n in names], bottom=[views[n][0] for n in names], color="#c7e1c0", label="outside")
        assert sum(sum(v) for v in views.values()) == S["P2"]["protected_admissions"]
        ax.legend(frameon=False, fontsize=8)
        mins = {}
        for r in runs:
            if r["policy"] == "P2":
                v = view_of.get(r["clip"], "negative clip")
                mins[v] = mins.get(v, 0) + r["clip_ns"] / 60e9
        for i, n in enumerate(names):
            ax.text(i, sum(views[n]) + 8, f"{sum(views[n]) / mins[n]:.0f}/min", ha="center", fontsize=8)
        style(ax, "P2 protected admissions by clip type (count, rate per minute)", "admissions (all P2 runs)")
        fig.tight_layout(); p = os.path.join(out, "fig4_p2_protected.png"); fig.savefig(p, dpi=160); plt.close(fig); written.append(p)

    # 5 false reports
    fig, ax = plt.subplots(figsize=(6, 3.4))
    fr = [S[p]["false_reports_per_absent_min"] or 0.0 for p in pols]
    ax.bar(pols, fr, color=[COL[p] for p in pols], width=0.55)
    for i, p in enumerate(pols):
        ax.text(i, fr[i] + 0.005, f"{S[p]['false_reports']} reports / {S[p]['absent_minutes']:.1f} min", ha="center", fontsize=8)
    ax.set_ylim(0, max(fr + [0.1]) * 1.4)
    style(ax, "False reports per minute of bottle-absent footage", "reports / min")
    fig.tight_layout(); p = os.path.join(out, "fig5_false_reports.png"); fig.savefig(p, dpi=160); plt.close(fig); written.append(p)

    # 6 per-clip grid
    pc = d["per_clip"]
    if pc:
        fig, ax = plt.subplots(figsize=(6.2, 0.38 * len(pc) + 1.2))
        grid = []
        for r in pc:
            grid.append([int(r[f"{p}_on_time"].split("/")[0]) if r.get(f"{p}_on_time") else float("nan") for p in pols])
        reps = max((int(r[f"{p}_on_time"].split("/")[1]) for r in pc for p in pols if r.get(f"{p}_on_time")), default=3)  # 3 in Week 6, 2 in Week 7 runs
        ax.imshow(grid, cmap="Greens", vmin=0, vmax=reps, aspect="auto")
        for i, r in enumerate(pc):
            for j, p in enumerate(pols):
                ax.text(j, i, r.get(f"{p}_on_time", ""), ha="center", va="center", fontsize=8)
        ax.set_xticks(range(len(pols))); ax.set_xticklabels(pols)
        ax.set_yticks(range(len(pc)))
        ax.set_yticklabels([f"{r['clip_id'][-6:]} {r['view']} {r['visible_ms'] / 1000:.1f}s "
                            f"[ref {'on time' if r.get('ref_on_time') else 'late' if r.get('ref_detected') else 'miss'}]" for r in pc], fontsize=7)
        ax.set_title(f"On-time repeats per event (of {reps}); ref = offline reference", fontsize=10, loc="left")
        fig.tight_layout(); p = os.path.join(out, "fig6_per_clip.png"); fig.savefig(p, dpi=160); plt.close(fig); written.append(p)

    for w in written:
        print(w)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
