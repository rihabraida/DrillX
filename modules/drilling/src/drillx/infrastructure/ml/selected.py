import numpy as np
from sklearn.ensemble import IsolationForest
from drillx.infrastructure.ml.anomaly import ContextualDetector,KEYS
from drillx.domain.results import AnomalyResult,Status
class SelectedDetector:
    def __init__(self,mode): self.mode=mode;self.threshold=0
    def fit(self,X):
        self.indices=[i for i,k in enumerate(KEYS) if k!='rotation_pressure'] if self.mode=='teammate' else list(range(len(KEYS)))
        if self.mode=='context': self.model=ContextualDetector().fit(X)
        else: self.model=IsolationForest(n_estimators=300 if self.mode=='teammate' else 150,random_state=42).fit(X[:,self.indices])
        return self
    def scores(self,X):
        if self.mode=='context': return -self.model.context_model.score_samples(self.model.residuals(X))
        return -self.model.score_samples(X[:,self.indices])
    def detect(self,c):
        v=[c.measurement.parameters.get(k) for k in KEYS]
        if c.operating_state!='drilling' or any(x is None for x in v):return AnomalyResult(Status.UNAVAILABLE,'Incomplete or non-drilling input','selected-v2')
        X=np.array([v]);score=float(self.scores(X)[0]);keys=tuple(KEYS[i] for i in np.argsort(abs(self.model.residuals(X)[0]))[::-1][:3]) if self.mode=='context' else ()
        return AnomalyResult(Status.AVAILABLE,self.mode+' screening','selected-v2',score,score>self.threshold,None,keys)
