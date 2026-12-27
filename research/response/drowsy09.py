"""Complementary, retrospective press recognition with published Granada EEG powers."""
import os,sys,json,csv
from pathlib import Path
import numpy as np
import torch
from torch import nn
from read09 import private,hashed,sha,require,write,gate
from fit09 import tensor,stats,within,SEED,calibrate,binary
from evaluate09 import describe,contrast,uncertainty,calibration
from statistics_nmb import fit_lr
import granada_link as g

KINDS=("current","both","temporal")


def harmonization():
    return gate(dict(reference="unknown",lowHz=None,highHz=None,sampleRateHz=1000,
        note="Source common reference. Author-derived log powers only, each based on personalised bands. No raw or standard-band power claimed."),
        ["central source indices 40/57","occipital source indices 16/17/18"],("theta","alpha"))


def adjacent(samples):
    # Keyed by (block, trial). Missing rows and block changes always reset history.
    return [(np.stack([samples[(block,num-1)][0],x]),y) for (block,num),(x,y) in sorted(samples.items())
            if (block,num-1) in samples]


def build(tables,part):
    parts,paths,trials=tables
    cases=[]
    eligible=0
    for k,split in sorted(parts.items()):
        if part!=split:
            continue
        rows=trials[k]
        keys={tuple(np.log([float(a["theta_power"]),float(a["alpha_power"])])):
              (int(a["block"]),int(a["trial_number"])) for a in rows}
        require(len(keys)==len(rows),"ambiguous mapping")
        with paths[k].open(encoding="utf-8-sig") as f:
            clean,_=g.reconcile(rows,csv.DictReader(f,delimiter="\t"))
        single={keys[tuple(x)]:(x,1-miss) for x,miss,motor in clean if not motor}
        eligible+=len(single)
        for z,y in adjacent(single):
            cases.append((k,z,y))
    ids,x,y=zip(*cases)
    ids=np.array(ids)
    require(len(set(ids))=={"train":16,"choice":4,"cal":4,"test":8}[part] and np.isfinite(x).all(),"support")
    return dict(person=ids,file=ids,x=np.array(x),y=np.array(y)),eligible


class Press(nn.Module):
    def __init__(self,kind):
        super().__init__()
        self.kind=kind
        self.register_buffer("centre",torch.zeros(2))
        self.register_buffer("scale",torch.ones(2))
        self.register_buffer("mapping",torch.tensor([1.,0.],dtype=torch.float64))
        if kind=="temporal":
            self.net=nn.Sequential(nn.Conv1d(2,8,2),nn.Tanh(),nn.Flatten(),nn.Linear(8,1))
        else:
            self.net=nn.Linear(2 if kind=="current" else 4,1)

    def design(self,x):
        v=torch.clamp((x-self.centre)/self.scale,-7.,7.)
        if self.kind=="temporal":
            return v.transpose(1,2)
        return v[:,1] if self.kind=="current" else v.flatten(1)

    def raw(self,x):
        return self.net(self.design(x)).flatten()

    def forward(self,x):
        p=torch.sigmoid(self.raw(x).to(torch.float64)*self.mapping[0]+self.mapping[1])
        return torch.stack([1-p,p],dim=1)


@torch.no_grad()
def predict(net,x):
    return net(tensor(x))[:,1].numpy()


def fit(k,d):
    torch.manual_seed(SEED)
    net=Press(k)
    x=tensor(d["x"])
    net.centre.copy_(x[:,1].mean(0))
    net.scale.copy_(x[:,1].std(0).clamp(min=1e-6))
    losses=[]
    if k=="temporal":
        opt=torch.optim.AdamW(net.parameters(),lr=.018,weight_decay=.01)
        y=tensor(d["y"])
        for _ in range(50):
            opt.zero_grad()
            loss=nn.functional.binary_cross_entropy_with_logits(net.raw(x),y)
            loss.backward()
            opt.step()
            losses.append(float(loss.detach()))
    else:
        beta=fit_lr(net.design(x).numpy(),d["y"],penalty=2.)
        with torch.no_grad():
            net.net.weight.copy_(tensor(beta[1:][None]))
            net.net.bias.copy_(tensor(beta[:1]))
    return net.eval(),losses


def source():
    return dict(pack=g.PACK,events=g.TABLES,map=g.MAP,reader=hashed(Path(g.__file__)),
        plan=hashed(Path(__file__).with_name("GRANADA.md")),code=hashed(Path(__file__)),gate=harmonization())


def freeze(root,tables):
    path=private(root/"drowsy")
    require(not (path/"lock.sha256").exists(),"already frozen")
    fitted={}
    result={}
    counts={}
    dev={}
    for s in ("train","choice","cal"):
        d,single=build(tables,s)
        dev[s]=d
        counts[s]=dict(eligible=single,pairs=len(d["y"]),hits=int(d["y"].sum()))
    choice=dev["choice"]
    for k in KINDS:
        net,curve=fit(k,dev["train"])
        fitted[k]=net
        u=within(choice,predict(net,choice["x"]))
        require(len(u)>=3,"insufficient selection")
        result[k]=dict(selection=float(np.mean(list(u.values()))),training_loss=curve)
    best=max(v["selection"] for v in result.values())
    chosen=next(k for k in KINDS if result[k]["selection"]>=best-.01)
    cal=dev["cal"]
    for k,net in fitted.items():
        logits=net.raw(tensor(cal["x"])).detach().numpy().astype(float)
        a,b=calibrate(binary(logits),cal["y"])
        net.mapping.copy_(torch.tensor([a,b],dtype=torch.float64))
        p=predict(net,cal["x"])
        out=path/(k+".pt")
        torch.save(net.state_dict(),out)
        result[k].update(mapping=[a,b],cut=float(np.quantile(p[cal["y"]==1],.05,method="lower")),
            state=hashed(out),calibration=stats(cal,p))
    doc=dict(version="09",clinical_output="abstain",clinical_use=False,origin=source(),support=counts,
          models=result,chosen=chosen,prevalence=float(dev["train"]["y"].mean()),order=["previous","current"],
          features=["log source theta","log source alpha"])
    write(path/"lock.json",doc)
    (path/"lock.sha256").write_text(hashed(path/"lock.json")+"\n")
    print("Granada",chosen,counts,{k:v["selection"] for k,v in result.items()},flush=True)


def frozen(root):
    folder=root/"drowsy"
    path=folder/"lock.json"
    require((folder/"lock.sha256").read_text().strip()==hashed(path),"lock digest")
    doc=json.loads(path.read_text())
    require(doc["origin"]==source() and not doc["clinical_use"] and doc["clinical_output"]=="abstain","stale Granada")
    models={}
    for k in KINDS:
        p=folder/(k+".pt")
        require(hashed(p)==doc["models"][k]["state"],"weight digest")
        net=Press(k)
        net.load_state_dict(torch.load(p,map_location="cpu",weights_only=True))
        models[k]=net.eval()
    return doc,models


def assess(root,tables):
    doc,models=frozen(root)
    test,n=build(tables,"test")
    x=test["x"]
    points={"constant":describe(test,np.full(len(x),doc["prevalence"]))}
    preds={}
    for k,net in models.items():
        p=predict(net,x)
        preds[k]=p
        points[k]=describe(test,p,doc["models"][k]["cut"])
    k=doc["chosen"]
    p=preds[k]
    point=points[k]
    point["intervals"]=uncertainty(test,p,point["cut"])
    change=contrast(within(test,p),within(test,preds["current"]))
    swapped=x.copy()
    for ix in np.unique(test["person"]):
        m=test["person"]==ix
        swapped[m,0]=np.roll(x[m,0],int(m.sum()//2),axis=0)
    control={name:describe(test,predict(net,swapped)) for name,net in models.items()}
    write(root/"granada.json",dict(version="09",clinical_use=False,clinical_output="abstain",chosen=k,
       models=points,swapped=control,eligible=n,change=change,lock=hashed(root/"drowsy/lock.json"),
       calibration=calibration(test,p)))
    print("Granada",k,point["within_summary"],point["cm"],change,flush=True)


if __name__=="__main__":
    os.umask(0o077)
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    root=private(sys.argv[1])
    if not (root/"granada.zip").exists() or not (root/"crosswalk.m").exists() or not (root/"meta").is_dir():
        g.download(root)
    tables=g.get_tables(root)
    freeze(root,tables)
    assess(root,tables)
