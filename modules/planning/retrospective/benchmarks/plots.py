from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from estimation.posterior import LIMITS


def figures(out):
    out=Path(out)
    levels=pd.read_csv(out/'levels.csv')
    speed=pd.read_csv(out/'speedup.csv')
    fig,ax=plt.subplots(figsize=(8,4.5),layout='constrained')
    x=np.arange(len(speed))
    ax.bar(x-.2,speed.direct_seconds,.4,label='Direct conditioning')
    ax.bar(x+.2,speed.fast_seconds,.4,label='Block downdate')
    for i,row in speed.iterrows():
        ax.annotate(f'{row.speedup:.1f}×',(i,row.direct_seconds),xytext=(0,4),
                    textcoords='offset points',ha='center')
    ax.set(xticks=x,xticklabels=['Greedy','Beam 2','Beam 5','Beam 10','Beam 20'],
           ylabel='Median search time (s)',title='Identical subsets and search decisions')
    ax.margins(y=.16)
    ax.legend()
    fig.savefig(out/'runtime.png',dpi=160)
    plt.close(fig)
    fig,axes=plt.subplots(2,3,figsize=(15,8),layout='constrained')
    fields={'L':'Mean KL (nats)','mean_grade_change':'Relative mean-grade change',
            'E_S':'Normalized grade-map RMSE','variance_ratio':'Mean variance ratio',
            'local_p95':'95th percentile variance ratio','local_max':'Maximum variance ratio'}
    random=levels[levels.method.str.startswith('random_')].groupby('n')
    for ax,(field,label) in zip(axes.flat,fields.items()):
        for method,name,style in [('farthest_first','Farthest-first','--'),('greedy_fast','Greedy',':'),
                                  ('greedy_swap','Greedy + swaps','-.'),('beam_20_fast','Beam 20','-')]:
            rows=levels[levels.method==method].sort_values('n')
            ax.plot(rows.n,rows[field],style,label=name)
        median=random[field].median()
        ax.plot(median.index,median,color='grey',label='Random median')
        ax.fill_between(median.index,random[field].quantile(.1),random[field].quantile(.9),
                        color='grey',alpha=.18,label='Random 10–90%')
        subset=levels[levels.method=='exhaustive']
        ax.scatter(subset.n,subset[field],marker='x',color='black',label='Exhaustive best KL')
        ax.axhline(LIMITS[field],color='#b22d26',linewidth=.8,label='Preservation limit')
        ax.set(xlabel='Retained holes',ylabel=label,yscale='symlog',xticks=[1,5,10,15,20])
        ax.set_yscale('symlog',linthresh=LIMITS[field]/4)
    axes[0,0].legend(fontsize=8)
    fig.savefig(out/'preservation.png',dpi=160)
    plt.close(fig)
