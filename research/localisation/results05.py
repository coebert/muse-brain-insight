"""Frozen comparisons. Publish only aggregate metrics, never waveforms or subject rows."""
import json
import sys
import os
from pathlib import Path
import numpy as np
from sklearn.metrics import roc_auc_score,average_precision_score
from scipy.stats import rankdata
from acquire05 import private,hashed,write,SEED
from features05 import load,NAMES,SIDE
from fit05 import frozen,raw,score,scaled,TASKS,usable,marked,support
from stress05 import ci
from scoring import metrics,interval

ALL=(*TASKS,"old")


def within(y,p,g):
    out=[]
    for k in np.unique(g):
        a=g==k
        if len(np.unique(y[a]))<2:
            continue
        tn=y[a]
        n=int(np.ceil(a.sum()*.05))
        top=np.argsort(-p[a],kind="stable")[:n]
        out.append([roc_auc_score(tn,p[a]),average_precision_score(tn,p[a]),tn.mean(),
                    tn[top].sum()/tn.sum(),tn[top].mean()])
    return np.asarray(out).reshape(-1,5)


def macro(v):
    return {k:ci(a) for k,a in zip(("auc","ap","prevalence","recall5","precision5"),v.T)}


def rotate(y,p,g):
    # Null control across ordered eligible windows, with within-person prevalence unchanged.
    rng=np.random.default_rng(SEED)
    shifts=[]
    half=[]
    for k in np.unique(g):
        a=g==k
        s=y[a]
        m=int(s.sum())
        n=len(s)
        half.append(np.roll(s,n//2))
        if m==0 or m==n:
            continue
        z=rankdata(p[a])
        rotations=rng.integers(1,n,size=500)
        ix=(np.flatnonzero(s)[:,None]+rotations[None,:])%n
        shifts.append((z[ix].sum(0)-m*(m+1)/2)/(m*(n-m)))
    if not shifts:
        return {}
    # Match rows to sorted groups, including single-class files.
    pooled=roc_auc_score(np.concatenate(half),np.concatenate([p[g==k] for k in np.unique(g)]))
    control=np.mean(shifts,axis=0)
    return dict(half_pooled=float(pooled),null_within=np.quantile(control,[.025,.5,.975]).tolist())


def at_cut(y,p,g,cut):
    if cut is None:
        return None
    q=(p>=cut).astype(int)
    a=metrics(y,np.c_[1-q,q])
    u=interval(y,np.c_[1-q,q],g)
    return dict(cut=float(cut),cm=a["cm"],sensitivity=a["sensitivity"],specificity=a["specificity"],
        precision=a["precision"][1],ci={c:u[c] for c in ["sensitivity","specificity"] if c in u})


def stats(y,p,g,cut):
    z=np.c_[1-p,p]
    return dict(pooled=metrics(y,z),ci=interval(y,z,g),review=at_cut(y,p,g,cut),control=rotate(y,p,g),
                macro=macro(within(y,p,g)))


def predictions(rows,models):
    # Score all clean windows without using labels. Apply assessment masks afterwards.
    sizes=[r["clean"].sum() for r in rows]
    for r in rows:
        r.update(scores={},warnings={})
    for t in ALL:
        m=models[t]
        x=np.concatenate([r["base" if t=="old" else "X"][r["clean"]] for r in rows])
        vals=score(m,x)
        warning=scaled(x,m["scale"])[1]>.1
        start=0
        for r,n in zip(rows,sizes):
            arr=np.full(len(r["clean"]),np.nan)
            arr[r["clean"]]=vals[start:start+n]
            r["scores"][t]=arr
            r["warnings"][t]=warning[start:start+n]
            start+=n


def labels(rows,task):
    data=[]
    for r in rows:
        # The exact study 04 comparator used only files with a mark before quality exclusion.
        if not np.any(r["y"]>0):
            continue
        keep,y=usable(r,task)
        if not keep.any():
            continue
        x=r["X"][keep]
        # Shape or delta baseline, pre-defined without adaptation to the assessment people.
        rule=x[:,len(NAMES)+(0 if task=="delta" else NAMES.index("turn35"))]
        data.append([y[keep],r["scores"][task][keep],r["scores"]["old"][keep],rule,
                     np.full(keep.sum(),r["id"])])
    return [np.concatenate(v) for v in zip(*data)]


def row_audit(rows,task,m):
    # Row capture conditional on plausible alignment. Shared decisions are not independent.
    counts=dict(family_rows_on_contributing_files=0,aligned=0,usable=0,reviewed=0,reviewed_budget=0)
    hist=[]
    for r in rows:
        p=r["scores"][task]
        budget=np.argsort(-p,kind="stable")[:int(np.ceil(r["clean"].sum()*.05))]
        n=hit=0
        for k,indices in r["hits"]:
            if task!="any" and k!=(1 if task=="sharp" else 2):
                continue
            counts["family_rows_on_contributing_files"]+=1
            if not indices:
                continue
            counts["aligned"]+=1
            if not r["clean"][indices].any():
                continue
            counts["usable"]+=1
            n+=1
            captured=int((p[indices]>=m["cut"]).any())
            hit+=captured
            counts["reviewed"]+=captured
            counts["reviewed_budget"]+=int(np.isin(indices,budget).any())
        if n:
            hist.append(hit/n)
    return dict(**counts,macro=ci(hist))


def temporal(rows,t,models):
    y,p,old,rule,g=labels(rows,t)
    new_stats=stats(y,p,g,models[t]["cut"])
    old_stats=stats(y,old,g,models["old"]["cut"]) if t=="any" else dict(macro=macro(within(y,old,g)),
            ranking_auc=float(roc_auc_score(y,old)),ranking_ap=float(average_precision_score(y,old)))
    if t=="any" and (old_stats["pooled"]["cm"]!=[[12172,65],[1401,72]] or
            abs(old_stats["pooled"]["auroc"]-.8592010663352179)>1e-9):
        raise ValueError("archived study does not reproduce")
    return dict(support=support(y,g),new=new_stats,old=old_stats,rule=macro(within(y,rule,g)),
                paired_change=macro(within(y,p,g)-within(y,old,g)),rows=row_audit(rows,t,models[t]))


def group_mean(v,g):
    return ci([float(v[g==k].mean()) for k in np.unique(g)])


def sparse_stats(rows,models,family):
    data=[]
    for r in rows:
        a=r["sparse"]
        b=np.ones(int(a.sum()),bool) if family=="any" else r["y"][a]==(1 if family=="sharp" else 2)
        if not b.any():
            continue
        y=marked(r["tags"][a][b])
        x=r["lead"][b]
        s=raw(models["lead"],x.reshape(len(x)*19,-1)).reshape(-1,19)
        rule=np.where((r["y"][a][b]==2)[:,None],x[:,:,0],x[:,:,NAMES.index("turn35")])
        passed=r["scores"][family][a][b]>=models[family]["cut"]
        data.append([y,s,rule,passed,np.full(len(y),r["id"])])
    if not data:
        return {"windows":0}
    y,s,rule,passed,g=[np.concatenate(v) for v in zip(*data)]
    n=y.sum(1)
    unilateral=abs(y@SIDE)==n
    truth=np.sign(y@SIDE)
    selected=np.argsort(-s,axis=1,kind="stable")
    correct=y[np.arange(len(y)),selected[:,0]]
    original=y[np.arange(len(y)),rule.argmax(1)]
    side=np.sign(s[:,SIDE==1].max(1)-s[:,SIDE==-1].max(1))
    asym=np.sign(rule[:,SIDE==1].max(1)-rule[:,SIDE==-1].max(1))
    hits=(side==truth)&unilateral
    return dict(windows=len(y),people=len(np.unique(g)),top1=int(correct.sum()),
            hit=group_mean(correct,g),rule=group_mean(original,g),chance=group_mean(n/19,g),
            change=group_mean(correct-original,g),both=int((correct&passed).sum()),
            review=int(passed.sum()),top3=int(np.take_along_axis(y,selected[:,:3],axis=1).any(1).sum()),
            side_windows=int(unilateral.sum()),side_hits=int(hits.sum()),side=group_mean(hits[unilateral],g[unilateral]),
            side_rule=group_mean((asym==truth)[unilateral],g[unilateral]))


def extent_stats(rows,m,family):
    data=[]
    for r in rows:
        a,y=usable(r,"extent")
        if family!="any":
            a&=r["y"]==(1 if family=="sharp" else 2)
        if a.any():
            data.append((r["X"][a],y[a],np.full(a.sum(),r["id"])))
    if not data:
        return dict(windows=0)
    x,y,g=[np.concatenate(v) for v in zip(*data)]
    p=score(m,x)
    return dict(support=support(y,g),pooled=metrics(y,np.c_[1-p,p]),interval=interval(y,np.c_[1-p,p],g),
                within=macro(within(y,p,g)))


def negative(rows,models):
    out={}
    for t in ALL:
        p=[r["scores"][t][r["clean"]] for r in rows]
        out[t]=dict(review_fraction=ci([(a>=models[t]["cut"]).mean() for a in p]),
            high_fraction=ci([(a>=.5).mean() for a in p]),any_review=sum(int((a>=models[t]["cut"]).any()) for a in p),
            any_high=sum(int((a>=.5).any()) for a in p),extreme=ci([r["warnings"][t].mean() for r in rows]))
    return out


def coverage(rows):
    return dict(records=len(rows),epochs=sum(len(r["y"]) for r in rows),clean=sum(int(r["clean"].sum()) for r in rows),
          uncertain=sum(int((r["y"]<0).sum()) for r in rows),positive_pre_qc=sum(int((r["y"]>0).sum()) for r in rows),
          eligible_recordings=sum(int((r["y"]>0).any()) for r in rows),
          tagged=sum(int(((r["tags"]>0)&r["clean"]).sum()) for r in rows))


def run(root):
    models=frozen(root)
    rows=load(root,"assessment")
    abnormal=[r for r in rows if r["split"]=="test"]
    neg=[r for r in rows if r["split"]=="negative"]
    predictions(rows,models)
    d=dict(clinical_output="abstain",reused=coverage(abnormal),new_normal=coverage(neg),
           negative=negative(neg,models),time={},extent={},sparse={},version="localisation-05",
           code=hashed(Path(__file__)),model=hashed(root/"model/lock.json"),data=hashed(root/"assessment.json"))
    for t in TASKS:
        d["time"][t]=temporal(abnormal,t,models)
        d["sparse"][t]=sparse_stats(abnormal,models,t)
        d["extent"][t]=extent_stats(abnormal,models["extent"],t)
        print(t,d["time"][t]["new"]["pooled"],d["sparse"][t]["windows"],flush=True)
    write(root/"results.json",d)


if __name__=="__main__":
    os.umask(0o077)
    run(private(sys.argv[1]))
