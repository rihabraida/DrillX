"""DrillX Challenge 2. Run python -m optimization.run --help."""
import argparse,json
from pathlib import Path
from time import perf_counter
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
from estimation.gp import COLS,NAMES,grade,condition
from .candidates import load,fit_gp,grid,historical_candidates,uniform_candidates,in_hull
from .design import Design,select_batch

METHODS=['random','farthest','maxvar','ivr','mi','beam']

def save(path,obj):
    path.write_text(json.dumps(obj,indent=2,allow_nan=False))

def predictive(gp,mean,test):
    x=test[COLS].to_numpy(float)
    mu,std=gp.predict(x,return_std=True); mu+=mean(x)
    actual=test.AG_GT.to_numpy(); pred=grade(mu,std**2)
    lo=np.exp(mu-1.95996398454*std); hi=np.exp(mu+1.95996398454*std)
    return dict(rmse=float(np.sqrt(np.mean((pred-actual)**2))),mae=float(np.mean(abs(pred-actual))),coverage=float(np.mean((actual>=lo)&(actual<=hi))),interval_width=float(np.mean(hi-lo)))

def latent_predict(gp,mean,t):
    from .design import whiten
    k=gp.kernel_.k1; w=whiten(gp.L_,k(gp.X_train_,t))
    v=np.maximum(k.diag(t)-np.sum(w*w,axis=0),0)
    mu=mean(t)+k(t,gp.X_train_)@gp.alpha_
    return grade(mu,v),v

def historical_grid(d,c):
    x,y=c.X_M,c.Y_M; z=d.Z_M
    t=grid(x.min(),x.max(),y.min(),y.max(),z.min(),z.max(),8,6,6)
    return t[in_hull(t[:,:2],c[['X_M','Y_M']].to_numpy())]

def simulate(a,d,c):
    if d.FOLD.isna().any(): raise ValueError('Historical simulation needs whole-hole folds')
    if not (d.groupby('HOLE_ID').FOLD.nunique()==1).all(): raise ValueError('Fold leakage')
    test=d[d.FOLD==a.fold]; pool=d[d.FOLD!=a.fold]
    if test.empty: raise ValueError('Unknown fold')
    ids=sorted(pool.HOLE_ID.unique())
    if not 1<=a.initial<len(ids): raise ValueError('Invalid initial size')
    rng=np.random.default_rng(a.seed); initial=sorted(rng.choice(ids,a.initial,replace=False).tolist())
    hold=sorted(test.HOLE_ID.unique()); pc=c[c.HOLE_ID.isin(ids)]
    t=historical_grid(pool,pc) # geometries only; fixed across methods, no test grades
    save(a.out/'split.json',dict(initial=initial,test=hold,candidate_ids=sorted(set(ids)-set(initial)),fold=a.fold,seed=a.seed,model=a.model,batch_size=a.batch_size,max_additions=a.max_additions,rounds=a.rounds,grid_points=len(t),grid_scope='within non-test collars, historical known geometry',target='latent log-grade',update=a.update,min_gain=a.min_gain,relative_gain=a.relative_gain,elbow=a.elbow,target_reduction=a.target_reduction))
    all_rows=[]; selections=[]; audits=[]
    for method in a.methods:
        print('Simulation:',method,flush=True)
        rng=np.random.default_rng(a.seed); known=list(initial); spent=0.; base=None
        gp,mean=fit_gp(pool[pool.HOLE_ID.isin(known)],a.model)
        for rnd in range(a.rounds+1):
            _,v=latent_predict(gp,mean,t)
            if base is None: base=float(v.mean())
            row=dict(method=method,round=rnd,update=a.update,retained=len(known),added=len(known)-len(initial),metres_added=spent,refit_mean_variance=float(v.mean()),refit_reduction=1-float(v.mean())/base,**predictive(gp,mean,test),kernel=str(gp.kernel_))
            all_rows.append(row); pd.DataFrame(all_rows).to_csv(a.out/'simulation.csv',index=False)
            print(f'  round {rnd} known {len(known)} RMSE {row["rmse"]:.3f}',flush=True)
            if rnd==a.rounds:
                row['stop_reason']='round_limit';break
            if a.max_additions is not None and len(known)-len(initial)>=a.max_additions: row['stop_reason']='maximum_additions';break
            if a.target_reduction is not None and row['refit_reduction']>=a.target_reduction: row['stop_reason']='target_reached_after_refit';break
            candidates=historical_candidates(pool,pc,set(ids)-set(known))
            if not candidates: row['stop_reason']='pool_exhausted';break
            start=perf_counter(); design=Design(gp,t,candidates)
            batch_cap=min(a.batch_size,a.max_additions-(len(known)-len(initial))) if a.max_additions is not None else a.batch_size
            selected,rec,reason=select_batch(design,method,batch_cap,pc.loc[pc.HOLE_ID.isin(known),['X_M','Y_M']].to_numpy(),rng,min_spacing=a.min_spacing,min_gain=a.min_gain,target_reduction=(1-(1-a.target_reduction)*base/design.base_uncertainty) if a.target_reduction is not None else None,budget=a.budget-spent,per_metre=a.per_metre,beam_width=a.beam_width,relative_gain=a.relative_gain,elbow=a.elbow)
            row.update(selection_seconds=perf_counter()-start,stop_reason=reason,expected_round_end_variance=rec[-1]['remaining_mean_variance'] if rec else float(v.mean()),expected_round_mi_nats=rec[-1]['joint_mi_nats'] if rec else 0.)
            for x in rec: selections.append(dict(method=method,campaign=rnd+1,**x))
            pd.DataFrame(selections).to_csv(a.out/'selected_batches.csv',index=False)
            if not selected: break
            known.extend(candidates[i].id for i in selected); spent+=sum(candidates[i].depth_m for i in selected)
            expected=design.remaining_variance(selected)
            del design
            # Reveal assays only after selecting whole holes.
            training=pool[pool.HOLE_ID.isin(known)]
            gp,mean=condition(training,gp,mean) if a.update=='fixed' else fit_gp(training,a.model)
            _,actual=latent_predict(gp,mean,t)
            gap=float(np.max(np.abs(actual-expected)))
            increase=float(max(0.,np.max(actual-v)))
            tol=1e-8*max(1.,float(np.max(v)))
            if a.update=='fixed' and (gap>tol or increase>tol):
                raise ArithmeticError('Fixed-kernel covariance audit failed')
            audits.append(dict(method=method,campaign=rnd+1,before=float(v.mean()),expected=float(expected.mean()),actual=float(actual.mean()),max_abs_error=gap,max_increase=increase,targets=len(t)))
        pd.DataFrame(all_rows).to_csv(a.out/'simulation.csv',index=False)
    pd.DataFrame(selections,columns=['method','campaign','rank','hole','x_m','y_m','depth_m','virtual_samples','marginal_mi_nats','mi_per_m','marginal_ivr','joint_mi_nats','remaining_mean_variance','remaining_p95_variance','variance_reduction']).to_csv(a.out/'selected_batches.csv',index=False)
    pd.DataFrame(audits,columns=['method','campaign','before','expected','actual','max_abs_error','max_increase','targets']).to_csv(a.out/'variance_audit.csv',index=False)

def plan(a,d,c):
    start=perf_counter()
    if (a.origin_x is None)!=(a.origin_y is None): raise ValueError('Specify both origin coordinates')
    origin=(float(a.origin_x),float(a.origin_y)) if a.origin_x is not None else (float((c.X_M.min()+c.X_M.max()-a.side)/2),float((c.Y_M.min()+c.Y_M.max()-a.side)/2))
    if (a.z_min is None)!=(a.z_max is None): raise ValueError('Specify both flattened/absolute vertical bounds')
    zmin,zmax=(a.z_min,a.z_max) if a.z_min is not None else (float(d.Z_M.min()),float(d.Z_M.max()))
    depth=a.depth_m if a.depth_m is not None else float(c.TOTAL_DEPTH_M.median())
    xy=c[['X_M','Y_M']].to_numpy(float)
    t=grid(origin[0],origin[0]+a.side,origin[1],origin[1]+a.side,zmin,zmax,a.target_n,a.target_n,a.target_nz)
    if a.inside_hull: t=t[in_hull(t[:,:2],xy)]
    candidates,raw=uniform_candidates(c,origin,a.side,a.spacing,zmin,zmax,a.virtual_samples,depth,a.min_spacing,xy if a.inside_hull else None)
    if not candidates or not len(t): raise ValueError('No eligible candidate or target')
    if a.methods[0]=='beam' and len(candidates)>100: print('Warning: beam search over this grid may be expensive; use MI for initial planning.',flush=True)
    print(f'Plan: {raw} cells, {len(candidates)} candidates, {len(t)} targets, {a.virtual_samples} samples per candidate',flush=True)
    gp,mean=fit_gp(d,a.model); print('Fitted:',gp.kernel_,flush=True)
    design=Design(gp,t,candidates)
    chosen,rec,reason=select_batch(design,a.methods[0],a.batch_size,xy,np.random.default_rng(a.seed),min_spacing=a.min_spacing,min_gain=a.min_gain,target_reduction=a.target_reduction,budget=a.budget,per_metre=a.per_metre,beam_width=a.beam_width,relative_gain=a.relative_gain,elbow=a.elbow)
    initial_mean,initial_var=latent_predict(gp,mean,t); after=design.remaining_variance(chosen)
    columns=['rank','hole','x_m','y_m','depth_m','virtual_samples','marginal_mi_nats','mi_per_m','marginal_ivr','joint_mi_nats','remaining_mean_variance','remaining_p95_variance','variance_reduction']
    plan_df=pd.DataFrame(rec,columns=columns)
    plan_df['inside_existing_collar_hull']=[bool(in_hull(candidates[i].xy[None,:],xy)[0]) for i in chosen]
    plan_df.to_csv(a.out/'recommended_batch.csv',index=False)
    pd.DataFrame([dict(HOLE_ID=candidates[i].id,X_M=float(p[0]),Y_M=float(p[1]),MODEL_Z_M=float(p[2]),status='virtual_sample_no_grade') for i in chosen for p in candidates[i].points],columns=['HOLE_ID','X_M','Y_M','MODEL_Z_M','status']).to_csv(a.out/'recommended_trajectories.csv',index=False)
    pd.DataFrame([dict(hole=h.id,x_m=h.xy[0],y_m=h.xy[1],inside_existing_collar_hull=bool(v),selected=i in chosen) for i,(h,v) in enumerate(zip(candidates,in_hull(np.array([h.xy for h in candidates]),xy))) ]).to_csv(a.out/'candidates.csv',index=False)
    pd.DataFrame(t,columns=['X_M','Y_M','MODEL_Z_M']).assign(reference_mean_grade=initial_mean,reference_log_variance=initial_var,expected_log_variance_after_batch=after).to_csv(a.out/'prediction_grid.csv',index=False)
    c.to_csv(a.out/'existing_collars.csv',index=False)
    meta=dict(dataset=a.dataset,model=a.model,kernel=str(gp.kernel_),measured_holes=int(d.HOLE_ID.nunique()),valid_composites=len(d),origin=origin,side_m=a.side,spacing_m=a.spacing,raw_cells=raw,eligible_candidates=len(candidates),target_grid_points=len(t),virtual_samples_per_hole=a.virtual_samples,assumed_depth_m=depth,model_vertical_bounds=[zmin,zmax],vertical_coordinate='Z_FLAT_M' if a.dataset=='phosphate' else 'Z_M',chosen_holes=len(chosen),total_metres=sum(candidates[i].depth_m for i in chosen),joint_mi_nats=design.score_set(chosen),expected_variance_reduction=1-float(after.mean())/float(initial_var.mean()),reason=reason,certified_global_optimum=False,method=a.methods[0],min_gain=a.min_gain,relative_gain=a.relative_gain,elbow=a.elbow,target_reduction=a.target_reduction,min_spacing_m=a.min_spacing,per_metre=a.per_metre,budget_m=None if not np.isfinite(a.budget) else a.budget,elapsed_seconds=perf_counter()-start,target_ridge=1e-9,provisional_geometry=not(a.origin_x is not None and a.z_min is not None and a.depth_m is not None),warning='Virtual samples are a hypothetical standardized sampling design, not surveyed physical trajectories. No new grades are generated. Outside measured hull is extrapolation; no access/geology mask except optional collar hull. Expert approval required.')
    save(a.out/'plan.json',meta)
    print(json.dumps(meta,indent=2),flush=True)

def cv(a,d):
    if d.FOLD.isna().any() or not (d.groupby('HOLE_ID').FOLD.nunique()==1).all(): raise ValueError('Whole-hole folds required')
    folds=sorted(d.FOLD.unique()) if a.cv_all_folds else [a.fold]
    res=[]
    for fold in folds:
        train=d[d.FOLD!=fold]; test=d[d.FOLD==fold]
        for name in NAMES:
            gp,mean=fit_gp(train,name)
            res.append(dict(fold=int(fold),model=name,train_holes=train.HOLE_ID.nunique(),test_holes=test.HOLE_ID.nunique(),**predictive(gp,mean,test),kernel=str(gp.kernel_)))
            print(f'CV fold {fold} {name} RMSE {res[-1]["rmse"]:.3f}',flush=True)
            pd.DataFrame(res).to_csv(a.out/'estimation_cv.csv',index=False)
    pd.DataFrame(res).groupby('model')[['rmse','mae','coverage','interval_width']].mean().to_csv(a.out/'estimation_cv_summary.csv')
    save(a.out/'cv_scope.json',dict(folds=[int(f) for f in folds],aggregation='unweighted mean of fold metrics',selection='not used to tune independent simulation'))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode',choices=['simulate','plan','cv'],default='simulate')
    p.add_argument('--dataset',choices=['phosphate','silver'],default='silver')
    p.add_argument('--root',type=Path,default=Path('.')); p.add_argument('--composites',type=Path);p.add_argument('--collars',type=Path)
    p.add_argument('--out',type=Path);p.add_argument('--model',choices=NAMES,default='Hybrid')
    p.add_argument('--methods',nargs='+',choices=METHODS);p.add_argument('--batch-size',type=int,default=3);p.add_argument('--rounds',type=int,default=2);p.add_argument('--initial',type=int,default=10);p.add_argument('--max-additions',type=int,help='Historical total new-hole cap for matched batch-size comparisons');p.add_argument('--fold',type=int,default=1);p.add_argument('--seed',type=int,default=42);p.add_argument('--cv-all-folds',action='store_true')
    p.add_argument('--side',type=float,default=None);p.add_argument('--spacing',type=float,default=None);p.add_argument('--origin-x',type=float);p.add_argument('--origin-y',type=float); p.add_argument('--z-min',type=float);p.add_argument('--z-max',type=float);p.add_argument('--depth-m',type=float)
    p.add_argument('--virtual-samples',type=int,default=8);p.add_argument('--target-n',type=int,default=8);p.add_argument('--target-nz',type=int,default=6);p.add_argument('--inside-hull',action='store_true')
    p.add_argument('--min-spacing',type=float,default=0.);p.add_argument('--min-gain',type=float,default=0.);p.add_argument('--target-reduction',type=float);p.add_argument('--budget',type=float,default=float('inf'));p.add_argument('--per-metre',action='store_true');p.add_argument('--relative-gain',type=float,default=0.,help='Stop if marginal MI falls below this fraction of first best gain in batch');p.add_argument('--elbow',action='store_true',help='Optional normalized cumulative MI knee heuristic, within batch cap');p.add_argument('--beam-width',type=int,default=3);p.add_argument('--threads',type=int,default=1)
    p.add_argument('--update',choices=['fixed','refit'],default='fixed',help='Keep initial fitted kernel or reoptimize after each revealed batch')
    a=p.parse_args()
    a.side=a.side if a.side is not None else (1000. if a.dataset=='silver' else 4000.)
    a.spacing=a.spacing if a.spacing is not None else (100. if a.dataset=='silver' else 200.)
    if min(a.threads,a.batch_size,a.beam_width,a.virtual_samples,a.target_n,a.target_nz)<1 or a.min_gain<0 or not 0<=a.relative_gain<=1 or a.min_spacing<0 or a.rounds<0 or (a.max_additions is not None and a.max_additions<0) or a.side<=0 or a.spacing<=0 or a.budget<0 or (a.target_reduction is not None and not 0<a.target_reduction<=1):p.error('Invalid numeric configuration')
    a.methods=a.methods or ['mi']
    if a.mode=='plan' and len(a.methods)!=1:p.error('Plan accepts one method per run')
    a.out=a.out or Path('results')/a.dataset/a.mode;a.out.mkdir(parents=True,exist_ok=True)
    with threadpool_limits(limits=a.threads):
        d,c=load(a.dataset,a.root,a.composites,a.collars,need_folds=a.mode!='plan')
        print(f'{a.dataset}: {d.HOLE_ID.nunique()} holes, {len(d)} valid composites',flush=True)
        if a.mode=='plan':plan(a,d,c)
        elif a.mode=='cv':cv(a,d)
        else:simulate(a,d,c)
if __name__=='__main__':main()
