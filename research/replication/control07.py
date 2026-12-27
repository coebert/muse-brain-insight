"""Unweighted CNN control for attribution. Primary checkpoint and decisions stay unchanged."""
import json
from pathlib import Path
import os
import sys
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from fit07 import (Causal,design,weights,balanced,macro_ap,logits,load,prob,calibrate,binary,
        sleep_cut,private,require,frozen,hashed,write,HERE,EPOCHS,raw_design,project)
from evaluate07 import action,estimate,score_rows


def run(f,v,s,use_chin):
    torch.manual_seed(2707)
    x,y,g,lo=design(f,s)
    a,b,j,_=design(v,s)
    w=weights(y,g,lo) if use_chin else balanced(y,g)
    w=torch.from_numpy(w.astype("float32"))
    X=torch.from_numpy(x)
    Y=torch.from_numpy(y.astype("float32"))
    net=Causal()
    opt=torch.optim.AdamW(net.parameters(),lr=.002,weight_decay=.01)
    best=-1.
    curve=[]
    for epoch in range(EPOCHS):
        net.train()
        total=0.
        for idx in torch.randperm(len(y)).split(384):
            z=net(X[idx])
            loss=(F.binary_cross_entropy_with_logits(z,Y[idx],reduction="none")*w[idx]).mean()
            opt.zero_grad()
            loss.backward()
            nn.utils.clip_grad_norm_(net.parameters(),1.)
            opt.step()
            total+=float(loss.detach())*len(idx)
        ap=float(macro_ap(b,logits(net,a),j))
        curve.append(dict(epoch=epoch+1,loss=total/len(y),ap=ap))
        if ap>best:
            state={k:t.detach().clone() for k,t in net.state_dict().items()}
            best=ap
            chosen=epoch+1
    net.load_state_dict(state)
    return net.eval(),dict(scale=s,epoch=chosen,curve=curve)


def freeze(root):
    torch.use_deterministic_algorithms(True)
    lock,models,primary=frozen(root)
    d=private(root/"control")
    require(not (d/"lock.sha256").exists() and not (root/"external.json").exists(),"already locked")
    data=load(root,"development")
    f,v,c=[[r for r in data if r["split"]==s] for s in ("fit","selection","calibration")]
    s=models["causal"]["scale"]
    replica,p=run(f,v,s,True)
    require(p["curve"]==models["causal"]["curve"] and all(torch.equal(t,primary.state_dict()[k])
            for k,t in replica.state_dict().items()),"controlled repeat failed")
    print("Original weights reproduced",flush=True)
    net,m=run(f,v,s,False)
    _,t,_,_=design(c)
    z=raw_design("causal",m,net,c)
    m["calibration"]=calibrate(binary(z),t)
    m["cut"]=sleep_cut(prob(binary(z),m["calibration"])[:,1],t)
    torch.save(net.state_dict(),d/"ordinary.pt")
    write(d/"lock.json",dict(clinical_output="abstain",study=hashed(root/"models/lock.json"),
          protocol=hashed(HERE/"CONTROL.md"),code=hashed(Path(__file__)),replica=True,
          state=hashed(d/"ordinary.pt"),ordinary=m))
    (d/"lock.sha256").write_text(hashed(d/"lock.json")+"\n")
    print("Control frozen",m["epoch"],m["cut"],flush=True)


def control(root):
    d=root/"control"
    doc=json.loads((d/"lock.json").read_text())
    require(hashed(d/"lock.json")== (d/"lock.sha256").read_text().strip() and
            doc["protocol"]==hashed(HERE/"CONTROL.md") and doc["code"]==hashed(Path(__file__))
            and doc["study"]==hashed(root/"models/lock.json") and doc["state"]==hashed(d/"ordinary.pt"),"control provenance")
    net=Causal()
    net.load_state_dict(torch.load(d/"ordinary.pt",map_location="cpu",weights_only=True))
    return net.eval(),doc["ordinary"]


def assess(root,stage):
    require(stage in ("internal","external"),"scope")
    lock,models,primary=frozen(root)
    net,m=control(root)
    rows=load(root,stage)
    p=models["causal"]
    cut=lock["cuts"]["causal"]
    scores,_=score_rows("causal",p,primary,rows)
    ref,low=action(rows,scores,cut,True)
    ordinary,_=score_rows("causal",m,net,rows)
    without_history=[]
    for r in rows:
        x,_=project("causal",p,primary,r)
        x[:,:4,:]=0
        score=np.full(len(r["ok"]),np.nan)
        score[r["ok"]]=prob(binary(logits(primary,x)),p["calibration"])[:,1]
        without_history.append(score)
    out={}
    for key,values,threshold in [("ordinary",ordinary,m["cut"]),("no_history",without_history,cut)]:
        result,a=action(rows,values,threshold,True)
        out[key]=dict(measures=result,primary_minus_control=dict(low=estimate(low-a),
              overall=ref["sensitivity"]-result["sensitivity"],specificity=ref["specificity"]-result["specificity"]))
        print(stage,key,out[key]["primary_minus_control"],flush=True)
    write(root/(stage+"_control.json"),dict(clinical_output="abstain",control=hashed(root/"control/lock.json"),
          assessment=hashed(root/(stage+".json")),results=out))


if __name__=="__main__":
    os.umask(0o077)
    torch.set_num_threads(2)
    root=private(sys.argv[2])
    if sys.argv[1]=="fit":
        freeze(root)
    else:
        assess(root,sys.argv[1])
