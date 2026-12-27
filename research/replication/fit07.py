"""Freeze all candidates and cut points on the Dutch development partition only."""
import os
import json
from pathlib import Path
import sys
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from collect07 import load,source,require,hashed,private,write,HERE,predecessor
from read07 import NAMES
from fit05 import scale,scaled,raw,train,balanced,macro_ap
from history_model import prob,calibrate
from sequence04 import binary

FITTED=("reference","weighted","causal")
OLD=("old_wide","old_narrow","old_penalised")
MODELS=OLD+FITTED
EPOCHS=8


def clinical(*args,**kwargs):
    return dict(action="abstain",depth=None,awareness=None,confidence=None,
                reason="Sleep stage research only. No validated clinical input or output.")


def quartiles(x):
    x=np.asarray(x)
    require(np.isfinite(x).all(),"nonfinite muscle score")
    if len(x)<20:
        return None
    a,b=np.quantile(x,[.25,.75])
    if a>=b:
        return None
    return x<=a,x>=b


def low_wake(r):
    idx=np.flatnonzero((r["y"]==0)&r["ok"]&np.isfinite(r["chin"]))
    p=quartiles(r["chin"][idx])
    low=np.zeros(len(r["y"]),bool)
    if p is not None:
        low[idx[p[0]]]=True
    return low


def weights(y,g,low):
    require(np.all(y[low]==1),"unexpected low flag")
    w=balanced(y,g)
    for k in np.unique(g):
        idx=(g==k)&(y==1)
        if idx.any():
            total=w[idx].sum()
            w[idx&low]*=3
            w[idx]*=total/w[idx].sum()
    return w


def history(x,ok,s):
    """No labels or chin measurements enter the network. Never look into the future."""
    require(x.shape==(len(ok),24) and np.issubdtype(ok.dtype,np.bool_) and np.isfinite(x[ok]).all(),"EEG features")
    z=np.zeros_like(x,dtype="float64")
    z[ok]=scaled(x[ok],s)[0]
    h=np.zeros((len(x),5,25),dtype=np.float32)
    active=ok.copy()
    for lag in range(5):
        take=np.arange(len(ok))-lag
        active&=(take>=0)&ok[np.maximum(take,0)]
        h[active,4-lag,:24]=z[take[active]]
        h[active,4-lag,24]=1
    return h


def design(rows,s=None):
    batches=[]
    for j,r in enumerate(rows):
        ok=r["ok"]&(r["y"]>=0)
        x=r["wide"] if s is None else history(r["wide"],r["ok"],s)
        batches.append((x[ok],(r["y"][ok]==0).astype(int),np.repeat(j,int(ok.sum())),low_wake(r)[ok]))
    return tuple(np.concatenate(c) for c in zip(*batches))


class Causal(nn.Module):
    def __init__(self):
        super().__init__()
        self.input=nn.Linear(25,24)
        self.local=nn.Sequential(nn.Conv1d(24,16,3),nn.GELU(),nn.Dropout(.15),nn.Conv1d(16,12,3),nn.GELU())
        self.output=nn.Sequential(nn.Dropout(.15),nn.Linear(36,1))

    def forward(self,x):
        h=F.gelu(self.input(x))*x[:,:,24:]
        return self.output(torch.cat([h[:,-1,:],self.local(h.transpose(1,2)).squeeze(2)],1))[:,0]


def logits(net,x):
    net.eval()
    with torch.inference_mode():
        return np.concatenate([net(torch.from_numpy(x[i:i+512])).numpy() for i in range(0,len(x),512)]).astype(float)


def temporal(f,v,s):
    x,y,g,lo=design(f,s)
    a,b,j,_=design(v,s)
    w=torch.from_numpy(weights(y,g,lo).astype("float32"))
    X=torch.from_numpy(x)
    Y=torch.from_numpy(y.astype("float32"))
    net=Causal()
    opt=torch.optim.AdamW(net.parameters(),lr=.002,weight_decay=.01)
    best=-1.
    curve=[]
    for epoch in range(EPOCHS):
        net.train()
        total=0.
        for idx in torch.randperm(len(y)).split(384):
            z=net(X[idx])
            loss=(F.binary_cross_entropy_with_logits(z,Y[idx],reduction="none")*w[idx]).mean()
            opt.zero_grad()
            loss.backward()
            nn.utils.clip_grad_norm_(net.parameters(),1.)
            opt.step()
            total+=float(loss.detach())*len(idx)
        ap=float(macro_ap(b,logits(net,a),j))
        curve.append(dict(epoch=epoch+1,loss=total/len(y),ap=ap))
        print(curve[-1],flush=True)
        if ap>best:
            state={k:t.detach().clone() for k,t in net.state_dict().items()}
            best=ap
            chosen=epoch+1
    net.load_state_dict(state)
    return net,dict(scale=s,epoch=chosen,curve=curve,parameters=sum(v.numel() for v in net.parameters()))


def project(name,m,net,r):
    """Input route for all QC-passing epochs including epochs without a reference."""
    ok=r["ok"]
    features=r["narrow" if name=="old_narrow" else "wide"]
    if name=="causal":
        x=history(features,ok,m["scale"])[ok]
        z=logits(net,x)
    else:
        x=features[ok].astype(np.float64)
        z=raw(m,x)
    return x,z


def raw_design(name,m,net,rows):
    scores=[]
    for r in rows:
        _,z=project(name,m,net,r)
        scores.append(z[r["y"][r["ok"]]>=0])
    return np.concatenate(scores)


def sleep_cut(p,y):
    require(len(p)==len(y) and np.isfinite(p).all() and (y==0).any(),"no sleep reference")
    return float(np.quantile(p[y==0],.95,method="higher"))


def low_metric(z,y,g,lo):
    cut=sleep_cut(z,y)
    sample=[float(np.mean(z[(g==k)&lo]>cut)) for k in np.unique(g[lo])]
    require(len(sample)>=5,"too few selection recordings")
    return dict(n=len(sample),low_recall=float(np.mean(sample)),ap=float(macro_ap(y,z,g)))


def choose(selection):
    return "weighted" if selection["weighted"]["low_recall"]>=selection["causal"]["low_recall"]-.01 else "causal"


def identity(root):
    import fit05,history_model,sequence04,nmt04
    return dict(acquisition=source(root),development=hashed(root/"development.json"),fit=hashed(Path(__file__)),
             shared={Path(m.__file__).name:hashed(Path(m.__file__)) for m in (fit05,history_model,sequence04,nmt04)})


def freeze(root):
    require(not any((root/(k+".json")).exists() for k in ["internal","external"]),"assessment already collected")
    d=private(root/"models")
    require(not (d/"lock.sha256").exists(),"already frozen")
    old=predecessor(root)
    rows=load(root,"development")
    f,v,c=[[r for r in rows if r["split"]==s] for s in ("fit","selection","calibration")]
    require(len(f)>=50 and len(v)>=12 and len(c)>=12,"support")
    x,y,g,lo=design(f)
    _,b,j,low=design(v)
    _,t,_,_=design(c)
    require(all(np.unique(a).size==2 for a in (y,b,t)),"both labels required")
    torch.set_num_threads(2)
    torch.manual_seed(2707)
    torch.use_deterministic_algorithms(True)
    candidates={"reference":train(x,y,balanced(y,g),"logistic"),
                "weighted":train(x,y,weights(y,g,lo),"logistic")}
    net,candidates["causal"]=temporal(f,v,candidates["reference"]["scale"])
    selection={k:low_metric(raw_design(k,m,net,v),b,j,low) for k,m in candidates.items()}
    best=choose(selection)
    print("Selection",selection,best,flush=True)
    for k,m in candidates.items():
        z=raw_design(k,m,net,c)
        m["calibration"]=calibrate(binary(z),t)
        require(m["calibration"][0]>0,"invalid calibration")
    models=old|candidates
    cuts={k:sleep_cut(prob(binary(raw_design(k,m,net,c)),m["calibration"])[:,1],t) for k,m in models.items()}
    torch.save(net.state_dict(),d/"causal.pt")
    data=dict(version="07",clinical_output="abstain",clinical_use=False,identity=identity(root),
        support=dict(fit=len(f),selection=len(v),calibration=len(c),fit_epochs=len(y),fit_low=int(lo.sum()),
                     selection_epochs=len(b),calibration_epochs=len(t)),features=NAMES,chosen=best,
        state=hashed(d/"causal.pt"),selection=selection,cuts=cuts,models={})
    for k,m in models.items():
        write(d/(k+".json"),m)
        data["models"][k]=hashed(d/(k+".json"))
    write(d/"lock.json",data)
    (d/"lock.sha256").write_text(hashed(d/"lock.json")+"\n")
    print("Frozen",data["support"],cuts,flush=True)


def frozen(root):
    d=root/"models"
    require(hashed(d/"lock.json")== (d/"lock.sha256").read_text().strip(),"lock digest")
    doc=json.loads((d/"lock.json").read_text())
    require(doc["identity"]==identity(root) and doc["clinical_output"]=="abstain" and not doc["clinical_use"]
            and doc["chosen"]==choose(doc["selection"]) and set(doc["models"])==set(doc["cuts"])==set(MODELS)
            and doc["state"]==hashed(d/"causal.pt"),"wrong lock")
    net=Causal()
    net.load_state_dict(torch.load(d/"causal.pt",weights_only=True,map_location="cpu"))
    net.eval()
    models={}
    for k,h in doc["models"].items():
        p=d/(k+".json")
        require(hashed(p)==h,"model digest")
        models[k]=json.loads(p.read_text())
    for k,m in predecessor(root).items():
        require(models[k]==m,"inherited calibration changed")
    return doc,models,net


if __name__=="__main__":
    os.umask(0o077)
    freeze(private(sys.argv[1]))
