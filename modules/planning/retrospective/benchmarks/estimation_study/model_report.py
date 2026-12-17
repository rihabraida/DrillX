"""Separate point accuracy, measured uncertainty and the actual GP deployment decision."""
import argparse,json,html
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

POINT=['RMSE','MAE','NRMSE','R2','bias']
PROB=['coverage','width','log_NLL']
LABELS={'RMSE':'RMSE ↓','MAE':'MAE ↓','NRMSE':'NRMSE ↓','R2':'R² ↑','bias':'Signed bias (0 ideal)','coverage':'95% interval coverage','width':'Mean interval width ↓*','log_NLL':'Log-space NLL ↓','geometry_rmse_m':'Geometry RMSE (m) ↓'}
def complete(frame,columns):
    return frame.dropna(subset=columns).loc[lambda d:np.isfinite(d[columns]).all(axis=1)].copy()
def grid(frame,metrics,path,title,winner=None,note='',targets=None):
    targets=targets or {}
    if frame.empty:return
    d=frame.reset_index(drop=True)
    n=len(metrics)
    fig,axs=plt.subplots(1,n,figsize=(4.5*n+3,max(4.2,.35*len(d)+2.3)),squeeze=False)
    colors=['#b77918' if m==winner else '#177d8c' if i==0 else '#8292a4' for i,m in enumerate(d.model)]
    for j,key in enumerate(metrics):
        ax=axs[0,j];vals=d[key].to_numpy(float)
        if not np.isfinite(vals).all():raise ValueError('Chart received missing metric')
        ax.barh(np.arange(len(d)),vals,color=colors,height=.69)
        ax.set_yticks(np.arange(len(d)),d.model if j==0 else ['']*len(d),fontsize=9);ax.invert_yaxis()
        ax.set_title(LABELS[key],fontsize=12,fontweight='bold');ax.grid(axis='x',alpha=.2);ax.axvline(0,color='#aaa',lw=.7)
        for t,color,style in targets.get(key,[]):ax.axvline(t,color=color,ls=style,lw=1.3)
        vmin=min(0,float(vals.min()));vmax=max(0,float(vals.max()))
        if key in ('coverage','R2'):vmax=max(1,vmax)
        spread=max(vmax-vmin,.001)
        ax.set_xlim(vmin-spread*.19 if key in ('bias','log_NLL','R2') else 0,vmax+spread*.19)
        if key in ('coverage','NRMSE'):
            from matplotlib.ticker import PercentFormatter
            ax.xaxis.set_major_formatter(PercentFormatter(1))
        for i,v in enumerate(vals):
            label=f'{v:.1%}' if key in ('coverage','NRMSE') else f'{v:.3f}'
            ax.text(v+spread*(.025 if v>=0 else -.025),i,label,ha='left' if v>=0 else 'right',va='center',fontsize=9)
        for k in ('top','right'):ax.spines[k].set_visible(False)
    fig.suptitle(title,fontsize=16,fontweight='bold',y=.985)
    fig.text(.5,.012,note,ha='center',fontsize=10)
    fig.tight_layout(rect=(0,.04,1,.94));fig.savefig(path,dpi=160);plt.close(fig)

def table(frame,cols,selected=None):
    # Percent columns display real proportions as percentages; no missing cells.
    headers={'model':'Model','RMSE':'RMSE ↓','MAE':'MAE ↓','NRMSE':'NRMSE ↓','R2':'R² ↑','bias':'Bias (signed)','coverage':'95% coverage','width':'Interval width','log_NLL':'Log NLL','gate':'Coverage gate','rank':'Eligible RMSE rank','geometry_rmse_m':'Geometry RMSE (m)'}
    lines=['<div class="table-wrap"><table><thead><tr>'+''.join('<th>'+html.escape(headers.get(k,k))+'</th>' for k in cols)+'</tr></thead><tbody>']
    for row in frame.to_dict('records'):
        cls=' class="selected"' if row['model']==selected else ''
        cells=[]
        for k in cols:
            v=row[k]
            if k in ('coverage','NRMSE'):value=f'{v:.2%}'
            elif isinstance(v,(float,np.floating)):value=f'{v:.4f}'
            else:value=str(v)
            cells.append('<td>'+html.escape(value)+('</td>'))
        lines.append('<tr'+cls+'>'+''.join(cells)+'</tr>')
    return ''.join(lines)+'</tbody></table></div>'

CSS='''*{box-sizing:border-box}body{margin:0;background:#f5f7f9;color:#203143;font:15px system-ui}main{max-width:1580px;margin:0 auto;padding:32px 24px 60px}h1{font-size:32px;margin:6px 0}h2{font-size:22px;margin:0 0 10px}p{line-height:1.6;max-width:1050px;margin:8px 0 14px}section{background:white;border:1px solid #dbe3e9;border-radius:12px;margin:20px 0;padding:23px}.intro{color:#516678}.nav{display:flex;gap:16px;flex-wrap:wrap;margin:16px 0}.nav a{color:#176a72}.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:18px 0}.stat{border:1px solid #dde4e9;border-radius:9px;padding:16px;background:#fff}.stat b{display:block;font-size:23px;color:#1c6a72;margin:6px 0}.stat.selected{background:#fff6e2;border-color:#d7a74e}.stat small{color:#526577;display:block}.note{border-left:4px solid #c48a25;background:#fff9ec;padding:9px 14px}.table-wrap{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px;white-space:nowrap}td,th{padding:9px;text-align:right;border-bottom:1px solid #dde4e9}td:first-child,th:first-child{text-align:left}th{background:#eef3f6;font-size:12px}tr.selected td{background:#fff4d9;font-weight:650}img{width:100%;height:auto;display:block;margin:16px 0}.small{font-size:12px;color:#536777}@media(max-width:700px){main{padding:16px}section{padding:13px}.stats{grid-template-columns:1fr}}'''
def report(directory,dataset):
    directory=Path(directory)
    d=pd.read_csv(directory/'comparison.csv').rename(columns={'rmse':'RMSE','mae':'MAE','nrmse':'NRMSE','r2':'R2','coverage_calibrated_outer':'coverage'}).sort_values('RMSE').reset_index(drop=True)
    dec_path=directory/'decision.json'
    decision=json.loads(dec_path.read_text()) if dec_path.exists() else {}
    winner=decision.get('winner') if dataset=='silver' else None
    points=complete(d,POINT)
    if points.empty:raise ValueError('No complete point metrics')
    target={'coverage':[(.90,'#ba7622','--'),(.95,'#1b5e20',':')],'bias':[(0,'#667','--')]}
    point=points.iloc[0]
    grid(points,['RMSE','MAE','R2','bias'],directory/'point_metrics.png',f'{dataset.title()} — held-out borehole prediction',winner,'Teal: lowest RMSE. Gold: selected deployment model (when present).',target)
    body=f'<h1>{dataset.title()} estimation benchmark</h1><p class="intro">Point precision and predictive uncertainty are evaluated separately. These reports preserve the original cross-validation results.</p>'
    if dataset=='silver':
        # Same family set and coverage gate as the benchmark's recorded selection rule.
        from estimation.models import GP_FAMILIES
        prob=complete(d,PROB)
        candidates=prob[prob.model.isin(GP_FAMILIES)].copy()
        candidates['gate']=np.where(candidates.coverage>=.90,'Pass','Below 90%')
        eligible=candidates[candidates.coverage>=.90].copy()
        if eligible.empty:raise ValueError('No eligible GP families')
        ranks={m:str(i+1) for i,m in enumerate(eligible.model)}
        candidates['rank']=candidates.model.map(ranks).fillna('Excluded')
        candidates[['model',*POINT,*PROB,'gate','rank']].to_csv(directory/'deployment_comparison.csv',index=False)
        best=eligible.iloc[0]
        chosen=candidates[candidates.model==winner]
        winner_display=winner or 'Decision not recorded'
        selected_text=f'{chosen.iloc[0].RMSE:.3f} g/t RMSE · {chosen.iloc[0].coverage:.2%} coverage' if len(chosen) else 'See recorded decision'
        width_min=prob.loc[prob.width.idxmin()]
        body+='<nav class="nav"><a href="#deployment">GP selection</a><a href="#point">All point predictors</a><a href="#uncertainty">Probabilistic models</a></nav>'
        body+=f'<div class="stats"><div class="stat selected"><small>Selected for deployment</small><b>{html.escape(winner_display)}</b><small>{selected_text}</small></div><div class="stat"><small>Lowest RMSE among eligible GP families</small><b>{html.escape(best.model)}</b><small>{best.RMSE:.3f} g/t · rank 1 of {len(eligible)}</small></div><div class="stat"><small>Lowest point RMSE, all methods</small><b>{html.escape(point.model)}</b><small>{point.RMSE:.3f} g/t</small></div></div>'
        body+='<section id="deployment"><h2>1. Selecting a GP for estimation and drilling optimization</h2>'
        body+='<p>The pipeline uses a coherent GP posterior for KL, IVR, MI and fast posterior deletion. This is the same family-eligibility rule used in the saved benchmark. We compare complete prediction and uncertainty metrics; a family must reach at least 90% observed coverage for nominal 95% intervals. Replacing the incumbent requires at least 5% pooled RMSE improvement and at least half the fold wins, except for the documented undercoverage fallback.</p>'
        if winner==best.model:
            body+=f'<p class="note"><strong>{html.escape(winner)} has the lowest RMSE among all {len(eligible)} eligible GP families.</strong> Its measured interval coverage is {best.coverage:.2%}. It is the selected model for the current system, not necessarily the most accurate deterministic interpolator.</p>'
        else:
            body+=f'<p class="note">Best eligible RMSE: {html.escape(best.model)}. Recorded deployment: {html.escape(winner_display)}. The incumbent rule can retain a model when a challenger has insufficient improvement.</p>'
        body+=f'<p>Smallest measured interval width among probabilistic models: <strong>{html.escape(width_min.model)} ({width_min.width:.3f} g/t)</strong>. Width is useful only alongside calibration; coverage closer to 95% is desirable, not simply higher coverage. No composite score has been fabricated.</p>'
        body+=table(candidates,['model','rank',*POINT,*PROB,'gate'],winner)
        body+='<p class="small">'+html.escape(decision.get('reason','No decision reason recorded.'))+'</p>'
        grid(eligible,['RMSE','coverage','width'],directory/'gp_selection.png','Eligible GP families — deployment comparison',winner,'Gold: deployed model. Dashed amber = 90% eligibility floor; dotted green = nominal 95%.',target)
        body+='<img src="gp_selection.png" alt="Eligible Gaussian process family comparison"></section>'
        body+='<section id="point"><h2>2. Point accuracy — every benchmarked model</h2><p>RBF interpolation can provide better point estimates, but this implementation does not produce a joint posterior covariance suitable for our drilling optimizer. Ordinary Kriging provides uncertainty but needs a separate treatment of its GLS mean for the fixed posterior certificate. This section compares point accuracy without making those methods look worse for unavailable probabilistic output.</p>'
        body+=table(points,['model',*POINT],winner)+'<img src="point_metrics.png" alt="Point prediction metrics"></section>'
        omitted=d[~d.model.isin(prob.model)].model.tolist()
        body+='<section id="uncertainty"><h2>3. Uncertainty — models with measured probabilistic outputs</h2>'
        body+='<p>Only models that actually supplied finite interval coverage, width and log-space negative log likelihood appear in this table and chart. Missing metrics are not zero and are not imputed.</p><p class="small">Excluded from this section (point output or incomplete predictive distribution): '+html.escape(', '.join(omitted))+'. Their point metrics remain in section 2.</p>'
        body+=table(prob,['model',*PROB],winner)
        grid(prob,['coverage','width','log_NLL'],directory/'probabilistic_metrics.png','Predictive uncertainty — probabilistic models only',winner,'Width ↓ is meaningful only with satisfactory calibration. Lower NLL is better.',target)
        body+='<img src="probabilistic_metrics.png" alt="Probabilistic metrics"></section>'
        body+='<p class="small">Repeated spatial partitions of the same 20 boreholes are correlated; tuning and model selection remain exploratory. The current benchmark cannot establish performance on an independent deposit.</p>'
    else:
        body+='<section><h2>1. Point accuracy — all models</h2><p class="note">Strict held-out-borehole validation: no candidate is currently approved for drilling optimization. High coverage alone does not establish good prediction.</p>'+table(points,['model',*POINT])+'<img src="point_metrics.png" alt="Point prediction metrics"></section>'
        cols=['coverage','geometry_rmse_m'];prob=complete(d,cols)
        body+='<section><h2>2. Calibrated uncertainty and boundary accuracy</h2><p>Only models with measured geometry and calibrated outer coverage appear here; the training-mean baseline has no geometric or probabilistic model.</p>'+table(prob,['model',*cols])
        grid(prob,['coverage','geometry_rmse_m','NRMSE'],directory/'probabilistic_metrics.png','Phosphate — measured uncertainty and geometry',None,'Coverage near nominal 95% is desirable, but prediction and boundary errors remain substantial.',target)
        body+='<img src="probabilistic_metrics.png" alt="Uncertainty and geometry metrics"></section>'
    doc='<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>DrillX estimation benchmark</title><style>'+CSS+'</style><main>'+body+'</main></html>'
    (directory/'comparison_report.html').write_text(doc,encoding='utf-8')
    print('Evidence:',directory/'comparison_report.html')
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--dataset',choices=['silver','phosphate'],default='silver');p.add_argument('--directory',type=Path);a=p.parse_args()
    report(a.directory or Path('results/silver/estimation' if a.dataset=='silver' else 'results/phosphate/safe/combined_benchmark'),a.dataset)
if __name__=='__main__':main()
