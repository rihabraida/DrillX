"""Coordinate/grade adapter and candidate geometry."""
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.spatial import Delaunay, cKDTree
from estimation.gp import fit, COLS, make_folds
from dataclasses import dataclass

@dataclass
class Candidate:
    id: str
    xy: np.ndarray
    points: np.ndarray
    depth_m: float

def load(dataset, root=Path('.'), composites=None, collars=None, need_folds=True):
    if dataset=='phosphate':
        d=pd.read_csv(composites or root/'data/phosphate/phosphate_composites.csv')
        c=pd.read_excel(collars or root/'data/phosphate/phosphate_data_clean.xlsx',sheet_name='Collars') if not collars or str(collars).endswith('.xlsx') else pd.read_csv(collars)
        d=d.dropna(subset=['BPL','X_M','Y_M','Z_FLAT_M']).copy()
        d['AG_GT']=d.BPL
        d['Z_M']=d.Z_FLAT_M
    else:
        d=pd.read_csv(composites or root/'data/silver/composites_ag.csv')
        c=pd.read_csv(collars or root/'data/silver/collars.csv')
        d=d.dropna(subset=['AG_GT',*COLS]).copy()
        if need_folds and 'FOLD' not in d:
            folds,_=make_folds(c,root/'data/silver')
            d['FOLD']=d.HOLE_ID.map({h:k for k,hs in folds.items() for h in hs})
    d=d.sort_values(['HOLE_ID','FROM_M']).reset_index(drop=True)
    if not np.isfinite(d[['AG_GT',*COLS]].to_numpy(float)).all() or (d.AG_GT<=0).any(): raise ValueError('GP requires finite positive grades and finite coordinates')
    if c.HOLE_ID.duplicated().any() or not set(d.HOLE_ID)<=set(c.HOLE_ID): raise ValueError('Missing or duplicate collar IDs')
    if c.TOTAL_DEPTH_M.isna().any() or (c.TOTAL_DEPTH_M<=0).any(): raise ValueError('Invalid collar depths')
    return d,c[c.HOLE_ID.isin(d.HOLE_ID)].copy()

def fit_gp(rows,name='Hybrid'):
    gp,mean=fit(rows,name)
    return gp,mean

def grid(xmin,xmax,ymin,ymax,zmin,zmax,nx,ny,nz):
    axes=[lo+(np.arange(n)+.5)*(hi-lo)/n for lo,hi,n in [(xmin,xmax,nx),(ymin,ymax,ny),(zmin,zmax,nz)]]
    return np.array(np.meshgrid(*axes,indexing='ij')).reshape(3,-1).T

def historical_candidates(d,c,ids):
    cs=c.set_index('HOLE_ID')
    return [Candidate(str(h),cs.loc[h,['X_M','Y_M']].to_numpy(float),
                      d.loc[d.HOLE_ID==h,COLS].to_numpy(float),float(cs.loc[h,'TOTAL_DEPTH_M'])) for h in sorted(ids)]

def in_hull(xy,reference):
    return Delaunay(reference).find_simplex(xy)>=0

def uniform_candidates(c,origin,side,spacing,zmin,zmax,samples,depth,min_spacing,allowed=None):
    n=round(side/spacing)
    if n<1 or not np.isclose(n*spacing,side): raise ValueError('Side must be divisible by spacing')
    if not (zmax>zmin and samples>=1 and depth>0 and min_spacing>=0): raise ValueError('Invalid candidate geometry')
    xy=grid(origin[0],origin[0]+side,origin[1],origin[1]+side,0,1,n,n,1)[:,:2]
    dist=cKDTree(c[['X_M','Y_M']].to_numpy(float)).query(xy)[0]
    z=zmin+(np.arange(samples)+.5)*(zmax-zmin)/samples
    candidates=[]
    for i,p in enumerate(xy):
        if dist[i]<min_spacing: continue
        if allowed is not None and not in_hull(p[None,:],allowed)[0]: continue
        candidates.append(Candidate(f'C{i+1:04d}',p,np.column_stack([np.tile(p,(samples,1)),z]),depth))
    return candidates,len(xy)
