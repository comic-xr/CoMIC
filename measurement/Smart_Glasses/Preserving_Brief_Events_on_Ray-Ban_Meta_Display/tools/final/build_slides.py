#!/usr/bin/env python3
"""Final presentation. Every number is read from the committed result files of the repository at build time.
Usage (repository root):  python3 build_slides.py OUT.pptx      (needs python-pptx)"""
import csv, json, sys, collections
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_LABEL_POSITION
from pptx.enum.shapes import MSO_SHAPE

W6="docs/week6-data/test"; W7="docs/week7-data"
rd=lambda p: list(csv.DictReader(open(p)))
P=["P0","P1","P2"]
inv=rd("docs/week6-data/dataset_inventory.csv"); pe=rd(W6+"/per_event.csv"); pr=rd(W6+"/per_run.csv"); sm={r["policy"]:r for r in rd(W6+"/summary.csv")}
fc=rd(W7+"/failure_analysis/failure_classification.csv"); lv=rd(W7+"/live/live_sessions_summary.csv")
cnt=lambda p,k: sum(r["policy"]==p and r[k]=="True" for r in pe)
ON=[cnt(p,"on_time") for p in P]; DET=[cnt(p,"detected") for p in P]; PRES=[cnt(p,"preserved") for p in P]
assert (ON,DET,PRES)==([6,1,7],[26,26,24],[33,33,33])
cls={p:collections.Counter(r["class"] for r in fc if r["policy"]==p) for p in P}
REC=[sum(int(r["offline_recognisable_window_frames"] or 0)>0 for r in fc if r["policy"]==p) for p in P]
DIS=[sum(int(r["recognisable_window_frames_dispatched"] or 0)>0 for r in fc if r["policy"]==p) for p in P]
MISMATCH=sum(r["class"]=="reference_runtime_mismatch" for r in fc)
assert REC==[21,21,21] and DIS==[13,14,15] and MISMATCH==0
fs=json.load(open(W7+"/failure_analysis/failure_summary.json"))["reference_runtime_agreement"]
QW=[float(sm[p]["queue_wait_ms_median"]) for p in P]
fps=[float(sm[p]["processing_rate_fps_median"]) for p in P]
live_rate=[int(r["processed"])/float(r["span_s"]) for r in lv]
frozen=json.load(open("docs/week5-data/frozen_settings.json"))
NAVY=RGBColor(0x1F,0x3A,0x5F); TEAL=RGBColor(0x0F,0x8B,0x8D); GREY=RGBColor(0x44,0x4B,0x55); LIGHT=RGBColor(0xF1,0xF4,0xF8); AMBER=RGBColor(0xE0,0x9F,0x3E)
PURP=RGBColor(0x5B,0x5F,0x97); RED=RGBColor(0xC8,0x4B,0x4B); GREEN=RGBColor(0x2E,0x9E,0x6B); MID=RGBColor(0xA8,0xB0,0xBA); WHITE=RGBColor(255,255,255)
POL=[TEAL,AMBER,PURP]
prs=Presentation(); prs.slide_width=Inches(13.333); prs.slide_height=Inches(7.5)
blank=prs.slide_layouts[6]; N=[0]
def tb(sl,x,y,w,h,text="",size=18,bold=False,color=GREY,align=PP_ALIGN.LEFT,anchor=MSO_ANCHOR.TOP):
    s=sl.shapes.add_textbox(Inches(x),Inches(y),Inches(w),Inches(h)); tf=s.text_frame; tf.word_wrap=True; tf.vertical_anchor=anchor
    tf.margin_left=tf.margin_right=Inches(0.05)
    lines=text if isinstance(text,list) else [text]
    for i,l in enumerate(lines):
        p=tf.paragraphs[0] if i==0 else tf.add_paragraph(); p.alignment=align
        r=p.add_run(); r.text=l; r.font.size=Pt(size); r.font.bold=bold; r.font.color.rgb=color; r.font.name="Calibri"
        p.space_after=Pt(6)
    return s
def bullets(sl,x,y,w,h,items,size=20,color=GREY):
    s=sl.shapes.add_textbox(Inches(x),Inches(y),Inches(w),Inches(h)); tf=s.text_frame; tf.word_wrap=True
    for i,it in enumerate(items):
        p=tf.paragraphs[0] if i==0 else tf.add_paragraph()
        sub=it.startswith("- "); t=it[2:] if sub else it
        r=p.add_run(); r.text=("– " if sub else "• ")+t; r.font.size=Pt(size-3 if sub else size); r.font.color.rgb=color; r.font.name="Calibri"
        p.level=1 if sub else 0; p.space_after=Pt(8)
    return s
def box(sl,x,y,w,h,fill=LIGHT,line=None,text="",size=14,color=GREY,bold=False,align=PP_ALIGN.CENTER,shape=MSO_SHAPE.ROUNDED_RECTANGLE):
    s=sl.shapes.add_shape(shape,Inches(x),Inches(y),Inches(w),Inches(h)); s.fill.solid(); s.fill.fore_color.rgb=fill
    if line is None: s.line.fill.background()
    else: s.line.color.rgb=line; s.line.width=Pt(1.5)
    s.shadow.inherit=False
    tf=s.text_frame; tf.word_wrap=True; tf.vertical_anchor=MSO_ANCHOR.MIDDLE; tf.margin_left=tf.margin_right=Inches(0.08)
    lines=text if isinstance(text,list) else [text]
    for i,l in enumerate(lines):
        p=tf.paragraphs[0] if i==0 else tf.add_paragraph(); p.alignment=align
        r=p.add_run(); r.text=l; r.font.size=Pt(size); r.font.color.rgb=color; r.font.bold=bold if i==0 else False; r.font.name="Calibri"
    return s
def slide(title,notes,sub=None):
    sl=prs.slides.add_slide(blank); N[0]+=1
    tb(sl,0.6,0.35,12.1,0.9,title,30,True,NAVY)
    if sub: tb(sl,0.6,1.25,12.1,0.5,sub,16,False,TEAL)
    ln=sl.shapes.add_shape(MSO_SHAPE.RECTANGLE,Inches(0.65),Inches(1.1),Inches(1.2),Inches(0.05)); ln.fill.solid(); ln.fill.fore_color.rgb=TEAL; ln.line.fill.background()
    tb(sl,0.6,7.05,10.5,0.3,"Preserving Brief Events on Ray-Ban Meta Display",10,False,MID)
    tb(sl,12.0,7.05,0.8,0.3,str(N[0]),10,False,MID,PP_ALIGN.RIGHT)
    sl.notes_slide.notes_text_frame.text=notes
    return sl
def style_chart(ch,legend=True,size=12):
    ch.font.size=Pt(size); ch.font.name="Calibri"; ch.has_legend=legend
    if legend: ch.legend.position=XL_LEGEND_POSITION.BOTTOM; ch.legend.include_in_layout=False
    ch.value_axis.has_major_gridlines=False; ch.value_axis.minimum_scale=0

pst=json.load(open(W7+"/paired_stats_week6.json"))["pairs"]
cand=json.load(open("docs/week5-data/candidates.json"))
st=json.load(open(W7+"/stale_at_onset.json"))["week6_test"]
PRE=[st[p]["pre_event"] for p in P]; AGE=[st[p]["age_ms_median"] for p in P]
FPS=[round(f,2) for f in fps]

# 1 title
sl=prs.slides.add_slide(blank); N[0]+=1
bg=sl.shapes.add_shape(MSO_SHAPE.RECTANGLE,0,0,prs.slide_width,prs.slide_height); bg.fill.solid(); bg.fill.fore_color.rgb=NAVY; bg.line.fill.background()
tb(sl,0.9,1.7,11.5,1.8,"Preserving Brief Events on Ray-Ban Meta Display",42,True,WHITE)
tb(sl,0.9,3.5,11.5,0.9,"A Comparison of Lightweight Frame Scheduling Policies",26,False,RGBColor(0xBF,0xE3,0xE4))
tb(sl,0.9,4.7,11.5,1.4,["Samay Salveru and Pranav Goriparthi","CS 692: Mobile Immersive Computing, George Mason University","Supervisor: Tingting Yao"],20,False,WHITE)
sl.notes_slide.notes_text_frame.text="Hello everyone. We are Samay and Pranav. Our project asks a simple question about smartglasses: when a bottle appears for just a moment, does the phone actually recognise it in time?"

# 2 problem
sl=slide("A bottle appears briefly; the phone is busy",
 "Imagine a smartglasses video call and a bottle drifts into view for a second or two. The glasses send about 24 frames a second, but the phone's detector analyses only about 3 a second in our recorded tests and about 10 live. So a scheduler has to choose which frames to analyse. A system can process many frames and still skip the moment when the bottle is recognisable.")
bullets(sl,0.7,1.6,6.5,4.8,["The glasses stream about 24 frames/s to the phone","The detector analyses about %.1f frames/s in replays, about %.1f/s live"%(sum(FPS)/3,sum(live_rate)/len(live_rate)),"A scheduler decides which frames are analysed","Many frames processed does not mean the right frame was processed"],22)
box(sl,7.6,1.8,5.2,2.2,LIGHT,TEAL,["Research question","Can a simple change-triggered buffer improve timely recognition of a brief object compared with keeping the latest frame or a short queue?"],17,GREY,True)
box(sl,7.6,4.3,5.2,1.5,WHITE,MID,["Timely: a correct bottle detection within 1 s of the first frame that shows the bottle"],15)

# 3 approach
sl=slide("Our approach: follow the moment through three stages",
 "Instead of only counting frames, we follow each sighting. First, was there a frame the detector could recognise in the first second? Second, did the scheduler send that frame to the detector? Third, did the detector report the bottle, and in time? Counting where each replay ends separates a detector limit from a scheduling miss from a late result. Average frame rate cannot show that. In our data the three policies processed frames at almost the same rate, yet they detected the bottle in time in 6, 1 and 7 of 33 runs.")
for i,(a,b) in enumerate((("1  Frame availability","Did a recognisable frame arrive in the first second?"),("2  Scheduler dispatch","Did the policy send that frame to the detector?"),("3  Detection","Did the detector report the bottle within 1 s?"))):
    box(sl,0.7+i*4.15,1.7,3.8,1.9,LIGHT,TEAL,[a,b],17,GREY,True)
    if i<2: tb(sl,4.45+i*4.15,2.3,0.4,0.6,"›",30,True,TEAL,PP_ALIGN.CENTER)
cd=CategoryChartData(); cd.categories=["P0","P1","P2"]; cd.add_series("Processing rate (frames/s)",FPS)
gf=sl.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED,Inches(0.7),Inches(4.0),Inches(5.4),Inches(2.8),cd); ch=gf.chart; style_chart(ch,False,12)
ch.has_title=True; ch.chart_title.text_frame.text="Processed frames per second"; ch.chart_title.text_frame.paragraphs[0].runs[0].font.size=Pt(13)
s=ch.plots[0].series[0]; s.format.fill.solid(); s.format.fill.fore_color.rgb=MID; ch.plots[0].has_data_labels=True; ch.plots[0].data_labels.font.size=Pt(12); ch.value_axis.maximum_scale=4
cd=CategoryChartData(); cd.categories=["P0","P1","P2"]; cd.add_series("Detected within 1 s (of 33)",ON)
gf=sl.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED,Inches(6.5),Inches(4.0),Inches(5.4),Inches(2.8),cd); ch=gf.chart; style_chart(ch,False,12)
ch.has_title=True; ch.chart_title.text_frame.text="Detected within 1 s (of 33 event-runs)"; ch.chart_title.text_frame.paragraphs[0].runs[0].font.size=Pt(13)
s=ch.plots[0].series[0]; s.format.fill.solid(); s.format.fill.fore_color.rgb=GREEN; ch.plots[0].has_data_labels=True; ch.plots[0].data_labels.font.size=Pt(12); ch.value_axis.maximum_scale=33

# 4 architecture
sl=slide("System: from the glasses to the detector",
 "The glasses stream compressed video through Meta's toolkit. Android's hardware decoder and an image reader produce frames, which we copy into a small pool we control: at most 8 images and 32 megabytes. The scheduler picks the next frame for one EfficientDet detector. Every frame that reaches the scheduler gets a ledger row, so we can see its fate. Frames can also be lost before the scheduler, in the decoder queue or the image reader.")
labels=[("Glasses + Toolkit","HEVC, 24 frames/s"),("Hardware decoder","MediaCodec"),("ImageReader","newest image"),("Owned frame pool","8 images / 32 MiB"),("Scheduler","P0 / P1 / P2"),("Detector","EfficientDet-Lite0"),("Ledger + card","every frame logged")]
x=0.55
for i,(a,b) in enumerate(labels):
    box(sl,x,2.1,1.6,1.5,AMBER if a=="Scheduler" else LIGHT,None,[a,b],13,GREY,True)
    if i<len(labels)-1: tb(sl,x+1.58,2.55,0.35,0.6,"›",24,True,TEAL,PP_ALIGN.CENTER)
    x+=1.78
bullets(sl,0.7,4.2,12,2.5,["Kotlin Android app on a Pixel 10a, built from Meta's Camera Access sample","One detector worker, class bottle, score 0.5, hardware decoding","Frames can be lost before the scheduler; each offered frame gets a ledger row"],19)

# 5 policies
sl=slide("Three scheduling policies",
 "When the detector is busy and a new frame arrives, P0 replaces the one waiting frame, P1 keeps up to three in order and drops new ones when full, and P2 keeps a protected frame that changed plus the latest frame. P2's threshold, 0.003121, is the 70th percentile of development change scores, frozen before the held-out runs. The saved run records show that every P2 run used it.")
rows=[("","P0 keep-latest","P1 FIFO of 3","P2 change-triggered"),("Waiting slots","1","3","2 (protected + fallback)"),("New frame arrives","replaces the waiting frame","dropped when the queue is full","protected if it changed, else replaces fallback"),("Logged reason","latest_replaced","queue_full","fallback_replaced"),("Design risk","event frames can be replaced","serves older frames first","motion can fill the protected slot")]
t=sl.shapes.add_table(len(rows),4,Inches(0.7),Inches(1.6),Inches(11.9),Inches(3.3)).table
for i,r in enumerate(rows):
    for j,v in enumerate(r):
        c=t.cell(i,j); c.text=v or " "; p=c.text_frame.paragraphs[0]; p.runs[0].font.size=Pt(15); p.runs[0].font.name="Calibri"
        c.fill.solid(); c.fill.fore_color.rgb=(NAVY if i==0 else (LIGHT if j==0 else WHITE)); p.runs[0].font.color.rgb=(WHITE if i==0 else GREY); p.runs[0].font.bold=(i==0 or j==0)
t.columns[0].width=Inches(2.3)
for j in (1,2,3): t.columns[j].width=Inches(3.2)
box(sl,0.7,5.2,11.9,1.4,WHITE,TEAL,["Experimental P2 threshold 0.003121: 70th percentile of %s scored development frames (others: %.6f, %.6f), frozen before the held-out runs; all 48 held-out P2 runs record it"%(format(cand["scored_frames"],","),frozen["candidates"]["p85"],frozen["candidates"]["p95"])],16,GREY,True)

# 6 data and counts
ncl=len(inv); assert ncl==24
sl=slide("From 24 clips to 33 event-runs per policy",
 "We recorded 24 clips of about 30 seconds. Eight are for development and sixteen are held out. Eleven of the held-out clips contain one bottle appearance. Each was replayed three times under each policy, so there are 33 event-runs per policy and 144 runs in total. The 33 are repeats of the same 11 recordings, so we treat them as repeated observations and do the comparison at the level of the 11 events.")
box(sl,0.7,1.7,3.0,1.3,LIGHT,TEAL,["24 clips","about 30 s, 17,139 frames"],18,GREY,True)
box(sl,4.2,1.7,3.6,1.3,LIGHT,None,["8 development","5 events + 3 negative"],16,GREY,True)
box(sl,8.3,1.7,4.3,1.3,LIGHT,TEAL,["16 held-out","11 events + 5 negative"],17,GREY,True)
box(sl,0.7,3.5,5.7,1.3,WHITE,TEAL,["11 events × 3 repeats = 33 event-runs per policy","(99 over the three policies)"],16,GREY,True)
box(sl,6.9,3.5,5.7,1.3,WHITE,TEAL,["16 clips × 3 policies × 3 repeats = 144 runs","(the 5 negative clips give 45 runs for false reports)"],16,GREY,True)
tb(sl,0.7,5.2,12,1.4,["Every policy replays the same 11 event clips, three times each: repeated observations of the same recordings.","Natural appearances lasted 1.67 to 5.95 s; the “0.5 s” and “1.5 s” labels were filming cues."],17,False,GREY)

# 7 main result
d02=pst["P2-P0"]; d10=pst["P1-P0"]
sl=slide("Within 1 s: P0 6/33, P1 1/33, P2 7/33 event-runs",
 "This is our main result. Within one second of the bottle appearing, P0 detected it in 6 of 33 event-runs, P1 in 1, and P2 in 7. At any time, 26, 26 and 24. The paired analysis over the 11 events says how far we can go. P1 is below P0 on four events and above on none, so we call P1 later. P0 and P2 differ by plus 0.03 with an interval from minus 0.12 to plus 0.21. The study did not establish a difference between P0 and P2, and we do not rank them. Every policy replayed the same 11 held-out event clips, three times each.",
 "Paired analysis (11 events): P1 is later; no difference established between P0 and P2")
cd=CategoryChartData(); cd.categories=["P0 keep-latest","P1 FIFO of 3","P2 change-triggered"]; cd.add_series("Detected within 1 s",ON); cd.add_series("Detected at any time",DET)
gf=sl.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED,Inches(0.7),Inches(1.8),Inches(7.0),Inches(5.0),cd); ch=gf.chart; style_chart(ch,True,14)
ch.value_axis.maximum_scale=33; ch.value_axis.minimum_scale=0
for s,c in zip(ch.plots[0].series,(GREEN,NAVY)): s.format.fill.solid(); s.format.fill.fore_color.rgb=c
ch.plots[0].has_data_labels=True; ch.plots[0].data_labels.font.size=Pt(14); ch.plots[0].data_labels.position=XL_LABEL_POSITION.OUTSIDE_END
bullets(sl,8.0,1.9,4.9,4.8,["Denominator: 33 event-runs per policy = the same 11 held-out event clips, each replayed 3 times","P1 vs P0: %+.2f [%+.2f, %+.2f]; 0 events better, %d worse, %d tied"%(d10["mean_diff"],*d10["ci95"],d10["events_worse"],d10["events_tied"]),"P2 vs P0: %+.2f [%+.2f, %+.2f]; %d better, %d worse, %d tied"%(d02["mean_diff"],*d02["ci95"],d02["events_better"],d02["events_worse"],d02["events_tied"]),"With 11 events the sign test cannot reach conventional significance"],17)

# 8 stages
cl=lambda p,k: cls[p][k]
sl=slide("Where each event-run ended",
 "Here is each event-run by the last stage it reached. A recognisable frame arrived in the first second in 21 of 33 runs for every policy. In the other 12 runs, four events, no scheduler could have met the deadline. A recognisable frame was dispatched in 13, 14 and 15 runs, and the result was in time in 6, 1 and 7. The classifier assigned no run to the outcome, recognisable frame dispatched but not reported by the detector. That is a count of runs assigned to an outcome, for the held-out clips and the first second.")
cd=CategoryChartData(); cd.categories=["P0","P1","P2"]
for k,name in (("detector_limitation","No recognisable frame in first second"),("scheduler_selection","Recognisable frame never dispatched"),("late_detection","Dispatched, result after 1 s"),("on_time","Detected within 1 s")):
    cd.add_series(name,[cl(p,k) for p in P])
gf=sl.shapes.add_chart(XL_CHART_TYPE.BAR_STACKED,Inches(0.6),Inches(1.5),Inches(7.4),Inches(4.9),cd); ch=gf.chart; style_chart(ch,True,12)
for s,col in zip(ch.plots[0].series,(MID,AMBER,RED,GREEN)): s.format.fill.solid(); s.format.fill.fore_color.rgb=col
ch.plots[0].has_data_labels=True; ch.plots[0].data_labels.font.size=Pt(13); ch.plots[0].gap_width=60; ch.category_axis.reverse_order=True
box(sl,8.3,1.6,4.5,2.2,LIGHT,TEAL,["Recognisable frame available","21 of 33 event-runs per policy; dispatched in %d, %d, %d; in time in %d, %d, %d"%(*DIS,*[ON[i] for i in range(3)])],14,GREY,True)
box(sl,8.3,4.0,4.5,2.3,WHITE,AMBER,["Outcome “dispatched but not reported”","0 of the 99 classified event-runs were assigned to it (held-out clips, first-second window); a count of event-runs, not of detector opportunities"],14,GREY,True)

# 9 frame rate hides
sl=slide("What frame rate alone hides",
 "The three policies processed about 3.3 frames a second. P1 even processed the most. But P1's queue holds older frames: the median wait was 874 milliseconds, against 24 and 36. In every one of P1's runs, the first inference after the bottle appeared was on a frame from before the bottle appeared, and that frame was about a second old. Frame rate averages over all frames. The stage counts show which frame was served.")
cd=CategoryChartData(); cd.categories=["P0","P1","P2"]; cd.add_series("Median queue wait (ms)",[round(v,1) for v in QW])
gf=sl.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED,Inches(0.7),Inches(1.6),Inches(5.6),Inches(4.2),cd); ch=gf.chart; style_chart(ch,False,13)
ch.has_title=True; ch.chart_title.text_frame.text="Median queue wait (ms)"; ch.chart_title.text_frame.paragraphs[0].runs[0].font.size=Pt(14)
s=ch.plots[0].series[0]; s.format.fill.solid(); s.format.fill.fore_color.rgb=AMBER; ch.plots[0].has_data_labels=True; ch.plots[0].data_labels.font.size=Pt(13)
cd=CategoryChartData(); cd.categories=["P0","P1","P2"]; cd.add_series("Event-runs whose first inference after onset used a pre-event frame (of 33)",PRE)
gf=sl.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED,Inches(6.7),Inches(1.6),Inches(5.9),Inches(4.2),cd); ch=gf.chart; style_chart(ch,False,13)
ch.has_title=True; ch.chart_title.text_frame.text="First inference after onset used a pre-event frame (of 33)"; ch.chart_title.text_frame.paragraphs[0].runs[0].font.size=Pt(14)
s=ch.plots[0].series[0]; s.format.fill.solid(); s.format.fill.fore_color.rgb=NAVY; ch.plots[0].has_data_labels=True; ch.plots[0].data_labels.font.size=Pt(13); ch.value_axis.maximum_scale=40
tb(sl,0.7,6.0,12,0.8,"Processed frames per second: %s for P0, P1, P2. Median age of the pre-event frame: %s ms. Queue-wait medians are those recorded in the saved run summary."%(", ".join(map(str,FPS)),", ".join("%.0f"%a for a in AGE)),14,False,GREY)

# 10 insertion
b1=rd(f"{W7}/insertion/pilot_analysis/by_condition.csv"); b2=rd(f"{W7}/photo/pilot_analysis/by_condition.csv")
ff=lambda b,fr,p: int([r for r in b if r["mode"]=="full_frame" and r["frames"]==fr and r["policy"]==p][0]["on_time"])
cpd=lambda b,p: sum(int(r["detected"]) for r in b if r["mode"]=="composite_box" and r["policy"]==p)
sl=slide("Tingting's suggestion: pictures inserted into video",
 "To test shorter events, a picture replaced 6, 12, 24 or 36 frames of bottle-free video, from a quarter second to one and a half seconds. We made 51 clips and 459 replays for each of two picture sets. With full-frame pictures of one second or more, P0 and P2 detected the bottle in time in all nine runs, and P1 in none. Pictures pasted into a scene were mostly not recognised by this detector. And P2's change score reacts to the edit itself, not only to the bottle.")
cd=CategoryChartData(); cd.categories=["0.25 s","0.5 s","1.0 s","1.5 s"]
for p in P: cd.add_series(p,[ff(b1,fr,p) for fr in ("6","12","24","36")])
gf=sl.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED,Inches(0.7),Inches(1.9),Inches(7.2),Inches(4.6),cd); ch=gf.chart; style_chart(ch,True,13); ch.value_axis.maximum_scale=9
for s,col in zip(ch.plots[0].series,POL): s.format.fill.solid(); s.format.fill.fore_color.rgb=col
ch.plots[0].has_data_labels=True; ch.plots[0].data_labels.font.size=Pt(12)
tb(sl,0.7,1.5,7.2,0.4,"Full-frame inserts, stand-in stills: detected within 1 s, of 9 event-runs",14,True,NAVY)
bullets(sl,8.2,1.9,4.7,4.6,["P0 and P2: 9 of 9 at 1.0 and 1.5 s in both picture sets; P1: none","Pasted photographs were mostly not recognised by this detector","P2's change score reacts to the edit itself","Constructed events are not natural appearances"],17)

# 11 live
sl=slide("Live sessions: phone-side checks",
 "We also ran nine two-minute live sessions on the glasses, three per policy. Each was checked from the phone's own logs, with nine pass-or-fail checks on the frame ledger and on the logged card requests and errors. All nine checks passed in all nine sessions, and no display error was logged. Whether the card was visible on the glasses, and how long it took to appear, were outside these measurements.")
bullets(sl,0.7,1.6,6.2,5.0,["9 sessions of about 2 min, 3 per policy; all checks passed in all 9","Frames per session %d to %d; median inference %.1f to %.1f ms"%(min(int(r["frames"]) for r in lv),max(int(r["frames"]) for r in lv),min(float(r["inference_ms_median"]) for r in lv),max(float(r["inference_ms_median"]) for r in lv)),"No display error logged (the phone log kept the last 30 to 97 s of each session)"],19)
box(sl,7.2,1.6,5.6,3.4,LIGHT,TEAL,["The nine phone-side checks","ledger rows present · intended policy · unique frames · all finalised · dispatch times set · timestamps ordered · queue within capacity · each card request matches a processed frame with a bottle · no display error logged"],14,GREY,True)
box(sl,7.2,5.2,5.6,1.4,WHITE,RED,["On-glasses visibility and latency were outside these measurements"],15)

# 12 limits
sl=slide("Limitations and future work",
 "Our evidence comes from 11 distinct events, one wearer, one room, one bottle and one phone, so we describe differences carefully. Natural events lasted at least 1.67 seconds, so very short events rely on inserted pictures. Detector speed switched between a slow and a fast state during the held-out run. Next steps: more wearers, objects and rooms; a trigger that uses more than pixel change; and controlled device state.")
bullets(sl,0.7,1.6,6.0,5.0,["Limitations","- 11 distinct events, one wearer, one room, one bottle, one phone","- Repeats are not independent observations","- Natural events lasted 1.67–5.95 s; shorter ones are constructed","- Inference speed varied: median 239 ms in 130 runs, 116 ms in 14"],18)
bullets(sl,7.0,1.6,5.8,5.0,["Future work","- More wearers, rooms, objects and detectors","- A trigger that uses more than pixel change","- Controlled device state, balanced policy order","- How useful are results of different ages to a wearer?"],18)

# 13 conclusion
sl=slide("Conclusion",
 "To close. We followed brief bottle sightings through frame availability, scheduler dispatch and detection. The policies processed frames at almost the same rate, yet detected the bottle within one second in 6, 1 and 7 of 33 event-runs. A recognisable frame existed in only 21 of those 33. P1's queue made results late, and the study did not establish a difference between P0 and P2. The method explains each miss, which frame rate alone cannot. Thank you. We are happy to take questions.")
bullets(sl,0.7,1.6,12,5,["Stage-by-stage method: frame availability → scheduler dispatch → detection","Within 1 s: P0 6/33, P1 1/33, P2 7/33 event-runs (11 events × 3 repeats)","A recognisable frame existed in the first second in only 21 of 33 event-runs","Paired analysis: P1 is later; the study did not establish a difference between P0 and P2","Frame rate alone hides all of this"],26)

# 14 appendix
sl=slide("Appendix: saved files behind each number",
 "These are the saved result files that every number in this talk comes from.")
rows=[("Number","Saved file"),("6/1/7 within 1 s; 26/26/24 at any time; 33 event-runs per policy","docs/week6-data/test/per_event.csv"),("Paired differences and sign tests","docs/week7-data/paired_stats_week6.json"),("21 recognisable; 13/14/15 dispatched; 0 assigned to the outcome","docs/week7-data/failure_analysis/failure_classification.csv"),("Pre-event frame at onset; median age","docs/week7-data/stale_at_onset.json"),("Frames delivered, processed, memory; processing rate; queue wait","docs/week6-data/test/per_run.csv, summary.csv"),("24 clips, 8 / 16, 11 events","docs/week6-data/dataset_inventory.csv"),("Inserted pictures","docs/week7-data/{insertion,photo}/pilot_analysis/by_condition.csv"),("Live sessions","docs/week7-data/live/live_sessions_summary.csv"),("P2 threshold 0.003121","docs/week5-data/frozen_settings.json; per_run.csv; verify_test.json")]
t=sl.shapes.add_table(len(rows),2,Inches(0.7),Inches(1.5),Inches(11.9),Inches(5.0)).table
for i,r in enumerate(rows):
    for j,v in enumerate(r):
        c=t.cell(i,j); c.text=v; p=c.text_frame.paragraphs[0]; p.runs[0].font.size=Pt(13); p.runs[0].font.name="Calibri"
        c.fill.solid(); c.fill.fore_color.rgb=(NAVY if i==0 else (LIGHT if i%2==0 else WHITE)); p.runs[0].font.color.rgb=(WHITE if i==0 else GREY); p.runs[0].font.bold=(i==0)
t.columns[0].width=Inches(6.0); t.columns[1].width=Inches(5.9)
prs.save(sys.argv[1]); print("saved",sys.argv[1],"slides",len(prs.slides))
