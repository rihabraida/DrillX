"""Persist one reusable predictor; never store workbook rows in the deployed artifact."""
import copy
import hashlib
import json
from pathlib import Path

from . import phosphate
from .parser import DataError

ALGORITHM='ols-centroid-v1'
MODEL_KEYS=('id','at','status','origin','settings','slope','intercept','training_U_range','training_metrics',
            'test_metrics','buffer_count','source_log_ids','lithology_model','limitation','training_record_count',
            'training_source','algorithm','artifact_version')


def compact(model):
    return {key:copy.deepcopy(model[key]) for key in MODEL_KEYS if key in model}


def load(folder):
    path=Path(folder)/'active.json'
    if not path.exists():return None
    try:
        model=json.loads(path.read_text(encoding='utf-8'))
        if model.get('artifact_version')!=1 or model.get('algorithm')!=ALGORITHM:
            raise DataError('The saved predictor needs retraining with the current algorithm.')
        if model.get('lithology_model',{}).get('status')!='fitted':raise DataError('The saved lithology model is unavailable.')
        return model
    except (OSError,ValueError,TypeError,AttributeError) as exc:
        raise DataError('The saved predictor could not be read. Retrain it from the reference workbook.') from exc


def train(folder,data,filename,origin=None):
    records,source=phosphate.import_calibration(data,filename)
    origins={r['origin'] for r in records}
    if origin is None:
        if len(origins)!=1:raise DataError('Choose one training origin; real and simulated rows cannot be mixed.')
        origin=next(iter(origins))
    seed={'history':[], 'phosphate':{'calibration':{'version':1,'records':records,'source':source}}}
    fitted=phosphate.fit(seed,{'source':'file_columns','origin':origin,'confirm_source_gamma':True})
    if fitted['lithology_model']['status']!='fitted':raise DataError(fitted['lithology_model']['reason'])
    model=compact(fitted)
    fingerprint=json.dumps({'source_sha256':source['source_sha256'],'settings':fitted['settings'],'algorithm':ALGORITHM},sort_keys=True)
    model.update(id=hashlib.sha256(fingerprint.encode()).hexdigest()[:32],artifact_version=1,algorithm=ALGORITHM,
                 status='trained_simulation' if origin=='synthetic' else 'trained_exploratory',
                 training_record_count=sum(r['origin']==origin for r in records),training_source=source,
                 settings={'source':'trained_model','origin':origin})
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    pending=folder/'active.tmp';pending.write_text(json.dumps(model,ensure_ascii=False,allow_nan=False),encoding='utf-8')
    pending.replace(folder/'active.json')
    return model


def ensure_default(folder,source_path):
    existing=load(folder)
    if existing is not None:return existing
    source_path=Path(source_path)
    return train(folder,source_path.read_bytes(),source_path.name)
