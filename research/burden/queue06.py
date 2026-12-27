"""Post hoc diagnostic. Allocate review time without suppressing a whole file."""
from pathlib import Path
import os
import json
import sys
import numpy as np
from ingest06 import load,prior,private,write,hashed,require,score
from fit06 import frozen as record_gate,inputs,predict
from context06 import frozen,logits,pack,binary,prob,TASKS
from evaluate06 import ratio,exact
from stress05 import ci
from fit05 import raw,marked


def allocate(p,percent):
    """Highest ranks in ALL usable epochs, blind to annotation availability and type."""
    require(len(p)>0 and np.isfinite(p).all() and percent in (1,2,5,10),"budget")
    n=int(np.ceil(percent*len(p)/100))
    a=np.zeros(len(p),bool)
    a[np.argsort(-p,kind="stable")[:n]]=True
    return a


def compare(rows,scores,percent,key,spatial):
    data=[]
    top1=[]
    reviewed=[]
    for r,p in zip(rows,scores,strict=True):
        pick=allocate(p,percent)
        ok=r["clean"]
        track=np.zeros(len(ok),bool)
        track[ok]=pick
        # Ranking happened before applying the reference mask.
        if not r["abnormal"]:
            continue
        kind=TASKS.index(key)
        y=r["y"]
        pos=(y>0) if kind==0 else (y==kind)
        eligible=pos&ok
        aligned=[ix for k,ix in r["hits"] if (kind==0 or k==kind) and ix and ok[ix].any()]
        data.append([pick.sum(),len(p),eligible.sum(),(track&eligible).sum(),len(aligned),
                     sum(track[ix].any() for ix in aligned),int((track&(y<0)).sum())])
        if r["sparse"].any():
            a=r["sparse"]
            v=r["lead"]
            s=raw(spatial,v.reshape(len(v)*19,-1)).reshape(len(v),19)
            labels=marked(r["tags"][a])
            hit=labels[np.arange(len(v)),s.argmax(1)]
            top1.extend((hit&track[a])[pos[a]].tolist())
            reviewed.extend(track[a][pos[a]].tolist())
    count,length,n,h,total,found,unknown=np.array(data).T
    has=n>0
    return dict(reused_abnormal_files=len(data),review_windows=int(count.sum()),available=int(length.sum()),
                seconds=int(count.sum()*2),without_time_label=int(unknown.sum()),captured=ratio(h,n),
                people=exact((h>0).sum(),has.sum()),within=ci(h[has]/n[has]),annotation_rows=ratio(found,total),
                sparse=dict(windows=len(reviewed),reviewed=sum(reviewed),top_lead_and_reviewed=sum(top1)))


def run(root):
    rows=load(root,"assessment")
    previous=prior(root)
    net,m=frozen(root)
    x,y,g,features,abnormal=pack(rows,m["scale"])
    z=logits(net,x)
    split=np.cumsum([r["clean"].sum() for r in rows])[:-1]
    sections={}
    for i,t in enumerate(TASKS):
        s=prob(binary(z[:,i]),m["calibration"][i])[:,1]
        p=score(previous[t],features)
        sections[t]={}
        for name,v in (("previous",p),("cnn",s)):
            a=np.split(v,split)
            sections[t][name]={str(budget):compare(rows,a,budget,t,previous["lead"]) for budget in (1,2,5,10)}
    # Fixed, pre-existing gate diagnostics without choosing an assessment-derived threshold.
    lock,models=record_gate(root)
    q=inputs(rows,previous["any"])
    r=predict(models[lock["selected"]],q)
    on=r>models[lock["selected"]]["cut"]
    # Full evaluation in the original release order. Omit individual scores and keys.
    def contributions(model,values):
        centre=np.array(model["scale"]["centre"])
        original=predict(model,{"features":values})
        results={}
        for j in range(17):
            ix=np.arange(values.shape[1])%17==j
            reset=values.copy()
            reset[:,ix]=centre[ix]
            results[lock["features"][j].removeprefix("median_mean_")]=float(np.mean(abs(original-predict(model,{"features":reset}))))
        return dict(sorted(results.items(),key=lambda p:-p[1])[:5])
    importance=contributions(models[lock["selected"]],q["features"])
    wide=np.array([int(r["abnormal"]) for r in rows],bool)
    cut_loss={}
    for name,mask in [("normal_files",~wide),("abnormal_files",wide)]:
        cut_loss[name]=dict(before=int(sum((p>=lock["epoch_cut"]).any() for p,keep in zip(q["epochs"],mask) if keep)),
                     gate_only=int(on[mask].sum()),group_size=int(mask.sum()))
    write(root/"queue.json",dict(clinical_output="abstain",post_hoc=True,results=sections,gate_counts=cut_loss,
       feature_sensitivity=importance,model=hashed(root/"temporal/lock.json"),gate=hashed(root/"record/lock.json"),
       script=hashed(Path(__file__))))
    print("gate",cut_loss,"features",importance)
    for k,d in sections.items():
        for method in d:
            v=d[method]["5"]
            print(k,method,v["captured"],v["people"]["count"],v["sparse"])


if __name__=="__main__":
    os.umask(0o077)
    run(private(sys.argv[1]))
