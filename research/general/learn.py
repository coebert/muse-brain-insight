"""Multitask fit on source-verified raw-EEG descriptors. No patient-facing inference."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import sys
import numpy as np
import torch
from torch import nn
from scipy.special import softmax, logsumexp
from scipy.optimize import minimize
from sklearn.linear_model import LogisticRegression
import sklearn
import scipy
from cohorts import SEED, LEADS, CLASSES, RATE, SECONDS, ORDER, private, plans, indexes, sha
from extract import HERE, VERSION, FEATURES, write, pin, ledgers
from scoring import metrics, threshold

TASKS=tuple(LEADS)
K={t:len(CLASSES[t]) for t in TASKS}
OBJECTIVE={"sleep":"macro_f1","eyes":"auroc","ictal":"ap"}


def hashed(p):
    return sha(p.read_bytes())


def sources():
    return {**pin(),**{name:hashed(HERE/name) for name in
                      ("learn.py","scoring.py","report.py","PROTOCOL.md")}}


def verify_manifest(root, name):
    data=json.loads((root/(name+".json")).read_text())
    plan=json.loads((root/"plan.json").read_text())
    if json.loads(json.dumps(plans(root,indexes(root))))!=plan:
        raise ValueError("unrecognised assignment")
    parts=ORDER[:3] if name=="develop" else ("test","transfer")
    rows=sorted([r for r in plan if r["split"] in parts],key=lambda r:r["path"])
    if [r["row"] for r in data["records"]]!=rows or pin()!=data["source"]:
        raise ValueError("changed cohort or reader")
    valid=[r for r in data["records"] if "rejected" not in r]
    if not valid or ledgers(valid)!=data["harmonization"]:
        raise ValueError("compatibility or provenance changed")
    for r in data["records"]:
        if r["input"]!=sha(json.dumps([r["row"],pin()],sort_keys=True).encode()):
            raise ValueError("metadata mismatch")
    return data["records"]


def disjoint(records):
    seen=set()
    assignments={}
    for r in records:
        v=r["row"]
        if assignments.setdefault(v["person"],v["split"])!=v["split"]:
            raise ValueError("participant overlap")
        for name in (v["digest"],r.get("signal")):
            if name is None:
                continue
            if name in seen:
                raise ValueError("repeated record or voltage digest")
            seen.add(name)


class Batch:
    def __init__(self,root,records,task,split):
        self.task=task
        selected=[r for r in records if r["row"]["task"]==task and r["row"]["split"]==split]
        files=[]
        for r in selected:
            if "rejected" in r:
                continue
            row=r["row"]
            path=root/"measurements"/(row["digest"]+".npz")
            if hashed(path)!=r["hash"]:
                raise ValueError("changed measurement cache")
            with np.load(path,allow_pickle=False) as z:
                f={name:z[name] for name in z.files}
            x=f["X"]
            if (x.shape!=(r["windows"],len(LEADS[task]),len(FEATURES)) or
                    not np.array_equal(np.isfinite(x).all((1,2)),f["clean"])):
                raise ValueError("missing or incompatible descriptor")
            f["selected"]=f["clean"] & (f["y"]>=0)
            if split=="fit":
                f["selected"] &= ~f["mixed"]
            files.append((row,f))
        if task=="eyes":
            complete=Counter(r["person"] for r,f in files if f["selected"].sum()>=3)
            files=[(r,f) for r,f in files if complete[r["person"]]==2]
        if not files:
            raise ValueError("empty split")
        self.files=files
        def cat(field):
            return np.concatenate([f[field][f["selected"]] for r,f in files])
        self.X,self.y,self.emg=cat("X"),cat("y"),cat("emg")
        self.file_index=np.concatenate([np.repeat(i,f["selected"].sum()) for i,(r,f) in enumerate(files)])
        self.people=np.array([r["person"] for r,f in files])
        self.ids=self.people[self.file_index]
        self.ages=np.array([np.nan if r["age"] is None else r["age"] for r,f in files])[self.file_index]
        self.protocol=np.array([r.get("protocol","") for r,f in files])[self.file_index]
        self.info=dict(planned_files=len(selected),planned_people=len(set(r["row"]["person"] for r in selected)),
            files=len(files),people=len(set(self.ids)),windows=sum(len(f["t"]) for r,f in files),
            rejected_files=dict(Counter(r["rejected"] for r in selected if "rejected" in r)),
            excluded_pair_files=len([r for r in selected if "rejected" not in r])-len(files),
            unlabelled=sum(int((f["y"]<0).sum()) for r,f in files),
            poor_labelled=sum(int(((f["y"]>=0)&~f["clean"]).sum()) for r,f in files),
            eligible=len(self.y),classes=np.bincount(self.y,minlength=K[task]).tolist())

    def units(self,z):
        if self.task!="eyes":
            return self.y,z,self.ids
        return (np.array([r["target"] for r,f in self.files]),
                np.stack([z[self.file_index==i].mean(0) for i in range(len(self.files))]),self.people)

    def tracks(self,p):
        if self.task!="ictal" or len(p)!=len(self.y):
            raise ValueError("wrong timeline")
        out=[]
        for i,(r,f) in enumerate(self.files):
            v=np.full(len(f["t"]),np.nan)
            v[f["selected"]]=p[self.file_index==i]
            out.append((f["t"],v,r["events"]))
        return out


class Network(nn.Module):
    """One shared channel encoder, separate ordered montage heads."""
    def __init__(self):
        super().__init__()
        self.shared=nn.Sequential(nn.Linear(len(FEATURES),24),nn.GELU(),nn.Linear(24,10),nn.GELU())
        self.heads=nn.ModuleDict({t:nn.Sequential(nn.Linear(len(LEADS[t])*10,28),nn.GELU(),
                                   nn.Dropout(.15),nn.Linear(28,K[t])) for t in TASKS})

    def forward(self,x,task):
        return self.heads[task](self.shared(x).flatten(1))


class Predict(nn.Module):
    """Frozen single-task projection. Inputs are verified descriptors, never raw app spectra."""
    def __init__(self,task,mean,scale,network=None):
        super().__init__()
        self.register_buffer("centre",torch.tensor(mean,dtype=torch.float32))
        self.register_buffer("scale",torch.tensor(scale,dtype=torch.float32))
        self.register_buffer("slope",torch.tensor(1.0))
        self.register_buffer("offset",torch.zeros(K[task]))
        self.kind="joint" if network is not None else "linear"
        self.encoder=network.shared if network is not None else nn.Identity()
        self.head=network.heads[task] if network is not None else nn.Linear(len(FEATURES)*len(LEADS[task]),K[task])

    def scores(self,x):
        z=((x-self.centre)/self.scale).clamp(-8,8)
        return self.head(self.encoder(z).flatten(1))

    def forward(self,x):
        return torch.softmax(self.scores(x)*self.slope+self.offset,1)


def linear(task,b,centre,scale):
    x=standardize(b.X,centre,scale).reshape(len(b.y),-1)
    lr=LogisticRegression(C=.1,max_iter=1000,class_weight="balanced",random_state=SEED).fit(x,b.y)
    if lr.n_iter_.max()>=1000:
        raise ValueError("logistic failed to converge")
    model=Predict(task,centre,scale)
    coef,bias=lr.coef_,lr.intercept_
    if K[task]==2:
        coef=np.vstack([np.zeros_like(coef),coef])
        bias=np.r_[0,bias]
    with torch.no_grad():
        model.head.weight.copy_(torch.tensor(coef))
        model.head.bias.copy_(torch.tensor(bias))
    return model.eval()


def standardize(x,m,s):
    return np.clip((x-m)/s,-8,8).astype("f")


def train_joint(batches,scale,device):
    torch.manual_seed(SEED)
    rng=np.random.default_rng(SEED)
    net=Network().to(device)
    x={t:torch.from_numpy(standardize(b.X,*scale[t])).to(device) for t,b in batches.items()}
    y={t:torch.tensor(b.y,dtype=torch.int64,device=device) for t,b in batches.items()}
    byclass={t:[np.flatnonzero(b.y==i) for i in range(K[t])] for t,b in batches.items()}
    opt=torch.optim.AdamW(net.parameters(),lr=.003,weight_decay=.01)
    curves={t:[] for t in TASKS}
    for epoch in range(14):
        total=Counter()
        for _ in range(65):
            opt.zero_grad()
            losses=[]
            for t in TASKS:
                nb={"eyes":12,"sleep":32,"ictal":48}[t]
                ix=torch.tensor(np.concatenate([rng.choice(a,size=nb) for a in byclass[t]]),device=device)
                value=nn.functional.cross_entropy(net(x[t][ix],t),y[t][ix])
                total[t]+=value.detach().item()
                losses.append(value)
            sum(losses).backward()
            opt.step()
        for t in TASKS:
            curves[t].append(total[t]/65)
    return net.cpu().eval(),curves


@torch.no_grad()
def logits(model,x):
    return np.concatenate([model.scores(torch.from_numpy(batch)).numpy().astype(float)
                           for batch in np.array_split(x,max(1,len(x)//8192))])


def probabilities(m,z):
    return softmax(z*m.slope.item()+m.offset.numpy(),axis=1)


def calibrate(model,y,z):
    k=z.shape[1]
    if len(set(y))!=k:
        raise ValueError("missing calibration class")
    z=z-z[:,0:1]
    def func(a):
        logit=a[0]*z+np.r_[0.,a[1:]]
        e=softmax(logit,1)
        e[np.arange(len(y)),y]-=1
        reg=a.copy()
        reg[0]-=1
        loss=(logsumexp(logit,axis=1)-logit[np.arange(len(y)),y]).sum()+.5*(reg@reg)
        return loss,np.r_[(z*e).sum(),e.sum(0)[1:]]+reg
    sol=minimize(func,np.r_[1.,np.zeros(k-1)],jac=True,bounds=[(0.,8.)]+[(-15.,15.)]*(k-1))
    if not sol.success:
        raise ValueError("failed calibration")
    model.slope.fill_(float(sol.x[0]))
    model.offset.copy_(torch.tensor(np.r_[0.,sol.x[1:]],dtype=torch.float32))


def load(out,t,kind,digest):
    path=out/(t+"-"+kind+".pt")
    if kind not in ("linear","joint") or hashed(path)!=digest:
        raise ValueError("invalid model")
    state=torch.load(path,map_location="cpu",weights_only=True)
    net=Network() if kind=="joint" else None
    model=Predict(t,state["centre"].numpy(),state["scale"].numpy(),net)
    model.load_state_dict(state)
    return model.eval()


def freeze(root,device):
    dev=verify_manifest(root,"develop")
    disjoint(dev)
    datasets={part:{t:Batch(root,dev,t,part) for t in TASKS} for part in ORDER[:3]}
    fit=datasets["fit"]
    out=root/"frozen"
    out.mkdir(mode=0o700,exist_ok=False)
    torch.use_deterministic_algorithms(True)
    torch.set_num_threads(2)
    scale={t:(b.X.mean(0,dtype=float).astype("f"),np.maximum(b.X.std(0,dtype=float),1e-5).astype("f")) for t,b in fit.items()}
    base={t:linear(t,b,*scale[t]) for t,b in fit.items()}
    joint,history=train_joint(fit,scale,device)
    lock=dict(version=VERSION,seed=SEED,device=device,code=sources(),
              libraries=[str(torch.__version__),np.__version__,scipy.__version__,sklearn.__version__],
              development=hashed(root/"develop.json"),partition=hashed(root/"plan.json"),
              features=FEATURES,firmware="offline projections only",tasks={},history=history)
    for t in TASKS:
        v,c=datasets["selection"][t],datasets["calibration"][t]
        info=dict(lead_order=LEADS[t],rate=RATE[t],seconds=SECONDS[t],labels=CLASSES[t],
                  splits={p:ds[t].info for p,ds in datasets.items()},models={})
        if t=="sleep":
            info["fit_emg_median"]=float(np.nanmedian(fit[t].emg))
        models={"linear":base[t],"joint":Predict(t,*scale[t],joint).eval()}
        for name,m in models.items():
            y,z,_=v.units(logits(m,v.X))
            info["models"][name]={"selection":metrics(y,softmax(z,axis=1))}
        rank={a:r["selection"][OBJECTIVE[t]] for a,r in info["models"].items()}
        info["selected"]="joint" if rank["joint"]>rank["linear"]+.01 else "linear"
        for name,m in models.items():
            y,z,_=c.units(logits(m,c.X))
            calibrate(m,y,z)
            p=probabilities(m,z)
            path=out/(t+"-"+name+".pt")
            torch.save(m.state_dict(),path)
            digest=hashed(path)
            restored=load(out,t,name,digest)
            if not np.array_equal(logits(m,v.X),logits(restored,v.X)):
                raise ValueError("failed reload")
            info["models"][name].update(sha256=digest,calibration=metrics(y,p))
            if t=="ictal":
                info["models"][name]["episode"]=threshold(c.tracks(p[:,1]))
        lock["tasks"][t]=info
        print(t,rank,info["selected"],flush=True)
    write(out/"lock.json",lock)
    digest=hashed(out/"lock.json")
    (out/"lock.sha256").write_text(digest+"\n")
    print("locked",digest)


if __name__=="__main__":
    os.umask(0o077)
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("directory")
    ap.add_argument("--device",choices=["cpu","mps"],default="cpu")
    args=ap.parse_args()
    freeze(private(args.directory),args.device)
