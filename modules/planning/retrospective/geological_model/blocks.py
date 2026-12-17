"""Physical display voxels evaluated with original team log-Hybrid GP posteriors, not a new estimator."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.spatial import Delaunay
from scipy.interpolate import LinearNDInterpolator
from sklearn.gaussian_process import GaussianProcessRegressor
from threadpoolctl import threadpool_limits

COLS=['X_M','Y_M','Z_M']
ROOT=Path(__file__).resolve().parents[1]

def load_data(dataset):
    if dataset=='silver':
        d=pd.read_csv(ROOT/'data/silver/composites_ag.csv')
        c=pd.read_csv(ROOT/'data/silver/collars.csv')
        d['PHYSICAL_Z_M']=d.Z_M
    else:
        d=pd.read_csv(ROOT/'data/phosphate/phosphate_composites.csv')
        c=pd.read_excel(ROOT/'data/phosphate/phosphate_data_clean.xlsx',sheet_name='Collars')
        d=d.dropna(subset=['BPL','Z_FLAT_M','Z_M','X_M','Y_M']).copy()
        d['PHYSICAL_Z_M']=d.Z_M;d['Z_M']=d.Z_FLAT_M;d['AG_GT']=d.BPL
    d=d.dropna(subset=['AG_GT',*COLS]).sort_values(['HOLE_ID','FROM_M']).reset_index(drop=True)
    if (d.AG_GT<=0).any() or not np.isfinite(d[['AG_GT',*COLS]].to_numpy()).all():raise ValueError('Team log GP requires positive finite grades')
    return d,c[c.HOLE_ID.isin(d.HOLE_ID)].copy()

def condition(rows,gp,mean):
    x=rows[COLS].to_numpy(float); y=np.log(rows.AG_GT.to_numpy(float))-mean(x)
    return GaussianProcessRegressor(kernel=gp.kernel_,alpha=gp.alpha,optimizer=None,normalize_y=False).fit(x,y),mean

def latent(gp,mean,x):
    mu,sd=gp.predict(x,return_std=True);mu+=mean(x)
    return mu,np.maximum(sd**2-gp.kernel_.k2.noise_level,1e-12)

def mean_sd(gp,mean,x):
    mus,vs=[],[]
    for start in range(0,len(x),2048):
        m,v=latent(gp,mean,x[start:start+2048]);mus.extend(m);vs.extend(v)
    m=np.asarray(mus);v=np.asarray(vs)
    return np.exp(m+v/2),np.sqrt(np.expm1(v)*np.exp(2*m+v)),v

def locations(dataset,geometry,collars,dx=None,dy=None,dz=None):
    # Regular *physical* voxel grid. Phosphate legacy GP is evaluated after
    # a display-only interpolation of its supplied physical -> flattened map.
    cc=collars[collars.HOLE_ID.isin(geometry.HOLE_ID)]
    step=np.array([dx or (50 if dataset=='silver' else 80),dy or (50 if dataset=='silver' else 80),dz or (5 if dataset=='silver' else 2)],float)
    xyz=geometry[['X_M','Y_M','PHYSICAL_Z_M']].to_numpy(float)
    # Silver's display envelope includes surveyed collar-to-toe ranges.
    lo=np.array([cc.X_M.min(),cc.Y_M.min(),(cc.Z_COLLAR_M-cc.TOTAL_DEPTH_M).min()])
    hi=np.array([cc.X_M.max(),cc.Y_M.max(),cc.Z_COLLAR_M.max()])
    if dataset=='phosphate':
        lo[2]=xyz[:,2].min();hi[2]=xyz[:,2].max()
    n=np.maximum(1,np.ceil((hi-lo)/step).astype(int))
    if np.prod(n)>300000:raise ValueError('Requested display grid too large')
    axes=[a+(np.arange(k)+.5)*b for a,k,b in zip(lo,n,step)]
    t=np.stack(np.meshgrid(*axes,indexing='ij'),axis=-1).reshape(-1,3)
    q=t.copy()
    if dataset=='silver':
        ok=Delaunay(cc[['X_M','Y_M']].to_numpy()).find_simplex(t[:,:2])>=0
        ok &= t[:,2]<=hi[2]
        transform='Physical X/Y/Z; collar convex hull and campaign elevation envelope.'
    else:
        # Exact supplied paired coordinates at sample locations, linearly interpolated
        # within the 3D geometry hull. No grade used; outside hull stays unsupported.
        lut=geometry[['X_M','Y_M','PHYSICAL_Z_M','Z_M']].groupby(['X_M','Y_M','PHYSICAL_Z_M'],as_index=False).Z_M.mean()
        interp=LinearNDInterpolator(lut[['X_M','Y_M','PHYSICAL_Z_M']].to_numpy(),lut.Z_M.to_numpy(),fill_value=np.nan)
        q[:,2]=interp(t);ok=np.isfinite(q[:,2])
        transform='Physical X/Y/Z display; linear interpolation of supplied historical Z_FLAT_M from paired physical sample coordinates, only within their 3D convex hull. This is a provisional visualization transform, not geological boundary validation.'
    if not ok.any():raise ValueError('No supported grid cells')
    return lo,n,step,t,q,ok,transform

def vtk(path,origin,n,delta,fields,scalar):
    ext=' '.join(str(i) for k in n for i in (0,k))
    with path.open('w') as f:
        f.write(f'<VTKFile type="ImageData" version="1.0" byte_order="LittleEndian"><ImageData WholeExtent="{ext}" Origin="{ " ".join(map(str,origin))}" Spacing="{ " ".join(map(str,delta))}"><Piece Extent="{ext}"><CellData Scalars="{scalar}">\n')
        for name,v in fields.items():
            arr=np.asarray(v).reshape(tuple(n)).ravel(order='F')
            f.write(f'<DataArray type="Float64" Name="{name}" format="ascii">')
            f.write(' '.join(map(str,arr)));f.write('</DataArray>\n')
        f.write('</CellData></Piece></ImageData></VTKFile>')

def export(dataset,d,c,geometry,posteriors,out,meta):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    lo,n,delta,t,q,ok,transform=locations(dataset,geometry,c)
    df=pd.DataFrame(dict(X_M=t[:,0],Y_M=t[:,1],Z_M=t[:,2],DX_M=delta[0],DY_M=delta[1],DZ_M=delta[2],VOLUME_M3=np.prod(delta),SUPPORT=ok,MODEL_Z_M=q[:,2]))
    fields={'SUPPORT':ok.astype(int)}
    unit='Ag (g/t)' if dataset=='silver' else 'BPL (%)'
    specs=[];gvalues={}
    names={'reference':'Full campaign','fixed':'Reduced (fixed kernel)','refitted':'Reduced (independent refit)','initial':'Initial campaign','after':'After selected boreholes'}
    with threadpool_limits(limits=1):
        for tag,gp,mean,training in posteriors:
            # All fields on the same displayed reference domain. Separate XY support
            # flags identify predictions outside the corresponding training hull.
            g,sd,v=mean_sd(gp,mean,q[ok])
            gc=np.full(len(t),np.nan);uc=gc.copy();vc=gc.copy();gc[ok]=g;uc[ok]=sd;vc[ok]=v
            key=tag.upper();gvalues[tag]=gc
            known=c[c.HOLE_ID.isin(training.HOLE_ID)][['X_M','Y_M']].to_numpy()
            hull=np.zeros(len(t),bool)
            if len(known)>=3:
                try:hull=ok & (Delaunay(known).find_simplex(t[:,:2])>=0)
                except Exception:pass
            for k,val in [(key+'_GRADE',gc),(key+'_SD',uc),(key+'_LOG_VAR',vc),(key+'_TRAINING_HULL',hull.astype(int))]:
                df[k]=val;fields[k]=val
            specs.append(dict(label=names[tag],key=key+'_GRADE',kind='grade',unit=unit))
            specs.append(dict(label=names[tag]+' — latent uncertainty',key=key+'_SD',kind='uncertainty',unit='SD ('+unit+')'))
        first=posteriors[0][0]
        for tag,_,_,_ in posteriors[1:]:
            k=tag.upper()+'_DIFFERENCE';df[k]=gvalues[tag]-gvalues[first];fields[k]=df[k].to_numpy()
            specs.append(dict(label=names[tag]+' minus '+names[first],key=k,kind='difference',unit=unit))
    df.to_csv(out/'blocks.csv',index=False)
    vtk(out/'blocks.vti',lo,n,delta,fields,posteriors[0][0].upper()+'_GRADE')
    meta.update(voxel_count=len(t),supported_cells=int(ok.sum()),cell_dimensions_m=delta.tolist(),display_geometry=transform,fields=specs,extrapolation='Grade fields share the reference display envelope; *_TRAINING_HULL flags mark XY support of each actual training set. Predictions outside that hull are extrapolations.')
    (out/'metadata.json').write_text(json.dumps(meta,indent=2))
    print('Display voxels:',len(t),'supported:',int(ok.sum()),flush=True)
