import json,joblib,numpy as np,sklearn
from pathlib import Path
from sklearn.ensemble import RandomForestClassifier,IsolationForest
from sklearn.model_selection import LeaveOneGroupOut
from sklearn.metrics import accuracy_score,f1_score,classification_report,confusion_matrix
from openpyxl import load_workbook
from drillx.bootstrap import build_analytics_application,load_parameters
from drillx.infrastructure.ingestion.excel import ExcelDataSource
from drillx.application.analytics.lithology import FEATURES,vector
from drillx.infrastructure.ml.anomaly import KEYS,ContextualDetector
from drillx.infrastructure.ml.selected import SelectedDetector
C=Path('config'); W='data/drilling.xlsx'; SHORT=tuple(k for k in KEYS if k!='rotation_pressure')
def main():
 w=load_workbook(W,read_only=True,data_only=True);it=iter(w['Mesures (simulées)'].values);h=next(it);labels={(r[0],r[1],r[2]):r[h.index('Lithologie (log géologue)')] for r in it if r[0]};w.close()
 app=build_analytics_application(C);rows=list(ExcelDataSource(W,load_parameters(C/'parameters.json'),machine_id='DEMO',source_timezone='Africa/Casablanca',delay=0).read());X=np.array([[v[k] for k in FEATURES] for v in (vector(app.execute(m)[0]) for m in rows)]);A=np.array([[m.parameters[k] for k in KEYS] for m in rows]);y=np.array([labels[m.borehole_id,m.depth_from,m.depth_to] for m in rows]);g=np.array([m.borehole_id for m in rows]);splits=list(LeaveOneGroupOut().split(X,y,g));report={'n':len(y),'classes':sorted(set(y)),'rf':{},'anomaly':{}}
 specs={'ours':(FEATURES,200,2),'teammate':(SHORT,300,1)}
 for name,(fs,n,leaf) in specs.items():
  ix=[FEATURES.index(k) for k in fs];truth=[];pred=[];folds=[]
  for tr,te in splits:
   m=RandomForestClassifier(n_estimators=n,min_samples_leaf=leaf,class_weight='balanced',random_state=42,n_jobs=1).fit(X[tr][:,ix],y[tr]);p=m.predict(X[te][:,ix]);truth.extend(y[te]);pred.extend(p);folds.append({'hole':g[te[0]],'accuracy':accuracy_score(y[te],p),'macro_f1':f1_score(y[te],p,average='macro')})
  report['rf'][name]={'accuracy':accuracy_score(truth,pred),'macro_f1':f1_score(truth,pred,average='macro'),'per_class':classification_report(truth,pred,output_dict=True,zero_division=0),'confusion':confusion_matrix(truth,pred,labels=report['classes']).tolist(),'folds':folds}
 winner=max(specs,key=lambda k:report['rf'][k]['macro_f1']);fs,n,leaf=specs[winner];joblib.dump({'model':RandomForestClassifier(n_estimators=n,min_samples_leaf=leaf,class_weight='balanced',random_state=42,n_jobs=1).fit(X[:,[FEATURES.index(k) for k in fs]],y),'features':fs,'sklearn':sklearn.__version__},'models/lithology.joblib',compress=3);report['rf_selected']=winner
 Path("docs/merge_benchmark.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
 for mode in ['teammate','global','context']:
  rates={};folds=[]
  for tr,te in splits:
   calibration=[]
   for a,b in LeaveOneGroupOut().split(A[tr],groups=g[tr]):calibration.extend(SelectedDetector(mode).fit(A[tr][a]).scores(A[tr][b]))
   threshold=float(np.quantile(calibration,.97));d=SelectedDetector(mode).fit(A[tr]);scenarios={'reference':A[te]}
   for k,f in [('vibration',3),('injection_pressure',2),('fluid_return',.35),('torque',2)]:
    v=A[te].copy();v[:,KEYS.index(k)]*=f;scenarios[k]=v
   folds.append({'hole':g[te[0]],'threshold':threshold,'rates':{k:float(np.mean(d.scores(v)>threshold)) for k,v in scenarios.items()}})
   for k,v in scenarios.items():rates.setdefault(k,[]).extend((d.scores(v)>threshold).tolist())
  report['anomaly'][mode]={'rates':{k:float(np.mean(v)) for k,v in rates.items()},'folds':folds}
 feasible=[k for k,v in report['anomaly'].items() if v['rates']['reference']<=.05];winner=max(feasible or list(report['anomaly']),key=lambda k:np.mean([v for s,v in report['anomaly'][k]['rates'].items() if s!='reference']) if feasible else -report['anomaly'][k]['rates']['reference']);report['anomaly_selected']=winner
 calibration=[]
 for tr,te in splits:calibration.extend(SelectedDetector(winner).fit(A[tr]).scores(A[te]))
 d=SelectedDetector(winner).fit(A);d.threshold=float(np.quantile(calibration,.97));joblib.dump(d,'models/anomaly.joblib',compress=3);report['deployment_threshold']=d.threshold;Path('docs/merge_benchmark.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print(report['rf_selected'],report['anomaly_selected']);print({k:v['rates'] for k,v in report['anomaly'].items()})
if __name__=='__main__':main()
