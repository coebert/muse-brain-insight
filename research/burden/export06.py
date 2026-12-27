"""Reproduction-only numerical projections. Neither graph includes the clinical or data eligibility checks."""
import sys
import json
import os
from pathlib import Path
import numpy as np
import torch
from torch import nn
import onnx
import onnxruntime as ort
from ingest06 import HERE,private,prior,load,hashed,write,require
from fit06 import inputs,predict,frozen,prob,binary
from context06 import pack,logits,frozen as temporal
from export05 import Project
from sleep06 import design,load_psg
from dependence06 import locked
from fit05 import score
from movement06 import data,frozen as motor,assemble,DEVICES,OPTIONS


class CnnProb(nn.Module):
    def __init__(self,net,cal):
        super().__init__()
        self.net=net
        self.register_buffer("a",torch.tensor(cal,dtype=torch.float64))
    def forward(self,x):
        return torch.sigmoid(self.net(x).to(torch.float64)*self.a[:,0]+self.a[:,1])


def compare(path,name,model,x,ref,thresholds,description,tolerance=1e-8):
    require(np.isfinite(x).all() and len(x)>0,"invalid projection matrix")
    model.eval()
    p=path/(name+".onnx")
    torch.onnx.export(model,torch.from_numpy(x[:2]),str(p),dynamo=False,opset_version=17,
       input_names=["verified_descriptors"],output_names=["study_scores"],
       dynamic_axes={"verified_descriptors":{0:"observations"},"study_scores":{0:"observations"}})
    onnx.checker.check_model(onnx.load(str(p)))
    opts=ort.SessionOptions()
    opts.intra_op_num_threads=2
    rt=ort.InferenceSession(str(p),sess_options=opts,providers=["CPUExecutionProvider"])
    a=[]
    b=[]
    with torch.inference_mode():
        for i in range(0,len(x),384):
            piece=x[i:i+384]
            a.append(model(torch.from_numpy(piece)).numpy())
            b.append(rt.run(None,{"verified_descriptors":piece})[0])
    a,b=np.concatenate(a),np.concatenate(b)
    require(ref.shape==a.shape==b.shape,"output shape")
    errs=[float(np.max(abs(v-u))) for v,u in [(a,b),(a,ref),(b,ref)]]
    require(np.isfinite(errs).all() and max(errs)<tolerance,"numeric accuracy")
    mismatches=0
    for col,cut,strict in thresholds:
        f=np.greater if strict else np.greater_equal
        mismatches+=int(np.count_nonzero(f(b[:,col],cut)!=f(ref[:,col],cut)))
    print(name,len(x),max(errs),mismatches,flush=True)
    return dict(file=p.name,sha256=hashed(p),input=["N",*x.shape[1:]],dtype=str(x.dtype),opset=17,
        output=["N",ref.shape[1]],input_rows=len(x),torch_onnx=errs[0],torch_native=errs[1],onnx_native=errs[2],
        thresholds=thresholds,decision_differences=mismatches,description=description)


def matrix(p):
    return np.column_stack([1-p,p])


def export(root):
    torch.set_num_threads(2)
    out=private(root/"graphs")
    lock,models=frozen(root)
    rows=load(root,"assessment")
    base=prior(root)["any"]
    q=inputs(rows,base)
    m=models[lock["selected"]]
    require(m["kind"] in ("boost","linear") and m["calibration"][0]>0,"no numeric gate candidate")
    cut=float(prob(binary(np.array([m["cut"]])),m["calibration"])[0,1])
    z=predict(m,q)
    ref=prob(binary(z),m["calibration"])
    require(np.array_equal(z>m["cut"],ref[:,1]>cut),"cut mapping")
    r={}
    r["record"]=compare(out,"record",Project(m),q["features"].astype(np.float64),ref,[[1,cut,True]],
      "NMT recording signal descriptors ordered by record/lock.json. Columns normal and abnormal designation. Strict review cut only.")
    x=np.concatenate([r0["X"][r0["clean"]] for r0 in rows])
    r["interval05"]=compare(out,"interval05",Project(base),x.astype(np.float64),matrix(np.concatenate(q["epochs"])),
        [[1,base["cut"],False]],"The preceding study 05 any-mark score. NMT only. Unmarked and marked. File gate required separately.")
    net,doc=temporal(root)
    a,_,_,_,_=pack(rows,doc["scale"])
    z=logits(net,a)
    ref=np.column_stack([prob(binary(z[:,i]),c)[:,1] for i,c in enumerate(doc["calibration"])])
    checks=[[i,cut,False] for i,cut in enumerate(doc["cuts"])]+[[i,.5,False] for i in range(3)]
    r["context"]=compare(out,"context",CnnProb(net,doc["calibration"]),a,ref,checks,
            "Five pre-scaled valid-masked vectors around a clean epoch. Independent scores for any mark, sharp and delta. No clinical meaning.",1e-5)
    del a,x
    variants,d=locked(root)
    rows=load_psg(root,"assessment")
    for k,m in variants.items():
        x,_,_=design(rows,"narrow" if k=="narrow" else "wide")
        name="sleep_"+k
        r[name]=compare(out,name,Project(m),x.astype(np.float64),matrix(score(m,x)),
                [[1,.5,False],[1,d["cuts"][k],False]],"PSG-IPA sleep and expert W scores. No EEG depth or response interpretation.")
    variants=motor(root)
    rows=data(root,"test")
    for k in OPTIONS:
        for device in DEVICES:
            x,_,_,_=assemble([t for t in rows if t["device"]==device],True)
            name=k+"_"+device
            m=variants[k][device]
            r[name]=compare(out,name,Project(m),x.astype(np.float64),matrix(score(m,x)),
                [[1,.5,False]],"Non-clench and jaw cue scores. Use only the specified device and matching feature extraction.")
    write(out/"spec.json",dict(version="06",clinical_output="abstain",clinical_use=False,
        script=hashed(Path(__file__)),graphs=r,threshold_format=["zero-based column","cut","strict greater if true, otherwise inclusive"],
        note="No metadata, reference, channel, calibration eligibility, quality, uncertainty or safety checks in graphs. No app integration."))
    require(sum(v["decision_differences"] for v in r.values())==0,"threshold comparison")


if __name__=="__main__":
    os.umask(0o077)
    export(private(sys.argv[1]))
