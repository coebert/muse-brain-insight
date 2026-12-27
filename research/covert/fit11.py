"""Development only. Forearm indices stay outside EEG projections."""
from read11 import (HERE,FS,LEADS,ROLES,stamp,partition,distinct,paths,compat,hashed,sha,
                    write,load,merge,private,require)
import os,sys,json
from pathlib import Path
import numpy as np
import torch
from torch import nn
from sklearn.linear_model import LogisticRegression
from fit09 import subset,within,tensor,binary,calibrate
from evaluate07 import estimate

SEED=271211
ORDER=("ratio","spatial","cnn")
ALL=ORDER+("prior","muscle")
TASKS=("overt","imagery")
C=len(LEADS)
DIM=dict(ratio=4,spatial=C*(C+1),prior=C*(C+1),muscle=4)

def clinical(*args,**kwargs):
    return dict(action="abstain",score=None,responsiveness=None,awareness=None,depth=None,confidence=None,
        reason="Experimental task-side discrimination only. Clinical and blockade validation absent.")

def group(d,task,cut=1.25,ignore_flags=False):
    require(task in ("overt","imagery","all","opposite","all_overt"),"target")
    eligible=d["task"]&d["base"]&d["emg"]
    if task in ("overt","opposite","all_overt"):
        active=eligible&(d["mode"]==0)
        if task=="all_overt":
            return active
        return active&(d["arm"]==(d["y"] if task=="overt" else 1-d["y"]))
    eligible&=d["mode"]==1
    if not ignore_flags:
        eligible&=~d["flag"]
    return eligible if task=="all" else eligible&(d["ratio"].max(1)<=cut)

def split(root,role):
    require(role in ROLES,"role")
    ds=[load(root,k) for k,v in partition().items() if v==role]
    return merge(ds)

def audit(d):
    out=dict(people=int(len(np.unique(d["person"]))))
    for i,t in enumerate(TASKS):
        f=d["mode"]==i
        q=f&d["task"]&d["base"]
        e=q&d["emg"]
        u=group(d,t)
        out[t]=dict(total=int(f.sum()),eeg_pass=int(q.sum()),emg_pass=int(e.sum()),
            published_flags=int((e&d["flag"]).sum()),included=int(u.sum()),
            people=int(len(np.unique(d["person"][u]))),right=int((d["y"]*u).sum()),
            concordant=int((e&(d["arm"]==d["y"])).sum()),opposite=int((e&(d["arm"]==1-d["y"])).sum()),
            ambiguous=int((e&(d["arm"]<0)).sum()))
    return out

def matrix_features(x,basic=False):
    """Relative descriptors only. C3/C4 and surrounding small Laplacians or upper triangles."""
    a=x.astype(float)
    if basic:
        local=a[:,:2]-(a[:,2:4]+a[:,4:6]+a[:,6:8]+a[:,12:14])/4
        a=np.concatenate((a[:,:2],local),1)
    spec=np.fft.rfft(a*np.hanning(256),axis=-1)
    out=[]
    for low,high in ((8,13),(13,29)):
        w=spec[:,:,2*low:2*high]
        cov=(w@w.conj().transpose(0,2,1)).real
        total=cov.trace(axis1=1,axis2=2)
        require(np.min(total)>0 and np.isfinite(total).all(),"uninformative crop")
        cov=cov/total[:,None,None]
        if basic:
            p=np.log(np.maximum(np.diagonal(cov,axis1=1,axis2=2),1e-10))
            out.append(p[:,::2]-p[:,1::2])
        else:
            i,j=np.triu_indices(C)
            out.append(cov[:,i,j])
    return np.concatenate(out,axis=1).astype("<f4")

def design(d,k):
    require(k in ALL,"design")
    if k=="muscle":
        require("ratio" in d and d["emg"].all(),"missing muscle control")
        return np.log(d["ratio"]).astype("<f4")
    name="pre" if k=="prior" else "x"
    require(name in d and d[name].shape[1:]==(C,256) and np.isfinite(d[name]).all() and
            d["base"].all() and d["task"].all(),"measured, eligible EEG required")
    x=d[name]
    if k=="cnn":
        return np.ascontiguousarray(x,np.float32)
    return np.concatenate([matrix_features(x[i:i+256],k=="ratio") for i in range(0,len(x),256)])

class Classifier(nn.Module):
    def __init__(self,k):
        super().__init__()
        self.cnn=k=="cnn"
        shape=(C,1) if self.cnn else (DIM[k],)
        self.register_buffer("centre",torch.zeros(shape))
        self.register_buffer("scale",torch.ones(shape))
        self.register_buffer("mapping",torch.tensor([1.,0.],dtype=torch.float64))
        if self.cnn:
            self.temporal=nn.Conv2d(1,6,(1,33),bias=False)
            self.spatial=nn.Conv2d(6,18,(C,1),groups=6,bias=False)
            self.net=nn.Sequential(nn.Dropout(.20),nn.Linear(18,1))
        else:
            self.net=nn.Linear(DIM[k],1)

    def raw(self,x):
        h=torch.clamp((x-self.centre)/self.scale,-6.,6.)
        if self.cnn:
            filtered=self.spatial(self.temporal(h.unsqueeze(1)))
            h=torch.log(1e-5+filtered.square().mean((2,3)))
        return self.net(h).flatten()

    def forward(self,x):
        p=torch.sigmoid(self.raw(x).to(torch.float64)*self.mapping[0]+self.mapping[1])
        return torch.stack((1-p,p),1)

@torch.no_grad()
def project(model,x,raw=False):
    require(len(x)>0 and np.isfinite(x).all(),"no valid trials")
    model.eval()
    return torch.cat([model.raw(v) if raw else model(v)[:,1] for v in tensor(x).split(96)]).numpy().astype(float)

def develop(k,d):
    torch.manual_seed(SEED)
    model=Classifier(k)
    x,y=design(d,k),d["y"]
    people,rev,counts=np.unique(d["person"],return_inverse=True,return_counts=True)
    weights=len(y)/(len(people)*counts[rev])
    axis=(0,2) if x.ndim==3 else (0,)
    model.centre.copy_(tensor(x.mean(axis,keepdims=True)[0]))
    model.scale.copy_(tensor(np.maximum(x.std(axis,keepdims=True)[0],1e-6)))
    loss=[]
    if not model.cnn:
        v=np.clip((x-model.centre.numpy())/model.scale.numpy(),-6,6)
        lin=LogisticRegression(C=.1 if k in ("ratio","muscle") else .002,tol=1e-7,max_iter=600)
        lin.fit(v,y,sample_weight=weights)
        require(lin.n_iter_[0]<600,"linear convergence")
        with torch.no_grad():
            model.net.weight.copy_(tensor(lin.coef_))
            model.net.bias.copy_(tensor(lin.intercept_))
    else:
        opt=torch.optim.AdamW(model.parameters(),lr=.004,weight_decay=.02)
        xx,yy,ww=map(tensor,(x,y,weights))
        for _ in range(12):
            total=0.
            model.train()
            for ix in torch.randperm(len(y)).split(64):
                opt.zero_grad()
                cost=nn.functional.binary_cross_entropy_with_logits(model.raw(xx[ix]),yy[ix],weight=ww[ix])
                cost.backward()
                nn.utils.clip_grad_norm_(model.parameters(),2.)
                opt.step()
                total+=float(cost.detach())*len(ix)
            loss.append(total/len(y))
    return model.eval(),loss

def choose(scores):
    v=[scores[k] for k in ORDER]
    require(np.isfinite(v).all(),"missing choice scores")
    return next(k for k in ORDER if scores[k]>=max(v)-.01)

def fit(root,groups,task):
    train,choice,cal=[subset(d,group(d,task)) for d in groups]
    if task=="overt":
        d=groups[0]
        for side in range(2):
            ix=(d["mode"]==0)&(d["y"]==side)&d["emg"]&d["base"]&d["task"]
            require((d["arm"][ix]==side).sum()>2*(d["arm"][ix]==1-side).sum(),"EMG pair order unresolved")
    folder=private(root/"model")
    specs={}
    nets={}
    for k in ALL:
        net,loss=develop(k,train)
        z=project(net,design(choice,k),True)
        perf=estimate(list(within(choice,z).values()))
        specs[k]=dict(parameters=sum(p.numel() for p in net.parameters()),training_loss=loss,
            selection=perf["mean"],contributors=perf["n"])
        nets[k]=net
    chosen=choose({k:v["selection"] for k,v in specs.items()})
    for k,net in nets.items():
        z=project(net,design(cal,k),True)
        a,b=calibrate(binary(z),cal["y"])
        require(a>=0 and np.isfinite([a,b]).all(),"calibration failed")
        net.mapping.copy_(torch.tensor([a,b],dtype=torch.float64))
        p=folder/(task+"_"+k+".pt")
        torch.save(net.state_dict(),p)
        specs[k].update(mapping=[a,b],flat=bool(a<1e-7),state=hashed(p))
    print(task,chosen,{k:round(v["selection"],4) for k,v in specs.items()},flush=True)
    return dict(specs=specs,chosen=chosen)

def digest(root,assess=False):
    return sha("".join(hashed(paths(root,k)[1]) for k,role in partition().items()
                       if (role=="test")==assess).encode())

def provenance(root):
    app=Path(os.environ.get("MG_APP_ROOT",HERE.parents[1]))
    return dict(reader=hashed(HERE/"read11.py"),fit=hashed(HERE/"fit11.py"),protocol=hashed(HERE/"PLAN.md"),
           rules=hashed(HERE/"RULES.md"),software=hashed(app/"src/lib/eeg/harmonization.ts"),development=digest(root))

def freeze(root):
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    p=root/"model/lock.json"
    require(not p.exists() and not any(paths(root,k)[0].exists() for k,v in partition().items() if v=="test"),"already assessed")
    source=compat()
    distinct(root,False)
    groups=[split(root,k) for k in ROLES[:3]]
    audits={v:audit(d) for v,d in zip(ROLES,groups)}
    require([len(np.unique(d["person"])) for d in groups]==[26,6,6],"role mismatch")
    tasks={t:fit(root,groups,t) for t in TASKS}
    write(p,dict(version="11",clinical_output="abstain",clinical_use=False,origin=provenance(root),seed=SEED,
           leads=LEADS,support=audits,tasks=tasks,gate=sha(json.dumps(source,sort_keys=True).encode())))
    p.with_suffix(".sha256").write_text(hashed(p)+"\n")

def locked(root):
    p=root/"model/lock.json"
    require(hashed(p)==p.with_suffix(".sha256").read_text().strip(),"model lock")
    doc=json.loads(p.read_text())
    require(doc["origin"]==provenance(root) and not doc["clinical_use"] and doc["clinical_output"]=="abstain"
            and doc["leads"]==list(LEADS) and set(doc["tasks"])==set(TASKS),"stale model")
    for t,s in doc["tasks"].items():
        require(set(s["specs"])==set(ALL) and s["chosen"]==choose({k:v["selection"] for k,v in s["specs"].items()}),"selection")
        for k,a in s["specs"].items():
            require(hashed(root/f"model/{t}_{k}.pt")==a["state"],"model digest")
    return doc

def restore(root,t,k,lock):
    file=root/f"model/{t}_{k}.pt"
    require(hashed(file)==lock["tasks"][t]["specs"][k]["state"],"untrusted state")
    net=Classifier(k)
    net.load_state_dict(torch.load(file,map_location="cpu",weights_only=True))
    return net.eval()

if __name__=="__main__":
    freeze(private(sys.argv[1]))
