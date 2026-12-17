from drillx.domain.alert import Alert,Severity
class FaultRule:
    def __init__(self,code,conditions,message): self.code,self.conditions,self.message=code,conditions,message
    def evaluate(self,c):
        p=c.measurement.parameters
        for k,op,b in self.conditions:
            v=p.get(k)
            if v is None or not (v<b if op=='lt' else v>b if op=='gt' else abs(v-b[0])>b[1]):return []
        return [Alert(self.code,Severity.WARNING,self.message)]
class DecisionTracker:
    def __init__(self,rules,targets,confirmation=3):self.rules=rules;self.targets=targets;self.confirmation=confirmation;self.states={}
    def evaluate(self,c):
        m=c.measurement;key=(m.machine_id,m.borehole_id);s=self.states.setdefault(key,{'end':None,'counts':{},'active':{},'geo':{},'time':None}); contiguous=s['end'] is not None and abs(s['end']-m.depth_from)<1e-8 and m.timestamp>s['time'];s['end']=m.depth_to;s['time']=m.timestamp
        if not contiguous:s['counts'].clear();s['geo'].clear()
        for rule in self.rules:c.alerts.extend(rule.evaluate(c))
        if c.quality_flags:c.alerts.append(Alert('sensor_error',Severity.WARNING,'Missing or invalid sensor evidence'))
        now={};events=[]
        for a in c.alerts:
            count=s['counts'].get(a.code,0)+1;severity=a.severity.value
            if severity=='warning' and count>=self.confirmation and a.code not in ('anomaly','sensor_error'):severity='critical'
            now[a.code]={'code':a.code,'severity':severity,'message':a.message,'count':count};old=s['active'].get(a.code)
            if not old or old['severity']!=severity:events.append({**now[a.code],'state':'opened' if not old else 'escalated'})
        for k,a in s['active'].items():
            if k not in now:events.append({**a,'state':'cleared' if not c.quality_flags else 'evidence_unavailable'})
        s['counts']={k:a['count'] for k,a in now.items()};s['active']=now
        lith=c.results.get('lithology');label=lith.candidates[0] if lith and lith.status=='available' and lith.candidates and not c.quality_flags else None;geo='monitoring' if label else 'uncertain';gevents=[]
        for rule in self.targets:
            t=s['geo'].setdefault(rule['id'],{'armed':False,'count':0,'reached':False})
            if label in rule['source_layers']:t.update(armed=True,count=0,reached=False)
            elif label in rule['target_layers'] and t['armed']:
                if not t['count']:t['boundary']=m.depth_from
                t['count']+=1;geo='pending_confirmation'
                if t['count']>=rule['confirmation_intervals']:
                    geo='target_reached'
                    if not t['reached']:gevents.append({'code':rule['id'],'message':rule['message'],'boundary_depth':t['boundary'],'confirmation_depth':m.depth_to});t['reached']=True
            else:t.update(armed=False,count=0,reached=False)
        machine='critical' if any(a['severity']=='critical' for a in now.values()) else 'data_unavailable' if c.quality_flags else 'warning' if any(a['severity']=='warning' for a in now.values()) else 'normal'
        return dict(machine_status=machine,geological_status=geo,alerts=list(now.values()),alert_events=events,geological_events=gevents)
