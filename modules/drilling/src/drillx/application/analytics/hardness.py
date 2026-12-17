from math import pi, isfinite
from bisect import bisect_right
from drillx.domain.results import HardnessResult, Status

class MechanicalSpecificEnergyEstimator:
    def __init__(self, machine, thresholds=(5,25,50,100), labels=('Très tendre','Tendre','Moyennement dure','Dure','Très dure')):
        self.machine = machine
        self.thresholds, self.labels = tuple(thresholds), tuple(labels)
        if len(self.labels)!=len(self.thresholds)+1 or any(not isfinite(x) or x<=0 for x in self.thresholds) or sorted(set(self.thresholds))!=list(self.thresholds):
            raise ValueError('Invalid hardness classification')
    def estimate(self, context):
        m = context.measurement
        def unavailable(reason): return HardnessResult(Status.UNAVAILABLE,reason,version='mse-v1')
        if m.machine_id != self.machine.machine_id: return unavailable('machine_geometry_not_configured')
        if context.operating_state != 'drilling': return unavailable('not_confirmed_drilling')
        v,n,f,t = (m.parameters.get(k) for k in ('penetration_rate','rotation','thrust','torque'))
        if any(x is None or x<=0 for x in (v,n,f,t)): return unavailable('invalid_drilling_inputs')
        a = pi/4*(self.machine.outer_diameter_m**2-self.machine.inner_diameter_m**2)
        try: mse = (f*1000/a + 2*pi*(n/60)*t/(a*(v/3600)))/1e6
        except (ZeroDivisionError, OverflowError): return unavailable('numerical_error')
        ucs = self.machine.efficiency*mse
        if not isfinite(mse) or not isfinite(ucs): return unavailable('numerical_error')
        return HardnessResult(Status.AVAILABLE,version='mse-v1',ucs_mpa=ucs,mse_mpa=mse,hardness_class=self.labels[bisect_right(self.thresholds,ucs)])

class HardnessProcessor:
    requires = frozenset({'features'})
    provides = frozenset({'hardness'})
    def __init__(self, estimator): self.estimator = estimator
    def process(self, context):
        result = self.estimator.estimate(context)
        context.results['hardness'] = result
        if result.status == Status.AVAILABLE:
            if result.mse_mpa is not None: context.features['mse_mpa'] = result.mse_mpa
            if result.ucs_mpa is not None: context.features['ucs_mpa'] = result.ucs_mpa
        return context
