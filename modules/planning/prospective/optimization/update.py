"""Append newly measured whole holes without modifying input data (phosphate or silver)."""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd

def read(path,sheet=None):
    return pd.read_excel(path,sheet_name=sheet or 0) if str(path).lower().endswith('.xlsx') else pd.read_csv(path)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dataset',choices=['phosphate','silver'],default='silver')
    p.add_argument('--composites',type=Path,required=True);p.add_argument('--collars',type=Path,required=True)
    p.add_argument('--new-composites',type=Path,required=True);p.add_argument('--new-collars',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    d,n=read(a.composites,'Composites'),read(a.new_composites,'Composites')
    c,nc=read(a.collars,'Collars'),read(a.new_collars,'Collars')
    grade='BPL' if a.dataset=='phosphate' else 'AG_GT'; z='Z_FLAT_M' if a.dataset=='phosphate' else 'Z_M'
    required=['HOLE_ID','FROM_M','X_M','Y_M',z,grade]; collars=['HOLE_ID','X_M','Y_M','TOTAL_DEPTH_M']
    for frame,cols in [(d,required),(n,required),(c,collars),(nc,collars)]:
        if not set(cols)<=set(frame):raise ValueError(f'Missing columns: {set(cols)-set(frame)}')
    if n.empty or nc.empty:raise ValueError('New data must contain measured holes')
    if set(n.HOLE_ID)!=set(nc.HOLE_ID) or set(n.HOLE_ID)&set(c.HOLE_ID) or nc.HOLE_ID.duplicated().any():raise ValueError('New hole IDs must be unique, match new collars, and not already exist')
    if not np.isfinite(n[[grade,'FROM_M','X_M','Y_M',z]].to_numpy(float)).all() or (n[grade]<=0).any():raise ValueError('Only real, finite, positive measured grades and coordinates may be appended')
    if not np.isfinite(nc[['X_M','Y_M','TOTAL_DEPTH_M']].to_numpy(float)).all() or (nc.TOTAL_DEPTH_M<=0).any():raise ValueError('Invalid new collar geometry')
    combined=pd.concat([d,n],ignore_index=True); cc=pd.concat([c,nc],ignore_index=True)
    if 'COMP_ID' in combined and combined.COMP_ID.dropna().duplicated().any():raise ValueError('Duplicate composite IDs')
    a.out.mkdir(parents=True,exist_ok=True)
    targets=[a.out/'composites.csv',a.out/'collars.csv']
    if any(t.exists() for t in targets):raise FileExistsError('Use a new campaign output directory')
    combined.to_csv(targets[0],index=False);cc.to_csv(targets[1],index=False)
    print(f'Added {len(nc)} measured holes and {len(n)} composites; plan using --composites {targets[0]} --collars {targets[1]}')
if __name__=='__main__':main()
