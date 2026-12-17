"""Controlled algorithm/runtime benchmark on the legacy phosphate reference.
This is retrospective map preservation, not true BPL accuracy or a drill approval.
The direct-vs-fast timing is a matched, limited-depth prefix, not a full run.
"""
import argparse,json
from pathlib import Path
from time import perf_counter
import numpy as np
import pandas as pd
from scipy.spatial import Delaunay
from threadpoolctl import threadpool_limits

def prefix(model,width,levels,fast,Search):
    # Exact same candidate expansions, scoring and ordering as Search.beam,
    # restricted to a matched number of depth levels for runtime comparison.
    s=Search(model);parents={s.full:model.root}
    for _ in range(min(levels,len(s.full)-1)):
        origins={}
        for parent,state in parents.items():
            for i,h in enumerate(parent):
                child=parent[:i]+parent[i+1:]
                if child in origins:continue
                origins[child]=state,h
                s.score(child,model.remove(state,h) if fast else None)
        winners=sorted(origins,key=s.order)[:width];s.keep(winners)
        parents={k:model.remove(*origins[k],materialize=True) if fast and len(k)>1 else None for k in winners}
    return s

def summarize(s,name,seconds,c,scope):
    best=min((h for h in s.scores if s.acceptable(h)),key=lambda h:(len(h),s.order(h)))
    direct=s.posterior.metrics(*s.posterior.direct(best))
    np.testing.assert_allclose(list(s.scores[best].values()),list(direct.values()),rtol=2e-7,atol=1e-8)
    removed=set(s.full)-set(best)
    return dict(method=name,scope=scope,minimum_found=len(best),evaluations=len(s.scores),seconds=seconds,
                metres_saved=float(c[c.HOLE_ID.isin(removed)].TOTAL_DEPTH_M.sum()),retained=' '.join(best),
                certified=False,**direct)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data',default='data/phosphate',type=Path)
    p.add_argument('--out',default='results/phosphate/search_benchmark',type=Path)
    p.add_argument('--direct-levels',default=3,type=int);p.add_argument('--repeats',default=3,type=int)
    p.add_argument('--widths',nargs='+',type=int,default=[1,2,5]);p.add_argument('--random-seeds',nargs='+',type=int,default=[42,43,44,45,46])
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    if min(a.widths)<1 or min(a.direct_levels,a.repeats)<1:raise ValueError('positive widths, levels and repeats required')
    from optimization.phosphate import PhosphatePosterior
    from optimization.search import Search
    from estimation.posterior import LIMITS
    d=pd.read_csv(a.data/'phosphate_composites.csv').dropna(subset=['BPL','X_M','Y_M','Z_FLAT_M'])
    c=pd.read_excel(a.data/'phosphate_data_clean.xlsx',sheet_name='Collars');c=c[c.HOLE_ID.isin(d.HOLE_ID)]
    d=d.assign(AG_GT=d.BPL,Z_M=d.Z_FLAT_M)
    xx,yy,zz=np.meshgrid(np.linspace(d.X_M.min(),d.X_M.max(),10),np.linspace(d.Y_M.min(),d.Y_M.max(),6),np.linspace(d.Z_M.min(),d.Z_M.max(),12),indexing='ij')
    g=pd.DataFrame(dict(X_M=xx.ravel(),Y_M=yy.ravel(),Z_M=zz.ravel()))
    g=g[Delaunay(c[['X_M','Y_M']].to_numpy()).find_simplex(g[['X_M','Y_M']].to_numpy())>=0].reset_index(drop=True)
    results=[];timing=[]
    with threadpool_limits(limits=1):
        t=perf_counter();m=PhosphatePosterior(d,g);setup=perf_counter()-t
        print('Fixed shared reference:',len(m.root.holes),'holes',len(g),'grid points',flush=True)
        for rep in range(a.repeats):
            pp={}
            for fast in ([False,True] if rep%2==0 else [True,False]):
                start=perf_counter();s=prefix(m,1,a.direct_levels,fast,Search);seconds=perf_counter()-start
                pp[fast]=s;timing.append(dict(repeat=rep,method='fast' if fast else 'direct',levels=a.direct_levels,evaluations=len(s.scores),seconds=seconds))
            assert pp[0].frontiers==pp[1].frontiers and pp[0].scores.keys()==pp[1].scores.keys()
            for k in pp[0].scores:np.testing.assert_allclose(list(pp[0].scores[k].values()),list(pp[1].scores[k].values()),rtol=2e-7,atol=1e-8)
        for w in a.widths:
            s=Search(m);t=perf_counter();s.beam(w,True);results.append(summarize(s,'greedy_fast' if w==1 else f'beam_{w}_fast',perf_counter()-t,c,'full deletion path'));print(results[-1]['method'],results[-1]['minimum_found'],flush=True)
        s=Search(m);t=perf_counter();s.geometric(c);results.append(summarize(s,'farthest',perf_counter()-t,c,'full deletion path'))
        for seed in a.random_seeds:
            s=Search(m);t=perf_counter();s.random(seed);results.append(summarize(s,f'random_{seed}',perf_counter()-t,c,'full deletion path'))
    pd.DataFrame(timing).to_csv(a.out/'prefix_timings.csv',index=False)
    pd.DataFrame(results).to_csv(a.out/'comparison.csv',index=False)
    ts=pd.DataFrame(timing).groupby('method').seconds.median()
    meta=dict(reference="team_log",holes=len(m.root.holes),samples=len(d),grid_points=len(g),setup_seconds=setup,kernel=str(m.gp.kernel_),limits=LIMITS,
              matched_prefix_levels=a.direct_levels,prefix_speedup=float(ts['direct']/ts['fast']),scope='Legacy flattened-coordinate BPL reference; previous layer alignment used all 53 holes. This does not validate prospective prediction. Exact full-site B&B deliberately not benchmarked, no global minima certified. Other search timings single trials.')
    (a.out/'settings.json').write_text(json.dumps(meta,indent=2));print(meta,flush=True)
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,ax=plt.subplots(1,2,figsize=(12,5));r=pd.DataFrame(results)
    ax[0].barh(r.method,r.minimum_found);ax[0].invert_yaxis();ax[0].set_xlabel('Smallest passing subset found (not certified)')
    ax[1].barh(['Direct','Fast'],[ts['direct'],ts['fast']]);ax[1].invert_yaxis();ax[1].set_xlabel(f'Median seconds, same {a.direct_levels} removal levels')
    fig.suptitle(f'Phosphate search — team log-BPL reference (fixed GP, no accuracy certification)');fig.tight_layout();fig.savefig(a.out/'comparison.png',dpi=150);plt.close(fig)
if __name__=='__main__':main()
