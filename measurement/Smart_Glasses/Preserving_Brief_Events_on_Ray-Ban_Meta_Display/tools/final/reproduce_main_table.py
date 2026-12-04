#!/usr/bin/env python3
"""Reproduces the main table of the report (Table I: detection within 1 s, 33 event-runs per policy, paired analysis) from the included files.

Usage (package root, Python 3.9+, standard library only):   python3 tools/final/reproduce_main_table.py

Inputs (all included):
  docs/week6-data/test/per_event.csv   one row per event-run: 11 held-out event clips x 3 repeats x 3 policies = 99 rows
  docs/week6-data/test/per_run.csv     one row per replay run (144), with the P2 threshold used
  docs/week7-data/paired_stats_week6.json   saved paired statistics (re-derived here by tools/week7/paired_stats.py)
  docs/week6-data/test/verify_test.json     saved per-run verification record (frozen P2 threshold)
  report/source/tables_gen.tex         the table as printed in the report
Exit code 0 only if every check passes. No raw recordings or ledgers are needed (they are private and not included)."""
import csv, json, os, subprocess, sys, tempfile
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
P = ["P0", "P1", "P2"]; ok = True
def check(label, cond, detail=""):
    global ok; ok &= bool(cond); print(("PASS  " if cond else "FAIL  ") + label + (("  " + detail) if detail else ""))
pe = list(csv.DictReader(open("docs/week6-data/test/per_event.csv"))); pr = list(csv.DictReader(open("docs/week6-data/test/per_run.csv")))
clips = sorted({r["clip"] for r in pe})
check("11 held-out event clips, each policy replayed 3 times", len(clips) == 11 and all(sum(r["clip"] == c and r["policy"] == p for r in pe) == 3 for c in clips for p in P))
n = {p: sum(r["policy"] == p for r in pe) for p in P}
check("33 event-runs per policy (11 x 3); 99 in total; 144 runs in per_run.csv", all(v == 33 for v in n.values()) and len(pe) == 99 and len(pr) == 144)
on = {p: sum(r["policy"] == p and r["on_time"] == "True" for r in pe) for p in P}
det = {p: sum(r["policy"] == p and r["detected"] == "True" for r in pe) for p in P}
check("detected within 1 s: P0 6/33, P1 1/33, P2 7/33", (on["P0"], on["P1"], on["P2"]) == (6, 1, 7), str(on))
check("detected at any time: 26/33, 26/33, 24/33", (det["P0"], det["P1"], det["P2"]) == (26, 26, 24), str(det))
tmp = os.path.join(tempfile.mkdtemp(), "paired.json")
subprocess.run([sys.executable, "-I", "tools/week7/paired_stats.py", "docs/week6-data/test/per_event.csv", tmp], check=True, stdout=subprocess.DEVNULL)
new = json.load(open(tmp)); old = json.load(open("docs/week7-data/paired_stats_week6.json"))
check("paired statistics re-derived from per_event.csv equal the saved file (bootstrap 20,000, seed 692)", new == old)
pp = old["pairs"]
check("P1 vs P0: -0.15 [-0.30, -0.03], 0 better / 4 worse / 7 tied", (round(pp["P1-P0"]["mean_diff"], 2), round(pp["P1-P0"]["ci95"][0], 2), round(pp["P1-P0"]["ci95"][1], 2), pp["P1-P0"]["events_better"], pp["P1-P0"]["events_worse"], pp["P1-P0"]["events_tied"]) == (-0.15, -0.30, -0.03, 0, 4, 7))
check("P2 vs P0: +0.03 [-0.12, +0.21], 2 better / 2 worse / 7 tied (the study did not establish a difference)", (round(pp["P2-P0"]["mean_diff"], 2), round(pp["P2-P0"]["ci95"][0], 2), round(pp["P2-P0"]["ci95"][1], 2), pp["P2-P0"]["events_better"], pp["P2-P0"]["events_worse"], pp["P2-P0"]["events_tied"]) == (0.03, -0.12, 0.21, 2, 2, 7))
thr = [r["threshold"] for r in pr if r["policy"] == "P2"]; v = json.load(open("docs/week6-data/test/verify_test.json"))
check("P2 threshold 0.003121 in all 48 held-out P2 runs and in the saved verification record", len(thr) == 48 and set(thr) == {"0.003121"} and v["frozen_threshold"] == 0.003121 and v["passed"] is True)
if os.path.exists("report/source/tables_gen.tex"):
    tex = open("report/source/tables_gen.tex").read()
    need = ["P0 keep-latest & 6/33", "P1 FIFO of 3 & 1/33", "P2 change-triggered & 7/33", "26/33", "24/33", "-0.15 [-0.30, -0.03]", "+0.03 [-0.12, +0.21]"]
    check("the printed report table (tables_gen.tex) contains these values", all(s in tex for s in need))
else:
    print("SKIP  report/source/tables_gen.tex is not in this checkout (the report is added in a separate pull request); the other checks are unaffected")
print("\nTable I (reproduced)\nPolicy                 within 1 s   any time   paired diff vs P0 [95% interval]   events better/worse/tied")
print("P0 keep-latest         %2d/33        %2d/33     reference" % (on["P0"], det["P0"]))
for p, k in (("P1", "P1-P0"), ("P2", "P2-P0")):
    q = pp[k]; print("%-22s %2d/33        %2d/33     %+.2f [%+.2f, %+.2f]               %d / %d / %d" % ({"P1": "P1 FIFO of 3", "P2": "P2 change-triggered"}[p], on[p], det[p], q["mean_diff"], q["ci95"][0], q["ci95"][1], q["events_better"], q["events_worse"], q["events_tied"]))
print("\nRESULT:", "REPRODUCED" if ok else "NOT REPRODUCED"); sys.exit(0 if ok else 1)
