"""Run serial, paired direct/fast searches on one fixed Hybrid GP."""
import argparse
import json
import platform
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd
import scipy
import sklearn
from threadpoolctl import threadpool_info, threadpool_limits

from estimation.drillgp import SETTINGS, grade
from estimation.posterior import LIMITS, Posterior
from optimization.search import Search


def run(data, out, repeats):
    out.mkdir(parents=True, exist_ok=True)
    composites = pd.read_csv(data/'composites_ag.csv')
    collars = pd.read_csv(data/'collars.csv')
    start = perf_counter()
    model = Posterior(composites)
    setup = perf_counter()-start
    full = model.root.holes
    depth = collars.set_index('HOLE_ID').TOTAL_DEPTH_M.to_dict()
    ref = model.grid.assign(log_mean=model.root.mu, latent_log_variance=model.root.variance,
                            mean_grade_gt=model.model.g)
    ref.to_csv(out/'reference.csv',index=False)
    metadata = dict(tolerances=LIMITS, sources=['drillgp.TOL','hybrid_study.main local variance bounds'],
                    objective='L', full_kernel=str(model.gp.kernel_), log_theta=model.gp.kernel_.theta.tolist(),
                    common_setup_seconds=setup, repeats=repeats, widths=[2,5,10,20],
                    python=platform.python_version(), numpy=np.__version__, scipy=scipy.__version__,
                    sklearn=sklearn.__version__, blas=threadpool_info())
    timings, summaries, scores, levels, pairs = [], [], [], [], []
    def execute(name, rep, action):
        start = perf_counter()
        search = Search(model)
        result = action(search)
        elapsed = perf_counter()-start
        timings.append(dict(method=name, repetition=rep, seconds=elapsed, evaluations=len(search.scores)))
        if rep==0:
            retained = set(search.frontiers)
            for s,m in search.scores.items():
                scores.append(dict(method=name, n=len(s), retained=' '.join(s), kept=s in retained,
                                   passes=search.acceptable(s), **m))
            for n in sorted({len(s) for s in search.scores}):
                choices = [s for s in search.scores if len(s)==n]
                best = min(choices,key=search.order)
                levels.append(dict(method=name,n=n,evaluations=len(choices),best=' '.join(best),
                                   passing=sum(search.acceptable(s) for s in choices),**search.scores[best]))
            best = min((s for s in search.scores if search.acceptable(s)),key=lambda s:(len(s),search.order(s)))
            removed = sorted(set(full)-set(best))
            summaries.append(dict(method=name, minimum_n=len(best), retained=' '.join(best),
                                  removed=' '.join(removed), metres_saved=sum(depth[h] for h in removed),
                                  evaluations=len(search.scores),**search.scores[best]))
        print(name, rep+1, len(search.scores), f'{elapsed:.3f}s', flush=True)
        return search, result

    for width in [1,2,5,10,20]:
        label = 'greedy' if width==1 else f'beam_{width}'
        for rep in range(repeats):
            outputs = {}
            for fast in ([False, True] if rep%2==0 else [True, False]):
                name = f"{label}_{'fast' if fast else 'direct'}"
                outputs[fast], _ = execute(name,rep,lambda s:s.beam(width,fast))
            direct, fast = outputs[False], outputs[True]
            if direct.frontiers!=fast.frontiers or direct.scores.keys()!=fast.scores.keys():
                raise AssertionError(f'Different search trajectories for {label}')
            keys = list(direct.scores[full])
            a,b = (np.array([[s.scores[h][k] for k in keys] for h in direct.scores]) for s in [direct,fast])
            np.testing.assert_allclose(a,b,rtol=2e-8,atol=2e-10)
            pairs.append(dict(method=label, repetition=rep, width=width, identical_frontiers=True,
                              unique_subsets=len(a), **{'max_abs_'+k:x for k,x in zip(keys,np.max(abs(a-b),axis=0))}))
    execute('greedy_swap',0,lambda s:s.swap_greedy())
    execute('farthest_first',0,lambda s:s.geometric(collars))
    lo,hi = SETTINGS['random_baseline_seeds']
    for seed in range(lo,hi+1):
        execute(f'random_{seed}',0,lambda s:s.random(seed))
    sizes = [1,2,17,18,19]
    execute('exhaustive',0,lambda s:s.exhaustive(sizes))
    check, pruned = execute('variance_certificate',0,lambda s:s.certify())
    metadata.update(exhaustive_sizes=sizes, random_seeds=[lo,hi], pruned_roots=pruned)
    # Independent direct conditioning for every passing certificate subset and its boundary.
    # Include every pruned node to verify the variance inequalities supporting the certificate.
    errors = []
    for subset, m in check.scores.items():
        mu,v = model.direct(subset)
        direct = model.metrics(mu,v)
        np.testing.assert_allclose(list(direct.values()),list(m.values()),rtol=2e-8,atol=2e-10)
        errors.append(max(abs(m[k]-direct[k]) for k in LIMITS))
    metadata['certificate_max_abs_metric_error'] = max(errors)
    metadata['certificate_direct_checks'] = len(errors)
    model_grid = model.grid.copy()
    winner = next(row for row in summaries if row['method']=='variance_certificate')
    mu,v = model.direct(winner['retained'].split())
    model_grid.assign(log_mean=mu,latent_log_variance=v,mean_grade_gt=grade(mu,v)).to_csv(out/'minimum_map.csv',index=False)
    time_df=pd.DataFrame(timings)
    summary=pd.DataFrame(summaries).merge(time_df.groupby('method').seconds.median().rename('median_seconds'),on='method')
    speed=[]
    for stem in ['greedy','beam_2','beam_5','beam_10','beam_20']:
        direct, fast = [summary.set_index('method').loc[stem+'_'+mode] for mode in ['direct','fast']]
        speed.append(dict(search=stem, evaluations=fast.evaluations, direct_seconds=direct.median_seconds,
                          fast_seconds=fast.median_seconds, speedup=direct.median_seconds/fast.median_seconds))
    pd.DataFrame(speed).to_csv(out/'speedup.csv',index=False)
    summary.to_csv(out/'summary.csv',index=False)
    time_df.to_csv(out/'timings.csv',index=False)
    pd.DataFrame(pairs).to_csv(out/'paired_checks.csv',index=False)
    pd.DataFrame(scores).to_csv(out/'subsets.csv.gz',index=False)
    pd.DataFrame(levels).to_csv(out/'levels.csv',index=False)
    (out/'settings.json').write_text(json.dumps(metadata,indent=2))
    from .plots import figures
    figures(out)
    from .verify import verify
    verify(out)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data',type=Path,default=Path('data/silver'))
    parser.add_argument('--out',type=Path,default=Path('results/silver/retrospective'))
    parser.add_argument('--repeats',type=int,default=3)
    args=parser.parse_args()
    if args.repeats<1:
        parser.error('repeats must be positive')
    with threadpool_limits(limits=1):
        run(args.data,args.out,args.repeats)


if __name__=='__main__':
    main()
