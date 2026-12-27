"""EEG-only comparators and independent ocular audit. No clinical inference."""
from pathlib import Path
import os,sys,json
from collections import Counter
import numpy as np
import torch
from torch import nn
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_curve
from scipy.signal import butter,sosfiltfilt
from read10 import HERE,load,private,require,sha,hashed,write,SAMPLES,ROLES,LEADS
from fit09 import within,subset,stats,tensor,binary,calibrate
from evaluate07 import estimate,rates
from evaluate09 import describe,contrast,calibration

SEED=271210
NAMES=("spectrum","prior","ocular","erp","wave","history")
ORDER={"press":("erp","wave","history"),"focus":("erp","wave"),"late":("erp","wave")}
DIM={"spectrum":32,"prior":200,"erp":200,"ocular":50}
FILT=butter(3,[2,28],fs=250,btype="bandpass",output="sos")


def clinical(*args,**kwargs):
    return dict(action="abstain",score=None,confidence=None,awareness=None,depth=None,
                reason="No clinical, anaesthesia or neuromuscular blockade validation")


def transform(x,eye=False):
    """Within-crop processing only. No future samples. No absolute amplitude output."""
    x=np.asarray(x,float)
    require(x.ndim==3 and x.shape[1]==(2 if eye else 8) and x.shape[2] in (500,200),"invalid signal shape")
    mask=np.isfinite(x).all((1,2))
    x=np.where(mask[:,None,None],x,0.)
    x-=x.mean(-1,keepdims=True)
    mask&=(x.std(-1).min(1)>0)&((np.diff(x,axis=-1)!=0).sum(-1).min(1)>25)
    z=x/np.maximum(x.std(-1,keepdims=True),1e-16)
    if not eye:
        mask&=(abs(z@z.transpose(0,2,1)/x.shape[2]-np.eye(8)).max((1,2))<.99999)
        x-=x.mean(1,keepdims=True)
    x/=np.maximum(x.std(-1,keepdims=True),1e-16)
    mask&=(abs(x).max((1,2))<10)
    x=sosfiltfilt(FILT,x,axis=-1,padtype="odd",padlen=50)
    sd=x.std(-1,keepdims=True)
    mask&=sd.min((1,2))>1e-7
    x/=np.maximum(sd,1e-12)
    x[~mask]=0
    return x.astype("<f4"),mask


def high_band(z):
    x=z[:,8].astype(float)-z[:,9]
    x-=x.mean(-1,keepdims=True)
    p=abs(np.fft.rfft(x*np.hanning(x.shape[1]),n=500))**2
    return np.divide(p[:,70:90].sum(1),p[:,8:90].sum(1),out=np.full(len(x),np.nan),where=p[:,8:90].sum(1)>0)


def design(x,k):
    if k in ("wave","history"):
        return np.ascontiguousarray(x,dtype=np.float32)
    if k=="spectrum":
        p=abs(np.fft.rfft(x*np.hanning(x.shape[-1]),n=250,axis=-1))**2
        total=p[:,:,4:30].sum(-1)
        vals=[np.log(np.maximum(p[:,:,lo:hi].sum(-1)/np.maximum(total,1e-9),1e-7))
              for lo,hi in ((4,8),(8,13),(13,20),(20,30))]
        return np.stack(vals,axis=-1).reshape(len(x),32).astype("<f4")
    require(k in ("prior","erp","ocular"),"model input")
    return x.reshape(len(x),x.shape[1],25,8).mean(-1).reshape(len(x),-1).astype("<f4")


def single(r,b,idx,task,which):
    valid=r["focus"]==(task=="focus")
    if task=="late":valid&=r["late"]
    if task=="focus" and which!="control":valid&=r["shift"]==1
    if which=="control":valid&=r["shift"]==0
    n=int(valid.sum())
    if not n:return None,n
    base=b[valid]
    us=r["site"]=="us"
    pre=base[:,:8,260:460] if us else r["pre"][valid,:8]
    use=base[:,:8,300:] if us else r["evoked"][valid,:8]
    if task=="late":
        use=r["extra"][valid]
    pre,ok=transform(pre)
    epoch,q=transform(use)
    ok&=q
    features={k:design(pre,k) for k in ("spectrum","prior")}
    features.update(erp=design(epoch,"erp"),wave=epoch)
    if task=="press":
        hist,v=transform(base[:,:8])
        features["history"]=hist
        ok&=v
    if us:
        eyes,good=transform(base[:,10:12,300:],True)
        features.update(ocular=design(eyes,"ocular"),eye_ok=good)
    d=dict(y=r["y"][valid],block=r["block"][valid],word=r["word"][valid],shift=r["shift"][valid],
           cue=r["cue"][valid],rt=r["rt"][valid],person=np.repeat(r["code"],n),group=np.repeat(r["group"],n),
           file=np.repeat(2*idx,n)+(r["shift"][valid] if task!="focus" else 0),
           hf=high_band(base[:,:,300:]),**features)
    return subset(d,ok),n


def assemble(root,meta,part,task):
    data=[]
    counts=Counter()
    for idx,row in enumerate(meta):
        if row["split"]!=part and not (part=="india" and row["site"]=="in") and not (part=="control" and row["split"]=="test"):continue
        with np.load(root/"clips"/(row["name"]+".npz"),allow_pickle=False) as f:
            r=row|{k:f[k] for k in f.files if k!="base"}
            d,total=single(r,f["base"],idx,task,part)
        counts.update(eligible=total,runs=1)
        if d is not None and len(d["y"]):data.append(d)
    require(len(data)>0,"empty partition")
    out={k:np.concatenate([x[k] for x in data]) for k in data[0]}
    counts.update(passed=len(out["y"]),yes=int(out["y"].sum()),people=len(set(out["person"])))
    if "eye_ok" in out:counts["eye_ok"]=int(out["eye_ok"].sum())
    return out,dict(counts)


class Classifier(nn.Module):
    def __init__(self,k):
        super().__init__()
        shape=(8,1) if k in ("wave","history") else (DIM[k],)
        self.register_buffer("centre",torch.zeros(shape))
        self.register_buffer("scale",torch.ones(shape))
        self.register_buffer("mapping",torch.tensor([1.,0.],dtype=torch.float64))
        if k in ("wave","history"):
            n=200 if k=="wave" else 500
            self.net=nn.Sequential(nn.Conv1d(8,12,11,padding=5),nn.GELU(),nn.AvgPool1d(5),
                nn.Conv1d(12,12,5,padding=2),nn.GELU(),nn.AvgPool1d(4),nn.Flatten(),
                nn.Dropout(.25),nn.Linear(n//20*12,1))
        else:self.net=nn.Linear(DIM[k],1)

    def raw(self,x):
        return self.net(torch.clamp((x-self.centre)/self.scale,-6,6)).flatten()

    def forward(self,x):
        p=torch.sigmoid(self.raw(x).to(torch.float64)*self.mapping[0]+self.mapping[1])
        return torch.stack((1-p,p),1)


@torch.no_grad()
def project(net,x,raw=False):
    require(len(x) and np.isfinite(x).all(),"unusable observations")
    net.eval()
    return torch.cat([net.raw(z) if raw else net(z)[:,1] for z in tensor(x).split(256)]).numpy().astype(float)


def develop(k,d):
    torch.manual_seed(SEED)
    model=Classifier(k)
    x,y=d[k],d["y"]
    persons,rev,counts=np.unique(d["person"],return_inverse=True,return_counts=True)
    w=len(y)/(len(persons)*counts[rev])
    ax=(0,2) if x.ndim==3 else (0,)
    model.centre.copy_(tensor(x.mean(ax,keepdims=True)[0]))
    model.scale.copy_(tensor(np.maximum(x.std(ax,keepdims=True)[0],1e-5)))
    loss=[]
    if k in DIM:
        a=np.clip((x-model.centre.numpy())/model.scale.numpy(),-6,6)
        fit=LogisticRegression(C=.02 if k=="spectrum" else .002,max_iter=600,tol=1e-7)
        fit.fit(a,y,sample_weight=w)
        require(fit.n_iter_[0]<600,"failed linear optimisation")
        with torch.no_grad():
            model.net.weight.copy_(tensor(fit.coef_))
            model.net.bias.copy_(tensor(fit.intercept_))
    else:
        opt=torch.optim.AdamW(model.parameters(),lr=.002,weight_decay=.02)
        xx,yy,ww=map(tensor,(x,y,w))
        for _ in range(14):
            model.train()
            total=0.
            for ix in torch.randperm(len(y)).split(128):
                opt.zero_grad()
                cost=nn.functional.binary_cross_entropy_with_logits(model.raw(xx[ix]),yy[ix],weight=ww[ix])
                cost.backward()
                nn.utils.clip_grad_norm_(model.parameters(),2.)
                opt.step()
                total+=float(cost.detach())*len(ix)
            loss.append(total/len(y))
    return model.eval(),loss


def choose(values,task):
    order=ORDER[task]
    require(all(np.isfinite(values[k]) for k in order),"missing selection contrast")
    return next(k for k in order if values[k]>=max(values[n] for n in order)-.01)


def only(d,k):
    return subset(d,d["eye_ok"]) if k=="ocular" else d


def operating(y,p):
    fpr,tpr,t=roc_curve(y,p,drop_intermediate=False)
    j=(tpr-fpr)[1:]
    cut=t[1:][np.argmax(j)]
    return dict(fifth=float(np.quantile(p[y==1],.05,method="lower")),balanced=float(cut))


def fit(root,task,rows):
    dev,choice,cal=[assemble(root,rows,s,task) for s in ("train","choice","cal")]
    groups=[set(z[0]["person"]) for z in (dev,choice,cal)]
    require([len(q) for q in groups]==[25,6,6] and len(set.union(*groups))==37,"participants or grouping")
    folder=private(root/"model")
    specs={}
    nets={}
    for k in NAMES:
        if k=="history" and task!="press":continue
        net,loss=develop(k,only(dev[0],k))
        sel=only(choice[0],k)
        z=project(net,sel[k],True)
        perf=estimate(list(within(sel,z).values()))
        specs[k]=dict(parameters=sum(p.numel() for p in net.parameters()),training_loss=loss,
                    selection=perf["mean"],contributors=perf["n"])
        nets[k]=net
    chosen=choose({k:v["selection"] for k,v in specs.items()},task)
    for k,net in nets.items():
        c=only(cal[0],k)
        z=project(net,c[k],True)
        a,b=calibrate(binary(z),c["y"])
        require(a>=0 and np.isfinite([a,b]).all(),"invalid calibration")
        net.mapping.copy_(torch.tensor([a,b],dtype=torch.float64))
        prob=project(net,c[k])
        path=folder/(task+"_"+k+".pt")
        torch.save(net.state_dict(),path)
        specs[k].update(mapping=[a,b],flat=bool(a<1e-7),state=hashed(path),cuts=operating(c["y"],prob),
              calibration=stats(c,prob))
    print(task,chosen,[x[1] for x in (dev,choice,cal)],{k:round(v["selection"],4) for k,v in specs.items()},flush=True)
    return dict(specs=specs,chosen=chosen,support={k:a[1] for k,a in zip(("train","choice","cal"),(dev,choice,cal))},
           prevalence=float(dev[0]["y"].mean()))


def provenance(root):
    return dict(fit=hashed(HERE/"fit10.py"),protocol=hashed(HERE/"PLAN.md"),rule=hashed(HERE/"RULES.md"),
        dev=hashed(root/"usdev.json"),reader=hashed(HERE/"read10.py"))


def freeze(root):
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    require(not (root/"model/lock.json").exists() and not (root/"ustest_index.json").exists(),"late freeze")
    dev=load(root,"usdev",False)
    tasks={t:fit(root,t,dev) for t in ROLES}
    p=root/"model/lock.json"
    write(p,dict(version="10",clinical_output="abstain",clinical_use=False,origin=provenance(root),seed=SEED,
       leads=LEADS,tasks=tasks))
    p.with_suffix(".sha256").write_text(hashed(p)+"\n")


def frozen(root):
    p=root/"model/lock.json"
    require(hashed(p)==p.with_suffix(".sha256").read_text().strip(),"model lock digest")
    doc=json.loads(p.read_text())
    require(doc["origin"]==provenance(root) and not doc["clinical_use"] and doc["clinical_output"]=="abstain","stale model")
    for task,c in doc["tasks"].items():
        for k,v in c["specs"].items():
            require(hashed(p.parent/(task+"_"+k+".pt"))==v["state"],"state drift")
    return doc


def restore(root,task,k,lock):
    p=root/"model"/(task+"_"+k+".pt")
    require(hashed(p)==lock["tasks"][task]["specs"][k]["state"],"model hash")
    model=Classifier(k)
    model.load_state_dict(torch.load(p,map_location="cpu",weights_only=True))
    return model.eval()


if __name__=="__main__":
    os.umask(0o077)
    freeze(private(sys.argv[1]))
