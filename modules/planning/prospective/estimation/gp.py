"""Gaussian process estimation and whole-hole validation for prospective design."""
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import RBF, Matern, ConstantKernel, WhiteKernel
from sklearn.preprocessing import SplineTransformer
from sklearn.linear_model import Ridge

COLS=['X_M','Y_M','Z_M']
NAMES=['RBF','Matern15','Matern25','TrendRBF','Hybrid']
SETTINGS={'fold_seed':2026}
def fit(d,name):
 X=d[COLS].to_numpy(); y=np.log(d.AG_GT.to_numpy()); trend=None
 if name=='TrendRBF':
  sp=SplineTransformer(n_knots=6,degree=3); reg=Ridge(alpha=1).fit(sp.fit_transform(X[:,2:3]),y); trend=(sp,reg)
 def mean(T): return np.full(len(T),np.log(10)) if trend is None else trend[1].predict(trend[0].transform(T[:,2:3]))
 def comp(n): return ConstantKernel(1,(1e-4,100))*(RBF([300,300,20],(1,3000)) if n=='RBF' else Matern([300,300,20],(1,3000),nu=2.5 if n=='Matern25' else 1.5))
 k=comp('RBF' if name in ['RBF','TrendRBF','Hybrid'] else name)
 if name=='Hybrid': k+=comp('Matern15')
 gp=GaussianProcessRegressor(kernel=k+WhiteKernel(.003,(1e-5,1)),random_state=42).fit(X,y-mean(X)); return gp,mean

def grade(mu, v):
    """Arithmetic mean of a lognormal grade."""
    return np.exp(mu + v / 2)

def close_pairs(collars, limit=50):
    P = collars[["X_M", "Y_M"]].to_numpy()
    ids = collars.HOLE_ID.tolist()
    return [(ids[i], ids[j], float(np.hypot(*(P[i] - P[j])))) for i in range(len(ids))
            for j in range(i + 1, len(ids)) if np.hypot(*(P[i] - P[j])) < limit]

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
def condition(rows, gp, mean):
    """Update the posterior using all revealed grades, retaining the fitted prior."""
    x=rows[COLS].to_numpy(float)
    y=np.log(rows.AG_GT.to_numpy(float))-mean(x)
    return GaussianProcessRegressor(kernel=gp.kernel_, alpha=gp.alpha,
                                    optimizer=None, normalize_y=False).fit(x,y),mean
