"""Site-specific estimation candidates. Everything learned from training holes only."""
from dataclasses import dataclass
import warnings
import numpy as np
from scipy.linalg import cho_factor, cho_solve
from scipy.interpolate import RBFInterpolator
from scipy.spatial.distance import cdist
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import (Kernel, Hyperparameter, RBF, Matern,
                                               ConstantKernel, WhiteKernel)
from sklearn.linear_model import Ridge
from hybrid_study import fit as original_fit

COLS = ['X_M','Y_M','Z_M']
PRIOR = np.log(10.0)
GP_FAMILIES = ['Original Hybrid','GP RBF','GP Matern15','GP Matern25','Trend + GP RBF',
               'Separable GP','Layered GP','Warped Hybrid GP','Warped Layered GP',
               'Empirical-profile GP','Tuned Hybrid GP','Universal Hybrid GP']

class Projected(Kernel):
    """A kernel on chosen axes after a fixed, training-only depth warp."""
    def __init__(self, base, axes=(0,1,2), warp=(0.,0.,0.,0.,0.,0.)):
        self.base=base; self.axes=axes; self.warp=warp
    def get_params(self, deep=True):
        p=dict(base=self.base, axes=self.axes, warp=self.warp)
        if deep: p.update({'base__'+k:v for k,v in self.base.get_params(deep=True).items()})
        return p
    @property
    def hyperparameters(self):
        return [Hyperparameter('base__'+h.name,h.value_type,h.bounds,h.n_elements,h.fixed)
                for h in self.base.hyperparameters]
    @property
    def theta(self): return self.base.theta
    @theta.setter
    def theta(self,v): self.base.theta=v
    @property
    def bounds(self): return self.base.bounds
    def transform(self,X):
        X=np.asarray(X,float).copy()
        u=(X[:,0]-500)/500; v=(X[:,1]-300)/500
        X[:,2]-=np.column_stack([np.ones(len(X)),u,v,u*u,u*v,v*v])@np.asarray(self.warp)
        return X[:,self.axes]
    def __call__(self,X,Y=None,eval_gradient=False):
        return self.base(self.transform(X),None if Y is None else self.transform(Y),eval_gradient)
    def diag(self,X): return self.base.diag(self.transform(X))
    def is_stationary(self): return self.base.is_stationary() and not any(self.warp[3:])
    def __repr__(self): return f'Projected({self.base!r}, axes={self.axes}, warp={np.round(self.warp,2).tolist()})'

class ProfileCovariance(Kernel):
    """Finite-rank positive semidefinite vertical covariance, frozen from training profiles."""
    def __init__(self,z_grid,loadings):
        self.z_grid=z_grid; self.loadings=loadings
    def features(self,X):
        return np.column_stack([np.interp(np.asarray(X)[:,2],self.z_grid,b)
                                for b in self.loadings])
    def __call__(self,X,Y=None,eval_gradient=False):
        a=self.features(X); b=a if Y is None else self.features(Y)
        k=a@b.T
        if eval_gradient:
            if Y is not None: raise ValueError('Gradient requires Y=None')
            return k,np.empty(k.shape+(0,))
        return k
    def diag(self,X): return np.sum(self.features(X)**2,axis=1)
    def is_stationary(self): return False
    def __repr__(self): return f'ProfileCovariance(rank={len(self.loadings)})'

def profile_matrix(d):
    # All holes have the same vertical sampling in this dataset.
    table=d.pivot(index='HOLE_ID',columns='Z_M',values='AG_GT').sort_index(axis=1)
    if table.isna().any().any(): raise ValueError('Profile model requires matched depth sampling')
    return table.index.to_numpy(),table.columns.to_numpy(float),np.log(table.to_numpy(float))

def estimate_warp(d,degree):
    """Estimate a horizon from the centroid of grade above a per-hole baseline.
    Regularized linear/quadratic surface; no grade information from validation holes.
    """
    a=[]
    for _,h in d.groupby('HOLE_ID'):
        g=h.AG_GT.to_numpy(); z=h.Z_M.to_numpy()
        w=np.maximum(g-np.quantile(g,.25),0)
        center=float(w@z/max(w.sum(),1e-12)) if w.sum()>0 else float(z.mean())
        a.append([h.X_M.iloc[0],h.Y_M.iloc[0],center])
    a=np.asarray(a); u=(a[:,0]-500)/500; v=(a[:,1]-300)/500
    A=np.column_stack([u,v,u*u,u*v,v*v])[:,:2 if degree==1 else 5]
    reg=Ridge(alpha=1.0).fit(A,a[:,2])
    # Constant shift is irrelevant for stationary covariance, but recorded.
    c=np.zeros(6); c[0]=reg.intercept_; c[1:1+len(reg.coef_)]=reg.coef_
    return tuple(map(float,c))

def amp(): return ConstantKernel(1.,(1e-4,100))
def rbf(n):
    return RBF([300.,300.,20.] if n==3 else ([300.,300.] if n==2 else 20.),(1.,3000.))
def matern(n,nu=1.5):
    return Matern([300.,300.,20.] if n==3 else ([300.,300.] if n==2 else 20.),(1.,3000.),nu=nu)
def fit_gp(d,c):
    family=c['family']
    originals={'Original Hybrid':'Hybrid','GP RBF':'RBF','GP Matern15':'Matern15',
               'GP Matern25':'Matern25','Trend + GP RBF':'TrendRBF'}
    if family in originals: return original_fit(d,originals[family])
    X=d[COLS].to_numpy(); y=np.log(d.AG_GT.to_numpy())
    mean=lambda T: np.full(len(T),PRIOR)
    warp=estimate_warp(d,c['degree']) if 'degree' in c else (0.,)*6
    if family=='Tuned Hybrid GP':
        other=Matern(c['start'],(1.,3000.),nu=c['nu'])
        signal=amp()*rbf(3)+amp()*other
    elif family=='Universal Hybrid GP':
        signal=ConstantKernel(100.,'fixed')+amp()*rbf(3)+amp()*matern(3)
    elif family=='Warped Hybrid GP':
        signal=amp()*Projected(rbf(3),warp=warp)+amp()*Projected(matern(3),warp=warp)
    elif family in ('Separable GP','Layered GP','Warped Layered GP'):
        space=Projected(rbf(2),(0,1),warp)
        vertical=Projected(matern(1,c.get('nu',1.5)),(2,),warp)
        signal=amp()*space*vertical
        if family!='Separable GP':
            signal+=amp()*Projected(rbf(1),(2,),warp)
    elif family=='Empirical-profile GP':
        _,z,p=profile_matrix(d); avg=p.mean(axis=0)
        u,s,vt=np.linalg.svd(p-avg,full_matrices=False)
        q=min(c['rank'],len(s)-1)
        load=(vt[:q]*s[:q,None])/np.sqrt(len(p)-1)
        mean=lambda T: np.interp(np.asarray(T)[:,2],z,avg)
        cov=ProfileCovariance(tuple(z),tuple(tuple(x) for x in load))
        signal=amp()*Projected(rbf(2),(0,1))*cov + amp()*matern(3)
    else: raise ValueError(family)
    gp=GaussianProcessRegressor(kernel=signal+WhiteKernel(.003,(1e-5,1)),
                                alpha=1e-10,random_state=42,n_restarts_optimizer=1 if family=='Tuned Hybrid GP' else 0)
    gp.fit(X,y-mean(X))
    return gp,mean

def config_id(c):
    import json
    return json.dumps(c,sort_keys=True,separators=(',',':'))

def configurations():
    out=[dict(family=n) for n in GP_FAMILIES[:5]]
    out += [dict(family=f,nu=nu) for f in ('Separable GP','Layered GP') for nu in (1.5,2.5)]
    out += [dict(family='Warped Hybrid GP',degree=d) for d in (1,2)]
    out += [dict(family='Warped Layered GP',degree=d,nu=1.5) for d in (1,2)]
    out += [dict(family='Empirical-profile GP',rank=r) for r in (3,5)]
    out += [dict(family='Tuned Hybrid GP',nu=nu,start=start) for nu in (1.5,2.5) for start in ([300.,300.,20.],[100.,100.,8.])]
    out += [dict(family='Universal Hybrid GP')]
    out += [dict(family='IDW',power=p) for p in (1,2,3)]
    out += [dict(family='RBF interpolation',basis=k,smoothing=s)
            for k in ('thin_plate_spline','linear','cubic') for s in (.0001,.01,.1)]
    out += [dict(family='Ordinary Kriging (Matern)')]
    out += [dict(family='Profile PCA + RBF',rank=r,basis=k) for r in (2,4) for k in ('linear','thin_plate_spline')]
    out += [dict(family='Hybrid + RBF blend',weight=w,basis=k,smoothing=.01)
            for w in (.25,.5,.75) for k in ('thin_plate_spline','cubic')]
    return out

def observed(gp,mean,T):
    mu,sd=gp.predict(T,return_std=True); mu=mu+mean(T); v=np.maximum(sd**2,1e-12)
    return np.exp(mu+.5*v),mu,v

def krige(d,T,gp):
    """Ordinary kriging with unknown constant mean and fitted Matérn covariance.
    Hyperparameters learned from training log grades by the baseline GP.
    """
    X=d[COLS].to_numpy(); y=np.log(d.AG_GT.to_numpy())
    k=gp.kernel_.k1; nv=gp.kernel_.k2.noise_level
    cf=cho_factor(k(X)+(nv+1e-10)*np.eye(len(X)),check_finite=False)
    K= k(X,T); a=cho_solve(cf,y); one=cho_solve(cf,np.ones(len(X)))
    denom=one.sum(); m=a.sum()/denom; weights=cho_solve(cf,K)
    mu=m+K.T@(a-one*m)
    v=k.diag(T)+nv-np.sum(K*weights,axis=0)+(1-K.T@one)**2/denom
    v=np.maximum(v,1e-12)
    return np.exp(mu+.5*v),mu,v

def estimate_set(d,t):
    """Fit each candidate on one training set, cache common components."""
    import time
    from sklearn.exceptions import ConvergenceWarning
    X=d[COLS].to_numpy(); T=t[COLS].to_numpy(); y=np.log(d.AG_GT.to_numpy())
    rows={}; cache={}; details={}
    for c in configurations():
        family=c['family']; key=config_id(c); time0=time.perf_counter()
        with warnings.catch_warnings(record=True) as ws:
            warnings.simplefilter('always',ConvergenceWarning)
            try:
                if family in GP_FAMILIES:
                    gp,mean=fit_gp(d,c); p,mu,v=observed(gp,mean,T)
                    info=str(gp.kernel_); cache[key]=(gp,mean)
                else:
                    base=cache[config_id(dict(family='GP Matern15'))][0]
                    scales=base.kernel_.k1.k2.length_scale
                    a,b=X/scales,T/scales; mu=v=None; info=''
                    if family=='IDW':
                        dist=np.maximum(cdist(b,a),1e-12)
                        w=dist**(-c['power']); p=np.exp((w@y)/w.sum(axis=1))
                    elif family=='RBF interpolation':
                        p=np.exp(RBFInterpolator(a,y,kernel=c['basis'],smoothing=c['smoothing'])(b))
                    elif family=='Ordinary Kriging (Matern)':
                        p,mu,v=krige(d,T,base); info=str(base.kernel_)
                    elif family=='Profile PCA + RBF':
                        ids,z,profiles=profile_matrix(d); avg=profiles.mean(axis=0)
                        xy=d.groupby('HOLE_ID')[['X_M','Y_M']].first().loc[ids].to_numpy()/300.
                        u,s,vt=np.linalg.svd(profiles-avg,full_matrices=False)
                        q=min(c['rank'],len(s)-1); coeff=(profiles-avg)@vt[:q].T
                        target=RBFInterpolator(xy,coeff,kernel=c['basis'],smoothing=.01)(T[:,:2]/300.)
                        curve=avg+target@vt[:q]
                        p=np.exp([np.interp(zi,z,ci) for zi,ci in zip(T[:,2],curve)])
                    elif family=='Hybrid + RBF blend':
                        rb=config_id(dict(family='RBF interpolation',basis=c['basis'],smoothing=c['smoothing']))
                        hy=config_id(dict(family='Original Hybrid'))
                        p=c['weight']*rows[hy][0]+(1-c['weight'])*rows[rb][0]
                    else: raise ValueError(family)
                p=np.asarray(p,float)
                if not np.isfinite(p).all(): raise ValueError('Nonfinite prediction')
                rows[key]=(p,mu,v)
                details[key]=dict(kernel=info,seconds=time.perf_counter()-time0,
                                  warnings=sum(issubclass(w.category,ConvergenceWarning) for w in ws))
            except Exception as e:
                details[key]=dict(error=repr(e),seconds=time.perf_counter()-time0)
    return rows,details
