"""Local supervised nearest-centroid prototype; reference lithology is never an input feature."""
import math
from collections import Counter

FEATURES = ('gamma_K_pct', 'U_ppm', 'gamma_Th_ppm')


def complete(row):
    return all(isinstance(row.get(key), (int, float)) and not isinstance(row[key], bool)
               and math.isfinite(row[key]) and row[key] >= 0 for key in FEATURES)


def predict(model, row):
    if model['status'] != 'fitted':return None, 'model_unavailable'
    if not complete(row):return None, 'missing_K_U_Th'
    if any(not low-1e-9 <= row[key] <= high+1e-9 for key, (low, high) in model['ranges'].items()):
        return None, 'outside_training_range'
    values = [(row[key]/model['scales'][key]['maximum']-model['scales'][key]['mean'])/model['scales'][key]['std'] for key in FEATURES]
    distances = sorted((sum((a-b)**2 for a,b in zip(values,center)), name) for name,center in model['centroids'].items())
    if abs(distances[0][0]-distances[1][0]) <= 1e-12:return None, 'ambiguous'
    return distances[0][1], 'predicted'


def fit(points):
    training = [row for row in points if row['split']=='train' and row.get('lithology') and complete(row)]
    names = {}
    for row in training:names.setdefault(row['lithology'].casefold(), row['lithology'])
    counts = Counter(names[row['lithology'].casefold()] for row in training)
    classes = sorted(name for name,count in counts.items() if count >= 2)
    model = {'status':'unavailable', 'features':list(FEATURES), 'method':'Nearest class centroid after training-only standardization',
             'classes':classes, 'training_counts':dict(counts), 'training_count':len(training),
             'reason':'Il faut K, U, Th et des lithologies de référence : au moins 10 lignes d’apprentissage et deux classes avec deux exemples chacune.'}
    if len(training)<10 or len(classes)<2:return model
    training = [row for row in training if names[row['lithology'].casefold()] in classes]
    if len(training)<10:return model
    scales, ranges = {}, {}
    for key in FEATURES:
        maximum=max(row[key] for row in training) or 1
        values=[row[key]/maximum for row in training];mean=sum(values)/len(values)
        std=math.sqrt(sum((v-mean)**2 for v in values)/len(values)) or 1
        scales[key]={'maximum':maximum,'mean':mean,'std':std}
        ranges[key]=[min(row[key] for row in training),max(row[key] for row in training)]
    centers={}
    for name in classes:
        members=[r for r in training if names[r['lithology'].casefold()]==name]
        centers[name]=[sum((r[key]/scales[key]['maximum']-scales[key]['mean'])/scales[key]['std'] for r in members)/len(members) for key in FEATURES]
    model.update(status='fitted',reason=None,scales=scales,ranges=ranges,centroids=centers,training_count=len(training))
    testing=[r for r in points if r['split']=='test' and r.get('lithology') and complete(r)]
    class_results={}
    assigned=correct=0
    for row in testing:
        predicted,status=predict(model,row)
        hit=predicted is not None and predicted.casefold()==row['lithology'].casefold()
        assigned+=predicted is not None;correct+=hit
        entry=class_results.setdefault(row['lithology'],{'n':0,'correct':0})
        entry['n']+=1;entry['correct']+=hit
    model['test_metrics']={'n':len(testing),'accuracy':correct/len(testing) if testing else None,
                           'coverage':assigned/len(testing) if testing else None,
                           'balanced_accuracy':sum(r['correct']/r['n'] for r in class_results.values())/len(class_results) if class_results else None,
                           'per_class':class_results,
                           'unseen_classes':sorted({r['lithology'] for r in testing if r['lithology'].casefold() not in {c.casefold() for c in classes}})}
    return model
