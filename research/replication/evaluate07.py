"""Paired, recording-level assessment. No clinical labels, no fitting and no threshold search."""
from pathlib import Path
from collections import Counter
import sys
import os
import json
import numpy as np
import torch
from fit07 import (load,require,private,hashed,write,frozen,quartiles,project,prob,binary,scaled,OLD,MODELS)
from scoring import metrics,interval


def estimate(values):
    a=np.asarray(values,float)
    require(a.ndim==1 and np.isfinite(a).all(),"invalid estimates")
    if not len(a):
        return dict(n=0,mean=None,ci=None,leave_one_out=None)
    out=dict(n=len(a),mean=float(a.mean()),ci=None,leave_one_out=None)
    if len(a)>1:
        indices=np.random.default_rng(2707).integers(0,len(a),size=(5000,len(a)))
        out["ci"]=np.quantile(a[indices].mean(1),[.025,.975]).tolist()
        leave=(a.sum()-a)/(len(a)-1)
        out["leave_one_out"]=[float(leave.min()),float(leave.max())]
    return out


def masks(r,kind):
    y=r["y"]
    eligible=r["ok"]&np.isfinite(r["chin"])&(y==(2 if kind=="N2" else 0))
    if kind=="stable":
        full=(y==0)&r["ok"]
        eligible&=np.convolve(full.astype(int),np.ones(5,int),mode="same")==5
    require(kind in ("W","N2","stable","rotated"),"contrast")
    idx=np.flatnonzero(eligible)
    chin=r["chin"][idx]
    if kind=="rotated":
        chin=np.roll(chin,len(chin)//2)
    pair=quartiles(chin)
    return (idx[pair[0]],idx[pair[1]]) if pair is not None else None


def contrast(rows,preds,decisions,kind):
    pairs=[]
    for r,p,d in zip(rows,preds,decisions,strict=True):
        indices=masks(r,kind)
        if indices is None:
            continue
        lo,hi=indices
        require(np.isfinite(p[np.r_[lo,hi]]).all() and len(lo)>0 and len(hi)>0,"matched prediction")
        pairs.append((len(lo),len(hi),int((~d[lo]).sum()),int((~d[hi]).sum()),float(p[lo].mean()-p[hi].mean())))
    if not pairs:
        return {"n":0},np.array([])
    l,h,a,b,gap=np.array(pairs).T
    info=dict(n=len(pairs),low=int(l.sum()),high=int(h.sum()),low_called_sleep=int(a.sum()),high_called_sleep=int(b.sum()),
          low_miss_rate=float(a.sum()/l.sum()),high_miss_rate=float(b.sum()/h.sum()),max_weight=float(l.max()/l.sum()),
          low_recall=estimate(1-a/l),high_recall=estimate(1-b/h),miss_difference=estimate(a/l-b/h),
          score_difference=estimate(gap),higher=int((a/l>b/h).sum()),equal=int((a/l==b/h).sum()))
    return info,1-a/l


def runs(a):
    dif=np.diff(np.r_[0,np.asarray(a,int),0])
    return zip(np.where(dif>0)[0],np.where(dif<0)[0],strict=True)


def timing(rows,decisions):
    """Count new sustained W runs following known sleep. Missing epochs consume time."""
    delays=[]
    n=uncaptured=0
    for r,flag in zip(rows,decisions,strict=True):
        y=r["y"]
        for start,end in runs(y==0):
            if start==0 or y[start-1]<=0 or end-start<2:
                continue
            n+=1
            hits=np.flatnonzero((flag&r["ok"])[start:end])
            if len(hits):
                delays.append(int(30*(1+hits[0])))
            else:
                uncaptured+=1
    return dict(episodes=n,missed=uncaptured,by_30s=sum(t<=30 for t in delays),by_60s=sum(t<=60 for t in delays),
                detected_median_seconds=float(np.median(delays)) if delays else None)


def score_rows(name,m,net,rows):
    scores=[]
    extreme=0
    for r in rows:
        ok=r["ok"]
        _,z=project(name,m,net,r)
        p=np.full(len(ok),np.nan)
        p[ok]=prob(binary(z),m["calibration"])[:,1]
        require(np.isfinite(p[ok]).all() and ((p[ok]>=0)&(p[ok]<=1)).all(),"score bounds")
        scores.append(p)
        x=r["narrow" if name=="old_narrow" else "wide"][ok]
        extreme+=int((scaled(x,m["scale"])[1]>.1).sum())
    return scores,extreme


def rates(truth,decision):
    w=truth==1
    a=int(decision[w].sum())
    b=int(decision[~w].sum())
    c=int((~decision[w]).sum())
    d=int((~decision[~w]).sum())
    divide=lambda x,y:x/y if y else None
    return dict(cm=[[d,b],[c,a]],n=len(w),sensitivity=divide(a,a+c),specificity=divide(d,d+b),
                precision=divide(a,a+b),npv=divide(d,d+c))


def pooled_intervals(truth,pred,groups):
    require(len(truth)==len(pred)==len(groups)>0,"grouped counts")
    labels,ids=np.unique(groups,return_inverse=True)
    if len(labels)<2:
        return {}
    cm=np.bincount(4*ids+2*truth+pred,minlength=len(labels)*4).reshape(-1,4)
    w=np.random.default_rng(2707).multinomial(len(cm),np.ones(len(cm))/len(cm),size=2000)
    tn,fp,fn,tp=(w@cm).T
    def divide(num,den):
        ok=den>0
        return np.quantile(num[ok]/den[ok],[.025,.975]).tolist() if ok.any() else None
    return dict(sensitivity=divide(tp,tp+fn),specificity=divide(tn,tn+fp),precision=divide(tp,tp+fp))


def per_group(rows,decisions):
    out={}
    bands=[("under18",0,18),("18–39",18,40),("40–64",40,65),("65+",65,121)]
    for label,lo,hi in bands:
        group=[(r,d) for r,d in zip(rows,decisions,strict=True) if r["age"] is not None and lo<=r["age"]<hi]
        if len(group)<5:
            continue
        a,b=zip(*group)
        keep=np.concatenate([r["ok"]&(r["y"]>=0) for r in a])
        y=np.concatenate([r["y"] for r in a])[keep]
        out[label]=dict(recordings=len(a),**rates(y==0,np.concatenate(b)[keep]))
    return out


def calibration_bins(y,p):
    bins=np.minimum((p*10).astype(int),9)
    return [dict(bin=int(b),n=int((bins==b).sum()),mean=float(p[bins==b].mean()),W=float(y[bins==b].mean()))
            for b in np.unique(bins)]


def action(rows,preds,cut,strict):
    d=[np.isfinite(a)&((a>cut) if strict else (a>=cut)) for a in preds]
    ys=np.concatenate([r["y"] for r in rows])
    eligible=np.concatenate([r["ok"] for r in rows])&(ys>=0)
    y=(ys[eligible]==0).astype(int)
    pred=np.concatenate(d)[eligible]
    checks={}
    for k in ("W","stable","N2","rotated"):
        checks[k],s=contrast(rows,preds,d,k)
        if k=="W":
            low=s
    # Quality failures count against the unconditional number of correctly captured W epochs.
    den=(ys==0).sum()
    full=float((pred&(y==1)).sum()/den) if den else None
    groups=np.concatenate([np.repeat(i,len(r["y"])) for i,r in enumerate(rows)])[eligible]
    return dict(cut=float(cut),strict=bool(strict),**rates(y,pred),contrasts=checks,ci=pooled_intervals(y,pred,groups),
                age=per_group(rows,d),timing=timing(rows,d),unconditional_W_recall=full),low


def assessment(rows,name,m,net,cut):
    preds,extreme=score_rows(name,m,net,rows)
    labels=np.concatenate([r["y"] for r in rows])
    ok=np.concatenate([r["ok"] for r in rows])&(labels>=0)
    g=np.concatenate([np.repeat(i,len(r["y"])) for i,r in enumerate(rows)])[ok]
    y=(labels[ok]==0).astype(int)
    p=np.concatenate(preds)[ok]
    z=np.column_stack([1-p,p])
    fixed,_=action(rows,preds,.5,False)
    matched,low=action(rows,preds,cut,True)
    return dict(fixed=fixed,matched=matched,metrics=metrics(y,z),ci=interval(y,z,g),
                bins=calibration_bins(y,p),extreme=extreme),low


def audit(root,stage,rows):
    doc=json.loads((root/(stage+".json")).read_text())
    y=np.concatenate([r["y"] for r in rows])
    quality=np.concatenate([r["ok"] for r in rows])
    chin=np.isfinite(np.concatenate([r["chin"] for r in rows]))
    known=y>=0
    ok=known&quality
    return dict(assigned=len(doc["records"]),accepted=len(rows),
          excluded=dict(Counter(r["exclude"] for r in doc["records"] if "exclude" in r)),
          epochs=len(y),unknown=int((~known).sum()),failed_with_label=int((known&~quality).sum()),
          failed_all=int((~quality).sum()),abstention_rate=float(1-quality.mean()),
          with_reference_abstention=float((~quality[known]).mean()),usable=int(ok.sum()),
          matched=int((ok&chin).sum()),W=int((ok&(y==0)).sum()),W_total=int((y==0).sum()),
          W_chin=int((ok&chin&(y==0)).sum()),sleep=int((ok&(y>0)).sum()),
          stages=np.bincount(y[ok],minlength=5).tolist(),usable_hours=float(ok.sum()/120))


def comparisons(evidence,paired,winner):
    ref=evidence["reference"]["matched"]
    change={}
    for name in ("weighted","causal","old_wide"):
        z=evidence[name]["matched"]
        change[name]=dict(low=estimate(paired[name]-paired["reference"]),
            sensitivity=z["sensitivity"]-ref["sensitivity"],specificity=z["specificity"]-ref["specificity"])
    baseline=evidence["old_wide"]["fixed"]["contrasts"]["W"]
    primary=baseline.get("miss_difference",{})
    replicated=baseline["n"]>=30 and primary.get("ci") is not None and primary["ci"][0]>0
    ch=change[winner]
    checks=dict(support=ch["low"]["n"]>=30,low_recall_improves=ch["low"]["ci"] is not None and ch["low"]["ci"][0]>0,
                sleep_specificity=ch["specificity"]>=-.02,W_sensitivity=ch["sensitivity"]>=-.02)
    return dict(replication_criterion=bool(replicated),winner=winner,changes=change,checks=checks,
                candidate_criterion=all(checks.values()))


def evaluate(root,stage):
    require(stage in ("internal","external"),"assessment only")
    torch.set_num_threads(2)
    lock,models,net=frozen(root)
    rows=load(root,stage)
    evidence={}
    paired={}
    counts=audit(root,stage,rows)
    print(stage,counts,flush=True)
    for name in MODELS:
        evidence[name],paired[name]=assessment(rows,name,models[name],net,lock["cuts"][name])
        print(name,"fixed",evidence[name]["fixed"]["cm"],"matched",evidence[name]["matched"]["cm"],flush=True)
    results=comparisons(evidence,paired,lock["chosen"])
    print(results,flush=True)
    write(root/(stage+"_results.json"),dict(clinical_output="abstain",role=stage,
          source=hashed(root/(stage+".json")),model=hashed(root/"models/lock.json"),
          assessment=hashed(Path(__file__)),counts=counts,models=evidence,results=results))


if __name__=="__main__":
    os.umask(0o077)
    evaluate(private(sys.argv[2]),sys.argv[1])
