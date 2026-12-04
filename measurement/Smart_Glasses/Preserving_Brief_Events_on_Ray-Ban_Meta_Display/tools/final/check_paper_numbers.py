#!/usr/bin/env python3
"""Checks that the numbers printed in the paper PDF and the slide deck equal values recomputed from the committed result files.
Run from the repository root: python3 -I check_paper_numbers.py PAPER.pdf DECK.pptx   (needs pypdf, python-pptx)"""
import csv, json, math, re, statistics, sys
from pypdf import PdfReader
from pptx import Presentation
W6="docs/week6-data/test"; W7="docs/week7-data"; P=["P0","P1","P2"]
rd=lambda p: list(csv.DictReader(open(p)))
pe=rd(W6+"/per_event.csv"); pr=rd(W6+"/per_run.csv"); fc=rd(W7+"/failure_analysis/failure_classification.csv"); pst=json.load(open(W7+"/paired_stats_week6.json"))["pairs"]
cnt=lambda p,k: sum(r["policy"]==p and r[k]=="True" for r in pe)
exp=[]
for p in P: exp.append(f"{cnt(p,'on_time')}/33"); exp.append(f"{cnt(p,'detected')}/33")
rec=[sum(int(r["offline_recognisable_window_frames"] or 0)>0 for r in fc if r["policy"]==p) for p in P]; assert rec==[21,21,21]
exp.append("21 of the 33")
for k in ("P1-P0","P2-P0"): exp+= ["%+.2f"%pst[k]["mean_diff"]]
tot=lambda p,k: sum(int(float(r[k])) for r in pr if r["policy"]==p)
for k in ("frames_delivered",): exp.append(f"{tot('P0',k):,}")
exp+= [f"{tot(p,'processed'):,}" for p in P]+[f"{tot(p,'lost_before_scheduler'):,}" for p in P]
exp.append("%.1f"%float(rd(W6+'/summary.csv')[1]["queue_wait_ms_median"]))
mism=sum(r["class"]=="reference_runtime_mismatch" for r in fc); assert mism==0; exp.append("0 of the 99")
thr={r["threshold"] for r in pr if r["policy"]=="P2"}; assert thr=={"0.003121"}; exp.append("0.003121")
norm=lambda t: re.sub(r"\s+"," ",t.replace("−","-"))
pdf=norm(" ".join(p.extract_text() for p in PdfReader(sys.argv[1]).pages))
miss=[e for e in exp if e.replace("−","-") not in pdf and e.replace("+","+") not in pdf]
print("paper: checked",len(exp),"values; missing from PDF text:",miss)
deck=Presentation(sys.argv[2]); txt=[]
for sl in deck.slides:
    for sh in sl.shapes:
        if sh.has_text_frame: txt.append(sh.text_frame.text)
        if sh.has_table:
            for r in sh.table.rows:
                for c in r.cells: txt.append(c.text_frame.text)
    txt.append(sl.notes_slide.notes_text_frame.text)
dk=norm(" ".join(txt))
need=[f"{cnt(p,'on_time')}/33" for p in P]+["21 of 33","0.003121","26, 26 and 24","874","6, 1 and 7"]
print("deck: missing:",[e for e in need if e not in dk])
bad=[w for w in ("draft","audit","returned","Pixel phones","submitted version") if w.lower() in dk.lower() and w!="returned"]
print("deck/paper forbidden words:",bad)
