"""Paired, participant-level assessment and offline challenge accounting."""
import numpy as np
from scipy.special import expit
from scipy.stats import beta
from scipy.optimize import minimize

def exact(k,n):
    if not n: return None
    return [float(beta.ppf(.025,k,n-k+1)) if k else 0.,
            float(beta.ppf(.975,k+1,n-k)) if k<n else 1.]

def fit_lr(x,y,penalty=1.,balanced=False,penalize_intercept=False):
    """L2 penalised log likelihood. Inputs must already be train-standardised."""
    x=np.asarray(x,float)
    x=np.column_stack([np.ones(len(x)),x])
    y=np.asarray(y,int)
    if set(y)!={0,1}:raise ValueError('two classes required')
    w=len(y)/2/np.bincount(y)[y] if balanced else np.ones(len(y))
    r=np.ones(x.shape[1])*penalty
    if not penalize_intercept:r[0]=0.
    def loss(b):
        z=x@b
        return float(w@(np.logaddexp(0,z)-y*z)+.5*(r*b)@b),x.T@(w*(expit(z)-y))+r*b
    result=minimize(loss,np.zeros(x.shape[1]),jac=True,method='L-BFGS-B')
    if not result.success: raise ArithmeticError(result.message)
    return result.x

def summary(y,p,threshold=.5):
    y=np.asarray(y,int)
    p=np.asarray(p,float)
    if not (len(y)==len(p) and np.isfinite(p).all()): raise ValueError('invalid predictions')
    b=p[y==1];a=p[y==0]
    pred=p>=threshold
    tp=int(pred[y==1].sum());fp=int(pred[y==0].sum())
    n=len(p)
    ap=auc=None
    if len(a) and len(b):
        d=b[:,None]-a
        auc=float(np.mean((d>0)+.5*(d==0)))
        hits=(p[None,:]>=b[:,None])
        ap=float(np.mean((hits@y)/hits.sum(1)))
    out=dict(n=n,auc=auc,ap=ap,sensitivity=tp/len(b) if len(b) else None,
             specificity=1-fp/len(a) if len(a) else None,precision=tp/(tp+fp) if tp+fp else None,
             cm=[[len(a)-fp,fp],[len(b)-tp,tp]])
    if n and p.min()>=0 and p.max()<=1:
        groups=np.minimum(4,(p*5).astype(int))
        bins=[dict(n=int((groups==i).sum()),pred=float(p[groups==i].mean()),
                   obs=float(y[groups==i].mean())) for i in np.unique(groups)]
        out.update(brier=float(np.mean((y-p)**2)),calibration=bins,
                   ece=sum(r['n']*abs(r['pred']-r['obs']) for r in bins)/n)
    return out

def paired_ci(y,p,ids,threshold=.5,iters=1000):
    """Fixed out-of-fold predictions, grouped uncertainty conditional on the fitted folds."""
    y,p,ids=map(np.asarray,(y,p,ids))
    out=summary(y,p,threshold)
    out['participants']=len(set(ids))
    if out['participants']<2:return out
    rng=np.random.default_rng(3409)
    groups=[np.where(ids==k)[0] for k in sorted(set(ids))]
    draws=[]
    for _ in range(iters):
        i=np.concatenate([groups[k] for k in rng.integers(len(groups),size=len(groups))])
        draws.append(summary(y[i],p[i],threshold))
    out['interval']={}
    for k in ('auc','ap','sensitivity','specificity','precision','brier','ece'):
        v=[m[k] for m in draws if m.get(k) is not None]
        if v: out['interval'][k]=np.quantile(v,[.025,.975]).tolist()
    return out

def awake_audit(rows,threshold,persistence):
    """For adjudicated offline *outputs*, no model path and no access to sealed recordings.
    One row per nonoverlapping candidate interval. A gap, abstention or timing ambiguity
    ends an episode. Unknown responses and unassessable motor observations never qualify.
    """
    if not (type(persistence)==int and persistence>0 and 0<threshold<1): raise ValueError('invalid protocol')
    eligible=set(); scored=set(); failed=set(); episodes=[]; seen=set(); rejected=0
    total=scored_s=failed_s=0.
    last=None;end=None
    run=[]
    def flush():
        if len(run)>=persistence:
            failed.add(run[0]['subject'])
            episodes.append(run[-1]['stop']-run[0]['start'])
        run.clear()
    for r in sorted(rows,key=lambda a:(a['subject'],a['recording'],a['start'])):
        sid=r['subject']; key=(sid,r['recording'])
        start=r['start']; stop=r['stop']
        if not (np.isfinite([start,stop]).all() and 0<=start<stop and sid and key[1]):raise ValueError('bad interval')
        if key==last and start<end:raise ValueError('overlapping evidence')
        if last!=key or end!=start:flush()
        last=key;end=stop
        ok=(r.get('blockade')=='confirmed' and r.get('response')=='positive-command'
            and r.get('method')=='isolated-forearm' and r.get('motor_assessable') is True
            and r.get('adjudicated') is True and r.get('aligned') is True
            and r.get('evidence_start',np.inf)<=start and r.get('evidence_end',-np.inf)>=stop
            and r.get('conflict') is False and r.get('timing_verified') is True)
        if not ok: rejected+=1;flush();continue
        eligible.add(sid);total+=stop-start
        p=r.get('score')
        if p is None or r.get('usable') is not True:flush();continue
        if type(p) not in (int,float) or not 0<=p<=1:raise ValueError('invalid score')
        scored.add(sid);scored_s+=stop-start
        if p>=threshold:run.append(r);failed_s+=stop-start
        else:flush()
    flush()
    return dict(eligible=len(eligible),scored=len(scored),events=len(failed),rejected_intervals=rejected,
                rate=len(failed)/len(scored) if scored else None,interval=exact(len(failed),len(scored)),
                abstention=1-len(scored)/len(eligible) if eligible else None,
                eligible_s=total,scored_s=scored_s,threshold_s=failed_s,episodes_s=episodes,
                time_fraction=sum(episodes)/scored_s if scored_s else None)

def detection_delay(records,transition,deadline,threshold,persistence=1):
    """First completed persistent positive episode, seconds from documented transition.
    Expects one validated, stable-block series. No crossing is right-censored.
    """
    count=0;last=transition
    if not (0<=transition<deadline and persistence>=1 and 0<threshold<1):raise ValueError('bad interval')
    for start,end,p in records:
        if end<=transition or start<transition:continue
        if end>deadline:break
        if not (last<=start<end):raise ValueError('overlap')
        if start!=last:count=0
        if p is not None and not 0<=p<=1:raise ValueError('invalid score')
        count=count+1 if p is not None and p>=threshold else 0
        last=end
        if count>=persistence:return dict(delay_s=end-transition,censored=False)
    return dict(delay_s=None,censored=True,followup_s=deadline-transition)
