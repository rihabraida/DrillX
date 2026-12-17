from statistics import median
from drillx.domain.results import ChangeResult, Status
from drillx.domain.alert import Alert, Severity
from drillx.domain.maintenance import MaintenanceRecommendation
from drillx.application.context import ProcessingContext
class HardnessChangeDetector:
    def __init__(self, repository, estimator, window_m=2.5, relative=.6, absolute_mpa=15, min_history=3):
        self.repo,self.estimator,self.window,self.relative,self.absolute,self.minimum=repository,estimator,window_m,relative,absolute_mpa,min_history
    def detect(self,c):
        m=c.measurement; h=c.results.get('hardness'); values=[]
        if not h or h.ucs_mpa is None: return ChangeResult(Status.UNAVAILABLE,'No hardness','change-v1')
        for old in self.repo.get_recent(m.machine_id,m.borehole_id,2**31-1):
            if old.timestamp<m.timestamp and m.depth_from-self.window<old.depth_to<=m.depth_from:
                v=self.estimator.estimate(ProcessingContext(old,operating_state='drilling')).ucs_mpa
                if v is not None: values.append(v)
        if len(values)<self.minimum: return ChangeResult(Status.UNAVAILABLE,'Insufficient history','change-v1')
        base=median(values); delta=h.ucs_mpa-base; rel=delta/max(base,1e-6)
        return ChangeResult(Status.AVAILABLE,'Compared with prior depth median','change-v1',abs(delta)>=self.absolute and abs(rel)>=self.relative,rel,delta,base)
class ChangeProcessor:
    requires=frozenset({'hardness'}); provides=frozenset({'change'})
    def __init__(self,detector): self.detector=detector
    def process(self,c): c.results['change']=self.detector.detect(c); return c
class LimitRule:
    def __init__(self,limits): self.limits=limits
    def evaluate(self,c):
        out=[]
        for k,bounds in self.limits.items():
            v=c.measurement.parameters.get(k)
            if v is not None and (('min' in bounds and v<bounds['min']) or ('max' in bounds and v>bounds['max'])): out.append(Alert('limit:'+k,Severity.CRITICAL,f'{k}: configured limit exceeded ({v})'))
        return out
class AnalyticalRule:
    def evaluate(self,c):
        out=[]; a=c.results.get('anomaly'); h=c.results.get('change')
        if a and a.anomalous: out.append(Alert('anomaly',Severity.WARNING,'Unusual peer-conditioned sensor behavior; investigate'))
        if h and h.changed: out.append(Alert('hardness_change',Severity.INFO,'Abrupt estimated hardness change; possible geological transition'))
        return out
class AlertProcessor:
    requires=frozenset({'anomaly','change'}); provides=frozenset({'alerts'})
    def __init__(self,engine): self.engine=engine
    def process(self,c): c.alerts.extend(self.engine.evaluate(c)); return c
class SensorMaintenance:
    def __init__(self,key,message): self.key,self.message=key,message
    def analyze(self,c):
        a=c.results.get('anomaly')
        if a and a.anomalous and self.key in a.abnormal_parameters: return [MaintenanceRecommendation(self.key,self.message,(self.key,'anomaly'))]
        return []
class MaintenanceProcessor:
    requires=frozenset({'alerts'}); provides=frozenset({'maintenance'})
    def __init__(self,engine): self.engine=engine
    def process(self,c): c.recommendations.extend(self.engine.analyze(c)); return c
