"""Numerical research export. The app must never load these projections."""
import os
import sys
import json
from pathlib import Path
import numpy as np
import torch
from torch import nn
import onnx
import onnxruntime as ort
from acquire05 import LEADS,private,hashed,write
from features05 import load,LABELS
from fit05 import frozen,TASKS,score
from diagnostics04 import TreeProjection


class Linear(nn.Module):
    def __init__(self,w,a):
        super().__init__()
        self.register_buffer("coef",torch.tensor(w["coef"],dtype=torch.float64))
        self.bias=w["bias"]
        self.a,self.b=a
    def forward(self,x):
        p=torch.sigmoid(((x*self.coef).sum(1)+self.bias)*self.a+self.b)
        return torch.stack((1-p,p),1)


class Project(nn.Module):
    def __init__(self,m):
        super().__init__()
        self.register_buffer("centre",torch.tensor(m["scale"]["centre"],dtype=torch.float64))
        self.register_buffer("scale",torch.tensor(m["scale"]["scale"],dtype=torch.float64))
        w,a=m["weights"],m["calibration"]
        self.head=TreeProjection(w["trees"],a) if "trees" in w else Linear(w,a)
    def forward(self,x):
        return self.head(torch.clamp((x-self.centre)/self.scale,-8.,8.))


def export(root):
    models=frozen(root)
    rows=load(root,"assessment")
    out=private(root/"graphs")
    # Every clean assessment epoch, including normal records without event timing.
    x=np.concatenate([r["X"][r["clean"]] for r in rows]).astype("float64")
    if not len(x) or not np.isfinite(x).all() or x.shape[1]!=len(LABELS):
        raise ValueError("ineligible input")
    for t in TASKS:
        m=models[t]
        graph=Project(m).eval()
        p=out/(t+".onnx")
        torch.onnx.export(graph,torch.from_numpy(x[:2]),str(p),dynamo=False,opset_version=17,
            input_names=["offline_descriptors"],output_names=["study_scores"],
            dynamic_axes={"offline_descriptors":{0:"epochs"},"study_scores":{0:"epochs"}})
        onnx.checker.check_model(onnx.load(str(p)))
        opts=ort.SessionOptions()
        opts.intra_op_num_threads=2
        runtime=ort.InferenceSession(str(p),sess_options=opts,providers=["CPUExecutionProvider"])
        expected=score(m,x)
        z=[]
        w=[]
        for i in range(0,len(x),256):
            b=x[i:i+256]
            with torch.inference_mode():
                z.append(graph(torch.from_numpy(b)).numpy())
            w.append(runtime.run(None,{"offline_descriptors":b})[0])
        z,w=np.concatenate(z),np.concatenate(w)
        reference=np.column_stack([1-expected,expected])
        a,b,c=[float(np.max(abs(v-u))) for v,u in [(z,w),(z,reference),(w,reference)]]
        mismatch=sum(int(((reference[:,1]>=v)!=(w[:,1]>=v)).sum()) for v in (.5,m["cut"]))
        if not np.isfinite([a,b,c]).all() or max(a,b,c)>1e-8 or mismatch:
            raise ValueError("projection failed")
        spec=dict(version="localisation-05",clinical_output="abstain",clinical_use=False,sha256=hashed(p),
             weights=hashed(root/"model"/(t+".json")),study=hashed(root/"model/lock.json"),
             opset=17,domain="offline NMT annotation hypothesis only",input=["epochs",len(LABELS)],dtype="float64",
             features=LABELS,leads=LEADS,hz=200,seconds=2,hop=2,cut=m["cut"],labels=["unmarked",t],
             output=["epochs",2],preprocessing="Use features05.build after source and quality checks. Pass X[clean] as float64.",
             limits="Requires full recording. No raw EEG in graph. No quality, provenance, context, OOD or safety checks in graph. No clinical inference.",
             n=len(x),torch_onnx=a,torch_native=b,onnx_native=c,changed=mismatch)
        write(out/(t+".io.json"),spec)
        print(t,len(x),a,b,c,mismatch,flush=True)


if __name__=="__main__":
    os.umask(0o077)
    export(private(sys.argv[1]))
