"""Numerical graphs for reproducibility only. No raw or patient-facing inference path."""
from pathlib import Path
import json
import os
import sys
import numpy as np
import torch
from torch import nn
from fit07 import frozen,load,private,prob,binary,project,hashed,write,require
from control07 import control
from export05 import Project
from export06 import compare


class Temporal(nn.Module):
    def __init__(self,net,calibration):
        super().__init__()
        self.net=net
        self.slope,self.offset=calibration

    def forward(self,x):
        p=torch.sigmoid(self.net(x).to(torch.float64)*self.slope+self.offset)
        return torch.stack([1-p,p],1)


def run(root):
    torch.set_num_threads(2)
    path=private(root/"graphs")
    lock,models,primary=frozen(root)
    ordinary,comparison=control(root)
    models["ordinary"]=comparison
    cuts=lock["cuts"]|dict(ordinary=comparison["cut"])
    data={k:load(root,k) for k in ("internal","external")}
    out={}
    for name,m in models.items():
        temporal=name in ("causal","ordinary")
        net=ordinary if name=="ordinary" else primary
        key="causal" if temporal else name
        tiles,ref=[],[]
        support={}
        for group,rows in data.items():
            support[group]=0
            for r in rows:
                x,z=project(key,m,net,r)
                tiles.append(x)
                ref.append(prob(binary(z),m["calibration"]))
                support[group]+=len(x)
        x=np.concatenate(tiles)
        expected=np.concatenate(ref)
        threshold=[[1,cuts[name],True],[1,.5,False]]
        module=Temporal(net,m["calibration"]) if temporal else Project(m)
        note=("Five 30-second vectors in chronological order ending now. Each contains 24 scaled and clipped relative EEG features and a trailing validity bit. Zero padding up to last quality gap."
             if temporal else "Two-lead unscaled relative EEG features. The model applies its own scale and calibration.")
        out[name]=compare(path,name,module,x,expected,threshold,note,1e-5 if temporal else 1e-8)
        out[name]["support"]=support
        out[name]["features"]=[v for v in lock["features"] if name!="old_narrow" or not v.endswith("_beta")]
    spec=dict(version="07",clinical_output="abstain",clinical_use=False,script=hashed(Path(__file__)),
           model=hashed(root/"models/lock.json"),control=hashed(root/"control/lock.json"),
           release={g:hashed(root/(g+".json")) for g in data},graphs=out,
           outputs=["reference sleep","reference W"],inputs=["F4-M1","O2-M1"],
           note="No recording, context eligibility, quality or safety gates in the graphs. Reproduction only. EMG is never an input.",
           thresholds=["column","cut","strict when true, inclusive when false"])
    write(path/"spec.json",spec)
    require(all(v["decision_differences"]==0 for v in out.values()),"threshold discrepancies. Do not distribute graphs.")


if __name__=="__main__":
    os.umask(0o077)
    run(private(sys.argv[1]))
