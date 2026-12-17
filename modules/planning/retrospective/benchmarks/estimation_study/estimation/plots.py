from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from .models import GP_FAMILIES

def render(out):
    s=pd.read_csv(out/'comparison.csv'); p=pd.read_csv(out/'outer_predictions.csv'); f=pd.read_csv(out/'fold_metrics.csv')
    fig,ax=plt.subplots(figsize=(10,8),layout='constrained')
    s=s.sort_values('RMSE',ascending=False)
    ax.barh(s.model,s.RMSE,color=['#4878a8' if m in GP_FAMILIES else '#9da4aa' for m in s.model])
    ax.bar_label(ax.containers[0],fmt='%.2f',padding=3); ax.set_xlim(0,s.RMSE.max()*1.13)
    ax.set_xlabel('Held-out composite RMSE (g/t; lower is better)'); ax.set_title('Nested whole-borehole model comparison')
    fig.savefig(out/'comparison.png',dpi=180); plt.close(fig)
    q=s[s.coverage.notna()].sort_values('coverage')
    fig,(ax,bx)=plt.subplots(1,2,figsize=(13,8),sharey=True,layout='constrained',
                             gridspec_kw={'width_ratios':[1.3,1]})
    yy=np.arange(len(q)); colors=['#4878a8' if m=='Original Hybrid' else '#9da4aa' for m in q.model]
    ax.scatter(q.coverage*100,yy,c=colors,s=65,zorder=3)
    ax.axvline(95,color='0.45',ls='--',label='Nominal 95%')
    ax.axvline(90,color='0.6',ls=':',label='Selection minimum')
    ax.set_yticks(yy,q.model); ax.set_xlim(85,101)
    ax.set_xlabel('Empirical observed-composite coverage (%)'); ax.legend(loc='lower right')
    for y,val in zip(yy,q.coverage*100): ax.annotate(f'{val:.1f}',(val,y),xytext=(6,0),textcoords='offset points',va='center',fontsize=9)
    bx.barh(yy,q.width,color=colors)
    bx.bar_label(bx.containers[0],fmt='%.2f',padding=3,fontsize=9)
    bx.set_xlim(0,q.width.max()*1.15); bx.set_xlabel('Mean 95% interval width (g/t)')
    fig.suptitle('Uncertainty: coverage and width (shared model ordering)')
    fig.savefig(out/'uncertainty.png',dpi=180); plt.close(fig)
    fp=f[f.model.isin(GP_FAMILIES)].pivot(index=['seed','fold'],columns='model',values='RMSE')
    names=fp.columns; fig,ax=plt.subplots(figsize=(13,6),layout='constrained')
    im=ax.imshow(fp.T,aspect='auto',cmap='viridis_r')
    ax.set_yticks(range(len(names)),names); ax.set_xticks(range(len(fp)),[f'{a}/{b}' for a,b in fp.index],rotation=45)
    for i in range(len(names)):
        for j in range(len(fp)):
            v=fp.iloc[j,i]; ax.text(j,i,f'{v:.1f}',ha='center',va='center',color='white' if v>np.median(fp.to_numpy()) else 'black',fontsize=8)
    fig.colorbar(im,ax=ax,label='RMSE (g/t)'); ax.set_title('Fold-by-fold performance (partition seed / fold)')
    fig.savefig(out/'fold_heatmap.png',dpi=180); plt.close(fig)
