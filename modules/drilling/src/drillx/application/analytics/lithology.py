"""Geological evidence and abstention, independent of ML libraries."""
from math import exp, isfinite
from drillx.domain.results import LithologyResult, Status

KEYS = ('penetration_rate','rotation','thrust','torque','injection_pressure','vibration','fuel_consumption','mse_mpa','ucs_mpa')
FEATURES = KEYS + ('rotation_pressure','injection_flow','fluid_return','penetration_mm_per_rev','rotary_power_kw','fuel_l_per_m','fluid_loss_pct','injection_resistance_bar_min_per_l','torque_to_thrust_m')

def vector(context):
    values = {**context.measurement.parameters, **context.features}
    return {k: values.get(k) for k in FEATURES}

class SignatureMatcher:
    def __init__(self, signatures):
        self.signatures = signatures
        if not signatures or any(set(s)!=set(KEYS) or any(not isfinite(a) or not isfinite(b) or a>b for a,b in s.values()) for s in signatures.values()):
            raise ValueError('Invalid signature intervals')
    def scores(self, values):
        return {label: exp(-sum((max(a-values[k],0,values[k]-b)/max(b-a,abs(a)*.05,1e-6))**2 for k,(a,b) in bounds.items())/len(bounds)) for label,bounds in self.signatures.items()}

class HybridLithologyClassifier:
    def __init__(self, matcher, model, min_signature=.35, min_probability=.55, margin=.15):
        self.matcher,self.model=matcher,model
        self.min_signature,self.min_probability,self.margin=min_signature,min_probability,margin
    def predict(self, context):
        v=vector(context)
        if context.operating_state!='drilling' or any(x is None or not isfinite(x) for x in v.values()):
            return LithologyResult(Status.UNAVAILABLE,'Incomplete or non-drilling input','hybrid-v1')
        s=self.matcher.scores(v); p=self.model.scores(v)
        return self.decide(s,p)
    def decide(self,s,p):
        scores={k:.5*s[k]+.5*p.get(k,0) for k in s}
        ranked=sorted(scores,key=lambda k:(-scores[k],k)); top=ranked[0]
        details=dict(version='hybrid-v1',signature_scores=s,model_scores=p,combined_scores=scores)
        if max(s.values())<self.min_signature:
            return LithologyResult(Status.UNAVAILABLE,'Outside reference signatures',**details)
        pair={'Marne','Marne phosphatée'}
        if top in pair and pair <= s.keys():
            return LithologyResult(Status.AMBIGUOUS,'Mechanical signatures cannot reliably separate marls',candidates=tuple(k for k in ranked if k in pair),**details)
        if p.get(top,0)<self.min_probability or s[top]<self.min_signature or (len(ranked)>1 and scores[top]-scores[ranked[1]]<self.margin) or max(p,key=p.get)!=top:
            return LithologyResult(Status.AMBIGUOUS,'Insufficient agreement or separation',candidates=tuple(ranked[:2]),**details)
        return LithologyResult(Status.AVAILABLE,candidates=(top,),**details)

class LithologyProcessor:
    requires=frozenset({'hardness','features'})
    provides=frozenset({'lithology'})
    def __init__(self,classifier): self.classifier=classifier
    def process(self,context):
        context.results['lithology']=self.classifier.predict(context)
        return context
