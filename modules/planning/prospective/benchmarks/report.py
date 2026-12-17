"""Visualize saved historical acquisition replays without changing selection."""
import argparse
from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
def report(folder):
    folder=Path(folder);d=pd.read_csv(folder/'simulation.csv')
    final=d.sort_values('round').groupby('method').tail(1).copy()
    final['total_selection_seconds']=final.method.map(d.groupby('method').selection_seconds.sum())
    final[['method','retained','added','metres_added','rmse','mae','coverage','interval_width','refit_reduction','stop_reason','total_selection_seconds']].to_csv(folder/'summary.csv',index=False)
    fig,ax=plt.subplots(2,2,figsize=(11,8))
    for method,r in d.groupby('method'):
        r=r.sort_values('retained');x=r.retained
        for a,col,mul in [(ax[0,0],'rmse',1),(ax[0,1],'mae',1),(ax[1,0],'coverage',100),(ax[1,1],'refit_reduction',100)]:
            a.plot(x,r[col]*mul,marker='o',label=method.upper())
    for a,title in zip(ax.flat,['Held-out RMSE','Held-out MAE','Nominal 95% coverage (%)','Reduction in initial latent variance (%)']):
        a.set(xlabel='Acquired boreholes',ylabel=title);a.grid(alpha=.25);a.legend()
    ax[1,0].axhline(95,color='gray',ls='--');ax[1,1].axhline(80,color='gray',ls='--')
    fig.suptitle('Historical acquisition replay — held-out error and uncertainty');fig.tight_layout();fig.savefig(folder/'historical_benchmark.png',dpi=150);plt.close(fig)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('folder');report(p.parse_args().folder)
