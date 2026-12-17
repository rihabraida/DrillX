"""Fixed-Hybrid GP prediction and whole-hole precision downdates."""
from dataclasses import dataclass

import numpy as np
from scipy.linalg import cholesky, solve_triangular

from estimation.drillgp import TOL, grade, kl, make_grid
from estimation.hybrid_study import FlexibleHoleGP, fit

# The original hybrid_study.main adds these two local bounds to drillgp.TOL.
LIMITS = {**TOL, "local_p95": 1.5, "local_max": 3.0}


@dataclass
class State:
    holes: tuple
    precision: np.ndarray
    weights: np.ndarray
    residual: np.ndarray
    mu: np.ndarray
    variance: np.ndarray


class Posterior:
    def __init__(self, composites, reference=None):
        rows = composites.sort_values(['HOLE_ID', 'FROM_M'])
        self.grid = make_grid()
        self.gp, mean = fit(rows, 'Hybrid') if reference is None else reference
        self.model = FlexibleHoleGP(rows, self.grid, self.gp, mean)
        m = self.model
        self.root = State(tuple(m.holes), m.P, m.W, m.a, m.mu, m.v)
        self.sizes = {h: len(m.idx[h]) for h in m.holes}

    def direct(self, holes):
        return self.model.direct(holes)

    def remove(self, parent, hole, *, materialize=False):
        """Factor only the deleted precision block. Construct P, W, a only for surviving parents."""
        offset = parent.holes.index(hole)
        first = sum(self.sizes[h] for h in parent.holes[:offset])
        last = first + self.sizes[hole]
        cut = slice(first, last)
        lower = cholesky(parent.precision[cut, cut], lower=True, check_finite=False)
        def whiten(rhs):
            return solve_triangular(lower, rhs, lower=True, check_finite=False)

        weight = whiten(parent.weights[cut])
        residual = whiten(parent.residual[cut])
        mu = parent.mu - weight.T @ residual
        variance = parent.variance + np.einsum('ij,ij->j', weight, weight)
        if not materialize:
            return mu, variance
        kept = np.r_[0:first, last:len(parent.precision)]
        link = whiten(parent.precision[cut][:, kept])
        precision = parent.precision[np.ix_(kept, kept)] - link.T @ link
        return State(parent.holes[:offset] + parent.holes[offset+1:], precision,
                     parent.weights[kept] - link.T @ weight,
                     parent.residual[kept] - link.T @ residual, mu, variance)

    def metrics(self, mu, variance):
        m = self.model
        ratio = variance / m.v
        g = grade(mu, variance)
        rmse = float(np.sqrt(np.mean((g-m.g)**2)))
        return dict(L=float(kl(m.mu, m.v, mu, variance).mean()),
                    mean_grade_change=float(abs(g.mean()-m.g.mean())/m.g.mean()),
                    E_S=rmse/m.g.mean(), rmse_gt=rmse, variance_ratio=float(ratio.mean()),
                    local_p95=float(np.quantile(ratio, .95)), local_max=float(ratio.max()))
