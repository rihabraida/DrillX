from dataclasses import replace
from uuid import uuid4
from datetime import datetime,timezone
from drillx.application.streaming import StreamResult
from drillx.application.rules.operational import DecisionTracker,FaultRule
from drillx.presentation.serialization import serialize
import json
FAULTS={'fluid':{'fluid_return':10},'clog':{'injection_pressure':60},'stuck':{'penetration_rate':.3,'torque':420},'sensor':{'vibration':None},'tilt':{'inclination':-83}}
class Session:
    def __init__(self,app,config,mode):
        self.id=str(uuid4());self.app=app;self.mode=mode;self.seen={};self.last={};cfg=json.loads((config/'fault_rules.json').read_text());geo=json.loads((config/'geological_targets.json').read_text());self.tracker=DecisionTracker([FaultRule(**r) for r in cfg['rules']],geo['rules'] if geo['enabled'] else [],cfg['confirmation'])
    def process(self,m):
        if m.measurement_id in self.seen:
            old,p=self.seen[m.measurement_id]
            if old!=m:raise ValueError('Conflicting measurement ID')
            return p,False
        key=(m.machine_id,m.borehole_id);old=self.last.get(key)
        if old and (m.depth_from<old.depth_to or m.timestamp<=old.timestamp):raise ValueError('Overlapping or out-of-order measurement')
        c,errors=self.app.execute(m);p=serialize(StreamResult(c,datetime.now(timezone.utc),errors));p.update(self.tracker.evaluate(c));p["recommendations"].extend({"strategy":a["code"],"message":a["message"],"evidence":[a["code"]]} for a in p["alerts"] if a["code"] in {r.code for r in self.tracker.rules});p.update(session_id=self.id,mode=self.mode);self.last[key]=m;self.seen[m.measurement_id]=(m,p);return p,True
