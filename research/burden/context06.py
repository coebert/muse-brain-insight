"""Exploratory temporal CNN over fixed relative descriptors from NMT."""
import os
import sys
import json
from pathlib import Path
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from ingest06 import HERE,private,prior,require,hashed,write,load
from fit05 import TASKS,scale,scaled,balanced,macro_ap,quantile,score
from history_model import calibrate,prob
from sequence04 import binary
from features05 import LABELS
from results05 import within,macro
from scoring import metrics,interval

D=len(LABELS)
EPOCHS=12


class Context(nn.Module):
    def __init__(self):
        super().__init__()
        self.embed=nn.Linear(D+1,32)
        self.context=nn.Sequential(nn.Conv1d(32,24,3),nn.GELU(),nn.Dropout(.15),nn.Conv1d(24,16,3),nn.GELU())
        self.readout=nn.Sequential(nn.Dropout(.15),nn.Linear(48,3))
    def forward(self,x):
        h=F.gelu(self.embed(x))*x[:,:,-1:]
        return self.readout(torch.cat([h[:,2],self.context(h.transpose(1,2)).squeeze(-1)],1))


def windows(z,ok):
    require(len(z)==len(ok) and len(z)>0 and z.shape[1]==D and np.isfinite(z[ok]).all(),"input")
    ids=np.flatnonzero(ok)
    x=np.zeros((len(ids),5,D+1),dtype="float32")
    x[:,2,:-1]=z[ids]
    x[:,2,-1]=1
    for sign in (-1,1):
        active=np.ones(len(ids),bool)
        for i in (1,2):
            j=ids+sign*i
            active&=(j>=0)&(j<len(ok))&ok[np.clip(j,0,len(z)-1)]
            k=2+sign*i
            x[active,k,:D]=z[j[active]]
            x[active,k,D]=1
    return x


def scaler(rows):
    records=[v["X"][v["clean"]] for v in rows if v["abnormal"]]
    return scale(np.concatenate(records),np.concatenate([np.full(len(x),1/len(x)) for x in records]))


def pack(rows,s):
    data=[]
    for r in rows:
        ok=r["clean"]
        x=r["X"][ok]
        valid=np.zeros_like(r["X"])
        valid[ok]=scaled(x,s)[0]
        length=len(x)
        y=r["y"][ok].copy()
        if not (r["y"]>0).any():
            y[:]=-1
        data.append((windows(valid,ok),y,np.repeat(r["id"],length),x,np.repeat(r["abnormal"],length)))
    return [np.concatenate(item) for item in zip(*data)]


def valid(y,k):
    return y>=0 if k==0 else (y==0)|(y==k)


def loss_weights(y,g):
    weights=np.zeros((len(g),3),"float32")
    for k in range(3):
        keep=valid(y,k)
        for j in np.unique(g):
            if np.unique((y[keep&(g==j)]>0)).size<2:
                keep[g==j]=False
        require(keep.sum()>0,"insufficient contrast")
        weights[keep,k]=balanced((y[keep]>0).astype(int),g[keep])/keep.mean()
    return torch.from_numpy(weights)


def logits(net,x):
    net.eval()
    with torch.inference_mode():
        return np.concatenate([net(torch.from_numpy(x[i:i+512])).numpy() for i in range(0,len(x),512)]).astype(float)


def fit(root):
    torch.set_num_threads(2)
    torch.manual_seed(2706)
    torch.use_deterministic_algorithms(True)
    d=private(root/"temporal")
    require(not (d/"lock.sha256").exists(),"existing model")
    samples=load(root,"development")
    f,v,c=[[r for r in samples if r["abnormal"] and r["split"]==k] for k in ("fit","selection","calibration")]
    s=scaler(f)
    x,y,g,_,_=pack(f,s)
    a,b,j,_,_=pack(v,s)
    w=loss_weights(y,g)
    tr=torch.from_numpy(x)
    target=torch.from_numpy((y>0).astype("float32"))[:,None].expand(-1,3)
    model=Context()
    opt=torch.optim.AdamW(model.parameters(),lr=.0015,weight_decay=.015)
    best=-1.
    history=[]
    for epoch in range(EPOCHS):
        model.train()
        total=0.
        for ix in torch.randperm(len(tr)).split(384):
            z=model(tr[ix])
            loss=(F.binary_cross_entropy_with_logits(z,target[ix],reduction="none")*w[ix]).mean()
            opt.zero_grad()
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(),1.)
            opt.step()
            total+=float(loss.detach())*len(ix)
        val=logits(model,a)
        aps={}
        for k,key in enumerate(TASKS):
            use=valid(b,k)
            aps[key]=macro_ap((b[use]>0).astype(int),val[use,k],j[use])
        obj=float(np.mean(list(aps.values())))
        history.append(dict(epoch=epoch+1,loss=total/len(tr),ap=aps,mean_ap=obj))
        if obj>best:
            best=obj
            chosen=epoch+1
            torch.save(model.state_dict(),d/"context.pt")
        print(epoch+1,round(total/len(tr),4),round(obj,4),flush=True)
    model.load_state_dict(torch.load(d/"context.pt",map_location="cpu",weights_only=True))
    a,b,j,_,_=pack(c,s)
    val=logits(model,a)
    calibration=[]
    cuts=[]
    for k in range(3):
        used=valid(b,k)
        pair=binary(val[used,k])
        truth=(b[used]>0).astype(int)
        params=calibrate(pair,truth)
        require(params[0]>1e-8,"degenerate calibration")
        calibration.append(params)
        cuts.append(quantile(prob(pair,params)[truth==0,1],j[used][truth==0]))
    lock=dict(clinical_output="abstain",history=history,chosen=chosen,params=sum(v.numel() for v in model.parameters()),
             scale=s,calibration=calibration,cuts=cuts,state=hashed(d/"context.pt"),
             code=hashed(Path(__file__)),development=hashed(root/"development.json"),protocol=hashed(HERE/"SUPPLEMENT.md"))
    write(d/"lock.json",lock)
    (d/"lock.sha256").write_text(hashed(d/"lock.json")+"\n")


def frozen(root):
    d=root/"temporal"
    require(hashed(d/"lock.json")== (d/"lock.sha256").read_text().strip(),"temporal lock")
    m=json.loads((d/"lock.json").read_text())
    require(m["code"]==hashed(Path(__file__)) and m["state"]==hashed(d/"context.pt") and
            m["development"]==hashed(root/"development.json") and m["protocol"]==hashed(HERE/"SUPPLEMENT.md"),"changed inputs")
    net=Context()
    net.load_state_dict(torch.load(d/"context.pt",map_location="cpu",weights_only=True))
    return net.eval(),m


def assess(root):
    torch.set_num_threads(2)
    net,m=frozen(root)
    old=prior(root)
    rows=load(root,"assessment")
    x,y,g,features,abnormal=pack(rows,m["scale"])
    z=logits(net,x)
    results={}
    for k,key in enumerate(TASKS):
        p=prob(binary(z[:,k]),m["calibration"][k])[:,1]
        mask=valid(y,k)
        t=(y[mask]>0).astype(int)
        est=p[mask]
        people=g[mask]
        earlier=score(old[key],features[mask])
        ref=within(t,earlier,people)
        new=within(t,est,people)
        distribution=np.c_[1-est,est]
        flags=p>=m["cuts"][k]
        negatives=np.unique(g[abnormal==0])
        fn=sum(int(flags[g==j].any()) for j in negatives)
        row_count=hit=0
        for r in rows:
            if not r["abnormal"]:
                continue
            original=np.zeros(len(r["clean"]),bool)
            original[r["clean"]]=flags[g==r["id"]]
            for code,idx in r["hits"]:
                if (k==0 or k==code) and idx and r["clean"][idx].any():
                    row_count+=1
                    hit+=int(original[idx].any())
        results[key]=dict(macro=macro(new),change=macro(new-ref),previous=macro(ref),pooled=metrics(t,distribution),
             ci=interval(t,distribution,people),normal_flagged=fn,normal=len(negatives),rows=row_count,row_hits=hit,
             cm_review=metrics(t,np.c_[~flags[mask],flags[mask]].astype(float))["cm"])
        print(key,results[key]["macro"]["ap"],fn,flush=True)
    write(root/"context.json",dict(clinical_output="abstain",tasks=results,model=hashed(root/"temporal/lock.json"),
                                   assessment=hashed(root/"assessment.json")))


if __name__=="__main__":
    os.umask(0o077)
    {"fit":fit,"assess":assess}[sys.argv[1]](private(sys.argv[2]))
