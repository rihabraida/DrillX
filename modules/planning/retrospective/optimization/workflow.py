"""Team Hybrid GP + Greedy(width=1) + Branch-and-Bound; visualization/report adapter."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
from scipy.spatial import Delaunay
from threadpoolctl import threadpool_limits
from estimation.posterior import Posterior,LIMITS
from estimation.hybrid_study import fit
from optimization.phosphate import PhosphatePosterior
from optimization.combined import optimize
from estimation.drillgp import grade
from geological_model.blocks import load_data, latent, condition, export
def run(dataset,out,seconds=None,visualize=True):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    d,c=load_data(dataset)
    with threadpool_limits(limits=1):
        if dataset=='silver':model=Posterior(d)
        else:
            xx,yy,zz=np.meshgrid(np.linspace(d.X_M.min(),d.X_M.max(),10),np.linspace(d.Y_M.min(),d.Y_M.max(),6),np.linspace(d.Z_M.min(),d.Z_M.max(),12),indexing='ij')
            g=pd.DataFrame(dict(X_M=xx.ravel(),Y_M=yy.ravel(),Z_M=zz.ravel()))
            g=g[Delaunay(c[['X_M','Y_M']].to_numpy()).find_simplex(g[['X_M','Y_M']].to_numpy())>=0].reset_index(drop=True)
            model=PhosphatePosterior(d,g)
        print('Original team Hybrid:',model.gp.kernel_,flush=True)
        result=optimize(model,width=1,seconds=seconds)
        result.update(dataset=dataset,initial_count=len(model.root.holes),algorithm='Greedy + Branch-and-Bound (team, width=1)',metres_saved=float(c[c.HOLE_ID.isin(result['removed'])].TOTAL_DEPTH_M.sum()),grid_points=len(model.grid))
        result['scope']='Fixed fitted latent-log reference on the team grid; no claim of true deposit accuracy.'
        result['kernel']=str(model.gp.kernel_)
        (out/'selection.json').write_text(json.dumps(result,indent=2))
        if result['certified']:(out/'certificate.json').write_text(json.dumps(result,indent=2))
        elif (out/'certificate.json').exists():(out/'certificate.json').unlink()
        keep=result['retained']
        r=d[d.HOLE_ID.isin(keep)]
        refit,rm=fit(r,'Hybrid')
        t=model.grid[['X_M','Y_M','Z_M']].to_numpy()
        mu,v=latent(refit,rm,t)
        m=model.metrics(mu,v)
        checks={k:bool(m[k]<=v) for k,v in LIMITS.items()}
        (out/'refit_check.json').write_text(json.dumps(dict(metrics=m,limits=LIMITS,passed=all(checks.values()),checks=checks,note='Independent refit; not included in fixed-reference optimality certificate.'),indent=2))
        fm,fv=model.direct(tuple(keep))
        model.grid.assign(reference_grade=grade(model.root.mu,model.root.variance),fixed_reduced_grade=grade(fm,fv),refit_grade=grade(mu,v)).to_csv(out/'grid_predictions.csv',index=False)
        pd.DataFrame({'HOLE_ID':result['retained']+result['removed'],'status':['retained']*len(result['retained'])+['removed']*len(result['removed'])}).to_csv(out/'selected_holes.csv',index=False)
        print(json.dumps({k:result[k] for k in ['initial_count','minimum_n','certified','timed_out','metres_saved','metrics']},indent=2),flush=True)
        print('Independent refit passes all constraints:',all(checks.values()),flush=True)
        if visualize:
            make_voxels(dataset,d,c,result,out.parent/'voxels',model.gp,refit,rm)
    return result
def make_voxels(dataset,d,c,selection,out,gp=None,refit=None,rm=None):
    from geological_model.views import generate
    full=d[d.HOLE_ID.isin(selection['retained']+selection['removed'])]
    reduced=full[full.HOLE_ID.isin(selection['retained'])]
    if gp is None:gp,mean=fit(full,'Hybrid')
    else:mean=lambda X:np.full(len(X),np.log(10.))
    fixed,_=condition(reduced,gp,mean)
    if refit is None:refit,rm=fit(reduced,'Hybrid')
    meta=dict(dataset=dataset,mode='retrospective',known=sorted(full.HOLE_ID.unique()),retained=selection['retained'],certified=selection['certified'],model='Original team Hybrid GP',warning='Historical log-BPL model with globally aligned layer coordinates; map preservation only.' if dataset=='phosphate' else 'Certificate applies to original optimization grid, not the finer display voxels.')
    export(dataset,d,c,full,[('reference',gp,mean,full),('fixed',fixed,mean,reduced),('refitted',refit,rm,reduced)],out,meta)
    generate(dataset,Path(out)/'blocks.csv',Path(out)/'views',html_only=True)
