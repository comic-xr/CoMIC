import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt, numpy as np
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
plt.rcParams.update({'font.family':'serif','font.serif':['TeX Gyre Termes','Times New Roman','DejaVu Serif'],'font.size':9,'axes.spines.top':False,'axes.spines.right':False})
C={'Always-local':'#4C78A8','Always-offload':'#E4572E','Rule-based':'#17A673','Learned':'#E8A200','Oracle':'#555555'}
# pipeline
fig,ax=plt.subplots(figsize=(7.2,1.9));ax.axis('off');ax.set_xlim(0,100);ax.set_ylim(0,30)
def box(x,y,w,h,t,fc='#EEF2F7'):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle='round,pad=0.3,rounding_size=1.5',fc=fc,ec='#333',lw=0.8));ax.text(x+w/2,y+h/2,t,ha='center',va='center',fontsize=8)
def arr(x1,y1,x2,y2):ax.add_patch(FancyArrowPatch((x1,y1),(x2,y2),arrowstyle='-|>',mutation_scale=9,lw=0.9,color='#333'))
box(1,11,13,9,'Camera frame\n(10 Hz)');box(20,11,14,9,'Policy\nlocal or offload?','#FFF3D6')
box(42,19,19,8,'YOLOv8n\non phone (82 ms)','#DCE8F5');box(42,2,19,8,'Network simulator\nRTT, jitter, spikes, loss','#F6DCD3')
box(68,2,15,8,'YOLOv8x\nedge GPU (25 ms)','#F6DCD3');box(86,10.5,13,9,'Deadline check\nlate = miss','#DDF2E9')
arr(14.5,15.5,19.5,15.5);arr(34.5,17,41.5,22);arr(34.5,14,41.5,6);arr(61.5,6,67.5,6)
arr(61.5,23,88,20);arr(83.5,6,90,10);ax.text(76,14,'result returns',fontsize=7,style='italic')
fig.savefig('../figures/pipeline.png',dpi=300,bbox_inches='tight');plt.close()
# bar
nets=['Stable WiFi','Jittery WiFi','Cellular (LTE)']
d={'Always-local':[.447,.447,.447],'Always-offload':[.647,.55,.306],'Rule-based':[.647,.584,.473],'Learned':[.647,.597,.479],'Oracle':[.647,.618,.548]}
fig,ax=plt.subplots(figsize=(3.4,2.5));w=.16
for i,(k,v) in enumerate(d.items()):
    b=ax.bar(np.arange(3)+(i-2)*w,v,w,label=k,color=C[k])
ax.set_xticks(range(3));ax.set_xticklabels(nets,fontsize=7.5);ax.set_ylabel('On-time mAP @150 ms');ax.set_ylim(0,.95)
ax.legend(fontsize=6.5,ncol=2,frameon=False,loc='upper right');fig.savefig('../figures/bars.png',dpi=300,bbox_inches='tight');plt.close()
# sweeps
bud=[100,125,150,200,250]
J={'Always-local':[.404,.445,.447,.447,.447],'Always-offload':[.496,.539,.55,.575,.608],'Rule-based':[.531,.576,.584,.595,.615],'Learned':[.544,.585,.597,.605,.618],'Oracle':[.591,.614,.618,.626,.636]}
L={'Always-local':[.406,.445,.447,.447,.447],'Always-offload':[.066,.186,.306,.423,.454],'Rule-based':[.399,.449,.473,.529,.552],'Learned':[.404,.445,.479,.542,.561],'Oracle':[.43,.505,.548,.583,.59]}
fig,axs=plt.subplots(1,2,figsize=(7.2,2.5),sharey=True)
for ax,D,t in zip(axs,[J,L],['(a) Jittery WiFi','(b) Cellular (LTE)']):
    for k,v in D.items():ax.plot(bud,v,marker='o',ms=3,lw=1.3,label=k,color=C[k])
    ax.set_title(t,fontsize=9);ax.set_xlabel('Deadline budget (ms)');ax.grid(alpha=.25)
axs[0].set_ylabel('On-time mAP');axs[0].legend(fontsize=7,frameon=False,loc='lower right')
fig.tight_layout();fig.savefig('../figures/sweep.png',dpi=300,bbox_inches='tight')
