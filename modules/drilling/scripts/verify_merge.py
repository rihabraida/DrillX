import time,json,tempfile
from pathlib import Path
from fastapi.testclient import TestClient
from drillx.presentation.api import create_app
with tempfile.TemporaryDirectory() as d:
 with TestClient(create_app('data/drilling.xlsx',database=Path(d)/'db',delay=0)) as c:
  start=time.perf_counter();s=c.post('/api/replay/start',json={'delay':0}).json()
  while True:
   status=c.get('/api/status').json()
   if status['status'] in ('completed','error'):break
   time.sleep(.1)
  rows=c.get('/api/history',params={'limit':1000,'session_id':s['session_id']}).json();report={'status':status,'rows':len(rows),'seconds':time.perf_counter()-start,'geological_events':[e for r in rows for e in r['geological_events']],'quality_flags':sum(bool(r['quality_flags']) for r in rows)};print(report);Path('docs/merge_replay.json').write_text(json.dumps(report,indent=2));assert len(rows)==635 and status['status']=='completed'
