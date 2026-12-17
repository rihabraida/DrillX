from dataclasses import asdict

def serialize(result):
    c=result.context;m=c.measurement
    return dict(mode='replay',measurement_id=m.measurement_id,machine_id=m.machine_id,borehole_id=m.borehole_id,depth_from=m.depth_from,depth_to=m.depth_to,timestamp=m.timestamp.isoformat(),received_at=result.received_at.isoformat(),parameters=dict(m.parameters),features=c.features,results={k:asdict(v) for k,v in c.results.items()},operating_state=c.operating_state,quality_flags=c.quality_flags,alerts=[asdict(a) for a in c.alerts],recommendations=[asdict(r) for r in c.recommendations],subscriber_errors=[str(e) for e in result.subscriber_errors])
