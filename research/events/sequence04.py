"""Causal descriptors and PyTorch sequence competitors. Internal development only."""
import json
import sys
from pathlib import Path
from zipfile import ZipFile
import numpy as np
import torch
from torch import nn
from records04 import HERE,check,private,sha,write,STAGES
from learn import Batch,disjoint,load,hashed,logits,probabilities
from history_model import calibrate,prob,raw,trees,features
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score
from scoring import metrics,events

SEED = 2704
PREVIOUS = "f344b225bca8b626a681cdfdac0773c576142d28cb96b7c0b159651488983845"
CANDIDATES = ("boost","temporal","pretrained","blend")
L = 5
D = 15*8+1
W = 48


def before_and_now(x,good):
    """Summaries invariant to left-right swaps. Baseline update uses only the past."""
    if x.shape!=(len(good),10,15) or not np.isfinite(x[good]).all():
        raise ValueError("invalid lead array")
    current = x[good]
    slow = np.zeros_like(current)
    short = np.zeros_like(current)
    ix = np.flatnonzero(good)
    for j,t in enumerate(ix):
        if not j or t!=ix[j-1]+1:
            slow[j]=short[j]=current[j]
        else:
            prev=current[j-1]
            slow[j]=slow[j-1]+np.clip(prev-slow[j-1],-2,2)/30
            short[j]=short[j-1]+(prev-short[j-1])/3
    delta = current-slow
    diff = short-slow
    side = abs(current[:,0::2]-current[:,1::2])
    groups = (current.mean(1),current.max(1),current.min(1),delta.mean(1),
              delta.max(1),delta.min(1),diff.mean(1),side.max(1))
    zp = np.zeros((len(x),D),np.float32)
    zp[good,:-1]=np.concatenate(groups,axis=1)
    zp[good,-1]=1
    # Row zero is padding. Index rows end at the current complete window.
    loc = np.arange(len(good))[:,None]-np.arange(L-1,-1,-1)
    ok = good[loc.clip(min=0)] & (loc>=0)
    chain = np.logical_and.accumulate(ok[:,::-1],axis=1)[:,::-1]
    return zp,np.where(chain,loc+1,0)


def design(b,mu,sd,ablate=None):
    store=[np.zeros((1,D),np.float32)]
    sequences=[]
    pretext=[]
    flags=[]
    size=0
    for _,f in b.files:
        v=(f["X"]-mu)/sd
        if ablate is not None:
            v=v.copy()
            v[:,:,ablate]=0
        flags.extend(np.any(abs(v[f["selected"]])>6,axis=(1,2)))
        agg,idx=before_and_now(np.clip(v,-8,8),f["clean"])
        store.append(agg)
        allrows=np.where(idx>0,idx+size,0)
        sequences.append(allrows[f["selected"]])
        pretext.append(allrows[f["clean"]])
        size+=len(agg)
    return np.concatenate(store),np.concatenate(sequences),np.array(flags),np.concatenate(pretext)


def boost_x(des):
    x,ii=des[:2]
    now=x[ii[:,-1],:-1]
    # Include trailing summaries and mask any pad. No scores cross a rejected interval.
    prev=(x[ii[:,-2],:-1]+x[ii[:,-3],:-1])/np.maximum(1,(ii[:,-3:-1]>0).sum(1))[:,None].astype("f")
    return np.column_stack([now,prev[:,:45],(now-prev)[:,:45],(ii>0).sum(1).astype("f")])


class Causal(nn.Module):
    """Five completed observations, oldest first. No future samples."""
    def __init__(self):
        super().__init__()
        self.encoder=nn.Sequential(nn.Linear(D,W),nn.LayerNorm(W),nn.GELU())
        self.time=nn.Sequential(nn.Conv1d(W,W,3),nn.GELU(),nn.Conv1d(W,W,3),nn.GELU())
        self.head=nn.Sequential(nn.Linear(2*W,32),nn.GELU(),nn.Dropout(.18),nn.Linear(32,1))
    def embed(self,x):
        h=self.encoder(x)*x[:,:,-1:]
        return torch.cat((h[:,-1],self.time(h.transpose(1,2)).squeeze(-1)),1)
    def forward(self,x):
        return self.head(self.embed(x)).squeeze(-1)


def train_net(d,y,pretrain):
    torch.manual_seed(SEED)
    model=Causal()
    matrix,idx=[torch.from_numpy(a) for a in d[:2]]
    curves={"pretraining":[],"classification":[]}
    if pretrain:
        # Enumerate all contiguous clean runs in the fitting design including mixed windows.
        # Use the gap-aware index table constructed from the complete clean inputs.
        pre=torch.from_numpy(d[3])
        prior=pre[pre[:,0]!=0]
        if not len(prior):
            raise ValueError("empty pretext set")
        decoder=nn.Linear(2*W,45)
        opt=torch.optim.AdamW([*model.parameters(),*decoder.parameters()],lr=.002)
        for _ in range(5):
            total=0.
            for _ in range(100):
                t=prior[torch.randint(len(prior),(256,))]
                history=torch.cat((torch.zeros_like(t[:,:1]),t[:,:-1]),1)
                pred=decoder(model.embed(matrix[history]))
                loss=nn.functional.smooth_l1_loss(pred,matrix[t[:,-1],:45])
                opt.zero_grad()
                loss.backward()
                opt.step()
                total+=float(loss.detach())
            curves["pretraining"].append(total/100)
    torch.manual_seed(SEED+1)
    rng=np.random.default_rng(SEED)
    yval=torch.tensor(y,dtype=torch.float32)
    neg,pos=[np.flatnonzero(y==k) for k in (0,1)]
    opt=torch.optim.AdamW(model.parameters(),lr=.0015,weight_decay=.01)
    for _ in range(13):
        total=0.
        for _ in range(85):
            selected=torch.from_numpy(np.r_[rng.choice(pos,32),rng.choice(neg,224)])
            scores=model(matrix[idx[selected]])
            loss=nn.functional.binary_cross_entropy_with_logits(scores,yval[selected])
            opt.zero_grad()
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(),3.)
            opt.step()
            total+=float(loss.detach())
        curves["classification"].append(total/85)
    return model.eval(),curves


@torch.no_grad()
def network_score(model,d):
    matrix,idx=[torch.from_numpy(a) for a in d[:2]]
    return torch.cat([model(matrix[t]) for t in idx.split(1024)]).numpy().astype(float)


def binary(z):
    return np.column_stack((np.zeros(len(z)),z))


def qualify(tracks,budget):
    best=None
    cuts=np.r_[np.geomspace(.00001,.01,40,endpoint=False),np.arange(1,101)/100]
    for cut in cuts:
        d=events(tracks,float(cut))
        if (not d["hits"] or d["false_per_hour"]>budget or d["background_alarm_fraction"]>.05):
            continue
        order=(d["hits"],-d["false_starts"],-d["background_alarm_fraction"],d["threshold"])
        if best is None or order>best[0]:
            best=(order,d)
    return best[1] if best else None


def prior(root,b):
    path=root/"previous.zip"
    if hashed(path)!=PREVIOUS:
        raise ValueError("unexpected prior model package")
    out=root/"old"
    out.mkdir(exist_ok=True)
    with ZipFile(path) as z:
        w=z.read("frozen/ictal-linear.pt")
        (out/"ictal-linear.pt").write_bytes(w)
        m=load(out,"ictal","linear",sha(w))
        info=json.loads(z.read("history/lock.json"))["tasks"]["ictal"]
        tree=json.loads(z.read("history/ictal.json"))
    if info["cut"]["threshold"]!=.46:
        raise ValueError("unexpected prior cut")
    return dict(history03=prob(raw(tree,features(b,m)),info["params"]),
                linear03=probabilities(m,logits(m,b.X)))


def choose(ap):
    top=max(ap[n] for n in CANDIDATES)
    return next(n for n in CANDIDATES if ap[n]>=top-.01)


def fit_models(b,target):
    mu=b.X.mean(0,dtype=np.float64).astype("f")
    sd=b.X.std(0,dtype=np.float64).clip(min=1e-5).astype("f")
    write(target/"scale.json",dict(mu=mu.tolist(),sd=sd.tolist()))
    d=design(b,mu,sd)
    x=boost_x(d)
    weight=np.sqrt(len(b.y)/np.bincount(b.y)[b.y])
    h=HistGradientBoostingClassifier(max_iter=100,max_leaf_nodes=16,min_samples_leaf=25,l2_regularization=1.,
        learning_rate=.075,early_stopping=False,random_state=SEED)
    h.fit(x,b.y,sample_weight=weight/weight.mean())
    tree=trees(h)
    write(target/"boost.json",tree)
    if not np.allclose(raw(tree,x[:4096])[:,1],h.decision_function(x[:4096]),rtol=0,atol=1e-9):
        raise ValueError("tree serialisation error")
    print("fitted trees",flush=True)
    logs={}
    for kind in ("temporal","pretrained"):
        m,logs[kind]=train_net(d,b.y,kind=="pretrained")
        torch.save(m.state_dict(),target/(kind+".pt"))
        print("fitted",kind,flush=True)
    return logs


def predict(target,b,ablate=None):
    scale=json.loads((target/"scale.json").read_text())
    mu,sd=[np.array(scale[n],np.float32) for n in ("mu","sd")]
    d=design(b,mu,sd,ablate)
    z={"boost":raw(json.loads((target/"boost.json").read_text()),boost_x(d))[:,1]}
    for kind in ("temporal","pretrained"):
        m=Causal()
        m.load_state_dict(torch.load(target/(kind+".pt"),weights_only=True,map_location="cpu"))
        z[kind]=network_score(m.eval(),d)
    z["blend"]=np.mean(list(z.values()),axis=0)
    return z,d


def hashes(root):
    from extract import HERE as general
    src={n:hashed(HERE/n) for n in ("PROTOCOL.md","records04.py","sequence04.py","benchmark04.py")}
    src.update({"general/"+n:hashed(general/n) for n in ("extract.py","learn.py","scoring.py",
               "report.py","cohorts.py","compat.mjs","history_model.py")})
    app=Path(__import__("os").environ.get("MG_APP_ROOT",HERE.parents[1]))
    src["repository_check"]=hashed(app/"src/lib/eeg/harmonization.ts")
    return dict(sources=src,plan=hashed(root/"plan04.json"),development=hashed(root/"development.json"),
                prior=hashed(root/"previous.zip"))


def train(root):
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    rows=check(root,"development")
    disjoint(rows)
    folder=root/"frozen04"
    folder.mkdir(exist_ok=False)
    lock=dict(version="events-04",inputs=hashes(root),seed=SEED,clinical_use=False)
    make=lambda group:Batch(root,rows,"ictal",group)
    b=make("fit")
    print("fit",b.info,flush=True)
    lock["fit"]=b.info
    lock["curves"]=fit_models(b,folder)
    del b
    s=make("selection")
    z,_=predict(folder,s)
    ap={k:float(average_precision_score(s.y,v)) for k,v in z.items()}
    lock.update(selection=s.info,selection_ap=ap,selected=choose(ap))
    print("selection",ap,lock["selected"],flush=True)
    del s,z,_
    c=make("calibration")
    lock["calibration"]=c.info
    lock["parameters"]={}
    z,_=predict(folder,c)
    old=prior(root,c)
    for key in [*CANDIDATES,"history03"]:
        a=None if key in old else calibrate(binary(z[key]),c.y)
        scores=old[key] if key in old else prob(binary(z[key]),a)
        tr=c.tracks(scores[:,1])
        cut,strict=[qualify(tr,r) for r in (.5,.1)]
        lock["parameters"][key]=dict(calibration=a,metrics=metrics(c.y,scores),
                                      primary=cut,strict=strict)
        print(key,[(d["hits"],d["false_starts"],d["threshold"]) if d else None
                   for d in (cut,strict)],flush=True)
    lock["models"]={p.name:hashed(p) for p in sorted(folder.iterdir())}
    write(folder/"lock.json",lock)
    digest=hashed(folder/"lock.json")
    (folder/"lock.sha256").write_text(digest+"\n")
    print("frozen",digest,flush=True)


def verified(root):
    folder=root/"frozen04"
    digest=hashed(folder/"lock.json")
    lock=json.loads((folder/"lock.json").read_text())
    if (digest!=(folder/"lock.sha256").read_text().strip() or lock["inputs"]!=hashes(root) or
        lock["clinical_use"] is not False or any(hashed(folder/k)!=h for k,h in lock["models"].items()) or
        lock["selected"]!=choose(lock["selection_ap"])):
        raise ValueError("changed lock or provenance")
    return lock,digest


if __name__=="__main__":
    train(private(Path(sys.argv[1])))
