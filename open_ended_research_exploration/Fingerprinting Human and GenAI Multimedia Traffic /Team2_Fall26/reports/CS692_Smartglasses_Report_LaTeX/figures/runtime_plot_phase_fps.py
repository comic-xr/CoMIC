"""Individual-call FPS under baseline, configured restriction, and recovery."""
import numpy as np
from matplotlib.lines import Line2D
from runtime_plot_style import *

data=rows('runtime_phase_fps.csv')
sessions=sorted({r['session'] for r in data},key=lambda s:int(s[0]))
phases=['baseline','restricted','recovery']
colors=[BLUE,ORANGE,GREEN];markers=['o','s','^'];offsets=[-.2,0,.2]
fig,axes=plt.subplots(1,2,figsize=(7,2.85),sharey=True)
fig.subplots_adjust(left=.075,right=.99,bottom=.21,top=.87,wspace=.19)
for ax,metric,label in zip(axes,['incoming_video_counter_fps','local_video_counter_fps'],
                           ['(a) Incoming decoded video (FPS)','(b) Local encoded video (FPS)']):
    for i,session in enumerate(sessions,1):
        points=[next(r for r in data if r['session']==session and r['phase']==p) for p in phases]
        x=np.array(offsets)+i;y=[float(r[metric]) for r in points]
        ax.plot(x,y,color='#B0B6BC',linewidth=.8,zorder=1)
        for xx,yy,color,marker in zip(x,y,colors,markers):
            ax.scatter(xx,yy,s=25,marker=marker,color=color,edgecolor='white',linewidth=.35,zorder=2)
    ax.set_xticks(range(1,8),[f'{i}\n{int(float(next(r["cap_kbps"] for r in data if r["session"]==s)))}' for i,s in enumerate(sessions,1)])
    ax.set_xlabel('Run / configured cap (kbps)')
    ax.set_ylabel(label)
    ax.set_xlim(.5,7.5);ax.set_ylim(0,26);ax.set_yticks([0,5,10,15,20,25]);grid(ax)
axes[1].tick_params(labelleft=True)
handles=[Line2D([],[],color=c,marker=m,linestyle='none',label=p.capitalize(),markersize=4.5)
         for c,m,p in zip(colors,markers,phases)]
fig.legend(handles=handles,loc='upper center',bbox_to_anchor=(.5,1.01),ncol=3,frameon=False,
           handletextpad=.5,columnspacing=2.4)
save(fig,'runtime_phase_fps')
