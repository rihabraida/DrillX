"""Step 1: reviewable K/U/Th change boundaries, without naming rock types."""
import bisect
import copy
import csv
import io
import math
import statistics
import uuid
from datetime import datetime, timezone

from .parser import DataError
from .processing import finite

FIELDS = ('K_pct', 'U_ppm', 'Th_ppm')
DEFAULTS = {'window_m': .5, 'min_thickness_m': .5, 'contrast_threshold': .35, 'exclude_flagged': False}
METHOD = ('Compare means in adjacent physical-depth windows after a three-reading median filter and '
          'per-curve robust scaling. Require changes in at least two of K, U and Th. '
          'Keep strongest separated peaks. These are radiometric boundaries for geological review, not identified rock types.')


def now():
    return datetime.now(timezone.utc).isoformat()


def settings(values=None):
    if values is not None and not isinstance(values, dict):
        raise DataError('Invalid geological unit settings.')
    result = {**DEFAULTS, **(values or {})}
    result['window_m'] = finite(result['window_m'], 'Comparison window', .1, 10)
    result['min_thickness_m'] = finite(result['min_thickness_m'], 'Minimum automatic unit thickness', .05, 20)
    result['contrast_threshold'] = finite(result['contrast_threshold'], 'Contrast threshold', .05, 2)
    if not isinstance(result['exclude_flagged'], bool):
        raise DataError('Quality exclusion must be enabled or disabled.')
    return {key: result[key] for key in DEFAULTS}


def profile(dataset, config):
    ordered = sorted(dataset['processed'], key=lambda r: (r['depth_m'], r['sample']))
    all_depths = sorted(set(row['depth_m'] for row in ordered))
    increments = [b-a for a, b in zip(all_depths, all_depths[1:]) if b-a > 1e-9]
    step = statistics.median(increments) if increments else None
    grouped = {}
    excluded = 0
    for row in ordered:
        eligible = all(isinstance(row.get(field), (float, int)) and math.isfinite(row[field]) and row[field]>=0 for field in FIELDS)
        eligible = eligible and (not config['exclude_flagged'] or not row.get('qc_flags'))
        if eligible:
            grouped.setdefault(row['depth_m'], []).append(row)
        else:
            excluded += 1
    blocks, current = [], []
    # An invalid/omitted depth and a large sampling gap both break support.
    for depth in all_depths:
        if depth not in grouped:
            if current: blocks.append(current)
            current = []
            continue
        if current and step and depth-current[-1]['depth_m'] > step*1.5+1e-9:
            blocks.append(current);current = []
        group = grouped[depth]
        current.append({'depth_m': depth, **{f: statistics.median(row[f] for row in group) for f in FIELDS},
                        'samples': [row['sample'] for row in group]})
    if current: blocks.append(current)
    return blocks, {'total_readings': len(ordered), 'usable_readings': len(ordered)-excluded,
                    'excluded_readings': excluded, 'nominal_step_m': step,
                    'flagged_readings': sum(bool(row.get('qc_flags')) for row in ordered)}


def percentile(values, p):
    at = (len(values)-1)*p
    a, b = math.floor(at), math.ceil(at)
    return values[a]*(b-at)+values[b]*(at-a) if a != b else values[a]


def detect(dataset, config):
    config = settings(config)
    blocks, summary = profile(dataset, config)
    usable_blocks = [block for block in blocks if len(block)>=2]
    if not usable_blocks:
        raise DataError('At least two depths with valid K, U and Th are needed. Review missing values or the quality exclusion setting.')
    normalized = {}
    for field in FIELDS:
        values = [row[field] for block in usable_blocks for row in block]
        maximum = max(values)
        scaled = sorted(value/maximum if maximum else 0 for value in values)
        low, high = percentile(scaled,.1), percentile(scaled,.9)
        spread = high-low or scaled[-1]-scaled[0]
        normalized[field] = (maximum, low, spread)
    candidates = []
    for block_id, block in enumerate(usable_blocks):
        depths = [row['depth_m'] for row in block]
        prefixes = {}
        for field in FIELDS:
            maximum, low, spread = normalized[field]
            signal = [(row[field]/maximum-low)/spread if maximum and spread else 0 for row in block]
            filtered = [statistics.median(signal[max(0,i-1):i+2]) for i in range(len(signal))]
            total = [0.0]
            for value in filtered:total.append(total[-1]+value)
            prefixes[field] = total
        for index in range(1,len(block)):
            depth = (depths[index-1]+depths[index])/2
            if min(depth-depths[0],depths[-1]-depth)+1e-9 < config['min_thickness_m']:
                continue
            left = bisect.bisect_left(depths,depth-config['window_m']/2-1e-9)
            right = bisect.bisect_right(depths,depth+config['window_m']/2+1e-9)
            nl, nr = index-left,right-index
            if min(nl,nr)<3:continue
            contrasts = {field: abs((prefixes[field][index]-prefixes[field][left])/nl -
                                     (prefixes[field][right]-prefixes[field][index])/nr) for field in FIELDS}
            support = [field for field in FIELDS if contrasts[field]+1e-9>=config['contrast_threshold']]
            if len(support)>=2:
                candidates.append({'depth_m':depth,'block':block_id,'contrast':sum(contrasts.values())/3,
                                   'support_fields':support,'source':'automatic','id':uuid.uuid4().hex})
    selected = []
    for candidate in sorted(candidates,key=lambda c:(-c['contrast'],c['depth_m'])):
        if len(selected)>=200:break
        if all(candidate['block']!=other['block'] or abs(candidate['depth_m']-other['depth_m'])+1e-9>=config['min_thickness_m'] for other in selected):
            selected.append(candidate)
    selected.sort(key=lambda c:c['depth_m'])
    support = [{'top_m':block[0]['depth_m'],'bottom_m':block[-1]['depth_m'],
                'reading_count':sum(len(row['samples']) for row in block)} for block in usable_blocks]
    summary.update(coverage_blocks=len(support),single_depth_blocks=sum(len(block)<2 for block in blocks),boundary_limit_reached=len(selected)==200)
    return selected,support,summary


def build_units(dataset, boundaries, coverage, config):
    result = []
    rows = sorted(dataset['processed'],key=lambda row:row['depth_m'])
    depths = [row['depth_m'] for row in rows]
    for block_index,block in enumerate(coverage):
        cuts = [block['top_m'], *[b['depth_m'] for b in boundaries if b['block']==block_index], block['bottom_m']]
        for position,(top,bottom) in enumerate(zip(cuts,cuts[1:])):
            left = bisect.bisect_left(depths,top)
            right = bisect.bisect_right(depths,bottom) if position==len(cuts)-2 else bisect.bisect_left(depths,bottom)
            samples = [row for row in rows[left:right] if all(row.get(field) is not None and math.isfinite(row[field]) and row[field]>=0 for field in FIELDS)
                       and (not config['exclude_flagged'] or not row.get('qc_flags'))]
            means = {}
            for field in FIELDS:
                values = [row[field] for row in samples if row.get(field) is not None and math.isfinite(row[field]) and row[field]>=0]
                scale = max(values) if values else 0
                means[field] = sum(v/scale for v in values)/len(values)*scale if scale else 0.0 if values else None
            result.append({'number':len(result)+1,'label':f'Unit {len(result)+1}', 'block':block_index,
                           'top_m':top,'bottom_m':bottom,'thickness_m':bottom-top,'reading_count':len(samples),
                           'means':means})
    return result


def current(dataset):
    return dataset.get('geological_units',{'revision':0,'status':'not_generated','settings':dict(DEFAULTS),
                                          'boundaries':[],'coverage':[],'units':[],'summary':{},'history':[],
                                          'source_revision':None,'generated_at':None,'review':None})


def view(dataset):
    data = current(dataset)
    return {key:value for key,value in data.items() if key!='history'} | {
        'stale':data['source_revision'] is not None and data['source_revision']!=len(dataset.get('history',[])),
        'processing_revision':len(dataset.get('history',[])), 'method':METHOD}


def check_revision(dataset, expected):
    for key,actual in (('expected_revision',current(dataset)['revision']),('expected_processing_revision',len(dataset.get('history',[])))):
        value = expected.get(key)
        if isinstance(value,bool) or not isinstance(value,int) or value!=actual:
            raise DataError('The log or its geological interpretation changed. Reload this view before saving.')


def _boundaries(entries, old):
    if not isinstance(entries,list) or len(entries)>200:
        raise DataError('Keep at most 200 geological boundaries.')
    lookup = {boundary['id']:boundary for boundary in old['boundaries']}
    output,ids = [],set()
    for entry in entries:
        if not isinstance(entry,dict):raise DataError('Each boundary must specify a depth.')
        depth = finite(entry.get('depth_m'),'Boundary depth',-100000,100000)
        block = next((i for i,extent in enumerate(old['coverage']) if extent['top_m']+1e-6<depth<extent['bottom_m']-1e-6),None)
        if block is None:raise DataError('Place boundaries inside a continuous interval with K, U and Th coverage, away from its endpoints.')
        identity = entry.get('id') or uuid.uuid4().hex
        if not isinstance(identity,str) or len(identity)>80 or identity in ids:raise DataError('Boundary identifiers must be unique.')
        ids.add(identity)
        before = lookup.get(identity)
        if before and abs(before['depth_m']-depth)<1e-9:
            clean = dict(before)
        else:
            clean = {'id':identity,'depth_m':depth,'block':block,'source':'manual','support_fields':[],'contrast':None}
        output.append(clean)
    output.sort(key=lambda boundary:boundary['depth_m'])
    if any(abs(a['depth_m']-b['depth_m'])<1e-5 for a,b in zip(output,output[1:])):
        raise DataError('Two boundaries cannot occupy the same depth.')
    return output


def update(dataset, request):
    if not isinstance(request,dict):raise DataError('Geological unit request must be an object.')
    check_revision(dataset,request)
    old = current(dataset)
    operation = request.get('operation')
    if operation=='detect':
        config = settings(request.get('settings'))
        boundaries,coverage,summary = detect(dataset,config)
        updated = {'settings':config,'boundaries':boundaries,'coverage':coverage,'summary':summary,
                   'source_revision':len(dataset.get('history',[])),'generated_at':now(),'status':'proposed','review':None}
    elif operation in ('save','review'):
        if not old['generated_at']:raise DataError('Generate a proposal before editing or reviewing it.')
        if view(dataset)['stale']:raise DataError('Gamma data changed. Regenerate the proposal before reviewing boundaries.')
        boundaries = _boundaries(request.get('boundaries'),old)
        updated = {key:copy.deepcopy(value) for key,value in old.items() if key not in ('history','revision','units')}
        updated.update(boundaries=boundaries,status='adjusted',review=None)
        if operation=='review':
            reviewer = request.get('reviewer','')
            note = request.get('note','')
            if not isinstance(reviewer,str) or not isinstance(note,str) or not reviewer.strip() or len(reviewer.strip())>100 or len(note.strip())>1000:
                raise DataError('Enter a reviewer name (1–100 characters); notes are limited to 1000.')
            updated.update(status='reviewed',review={'at':now(),'reviewer':reviewer.strip(),'note':note.strip(),
                                                    'meaning':'User review of radiometric boundaries; rock identities and geological accuracy are not independently certified.'})
    else:
        raise DataError('Choose detect, save or review for geological units.')
    updated['units'] = build_units(dataset,updated['boundaries'],updated['coverage'],updated['settings'])
    updated['revision'] = old['revision']+1
    history = list(old['history'])
    history.append({'at':now(),'operation':operation,**copy.deepcopy(updated)})
    updated['history'] = history
    dataset['geological_units'] = updated
    return view(dataset)


def export_csv(dataset):
    data = view(dataset)
    if not data['generated_at']:raise DataError('Generate geological units before exporting.')
    if data['stale']:raise DataError('Gamma data changed. Regenerate the geological proposal before exporting units.')
    stream = io.StringIO(newline='')
    columns = ['log_id','unit','top_m','bottom_m','apparent_thickness_m','coverage_block','K_mean_pct','U_mean_ppm','Th_mean_ppm',
               'status','processing_revision','units_revision','reviewer','reviewed_at','review_note']
    writer = csv.DictWriter(stream,fieldnames=columns);writer.writeheader()
    review = data.get('review') or {}
    for unit in data['units']:
        writer.writerow({'log_id':dataset['metadata']['hole_id'],'unit':unit['label'],'top_m':unit['top_m'],'bottom_m':unit['bottom_m'],
                         'apparent_thickness_m':unit['thickness_m'],'coverage_block':unit['block']+1,
                         **{name:unit['means'][key] for name,key in [('K_mean_pct','K_pct'),('U_mean_ppm','U_ppm'),('Th_mean_ppm','Th_ppm')]},
                         'status':data['status'],'processing_revision':data['source_revision'],'units_revision':data['revision'],
                         'reviewer':review.get('reviewer',''),'reviewed_at':review.get('at',''),'review_note':review.get('note','')})
    return stream.getvalue().encode('utf-8-sig')
