"""Nested grouped CV on the current silver site. Pairs remain in the same fold."""
import os
for x in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'): os.environ[x]='1'
import argparse,json,time,itertools
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,as_completed
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
from drillgp import make_folds,close_pairs
from .models import configurations,config_id,GP_FAMILIES,estimate_set

CONFIGS={config_id(c):c for c in configurations()}
FAMILIES=list(dict.fromkeys(c['family'] for c in CONFIGS.values()))
KEYS={f:[k for k,c in CONFIGS.items() if c['family']==f] for f in FAMILIES}

def folds_for(collars,seed,folder):
    if seed==2026: return make_folds(collars,folder)[0]
    pairs=[p[:2] for p in close_pairs(collars)]
    paired=set(itertools.chain.from_iterable(pairs))
    iso=np.random.default_rng(seed).permutation(sorted(set(collars.HOLE_ID)-paired))
    return {i+1:sorted([*p,*iso[2*i:2*i+2]]) for i,p in enumerate(pairs)}

def check_folds(folds,d,collars):
    assert sorted(itertools.chain.from_iterable(folds.values()))==sorted(d.HOLE_ID.unique())
    group={h:k for k,hs in folds.items() for h in hs}
    assert all(group[a]==group[b] for a,b,_ in close_pairs(collars))

def fit_task(d,train):
    with threadpool_limits(limits=1):
        mask=d.HOLE_ID.isin(train)
        rows,info=estimate_set(d[mask],d[~mask])
        return rows,info,np.flatnonzero(~mask)

def metrics(actual,p,mu=None,v=None):
    actual=np.asarray(actual); p=np.asarray(p); e=p-actual
    rmse=float(np.sqrt(np.mean(e**2)))
    m=dict(RMSE=rmse,MAE=float(np.mean(abs(e))),NRMSE=rmse/actual.mean(),
           R2=float(1-np.sum(e**2)/max(np.sum((actual-actual.mean())**2),1e-12)),
           bias=float(e.mean()),coverage=np.nan,width=np.nan,log_NLL=np.nan)
    if mu is not None and v is not None and np.isfinite(mu).all() and np.isfinite(v).all():
        sd=np.sqrt(v); lo=np.exp(mu-1.96*sd); hi=np.exp(mu+1.96*sd)
        m.update(coverage=float(np.mean((actual>=lo)&(actual<=hi))),width=float(np.mean(hi-lo)),
                 log_NLL=float(np.mean(.5*(np.log(2*np.pi*v)+(np.log(actual)-mu)**2/v))))
    return m

def score_frame(frame):
    return metrics(frame.actual,frame.predicted,frame.mu.to_numpy(),frame.variance.to_numpy())

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data',type=Path,default=Path('data/silver'))
    p.add_argument('--out',type=Path,default=Path('results/silver/estimation'))
    p.add_argument('--workers',type=int,default=4)
    p.add_argument('--seeds',type=int,nargs='+',default=[2026,2027])
    a=p.parse_args(); a.out.mkdir(parents=True,exist_ok=True)
    d=pd.read_csv(a.data/'composites_ag.csv').sort_values(['HOLE_ID','FROM_M']).reset_index(drop=True)
    collars=pd.read_csv(a.data/'collars.csv'); all_holes=set(d.HOLE_ID)
    folds={seed:folds_for(collars,seed,a.data) for seed in a.seeds}
    for f in folds.values(): check_folds(f,d,collars)
    def training(*exclude): return tuple(sorted(all_holes-set(itertools.chain.from_iterable(exclude))))
    required=set()
    for f in folds.values():
        for i,held in f.items():
            required.add(training(held))
            required.update(training(held,other) for j,other in f.items() if j!=i)
    print(f'{len(required)} unique training sets; {len(CONFIGS)} configs; {len(FAMILIES)} families',flush=True)
    cache={}; fitlog=[]; start=time.perf_counter()
    with ProcessPoolExecutor(max_workers=a.workers) as ex:
        jobs={ex.submit(fit_task,d,t):t for t in sorted(required)}
        for fut in as_completed(jobs):
            t=jobs[fut]; rows,info,idx=fut.result()
            cache[t]=(rows,idx)
            for k,detail in info.items():
                fitlog.append(dict(train=' '.join(t),config=k,**detail))
            print(f'Fit {len(cache)}/{len(required)}: {len(t)} holes, {len(rows)} success',flush=True)
    pd.DataFrame(fitlog).to_csv(a.out/'fit_diagnostics.csv',index=False)
    def predictions(t,held,k):
        rows,ix=cache[t]
        if k not in rows: return None
        select=d.iloc[ix].HOLE_ID.isin(held).to_numpy(); ids=ix[select]
        pr,mu,v=rows[k]
        return pd.DataFrame(dict(hole=d.iloc[ids].HOLE_ID.to_numpy(),depth=d.iloc[ids].DEPTH_M.to_numpy(),
                                 actual=d.iloc[ids].AG_GT.to_numpy(),predicted=pr[select],
                                 mu=np.nan if mu is None else mu[select],variance=np.nan if v is None else v[select]))
    records=[]; tuning=[]; selected=[]; raw_outer={}
    for seed,f in folds.items():
        for i,held in f.items():
            outer_t=training(held)
            stats={}
            for k in CONFIGS:
                frames=[predictions(training(held,other),other,k) for j,other in f.items() if j!=i]
                if any(v is None for v in frames): continue
                stats[k]=score_frame(pd.concat(frames,ignore_index=True))
                tuning.append(dict(seed=seed,fold=i,config=k,**stats[k]))
                raw=predictions(outer_t,held,k)
                if raw is not None: raw_outer.setdefault(k,[]).append(raw)
            best={}
            for family in FAMILIES:
                eligible=[k for k in KEYS[family] if k in stats and predictions(outer_t,held,k) is not None]
                if not eligible: raise RuntimeError(f'No successful candidate for {family} at {seed}/{i}')
                # Only RMSE picks each family's configuration; interval eligibility applies to final selection.
                best[family]=min(eligible,key=lambda k:(stats[k]['RMSE'],k))
            gp_candidates=[k for k in stats if CONFIGS[k]['family'] in GP_FAMILIES and stats[k]['coverage']>=.90
                           and predictions(outer_t,held,k) is not None]
            fallback=not gp_candidates
            if fallback: gp_candidates=[best['Original Hybrid']]
            best['Nested GP selector']=min(gp_candidates,key=lambda k:(stats[k]['RMSE'],k))
            best['Nested point selector']=min(best.values(),key=lambda k:(stats[k]['RMSE'],k))
            for family,k in best.items():
                pred=predictions(outer_t,held,k).assign(seed=seed,fold=i,model=family,config=k)
                records.append(pred)
                selected.append(dict(seed=seed,fold=i,model=family,config=k,inner_RMSE=stats[k]['RMSE'],
                                     inner_coverage=stats[k]['coverage'],fallback=fallback if family=='Nested GP selector' else False))
            print(f'CV {seed}/{i}: GP selector {CONFIGS[best["Nested GP selector"]]["family"]}; point selector {CONFIGS[best["Nested point selector"]]["family"]}',flush=True)
    allp=pd.concat(records,ignore_index=True)
    allp['lower']=np.exp(allp.mu-1.96*np.sqrt(allp.variance))
    allp['upper']=np.exp(allp.mu+1.96*np.sqrt(allp.variance))
    allp.to_csv(a.out/'outer_predictions.csv',index=False)
    pd.DataFrame(tuning).to_csv(a.out/'inner_trials.csv',index=False)
    pd.DataFrame(selected).to_csv(a.out/'selected_configs.csv',index=False)
    summary=pd.DataFrame([dict(model=name,**score_frame(g)) for name,g in allp.groupby('model')]).sort_values('RMSE')
    summary.to_csv(a.out/'comparison.csv',index=False)
    def grouped(keys):
        return pd.DataFrame([dict(zip(keys,key),**score_frame(g)) for key,g in allp.groupby(keys)])
    byfold=grouped(['seed','fold','model']); byfold.to_csv(a.out/'fold_metrics.csv',index=False)
    grouped(['seed','hole','model']).to_csv(a.out/'hole_metrics.csv',index=False)
    grouped(['seed','model']).to_csv(a.out/'partition_metrics.csv',index=False)
    # Final config from all outer training/test fits, for deployment ONLY (not an independent score).
    full_cv=[]
    for k,frames in raw_outer.items():
        if len(frames)==sum(len(f) for f in folds.values()): full_cv.append(dict(config=k,family=CONFIGS[k]['family'],**score_frame(pd.concat(frames))))
    fullcv=pd.DataFrame(full_cv); fullcv.to_csv(a.out/'deployment_config_cv.csv',index=False)
    eligible=summary[summary.model.isin(GP_FAMILIES)&(summary.coverage>=.90)]
    baseline=summary.set_index('model').loc['Original Hybrid']
    winner='Original Hybrid'; reasons=[]
    if len(eligible):
        candidate=eligible.iloc[0]
        paired=byfold.pivot(index=['seed','fold'],columns='model',values='RMSE')
        wins=int((paired[candidate.model]<paired['Original Hybrid']).sum())
        gain=1-candidate.RMSE/baseline.RMSE
        if candidate.model!='Original Hybrid' and gain>=.05 and wins>=len(paired)/2:
            winner=candidate.model
            reasons.append(f'{gain:.1%} pooled improvement, {wins}/{len(paired)} fold wins, coverage >=90%.')
        elif baseline.coverage<.90 and candidate.model!='Original Hybrid':
            winner=candidate.model; reasons.append('Baseline coverage <90%; selected best calibrated GP.')
        else: reasons.append('No eligible GP demonstrated >=5% RMSE improvement and at least half fold wins over Original Hybrid.')
    else: reasons.append('No GP reached 90% coverage; retained incumbent provisionally; calibration unresolved.')
    fc=fullcv[fullcv.family==winner].sort_values('RMSE').iloc[0]
    point=summary[summary.model.isin(FAMILIES)].iloc[0]
    decision=dict(winner=winner,config=json.loads(fc.config),reason=' '.join(reasons),
                  point_winner=point.model,point_rmse=point.RMSE,
                  reference_rmse=float(baseline.RMSE),
                  winner_rmse=float(summary.set_index('model').loc[winner,'RMSE']),
                  selection_rule='GP family coverage >=90%; challenger >=5% pooled RMSE improvement and >=half fold wins; incumbent retained if not, except undercoverage fallback. Deployment config chosen on full CV. No external test.',
                  seeds=a.seeds,folds=folds,seconds=time.perf_counter()-start,
                  caveat='Repeated partitions on same 20 boreholes are correlated. Chosen model and tuning are exploratory; nested selector estimates selection process, not independent final model performance.')
    (a.out/'decision.json').write_text(json.dumps(decision,indent=2,default=str))
    from .plots import render
    render(a.out)
    print(summary.to_string(index=False)); print(json.dumps(decision,indent=2,default=str))
if __name__=='__main__': main()
