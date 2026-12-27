"""Frozen predictions, participant-clustered uncertainty and negative controls."""
import json,os,sys
from pathlib import Path
from collections import Counter
import numpy as np
import torch
from read09 import private,require,write,hashed,load,LEADS
from fit09 import combine,within,project,stats,subset,restore,frozen,ORDER
from evaluate07 import estimate,rates
from behaviour import metrics as quick


def contrast(a,b):
    require(set(a)==set(b),"unpaired people")
    return estimate([a[k]-b[k] for k in sorted(a)])


def describe(d,p,cut=.5):
    out=stats(d,p)
    out["hits"]=int(d["y"].sum())
    out["missed_hits"]=int(((p<cut)&(d["y"]==1)).sum())
    out["at_cut"]=rates(d["y"],p>=cut)
    out["cut"]=float(cut)
    out["within_summary"]=estimate(list(within(d,p).values()))
    return out


def uncertainty(d,p,cut):
    y=d["y"]
    ix=[np.where(d["person"]==k)[0] for k in np.unique(d["person"])]
    draws=np.random.default_rng(1209).integers(len(ix),size=(5000,len(ix)))
    unique,counts=np.unique(np.sort(draws,axis=1),axis=0,return_counts=True)
    items=[]
    for draw in unique:
        q=np.concatenate([ix[j] for j in draw])
        v=quick(y[q],p[q])
        rc=rates(y[q],p[q]>=cut)
        items.append({k:v[k] for k in ("auroc","ap","sensitivity","specificity","precision","brier")}
                     |dict(lower_sensitivity=rc["sensitivity"],lower_specificity=rc["specificity"]))
    out={}
    for k in items[0]:
        ar=np.repeat(np.array([v[k] for v in items],float),counts)
        out[k]=np.nanquantile(ar,[.025,.975]).tolist() if np.isfinite(ar).any() else None
    return out


def audit(records):
    out={}
    for k in ("train","choice","cal","test"):
        rows=[r for r in records if r["split"]==k]
        summary=sum((Counter(r["audit"]) for r in rows),Counter())
        out[k]=dict(people=len(set(r["id"] for r in rows)),recordings=len(rows),**dict(summary))
        for mode in ("pre","early"):
            d=combine(rows,mode)
            ok=len(d["y"])
            out[k][mode]=dict(usable=ok,hits=int(d["y"].sum()),withheld=summary["confirmed"]-ok,
                excluded_fast=sum(int(((r["rt"]>0)&(r["rt"]<375)).sum()) for r in rows) if mode=="early" else 0,
                withheld_fraction=1-ok/summary["confirmed"])
    return out


def quantiles(d,p):
    bins=np.zeros(len(p),int)
    for j in np.unique(d["file"]):
        at=np.where((d["file"]==j)&np.isfinite(d["hf"]))[0]
        if len(at)<12:
            continue
        l,h=np.quantile(d["hf"][at],[.25,.75])
        if l<h:
            bins[at[d["hf"][at]<=l]]=1
            bins[at[d["hf"][at]>=h]]=2
    return {g:describe(subset(d,bins==v),p[bins==v]) for g,v in (("low",1),("high",2)) if (bins==v).any()}


def ablate(d,model,k,p):
    # Descriptive replacement contrasts only. They change the input distribution.
    info={}
    original=d["x"].copy()
    for title,l,h in [("theta",4,8),("alpha",8,13),("beta",13,30),("upper_beta",20,30)]:
        z=np.fft.rfft(original,axis=2)
        z[:,:,l:h]=0
        q=np.fft.irfft(z,n=128,axis=2)
        q=q/np.maximum(q.std(-1,keepdims=True),1e-9)
        v=project(model,q,k)
        info[title]=dict(mean_abs_change=float(abs(p-v).mean()),flips=int(((p>=.5)!=(v>=.5)).sum()),
                         within=stats(d,v)["within"])
    return info


def calibration(d,p):
    bins=np.minimum((10*p).astype(int),9)
    return [dict(bin=int(i),n=int((bins==i).sum()),p=float(np.mean(p[bins==i])),rate=float(np.mean(d["y"][bins==i])))
            for i in np.unique(bins)]


def assess(root,rows,lock,mode):
    cfg=lock["modes"][mode]
    d=combine(rows,mode)
    y=d["y"]
    require(len(set(d["person"]))==5,"test population changed")
    constant=np.full(len(y),cfg["prevalence"])
    by_load=np.array([cfg["by_task"][str(j)] for j in d["task"]])
    candidates={"constant":describe(d,constant),"load":describe(d,by_load)}
    for k in ORDER:
        model=restore(root,mode,k,lock)
        p=project(model,d["x"],k)
        chosen=cfg["specs"][k]
        candidates[k]=describe(d,p,chosen["cut"])
        candidates[k].update(raw_within=stats(d,1/(1+np.exp(-project(model,d["x"],k,True))))["within"],
                             range=[float(p.min()),float(p.max())])
    k=cfg["chosen"]
    model=restore(root,mode,k,lock)
    p=project(model,d["x"],k)
    point=candidates[k]
    point["intervals"]=uncertainty(d,p,point["cut"])
    groups={}
    for key in ("task","visit"):
        for value in np.unique(d[key]):
            ix=d[key]==value
            groups[str(value)]=describe(subset(d,ix),p[ix])
    people=within(d,p)
    # Circularly mismatched scores retain the task, visit and person.
    wrong=p.copy()
    for j in np.unique(d["file"]):
        ix=d["file"]==j
        wrong[ix]=np.roll(p[ix],int(ix.sum())//2)
    ablation=ablate(d,model,k,p)
    checks=dict(rank=point["within_summary"]["ci"][0]>.5,skill=point["brier"]<candidates["constant"]["brier"],
              both_tasks=min(groups[g]["within"] for g in ("2","3"))>.5)
    print(mode,k,point["cm"],point["within_summary"],checks,flush=True)
    return dict(chosen=k,models=candidates,subgroups=groups,ablation=ablation,checks=checks,passed=all(checks.values()),
            proxy=quantiles(d,p),calibration=calibration(d,p),circular=describe(d,wrong),
            shift_change=contrast(people,within(d,wrong)),above_chance=sum(v>.5 for v in people.values()),
            weak=int((np.abs(p-.5)<.05).sum()),false_omission_people=len(set(d["person"][(p<.5)&(y==1)])),
            brier_skill=1-point["brier"]/candidates["constant"]["brier"])


def run(root):
    torch.set_num_threads(2)
    lock=frozen(root)
    dev=load(root,"dev")
    rows=load(root,"test")
    out={k:assess(root,rows,lock,k) for k in ("pre","early")}
    joint={}
    for mode in ("pre","early"):
        d=combine(rows,mode,True)
        k=lock["modes"][mode]["chosen"]
        z=project(restore(root,mode,k,lock),d["x"],k)
        if mode=="pre":
            base=d
            previous=within(d,z)
        else:
            require(all(np.array_equal(base[k],d[k]) for k in ("file","person","y","order","cue")),"paired trial mismatch")
            joint["change"]=contrast(within(d,z),previous)
        joint[mode]=describe(d,z)
    print("joint",joint["change"],flush=True)
    write(root/"results.json",dict(version="09",clinical_output="abstain",clinical_use=False,
          lock=hashed(root/"model/lock.json"),test=hashed(root/"test.json"),analysis=hashed(Path(__file__)),
          counts=audit(dev+rows),paired=joint,models=out))


if __name__=="__main__":
    os.umask(0o077)
    run(private(sys.argv[1]))
