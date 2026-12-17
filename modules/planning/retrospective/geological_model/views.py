"""Inspect genuine regular-grid voxel cells: cutaways, grade filters, sections and offline WebGL."""
import argparse,json
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import Normalize
from matplotlib.cm import ScalarMappable
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

FACES=np.array([[[0,0,0],[0,0,1],[0,1,1],[0,1,0]],[[1,0,0],[1,1,0],[1,1,1],[1,0,1]],[[0,0,0],[1,0,0],[1,0,1],[0,0,1]],[[0,1,0],[0,1,1],[1,1,1],[1,1,0]],[[0,0,0],[0,1,0],[1,1,0],[1,0,0]],[[0,0,1],[1,0,1],[1,1,1],[0,1,1]]],float)
DIRS=[(-1,0,0),(1,0,0),(0,-1,0),(0,1,0),(0,0,-1),(0,0,1)]
def exposed(mask):
    padded=np.pad(mask,1)
    n=mask.shape
    for f,di in enumerate(DIRS):
        shifted=padded[tuple(slice(1+i,1+i+k) for i,k in zip(di,n))]
        idx=np.argwhere(mask & ~shifted)
        if len(idx):yield f,idx

def load(path):
    d=pd.read_csv(path).sort_values(['X_M','Y_M','Z_M'])
    axes=[np.sort(d[k].unique()) for k in ['X_M','Y_M','Z_M']]
    shape=tuple(map(len,axes))
    if len(d)!=np.prod(shape) or d.duplicated(['X_M','Y_M','Z_M']).any():raise ValueError('Expected a complete unique rectangular block grid.')
    step=np.array([d[k].iloc[0] for k in ['DX_M','DY_M','DZ_M']],float)
    origin=np.array([a[0] for a in axes])-step/2
    if any(len(a)>1 and not np.allclose(np.diff(a),s) for a,s in zip(axes,step)):raise ValueError('Expected regular voxel spacing')
    def values(k):return d[k].to_numpy(float).reshape(shape)
    def flags(k):return d[k].astype(str).str.lower().isin(['true','1']).to_numpy().reshape(shape)
    meta=json.loads(Path(path).with_name('metadata.json').read_text(encoding='utf-8'))
    fields=[]
    for spec in meta['fields']:
        v=values(spec['key']);m=flags('SUPPORT')&np.isfinite(v)
        fields.append(dict(**spec,values=v,mask=m))
    return shape,origin,step,fields

def limits(fields):
    for kind in ('grade','uncertainty','difference'):
        group=[f for f in fields if f['kind']==kind]
        if not group:continue
        vals=np.concatenate([f['values'][f['mask']] for f in group])
        upper=max(float(np.max(np.abs(vals))),.001)
        for f in group:
            f['range']=(-upper,upper) if kind=='difference' else (0,upper)
            f['palette']={'grade':'viridis','uncertainty':'magma','difference':'coolwarm'}[kind]

def draw(ax,f,shape,origin,step,threshold=None,cutaway=False,exag=3):
    mask=f['mask'].copy();v=f['values']
    if threshold is not None:mask &= v>=threshold
    if cutaway:
        # Remove a corner of the model, exposing interior cells without altering estimates.
        i,j,k=np.ogrid[:shape[0],:shape[1],:shape[2]]
        mask &= ~((i>=shape[0]//2)&(j<shape[1]//2)&(k>=shape[2]//3))
    norm=Normalize(*f['range']);cmap=plt.get_cmap(f['palette'])
    polys=[];colors=[]
    for face,idx in exposed(mask):
        polys.append(origin+(idx[:,None,:]+FACES[face])*step)
        rgba=cmap(norm(v[tuple(idx.T)]));rgba[:,:3]*=[.9,.78,.83,.95,.68,1][face]
        colors.append(rgba)
    if polys:
        coll=Poly3DCollection(np.concatenate(polys),facecolors=np.concatenate(colors),edgecolors=(.08,.12,.16,.20),linewidths=.13)
        ax.add_collection3d(coll)
    from matplotlib.ticker import MaxNLocator,ScalarFormatter
    for j,axis in enumerate([ax.xaxis,ax.yaxis,ax.zaxis]):
        axis.set_major_locator(MaxNLocator(4));axis.set_major_formatter(ScalarFormatter(useOffset=False))
    end=origin+np.array(shape)*step
    ax.set(xlim=(origin[0],end[0]),ylim=(origin[1],end[1]),zlim=(origin[2],end[2]),xlabel='Easting (m)',ylabel='Northing (m)',zlabel='Elevation (m)')
    ax.set_box_aspect(tuple((end-origin)*[1,1,exag]));ax.view_init(27,-62);ax.set_title(f['label'],fontsize=14)
    return ScalarMappable(norm=norm,cmap=cmap)

def collar_records(dataset,csv,collars=None,known=None,retained=None):
    """Use physical collar coordinates and only explicitly recorded campaign membership."""
    root=Path(__file__).resolve().parents[1]
    path=Path(collars) if collars else root/('data/silver/collars.csv' if dataset=='silver' else 'data/phosphate/phosphate_data_clean.xlsx')
    c=pd.read_excel(path,sheet_name='Collars') if path.suffix.lower() in ('.xlsx','.xls') else pd.read_csv(path)
    required=['HOLE_ID','X_M','Y_M','Z_COLLAR_M']
    if not set(required)<=set(c.columns):raise ValueError('Collars require HOLE_ID, X_M, Y_M, Z_COLLAR_M')
    c=c.copy();c['HOLE_ID']=c.HOLE_ID.astype(str).str.strip()
    if c.HOLE_ID.duplicated().any():raise ValueError('Duplicate collar IDs')
    for k in required[1:]:c[k]=pd.to_numeric(c[k],errors='raise')
    if not np.isfinite(c[required[1:]].to_numpy()).all():raise ValueError('Nonfinite collar coordinates')
    meta={}
    for file in ('metadata.json','decision.json'):
        candidate=Path(csv).parent/file
        if candidate.exists():
            m=json.loads(candidate.read_text(encoding='utf-8'))
            if isinstance(m,dict):
                for k in ('known','retained','initial','added','test'):
                    if k in m and k not in meta:meta[k]=m[k]
    def ids(x):
        if x is None:return None
        return set(str(v).strip() for v in (x.replace(',',' ').split() if isinstance(x,str) else x))
    acquired=ids(known if known is not None else meta.get('known'))
    keep=ids(retained if retained is not None else meta.get('retained'))
    initial=ids(meta.get('initial'));added=ids(meta.get('added')) or set();test=ids(meta.get('test')) or set()
    available=set(c.HOLE_ID)
    if (acquired is not None and not acquired<=available) or (keep is not None and not keep<=available):
        raise ValueError('Campaign IDs are not present in the collar table; supply matching --collars.')
    if keep is not None and acquired is not None and not keep<=acquired:raise ValueError('Retained IDs must be acquired.')
    # Never infer acquisition from coordinates, grade or a reference dataset.
    records=[]
    for r in c.itertuples(index=False):
        h=r.HOLE_ID
        if initial is not None:status='initial' if h in initial else ('added' if h in added else ('holdout' if h in test else 'other'))
        elif keep is not None and acquired is not None and h in acquired:status='retained' if h in keep else 'removed'
        elif acquired is not None:status='acquired' if h in acquired else 'other'
        else:status='unknown'
        depth=getattr(r,'TOTAL_DEPTH_M',None)
        try:depth=float(depth);depth=depth if np.isfinite(depth) else None
        except (TypeError,ValueError):depth=None
        records.append(dict(id=h,x=float(r.X_M),y=float(r.Y_M),z=float(r.Z_COLLAR_M),depth=depth,status=status))
    return records

def generate(dataset,csv,out,threshold=None,collars=None,known=None,retained=None,html_only=False):
    out.mkdir(parents=True,exist_ok=True);shape,origin,step,fields=load(csv);limits(fields)
    cutoff=threshold if threshold is not None else (15 if dataset=='silver' else 45)
    grade=[f for f in fields if f['kind']=='grade']
    exag=3 if dataset=='silver' else 5
    for kind in ([] if html_only else ['cutaway','threshold']):
        fig=plt.figure(figsize=(14 if len(grade)>1 else 10,7))
        axs=[fig.add_subplot(1,len(grade),i+1,projection='3d') for i in range(len(grade))]
        for ax,f in zip(axs,grade):cb=draw(ax,f,shape,origin,step,threshold=cutoff if kind=='threshold' else None,cutaway=kind=='cutaway',exag=exag)
        fig.subplots_adjust(left=.02,right=.86,top=.86,bottom=.08,wspace=.12)
        fig.colorbar(cb,cax=fig.add_axes([.92,.23,.018,.5]),label=grade[0]['unit'])
        subtitle=f'Display filter ≥ {cutoff:g} (illustrative, not economic cutoff)' if kind=='threshold' else 'Corner removed to expose interior blocks; no estimates changed'
        fig.suptitle(f'{dataset.title()} • {kind.title()}\n{subtitle}',fontsize=16)
        fig.text(.5,.04,f'Physical cells: {step[0]:g} × {step[1]:g} × {step[2]:g} m • vertical exaggeration ×{exag} • shared grade scale',ha='center',fontsize=10)
        fig.savefig(out/f'{kind}.png',dpi=170);plt.close(fig)
    if not html_only:
        # Same physical mid-northing section for all fields; uncertainty and difference have own scales.
        j=shape[1]//2
        fig,axs=plt.subplots(len(fields),1,figsize=(11,3.0*len(fields)),squeeze=False)
        extent=[origin[0],origin[0]+shape[0]*step[0],origin[2],origin[2]+shape[2]*step[2]]
        for ax,f in zip(axs[:,0],fields):
            v=np.ma.masked_where(~f['mask'][:,j,:],f['values'][:,j,:]).T
            im=ax.imshow(v,origin='lower',extent=extent,aspect='auto',interpolation='nearest',cmap=f['palette'],vmin=f['range'][0],vmax=f['range'][1])
            ax.set_title(f['label']);ax.set(xlabel='Easting (m)',ylabel='Elevation (m)');fig.colorbar(im,ax=ax,label=f['unit'],pad=.02)
        fig.suptitle(f'{dataset.title()} • physical cross-section at northing {origin[1]+(j+.5)*step[1]:.1f} m',fontsize=15)
        fig.tight_layout();fig.savefig(out/'cross_sections.png',dpi=150);plt.close(fig)
    # Send only supported block indices and attributes to the browser, not the full unsupported envelope.
    meta=json.loads(Path(csv).with_name('metadata.json').read_text(encoding='utf-8'))
    payload=dict(warning=meta.get('warning',''),geometry=meta.get('display_geometry',''),dataset=dataset,shape=shape,origin=origin.tolist(),step=step.tolist(),exag=exag,cutoff=cutoff,fields=[],collars=collar_records(dataset,csv,collars,known,retained))
    for f in fields:
        idx=np.flatnonzero(f['mask'].ravel())
        payload['fields'].append(dict(label=f['label'],key=f['key'],unit=f['unit'],range=f['range'],palette=f['palette'],grade=f['kind']=='grade',indices=idx.tolist(),values=np.round(f['values'].ravel()[idx],4).tolist(),colors=np.round(plt.get_cmap(f['palette'])(np.linspace(0,1,256))[:,:3],4).tolist()))
    template=Path(__file__).with_name('viewer.html').read_text(encoding='utf-8')
    (out/'voxel_viewer.html').write_text(template.replace('__PAYLOAD__',json.dumps(payload,separators=(',',':'))),encoding='utf-8')
    print('Voxel evidence:',out/'voxel_viewer.html')
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--dataset',choices=['silver','phosphate'],default='silver');p.add_argument('--csv',type=Path);p.add_argument('--out',type=Path);p.add_argument('--threshold',type=float);p.add_argument('--collars',type=Path,help='Collar CSV or Excel workbook with Collars sheet');p.add_argument('--known',help='Comma-separated acquired hole IDs (override metadata)');p.add_argument('--retained',help='Comma-separated retained IDs (override metadata)');p.add_argument('--html-only',action='store_true',help='Update the interactive viewer without redrawing PNGs');a=p.parse_args()
    default=Path('results/silver/voxels' if a.dataset=='silver' else 'results/phosphate/safe/relative15')
    generate(a.dataset,a.csv or default/'blocks.csv',a.out or default/'views',a.threshold,a.collars,a.known,a.retained,a.html_only)
if __name__=='__main__':main()
