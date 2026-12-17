"""Step 2: auditable univariate U–P2O5 regression with held-out depth/log testing."""
import copy
import csv
import io
import math
import statistics
import uuid
from datetime import datetime, timezone

from . import laboratory as lab
from . import lithology
from .parser import DataError
from .processing import finite

LIMITATION = ('Exploratory U–P2O5 calibration, not a certified phosphate assay. Synthetic data cannot validate a real log. '
              'A held-out depth block from one log is internal evaluation, not independent field validation. '
              'Review sample support, depth alignment, gamma calibration and site applicability with a geologist.')
DEFAULTS = {'source':'file_columns','origin':'synthetic','validation':'depth_block','test_block':5,
            'test_log_id':'','buffer_m':.1,'confirm_source_gamma':False}


def now():return datetime.now(timezone.utc).isoformat()


def log_ids(rows):
    canonical={}
    for row in rows:canonical.setdefault(row['hole_id'].casefold(),row['hole_id'])
    return sorted(canonical.values())


def current(dataset):
    return dataset.get('phosphate',{'revision':0,'calibration':{'version':0,'records':[],'source':None},
                                    'model':None,'application':None,'history':[]})


def check_revision(dataset,request):
    for key,actual in [('expected_revision',current(dataset)['revision']),('expected_processing_revision',len(dataset.get('history',[])))]:
        value=request.get(key)
        if isinstance(value,bool) or not isinstance(value,int) or value!=actual:
            raise DataError('The log or phosphate analysis changed. Reload the model view before saving.')


def import_calibration(data,filename,origin='',log_id=''):
    records,source=lab.import_records(data,filename,origin,log_id)
    if any('gamma_U_ppm' not in row for row in records):
        raise DataError('The calibration table needs gamma_U_ppm (or U (ppm)) on every row, paired with P2O5_pct. Use laboratory depth matching when U is only available in the active gamma log.')
    return records,source


def calibration_preview(records,source):
    return {'source':source,'count':len(records),'rows':records[:10],
            'origins':{origin:sum(r['origin']==origin for r in records) for origin in ('laboratory','synthetic')},
            'log_ids':log_ids(records),
            'limitation':LIMITATION}


def calibration_rows(dataset,source,origin):
    if source=='file_columns':
        records=current(dataset)['calibration']['records']
        return [{**record,'U_ppm':record['gamma_U_ppm'],'depth_m':record.get('gamma_depth_m',(record['from_m']+record['to_m'])/2)}
                for record in records if record['origin']==origin]
    if source=='laboratory_pairs':
        view=lab.laboratory_view(dataset)
        records={r['id']:r for r in view['records']}
        return [{**records[p['record_id']],'U_ppm':p['U_ppm'],'depth_m':(p['from_m']+p['to_m'])/2,
                 'gamma_samples':p['gamma_samples']} for p in view['pairs'] if p['status']=='matched' and p['origin']==origin]
    raise DataError('Choose imported paired columns or laboratory-to-gamma matching.')


def model_stale(dataset):
    model=current(dataset)['model']
    if not model:return False
    if model['settings']['source']=='laboratory_pairs':
        return model['source_processing_revision']!=len(dataset.get('history',[])) or model['source_laboratory_revision']!=lab.state_for(dataset)['revision']
    return model['calibration_version']!=current(dataset)['calibration']['version']


def view(dataset):
    data=current(dataset);model=data['model'];application=data['application']
    available={}
    for source in ('file_columns','laboratory_pairs'):
        available[source]={}
        for origin in ('laboratory','synthetic'):
            rows=calibration_rows(dataset,source,origin)
            available[source][origin]={'count':len(rows),'log_ids':log_ids(rows)}
    calibration=data['calibration']
    stale=model_stale(dataset)
    return {'revision':data['revision'],'processing_revision':len(dataset.get('history',[])),
            'laboratory_revision':lab.state_for(dataset)['revision'],'available':available,
            'calibration':calibration_preview(calibration['records'],calibration['source'])|{'version':calibration['version']},
            'model':model,'model_stale':stale,'application':application,
            'application_stale':bool(application and (stale or not model or application.get('schema_version',1)<2 or application['model_id']!=model['id'] or application['processing_revision']!=len(dataset.get('history',[])))),
            'limitation':LIMITATION}


def configure(values):
    if not isinstance(values,dict):raise DataError('Model settings must be an object.')
    result={**DEFAULTS,**values}
    if result['source'] not in ('file_columns','laboratory_pairs') or result['origin'] not in ('laboratory','synthetic'):
        raise DataError('Choose a data source and a single data origin. Laboratory and synthetic data are never mixed.')
    if result['validation'] not in ('depth_block','log_holdout'):raise DataError('Choose a depth-block test or a held-out log.')
    block=result['test_block']
    if isinstance(block,bool) or not isinstance(block,int) or not 1<=block<=5:raise DataError('Choose a test depth block from 1 to 5.')
    result['buffer_m']=finite(result['buffer_m'],'Validation depth buffer',0,10)
    result['test_log_id']=lab.text(result['test_log_id'],'Test log ID',limit=100)
    if not isinstance(result['confirm_source_gamma'],bool):raise DataError('Confirm the source of the uranium column explicitly.')
    if result['source']=='file_columns' and not result['confirm_source_gamma']:
        raise DataError('Confirm that the file U column is a gamma reading corresponding to the P2O5 sample, not a chemical uranium assay.')
    return {key:result[key] for key in DEFAULTS}


def split_rows(rows,config):
    log_ids={r['hole_id'].casefold() for r in rows}
    if config['validation']=='log_holdout':
        if len(log_ids)<2:raise DataError('At least two distinct logs are needed for a held-out-log test.')
        target=config['test_log_id'].casefold()
        if target not in log_ids:raise DataError('Choose an existing log for the independent test.')
        return [dict(r,split='test' if r['hole_id'].casefold()==target else 'train') for r in rows]
    if len(log_ids)!=1:raise DataError('For multiple logs, select a held-out-log test instead of combining depth blocks.')
    depths=sorted({r['depth_m'] for r in rows})
    if len(depths)<5:raise DataError('At least five distinct sample depths are needed for a depth-block test.')
    block=config['test_block']-1
    chosen=set(depths[len(depths)*block//5:len(depths)*(block+1)//5])
    test=[r for r in rows if r['depth_m'] in chosen]
    low=min(r['from_m'] for r in test)-config['buffer_m'];high=max(r['to_m'] for r in test)+config['buffer_m']
    result=[]
    for row in rows:
        if row['depth_m'] in chosen:role='test'
        elif row['kind']=='point':role='buffer' if low-1e-9<=row['from_m']<=high+1e-9 else 'train'
        else:role='buffer' if row['from_m']<high-1e-9 and row['to_m']>low+1e-9 else 'train'
        result.append(dict(row,split=role))
    return result


def metrics(rows):
    count=len(rows)
    if not count:return {'n':0,'mae':None,'rmse':None,'r2':None}
    errors=[row['estimated_P2O5_pct']-row['P2O5_pct'] for row in rows]
    scale=max(abs(value) for value in errors)
    mae=sum(abs(value)/count for value in errors)
    rmse=scale*math.sqrt(sum((value/scale)**2 for value in errors)/count) if scale else 0.0
    mean=sum(row['P2O5_pct']/count for row in rows)
    total=sum((row['P2O5_pct']-mean)**2 for row in rows)
    ratio=(rmse/math.sqrt(total/count)) if total>1e-18 else None
    r2=1-ratio*ratio if ratio is not None and abs(ratio)<1e150 else None
    return {'n':count,'mae':mae,'rmse':rmse,'r2':r2}


def fit(dataset,values):
    config=configure(values)
    rows=calibration_rows(dataset,config['source'],config['origin'])
    if len(rows)<20:raise DataError('At least 20 usable U–P2O5 pairs of the selected origin are required. Import paired data or add laboratory results matched to the current log.')
    points=split_rows(rows,config)
    # Matching can associate several assays with the same gamma reading. Keep test readings out of training.
    test_samples={sample for row in points if row['split']=='test' for sample in row.get('gamma_samples',[])}
    if test_samples:
        for row in points:
            if row['split']=='train' and test_samples.intersection(row.get('gamma_samples',[])):row['split']='buffer'
    training=[row for row in points if row['split']=='train'];testing=[row for row in points if row['split']=='test']
    if len(training)<10 or len(testing)<5:raise DataError('Keep at least 10 training pairs and 5 test pairs after removing overlapping samples and the depth buffer.')
    maximum=max(row['U_ppm'] for row in training)
    if maximum<=0:raise DataError('Training uranium values must vary; a constant U signal cannot define a regression.')
    x=[row['U_ppm']/maximum for row in training];y=[row['P2O5_pct'] for row in training]
    mx=sum(x)/len(x);my=sum(y)/len(y)
    xx=sum((value-mx)**2 for value in x)
    if xx<=1e-24*len(x):raise DataError('Training uranium values have too little numerical variation. Check the data and units.')
    scaled_slope=sum((a-mx)*(b-my) for a,b in zip(x,y))/xx
    slope=scaled_slope/maximum;intercept=my-scaled_slope*mx
    if not math.isfinite(slope) or not math.isfinite(intercept):raise DataError('The regression is numerically unstable. Check uranium units.')
    for row in points:
        prediction=slope*row['U_ppm']+intercept
        if not math.isfinite(prediction):raise DataError('Test uranium values are numerically incompatible with the training range. Check units.')
        row.update(estimated_P2O5_pct=prediction,residual=prediction-row['P2O5_pct'])
    result={'id':uuid.uuid4().hex,'at':now(),'status':'exploratory','origin':config['origin'],'settings':config,
            'slope':slope,'intercept':intercept,'training_U_range':[min(row['U_ppm'] for row in training),maximum],
            'training_metrics':metrics([row for row in points if row['split']=='train']),
            'test_metrics':metrics([row for row in points if row['split']=='test']),
            'buffer_count':sum(row['split']=='buffer' for row in points),'points':points,
            'source_log_ids':log_ids(rows),
            'source_processing_revision':len(dataset.get('history',[])) if config['source']=='laboratory_pairs' else None,
            'source_laboratory_revision':lab.state_for(dataset)['revision'] if config['source']=='laboratory_pairs' else None,
            'matching_settings':dict(lab.state_for(dataset)['settings']) if config['source']=='laboratory_pairs' else None,
            'calibration_version':current(dataset)['calibration']['version'] if config['source']=='file_columns' else None,
            'calibration_source':copy.deepcopy(current(dataset)['calibration']['source']) if config['source']=='file_columns' else None,
            'review':None,'limitation':LIMITATION}
    # Same held-out split for classification; neither P2O5, depth nor the test labels train it.
    result['lithology_model']=lithology.fit(points) if config['source']=='file_columns' else {'status':'unavailable','reason':'Importez les colonnes K, U, Th et une lithologie de référence dans le classeur.'}
    for row in points:
        row['predicted_lithology'],row['lithology_status']=lithology.predict(result['lithology_model'],row)
        estimate=row['estimated_P2O5_pct']
        inside=result['training_U_range'][0]-1e-9<=row['U_ppm']<=result['training_U_range'][1]+1e-9
        row['profile_P2O5_pct']=estimate if inside and 0<=estimate<=100 else None
        row['profile_status']='estimated' if row['profile_P2O5_pct'] is not None else 'outside_training_range' if not inside else 'outside_physical_range'
    return result


def apply_model(dataset,model,request,require_confirmation=True):
    if require_confirmation and request.get('confirm_application') is not True:raise DataError('Confirm that you reviewed calibration applicability before displaying estimates on this log.')
    extrapolate=request.get('allow_extrapolation',False);exclude=request.get('exclude_flagged',True)
    if not isinstance(extrapolate,bool) or not isinstance(exclude,bool):raise DataError('Prediction options must be enabled or disabled.')
    threshold=finite(request.get('threshold_pct',5),'P2O5 display threshold',0,100)
    classifier=model.get('lithology_model',{'status':'unavailable'})
    rows=[];counts={};lithology_counts={}
    for row in dataset['processed']:
        uranium=row.get('U_ppm');prediction=None
        # Total GR is optional for K/U/Th imports and is not a predictor input.
        prediction_flags=[flag for flag in row.get('qc_flags',[]) if flag!='Missing GR_API']
        if uranium is None or not math.isfinite(uranium) or uranium<0:status='invalid_uranium'
        elif exclude and prediction_flags:status='quality_excluded'
        elif not model['training_U_range'][0]-1e-9<=uranium<=model['training_U_range'][1]+1e-9 and not extrapolate:status='outside_training_range'
        else:
            estimated=model['slope']*uranium+model['intercept']
            if not math.isfinite(estimated) or not 0<=estimated<=100:status='outside_physical_range'
            else:
                prediction=estimated
                status='estimated' if model['training_U_range'][0]-1e-9<=uranium<=model['training_U_range'][1]+1e-9 else 'extrapolation'
        counts[status]=counts.get(status,0)+1
        if exclude and prediction_flags:rock,rock_status=None,'quality_excluded'
        else:
            rock,rock_status=lithology.predict(classifier,{'gamma_K_pct':row.get('K_pct'),'U_ppm':uranium,'gamma_Th_ppm':row.get('Th_ppm')})
        lithology_counts[rock_status]=lithology_counts.get(rock_status,0)+1
        rows.append({'sample':row['sample'],'depth_m':row['depth_m'],'K_pct':row.get('K_pct'),'U_ppm':uranium,'Th_ppm':row.get('Th_ppm'),
                     'predicted_lithology':rock,'lithology_status':rock_status,
                     'estimated_P2O5_pct':prediction,'status':status,'origin':model['origin']})
    # Adjacent support shares midpoints; real acquisition gaps keep half-step caps.
    depths=sorted({r['depth_m'] for r in rows});positions={depth:i for i,depth in enumerate(depths)}
    steps=[b-a for a,b in zip(depths,depths[1:]) if b-a>1e-9]
    step=statistics.median(steps) if steps else 0
    for row in rows:
        depth=row['depth_m'];i=positions[depth]
        left=(depths[i-1]+depth)/2 if i and depth-depths[i-1]<=step*1.5+1e-9 else depth-step/2
        right=(depth+depths[i+1])/2 if i+1<len(depths) and depths[i+1]-depth<=step*1.5+1e-9 else depth+step/2
        row['from_m']=max(depths[0],left)
        row['to_m']=min(depths[-1],right)
    result={'schema_version':2,'at':now(),'model_id':model['id'],'processing_revision':len(dataset.get('history',[])),
            'log_id':dataset['metadata']['hole_id'],'origin':model['origin'],
            'options':{'confirm_application':request.get('confirm_application') is True,'allow_extrapolation':extrapolate,'exclude_flagged':exclude,'threshold_pct':threshold},
            'nominal_step_m':step,'lithology_counts':lithology_counts,'counts':counts,'rows':rows,'limitation':LIMITATION}
    result['intervals']=candidate_intervals(result,threshold)
    return result


def candidate_intervals(application,threshold):
    threshold=finite(threshold,'P2O5 display threshold',0,100)
    intervals=[];active=None
    for row in sorted(application['rows'],key=lambda r:(r['depth_m'],r['sample'])):
        value=row['estimated_P2O5_pct']
        if value is None or value<threshold:active=None;continue
        if active is None or row['from_m']>active['bottom_m']+1e-8:
            active={'id':len(intervals)+1,'top_m':row['from_m'],'bottom_m':row['to_m'],'readings':0,'peak_P2O5_pct':value}
            intervals.append(active)
        active['bottom_m']=max(active['bottom_m'],row['to_m']);active['readings']+=1
        active['peak_P2O5_pct']=max(active['peak_P2O5_pct'],value)
        active['apparent_thickness_m']=active['bottom_m']-active['top_m']
    return intervals


def commit(dataset,operation,**values):
    data=copy.deepcopy(current(dataset))
    event={'at':now(),'operation':operation,'revision':data['revision']+1}
    if operation=='import':
        records=values['records'];source=values['source']
        data['calibration']={'version':data['calibration']['version']+1,'records':records,'source':source,'at':now()}
        data.update(model=None,application=None)
        event.update(source=source,count=len(records),calibration_version=data['calibration']['version'])
    elif operation=='fit':
        data.update(model=fit(dataset,values['settings']),application=None)
        event['model']=copy.deepcopy(data['model'])
    elif operation in ('review','apply'):
        model=data['model']
        if not model:raise DataError('Train a model first.')
        if model_stale(dataset):raise DataError('Calibration inputs changed. Refit the model before review or application.')
        if operation=='review':
            name=lab.text(values.get('reviewer'),'Reviewer name',True,100)
            note=lab.text(values.get('note'),'Review notes',limit=1000)
            if values.get('confirm_pairing') is not True:raise DataError('Confirm that sample/depth pairing and data origin have been checked.')
            model.update(status='pairing_reviewed',review={'at':now(),'reviewer':name,'note':note,'confirm_pairing':True,
                         'meaning':'Human review of pairing and provenance; not certification of predictive validity.'})
            event.update(model_id=model['id'],review=model['review'])
        else:
            if not model.get('review'):
                raise DataError('Have the sample pairing reviewed before applying this exploratory model to a log.')
            data['application']=apply_model(dataset,model,values)
            event.update(model_id=model['id'],application={key:value for key,value in data['application'].items() if key!='rows'})
    else:raise DataError('Choose fit, review or apply for the phosphate model.')
    data['revision']+=1;data['history'].append(event);dataset['phosphate']=data
    return view(dataset)


def update(dataset,request):
    if not isinstance(request,dict):raise DataError('Phosphate request must be an object.')
    if request.get('operation') not in ('fit','review','apply'):
        raise DataError('Choose fit, review or apply. Calibration imports use the file-import endpoint.')
    check_revision(dataset,request)
    if request.get('operation')=='fit' and isinstance(request.get('settings'),dict) and request['settings'].get('source')=='laboratory_pairs':
        revision=request.get('expected_laboratory_revision')
        if isinstance(revision,bool) or not isinstance(revision,int) or revision!=lab.state_for(dataset)['revision']:
            raise DataError('Laboratory records changed. Reload the model view before fitting.')
    values={key:value for key,value in request.items() if key!='operation'}
    return commit(dataset,request.get('operation'),**values)


def evaluation_csv(dataset):
    model=current(dataset)['model']
    if not model or model_stale(dataset):raise DataError('Fit a current model before exporting evaluation data.')
    stream=io.StringIO(newline='')
    keys=['hole_id','sample_id','from_m','to_m','depth_m','gamma_K_pct','U_ppm','gamma_Th_ppm','lithology','predicted_lithology','lithology_status','P2O5_pct','estimated_P2O5_pct','profile_P2O5_pct','profile_status','residual','split','origin','model_id']
    writer=csv.DictWriter(stream,fieldnames=keys,extrasaction='ignore');writer.writeheader()
    for row in model['points']:writer.writerow({**row,'model_id':model['id']})
    return stream.getvalue().encode('utf-8-sig')


def profile_csv(dataset, threshold=5, log_id=''):
    model=current(dataset)['model']
    if not model or model_stale(dataset):raise DataError('Fit a current model before exporting the source profiles.')
    threshold=finite(threshold,'P2O5 display threshold',0,100)
    if log_id and log_id.casefold() not in {name.casefold() for name in model['source_log_ids']}:raise DataError('Choose a source log from the calibration.')
    keys=['hole_id','sample_id','from_m','to_m','depth_m','lithology','predicted_lithology','lithology_status','P2O5_pct','profile_P2O5_pct','profile_status','potentially_phosphatic','threshold_pct','split','origin','model_id']
    stream=io.StringIO(newline='');writer=csv.DictWriter(stream,fieldnames=keys,extrasaction='ignore');writer.writeheader()
    for row in model['points']:
        if log_id and row['hole_id'].casefold()!=log_id.casefold():continue
        value=row.get('profile_P2O5_pct')
        writer.writerow({**row,'potentially_phosphatic':value>=threshold if value is not None else '',
                         'threshold_pct':threshold,'model_id':model['id']})
    return stream.getvalue().encode('utf-8-sig')


def prediction_csv(dataset,threshold=None):
    data=view(dataset);application=data['application'];model=data['model']
    if not application or data['application_stale']:raise DataError('Generate current log estimates before exporting predictions.')
    return target_csv(model,application,threshold)


def target_csv(model,application,threshold=None):
    stream=io.StringIO(newline='')
    threshold=finite(threshold if threshold is not None else application['options'].get('threshold_pct',5),'P2O5 display threshold',0,100)
    keys=['log_id','sample','depth_m','from_m','to_m','K_pct','U_ppm','Th_ppm','predicted_lithology','lithology_status','estimated_P2O5_pct','status','potentially_phosphatic','threshold_pct','origin','calibration_logs','model_id','processing_revision','model_status']
    writer=csv.DictWriter(stream,fieldnames=keys,extrasaction='ignore');writer.writeheader()
    for row in application['rows']:
        value=row['estimated_P2O5_pct']
        writer.writerow({**row,'potentially_phosphatic':value>=threshold if value is not None else '',
                         'threshold_pct':threshold,'calibration_logs':';'.join(model['source_log_ids']),
                         'log_id':application['log_id'],'model_id':model['id'],'processing_revision':application['processing_revision'],'model_status':model['status']})
    return stream.getvalue().encode('utf-8-sig')
