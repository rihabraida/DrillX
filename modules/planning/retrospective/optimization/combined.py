"""Beam-seeded exact cardinality optimization with shared metric cache."""
import argparse
import json
from math import comb
from pathlib import Path
from time import perf_counter

import pandas as pd
from threadpoolctl import threadpool_limits
from estimation.posterior import Posterior, LIMITS
from .search import Search

VAR = ('variance_ratio', 'local_p95', 'local_max')


def optimize(model, width=20, seconds=None):
    """Original team search; optional wall-clock limit on the exact refinement."""
    if width < 1:
        raise ValueError('width must be positive')
    search = Search(model)
    start = perf_counter()
    search.beam(width, True)
    beam_seconds = perf_counter()-start
    best = min((s for s in search.scores if search.acceptable(s)),
               key=lambda s:(len(s), search.order(s)))
    initial = best
    beam_count = len(search.scores)
    coverage = {n: dict(visited=0, variance_excluded=0, cardinality_excluded=0) for n in range(1,len(search.full)+1)}
    hits = 0
    start = perf_counter()
    timed_out = False
    deadline = None if seconds is None else start+seconds
    def visit(state, after):
        nonlocal best, hits, timed_out
        if deadline is not None and perf_counter()>=deadline:
            timed_out=True
            return
        s = state.holes
        n = len(s)
        remaining = len(search.full)-after
        # All descendants must retain the holes before the removal cursor.
        if n-remaining >= len(best):
            for k in range(min(remaining,n-1)+1):
                coverage[n-k]['cardinality_excluded'] += comb(remaining,k)
            return
        coverage[n]['visited'] += 1
        m = search.scores[s]
        if any(m[k] > LIMITS[k]+1e-8 for k in VAR):
            for k in range(1,min(remaining,n-1)+1):
                coverage[n-k]['variance_excluded'] += comb(remaining,k)
            return
        if n < len(best) and search.acceptable(s):
            best = s
        if n == 1:
            return
        for i in range(after,len(search.full)):
            if timed_out:return
            h = search.full[i]
            child = tuple(x for x in s if x != h)
            # Canonical ascending removal ensures each subset belongs to one branch.
            if child in search.scores:
                hits += 1
            next_state = model.remove(state,h,materialize=True)
            search.score(child,(next_state.mu,next_state.variance))
            visit(next_state,i+1)
    visit(model.root,0)
    exact_seconds = perf_counter()-start
    if not timed_out:
        for n,c in coverage.items():
            assert sum(c.values()) == comb(len(search.full),n), (n,c)
            if n < len(best):
                assert c['cardinality_excluded']==0
    # Independent direct check of every cached score used in the search.
    start = perf_counter()
    import numpy as np
    check = {best:search.scores[best]} if timed_out else search.scores
    for s,m in check.items():
        direct = model.metrics(*model.direct(s))
        np.testing.assert_allclose(list(m.values()),list(direct.values()),rtol=2e-8,atol=2e-10)
        assert search.acceptable(s) == all(direct[k]<=v for k,v in LIMITS.items())
    return dict(initial_n=len(initial), minimum_n=len(best), retained=list(best),
                removed=sorted(set(search.full)-set(best)), metrics=search.scores[best],
                limits=LIMITS, beam_width=width, beam_evaluations=beam_count,
                total_unique_evaluations=len(search.scores), exact_cache_hits=hits,
                beam_seconds=beam_seconds, exact_seconds=exact_seconds,
                direct_verification_seconds=perf_counter()-start,
                coverage=coverage, certified=not timed_out, timed_out=timed_out, search_limit_seconds=seconds, objective='minimum cardinality only')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data',type=Path,default=Path('data/silver'))
    p.add_argument('--out',type=Path,default=Path('results/combined'))
    p.add_argument('--width',type=int,default=20)
    p.add_argument('--workers',type=int,default=1)
    a=p.parse_args()
    with threadpool_limits(limits=1):
        model=Posterior(pd.read_csv(a.data/'composites_ag.csv'))
        from .parallel import optimize_parallel
        result=optimize_parallel(model,a.width,a.workers) if a.workers>1 else optimize(model,a.width)
    depths=pd.read_csv(a.data/'collars.csv').set_index('HOLE_ID').TOTAL_DEPTH_M
    result['metres_saved']=float(depths.loc[result['removed']].sum())
    a.out.mkdir(parents=True,exist_ok=True)
    (a.out/'certificate.json').write_text(json.dumps(result,indent=2))
    pd.DataFrame.from_dict(result['coverage'],orient='index').rename_axis('holes').to_csv(a.out/'coverage.csv')
    print(json.dumps(result,indent=2))

if __name__=='__main__':
    main()
