"""Gaussian-process hole-redundancy tools for the synthetic Ag assignment.

ALL PROVISIONAL CHOICES ARE IN `SETTINGS`. They were fixed before any subset
was evaluated. When the official values arrive, change them here and re-run
notebooks 03 and 04.
"""
import itertools
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.linalg import cho_factor, cho_solve, solve_triangular

SETTINGS = {
    "status": "PROVISIONAL - official parameters, grid, formulas, tolerances and folds were not supplied",
    "transformation": "z = ln(AG_GT)",
    "prior_log_mean": float(np.log(10)),              # given in the assignment
    "kernel": "Matern 3/2, anisotropic",              # as in notebook 02
    "signal_variance": 2.914896,                      # fitted in notebook 02 on all 20 holes
    "length_scales_m": [1225.630, 1059.817, 77.473],  # fitted in notebook 02 (X, Y, Z)
    "residual_variance": 0.002495,                    # fitted in notebook 02
    "grid": {                                         # 10 x 6 x 12 = 720 locations
        "x_m": [50.0 + 100 * i for i in range(10)],
        "y_m": [50.0 + 100 * i for i in range(6)],
        "depth_m": [7.5 + 10 * i for i in range(12)],
    },
    "grid_weights": "equal (1/720)",
    "metrics": {
        "L": "mean over grid of KL( N(mu20,v20) || N(muS,vS) ), latent log grade, nats",
        "mean_grade_change": "|mean(gS) - mean(g20)| / mean(g20)",
        "E_S": "sqrt(mean((gS - g20)^2)) / mean(g20)",
        "variance_ratio": "mean over grid of vS / v20",
    },
    "tolerances": {"L": 0.10, "mean_grade_change": 0.1, "E_S": 0.10, "variance_ratio": 1.25},
    "tie_rule": "smallest HOLE_ID",
    "fold_rule": "each fold = one close pair + two isolated holes (default_rng(2026))",
    "fold_seed": 2026,
    "random_baseline_seeds": [100, 199],
}
TOL = SETTINGS["tolerances"]
METRICS = list(TOL)
Z95 = 1.959963984540054


def load(folder="."):
    f = Path(folder)
    names = ["collars", "surveys", "assays_ag", "composites_ag"]
    return {n: pd.read_csv(f / f"{n}.csv") for n in names}


def make_grid(x=None, y=None, depth=None, z_collar=250.0):
    g = SETTINGS["grid"]
    x, y, depth = x or g["x_m"], y or g["y_m"], depth or g["depth_m"]
    rows = [(a, b, d, z_collar - d) for d in depth for b in y for a in x]
    out = pd.DataFrame(rows, columns=["X_M", "Y_M", "DEPTH_M", "Z_M"])
    out.insert(0, "GRID_ID", [f"G{i + 1:03d}" for i in range(len(out))])
    return out


def kernel(A, B, ls, sv):
    r2 = sum(((A[:, None, j] - B[None, :, j]) / ls[j]) ** 2 for j in range(3))
    r = np.sqrt(3 * r2)
    return sv * (1 + r) * np.exp(-r)


def grade(mu, v):
    """Arithmetic mean of a lognormal grade."""
    return np.exp(mu + v / 2)


def kl(mu0, v0, mu1, v1):
    """KL( N(mu0,v0) || N(mu1,v1) )."""
    return 0.5 * (np.log(v1 / v0) + (v0 + (mu0 - mu1) ** 2) / v1 - 1)


class HoleGP:
    """Fixed-parameter GP in which whole holes are kept or removed."""

    def __init__(self, comps, targets, ls=None, sv=None, nv=None, holes=None, log_grade=None):
        self.ls = np.array(ls if ls is not None else SETTINGS["length_scales_m"], float)
        self.sv = SETTINGS["signal_variance"] if sv is None else sv
        self.nv = SETTINGS["residual_variance"] if nv is None else nv
        self.m0 = SETTINGS["prior_log_mean"]
        comps = comps.sort_values(["HOLE_ID", "FROM_M"])
        if holes is not None:
            comps = comps[comps.HOLE_ID.isin(holes)]
        self.holes = sorted(comps.HOLE_ID.unique())
        hid = comps.HOLE_ID.to_numpy()
        self.idx = {h: np.flatnonzero(hid == h) for h in self.holes}
        self.X = comps[["X_M", "Y_M", "Z_M"]].to_numpy(float)
        self.y = (np.log(comps.AG_GT.to_numpy()) if log_grade is None else log_grade) - self.m0
        self.T = targets[["X_M", "Y_M", "Z_M"]].to_numpy(float)
        self.K = kernel(self.X, self.X, self.ls, self.sv) + self.nv * np.eye(len(self.X))
        self.k = kernel(self.X, self.T, self.ls, self.sv)
        self.mu, self.v = self.direct(self.holes)
        self.g = grade(self.mu, self.v)
        # quantities for removing holes from the full model without refitting
        self.P = cho_solve(cho_factor(self.K), np.eye(len(self.X)))
        self.P = (self.P + self.P.T) / 2
        self.W = self.P @ self.k
        self.a = self.P @ self.y

    def direct(self, keep):
        """Standard GP conditioning on the retained holes."""
        i = np.concatenate([self.idx[h] for h in keep])
        L = np.linalg.cholesky(self.K[np.ix_(i, i)])
        A = solve_triangular(L, self.k[i], lower=True, check_finite=False)
        b = solve_triangular(L, self.y[i], lower=True, check_finite=False)
        return self.m0 + A.T @ b, self.sv - (A * A).sum(0)

    def posterior(self, keep):
        """Same posterior as `direct`, using the cheaper of the two routes."""
        keep = set(keep)
        out = [h for h in self.holes if h not in keep]
        if not out:
            return self.mu, self.v
        if len(out) >= len(keep):
            return self.direct(sorted(keep))
        i = np.concatenate([self.idx[h] for h in out])
        L = np.linalg.cholesky(self.P[np.ix_(i, i)])
        A = solve_triangular(L, self.W[i], lower=True, check_finite=False)
        b = solve_triangular(L, self.a[i], lower=True, check_finite=False)
        return self.mu - A.T @ b, self.v + (A * A).sum(0)

    def metrics(self, keep):
        mu, v = self.posterior(keep)
        g = grade(mu, v)
        gm = self.g.mean()
        return {
            "L": float(kl(self.mu, self.v, mu, v).mean()),
            "mean_grade_change": float(abs(g.mean() - gm) / gm),
            "E_S": float(np.sqrt(((g - self.g) ** 2).mean()) / gm),
            "variance_ratio": float((v / self.v).mean()),
        }

    # ---- searches -------------------------------------------------------
    def rank_removals(self, keep):
        rows = [{"removed": h, **self.metrics([k for k in keep if k != h])} for h in sorted(keep)]
        return pd.DataFrame(rows).sort_values(["L", "removed"], kind="stable").reset_index(drop=True)

    def backward(self, stop=1, start=None):
        keep, log = list(start or self.holes), []
        while len(keep) > stop:
            best = self.rank_removals(keep).iloc[0]
            keep.remove(best.removed)
            log.append({"step": len(log) + 1, "removed_id": best.removed, "remaining": len(keep),
                        **{m: best[m] for m in METRICS}, "retained": " ".join(sorted(keep))})
        return pd.DataFrame(log)

    def swap(self, keep):
        """Best-improvement one-for-one swaps until none lowers L."""
        keep, cur, log = sorted(keep), self.metrics(keep)["L"], []
        while True:
            out = [h for h in self.holes if h not in keep]
            cand = [(self.metrics([k for k in keep if k != r] + [a])["L"], r, a) for r in keep for a in out]
            best = min(cand)
            if best[0] >= cur - 1e-12:
                return keep, pd.DataFrame(log, columns=["dropped", "added", "L_before", "L_after"]), len(cand)
            log.append((best[1], best[2], cur, best[0]))
            keep = sorted([k for k in keep if k != best[1]] + [best[2]])
            cur = best[0]

    def exhaustive(self, n):
        """Every subset of size n."""
        rows = [(" ".join(s), *self.metrics(s).values()) for s in itertools.combinations(self.holes, n)]
        return pd.DataFrame(rows, columns=["retained"] + METRICS)


def flags(m):
    f = {f"pass_{k}": bool(m[k] <= TOL[k]) for k in METRICS}
    return {**f, "overall_pass": all(f.values())}


def close_pairs(collars, limit=50):
    P = collars[["X_M", "Y_M"]].to_numpy()
    ids = collars.HOLE_ID.tolist()
    return [(ids[i], ids[j], float(np.hypot(*(P[i] - P[j])))) for i in range(len(ids))
            for j in range(i + 1, len(ids)) if np.hypot(*(P[i] - P[j])) < limit]


def farthest_first(collars, n):
    P = collars.set_index("HOLE_ID")[["X_M", "Y_M"]].sort_index()
    sel = [P.index[0]]
    while len(sel) < n:
        d = pd.Series({h: min(np.hypot(*(P.loc[h] - P.loc[s])) for s in sel) for h in P.index if h not in sel})
        sel.append(d.index[np.flatnonzero(d.to_numpy() == d.max())[0]])
    return sorted(sel)


def make_folds(collars, folder="."):
    """Official folds if validation_folds.csv exists, otherwise the provisional rule."""
    f = Path(folder) / "validation_folds.csv"
    if f.exists():
        d = pd.read_csv(f)
        fold = [c for c in d.columns if "fold" in c.lower() or "group" in c.lower()][0]
        return {k: sorted(v.HOLE_ID) for k, v in d.groupby(fold)}, "official"
    pairs = [p[:2] for p in close_pairs(collars)]
    paired = {h for p in pairs for h in p}
    iso = [h for h in sorted(collars.HOLE_ID) if h not in paired]
    iso = list(np.random.default_rng(SETTINGS["fold_seed"]).permutation(iso))
    return {i + 1: sorted([*p, *map(str, iso[2 * i:2 * i + 2])]) for i, p in enumerate(pairs)}, "provisional"
