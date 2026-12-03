"""Run 4 ordinary local encoder setting changes; actual runtime commands."""
from runtime_plot_style import *

data=rows('runtime_local_adaptation_events.csv')
fig, axes=plt.subplots(3,1,figsize=(7,3.25),sharex=True,
                      gridspec_kw={'height_ratios':[1.3,1,1]})
fig.subplots_adjust(left=0.16,right=0.985,bottom=0.15,top=0.985,hspace=0.17)
specs=[('target_kbps',BLUE),('resolution',GREEN),('fps_setting',ORANGE)]
for ax,(metric,color) in zip(axes,specs):
    events=sorted([r for r in data if r['metric']==metric],key=lambda r:float(r['time_s']))
    x=[float(r['time_s']) for r in events]
    y=[{'184x240':0,'240x320':1}[r['value']] if metric=='resolution' else float(r['value']) for r in events]
    ax.step(x+[20.0],y+[y[-1]],where='post',color=color)
    ax.plot(x,y,linestyle='none',marker='o',markersize=3.2,color=color)
    grid(ax)
axes[0].set_ylabel('(a) Encoder target\n(kbps)')
axes[0].set_ylim(60,215);axes[0].set_yticks([75,125,175,200])
axes[1].set_ylabel('(b) Configured\nresolution')
axes[1].set_yticks([0,1],['184 × 240','240 × 320']);axes[1].set_ylim(-.35,1.35)
axes[2].set_ylabel('(c) FPS setting')
axes[2].set_yticks([7,15]);axes[2].set_ylim(4,18)
axes[2].set_xlim(0,20);axes[2].set_xticks([0,5,10,15,20])
axes[2].set_xlabel('Time since 18:16:13.174 (s)')
save(fig,'runtime_local_adaptation')
