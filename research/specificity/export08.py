"""Reproduction projections only. Inputs must come from the verified research path."""
from pathlib import Path
import os,sys
import numpy as np
import torch
from torch import nn
from read08 import load,previous,private,require,write,hashed,ALL
from fit08 import frozen,predict_logits,scores_at
from fit07 import project
from export07 import Temporal,Project,compare
from evaluate08 import series
from response08 import load_task


class Combined(nn.Module):
    def __init__(self,m,net,cal):
        super().__init__()
        self.linear=Project(m["reference"])
        self.net=net
        self.a,self.b=m["causal"]["calibration"]
        self.u,self.v=cal

    def forward(self,x):
        ref=self.linear
        z=torch.clamp((x[:,:24]-ref.centre)/ref.scale,-8.,8.)
        y=((z*ref.head.coef).sum(1)+ref.head.bias)*ref.head.a+ref.head.b
        raw=self.net(x[:,24:].to(torch.float32).reshape(-1,5,25))
        t=raw.to(torch.float64)*self.a+self.b
        p=torch.sigmoid((y+t)*.5*self.u+self.v)
        return torch.stack((1-p,p),1)


def run(root):
    torch.set_num_threads(2)
    d=private(root/"graphs")
    m,nets,_=previous(root)
    doc=frozen(root)
    cfg=doc["models"]
    rows=load(root,"assessment")
    task,_=load_task(root)
    sets={"sleep":rows,"task":[series(r,"during")[0] for r in task],"pre_target":[series(r,"before")[0] for r in task]}
    support={}
    xs={k:[] for k in ALL}
    ys={k:[] for k in ALL}
    for name,group in sets.items():
        active=[r for r in group if r["ok"].any()]
        support[name]=sum(int(r["ok"].sum()) for r in active)
        for r,z in zip(active,predict_logits(active,m,nets),strict=True):
            for k in ALL:
                if k=="blend":
                    x=np.column_stack([xs["reference"][-1],xs["causal"][-1].reshape(-1,125)])
                else:
                    x,_=project("reference" if k=="reference" else "causal",m[k],nets.get(k),r)
                xs[k].append(x)
                p=scores_at(z[k][r["ok"]],cfg[k])
                ys[k].append(np.c_[1-p,p])
    info={}
    for k in ALL:
        x,y=np.concatenate(xs.pop(k)),np.concatenate(ys.pop(k))
        cal=cfg[k]["map"]
        note="Five chronological 30 s epochs ending now. Each has 24 scaled and clipped descriptors and one validity bit. Zero pad before a gap."
        if k=="reference":
            model=Project(m[k]|dict(calibration=cal))
            note="24 unscaled relative descriptors of the current epoch."
        elif k=="blend":
            model=Combined(m,nets["causal"],cal)
            note="First 24 unscaled reference descriptors then 125 flattened temporal inputs for the same decision. "+note
        else:
            model=Temporal(nets[k],cal)
        info[k]=compare(d,k,model,x,y,[[1,cfg[k]["cut"],True],[1,.5,False]],note,1e-8 if k=="reference" else 1e-5)
        require(len(x)==sum(support.values()),"support discrepancy")
    spec=dict(version="08",clinical_use=False,clinical_output="abstain",support=support,graphs=info,
        inputs={k:hashed(root/(k+".json")) for k in ("assessment","responses")},script=hashed(Path(__file__)),
        lock=hashed(root/"model/lock.json"),features=doc["features"],outputs=["PSG sleep score","PSG W score"],
        thresholds=["column","cut","strict if true"],scope="Numerical checks only. No context or quality gate in graphs.")
    write(d/"spec.json",spec)
    require(not any(g["decision_differences"] for g in info.values()),"threshold differences")


if __name__=="__main__":
    os.umask(0o077)
    run(private(sys.argv[1]))
