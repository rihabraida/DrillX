"""Apply a saved predictor to new acquisitions, independently of training records."""
import copy

from . import phosphate
from .parser import DataError


def state(dataset):return dataset.get('predictions',{'revision':0,'model':None,'application':None,'history':[]})


def view(dataset,active_model):
    data=state(dataset);app=data['application'];model=data['model']
    stale=bool(app and (app['processing_revision']!=len(dataset.get('history',[]))
                       or not active_model or model['id']!=active_model['id']))
    return {key:data[key] for key in ('revision','model','application')}|{
        'processing_revision':len(dataset.get('history',[])), 'stale':stale,'trained_model':active_model,
        'model_available':active_model is not None}


def run(dataset,model,options=None):
    if model is None:raise DataError('Train a reference model before predicting new acquisitions.')
    options=options or {}
    values={key:options[key] for key in ('threshold_pct','exclude_flagged','allow_extrapolation') if key in options}
    # Automated inference records no geologist review or applicability declaration.
    app=phosphate.apply_model(dataset,model,values,require_confirmation=False)
    old=state(dataset)
    event={'at':app['at'],'operation':'predict','model_id':model['id'],'origin':model['origin'],
           'processing_revision':app['processing_revision'],'options':app['options'],'counts':app['counts'],
           'lithology_counts':app['lithology_counts']}
    dataset['predictions']={'revision':old['revision']+1,'model':copy.deepcopy(model),'application':app,
                            'history':[*old['history'],event]}
    return view(dataset,model)


def update(dataset,model,request):
    if not isinstance(request,dict):raise DataError('Prediction options must be an object.')
    for key,actual in (('expected_revision',state(dataset)['revision']),('expected_processing_revision',len(dataset.get('history',[])))):
        value=request.get(key)
        if isinstance(value,bool) or not isinstance(value,int) or value!=actual:raise DataError('The acquisition changed. Reload before predicting.')
    if not model or request.get('model_id')!=model['id']:raise DataError('The trained model changed. Reload the prediction view.')
    return run(dataset,model,request)


def csv_bytes(dataset,active_model,threshold=None):
    data=view(dataset,active_model)
    if not data['application'] or data['stale']:raise DataError('Calculate current predictions before exporting.')
    return phosphate.target_csv(data['model'],data['application'],threshold)
