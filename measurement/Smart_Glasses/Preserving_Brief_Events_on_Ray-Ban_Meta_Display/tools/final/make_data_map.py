#!/usr/bin/env python3
"""Maps every main table/figure to the data files needed to reproduce it, and checks which of them are in the repository copy and in the
public dataset package. Run from the repository root: python3 -I make_data_map.py PACKAGE_DIR OUT.csv"""
import csv, os, sys
PKG=sys.argv[1]
R="repo"; PK="pkg"
def pkg(name): return {"summary.csv":"results/summary.csv","per_run.csv":"results/per_run.csv","per_event.csv":"results/week6_heldout_per_event.csv","per_event_paired.csv":"results/per_event_paired.csv","failure_classification.csv":"results/failure_classification.csv","live_sessions_summary.csv":"results/live_sessions_summary.csv","comparison_table.csv":"results/comparison_table.csv","dataset_inventory.csv":"recordings/dataset_inventory.csv","annotations_frame_exact.csv":"recordings/annotations_frame_exact.csv","split.json":"recordings/split.json","figure1_recognition.png":"figures/figure1_recognition.png","figure2_response_misses.png":"figures/figure2_response_misses.png","annotations_insertion.csv":"insertion/stand_in/annotations_insertion.csv"}.get(os.path.basename(name))
W6="docs/week6-data/test/"; W7="docs/week7-data/"
RAW=[("clip recordings frames.rbf (24 clips)","~/Downloads/week5_work/clips/<clip>/frames.rbf"),("per-frame ledgers frame_events/*.jsonl (144 runs)","~/Downloads/week6_work/phone/week6_test/<clip>/<run>/frame_events/"),("offline reference reference.jsonl (24 clips)","~/Downloads/week5_work/phone/reference_all/<clip>/reference.jsonl")]
items=[
("Table: primary held-out outcomes (team report Table I; README table)","report Sec. VII-B; README Results",[
 (W6+"summary.csv","result table"),(W6+"per_event.csv","result table"),(W6+"per_run.csv","result table"),(W6+"per_clip.csv","result table"),("docs/final/comparison_table.csv","result table"),
 ("docs/week6-data/dataset_inventory.csv","metadata inventory"),("docs/week6-data/annotations_frame_exact.csv","metadata inventory"),("docs/week5-data/split.json","metadata inventory"),("docs/week5-data/frozen_settings.json","configuration")],True),
("Figure: held-out outcomes (team report Fig. 4; repo docs/final/figures)","report Sec. VII-B",[
 ("docs/final/figures/figure1_source.csv","figure source data"),("docs/final/figures/figure2_source.csv","figure source data"),("docs/final/figures/figure1_recognition.png","figure"),("docs/final/figures/figure2_response_misses.png","figure")],True),
("Table: paired per-event on-time repeats (Appendix A)","report Appendix A",[(W7+"paired_clip/per_event_paired.csv","result table"),(W7+"paired_stats_week6.json","result table")],True),
("Failure classes and first-second funnel; zero mismatches","report Sec. VII-C",[(W7+"failure_analysis/failure_classification.csv","result table"),(W7+"failure_analysis/failure_summary.json","result table (committed output of raw analysis)"),(W7+"stale_at_onset.json","result table (committed output of raw analysis)")],True),
("Representative trace (team report Fig. 5)","report Sec. VII-C",[(W7+"failure_analysis/representative_cases.md","result table (committed output of raw analysis)"),(W7+"failure_analysis/figures/timelines_representative.png","figure")],True),
("Queue wait, P2 slot blocking, compute-state strata","report Sec. VII-A, VII-C, VII-E",[(W7+"p2_blocking.json","result table (committed output of raw analysis)"),(W7+"run_compute_state_week6.json","result table"),(W7+"cap1000_test/per_event.csv","result table")],True),
("Table: inserted pictures (team report Table III, Appendix B)","report Sec. VII-D, Appendix B",[(W7+"insertion/pilot_analysis/by_condition.csv","result table"),(W7+"photo/pilot_analysis/by_condition.csv","result table"),(W7+"insertion/annotations_insertion.csv","metadata inventory"),(W7+"insertion/insertion_manifest.csv","metadata inventory"),(W7+"insertion/plan.json","metadata inventory")],False),
("Live sessions (nine checks)","report Sec. VII-E",[(W7+"live/live_sessions_summary.csv","result table"),(W7+"live/s01-P2/check.json","result table (per session, 9 sessions)"),(W7+"live/s01-P2/analyze.txt","result table (per session)")],False),
]
rows=[]
for out,loc,files,uses_raw in items:
    for f,role in files:
        rows.append(dict(output=out,claim_location=loc,file=f,role=role,in_repository_copy="yes" if os.path.exists(f) else "NO",in_public_dataset_package=("yes" if pkg(f) and os.path.exists(os.path.join(PKG,pkg(f))) else "no"),private_or_credentials="no"))
    for f,role in RAW:
        if uses_raw: rows.append(dict(output=out,claim_location=loc,file=role,role="raw input (recordings/ledgers)",in_repository_copy="no (private, never versioned)",in_public_dataset_package="no (private)",private_or_credentials="yes: shows the wearer's surroundings; MISSING from this Mac on 3 Dec 2026"))
    if not uses_raw:
        rows.append(dict(output=out,claim_location=loc,file="raw replay logs / generated clips / photographs of this experiment (private)",role="raw input",in_repository_copy="no (private)",in_public_dataset_package="no (private)",private_or_credentials="yes; MISSING from this Mac on 3 Dec 2026"))
w=csv.DictWriter(open(sys.argv[2],"w",newline=""),fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
miss=[r for r in rows if r["in_repository_copy"]=="NO"]
print(len(rows),"rows; result/metadata files missing from the repository copy:",len(miss)); [print("  MISSING",r["file"]) for r in miss]
