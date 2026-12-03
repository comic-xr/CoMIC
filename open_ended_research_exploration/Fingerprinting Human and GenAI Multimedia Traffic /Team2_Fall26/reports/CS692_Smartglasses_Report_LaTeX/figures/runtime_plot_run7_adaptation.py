"""Run 7 received network video snapshots around a 100-kbps restriction."""
from runtime_plot_style import *

data=rows('runtime_run7_incoming_video.csv')
windows=[r for r in rows('runtime_phase_windows.csv') if r['folder']=='7th']
base=min(float(r['start_epoch']) for r in windows)
cap=next(r for r in windows if r['phase']=='restricted')
lo=float(cap['start_epoch'])-base;hi=float(cap['end_epoch'])-base
end=max(float(r['end_epoch']) for r in windows)-base
x=[float(r['time_s']) for r in data]
fig,axes=plt.subplots(3,1,figsize=(7,3.45),sharex=True,
                      gridspec_kw={'height_ratios':[1.2,1,1]})
fig.subplots_adjust(left=.16,right=.985,bottom=.14,top=.93,hspace=.15)
for ax in axes:
    ax.axvspan(lo,hi,facecolor=ORANGE,alpha=.09,edgecolor='none',zorder=0)
    ax.axvline(lo,color=GREY,linestyle='--',linewidth=.7)
    ax.axvline(hi,color=GREY,linestyle='--',linewidth=.7)
    grid(ax)
axes[0].plot(x,[float(r['received_video_kbps'])/1000 for r in data],color=BLUE,marker='o',markersize=3.1)
axes[0].set_ylabel('(a) Received video\nrate (Mbps)')
axes[0].set_ylim(0,1.8);axes[0].set_yticks([0,.5,1,1.5])
for label,a,b in [('Baseline',0,lo),('100 kbps restriction',lo,hi),('Recovery',hi,end)]:
    axes[0].text((a+b)/2,1.08,label,transform=axes[0].get_xaxis_transform(),ha='center',va='bottom',fontsize=8.5)
resolutions=['134x240','180x320','720x1280']
ys=[resolutions.index(f'{r["width"]}x{r["height"]}') for r in data]
axes[1].step(x,ys,where='post',color=GREEN)
axes[1].plot(x,ys,linestyle='none',marker='o',markersize=3.1,color=GREEN)
axes[1].set_yticks([0,1,2],['134 × 240','180 × 320','720 × 1280'])
axes[1].set_ylim(-.4,2.4);axes[1].set_ylabel('(b) Last-reported\nresolution')
axes[2].plot(x,[float(r['reported_decode_fps']) for r in data],color=BLUE,marker='o',markersize=3.1)
axes[2].set_ylim(0,17);axes[2].set_yticks([0,5,10,15]);axes[2].set_ylabel('(c) Reported\ndecoded FPS')
axes[2].set_xlim(0,end);axes[2].set_xticks([0,60,120,180,240]);axes[2].set_xlabel('Time since baseline start (s)')
save(fig,'runtime_run7_network_adaptation')
