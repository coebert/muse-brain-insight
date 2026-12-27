"""EEG-only candidate competition. Positive label is a documented hit."""
import os,sys,json
from pathlib import Path
from collections import Counter
import numpy as np
import torch
from torch import nn
from sklearn.linear_model import LogisticRegression
from scipy.special import expit
from scipy.stats import rankdata
from read09 import HERE,require,load,write,hashed,private,provenance,LEADS
from fit07 import calibrate,binary
from scoring import metrics

ORDER=("spectral","time","wave","tiles")
SEED=291209


def clinical(*args,**kwargs):
    return dict(action="abstain",reason="No clinical or blockade validation",score=None,
                responsiveness=None,depth=None,awareness=None,confidence=None)


def combine(rows,mode,paired=False):
    require(mode in ("pre","early"),"timing")
    data=[]
    for j,r in enumerate(rows):
        ok=r[mode+"_ok"].copy()
        if paired:
            ok&=r["early_ok"]&r["pre_ok"]
        n=int(ok.sum())
        if not n:
            continue
        data.append(dict(x=r[mode][ok],y=r["y"][ok],hf=r[mode+"_proxy"][ok],rt=r["rt"][ok],
          person=np.repeat(r["id"],n),task=np.repeat(r["task"],n),visit=np.repeat(r["visit"],n),
          file=np.repeat(j,n),order=r["order"][ok],cue=r["cue"][ok]))
    require(data,"no measurements")
    out={k:np.concatenate([d[k] for d in data]) for k in data[0]}
    require(np.isfinite(out["x"]).all() and out["x"].shape==(len(out["y"]),8,128),"invalid EEG")
    return out


def subset(d,ix):
    return {k:v[ix] for k,v in d.items()}


def auc(y,z):
    n=int(y.sum())
    return float((rankdata(z)[y==1].sum()-n*(n+1)/2)/(n*(len(y)-n))) if 0<n<len(y) else None


def within(d,z):
    """Averaging within recordings then equally across people prevents easy task/site shortcuts."""
    scores={}
    for j in np.unique(d["file"]):
        a=d["file"]==j
        v=auc(d["y"][a],z[a])
        if v is not None:
            k=d["person"][a][0]
            scores.setdefault(k,[]).append(v)
    return {k:float(np.mean(a)) for k,a in scores.items()}


def bands(x):
    a=abs(np.fft.rfft(x,axis=-1))**2
    a/=np.maximum(a[:,:,4:30].sum(-1,keepdims=True),1e-9)
    p=np.stack([a[:,:,l:h].sum(-1) for l,h in [(4,8),(8,13),(13,20),(20,30)]],2)
    return np.log(p.clip(1e-7)).reshape(len(x),32)


def design(x,kind):
    if kind=="wave":
        return x
    if kind=="spectral":
        return bands(x)
    if kind=="time":
        return x.reshape(len(x),8,32,4).mean(-1).reshape(len(x),-1)
    require(kind=="tiles","unknown architecture")
    spans=np.lib.stride_tricks.sliding_window_view(x,32,axis=-1)[:,:,::16]
    a=abs(np.fft.rfft(spans*np.hanning(32),n=64,axis=-1)[:,:,:,2:15])**2
    return np.log(a.transpose(0,1,3,2)+1e-4)


def architecture(k):
    if k=="wave":
        return nn.Sequential(nn.Conv1d(8,12,9,padding=4),nn.GELU(),nn.AvgPool1d(4),
          nn.Conv1d(12,12,5,padding=2),nn.GELU(),nn.AvgPool1d(4),nn.Flatten(),nn.Dropout(.25),nn.Linear(96,1))
    if k=="tiles":
        return nn.Sequential(nn.Conv2d(8,10,(3,3),padding=1),nn.GELU(),nn.AvgPool2d((2,1)),
          nn.Conv2d(10,8,(3,3),padding=1),nn.GELU(),nn.AvgPool2d((2,1)),nn.Flatten(),nn.Dropout(.25),nn.Linear(168,1))
    require(k in ("time","spectral"),"model")
    return nn.Linear(256 if k=="time" else 32,1)


class Head(nn.Module):
    def __init__(self,k):
        super().__init__()
        self.net=architecture(k)
        shape={"spectral":(32,),"time":(256,),"wave":(8,1),"tiles":(8,13,1)}[k]
        self.register_buffer("centre",torch.zeros(shape))
        self.register_buffer("scale",torch.ones(shape))
        self.register_buffer("mapping",torch.tensor([1.,0.],dtype=torch.float64))

    def raw(self,x):
        return self.net(torch.clamp((x-self.centre)/self.scale,-7.,7.)).flatten()

    def forward(self,x):
        v=self.raw(x).to(torch.float64)
        p=torch.sigmoid(v*self.mapping[0]+self.mapping[1])
        return torch.stack((1-p,p),dim=1)


def tensor(x):
    return torch.as_tensor(np.ascontiguousarray(x),dtype=torch.float32)


@torch.no_grad()
def project(net,x,k,raw=False):
    a=tensor(design(x,k))
    net.eval()
    return torch.cat([(net.raw(z) if raw else net(z)[:,1]) for z in a.split(256)]).numpy().astype(float)


def develop(k,d):
    torch.manual_seed(SEED)
    net=Head(k)
    x=design(d["x"],k).astype("float32")
    y=d["y"]
    require(set(y)=={0,1},"single class")
    g,count=np.unique(d["person"],return_counts=True)
    w=(len(y)/len(g))/count[np.searchsorted(g,d["person"])]
    axes=(0,-1) if k in ("wave","tiles") else (0,)
    net.centre.copy_(tensor(x.mean(axes,keepdims=True)[0]))
    net.scale.copy_(tensor(np.maximum(x.std(axes,keepdims=True)[0],1e-5)))
    loss=[]
    if k in ("spectral","time"):
        a=np.clip((x-net.centre.numpy())/net.scale.numpy(),-7,7)
        lr=LogisticRegression(C=.02 if k=="spectral" else .001,max_iter=800,tol=1e-7).fit(a,y,sample_weight=w)
        require(lr.n_iter_[0]<800,"logistic convergence")
        with torch.no_grad():
            net.net.weight.copy_(tensor(lr.coef_))
            net.net.bias.copy_(tensor(lr.intercept_))
    else:
        opt=torch.optim.AdamW(net.parameters(),lr=.002,weight_decay=.03)
        xx,yy,ww=tensor(x),tensor(y),tensor(w)
        for epoch in range(16):
            net.train()
            total=0.
            for ix in torch.randperm(len(x)).split(96):
                opt.zero_grad()
                value=nn.functional.binary_cross_entropy_with_logits(net.raw(xx[ix]),yy[ix],weight=ww[ix])
                value.backward()
                torch.nn.utils.clip_grad_norm_(net.parameters(),2)
                opt.step()
                total+=float(value.detach())*len(ix)
            loss.append(total/len(x))
    return net.eval(),loss


def stats(d,p):
    v=metrics(d["y"],np.c_[1-p,p])
    w=within(d,p)
    v.update(people=len(set(d["person"])),within=float(np.mean(list(w.values()))) if w else None,contributing=len(w))
    return v


def choose(q):
    require(set(q)==set(ORDER) and all(np.isfinite(v) for v in q.values()),"selection")
    return next(k for k in ORDER if q[k]>=max(q.values())-.01)


def fit_one(root,mode,rows):
    dev,choice,cal=[combine([r for r in rows if r["split"]==s],mode) for s in ("train","choice","cal")]
    groups=[set(d["person"]) for d in (dev,choice,cal)]
    require([len(g) for g in groups]==[11,2,2] and len(set.union(*groups))==15,"participant overlap")
    p=private(root/"model")
    specs={}
    models={}
    for k in ORDER:
        model,loss=develop(k,dev)
        z=project(model,choice["x"],k,True)
        scores=within(choice,z)
        require(len(scores)==2,"missing selection contrasts")
        specs[k]=dict(training_loss=loss,selection=float(np.mean(list(scores.values()))),
             parameters=sum(v.numel() for v in model.parameters()))
        models[k]=model
    chosen=choose({k:v["selection"] for k,v in specs.items()})
    for k,net in models.items():
        z=project(net,cal["x"],k,True)
        a,b=calibrate(binary(z),cal["y"])
        require(np.isfinite([a,b]).all() and a>=0,"invalid map")
        net.mapping.copy_(torch.tensor([a,b],dtype=torch.float64))
        prob=project(net,cal["x"],k)
        cut=float(np.quantile(prob[cal["y"]==1],.05,method="lower"))
        path=p/(mode+"_"+k+".pt")
        torch.save(net.state_dict(),path)
        specs[k].update(mapping=[a,b],cut=cut,state=hashed(path),flat=bool(a<1e-7),
             calibration=stats(cal,prob))
    print(mode,chosen,{k:[round(x["selection"],4),round(x["cut"],4),x["flat"]] for k,x in specs.items()},flush=True)
    return dict(chosen=chosen,specs=specs,prevalence=float(dev["y"].mean()),
        by_task={str(j):float(dev["y"][dev["task"]==j].mean()) for j in (2,3)},
        support=[dict(n=len(d["y"]),hits=int(d["y"].sum()),people=len(set(d["person"]))) for d in (dev,choice,cal)])


def identity(root):
    return dict(reader=provenance(root),fit=hashed(Path(__file__)),manifest=hashed(root/"dev.json"))


def freeze(root):
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    require(not (root/"model/lock.sha256").exists() and not (root/"test.json").exists(),"already frozen")
    rows=load(root,"dev")
    d={k:fit_one(root,k,rows) for k in ("pre","early")}
    doc=dict(version="09",seed=SEED,leads=LEADS,clinical_output="abstain",clinical_use=False,
        target="Documented target keypress versus marked omission",origin=identity(root),modes=d)
    j=root/"model/lock.json"
    write(j,doc)
    j.with_suffix(".sha256").write_text(hashed(j)+"\n")


def frozen(root):
    p=root/"model/lock.json"
    require(hashed(p)==p.with_suffix(".sha256").read_text().strip(),"lock mismatch")
    lock=json.loads(p.read_text())
    require(lock["clinical_output"]=="abstain" and not lock["clinical_use"] and lock["origin"]==identity(root),"stale model")
    for mode,d in lock["modes"].items():
        for k,v in d["specs"].items():
            require(hashed(p.parent/(mode+"_"+k+".pt"))==v["state"],"changed state")
    return lock


def restore(root,mode,k,lock):
    p=root/"model"/(mode+"_"+k+".pt")
    require(hashed(p)==lock["modes"][mode]["specs"][k]["state"],"state mismatch")
    net=Head(k)
    net.load_state_dict(torch.load(p,map_location="cpu",weights_only=True))
    return net.eval()


if __name__=="__main__":
    os.umask(0o077)
    freeze(private(sys.argv[1]))
