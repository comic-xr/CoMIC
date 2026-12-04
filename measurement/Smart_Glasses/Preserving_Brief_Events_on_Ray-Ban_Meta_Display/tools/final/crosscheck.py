#!/usr/bin/env python3
"""Cross-check of every headline number between raw per-event data, the committed summary, the final table, the figure source data, the report and the README (Phase 8.2).
python3 -I tools/final/crosscheck.py OUT.json   (repository root). Reference figures (6/1/7, 26/26/24, 33/33/33, 11 events) are recomputed from per_event.csv, not assumed."""
import csv, json, os, re, sys
E = list(csv.DictReader(open("docs/week6-data/test/per_event.csv")))
S = {r["policy"]: r for r in csv.DictReader(open("docs/week6-data/test/summary.csv"))}
B = lambda v: v == "True"
res, bad = {}, []
events = {r["clip"] for r in E}
res["unique_events"] = len(events); res["event_runs_per_policy"] = {p: sum(1 for r in E if r["policy"] == p) for p in ("P0", "P1", "P2")}
for p in ("P0", "P1", "P2"):
    rows = [r for r in E if r["policy"] == p]
    res[p] = {"on_time": sum(B(r["on_time"]) for r in rows), "detected": sum(B(r["detected"]) for r in rows), "preserved": sum(B(r["preserved"]) for r in rows)}
    for k in ("on_time", "detected", "preserved"):
        if res[p][k] != int(S[p][k]):
            bad.append(f"{p} {k}: per_event {res[p][k]} vs summary {S[p][k]}")
expect = {"P0": (6, 26, 33), "P1": (1, 26, 33), "P2": (7, 24, 33)}
for p, (o, d, pr) in expect.items():
    if (res[p]["on_time"], res[p]["detected"], res[p]["preserved"]) != (o, d, pr):
        bad.append(f"{p} differs from the reference figures: {res[p]}")
if res["unique_events"] != 11 or set(res["event_runs_per_policy"].values()) != {33}:
    bad.append("event structure differs from 11 events x 3 repeats")
table = open("docs/final/comparison_table.md").read(); rep = open("report/source/main.tex").read() if os.path.exists("report/source/main.tex") else ""; rd = open("README.md").read()
for name, txt in (("table", table), ("report", rep), ("README", rd)):
    if not txt:
        continue   # the report is added in a separate pull request; skip it when absent
    for s in ("6/33", "1/33", "7/33"):
        if s not in txt:
            bad.append(f"{name} lacks {s}")
for s in ("26/33", "24/33"):
    if (rep and s not in rep) or s not in table:
        bad.append(f"{s} missing in report or table")
if not re.search(r"P0 6/33, P1 1/33, P2 7/33", rd):
    bad.append("README headline sentence missing")
fs = {(r["policy"], r["series"]): int(r["numerator"]) for r in csv.DictReader(open("docs/final/figures/figure1_source.csv")) if r["panel"] == "A_week6_overall"}
for p in expect:
    if fs[(p, "on_time")] != res[p]["on_time"] or fs[(p, "detected")] != res[p]["detected"]:
        bad.append(f"figure 1 source differs for {p}")
res["problems"] = bad; res["all_ok"] = not bad
json.dump(res, open(sys.argv[1], "w"), indent=1); print(json.dumps({k: res[k] for k in ("unique_events", "P0", "P1", "P2", "all_ok")})); [print("PROBLEM", b) for b in bad]
sys.exit(0 if not bad else 1)
