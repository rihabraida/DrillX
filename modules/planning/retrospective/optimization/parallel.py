"""Linux multiprocessing exact cardinality search; disjoint first-removal subtrees."""
import multiprocessing as mp
from math import comb
from time import perf_counter
from queue import Empty
import numpy as np
from threadpoolctl import threadpool_limits
from estimation.posterior import LIMITS
from .search import Search
from .combined import VAR

_MODEL = _BOUND = _LOCK = _BEST = _COUNTS = None

def _task(i):
    model = _MODEL
    full = model.root.holes
    N = len(full)
    coverage = [[0,0,0] for _ in range(N+1)]
    visited = 0
    def visit(state, after):
        nonlocal visited
        n = len(state.holes)
        remaining = N-after
        if n-remaining >= _BOUND.value:
            for k in range(min(remaining,n-1)+1):
                coverage[n-k][2] += comb(remaining,k)
            return
        coverage[n][0] += 1
        visited += 1
        if visited % 256 == 0:
            with _COUNTS.get_lock(): _COUNTS.value += 256
        m = model.metrics(state.mu,state.variance)
        if any(m[k] > LIMITS[k]+1e-8 for k in VAR):
            for k in range(1,min(remaining,n-1)+1):
                coverage[n-k][1] += comb(remaining,k)
            return
        if n < _BOUND.value and all(m[k]<=v for k,v in LIMITS.items()):
            direct = model.metrics(*model.direct(state.holes))
            np.testing.assert_allclose(list(m.values()),list(direct.values()),rtol=2e-8,atol=2e-10)
            if all(direct[k]<=v for k,v in LIMITS.items()):
                with _LOCK:
                    if n < _BOUND.value:
                        _BEST[:] = [int(h in state.holes) for h in full]
                        _BOUND.value = n
        if n>1:
            for j in range(after,N):
                visit(model.remove(state,full[j],materialize=True),j+1)
    with threadpool_limits(limits=1):
        visit(model.remove(model.root,full[i],materialize=True),i+1)
    with _COUNTS.get_lock(): _COUNTS.value += visited % 256
    return i,coverage

def optimize_parallel(model,width=1,workers=4):
    global _MODEL,_BOUND,_LOCK,_BEST,_COUNTS
    if width<1 or workers<1: raise ValueError('width and workers must be positive')
    start=perf_counter(); search=Search(model); search.beam(width,True)
    initial=min((s for s in search.scores if search.acceptable(s)),key=lambda s:(len(s),search.order(s)))
    direct=model.metrics(*model.direct(initial))
    if not all(direct[k]<=v for k,v in LIMITS.items()): raise RuntimeError('Initial solution failed direct verification')
    beam_seconds=perf_counter()-start; full=search.full; N=len(full)
    ctx=mp.get_context('fork'); _MODEL=model; _BOUND=ctx.Value('i',len(initial)); _LOCK=ctx.Lock(); _BEST=ctx.Array('b',[int(h in initial) for h in full],lock=False); _COUNTS=ctx.Value('q',0)
    coverage=[[0,0,0] for _ in range(N+1)]; coverage[N][0]=1
    start=perf_counter(); done=0
    print(f'Parallel exact search: {workers} workers, initial bound {len(initial)}',flush=True)
    if N>1:
        with ctx.Pool(min(workers,N)) as pool:
            pending=pool.imap_unordered(_task,range(N),chunksize=1)
            while done<N:
                try: i,c=pending.next(timeout=30)
                except mp.TimeoutError:
                    print(f'Progress: {done}/{N} subtrees, {_COUNTS.value} visited, best={_BOUND.value}, elapsed={perf_counter()-start:.1f}s',flush=True); continue
                for n in range(1,N+1):
                    for k in range(3): coverage[n][k]+=c[n][k]
                done+=1
                print(f'Progress: {done}/{N} subtrees, {_COUNTS.value} visited, best={_BOUND.value}',flush=True)
    best=tuple(h for h,b in zip(full,_BEST) if b)
    for n in range(1,N+1):
        assert sum(coverage[n])==comb(N,n),(n,coverage[n])
        if n<len(best): assert coverage[n][2]==0
    metrics=model.metrics(*model.direct(best)); assert all(metrics[k]<=v for k,v in LIMITS.items())
    return dict(initial_n=len(initial),minimum_n=len(best),retained=list(best),removed=sorted(set(full)-set(best)),metrics=metrics,limits=LIMITS,beam_width=width,workers=workers,beam_evaluations=len(search.scores),exact_visited=sum(c[0] for c in coverage),beam_seconds=beam_seconds,exact_seconds=perf_counter()-start,coverage={n:dict(zip(('visited','variance_excluded','cardinality_excluded'),coverage[n])) for n in range(1,N+1)},certified=True,objective='minimum cardinality only',verification='coverage accounting and direct incumbent verification; no exhaustive direct score audit')
