"""Exact Gaussian mutual information with respect to a fixed target field.

All matrices use latent log grade. Candidate observations include white noise.
Only geometry, not observed candidate grades, enters selection.
"""
import numpy as np
from scipy.linalg import cholesky, solve_triangular

def chol(a):
    return cholesky((a+a.T)*.5,lower=True,check_finite=False)

def whiten(L,a): return solve_triangular(L,a,lower=True,check_finite=False)
def logdet(a): return 2*np.log(np.diag(chol(a))).sum()

class Design:
    def __init__(self,gp,targets,candidates):
        if not candidates or len(targets)==0: raise ValueError('Nonempty candidates and targets required')
        self.candidates=candidates; self.targets=np.asarray(targets)
        self.coords=np.concatenate([h.points for h in candidates])
        self.blocks=np.split(np.arange(len(self.coords)),np.cumsum([len(h.points) for h in candidates])[:-1])
        k=gp.kernel_.k1; noise=float(gp.kernel_.k2.noise_level)
        # GP training factor includes noise and alpha.
        wt=whiten(gp.L_,k(gp.X_train_,self.targets)); wh=whiten(gp.L_,k(gp.X_train_,self.coords))
        self.T=k(self.targets)-wt.T@wt
        self.C=k(self.targets,self.coords)-wt.T@wh
        self.A=k(self.coords)-wh.T@wh
        self.A.flat[::len(self.A)+1]+=noise+1e-10
        # A|G: residual candidate observation covariance after knowing latent target field.
        # tiny target ridge is only for finite precision, recorded in metadata.
        t=self.T.copy(); t.flat[::len(t)+1]+=1e-9
        w=whiten(chol(t),self.C)
        self.B=self.A-w.T@w
        self.diag=np.diag(self.T).copy()
        self.base_uncertainty=float(self.diag.mean())
    def indices(self,selected):
        return np.concatenate([self.blocks[i] for i in selected]) if selected else np.empty(0,dtype=int)
    def score_set(self,selected):
        q=self.indices(selected)
        if not len(q): return 0.
        return float(.5*(logdet(self.A[np.ix_(q,q)])-logdet(self.B[np.ix_(q,q)])))
    def remaining_variance(self,selected):
        q=self.indices(selected)
        if not len(q): return self.diag.copy()
        w=whiten(chol(self.A[np.ix_(q,q)]),self.C[:,q].T)
        return np.maximum(self.diag-np.einsum('ij,ij->j',w,w),0)
    def marginals(self,selected,remaining):
        s=self.indices(selected)
        if len(s):
            la=chol(self.A[np.ix_(s,s)]); lb=chol(self.B[np.ix_(s,s)])
            # Only compute needed rows; marginal block Schur complements.
            wa=whiten(la,self.A[s]); wb=whiten(lb,self.B[s])
            cross=self.C[:,s]@whiten(la,np.eye(len(s))).T
        else: wa=wb=cross=None
        scores={}
        for i in remaining:
            h=self.blocks[i]; a=self.A[np.ix_(h,h)]; b=self.B[np.ix_(h,h)]; c=self.C[:,h]
            if len(s):
                a=a-wa[:,h].T@wa[:,h]; b=b-wb[:,h].T@wb[:,h]; c=c-cross@wa[:,h]
            mi=.5*(logdet(a)-logdet(b))
            w=whiten(chol(a),c.T); ivr=np.sum(w*w)/len(self.targets)
            scores[i]=(float(max(mi,0)),float(max(ivr,0)),float(np.diag(a).mean()))
        return scores

def select_batch(design,method,batch_size,existing_xy,rng,*,min_spacing=0.,min_gain=0.,target_reduction=None,budget=float('inf'),per_metre=False,beam_width=3,relative_gain=0.,elbow=False):
    """Fixed GP batch design. Stop on target, budget, or gain threshold.
    Beam is fixed-size then checked against stopping conditions on its ordered prefix.
    """
    C=design.candidates; chosen=[]; records=[]
    def eligible(sel):
        occupied=np.vstack([existing_xy]+[C[i].xy[None,:] for i in sel])
        spent=sum(C[i].depth_m for i in sel)
        return [i for i,h in enumerate(C) if i not in sel and h.depth_m<=budget-spent+1e-9 and (not len(occupied) or np.linalg.norm(occupied-h.xy,axis=1).min()>=min_spacing-1e-9)]
    beam_path=None
    if method=='beam':
        paths=[((),0.)]
        for _ in range(batch_size):
            pool={}
            for s,_v in paths:
                for i in eligible(s):
                    p=s+(i,); key=tuple(sorted(p))
                    if key not in pool:
                        val=design.score_set(p)
                        pool[key]=(p,val/(sum(C[j].depth_m for j in p) if per_metre else 1))
            if not pool: break
            paths=sorted(pool.values(),key=lambda x:(-x[1],x[0]))[:beam_width]
        beam_path=list(paths[0][0])
    reason='batch_size'; first_gain=None
    for k in range(batch_size):
        r=eligible(chosen)
        if not r: reason='no_eligible_candidates_or_budget';break
        scores=design.marginals(chosen,r)
        best_gain=max(x[0] for x in scores.values())
        if first_gain is None: first_gain=best_gain
        effective_limit=max(min_gain,relative_gain*first_gain)
        if best_gain<effective_limit:
            reason='marginal_gain_below_threshold_not_a_global_infeasibility_proof';break
        if method=='random': i=int(rng.choice(r))
        elif method=='farthest':
            occupied=np.vstack([existing_xy]+[C[j].xy[None,:] for j in chosen])
            i=max(r,key=lambda j:(np.linalg.norm(occupied-C[j].xy,axis=1).min(),-j))
        elif method=='maxvar': i=max(r,key=lambda j:(scores[j][2],-j))
        elif method=='beam':
            if k>=len(beam_path): reason='beam_exhausted';break
            i=beam_path[k]
        else:
            slot=0 if method=='mi' else 1
            i=max(r,key=lambda j:(scores[j][slot]/(C[j].depth_m if per_metre else 1),-j))
        if scores[i][0]<effective_limit: reason='chosen_candidate_marginal_gain_below_threshold';break
        chosen.append(i); v=design.remaining_variance(chosen); gain=design.score_set(chosen)
        reduction=1-float(v.mean())/design.base_uncertainty
        records.append(dict(rank=k+1,hole=C[i].id,x_m=float(C[i].xy[0]),y_m=float(C[i].xy[1]),depth_m=C[i].depth_m,virtual_samples=len(C[i].points),marginal_mi_nats=scores[i][0],mi_per_m=scores[i][0]/C[i].depth_m,marginal_ivr=scores[i][1],joint_mi_nats=gain,remaining_mean_variance=float(v.mean()),remaining_p95_variance=float(np.quantile(v,.95)),variance_reduction=reduction))
        if target_reduction is not None and reduction>=target_reduction: reason='target_reached';break
    if elbow and reason=='batch_size' and len(records)>=3:
        y=np.r_[0.,[r['joint_mi_nats'] for r in records]]
        if y[-1]>0:
            # Knee is the largest normalized separation above the endpoint chord.
            distance=y/y[-1]-np.linspace(0,1,len(y)); knee=int(np.argmax(distance))
            if 0<knee<len(chosen) and distance[knee]>1e-6:
                chosen=chosen[:knee]; records=records[:knee]; reason='elbow_heuristic_not_target_certification'
    return chosen,records,reason
