#!/usr/bin/env python3
"""The two final figures (Phase 2). Regenerate: python3 -I tools/final/make_figures.py   (from the repository root)

Inputs (all committed): docs/week6-data/test/per_event.csv + summary.csv (primary, real glasses footage, 11 events x 3 repeats x 3 policies = 99 event-runs per
the 33 per policy), and for the supplementary image-insertion panels docs/week7-data/{insertion,photo,scene2}/pilot_metrics/per_event.csv with the clip manifests.
Outputs: docs/final/figures/figure1_recognition.{png,pdf}, figure2_response_misses.{png,pdf}, figure*_source.csv (the plotted numbers).
Totals are asserted against summary.csv before plotting. Policy colours: fixed order P0 blue, P1 orange, P2 aqua (validated palette), with hatching as the second
encoding. Event-runs are repeats of 11 events; they are not independent samples and no significance is drawn.
"""
import csv, os, sys, textwrap
from collections import defaultdict
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

OUT = "docs/final/figures"
WRAP = lambda t, n: "\n".join(textwrap.wrap(t, n))
POL = ["P0", "P1", "P2"]
COL = {"P0": "#2a78d6", "P1": "#eb6834", "P2": "#1baf7a"}
HAT = {"P0": "", "P1": "//", "P2": "\\\\"}
INK, MUT, GRID = "#0b0b0b", "#52514e", "#e4e3df"
plt.rcParams.update({"font.size": 10.5, "axes.edgecolor": MUT, "axes.labelcolor": INK, "xtick.color": MUT, "ytick.color": MUT, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.titleweight": "bold", "axes.titlesize": 11, "figure.dpi": 130})
os.makedirs(OUT, exist_ok=True)


def rd(p):
    return list(csv.DictReader(open(p)))


w6 = rd("docs/week6-data/test/per_event.csv")
summ = {r["policy"]: r for r in rd("docs/week6-data/test/summary.csv")}
B = lambda v: v == "True"
for p in POL:                      # assert the plotted numerators against the published summary
    rows = [r for r in w6 if r["policy"] == p]
    assert len(rows) == 33 == int(summ[p]["event_runs"]), p
    assert sum(B(r["on_time"]) for r in rows) == int(summ[p]["on_time"]), p
    assert sum(B(r["detected"]) for r in rows) == int(summ[p]["detected"]), p
    assert sum(B(r["preserved"]) for r in rows) == int(summ[p]["preserved"]), p


def bars(ax, xs, vals, den, p, w, label=None):
    b = ax.bar(xs, [v / d for v, d in zip(vals, den)], w, color=COL[p], hatch=HAT[p], edgecolor="white", linewidth=0.8, label=label, zorder=3)
    for x, v, d in zip(xs, vals, den):
        ax.text(x, v / d + 0.02, f"{v}/{d}", ha="center", va="bottom", fontsize=8.5, color=INK)
    return b


def style(ax, ylab="share of event-runs"):
    ax.set_ylim(0, 1.12); ax.set_ylabel(ylab); ax.grid(axis="y", color=GRID, zorder=0); ax.set_axisbelow(True)
    ax.set_yticks([0, .25, .5, .75, 1]); ax.set_yticklabels(["0", "25%", "50%", "75%", "100%"])


# ---------------------------------------------------------------- data for the supplementary panels
def pilot(name):
    base = f"docs/week7-data/{name}"
    if not os.path.exists(f"{base}/pilot_metrics/per_event.csv"):
        return None
    man = {r["clip_id"]: r for r in rd(f"{base}/insertion_manifest.csv")}
    ev = rd(f"{base}/pilot_metrics/per_event.csv")
    cnt = defaultdict(lambda: [0, 0])      # (policy, frames) -> [on time, n]  full_frame bottle only
    resp = defaultdict(list)
    for r in ev:
        m = man[r["clip"]]
        if m["mode"] != "full_frame":
            continue
        k = (r["policy"], int(m["replaced_frames"])); cnt[k][1] += 1; cnt[k][0] += B(r["on_time"])
        resp[r["policy"]].append((float(r["response_ms"]) if r["response_ms"] else None))
    return cnt, resp


PIL = [("insertion", "Stand-in stills (existing recording)"), ("photo", "Own glasses photographs"), ("scene2", "Second scene (stand-in)")]
pil = {n: pilot(n) for n, _ in PIL}

# ---------------------------------------------------------------- FIGURE 1
fig = plt.figure(figsize=(10.5, 9.2))
gs = fig.add_gridspec(2, 2, height_ratios=[1, 1], hspace=0.62, wspace=0.28)
src1 = []
ax = fig.add_subplot(gs[0, 0])
x = np.arange(3); w = 0.36
for i, p in enumerate(POL):
    rows = [r for r in w6 if r["policy"] == p]
    ot, de = sum(B(r["on_time"]) for r in rows), sum(B(r["detected"]) for r in rows)
    bars(ax, [i - w / 2], [ot], [33], p, w, None)
    b2 = ax.bar([i + w / 2], [de / 33], w, color=COL[p], alpha=0.35, edgecolor=COL[p], hatch=HAT[p], linewidth=0.8, zorder=3)
    ax.text(i + w / 2, de / 33 + 0.02, f"{de}/33", ha="center", va="bottom", fontsize=8.5)
    src1.append(["A_week6_overall", p, "on_time", ot, 33]); src1.append(["A_week6_overall", p, "detected", de, 33])
ax.set_xticks(x); ax.set_xticklabels(POL); style(ax)
ax.set_title("A. Real footage, all events\nleft bar: on time (1 s); right: detected", loc="left", fontsize=10.5)
ax = fig.add_subplot(gs[0, 1])
cells = [("stationary", "0.5"), ("stationary", "1.5"), ("head_turn", "0.5"), ("head_turn", "1.5")]
names = {"stationary": "stationary", "head_turn": "head turn"}
w = 0.26
for j, p in enumerate(POL):
    vals, den = [], []
    for v, d in cells:
        rows = [r for r in w6 if r["policy"] == p and r["view"] == v and r["duration_class"] == d]
        vals.append(sum(B(r["on_time"]) for r in rows)); den.append(len(rows))
        src1.append(["B_week6_by_condition", p, f"{v}_{d}s_class", vals[-1], den[-1]])
    bars(ax, np.arange(4) + (j - 1) * (w + 0.02), vals, den, p, w, p)
ax.set_xticks(range(4)); ax.set_xticklabels([f"{names[v]}\n{d} s class\n({sum(1 for r in w6 if r['policy']=='P0' and r['view']==v and r['duration_class']==d)} runs)" for v, d in cells], fontsize=9)
style(ax, "on time within 1 s"); ax.legend(frameon=False, ncol=3, loc="upper right", fontsize=8)
ax.set_title("B. Real footage by condition (on time within 1 s)", loc="left", fontsize=10.5)
for k, (n, title) in enumerate(PIL):
    if pil[n] is None:
        continue                      # the second scene was generated but not replayed: stated in the footnote
    ax = fig.add_subplot(gs[1, k])
    cnt = pil[n][0]
    for j, p in enumerate(POL):
        vals = [cnt[(p, f)][0] for f in (6, 12, 24, 36)]; den = [cnt[(p, f)][1] for f in (6, 12, 24, 36)]
        bars(ax, np.arange(4) + (j - 1) * 0.28, vals, den, p, 0.26)
        for f, v, d in zip((6, 12, 24, 36), vals, den):
            src1.append([f"C_{n}_full_frame", p, f"{f}_frames", v, d])
    ax.set_xticks(range(4)); ax.set_xticklabels(["6 f\n0.25 s", "12 f\n0.5 s", "24 f\n1.0 s", "36 f\n1.5 s"], fontsize=8); style(ax, "on time within 1 s")
    ax.set_title(f"{'CDE'[k]}. Inserted picture: {title}".replace("Stand-in stills (existing recording)", "stand-in stills"), loc="left", fontsize=10.5)
fig.suptitle(WRAP("Figure 1. On-time recognition by policy. A, B: primary real-glasses evaluation (11 events x 3 repeats). C, D: supplementary inserted-picture events (9 event-runs per bar).", 95), x=0.01, ha="left", fontsize=11, fontweight="bold", y=0.995)
fig.text(0.01, 0.005, "Event-runs are repeats of 11 real events (top) or of 3 base clips (bottom), not independent samples; no significance is claimed. Bottom panels are inserted still pictures, not natural bottle "
         "appearances. A second scene was generated and validated but not replayed, so it is not shown. Composite-box insertions are omitted here (the detector almost never recognises them; see report). Colours: blue P0, orange P1, aqua P2 (hatching repeats the identity).",
         fontsize=8, color=MUT, wrap=True)
fig.savefig(f"{OUT}/figure1_recognition.png", bbox_inches="tight"); fig.savefig(f"{OUT}/figure1_recognition.pdf", bbox_inches="tight"); plt.close(fig)
with open(f"{OUT}/figure1_source.csv", "w", newline="") as f:
    wr = csv.writer(f); wr.writerow(["panel", "policy", "series", "numerator", "denominator"]); wr.writerows(src1)

# ---------------------------------------------------------------- FIGURE 2
fig = plt.figure(figsize=(10.5, 13))
gs = fig.add_gridspec(3, 2, height_ratios=[1.1, 1, 1.25], hspace=0.62, wspace=0.34)
src2 = []
ax = fig.add_subplot(gs[0, :])
rng = np.random.RandomState(1)
TOP = 4200
for i, p in enumerate(POL):
    rows = [r for r in w6 if r["policy"] == p]
    for r in rows:
        jx = i + rng.uniform(-0.28, 0.28)
        if B(r["detected"]):
            y = float(r["response_ms"]); late = not B(r["on_time"])
            ax.scatter(jx, y, s=34, color=COL[p], edgecolor="white", linewidth=0.8, zorder=3, marker="o" if not late else "s")
            src2.append(["A", p, r["clip"][-13:], r["repeat"], r["response_ms"], "late" if late else "on_time"])
        else:
            ax.scatter(jx, TOP, s=44, color=COL[p], marker="x", linewidth=1.6, zorder=3)
            src2.append(["A", p, r["clip"][-13:], r["repeat"], "", "not_detected"])
ax.axhline(1000, color=INK, lw=1.2, ls="--", zorder=2); ax.text(-0.45, 1040, "1 s deadline", ha="left", va="bottom", fontsize=8)
ax.axhline(TOP - 250, color=MUT, lw=0.8, ls=":"); ax.text(-0.45, TOP + 110, "no detection (x)", fontsize=8, color=MUT)
ax.set_xticks(range(3)); ax.set_xticklabels(POL); ax.set_xlim(-0.5, 2.5); ax.set_ylim(0, TOP + 400)
ax.set_yticks([0, 1000, 2000, 3000, 4000]); ax.set_ylabel("response time from first event frame (ms)"); ax.grid(axis="y", color=GRID, zorder=0)
ax.set_title("A. Real footage: response time of every event-run\ncircle on time, square late, x never detected", loc="left", fontsize=10.5)
ax = fig.add_subplot(gs[1, 0])
for i, p in enumerate(POL):
    rows = [r for r in w6 if r["policy"] == p]
    on = sum(B(r["on_time"]) for r in rows); late = sum(B(r["detected"]) and not B(r["on_time"]) for r in rows); miss = sum(not B(r["detected"]) for r in rows)
    left = 0
    for n, lab, a in ((on, "on time", 1.0), (late, "late (detected after 1 s)", 0.5), (miss, "not detected", 0.18)):
        ax.barh(i, n, left=left, color=COL[p], alpha=a, hatch=HAT[p], edgecolor="white", linewidth=1.2, zorder=3)
        if n:
            ax.text(left + n / 2, i, str(n), ha="center", va="center", fontsize=8, color=INK if a < 0.6 else "white")
        left += n
    src2.append(["B", p, "on_time/late/not_detected", f"{on}/{late}/{miss}", "", ""])
ax.set_yticks(range(3)); ax.set_yticklabels(POL); ax.invert_yaxis(); ax.set_xlim(0, 33); ax.set_xlabel("event-runs (of 33)")
ax.set_title("B. Outcome of 33 event-runs\ndark on time, mid late, pale never", loc="left", fontsize=10.5)
ax = fig.add_subplot(gs[2, :])
ev = sorted({r["clip"] for r in w6})
M = np.zeros((len(ev), 3), int)
for r in w6:
    if B(r["on_time"]):
        M[ev.index(r["clip"]), POL.index(r["policy"])] += 1
im = ax.imshow(M, cmap="Blues", vmin=0, vmax=3, aspect="auto")
for i in range(len(ev)):
    for j in range(3):
        ax.text(j, i, str(M[i, j]), ha="center", va="center", color="white" if M[i, j] >= 2 else INK, fontsize=8)
        src2.append(["C", POL[j], ev[i][-13:], "", int(M[i, j]), "on_time_repeats_of_3"])
meta = {r["clip"]: (r["view"], r["duration_class"]) for r in w6}
ax.set_yticks(range(len(ev))); ax.set_yticklabels([f"{i+1}  ...{c[-9:]}  ({'stat' if meta[c][0]=='stationary' else 'head'}, {meta[c][1]})" for i, c in enumerate(ev)], fontsize=9)
ax.set_xticks(range(3)); ax.set_xticklabels(POL); ax.xaxis.tick_top()
ax.set_title("C. Paired per-event view: on-time repeats (0-3) for each of the 11 unique events\n(5 events are never on time under any policy; no event is on time in all 3 repeats)", loc="left", fontsize=10.5, pad=26)
ax = fig.add_subplot(gs[1, 1])
mk = {"insertion": "o", "photo": "s", "scene2": "^"}
for i, p in enumerate(POL):
    for n, title in PIL:
        if pil[n] is None:
            continue
        ys = [y for y in pil[n][1][p] if y is not None]
        ax.scatter(i + rng.uniform(-0.3, 0.3, len(ys)), ys, s=14, color=COL[p], marker=mk[n], alpha=0.55, linewidths=0, zorder=3)
ax.axhline(1000, color=INK, lw=1.2, ls="--"); ax.set_xticks(range(3)); ax.set_xticklabels(POL); ax.set_ylabel("response time (ms)"); ax.grid(axis="y", color=GRID, zorder=0)
ax.set_title("D. Inserted full-frame events: response time\ncircle stand-in, square own photo", loc="left", fontsize=10.5)
fig.suptitle(WRAP("Figure 2. Response time and missed events. A-C: primary real-glasses evaluation (replay). D: supplementary inserted-picture events", 95),
             x=0.01, ha="left", fontsize=11, fontweight="bold", y=0.998)
fig.text(0.01, 0.003, WRAP("Response time = first correct detection result minus the scheduled arrival of the first event frame (phone clock; not display latency). Missed events (x) have no finite response time and are shown in the top band, "
         "not dropped. Repeats are not independent samples.", 118), fontsize=8, color=MUT)
fig.savefig(f"{OUT}/figure2_response_misses.png", bbox_inches="tight"); fig.savefig(f"{OUT}/figure2_response_misses.pdf", bbox_inches="tight"); plt.close(fig)
with open(f"{OUT}/figure2_source.csv", "w", newline="") as f:
    wr = csv.writer(f); wr.writerow(["panel", "policy", "item", "repeat_or_counts", "value", "class"]); wr.writerows(src2)
print("wrote figures; supplementary panels:", {n: pil[n] is not None for n, _ in PIL})
