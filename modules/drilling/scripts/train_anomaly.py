import argparse,json,joblib,numpy as np
from pathlib import Path
from sklearn.model_selection import LeaveOneGroupOut
from drillx.bootstrap import load_parameters
from drillx.infrastructure.ingestion.excel import ExcelDataSource
from drillx.infrastructure.ml.anomaly import ContextualDetector,KEYS

def main():
    p=argparse.ArgumentParser();p.add_argument('workbook');p.add_argument('--timezone',required=True);a=p.parse_args(); cfg=Path('config'); settings=json.loads((cfg/'monitoring.json').read_text()); rows=list(ExcelDataSource(a.workbook,load_parameters(cfg/'parameters.json'),machine_id='DEMO',source_timezone=a.timezone,delay=0).read()); X=np.array([[m.parameters[k] for k in KEYS] for m in rows]); groups=np.array([m.borehole_id for m in rows]); folds=[]
    for tr,te in LeaveOneGroupOut().split(X,groups=groups):
        model=ContextualDetector(settings['contamination']).fit(X[tr]); clean=X[te]; scenarios={'reference':clean}
        for key,factor in [('vibration',3),('injection_pressure',2),('fluid_return',.35),('torque',2)]:
            fault=clean.copy();fault[:,KEYS.index(key)]*=factor;scenarios[key]=fault
        folds.append({'borehole':groups[te[0]],'n':len(te),'rates':{k:{'global':float(np.mean(model.global_model.predict(v)==-1)),'context':float(np.mean(model.context_model.predict(model.residuals(v))==-1))} for k,v in scenarios.items()}})
    joblib.dump(ContextualDetector(settings['contamination']).fit(X),'models/anomaly.joblib',compress=3);Path('docs/anomaly_validation.json').write_text(json.dumps(folds,indent=2));print(json.dumps(folds,indent=2))
if __name__=='__main__':main()
