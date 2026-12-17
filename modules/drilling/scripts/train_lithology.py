import argparse,json
from pathlib import Path
from collections import Counter
import numpy as np
import joblib,sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import LeaveOneGroupOut
from sklearn.metrics import accuracy_score,f1_score,confusion_matrix,classification_report
from openpyxl import load_workbook
from drillx.bootstrap import build_analytics_application,load_parameters
from drillx.infrastructure.ingestion.excel import ExcelDataSource
from drillx.application.analytics.lithology import FEATURES,KEYS,vector,SignatureMatcher,HybridLithologyClassifier
from drillx.infrastructure.ml.lithology import RandomForestEvidence
from drillx.domain.results import Status

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('workbook'); parser.add_argument('--config',default='config'); parser.add_argument('--timezone',required=True); args=parser.parse_args()
    config=Path(args.config); w=load_workbook(args.workbook,read_only=True,data_only=True)
    rows=iter(w['Mesures (simulées)'].values); h=next(rows); labels={(r[0],r[1],r[2]):r[h.index('Lithologie (log géologue)')] for r in rows if r[0]}
    rows=iter(w['Signatures litho'].values); next(rows); signatures={r[0]:{k:list(map(float,r[i+2].split(' – '))) for i,k in enumerate(KEYS)} for r in rows if r[0]}; w.close()
    app=build_analytics_application(config,include_lithology=False); source=ExcelDataSource(args.workbook,load_parameters(config/'parameters.json'),machine_id=json.loads((config/'machine.json').read_text())['machine_id'],source_timezone=args.timezone,delay=0)
    X=[]; y=[]; groups=[]
    for m in source.read():
        c,_=app.execute(m); v=vector(c); X.append([v[k] for k in FEATURES]); y.append(labels[m.borehole_id,m.depth_from,m.depth_to]); groups.append(m.borehole_id)
    X=np.array(X,dtype=float); y=np.array(y); groups=np.array(groups); classes=sorted(signatures)
    assert np.isfinite(X).all() and set(y)==set(classes)
    def model(): return RandomForestClassifier(n_estimators=200,class_weight='balanced',random_state=42,n_jobs=1,min_samples_leaf=2)
    rf=[]; sig=[]; truth=[]; identified=[]; correct=[]; covered=[]; states=Counter(); folds=[]
    for train,test in LeaveOneGroupOut().split(X,y,groups):
        m=model().fit(X[train],y[train]); bounds={label:{k:np.quantile(X[train][y[train]==label,i],[.1,.9]).tolist() for i,k in enumerate(KEYS)} for label in sorted(set(y[train]))}; matcher=SignatureMatcher(bounds); hybrid=HybridLithologyClassifier(matcher,RandomForestEvidence(m)); pred=m.predict(X[test]); rf.extend(pred); truth.extend(y[test]); folds.append({'borehole':groups[test[0]],'n':len(test),'rf_accuracy':accuracy_score(y[test],pred),'rf_macro_f1':f1_score(y[test],pred,average='macro',zero_division=0)})
        for row,label in zip(X[test],y[test]):
            v=dict(zip(FEATURES,row)); s=matcher.scores(v); p=hybrid.model.scores(v); sig.append(max(s,key=s.get)); r=hybrid.decide(s,p); states[r.status.value]+=1; covered.append(label in r.candidates)
            if r.status==Status.AVAILABLE: identified.append(label); correct.append(r.candidates[0])
    report={'n':len(y),'classes':classes,'features':list(FEATURES),'folds':folds,'rf_accuracy':accuracy_score(truth,rf),'rf_macro_f1':f1_score(truth,rf,average='macro'),'signature_accuracy':accuracy_score(truth,sig),'signature_macro_f1':f1_score(truth,sig,average='macro'),'rf_confusion_matrix':confusion_matrix(truth,rf,labels=classes).tolist(),'rf_per_class':classification_report(truth,rf,labels=classes,output_dict=True,zero_division=0),'hybrid_states':dict(states),'hybrid_coverage':len(identified)/len(y),'hybrid_identified_accuracy':accuracy_score(identified,correct) if identified else None,'hybrid_candidate_coverage':sum(covered)/len(y)}
    (config/'lithology.json').write_text(json.dumps({'signatures':signatures,'min_signature':.35,'min_probability':.55,'margin':.15},ensure_ascii=False,indent=2)); Path('models').mkdir(exist_ok=True); joblib.dump({'model':model().fit(X,y),'features':FEATURES,'sklearn':sklearn.__version__},'models/lithology.joblib',compress=3); Path('docs/lithology_validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)); print(json.dumps({k:v for k,v in report.items() if k not in ('rf_confusion_matrix','rf_per_class','features','classes')},indent=2))
if __name__=='__main__': main()
