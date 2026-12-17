"""Unsupervised screening; residuals use independent peer predictions per sensor."""
import numpy as np
from sklearn.ensemble import IsolationForest, RandomForestRegressor
from math import isfinite
from drillx.domain.results import AnomalyResult, Status
KEYS=('penetration_rate','rotation','thrust','torque','rotation_pressure','injection_flow','injection_pressure','fluid_return','vibration','fuel_consumption')
class ContextualDetector:
    def __init__(self, contamination=.03): self.contamination=contamination
    def fit(self, X):
        X=np.asarray(X); self.peers=[]; self.scales=[]
        for i in range(X.shape[1]):
            others=np.delete(X,i,axis=1); model=RandomForestRegressor(n_estimators=60,min_samples_leaf=5,random_state=42,n_jobs=1).fit(others,X[:,i]); self.peers.append(model)
            self.scales.append(max(np.median(abs(X[:,i]-model.predict(others)))*1.4826,np.std(X[:,i])*.1,1e-6))
        self.global_model=IsolationForest(n_estimators=150,contamination=self.contamination,random_state=42).fit(X)
        self.context_model=IsolationForest(n_estimators=150,contamination=self.contamination,random_state=42).fit(self.residuals(X)); return self
    def residuals(self,X):
        return np.column_stack([(X[:,i]-m.predict(np.delete(X,i,axis=1)))/self.scales[i] for i,m in enumerate(self.peers)])
    def detect(self,c):
        v=[c.measurement.parameters.get(k) for k in KEYS]
        if c.operating_state!='drilling' or any(x is None or not isfinite(x) for x in v): return AnomalyResult(Status.UNAVAILABLE,'Incomplete or non-drilling input','peer-if-v1')
        X=np.array([v]); r=self.residuals(X); score=float(-self.context_model.decision_function(r)[0]); baseline=float(-self.global_model.decision_function(X)[0]); lith=c.results.get('lithology')
        return AnomalyResult(Status.AVAILABLE,'Peer-conditioned residual screening; geology is supporting context','peer-if-v1',score,score>0,baseline,tuple(KEYS[i] for i in np.argsort(abs(r[0]))[::-1][:3]),str(lith.status) if lith else 'unavailable')
