"""Independent caches per method. Canonical sorted tuples identify subsets."""
from itertools import combinations

import numpy as np

from estimation.drillgp import farthest_first
from estimation.posterior import LIMITS


class Search:
    def __init__(self, posterior):
        self.posterior = posterior
        self.full = posterior.root.holes
        self.scores = {}
        self.frontiers = []
        self.score(self.full, (posterior.root.mu, posterior.root.variance))
        self.keep([self.full])

    def score(self, holes, prediction=None):
        if holes not in self.scores:
            if prediction is None:
                prediction = self.posterior.direct(holes)
            self.scores[holes] = self.posterior.metrics(*prediction)
        return self.scores[holes]

    def order(self, holes):
        # Tie-break by removed IDs, matching smallest-ID deletion for a common parent.
        return self.scores[holes]['L'], tuple(h for h in self.full if h not in holes)

    def keep(self, subsets):
        self.frontiers.extend(subsets)

    def acceptable(self, holes):
        return all(self.scores[holes][k] <= limit for k, limit in LIMITS.items())

    def beam(self, width, fast):
        parents = {self.full: self.posterior.root}
        while len(next(iter(parents))) > 1:
            origins = {}
            for parent, state in parents.items():
                for i, h in enumerate(parent):
                    child = parent[:i] + parent[i+1:]
                    if child in origins:
                        continue
                    origins[child] = state, h
                    prediction = self.posterior.remove(state, h) if fast else None
                    self.score(child, prediction)
            winners = sorted(origins, key=self.order)[:width]
            self.keep(winners)
            parents = {s: self.posterior.remove(*origins[s], materialize=True)
                       if fast and len(s)>1 else None for s in winners}

    def swap_greedy(self):
        current = self.full
        while len(current)>1:
            children = [current[:i]+current[i+1:] for i in range(len(current))]
            for child in children:
                self.score(child)
            current = min(children, key=self.order)
            while True:
                swaps = [tuple(sorted(set(current)-{h}|{a})) for h in current for a in self.full if a not in current]
                for s in swaps:
                    self.score(s)
                best = min(swaps, key=self.order)
                if self.scores[best]['L'] >= self.scores[current]['L']-1e-12:
                    break
                current = best
            self.keep([current])

    def random(self, seed):
        order = np.random.default_rng(seed).permutation(self.full)
        for n in range(len(order)-1, 0, -1):
            s = tuple(sorted(order[:n].tolist()))
            self.score(s)
            self.keep([s])

    def geometric(self, collars):
        for n in range(len(self.full)-1, 0, -1):
            s = tuple(farthest_first(collars,n))
            self.score(s)
            self.keep([s])

    def exhaustive(self, sizes):
        for n in sizes:
            subsets = list(combinations(self.full,n))
            for s in subsets:
                self.score(s)
            self.keep([min(subsets,key=self.order)])

    def certify(self):
        """Enumerate removal sets in ascending order, pruning only on monotone variance bounds."""
        pruned = 0
        def visit(state, after):
            nonlocal pruned
            if len(state.holes)==1:
                return
            for i in range(after,len(self.full)):
                h = self.full[i]
                child = tuple(k for k in state.holes if k!=h)
                prediction = self.posterior.remove(state,h)
                m = self.score(child,prediction)
                if any(m[k] > LIMITS[k]+1e-8 for k in ('variance_ratio','local_p95','local_max')):
                    pruned += 1
                    continue
                if i+1<len(self.full) and len(child)>1:
                    visit(self.posterior.remove(state,h,materialize=True),i+1)
        visit(self.posterior.root,0)
        return pruned
