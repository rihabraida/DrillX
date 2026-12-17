"""Phosphate adapter; original silver algorithms remain untouched."""
import argparse,json
from pathlib import Path
from time import perf_counter
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
from estimation.hybrid_study import fit, FlexibleHoleGP
from estimation.posterior import Posterior, State, LIMITS
from .search import Search
from .combined import optimize

class PhosphatePosterior(Posterior):
    def __init__(self, rows, grid):
        self.grid=grid
        self.gp,mean=fit(rows,'Hybrid')
        self.model=FlexibleHoleGP(rows,grid,self.gp,mean)
        m=self.model
        self.root=State(tuple(m.holes),m.P,m.W,m.a,m.mu,m.v)
        self.sizes={h:len(m.idx[h]) for h in m.holes}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data',type=Path,default=Path('data/phosphate'))
    p.add_argument('--out',type=Path,default=Path('results/phosphate'))
    p.add_argument('--method',choices=['greedy','beam','combined','exact','random','farthest'],default='greedy')
    p.add_argument('--width',type=int,default=20)
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--seed',type=int,default=42)
    p.add_argument('--grid',type=Path,help='CSV with X_M,Y_M,Z_FLAT_M; otherwise provisional grid')
    p.add_argument('--prepare-only',action='store_true')
    a=p.parse_args(); a.out.mkdir(parents=True,exist_ok=True)
    d=pd.read_csv(a.data/'phosphate_composites.csv'); c=pd.read_excel(a.data/'phosphate_data_clean.xlsx',sheet_name='Collars')
    d=d.dropna(subset=['BPL','X_M','Y_M','Z_FLAT_M']).copy()
    if (d.BPL<=0).any(): raise ValueError('Log GP requires positive BPL')
    # Compatibility aliases for existing log-grade GP, not silver measurements.
    d['AG_GT']=d.BPL; d['Z_M']=d.Z_FLAT_M
    if a.grid: g=pd.read_csv(a.grid)[['X_M','Y_M','Z_FLAT_M']].copy()
    else:
        from scipy.spatial import Delaunay
        xy=c[['X_M','Y_M']].to_numpy(); hull=Delaunay(xy)
        xx,yy,zz=np.meshgrid(np.linspace(d.X_M.min(),d.X_M.max(),10),np.linspace(d.Y_M.min(),d.Y_M.max(),6),np.linspace(d.Z_FLAT_M.min(),d.Z_FLAT_M.max(),12),indexing='ij')
        g=pd.DataFrame({'X_M':xx.ravel(),'Y_M':yy.ravel(),'Z_FLAT_M':zz.ravel()}); g=g[hull.find_simplex(g[['X_M','Y_M']].to_numpy())>=0].reset_index(drop=True)
    g['Z_M']=g.Z_FLAT_M; g.to_csv(a.out/'grid.csv',index=False)
    print(f'{d.HOLE_ID.nunique()} holes, {len(d)} valid composites, {len(g)} grid points',flush=True)
    if a.prepare_only: return
    with threadpool_limits(limits=1):
        model=PhosphatePosterior(d,g); print('Fitted:',model.gp.kernel_,flush=True); start=perf_counter()
        if a.method=='combined':
            from .parallel import optimize_parallel
            result=optimize_parallel(model,a.width,a.workers) if a.workers>1 else optimize(model,a.width)
        else:
            s=Search(model)
            if a.method in ('greedy','beam'): s.beam(1 if a.method=='greedy' else a.width,True)
            elif a.method=='exact': s.certify()
            elif a.method=='random': s.random(a.seed)
            else: s.geometric(c[c.HOLE_ID.isin(s.full)])
            best=min((h for h in s.scores if s.acceptable(h)),key=lambda h:(len(h),s.order(h)))
            result=dict(retained=list(best),removed=sorted(set(s.full)-set(best)),minimum_n=len(best),metrics=s.scores[best],certified=a.method=='exact',total_unique_evaluations=len(s.scores))
        mu,v=model.direct(tuple(result['retained'])); from estimation.drillgp import grade
        g['reference_BPL']=grade(model.root.mu,model.root.variance); g['optimized_BPL']=grade(mu,v); g['reference_log_variance']=model.root.variance; g['optimized_log_variance']=v; g.to_csv(a.out/f'{a.method}_predictions.csv',index=False)
    depths=c.set_index('HOLE_ID').TOTAL_DEPTH_M
    result.update(method=a.method,target='BPL',coordinate='Z_FLAT_M',grid_points=len(g),limits=LIMITS,kernel=str(model.gp.kernel_),metres_saved=float(depths.loc[result['removed']].sum()),seconds=perf_counter()-start)
    (a.out/f'{a.method}.json').write_text(json.dumps(result,indent=2)); print(json.dumps(result,indent=2))
if __name__=='__main__': main()
