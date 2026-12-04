#!/usr/bin/env python3
"""Builds the figures and table macros of the paper from the COMMITTED result files only.
Usage (repository root):  python3 -I build_assets.py PAPER_DIR"""
import csv, collections, json, math, os, statistics, sys
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
D=sys.argv[1]; W6="docs/week6-data/test"; W7="docs/week7-data"; P=["P0","P1","P2"]
rd=lambda p: list(csv.DictReader(open(p)))
pe=rd(W6+"/per_event.csv"); pr=rd(W6+"/per_run.csv"); sm={r["policy"]:r for r in rd(W6+"/summary.csv")}
fc=rd(W7+"/failure_analysis/failure_classification.csv"); st=json.load(open(W7+"/stale_at_onset.json"))["week6_test"]
pst=json.load(open(W7+"/paired_stats_week6.json")); paired=rd(W7+"/paired_clip/per_event_paired.csv"); inv={r["clip_id"]:r for r in rd("docs/week6-data/dataset_inventory.csv")}
cnt=lambda p,k: sum(r["policy"]==p and r[k]=="True" for r in pe)
ON=[cnt(p,"on_time") for p in P]; DET=[cnt(p,"detected") for p in P]
assert ON==[6,1,7] and DET==[26,26,24] and all(sum(r["policy"]==p for r in pe)==33 for p in P)
cls={p:collections.Counter(r["class"] for r in fc if r["policy"]==p) for p in P}
REC=[sum(int(r["offline_recognisable_window_frames"] or 0)>0 for r in fc if r["policy"]==p) for p in P]
DIS=[sum(int(r["recognisable_window_frames_dispatched"] or 0)>0 for r in fc if r["policy"]==p) for p in P]
assert REC==[21,21,21] and DIS==[13,14,15] and sum(r["class"]=="reference_runtime_mismatch" for r in fc)==0
# ---------------- figure: stages
plt.rcParams.update({"font.family":"serif","font.serif":["STIXGeneral"],"mathtext.fontset":"stix","font.size":8,"axes.linewidth":0.6,"pdf.fonttype":42,"axes.spines.top":False,"axes.spines.right":False})
order=[("detector_limitation","no recognisable frame in the first second","#b8c4d0",""),("scheduler_selection","recognisable frame never dispatched","#E69F00","//"),("late_detection","dispatched, correct result after 1 s","#D55E00",""),("on_time","correct detection within 1 s","#009E73","xx")]
fig,(a,b)=plt.subplots(1,2,figsize=(7.1,2.25),gridspec_kw={"width_ratios":[1.9,1]})
for i,p in enumerate(P):
    left=0
    for key,lab,col,h in order:
        n=cls[p][key]
        a.barh(i,n,left=left,color=col,edgecolor="black",linewidth=0.6,hatch=h,label=lab if i==0 else None,height=0.62)
        if n>=2: a.text(left+n/2,i,str(n),ha="center",va="center",fontsize=8,color="white" if col=="#D55E00" else "black",bbox=dict(boxstyle="round,pad=0.1",fc="white",ec="none",alpha=0.9) if h else None)
        elif n==1: a.text(left+1.25,i,"1",ha="left",va="center",fontsize=8)
        left+=n
a.set_yticks(range(3)); a.set_yticklabels(["P0 keep-latest","P1 FIFO of 3","P2 change-triggered"]); a.invert_yaxis(); a.set_xlim(0,34.5)
a.set_xlabel("event-runs (33 per policy: 11 events x 3 repeats)",labelpad=2)
a.legend(loc="upper center",bbox_to_anchor=(0.5,1.42),ncol=2,frameon=False,fontsize=7,handlelength=1.4,columnspacing=1.0)
fig.text(0.34,0.085,"(a) Last stage reached by each event-run",ha="center",fontsize=8)
pre=[st[p]["pre_event"] for p in P]; age=[st[p]["age_ms_median"] for p in P]
b.bar(range(3),pre,color="#0072B2",edgecolor="black",linewidth=0.6,width=0.55)
for i,(n,g) in enumerate(zip(pre,age)): b.text(i,n+0.8,f"{n}/33",ha="center",fontsize=7.5); b.text(i,1.2,f"{g:.0f} ms",ha="center",fontsize=7,color="white")
b.set_xticks(range(3)); b.set_xticklabels(P); b.set_ylim(0,39); b.set_ylabel("event-runs")
fig.text(0.80,0.05,"(b) Event-runs whose first inference after onset used\na pre-event frame (median frame age shown in bar)",ha="center",fontsize=7)
fig.subplots_adjust(left=0.15,right=0.99,top=0.70,bottom=0.34,wspace=0.30)
fig.savefig(os.path.join(D,"figures","fig_stages.pdf")); plt.close(fig)
# ---------------- tables
f=lambda x,d=1: f"{float(x):,.{d}f}"; i_=lambda x: f"{int(float(x)):,}"
L=[]
pp=pst["pairs"]
def pairrow(name,key):
    q=pp[key]; return f"{q['mean_diff']:+.2f} [{q['ci95'][0]:+.2f}, {q['ci95'][1]:+.2f}] & {q['events_better']} / {q['events_worse']} / {q['events_tied']} & {q['sign_test_p']}"
L.append(r"\newcommand{\tablemain}{%")
L.append(r"\begin{tabular}{@{}lcccccc@{}}\toprule")
L.append(r"Policy & \multicolumn{2}{c}{\begin{tabular}{@{}c@{}}Detected within 1 s\\(event-runs)\end{tabular}} & \begin{tabular}{@{}c@{}}Detected at\\any time\end{tabular} & \begin{tabular}{@{}c@{}}Paired difference vs P0\\[-1pt] (95\% interval)\end{tabular} & \begin{tabular}{@{}c@{}}Events better /\\worse / tied\end{tabular} & \begin{tabular}{@{}c@{}}Sign-test\\$p$\end{tabular} \\ \midrule")
L.append(f"P0 keep-latest & {ON[0]}/33 & {100*ON[0]/33:.0f}\\% & {DET[0]}/33 & reference & -- & -- \\\\")
L.append(f"P1 FIFO of 3 & {ON[1]}/33 & {100*ON[1]/33:.0f}\\% & {DET[1]}/33 & {pairrow('P1','P1-P0')} \\\\")
L.append(f"P2 change-triggered & {ON[2]}/33 & {100*ON[2]/33:.0f}\\% & {DET[2]}/33 & {pairrow('P2','P2-P0')} \\\\")
L.append(r"\bottomrule\end{tabular}}")
# stage table
L.append(r"\newcommand{\tablestages}{%")
L.append(r"\begin{tabular}{@{}lccc@{}}\toprule")
L.append(r"Stage (event-runs) & P0 & P1 & P2 \\ \midrule")
L.append("Event-runs (11 events $\\times$ 3 repeats) & 33 & 33 & 33 \\\\")
L.append("Recognisable frame available in the first second & "+" & ".join(f"{r}/33" for r in REC)+" \\\\")
L.append("Recognisable frame dispatched to the detector & "+" & ".join(f"{d}/{r}" for d,r in zip(DIS,REC))+" \\\\")
L.append("Correct result within 1 s & "+" & ".join(f"{o}/{d}" for o,d in zip(ON,DIS))+" \\\\")
L.append(r"\bottomrule\end{tabular}}")
# frame accounting
tot=lambda p,k: sum(int(float(r[k])) for r in pr if r["policy"]==p)
L.append(r"\newcommand{\tableframes}{%")
L.append(r"\begin{tabular}{@{}lccc@{}}\toprule")
L.append(r"Measure (48 held-out runs per policy) & P0 & P1 & P2 \\ \midrule")
L.append("Compressed frames delivered & "+" & ".join(i_(tot(p,'frames_delivered')) for p in P)+" \\\\")
L.append("Frames offered to the scheduler & "+" & ".join(i_(tot(p,'offered')) for p in P)+" \\\\")
L.append("Lost before the scheduler & "+" & ".join(i_(tot(p,'lost_before_scheduler')) for p in P)+" \\\\")
L.append("Replaced or dropped by the policy & "+" & ".join(i_(tot(p,'dropped')) for p in P)+" \\\\")
L.append("Processed by the detector & "+" & ".join(i_(tot(p,'processed')) for p in P)+" \\\\")
L.append("Processing rate, median (frames/s) & "+" & ".join(f(sm[p]['processing_rate_fps_median'],2) for p in P)+" \\\\")
L.append("Queue wait, median (ms)$^\\dagger$ & "+" & ".join(f(sm[p]['queue_wait_ms_median'],1) for p in P)+" \\\\")
L.append("Peak app-owned pixels (MiB) & "+" & ".join(f(max(float(r['max_pixel_bytes']) for r in pr if r['policy']==p)/2**20,2) for p in P)+" \\\\")
L.append(r"\bottomrule\end{tabular}}")
# paired per-event
vis={r["clip"]:float(r["visible_ms"]) for r in pe}
L.append(r"\newcommand{\tablepaired}{%")
L.append(r"\begin{tabular}{@{}llrrrrrrrrrr@{}}\toprule")
L.append(r" & & & & \multicolumn{3}{c}{within 1 s (of 3)} & \multicolumn{3}{c}{any time (of 3)} & ref.\ frames \\")
L.append(r"\cmidrule(lr){5-7}\cmidrule(lr){8-10}")
L.append(r"Event & View & Cue (s) & Visible (s) & P0 & P1 & P2 & P0 & P1 & P2 & in 1 s \\ \midrule")
T=collections.Counter()
for n,r in enumerate(paired,1):
    for k in ("P0_on_time","P1_on_time","P2_on_time","P0_detected","P1_detected","P2_detected"): T[k]+=int(r[k])
    L.append(f"{n} & {r['view'].replace('_',' ')} & {r['duration_class']} & {vis[r['clip']]/1000:.2f} & {r['P0_on_time']} & {r['P1_on_time']} & {r['P2_on_time']} & {r['P0_detected']} & {r['P1_detected']} & {r['P2_detected']} & {r['offline_first_1s_detected']} \\\\")
L.append(r"\midrule Sum & & & & "+" & ".join(str(T[k]) for k in ("P0_on_time","P1_on_time","P2_on_time","P0_detected","P1_detected","P2_detected"))+r" & \\")
L.append(r"\bottomrule\end{tabular}}")
assert [T["P0_on_time"],T["P1_on_time"],T["P2_on_time"]]==ON
# insertion
L.append(r"\newcommand{\tableinsert}{%")
L.append(r"\begin{tabular}{@{}llrccc@{}}\toprule")
L.append(r"Pictures & Mode & Dur.\ (s) & P0 & P1 & P2 \\ \midrule")
for ds,name in (("insertion","Stand-in stills"),("photo","Own photographs")):
    rows=rd(f"{W7}/{ds}/pilot_analysis/by_condition.csv")
    for mode,mn in (("full_frame","full frame"),("composite_box","composite")):
        for fr in ("6","12","24","36"):
            c={r["policy"]:r for r in rows if r["mode"]==mode and r["frames"]==fr}
            L.append(f"{name if (mode=='full_frame' and fr=='6') else ''} & {mn if fr=='6' else ''} & {int(fr)/24:.2f} & "+" & ".join(f"{c[p]['on_time']}/{c[p]['detected']}" for p in P)+r" \\")
        L.append(r"\addlinespace[1pt]")
    if ds=="insertion": L.append(r"\midrule")
L.append(r"\bottomrule\end{tabular}}")
open(os.path.join(D,"tables_gen.tex"),"w").write("\n".join(L)+"\n")
print("assets built; main table",ON,DET)
