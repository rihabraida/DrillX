"""Compare prospective acquisition paths with the archived 20-hole silver certificate.

Acquisition fits on initial grades only; replay evaluation uses the archived
full-campaign kernel, never passed to the selector. All 20 holes are candidates;
there is no predictive holdout in this preservation-only experiment.
"""
import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter
import numpy as np
import pandas as pd
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import ConstantKernel, RBF, Matern, WhiteKernel
from threadpoolctl import threadpool_limits
from estimation.gp import COLS, fit, condition
from estimation.posterior import Posterior, LIMITS
from estimation.drillgp import make_grid
from optimization.candidates import historical_candidates
from optimization.design import Design, select_batch
from optimization.run import latent_predict

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / 'benchmarks/reference_silver'
DATA = ROOT / 'data/silver'
METHODS = ('ivr', 'mi')

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def passes(metrics):
    return all(metrics[k] <= limit for k, limit in LIMITS.items())

def reference_model(d):
    settings = json.loads((ARCHIVE/'settings.json').read_text())
    cert = json.loads((ARCHIVE/'certificate.json').read_text())
    assert settings['tolerances'] == cert['limits'] == LIMITS
    assert cert['certified'] and cert['minimum_n'] == 15
    assert digest(DATA/'composites_ag.csv') == '49d6b86803071e728fe32390411714191a8b63e04fee35b1fc53e26e9c6e2f14'
    rows = d.sort_values(['HOLE_ID','FROM_M'])
    k = ConstantKernel(1)*RBF([300,300,20]) + ConstantKernel(1)*Matern([300,300,20],nu=1.5) + WhiteKernel(.003)
    k = k.clone_with_theta(np.array(settings['log_theta']))
    def mean(x): return np.full(len(x), np.log(10.))
    x = rows[COLS].to_numpy()
    gp = GaussianProcessRegressor(kernel=k, optimizer=None).fit(x,np.log(rows.AG_GT.to_numpy())-mean(x))
    ref = Posterior(d, reference=(gp,mean))
    measured = ref.metrics(*ref.direct(tuple(cert['retained'])))
    np.testing.assert_allclose([measured[k] for k in LIMITS],[cert['metrics'][k] for k in LIMITS],rtol=2e-7,atol=2e-9)
    assert passes(measured)
    return ref,cert

def choose(gp, targets, geometry, collars, known, method, rng):
    """No unrevealed assays, archived GP or evaluator metrics enter this function."""
    candidates = historical_candidates(geometry, collars, set(geometry.HOLE_ID)-set(known))
    design = Design(gp,targets,candidates)
    selected, records, _ = select_batch(design,method,1,
        collars.loc[collars.HOLE_ID.isin(known),['X_M','Y_M']].to_numpy(),rng)
    if len(selected)!=1: raise RuntimeError('Expected one additional borehole')
    return candidates[selected[0]].id, records[0]

def replay(d,c,targets,initial,method,seed,initial_gp,mean):
    # Deliberately build the complete path before retrospective scoring.
    ids = sorted(d.HOLE_ID.unique())
    geometry = d[['HOLE_ID',*COLS]].copy()
    known = list(initial)
    gp = initial_gp
    base = float(latent_predict(gp,mean,targets)[1].mean())
    rng = np.random.default_rng(seed)
    seconds = 0.
    rows = []
    added = ''
    gain = {}
    while True:
        variance = float(latent_predict(gp,mean,targets)[1].mean())
        rows.append(dict(seed=seed,method=method,initial=' '.join(initial),
            retained=len(known),added=len(known)-len(initial),selected_hole=added,
            holes=' '.join(sorted(known)),drilling_m=float(c.loc[c.HOLE_ID.isin(known),'TOTAL_DEPTH_M'].sum()),
            acquisition_variance_reduction=1-variance/base,
            cumulative_selection_seconds=seconds,**gain))
        if len(known)==len(ids): break
        start=perf_counter()
        added,record = choose(gp,targets,geometry,c,known,method,rng)
        seconds+=perf_counter()-start
        gain={k:record[k] for k in ('marginal_mi_nats','marginal_ivr')}
        assert added not in known
        known.append(added)
        gp,mean=condition(d[d.HOLE_ID.isin(known)],gp,mean)
    return rows

def report(out, runs, trajectories, cert):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False})
    colors={'ivr':'#187ca0','mi':'#d27837'}
    fig,ax=plt.subplots(1,2,figsize=(11,4.6),layout='constrained')
    counts=sorted(runs.first_passing_holes.unique())
    x=np.arange(len(counts))
    for offset,method in zip((-.19,.19),METHODS):
        g=runs[runs.method==method].first_passing_holes.value_counts()
        bars=ax[0].bar(x+offset,[g.get(n,0) for n in counts],width=.36,label=method.upper(),color=colors[method])
        ax[0].bar_label(bars,fmt='%d',padding=2)
    ax[0].set_xticks(x,counts);ax[0].set_xlabel('First passing borehole count')
    ax[0].set_ylabel('Number of initial sets'); ax[0].legend()
    ax[0].set_title('All six preservation constraints')
    for method in METHODS:
        g=trajectories[trajectories.method==method].groupby('retained').passes.mean()
        ax[1].plot(g.index,g.values*100,marker='o',label=method.upper(),color=colors[method])
    ax[1].axvline(cert['minimum_n'],ls='--',color='black',label='Certified minimum: 15')
    ax[1].set(xlabel='Boreholes acquired',ylabel='Passing initial sets (%)',ylim=(-4,104),title='Preservation success by campaign size')
    ax[1].legend(loc='upper left');fig.suptitle('Silver | Historical replay on the certified reference grid',fontweight='bold')
    fig.savefig(out/'comparison.png',dpi=180);plt.close(fig)
    fig,ax=plt.subplots(2,3,figsize=(12,7),layout='constrained')
    names={'L':'Mean KL','mean_grade_change':'Mean grade change','E_S':'Map NRMSE','variance_ratio':'Mean variance ratio','local_p95':'Local P95 variance ratio','local_max':'Maximum local variance ratio'}
    for a,(k,limit) in zip(ax.flat,LIMITS.items()):
        for method in METHODS:
            g=trajectories[trajectories.method==method].groupby('retained')[k]
            m=g.median()/limit
            a.plot(m.index,m,marker='.',color=colors[method],label=method.upper())
            a.fill_between(m.index,g.min()/limit,g.max()/limit,color=colors[method],alpha=.10)
        a.axhline(1,color='black',ls='--',lw=1)
        a.axvline(15,color='gray',ls=':',lw=1)
        a.set_title(names[k]);a.set_xlabel('Boreholes');a.set_ylabel('Metric / threshold');a.set_yscale('symlog',linthresh=1)
    ax.flat[0].legend();fig.suptitle('Median and range across initial sets | ≤ 1 passes',fontweight='bold')
    fig.savefig(out/'preservation_curves.png',dpi=180);plt.close(fig)

def run(out, seeds, initial_n):
    out.mkdir(parents=True,exist_ok=True)
    d=pd.read_csv(DATA/'composites_ag.csv').sort_values(['HOLE_ID','FROM_M'])
    c=pd.read_csv(DATA/'collars.csv')
    ids=sorted(d.HOLE_ID.unique())
    if not 1<=initial_n<len(ids): raise ValueError('Invalid initial count')
    targets=make_grid()[COLS].to_numpy()
    ref,cert=reference_model(d)
    trajectories=[];runs=[]
    for seed in seeds:
        initial=sorted(np.random.default_rng(seed).choice(ids,initial_n,replace=False).tolist())
        gp,mean=fit(d[d.HOLE_ID.isin(initial)],'Hybrid')
        for method in METHODS:
            path=replay(d,c,targets,initial,method,seed,gp,mean)
            for row in path:
                metrics=ref.metrics(*ref.direct(tuple(row['holes'].split())))
                p=passes(metrics)
                if p and row['retained']<cert['minimum_n']: raise AssertionError('Contradicts archived certificate')
                row.update(metrics,passes=p,worst_normalized_constraint=max(metrics[k]/v for k,v in LIMITS.items()),
                           failed_constraints=' '.join(k for k,v in LIMITS.items() if metrics[k]>v))
            assert path[-1]['passes']
            first=next(r for r in path if r['passes'])
            old=next((r for r in path if r['acquisition_variance_reduction']>=.8),None)
            runs.append(dict(seed=seed,method=method,initial=' '.join(initial),first_passing_holes=first['retained'],
                optimality_gap=first['retained']-cert['minimum_n'],matches_optimum=first['retained']==cert['minimum_n'],
                total_drilling_m=first['drilling_m'],added_drilling_m=first['drilling_m']-path[0]['drilling_m'],
                excess_metres=first['drilling_m']-(float(c.TOTAL_DEPTH_M.sum())-cert['metres_saved']),
                first_passing_subset=first['holes'],selection_seconds=first['cumulative_selection_seconds'],
                initial_kernel=str(gp.kernel_),uncertainty80_holes=old['retained'] if old else None,
                uncertainty80_passes_reference=old['passes'] if old else None,
                **{k:first[k] for k in LIMITS}))
            trajectories.extend(path)
            print(f'{seed} {method}: first preservation pass {first["retained"]} holes; 80% reduction {old["retained"] if old else "not reached"}',flush=True)
    t=pd.DataFrame(trajectories);r=pd.DataFrame(runs)
    t.to_csv(out/'trajectories.csv',index=False);r.to_csv(out/'runs.csv',index=False)
    summary=r.groupby('method').agg(runs=('seed','count'),minimum=('first_passing_holes','min'),median=('first_passing_holes','median'),
        maximum=('first_passing_holes','max'),mean=('first_passing_holes','mean'),matches_15=('matches_optimum','sum'),
        mean_gap=('optimality_gap','mean'),mean_metres=('total_drilling_m','mean'),mean_added_metres=('added_drilling_m','mean'),
        mean_selection_seconds=('selection_seconds','mean')).reset_index()
    summary.to_csv(out/'summary.csv',index=False)
    (out/'settings.json').write_text(json.dumps(dict(seeds=seeds,initial_n=initial_n,methods=list(METHODS),limits=LIMITS,
        reference_grid_points=len(targets),reference_log_theta=ref.gp.kernel_.theta.tolist(),certified_minimum=15,
        scope='Historical preservation only: all 20 holes are available candidates, no independent held-out test.',
        acquisition='Initial-only fitted kernel; fixed conditioning, geometry-only candidates; no evaluator feedback, full path recorded.',
        evaluation='Archived 20-hole kernel applied to each acquired subset; first pass identified retrospectively.',
        timing='Cumulative acquisition scoring time only; excludes initial fitting, conditioning, evaluation and plotting.',
        uncertainty80='Acquisition variance relative to initial GP, on common grid and all-20 pool; not identical to the separate held-out simulation.'),indent=2))
    report(out,r,t,cert)
    print(summary.to_string(index=False),flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--seeds',nargs='+',type=int,default=list(range(42,52)))
    p.add_argument('--initial',type=int,default=5)
    p.add_argument('--out',type=Path,default=ROOT/'benchmarks/historical_silver')
    a=p.parse_args()
    if len(set(a.seeds))!=len(a.seeds): p.error('Seeds must be unique')
    with threadpool_limits(limits=1): run(a.out,a.seeds,a.initial)
if __name__=='__main__':main()
