import itertools,json
from pathlib import Path
import numpy as np,pandas as pd
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import RBF,Matern,ConstantKernel,WhiteKernel
from sklearn.preprocessing import SplineTransformer
from sklearn.linear_model import Ridge
from scipy.linalg import cho_factor,cho_solve
from drillgp import HoleGP,make_grid,make_folds,close_pairs,TOL,grade,kl
ROOT=Path(__file__).resolve().parent
DATA=ROOT/'data/silver' if (ROOT/'data/silver').exists() else ROOT
NAMES=['RBF','Matern15','Matern25','TrendRBF','Hybrid']; COLS=['X_M','Y_M','Z_M']
def fit(d,name):
 X=d[COLS].to_numpy(); y=np.log(d.AG_GT.to_numpy()); trend=None
 if name=='TrendRBF':
  sp=SplineTransformer(n_knots=6,degree=3); reg=Ridge(alpha=1).fit(sp.fit_transform(X[:,2:3]),y); trend=(sp,reg)
 def mean(T): return np.full(len(T),np.log(10)) if trend is None else trend[1].predict(trend[0].transform(T[:,2:3]))
 def comp(n): return ConstantKernel(1,(1e-4,100))*(RBF([300,300,20],(1,3000)) if n=='RBF' else Matern([300,300,20],(1,3000),nu=2.5 if n=='Matern25' else 1.5))
 k=comp('RBF' if name in ['RBF','TrendRBF','Hybrid'] else name)
 if name=='Hybrid': k+=comp('Matern15')
 gp=GaussianProcessRegressor(kernel=k+WhiteKernel(.003,(1e-5,1)),random_state=42).fit(X,y-mean(X)); return gp,mean
class FlexibleHoleGP(HoleGP):
 def __init__(self,d,targets,gp,mean):
  d=d.sort_values(['HOLE_ID','FROM_M']); self.holes=sorted(d.HOLE_ID.unique()); self.idx={h:np.flatnonzero(d.HOLE_ID.to_numpy()==h) for h in self.holes}; self.X=d[COLS].to_numpy(); self.T=targets[COLS].to_numpy(); self.m0=mean(self.T); self.y=np.log(d.AG_GT.to_numpy())-mean(self.X)
  k=gp.kernel_.k1; self.nv=gp.kernel_.k2.noise_level; self.sv=k.diag(self.T); self.K=k(self.X)+(self.nv+1e-10)*np.eye(len(d)); self.k=k(self.X,self.T); self.mu,self.v=self.direct(self.holes); self.g=grade(self.mu,self.v); self.P=cho_solve(cho_factor(self.K),np.eye(len(d))); self.P=(self.P+self.P.T)/2; self.W=self.P@self.k; self.a=self.P@self.y
 def direct(self,keep):
  m,v=super().direct(keep); return m,np.maximum(v,1e-12)
 def metrics(self,keep):
  m,v=self.posterior(keep); v=np.maximum(v,1e-12); g=grade(m,v); ratio=v/self.v
  return dict(L=float(kl(self.mu,self.v,m,v).mean()),mean_grade_change=float(abs(g.mean()-self.g.mean())/self.g.mean()),E_S=float(np.sqrt(np.mean((g-self.g)**2))/self.g.mean()),variance_ratio=float(ratio.mean()),local_p95=float(np.quantile(ratio,.95)),local_max=float(ratio.max()))
def main():
 out=ROOT/'outputs'/'hybrid'; out.mkdir(parents=True,exist_ok=True); d=pd.read_csv(DATA/'composites_ag.csv'); c=pd.read_csv(DATA/'collars.csv'); folds,source=make_folds(c,DATA); records=[]; settings=[]
 for fold,holes in folds.items():
  train=d[~d.HOLE_ID.isin(holes)]; test=d[d.HOLE_ID.isin(holes)]; X=test[COLS].to_numpy()
  for name in NAMES:
   gp,mean=fit(train,name); mu,std=gp.predict(X,return_std=True); mu+=mean(X); pred=grade(mu,std**2)
   records.extend([fold,name,h,a,p,l,u] for h,a,p,l,u in zip(test.HOLE_ID,test.AG_GT,pred,np.exp(mu-1.96*std),np.exp(mu+1.96*std))); settings.append([fold,name,str(gp.kernel_)])
  print('fold',fold,flush=True)
 p=pd.DataFrame(records,columns=['fold','model','hole','actual','predicted','lower','upper']); p.to_csv(out/'spatial_predictions.csv',index=False); rows=[]
 for n,s in p.groupby('model'):
  e=s.predicted-s.actual; rows.append(dict(model=n,RMSE=np.sqrt(np.mean(e**2)),MAE=np.mean(abs(e)),R2=1-np.sum(e**2)/np.sum((s.actual-s.actual.mean())**2),coverage=np.mean((s.actual>=s.lower)&(s.actual<=s.upper)),width=np.mean(s.upper-s.lower)))
 summary=pd.DataFrame(rows).sort_values('RMSE'); summary.to_csv(out/'spatial_comparison.csv',index=False); pd.DataFrame(settings,columns=['fold','model','kernel']).to_csv(out/'fold_kernels.csv',index=False)
 models={}; full={}; grid=make_grid()
 for n in NAMES:
  gp,mean=fit(d,n); models[n]=FlexibleHoleGP(d,grid,gp,mean); full[n]=str(gp.kernel_)
 pairs=[p[:2] for p in close_pairs(c)]; isolated=sorted(set(c.HOLE_ID)-set(itertools.chain.from_iterable(pairs))); candidates={tuple(sorted([*isolated,*s])) for s in itertools.product(*pairs)}; candidates14={tuple(h for h in s if h!=r) for s in candidates for r in s}; limits={**TOL,'local_p95':1.5,'local_max':3.0}; rows=[]; details=[]
 for s in sorted(candidates|candidates14):
  ms={n:m.metrics(s) for n,m in models.items()}; worst={k:max(v[k] for v in ms.values()) for k in limits}; score=max(worst[k]/limits[k] for k in limits); rows.append(dict(retained=' '.join(s),n=len(s),score=score,passes=score<=1,**worst)); details.extend(dict(retained=' '.join(s),model=n,**v) for n,v in ms.items())
 r=pd.DataFrame(rows).sort_values(['n','score','retained']); r.to_csv(out/'robust_candidates.csv',index=False); pd.DataFrame(details).to_csv(out/'robust_by_model.csv',index=False); passing=r[r.passes]; best=(passing if len(passing) else r.sort_values('score')).iloc[0]; pd.DataFrame({'HOLE_ID':best.retained.split()}).to_csv(out/('recommended_subset.csv' if best.passes else 'best_nonpassing_subset.csv'),index=False); (out/'settings.json').write_text(json.dumps(dict(folds=folds,fold_source=source,kernels=full,limits=limits,search='restricted close-pair candidates and single deletions',passing=bool(best.passes)),indent=2,default=str)); print(summary.to_string(index=False)); print(best.to_string())
if __name__=='__main__': main()
