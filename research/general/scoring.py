"""Fixed scoring rules, no access to a patient-facing interface."""
import numpy as np
from scipy.stats import rankdata
from sklearn.metrics import average_precision_score, roc_auc_score


def metrics(y, p):
    p=np.asarray(p,float)
    y=np.asarray(y)
    if (p.ndim!=2 or len(p)!=len(y) or y.ndim!=1 or not np.issubdtype(y.dtype,np.integer)
            or not np.isfinite(p).all() or (p<0).any() or (y<0).any() or (y>=p.shape[1]).any()
            or not np.allclose(p.sum(1),1,atol=1e-6)):
        raise ValueError("invalid labels or probabilities")
    if not len(y):
        return {"n":0}
    k=p.shape[1]
    pred=(p[:,1]>=.5).astype(int) if k==2 else p.argmax(1)
    cm=np.bincount(k*y+pred,minlength=k*k).reshape(k,k)
    support=cm.sum(1)
    tp=cm.diagonal()
    pp=cm.sum(0)
    recall=[float(a/b) if b else None for a,b in zip(tp,support)]
    prec=[float(a/b) if b else None for a,b in zip(tp,pp)]
    f1=2*tp/np.maximum(1,support+pp)
    auc,ap=[],[]
    for i in range(k):
        truth=y==i
        if 0<truth.sum()<len(y):
            auc.append(float(roc_auc_score(truth,p[:,i])))
            ap.append(float(average_precision_score(truth,p[:,i])))
    target=np.eye(k)[y]
    top=p.max(1)
    prob=p[:,1] if k==2 else top
    obs=(y==1) if k==2 else pred==y
    ix=np.minimum(9,(10*prob).astype(int))
    ece=np.abs(np.bincount(ix,weights=prob-obs,minlength=10)).sum()/len(y)
    result=dict(n=len(y),cm=cm.tolist(),recall=recall,precision=prec,accuracy=float(tp.sum()/len(y)),
                macro_f1=float(f1.mean()) if support.min()>0 else None,
                auroc=float(np.mean(auc)) if len(auc)==k else None,
                ap=float(np.mean(ap)) if len(ap)==k else None,
                brier=float(np.mean((p[:,1]-y)**2)) if k==2 else float(np.mean(((p-target)**2).sum(1))),
                ece=float(ece))
    if k==2:
        result.update(ap=float(average_precision_score(y,p[:,1])) if len(ap)==k else None,
                      sensitivity=recall[1],specificity=recall[0],positive_fraction=float(y.mean()))
    return result


def interval(y,p,ids,draws=1000):
    """Whole-person bootstrap using precomputed ranks and per-person confusion counts."""
    groups=np.unique(ids)
    if len(groups)<2:
        return {}
    keys=np.searchsorted(groups,ids)
    rng=np.random.default_rng(2703)
    weights=rng.multinomial(len(groups),np.ones(len(groups))/len(groups),size=draws)
    k=p.shape[1]
    pred=(p[:,1]>=.5).astype(int) if k==2 else p.argmax(1)
    cm=np.bincount(k*k*keys+k*y+pred,minlength=len(groups)*k*k).reshape(len(groups),k*k)
    cm=(weights@cm).reshape(draws,k,k)
    tp=np.diagonal(cm,axis1=1,axis2=2)
    total=cm.sum((1,2))
    actual=cm.sum(2)
    ok=actual.min(1)>0
    v=dict(accuracy=tp.sum(1)/total,
           macro_f1=(2*tp/np.maximum(1,actual+cm.sum(1))).mean(1)[ok])
    if k==2:
        v["sensitivity"]=(tp[:,1]/np.maximum(1,actual[:,1]))[ok]
        v["specificity"]=(tp[:,0]/np.maximum(1,actual[:,0]))[ok]
        # AUROC is a ratio of weighted positive/negative pair counts with half weight for ties.
        matrix=np.zeros((len(groups),len(groups)))
        for i in range(len(groups)):
            pos=p[(keys==i)&(y==1),1]
            for j in range(len(groups)):
                neg=np.sort(p[(keys==j)&(y==0),1])
                matrix[i,j]=.5*sum(neg.searchsorted(pos,side=s).sum() for s in ("left","right"))
        v["auroc"]=(((weights@matrix)*weights).sum(1)/np.maximum(1,np.prod(actual,axis=1)))[ok]
    err=(p[:,1]-y)**2 if k==2 else ((p-np.eye(k)[y])**2).sum(1)
    v["brier"]=(weights@np.bincount(keys,weights=err))/total
    return {k:np.quantile(a,[.025,.975]).tolist() for k,a in v.items() if len(a)}


def events(tracks,cut):
    # Time of a decision is the END of a complete four-second window.
    count=hits=false=duration=background=alarmed=0
    delays=[]
    for times,scores,spans in tracks:
        times=np.asarray(times)
        if not len(times) or len(times)!=len(scores) or times[0]!=0 or np.any(np.diff(times)!=4):
            raise ValueError("incomplete timeline")
        end=times[-1]+4
        duration+=int(end)
        count+=len(spans)
        active=np.isfinite(scores)&(scores>=cut)
        confirmed=active & np.r_[False,active[:-1]]
        starts=times[confirmed & ~np.r_[False,confirmed[:-1]]]+4
        starts=starts[starts<end]
        covered=np.zeros(len(starts),bool)
        # An alarm holds for at most four forward seconds after a qualifying decision.
        alarm_starts=times[confirmed]+4
        alarm_starts=alarm_starts[alarm_starts<end]
        affected=len(alarm_starts)*4
        seconds=int(end)
        last=0
        for a,b in spans:
            if not last<=a<b<=end+3:
                raise ValueError("event outside signal")
            last=b
            seconds-=min(b,int(end))-min(a,int(end))
            affected-=int(np.maximum(0,np.minimum(b,alarm_starts+4)-np.maximum(a,alarm_starts)).sum())
            during=(starts>=a)&(starts<b)
            covered |= during
            if during.any():
                hits+=1
                delays.append(int(starts[during][0]-a))
        false+=int((~covered).sum())
        alarmed+=affected
        background+=seconds
    return dict(events=count,hits=hits,sensitivity=hits/count if count else None,
                false_starts=false,background_hours=background/3600,
                false_per_hour=false*3600/background if background else None,
                background_alarm_fraction=alarmed/background if background else None,
                median_delay_detected_s=float(np.median(delays)) if delays else None,
                hours=duration/3600,threshold=cut)


def threshold(tracks):
    options=[]
    for cut in np.arange(1,101)/100:
        a=events(tracks,float(cut))
        if a["false_per_hour"] is not None and a["false_per_hour"]<=.5 and a["background_alarm_fraction"]<=.05:
            options.append(a)
    if not options or not any(x["hits"] for x in options):
        return None
    return max(options,key=lambda v:(v["hits"],-v["false_starts"],-v["background_alarm_fraction"],v["threshold"]))
