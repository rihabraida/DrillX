"""Reconstruct the team's actual replay posteriors for physical voxel visualization."""
from pathlib import Path
import json
import pandas as pd
from threadpoolctl import threadpool_limits
from estimation.gp import fit,condition
from geological_model.blocks import load_data,export
from geological_model.views import generate

def voxels(dataset,folder,out,method):
    folder=Path(folder);out=Path(out)
    split=json.loads((folder/'split.json').read_text())
    if split.get('model')!='Hybrid':raise ValueError('Expected team Hybrid GP')
    d,c=load_data(dataset)
    initial=split['initial'];test=split['test']; known=list(initial)
    batches=pd.read_csv(folder/'selected_batches.csv')
    chosen=batches[batches.method==method].sort_values(['campaign','rank'])
    history=pd.read_csv(folder/'simulation.csv')
    history=history[history.method==method].sort_values('round')
    if history.empty:raise ValueError('Method not present in simulation')
    init=d[d.HOLE_ID.isin(initial)]
    with threadpool_limits(limits=1):
        gp0,m0=fit(init,'Hybrid');gp,mean=gp0,m0
        for campaign,batch in chosen.groupby('campaign'):
            known.extend(batch.hole.astype(str).tolist())
            if len(set(known))!=len(known) or set(known)&set(test):raise ValueError('Invalid replay membership')
            train=d[d.HOLE_ID.isin(known)]
            gp,mean=condition(train,gp,mean) if split['update']=='fixed' else fit(train,'Hybrid')
        if len(known)!=int(history.iloc[-1].retained):raise ValueError('Selection and simulation counts differ')
        train=d[d.HOLE_ID.isin(known)]
        geometry=d[d.HOLE_ID.isin(initial+split['candidate_ids'])]
        meta=dict(dataset=dataset,mode='historical_replay',method=method,model='Original team Hybrid GP',initial=initial,added=known[len(initial):],known=known,test=test,update=split['update'],
                  warning=('Historical prealigned BPL coordinates; exploratory model, not independent geological validation.' if dataset=='phosphate' else 'Historical replay; test grades excluded. Grade thresholds only change display.'))
        export(dataset,d,c,geometry,[('initial',gp0,m0,init),('after',gp,mean,train)],out,meta)
        generate(dataset,out/'blocks.csv',out/'views',html_only=True)
