import pandas as pd, matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
plt.rcParams.update({'font.family':'DejaVu Serif','font.size':9,'axes.spines.top':False,'axes.spines.right':False,
 'axes.edgecolor':'#888','axes.grid':True,'grid.color':'#e5e5e5','grid.linewidth':0.6})
BLUE,ORANGE,AQUA,GREY='#257de0','#f47230','#00b894','#8a8a8a'
# Figure 9.1: methods on controlled test streams (values from results/baselines, baselines_per_class, pr_baseline, av_monitor FINDINGS; drift detectors at library defaults)
rand=[('AV_ipw',0.0,99.0,BLUE,'o'),('B',0.0,100.0,BLUE,'o'),('PR-per-class',0.0,98.8,ORANGE,'s'),('PR-error',0.0,83.3,ORANGE,'s'),
 ('HDDM-A',0.0,83.3,AQUA,'^'),('ADWIN',22.9,83.3,AQUA,'^'),('DDM',88.0,83.5,AQUA,'^'),('EDDM',97.9,95.3,AQUA,'^'),
 ('HDDM-A per class',0.1,100,AQUA,'v'),('ADWIN per class',4.3,100,AQUA,'v'),('Page-Hinkley per class',6.7,100,AQUA,'v'),
 ('CBPE',25.0,100,GREY,'D'),('ATC',6.5,83.3,GREY,'D'),('Output drift',100,9.0,GREY,'D')]
alert=[('AV_ipw',0.0,90.3,BLUE,'o'),('B_ipw_ess',0.0,99.9,BLUE,'o'),('B unweighted',98.5,59.8,BLUE,'o'),('PR-per-class',92.5,87.2,ORANGE,'s'),('PR-error',9.1,75.7,ORANGE,'s'),
 ('HDDM-A',5.6,81.5,AQUA,'^'),('ADWIN',25.2,100,AQUA,'^'),('HDDM-A per class',0.0,77.4,AQUA,'v'),('ADWIN per class',0.1,100,AQUA,'v'),('Page-Hinkley per class',0.4,83.5,AQUA,'v'),
 ('CBPE',25.0,100,GREY,'D'),('ATC',6.5,83.3,GREY,'D'),('Output drift',100,9.0,GREY,'D')]
fig,axs=plt.subplots(1,2,figsize=(7.2,3.6),sharey=True)
for ax,data,title in [(axs[0],rand,'Random labels (nine conditions pooled)'),(axs[1],alert,'Alert-first labels (0.9 / 0.1, delay 5)')]:
    for name,fa,det,c,m in data:
        ax.scatter(fa,det,s=34,color=c,marker=m,edgecolor='white',linewidth=0.8,zorder=3)
    ax.set_title(title,fontsize=9,loc='left'); ax.set_xlim(-5,105); ax.set_ylim(0,112); ax.set_yticks(range(0,101,20))
    ax.set_xlabel('False alarms: stable or harmless streams (%)')
    labs={0:{'B':(55,104),'AV_ipw':(55,97),'PR-per-class':(55,90),'ATC':(38,77),'PR-error':(38,71),'HDDM-A':(38,65),'ADWIN':(26,87),'DDM':(80,78),'EDDM':(80,99),'CBPE':(30,108),'Output drift':(75,14)},
          1:{'B_ipw_ess':(55,104),'AV_ipw':(55,95),'ADWIN':(30,109),'CBPE':(36,88),'PR-error':(14,70),'B unweighted':(72,52),'PR-per-class':(66,80),'Output drift':(75,14)}}[0 if data is rand else 1]
    for name,fa,det,c,m in data:
        if name in labs:
            tx,ty=labs[name]
            ax.annotate(name,(fa,det),xytext=(tx,ty),textcoords='data',fontsize=7,ha='left',va='center',color='#333',
                        arrowprops=dict(arrowstyle='-',color='#b0b0b0',lw=0.5,shrinkA=0,shrinkB=3))
axs[0].set_ylabel('Harmful streams detected (%)')
from matplotlib.lines import Line2D
h=[Line2D([],[],ls='',marker='o',color=BLUE,label='Monitors of this thesis'),Line2D([],[],ls='',marker='s',color=ORANGE,label='Sequential harmful-shift test'),
   Line2D([],[],ls='',marker='^',color=AQUA,label='Drift detectors, error stream'),Line2D([],[],ls='',marker='v',color=AQUA,label='Drift detectors, class streams'),
   Line2D([],[],ls='',marker='D',color=GREY,label='Label-free estimators')]
fig.legend(handles=h,loc='lower center',ncol=3,frameon=False,fontsize=7.5,bbox_to_anchor=(0.5,-0.02))
fig.tight_layout(rect=(0,0.1,1,1)); fig.savefig('results/thesis_figures/fig9_1_methods.png',dpi=200)
# Figure 11.1: Kyoto self-updating detector
t=pd.read_csv('results/retraining/truth.csv.gz')
months=pd.period_range('2011-01',periods=60,freq='M')
fig,ax=plt.subplots(figsize=(7.2,3.2))
series=[('none','d0_p20','Never retrained',GREY),('unweighted','d0_p20','Retrained every 6 months, 20% random labels',BLUE),('unweighted','pa90_pn10_d5','Retrained every 6 months, alert-first labels',ORANGE)]
conds=t.condition.unique(); 
for rule,cond,label,c in series:
    if cond not in conds: cond=[x for x in conds if ('p20' in x)==('p20' in cond)][0]
    s=t[(t.rule==rule)&(t.condition==cond)].groupby('window').calibrated_f1.mean()
    ax.plot(months[s.index].to_timestamp(),s.values,color=c,lw=1.6,label=label)
ref=t[(t.rule=='none')].reference.iloc[0]
ax.axhline(ref-0.05,color='#555',lw=0.8,ls='--'); ax.text(months[0].to_timestamp(),ref-0.05+0.008,'alarm threshold of the original model (reference − 0.05)',fontsize=7,color='#444')
for k in range(6,60,6): ax.axvline(months[k].to_timestamp(),color='#ccc',lw=0.6,zorder=0)
ax.set_ylabel('Calibrated F1 (all labels)'); ax.set_ylim(0.4,1.0)
ax.legend(frameon=False,fontsize=7.5,loc='lower left')
fig.tight_layout(); fig.savefig('results/thesis_figures/fig11_1_retraining.png',dpi=200)
print(conds, ref)
