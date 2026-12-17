import argparse,asyncio,json
from contextlib import asynccontextmanager,suppress
from pathlib import Path
from dataclasses import replace
from datetime import datetime
from fastapi import FastAPI,WebSocket,WebSocketDisconnect,Query,HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from drillx.bootstrap import build_monitoring_application,load_parameters
from drillx.infrastructure.ingestion.excel import ExcelDataSource
from drillx.infrastructure.history import HistoryStore
from drillx.domain.measurement import DrillingMeasurement
from drillx.presentation.session import Session,FAULTS

def create_app(workbook,config=Path('config'),database='drillx.sqlite',delay=1,timezone='Africa/Casablanca'):
    config=Path(config);state={'status':'ready','count':0,'error':None};clients=set();rows=[];selected=[];session=None;live=None;fault=None;cursor=0;speed=delay
    def new(mode):return Session(build_monitoring_application(config),config,mode)
    def publish(s,m):
        p,fresh=s.process(m)
        if fresh:
            p['seq']=app.state.store.append(p)
            for q in tuple(clients):
                if q.full():q.get_nowait()
                q.put_nowait(p)
        return p
    @asynccontextmanager
    async def lifespan(app):
        nonlocal rows,live
        app.state.store=HistoryStore(database)
        try:rows=list(ExcelDataSource(workbook,load_parameters(config/'parameters.json'),machine_id=json.loads((config/'machine.json').read_text())['machine_id'],source_timezone=timezone,delay=0).read())
        except Exception as e:state.update(status='error',error=str(e))
        live=new('external')
        async def replay():
            nonlocal cursor,fault
            while True:
                if state['status']=='running':
                    try:
                        if cursor>=len(selected):state['status']='completed';continue
                        m=selected[cursor]
                        if fault and fault['at']<=cursor<fault['at']+fault['duration']:m=replace(m,parameters={**m.parameters,**FAULTS[fault['scenario']]})
                        publish(session,m);cursor+=1;state['count']=cursor
                        if cursor==len(selected):state['status']='completed'
                    except Exception as e:state.update(status='error',error=str(e))
                    await asyncio.sleep(max(speed,.001))
                else:await asyncio.sleep(.02)
        task=asyncio.create_task(replay())
        try:yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):await task
            app.state.store.close()
    app=FastAPI(title='DrillX 2.0',lifespan=lifespan)
    app.mount('/static',StaticFiles(directory=Path(__file__).with_name('static')),name='static')
    @app.get('/')
    def dashboard():return HTMLResponse(Path(__file__).with_name('dashboard.html').read_text())
    @app.get('/api/status')
    async def status():return dict(state,mode='replay',session_id=session.id if session else None)
    @app.get('/api/parameters')
    async def parameters():return json.loads((config/'parameters.json').read_text())
    @app.get('/api/boreholes')
    async def boreholes():return [{'id':k,'measurements':sum(m.borehole_id==k for m in rows),'depth':max(m.depth_to for m in rows if m.borehole_id==k)} for k in sorted({m.borehole_id for m in rows})]
    @app.post('/api/replay/start')
    async def start(body:dict):
        nonlocal session,selected,cursor,speed,fault
        if state['status'] in ('running','paused'):raise HTTPException(409,'Reset existing replay first')
        selected=[m for m in rows if body.get('borehole_id') in (None,m.borehole_id)]
        if not selected:raise HTTPException(404,'No matching measurements')
        try:speed=float(body.get('delay',delay));assert 0<=speed<=60
        except (ValueError,TypeError,AssertionError):raise HTTPException(422,'Invalid delay')
        session=new('replay');cursor=0;fault=None;state.update(status='running',count=0,error=None);return await status()
    @app.post('/api/replay/pause')
    async def pause():
        if state['status']!='running':raise HTTPException(409,'Not running')
        state['status']='paused';return await status()
    @app.post('/api/replay/resume')
    async def resume():
        if state['status']!='paused':raise HTTPException(409,'Not paused')
        state['status']='running';return await status()
    @app.post('/api/replay/reset')
    async def reset():
        nonlocal session,cursor,fault
        session=None;cursor=0;fault=None;state.update(status='ready',count=0,error=None);return await status()
    @app.post('/api/simulation/fault')
    async def inject(body:dict):
        nonlocal fault
        if state['status'] not in ('running','paused'):raise HTTPException(409,'No active replay')
        if body.get('scenario')=='normal':fault=None;return {'fault':None}
        try:
            scenario=body['scenario'];duration=int(body.get('duration',5));at=int(body.get('at',cursor));assert scenario in FAULTS and 1<=duration<=1000 and at>=cursor
        except (KeyError,ValueError,TypeError,AssertionError):raise HTTPException(422,'Invalid fault')
        fault=dict(scenario=scenario,duration=duration,at=at);return fault
    @app.post('/api/measurements')
    async def receive(body:dict):
        try:
            b=dict(body);b['timestamp']=datetime.fromisoformat(b['timestamp']);m=DrillingMeasurement(**b);return publish(live,m)
        except (ValueError,TypeError,KeyError) as e:raise HTTPException(422,str(e))
    @app.get('/api/history')
    async def history(limit:int=Query(100,ge=1,le=1000),after:int=Query(0,ge=0),session_id:str|None=None):return app.state.store.recent(limit,after,session_id)
    @app.get('/api/alerts')
    async def alerts(session_id:str|None=None):return app.state.store.events(session_id)
    @app.websocket('/ws')
    async def ws(socket:WebSocket):
        await socket.accept();q=asyncio.Queue(maxsize=100);clients.add(q)
        try:
            while True:
                receive=asyncio.create_task(socket.receive());data=asyncio.create_task(q.get());done,pending=await asyncio.wait({receive,data},timeout=1,return_when=asyncio.FIRST_COMPLETED)
                for t in pending:t.cancel()
                await asyncio.gather(*pending,return_exceptions=True)
                if receive in done and receive.result()['type']=='websocket.disconnect':break
                await socket.send_json({'type':'measurement','data':data.result()} if data in done else {'type':'status','data':await status()})
        except (WebSocketDisconnect,RuntimeError):pass
        finally:clients.discard(q)
    return app

def main():
    import uvicorn
    p=argparse.ArgumentParser();p.add_argument('workbook');p.add_argument('--delay',type=float,default=1);p.add_argument('--timezone',required=True);p.add_argument('--database',default='drillx.sqlite');p.add_argument('--port',type=int,default=8000);a=p.parse_args();uvicorn.run(create_app(a.workbook,database=a.database,delay=a.delay,timezone=a.timezone),host='127.0.0.1',port=a.port)
if __name__=='__main__':main()
