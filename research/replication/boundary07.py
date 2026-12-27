"""Post hoc clock sensitivity and paired performance analysis. Never alter a source label."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import sys
import io
import os
import json
import numpy as np
import torch
import h5py
from sklearn.metrics import roc_curve
from read07 import (assets,get,CODES,epoch_labels,hashed,private,write,require,HERE)
from fit07 import frozen,load
from evaluate07 import score_rows,action,estimate,masks


def edges(a):
    strict=epoch_labels(a)
    n=len(strict)
    full=a[:,:n*6000].reshape(6,n,6000)
    unique=(full.sum(axis=0)==1).all(axis=1)
    agree=full[:5,:,1:].all(axis=2)|full[:5,:,:-1].all(axis=2)
    accept=(agree.sum(0)==1)&unique
    result=np.where(accept,agree.argmax(0),-1)
    require(np.array_equal(strict[strict>=0],result[strict>=0]),"strict overlap")
    return strict,result


def relaxed(root,rows):
    jobs={r["id"]:r for r in json.loads((root/"allocation.json").read_text()) if r["site"]=="us"}
    def one(r):
        j=jobs[r["id"]]
        raw=get("us",assets(j)[2],j["hashes"][2])
        with h5py.File(io.BytesIO(raw)) as f:
            s=f["data/sleep_stages"]
            a=np.stack([s[key][0,:] for key in CODES])
        before,after=edges(a)
        require(np.array_equal(r["y"],before),"changed strict reference")
        return r|{"y":after}
    with ThreadPoolExecutor(3) as pool:
        out=list(pool.map(one,rows))
    return out


def partial(y,z):
    """Normalised integral over [0,0.10], using the first crossing at its upper bound."""
    require(len(np.unique(y))==2 and np.isfinite(z).all(),"both classes required")
    x,t,_=roc_curve(y,z,drop_intermediate=False)
    j=np.searchsorted(x,.1,side="left")
    edge=t[j-1]+(.1-x[j-1])*(t[j]-t[j-1])/(x[j]-x[j-1])
    return float(np.trapezoid(np.r_[t[:j],edge],np.r_[x[:j],.1])/.1)


def tradeoff(rows,p,q,cuts):
    differences=[]
    counts=[]
    for r,a,b in zip(rows,p,q,strict=True):
        w=r["ok"]&(r["y"]==0)
        s=r["ok"]&(r["y"]>0)
        one=a>cuts["causal"]
        two=b>cuts["reference"]
        counts.append([w.sum(),s.sum(),(one&~two&w).sum(),(~one&two&w).sum(),
                       (~one&two&s).sum(),(one&~two&s).sum()])
        pair=masks(r,"W")
        if pair is not None and s.any():
            idx=np.r_[pair[0],np.flatnonzero(s)]
            differences.append([partial(w[idx],a[idx]),partial(w[idx],b[idx])])
    data=np.array(counts)
    rng=np.random.default_rng(2707)
    boot=rng.multinomial(len(data),np.full(len(data),1/len(data)),size=5000)
    n,m,h,l,z,b=(boot@data).T
    totals=data.sum(axis=0)
    a=np.asarray(differences).reshape(-1,2)
    return dict(counts=dict(zip(("W","sleep","recovered_W","lost_W","recovered_sleep","lost_sleep"),
           totals.tolist(),strict=True)),W_change_ci=np.quantile((h-l)[n>0]/n[n>0],[.025,.975]).tolist(),
           specificity_change_ci=np.quantile((z-b)[m>0]/m[m>0],[.025,.975]).tolist(),
           low_partial=dict(causal=estimate(a[:,0]),reference=estimate(a[:,1]),paired=estimate(a[:,0]-a[:,1])))


def run(root):
    torch.set_num_threads(2)
    lock,models,net=frozen(root)
    cuts=lock["cuts"]
    results={}
    for stage in ("internal","external"):
        rows=load(root,stage)
        data=json.loads((root/(stage+"_results.json")).read_text())
        scores={name:score_rows(name,models[name],net,rows)[0] for name in ("causal","reference","old_wide")}
        for name in scores:
            strict=name!="old_wide"
            check,_=action(rows,scores[name],cuts[name] if strict else .5,strict)
            require(check["cm"]==data["models"][name]["matched" if strict else "fixed"]["cm"],"score mismatch")
        results[stage]=tradeoff(rows,scores["causal"],scores["reference"],cuts)
        print(stage,results[stage],flush=True)
    changed=relaxed(root,rows)
    before=np.concatenate([r["y"] for r in rows])
    after=np.concatenate([r["y"] for r in changed])
    report={}
    for name,p in scores.items():
        strict=name!="old_wide"
        result,low=action(changed,p,cuts[name] if strict else .5,strict)
        report[name]=result
        print(name,result["timing"],result["cm"],result["contrasts"]["W"]["miss_difference"],flush=True)
    doc=dict(clinical_output="abstain",secondary=True,source=hashed(root/"external.json"),study=hashed(root/"models/lock.json"),
        script=hashed(Path(__file__)),plan=hashed(HERE/"BOUNDARIES.md"),comparisons=results,clock=report,
        excluded_strict=int((before<0).sum()),excluded_relaxed=int((after<0).sum()),
        recovered=int(((before<0)&(after>=0)).sum()))
    write(root/"boundary.json",doc)
    print("Extra references",doc["recovered"],flush=True)


if __name__=="__main__":
    os.umask(0o077)
    run(private(sys.argv[1]))
