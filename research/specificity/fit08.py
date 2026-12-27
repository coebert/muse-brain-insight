"""Calibrate elsewhere-fitted scores on 60 unexposed Boston records, then lock."""
import os
import sys
import json
from pathlib import Path
import numpy as np
import torch
from scipy.special import expit
from read08 import (HERE,private,require,write,hashed,load,provenance,previous,BASIC,ALL,BANDS,NAMES)
from fit07 import project,sleep_cut,binary,calibrate


def clinical(*args,**kwargs):
    return dict(action="abstain",depth=None,confidence=None,awareness=None,
                reason="Research scores cannot establish responsiveness under neuromuscular blockade.")


def combine(raw,m):
    require(set(raw)==set(BASIC) and len({x.shape for x in raw.values()})==1,"paired scores")
    def prior(k):
        a,b=m[k]["calibration"]
        return a*raw[k]+b
    return (prior("reference")+prior("causal"))/2


def predict_logits(rows,m,nets):
    """Quality mask and numeric EEG only. Chin, age and stage are intentionally inaccessible here."""
    out=[]
    for r in rows:
        signal={"wide":r["wide"],"ok":r["ok"]}
        ok=signal["ok"]
        require(signal["wide"].shape==(len(ok),24) and ok.any(),"missing EEG")
        z={}
        for k in BASIC:
            key="reference" if k=="reference" else "causal"
            _,v=project(key,m[k],nets.get(k),signal)
            a=np.full(len(ok),np.nan)
            a[ok]=v
            z[k]=a
        z["blend"]=combine(z,m)
        require(all(np.array_equal(np.isfinite(v),ok) for v in z.values()),"score coverage")
        out.append(z)
    return out


def calibrate_one(z,y):
    require(z.shape==y.shape and set(np.unique(y))=={0,1} and np.isfinite(z).all(),"ineligible calibration")
    a,b=calibrate(binary(z),y)
    require(a>1e-7 and np.isfinite([a,b]).all(),"no monotone calibration")
    p=expit(a*z+b)
    cut=sleep_cut(p,y)
    require(0<cut<1 and (p[y==0]>cut).mean()<=.05,"unexpected calibration cut")
    return dict(map=[a,b],cut=cut,sleep_false_fraction=float((p[y==0]>cut).mean()),
                fit_prevalence=float(y.mean()))


def trace(root):
    return dict(source=provenance(root),fit=hashed(Path(__file__)),data=hashed(root/"calibration.json"))


def freeze(root):
    d=private(root/"model")
    require(not (d/"lock.sha256").exists() and not (root/"assessment.json").exists(),"already evaluated")
    m,nets,cuts=previous(root)
    rows=load(root,"calibration")
    require(all(sum(r["group"]==label for r in rows)>=15 for label in BANDS),"calibration support")
    scores=predict_logits(rows,m,nets)
    known=np.concatenate([r["ok"]&(r["y"]>=0) for r in rows])
    y=(np.concatenate([r["y"] for r in rows])[known]==0).astype(int)
    specs={}
    for k in ALL:
        z=np.concatenate([s[k] for s in scores])[known]
        specs[k]=calibrate_one(z,y)
        if k in BASIC:
            specs[k]["previous"]=dict(map=m[k]["calibration"],cut=cuts[k])
    doc=dict(version="08",clinical_output="abstain",clinical_use=False,provenance=trace(root),
             support=dict(nights=len(rows),epochs=len(y),wake=int(y.sum())),models=specs,features=NAMES,
             blend="Arithmetic mean of study 07 Dutch calibrated reference and causal logits before the new mapping.",
             rule="Strict exceedance of each model's own calibration sleep quantile.")
    write(d/"lock.json",doc)
    (d/"lock.sha256").write_text(hashed(d/"lock.json")+"\n")
    print("Frozen",doc["support"],{k:v["cut"] for k,v in specs.items()},flush=True)


def frozen(root):
    d=root/"model"
    require(hashed(d/"lock.json")== (d/"lock.sha256").read_text().strip(),"lock digest")
    doc=json.loads((d/"lock.json").read_text())
    require(doc["clinical_output"]=="abstain" and not doc["clinical_use"] and set(doc["models"])==set(ALL)
          and doc["provenance"]==trace(root),"stale calibration")
    return doc


def scores_at(z,config):
    a,b=config["map"]
    return expit(a*z+b)


if __name__=="__main__":
    os.umask(0o077)
    torch.set_num_threads(2)
    freeze(private(sys.argv[1]))
