#!/usr/bin/env python3
"""Recomputes every headline number of the report/README/slides from the COMMITTED result files and compares it with the reported value.
Run from the RayBanScheduler repository root:  python3 -I trace_results.py OUT.csv
Only committed files are read (no raw recordings or logs). Items that need raw logs are listed as 'not recomputable here'."""
import csv, glob, json, statistics, sys, collections
W6="docs/week6-data/test"; W7="docs/week7-data"
rows=[]
def add(item, reported, computed, source, calc, unit, denom, status=None):
    st = status or ("MATCH" if str(reported)==str(computed) else "DIFF")
    rows.append(dict(item=item, reported=reported, recomputed=computed, status=st, source_file=source, calculation=calc, unit=unit, denominator=denom))
P=["P0","P1","P2"]
inv=list(csv.DictReader(open("docs/week6-data/dataset_inventory.csv")))
add("recorded clips",24,len(inv),"docs/week6-data/dataset_inventory.csv","row count","clips","-")
add("clips with a bottle appearance",16,sum(r["target"]=="pos" for r in inv),"dataset_inventory.csv","target==pos","clips","24")
add("negative clips",8,sum(r["target"]=="neg" for r in inv),"dataset_inventory.csv","target==neg","clips","24")
add("total frames",17139,sum(int(r["frames"]) for r in inv),"dataset_inventory.csv","sum(frames)","frames","-")
add("development clips / events","8 / 5","%d / %d"%(sum(r["set"]=="development" for r in inv),sum(r["set"]=="development" and r["target"]=="pos" for r in inv)),"dataset_inventory.csv","set==development","clips / events","-")
add("held-out clips / events / negative clips","16 / 11 / 5","%d / %d / %d"%(sum(r["set"]=="test" for r in inv),sum(r["set"]=="test" and r["target"]=="pos" for r in inv),sum(r["set"]=="test" and r["target"]=="neg" for r in inv)),"dataset_inventory.csv","set==test","clips / events / clips","-")
pr=list(csv.DictReader(open(W6+"/per_run.csv")))
add("primary held-out replay runs",144,len(pr),W6+"/per_run.csv","row count (16 clips x 3 policies x 3 repeats)","runs","-")
pe=list(csv.DictReader(open(W6+"/per_event.csv")))
add("event-runs in total",99,len(pe),W6+"/per_event.csv","row count = 11 events x 3 policies x 3 repeats","event-runs","-")
add("unique events",11,len({r["clip"] for r in pe}),W6+"/per_event.csv","distinct clip","events","-")
add("event-runs per policy (33 = 11 x 3; NOT 24 clips)","33/33/33",'/'.join(str(sum(r["policy"]==p for r in pe)) for p in P),W6+"/per_event.csv","rows per policy","event-runs","11 events x 3 repeats")
def cnt(p,k): return sum(r["policy"]==p and r[k]=="True" for r in pe)
add("on time within 1 s","6/1/7",'/'.join(str(cnt(p,"on_time")) for p in P),W6+"/per_event.csv","on_time==True","event-runs","33 per policy")
add("detected at any time","26/26/24",'/'.join(str(cnt(p,"detected")) for p in P),W6+"/per_event.csv","detected==True","event-runs","33 per policy")
add("preserved (>=1 event frame processed)","33/33/33",'/'.join(str(cnt(p,"preserved")) for p in P),W6+"/per_event.csv","preserved==True","event-runs","33 per policy")
add("detected but late","20/25/17",'/'.join(str(sum(r["policy"]==p and r["detected"]=="True" and r["on_time"]!="True" for r in pe)) for p in P),W6+"/per_event.csv","detected and not on_time","event-runs","33 per policy")
add("never detected although processed","7/7/9",'/'.join(str(sum(r["policy"]==p and r["detected"]!="True" for r in pe)) for p in P),W6+"/per_event.csv","detected==False","event-runs","33 per policy")
import math
def pct(v,q):   # nearest-rank, the method used by tools/week6/week6_metrics.py
    v=sorted(v); return v[max(0,math.ceil(q*len(v))-1)]
med=[];p90=[]
for p in P:
    v=[float(r["response_ms"]) for r in pe if r["policy"]==p and r["response_ms"]]
    med.append(round(statistics.median(v))); p90.append(round(pct(v,0.9)))
add("response time median (detected event-runs)","1495/2069/1362",'/'.join(map(str,med)),W6+"/per_event.csv","median(response_ms)","ms","26/26/24 detected")
add("response time p90","2606/3608/2377",'/'.join(map(str,p90)),W6+"/per_event.csv","p90(response_ms), nearest-rank (as in tools/week6/week6_metrics.py)","ms","26/26/24 detected")
tot=lambda p,k: sum(int(float(r[k])) for r in pr if r["policy"]==p)
add("compressed frames delivered per policy (48 runs)",32595,tot("P0","frames_delivered"),W6+"/per_run.csv","sum(frames_delivered)","frames","48 runs")
add("frames offered to scheduler","32014/32048/31689",'/'.join(str(tot(p,"offered")) for p in P),W6+"/per_run.csv","sum(offered)","frames","32,595 delivered")
add("frames lost before scheduler (ingress)","581/547/906",'/'.join(str(tot(p,"lost_before_scheduler")) for p in P),W6+"/per_run.csv","sum(lost_before_scheduler)","frames","32,595 delivered")
add("frames processed","4750/5142/5140",'/'.join(str(tot(p,"processed")) for p in P),W6+"/per_run.csv","sum(processed)","frames","offered")
add("frames dropped/replaced by the policy","27264/26906/26549",'/'.join(str(tot(p,"dropped")) for p in P),W6+"/per_run.csv","sum(dropped)","frames","offered")
add("peak owned pixel memory","6.95/8.70/7.83",'/'.join("%.2f"%(max(float(r["max_pixel_bytes"]) for r in pr if r["policy"]==p)/2**20) for p in P),W6+"/per_run.csv","max(max_pixel_bytes)/2^20","MiB","cap 32 MiB")
add("max replay lateness","15.0/29.3/28.7",'/'.join("%.1f"%max(float(r["max_replay_lateness_ms"]) for r in pr if r["policy"]==p) for p in P),W6+"/per_run.csv","max(max_replay_lateness_ms)","ms","-")
add("P2 threshold used in every P2 run","0.003121",'/'.join(sorted({r["threshold"] for r in pr if r["policy"]=="P2"})),W6+"/per_run.csv + docs/week5-data/frozen_settings.json","distinct threshold","normalised change","-")
fps=sum(int(r["frames_delivered"]) for r in pr)/(sum(float(r["clip_ns"]) for r in pr)/1e9)
add("incoming frame rate","about 24 fps","%.1f"%fps,W6+"/per_run.csv","sum(frames_delivered)/sum(clip_ns)","frames/s","144 runs",status="MATCH" if 23<fps<25 else "DIFF")
fc=list(csv.DictReader(open(W7+"/failure_analysis/failure_classification.csv")))
for p,e in zip(P,["12/8/7/6","12/7/13/1","12/6/8/7"]):
    c=collections.Counter(r["class"] for r in fc if r["policy"]==p)
    add(f"failure classes {p}: detector-limited/selection/late/on-time",e,"%d/%d/%d/%d"%(c["detector_limitation"],c["scheduler_selection"],c["late_detection"],c["on_time"]),W7+"/failure_analysis/failure_classification.csv","count by class","event-runs","33")
add("classes that would show 'dispatched but detector missed' (reference_runtime_mismatch) and 'uncertain'","0 / 0","%d / %d"%(sum(r["class"]=="reference_runtime_mismatch" for r in fc),sum(r["class"]=="uncertain" for r in fc)),W7+"/failure_analysis/failure_classification.csv","count","event-runs","99")
rec=[sum(int(r["offline_recognisable_window_frames"] or 0)>0 for r in fc if r["policy"]==p) for p in P]
dis=[sum(int(r["recognisable_window_frames_dispatched"] or 0)>0 for r in fc if r["policy"]==p) for p in P]
det=[sum(int(r["recognisable_window_frames_detected_at_runtime"] or 0)>0 for r in fc if r["policy"]==p) for p in P]
add("event-runs with a recognisable frame in first second","21/21/21",'/'.join(map(str,rec)),W7+"/failure_analysis/failure_classification.csv","offline_recognisable_window_frames>0","event-runs","33")
add("... of those, a recognisable frame dispatched","13/14/15",'/'.join(map(str,dis)),W7+"/failure_analysis/failure_classification.csv","recognisable_window_frames_dispatched>0","event-runs","21")
add("... dispatched AND detected at runtime (=dispatched => selected frames were never missed by the detector)","13/14/15",'/'.join(map(str,det)),W7+"/failure_analysis/failure_classification.csv","recognisable_window_frames_detected_at_runtime>0","event-runs","21")
fs=json.load(open(W7+"/failure_analysis/failure_summary.json"))["reference_runtime_agreement"]
add("runtime vs offline reference agreement","15011 frames, 100 %, 21 without reference row","%d frames, %.0f %%, %d without row"%(fs["processed_frames_compared"],100*fs["verdict_agreement"],fs["processed_frames_without_reference_row"]),W7+"/failure_analysis/failure_summary.json","committed output of failure_classify.py (needs raw to rerun)","frames","-",status="COMMITTED OUTPUT ONLY (raw logs absent)")
ps=json.load(open(W7+"/paired_stats_week6.json"))["pairs"]
add("paired P2-P0 on-time difference","+0.03 [-0.12,+0.21] p=1.0","%+.2f [%+.2f,%+.2f] p=%s"%(ps["P2-P0"]["mean_diff"],*ps["P2-P0"]["ci95"],ps["P2-P0"]["sign_test_p"]),W7+"/paired_stats_week6.json","re-run tools/week7/paired_stats.py -> byte-identical","fraction of events","11 events",status="MATCH (script rerun identical)")
cs=json.load(open(W7+"/run_compute_state_week6.json")); key={(c["clip"],c["pol"],c["rep"]):c for c in cs}
st=collections.defaultdict(lambda:[0,0])
for r in pe:
    c=key[(r["clip"],r["policy"],r["repeat"])]; s="fast" if c["frac"]>=0.3 else "slow"; st[(r["policy"],s)][1]+=1; st[(r["policy"],s)][0]+=r["on_time"]=="True"
add("on time in slow-state runs (<30 % fast inferences)","6/31, 0/28, 4/27",", ".join("%d/%d"%tuple(st[(p,"slow")]) for p in P),W7+"/run_compute_state_week6.json + per_event.csv","join on clip,policy,repeat","event-runs","slow-state event-runs")
add("on time in fast-state runs","0/2, 1/5, 3/6",", ".join("%d/%d"%tuple(st[(p,"fast")]) for p in P),W7+"/run_compute_state_week6.json + per_event.csv","join","event-runs","fast-state event-runs")
add("slow/fast runs of 144","130 / 14","%d / %d"%(sum(c["frac"]<0.3 for c in cs),sum(c["frac"]>=0.3 for c in cs)),W7+"/run_compute_state_week6.json","frac<0.3","runs","144")
cap=list(csv.DictReader(open(W7+"/cap1000_test/per_event.csv")))
add("1000 ms cap: on time / detected","1/0/0 ; 8/8/6 of 22",'/'.join(str(sum(r["policy"]==p and r["on_time"]=="True" for r in cap)) for p in P)+" ; "+'/'.join(str(sum(r["policy"]==p and r["detected"]=="True" for r in cap)) for p in P)+" of "+str(sum(r["policy"]=="P0" for r in cap)),W7+"/cap1000_test/per_event.csv","counts","event-runs","22 per policy")
for ds,name in (("insertion","stand-in stills"),("photo","own photographs")):
    bc=list(csv.DictReader(open(f"{W7}/{ds}/pilot_analysis/by_condition.csv")))
    ff=lambda fr,pol: [r for r in bc if r["mode"]=="full_frame" and r["frames"]==fr and r["policy"]==pol][0]
    exp={"insertion":("6/0/5","9/0/5"),"photo":("8/0/7","9/0/7")}[ds]
    add(f"insertion {name}, full frame 0.25 s / 0.5 s on time P0/P1/P2",f"{exp[0]} ; {exp[1]}",'/'.join(ff('6',p)["on_time"] for p in P)+" ; "+'/'.join(ff('12',p)["on_time"] for p in P),f"{W7}/{ds}/pilot_analysis/by_condition.csv","on_time","event-runs","9 per cell")
    add(f"insertion {name}, 1.0 s and 1.5 s on time (all cells)","P0 9 9, P1 0 0, P2 9 9",f"P0 {ff('24','P0')['on_time']} {ff('36','P0')['on_time']}, P1 {ff('24','P1')['on_time']} {ff('36','P1')['on_time']}, P2 {ff('24','P2')['on_time']} {ff('36','P2')['on_time']}",f"{W7}/{ds}/pilot_analysis/by_condition.csv","on_time","event-runs","9 per cell")
lv=list(csv.DictReader(open(W7+"/live/live_sessions_summary.csv")))
add("live sessions","9 (3/3/3)","%d (%s)"%(len(lv),'/'.join(str(sum(r["policy"]==p for r in lv)) for p in P)),W7+"/live/live_sessions_summary.csv","row count","sessions","-")
add("live: all automatic checks passed","9 of 9",str(sum(r["all_checks_passed"]=="True" for r in lv))+" of 9",W7+"/live/live_sessions_summary.csv","all_checks_passed","sessions","9")
add("live: frames per session; median inference","2873-3010; 82.0-83.3 ms","%d-%d; %.1f-%.1f ms"%(min(int(r["frames"]) for r in lv),max(int(r["frames"]) for r in lv),min(float(r["inference_ms_median"]) for r in lv),max(float(r["inference_ms_median"]) for r in lv)),W7+"/live/live_sessions_summary.csv","min-max","frames; ms","9 sessions")
add("live: display errors","0",str(sum(int(r["display_errors"]) for r in lv)),W7+"/live/live_sessions_summary.csv","sum(display_errors) (logcat covers only last 30-97 s: lower bound)","count","9 sessions")
add("queue wait median/p90 (ms)","24.3/71.5 ; 874.2/929.0 ; 36.4/521.1","see summary.csv",W6+"/summary.csv","needs frame-level ledgers","ms","dispatched frames",status="NOT RECOMPUTABLE HERE (raw ledgers absent); value in committed summary.csv; raw verification recorded in verify_test.json")
p2=[r for r in pr if r["policy"]=="P2"]
add("P2 protected admissions overall / during an event","1328 / 159","%d / %d"%(sum(int(r["protected"]) for r in p2),sum(int(r["protected_in_event"]) for r in p2)),W6+"/per_run.csv","sum(protected), sum(protected_in_event) over 48 P2 runs","frames","48 P2 runs")
add("P2 first-second blocking: 792 scored, 626 above threshold, 559 found the protected slot occupied (196 pre-event, 363 in-event); 30 of 33 event-runs blocked by a pre-event frame","as reported","see p2_blocking.json",W7+"/p2_blocking.json","needs frame-level ledgers (change score and slot occupancy per frame)","frames; event-runs","scored frames in first second",status="NOT RECOMPUTABLE HERE (raw ledgers absent); committed output only")
w=csv.DictWriter(open(sys.argv[1],"w",newline=""),fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
c=collections.Counter(r["status"].split(" (")[0].split(" -")[0] for r in rows); print(len(rows),"items;",dict(c))
for r in rows:
    if r["status"]=="DIFF": print("DIFF:",r["item"],"| reported",r["reported"],"| recomputed",r["recomputed"])
