from pathlib import Path
import csv, json, os, sqlite3, subprocess, sys, uuid, time, io
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from typing import Literal
ROOT=Path(__file__).resolve().parents[1]
PLAN=ROOT/'modules/planning'
RUNS=ROOT/'results'
DB=ROOT/'database/workspace.sqlite'
app=FastAPI(title='DrillX · Exploration Workspace')
jobs={}
def connect():
    c=sqlite3.connect(DB)
    c.execute('CREATE TABLE IF NOT EXISTS decisions (id TEXT PRIMARY KEY, dataset TEXT, source TEXT, status TEXT, note TEXT, created REAL)')
    return c
def read_json(p):
    return json.loads(p.read_text()) if p.is_file() else None
def read_csv(p):
    if not p.is_file():return []
    with p.open(newline='',encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def archive(ds,mode):
    return PLAN/('retrospective' if mode=='historical' else 'prospective')/'results'/ds
def result(ds,mode,base):
    if mode=='historical':
        opt=base/'optimization'
        return {'selection':read_json(opt/'selection.json'),'refit':read_json(opt/'refit_check.json'),'map':read_csv(opt/'grid_predictions.csv'),'viewer':url(base/'voxels/views/voxel_viewer.html')}
    if mode=='simulation':
        folder=base/'simulation' if (base/'simulation').exists() else base
        return {'simulation':read_csv(folder/'simulation.csv'),'batches':read_csv(folder/'selected_batches.csv'),'audit':read_csv(folder/'variance_audit.csv'),
                'viewers':{m:url(base/'voxels'/m/'views/voxel_viewer.html') for m in ['mi','ivr']}}
    return {'plan':read_json(base/'plan.json'),'batches':read_csv(base/'recommended_batch.csv'),'candidates':read_csv(base/'candidates.csv'),'collars':read_csv(base/'existing_collars.csv')}
def url(p):
    if not p.is_file():return None
    if p.is_relative_to(RUNS):return '/output/'+p.relative_to(RUNS).as_posix()
    return '/archive/'+p.relative_to(PLAN).as_posix()
class Run(BaseModel):
    dataset:Literal['silver','phosphate']='silver'
    mode:Literal['historical','simulation','plan']='historical'
    parallel:bool=True
    method:Literal['mi','ivr']='mi'
    initial:int=Field(5,ge=2,le=45)
    rounds:int=Field(6,ge=1,le=45)
    batch:int=Field(1,ge=1,le=20)
    fold:int=Field(1,ge=1,le=5)
    seed:int=Field(42,ge=0,le=1000000)
    update:Literal['fixed','refit']='fixed'
    target:float=Field(.8,gt=0,le=1)
    side:float=Field(1000,gt=0,le=10000)
    spacing:float=Field(100,gt=0,le=10000)
    min_spacing:float=Field(50,ge=0)
    relative_gain:float=Field(.1,ge=0,le=1)
    inside_hull:bool=True
    data_version:str|None=None
@app.get('/api/health')
def health():return {'status':'ok'}
@app.get('/api/data/{ds}/{mode}')
def data(ds:Literal['silver','phosphate'],mode:Literal['historical','simulation']):
    return result(ds,mode,archive(ds,mode))
@app.get('/api/benchmarks/{ds}')
def bench(ds:Literal['silver','phosphate']):
    b=PLAN/'retrospective/benchmarks'
    folder=b/('optimization_'+ds)
    files=[*folder.glob('*.png')]
    if ds=='silver':files+=list((b/'estimation_silver').glob('*.png'))+list((PLAN/'prospective/benchmarks/historical_silver').glob('*.png'))
    return {'charts':[{'name':p.stem.replace('_',' ').title(),'url':url(p)} for p in files],
            'optimization':read_csv(folder/('summary.csv' if ds=='silver' else 'comparison.csv')),
            'estimation':read_csv(b/'estimation_silver/comparison.csv') if ds=='silver' else []}
class Snapshot(BaseModel):
    composites:str=Field(min_length=20,max_length=10_000_000)
    collars:str=Field(min_length=20,max_length=2_000_000)
    note:str=Field(min_length=1,max_length=500)
def snapshot_path(ds,version):
    if not version or len(version)!=32 or any(x not in "0123456789abcdef" for x in version):raise HTTPException(422,"Invalid data version.")
    folder=ROOT/'database'/'assays'/ds/version
    if not (folder/'metadata.json').is_file():raise HTTPException(404,"Measured snapshot not found.")
    return folder
@app.post('/api/snapshots/{ds}')
def save_snapshot(ds:Literal['silver','phosphate'],s:Snapshot):
    import pandas as pd
    import numpy as np
    try:
        d=pd.read_csv(io.StringIO(s.composites)); c=pd.read_csv(io.StringIO(s.collars))
        grade='AG_GT' if ds=='silver' else 'BPL';z='Z_M' if ds=='silver' else 'Z_FLAT_M'
        cols=['FROM_M','TO_M','X_M','Y_M',z,grade]
        if not set(['HOLE_ID',*cols])<=set(d) or not set(['HOLE_ID','X_M','Y_M','TOTAL_DEPTH_M'])<=set(c):raise ValueError('Missing official dataset columns.')
        if d.HOLE_ID.isna().any() or c.HOLE_ID.isna().any() or c.HOLE_ID.duplicated().any() or not set(d.HOLE_ID)<=set(c.HOLE_ID):raise ValueError('Invalid/missing borehole IDs or duplicate collars.')
        vals=d[cols].apply(pd.to_numeric,errors='raise')
        cv=c[['X_M','Y_M','TOTAL_DEPTH_M']].apply(pd.to_numeric,errors='raise')
        if not np.isfinite(vals.to_numpy()).all() or not np.isfinite(cv.to_numpy()).all() or (vals[grade]<=0).any() or (vals.TO_M<=vals.FROM_M).any() or (vals.FROM_M<0).any() or (cv.TOTAL_DEPTH_M<=0).any():raise ValueError('Measurements must be finite, with positive grades and valid depth intervals.')
        if d.duplicated(['HOLE_ID','FROM_M','TO_M']).any():raise ValueError('Duplicate composite intervals.')
        depths=c.set_index('HOLE_ID').TOTAL_DEPTH_M
        if (vals.TO_M>d.HOLE_ID.map(depths).astype(float)+1e-6).any():raise ValueError('Composite extends beyond its collar depth.')
        xy=cv.loc[c.HOLE_ID.isin(d.HOLE_ID),['X_M','Y_M']].to_numpy()
        if len(xy)<3 or np.linalg.matrix_rank(xy-xy.mean(axis=0))<2:raise ValueError('At least 3 non-collinear measured boreholes are required.')
    except Exception as e:raise HTTPException(422,str(e))
    version=uuid.uuid4().hex
    folder=ROOT/'database'/'assays'/ds/version;folder.mkdir(parents=True)
    d.to_csv(folder/'composites.csv',index=False);c.to_csv(folder/'collars.csv',index=False)
    meta={'id':version,'dataset':ds,'note':s.note,'holes':int(d.HOLE_ID.nunique()),'composites':len(d),'created':time.time()}
    (folder/'metadata.json').write_text(json.dumps(meta,indent=2))
    return meta
@app.get('/api/snapshots/{ds}')
def snapshots(ds:Literal['silver','phosphate']):
    folder=ROOT/'database'/'assays'/ds
    return sorted([read_json(p) for p in folder.glob('*/metadata.json')],key=lambda x:x['created'],reverse=True)
@app.post('/api/run')
def launch(p:Run):
    if any(j['proc'].poll() is None for j in jobs.values()):raise HTTPException(409,'A planning job is already running.')
    if p.mode=='plan' and ((p.side/p.spacing)>25 or abs(round(p.side/p.spacing)-p.side/p.spacing)>1e-8):
        raise HTTPException(422,'Spacing must divide the side exactly, with no more than 25 cells per side.')
    if p.mode=='simulation' and p.initial>=(16 if p.dataset=='silver' else 42):raise HTTPException(422,'Initial set must leave a candidate pool after the held-out fold.')
    if p.data_version:
        if p.mode!='plan':raise HTTPException(422,'Measured snapshots are supported in batch planning only.')
        snapshot_path(p.dataset,p.data_version)
    ident=uuid.uuid4().hex;out=RUNS/ident;out.mkdir(parents=True)
    config=p.model_dump();(out/'settings.json').write_text(json.dumps(config,indent=2))
    env={**os.environ,'PYTHONUNBUFFERED':'1','OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1','MPLBACKEND':'Agg'}
    with (out/'run.log').open('w') as log:
        proc=subprocess.Popen([sys.executable,str(ROOT/'backend/runner.py'),p.mode,str(ROOT),str(out),json.dumps(config)],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,env=env)
    jobs[ident]={'proc':proc,'config':config}
    return {'id':ident}
@app.get('/api/runs/{ds}')
def runs(ds:Literal['silver','phosphate']):
    out=[]
    for p in RUNS.glob('*/settings.json'):
        config=read_json(p)
        if config and config['dataset']==ds and (p.parent/'completed.json').is_file():
            out.append({'id':p.parent.name,'mode':config['mode'],'created':p.stat().st_mtime})
    return sorted(out,key=lambda x:x['created'],reverse=True)
@app.get('/api/jobs/{ident}')
def job(ident:str):
    if len(ident)!=32 or not all(x in '0123456789abcdef' for x in ident):raise HTTPException(404)
    out=RUNS/ident
    config=read_json(out/'settings.json')
    if config is None:raise HTTPException(404)
    proc=jobs.get(ident,{}).get('proc')
    code=proc.poll() if proc else None
    if proc is None:status='complete' if (out/'completed.json').is_file() else 'interrupted'
    else:status='running' if code is None else ('complete' if code==0 else 'failed')
    log=(out/'run.log').read_text(errors='replace')[-6000:] if (out/'run.log').exists() else ''
    return {'id':ident,'status':status,'log':log,'config':config,'result':result(config['dataset'],config['mode'],out) if status=='complete' else None}
class Decision(BaseModel):
    dataset:Literal['silver','phosphate']
    source:str=Field(max_length=200)
    status:Literal['approved','revision_requested']
    note:str=Field(min_length=1,max_length=2000)
@app.post('/api/decisions')
def save_decision(d:Decision):
    with connect() as c:c.execute('INSERT INTO decisions VALUES(?,?,?,?,?,?)',(uuid.uuid4().hex,d.dataset,d.source,d.status,d.note,time.time()))
    return {'saved':True}
@app.get('/api/decisions/{ds}')
def decisions(ds:Literal['silver','phosphate']):
    with connect() as c:
        c.row_factory=sqlite3.Row
        return [dict(x) for x in c.execute('SELECT * FROM decisions WHERE dataset=? ORDER BY created DESC',(ds,))]
@app.get('/')
def index():return FileResponse(ROOT/'frontend/index.html')
app.mount('/assets',StaticFiles(directory=ROOT/'frontend'),name='assets')
app.mount('/archive',StaticFiles(directory=PLAN),name='archive')
app.mount('/output',StaticFiles(directory=RUNS),name='output')
