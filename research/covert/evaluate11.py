"""Only frozen outputs. All results are cue-side metrics, never clinical estimates."""
import os,sys,json
from pathlib import Path
import numpy as np
from sklearn.metrics import average_precision_score
import torch
from read11 import HERE,private,hashed,write,require,distinct,LEADS
from fit11 import (ALL,ORDER,TASKS,estimate,subset,split,group,within,restore,locked,
                   project,design,digest,audit)
from fit09 import auc
from transfer11 import transfer

def contrast(x,y):
    return estimate([x[k]-y[k] for k in sorted(set(x)&set(y))])

def ci(n,d):
    a,b=np.asarray(n,float),np.asarray(d,float)
    require(a.shape==b.shape and a.ndim==1 and np.isfinite(a+b).all(),"bootstrap")
    if b.sum()==0:
        return dict(mean=None,ci=None)
    j=np.random.default_rng(2712).integers(0,len(a),size=(5000,len(a)))
    ar,br=a[j].sum(1),b[j].sum(1)
    good=br>0
    return dict(mean=float(a.sum()/b.sum()),ci=np.quantile(ar[good]/br[good],[.025,.975]).tolist()
                if (b>0).sum()>1 and good.sum()>0 else None)

def applied(d,p,t):
    y=d["y"]
    keep=np.maximum(1-p,p)>=t
    z=(p>=.5).astype(int)
    _,j=np.unique(d["person"],return_inverse=True)
    def count(ok):
        return np.bincount(j,weights=ok)
    tn,fp,fn,tp=[count(keep&(y==actual)&(z==pred)) for actual in (0,1) for pred in (0,1)]
    n=tn+fp+fn+tp
    return dict(confusion=[int(v.sum()) for v in (tn,fp,fn,tp)],abstained=int((~keep).sum()),
        mistakes=int((fp+fn).sum()),coverage=ci(n,count(y>=0)),abstention=ci(count(~keep),count(y>=0)),
        accuracy=ci(tp+tn,n),sensitivity=ci(tp,tp+fn),specificity=ci(tn,tn+fp),precision=ci(tp,tp+fp))

def describe(d,p,raw):
    y=d["y"]
    require(len(y)==len(p)>0 and np.isfinite(p).all() and p.min()>=0 and p.max()<=1,"scores")
    a=within(d,p)
    r=within(d,raw)
    bins=[]
    for j in range(10):
        m=np.minimum((p*10).astype(int),9)==j
        if m.any():
            bins.append([int(m.sum()),float(p[m].mean()),float(y[m].mean())])
    people,rev=np.unique(d["person"],return_inverse=True)
    sums=np.bincount(rev,weights=(p-y)**2)
    ap={}
    for f in np.unique(d["file"]):
        z=d["file"]==f
        if len(np.unique(y[z]))==2:
            ap.setdefault(d["person"][z][0],[]).append(average_precision_score(y[z],p[z]))
    return dict(trials=len(y),right=int(y.sum()),people=len(people),recordings=len(set(d["file"])),
        auc=estimate(list(a.values())),uncalibrated_auc=estimate(list(r.values())),
        ap=estimate([np.mean(v) for v in ap.values()]),pooled_ap=float(average_precision_score(y,p)) if y.sum() else None,
        brier=ci(sums,np.bincount(rev)),ece=float(sum(n*abs(u-v) for n,u,v in bins)/len(y)),bins=bins,
        forced=applied(d,p,.5),selective=applied(d,p,.70),
        auc_histogram=np.histogram(list(a.values()),[0,.4,.5,.6,.7,.8,.9,1.])[0].tolist(),
        confidence=float(np.maximum(1-p,p).mean())),a

def score(root,lock,t,k,d):
    model=restore(root,t,k,lock)
    z=design(d,k)
    return project(model,z),project(model,z,True)

def support(d):
    ok=d["task"]&d["base"]
    return {t:dict(people=len(set(d["person"][d["mode"]==i])),
             total=int((d["mode"]==i).sum()),included=int(((d["mode"]==i)&ok).sum())) for i,t in enumerate(TASKS)}

def panels(root,lock,d,task,include_emg=True):
    measures={}
    rows={}
    selected={}
    for family in TASKS:
        chosen=lock["tasks"][family]["chosen"]
        keys=(ALL if include_emg else ALL[:-1]) if family==task else (chosen,)
        for k in keys:
            p,r=score(root,lock,family,k,d)
            name=k if family==task else "cross"
            rows[name],measures[name]=describe(d,p,r)
            if k==chosen:
                selected[family]=p
    pick=lock["tasks"][task]["chosen"]
    return dict(primary=pick,models=rows,comparisons={k:contrast(measures[pick],v) for k,v in measures.items() if k!=pick},
                cross_model=lock["tasks"][TASKS[1-TASKS.index(task)]]["chosen"]),selected

def summary_trace(d):
    # Participant-balanced grand averages only. Time curves are filtered relative EEG.
    x=d["x"][:,:2].astype(float)
    freq=np.abs(np.fft.rfft(x*np.hanning(256)))**2
    freq=freq[:,:,14:61]
    freq/=freq.sum(-1,keepdims=True)
    out={}
    for i,name in enumerate(("left","right")):
        people=np.unique(d["person"][d["y"]==i])
        require(len(people)>=5,"small display group")
        masks=[(d["person"]==v)&(d["y"]==i) for v in people]
        out[name]=dict(people=len(people),curve=np.mean([x[m].mean(0) for m in masks],0).round(5).tolist(),
               spectrum=np.mean([freq[m].mean(0) for m in masks],0).round(6).tolist())
    return out

def check_side(root,lock,d,t,p):
    k=lock["tasks"][t]["chosen"]
    flip=np.arange(len(LEADS))^1
    swapped=d|dict(x=d["x"][:,flip])
    alt=project(restore(root,t,k,lock),design(swapped,k))
    a=within(d,p)
    scores=[]
    for i in range(0,len(LEADS),2):
        q=np.arange(len(LEADS))
        q[i:i+2]=q[i:i+2][::-1]
        w=project(restore(root,t,k,lock),design(d|dict(x=d["x"][:,q]),k))
        scores.append(dict(pair=" / ".join(LEADS[i:i+2]),abs_change=float(np.abs(w-p).mean()),
            auc_drop=contrast(a,within(d,w))))
    first=design(d,"ratio")
    return dict(fully_swapped=estimate(list(within(d,alt).values())),influence=scores,
        c3_c4_logratio_auc=[estimate(list(within(d,first[:,j]).values())) for j in (0,2)])

def samecue(d,p):
    # Score assigned to the side requested, same sign for both sides.
    s=np.where(d["y"]==1,p,1-p)
    active,quiet=group(d,"overt"),group(d,"imagery")
    amb=group(d,"all_overt")&(d["arm"]<0)
    diffs=[]
    rank=[]
    available=0
    n1=n0=0
    for k in np.unique(d["person"]):
        paired=[]
        fixed=[]
        for side in (0,1):
            mask=(d["person"]==k)&(d["y"]==side)
            ix=active&mask
            if ix.any() and (mask&quiet).any():
                paired.append(s[ix].mean()-s[mask&quiet].mean())
            if ix.any() and (mask&amb).any():
                sel=mask&(active|amb)
                fixed.append(auc(active[sel].astype(int),s[sel]))
                available+=1
                n1+=int(ix.sum())
                n0+=int((mask&amb).sum())
        if len(paired)==2:
            diffs.append(float(np.mean(paired)))
        if fixed:
            rank.append(float(np.mean(fixed)))
    return dict(overt_minus_imagery=estimate(diffs),active_vs_ambiguous=estimate(rank),
        eligible_sides=available,active=n1,ambiguous=n0)

def slices(root,lock,d):
    rows={}
    for label,mask in [("stricter",group(d,"imagery",1.10)),("unflagged",group(d,"all")),
        ("unfiltered",group(d,"all",ignore_flags=True)),("no_flags",group(d,"imagery",ignore_flags=True)),
        ("all_overt",group(d,"all_overt")),("opposite",group(d,"opposite"))]:
        e=subset(d,mask)
        table={}
        if len(e["y"]):
            for task in TASKS:
                k=lock["tasks"][task]["chosen"]
                p,_=score(root,lock,task,k,e)
                table[task]=estimate(list(within(e,p).values()))
            if label not in ("all_overt","opposite"):
                p,_=score(root,lock,"imagery","muscle",e)
                table["muscle"]=estimate(list(within(e,p).values()))
        rows[label]=dict(trials=int(mask.sum()),people=len(set(e["person"])),aucs=table)
    return rows

def evaluate(root):
    torch.set_num_threads(2)
    lock=locked(root)
    distinct(root,True)
    d=split(root,"test")
    other,tally=transfer(root)
    require(not set(other["person"])&set(d["person"]),"participant namespace")
    body=dict(version="11",clinical_use=False,clinical_output="abstain",eligible_awake_nmb=0,
           false_reassurance_rate=None,lock=hashed(root/"model/lock.json"),assessment=digest(root,True),
           transfer=hashed(root/"us.json"),analysis=hashed(HERE/"evaluate11.py"),diagnostic=hashed(HERE/"SPECIFICITY.md"),
           us_tally=tally,us_support=support(other),support=audit(d),cases={},display={},swap={})
    for i,task in enumerate(TASKS):
        e=subset(d,group(d,task))
        result,chosen=panels(root,lock,e,task)
        body["cases"][task]=result
        body["display"][task]=summary_trace(e)
        body["swap"][task]=check_side(root,lock,e,task,chosen[task])
        m=other["task"]&other["base"]&(other["mode"]==i)
        ext=subset(other,m)
        body["cases"]["us_"+task]=panels(root,lock,ext,task,False)[0]
    allowed=(d["base"]&d["task"]&d["emg"])
    clean=subset(d,allowed)
    p,_=score(root,lock,"overt",lock["tasks"]["overt"]["chosen"],clean)
    body["fixed_cue"]=samecue(clean,p)
    body["slices"]=slices(root,lock,d)
    write(root/"results.json",body)

if __name__=="__main__":
    evaluate(private(sys.argv[1]))
