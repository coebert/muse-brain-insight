"""Restricted-band sensitivity comparison. W means a scoring label only."""
import json
import sys
import os
from pathlib import Path
import numpy as np
from scipy.stats import spearmanr
from psg06 import load_psg,HERE,private,require,write,hashed,STAGES
from fit05 import balanced,train,score,raw
from history_model import calibrate
from sequence04 import binary
from scoring import metrics,interval
from stress05 import ci

MODES=("narrow","wide")


def input_ids(root):
    return {n:hashed(root/"psg"/n) for n in ("roster.json","development.json")}|{
        n:hashed(HERE/n) for n in ("MUSCLE.md","psg06.py","sleep06.py")}


def design(rows,k):
    chunks=[]
    for i,r in enumerate(rows):
        mask=r["ok"]&(r["y"]>=0)
        if not mask.any():
            continue
        chunks.append((r[k][mask],(r["y"][mask]==0).astype(int),np.repeat(i,mask.sum())))
    return [np.concatenate(a) for a in zip(*chunks)]


def freeze(root):
    out=private(root/"rest")
    require(not (out/"lock.sha256").exists() and not (root/"psg/assessment.json").exists(),"frozen")
    rows=load_psg(root,"development")
    spec=dict(version="sleep06",clinical_output="abstain",inputs=input_ids(root),models={},
              references=["N1 N2 N3 R","W"],derivations=["F4-M1","O2-M1"],seconds=30,fs=256,
              features="per lead mean then SD of fractions in [.5,4),[4,8),[8,13),[13,16), additionally [16,30) for wide, mean entropy and mean relative edge")
    for k in MODES:
        x,y,g=design([r for r in rows if r["split"]=="fit"],k)
        a,b,j=design([r for r in rows if r["split"]=="calibration"],k)
        require(len(np.unique(j))==5 and len(np.unique(g))==10 and np.unique(b).size==np.unique(y).size==2,"support")
        m=train(x,y,balanced(y,g),"logistic")
        m["calibration"]=calibrate(binary(raw(m,a)),b)
        m["counts"]={"fit":np.bincount(y).tolist(),"calibration":np.bincount(b).tolist()}
        p=out/(k+".json")
        write(p,m)
        spec["models"][k]=hashed(p)
        print(k,m["counts"],flush=True)
    write(out/"lock.json",spec)
    (out/"lock.sha256").write_text(hashed(out/"lock.json")+"\n")


def frozen(root):
    out=root/"rest"
    require((out/"lock.sha256").read_text().strip()==hashed(out/"lock.json"),"sleep lock")
    lock=json.loads((out/"lock.json").read_text())
    require(lock["inputs"]==input_ids(root) and lock["clinical_output"]=="abstain","inputs")
    models={}
    for k in MODES:
        p=out/(k+".json")
        require(lock["models"][k]==hashed(p),"sleep model")
        models[k]=json.loads(p.read_text())
    return models


def contrast(p,e):
    require(len(p)==len(e) and np.isfinite(e).all() and np.isfinite(p).all(),"EMG matching")
    if len(p)<20 or np.ptp(e)==0:
        return None
    lo,hi=np.quantile(e,[.25,.75])
    if lo>=hi:
        return None
    low,high=p[e<=lo],p[e>=hi]
    rot=np.roll(e,len(e)//2)
    v=(p[rot<=lo].mean()-p[rot>=hi].mean())
    return dict(n=len(e),low=len(low),high=len(high),low_W=int((low>=.5).sum()),high_W=int((high>=.5).sum()),
                change=float(low.mean()-high.mean()),rate_change=float((low>=.5).mean()-(high>=.5).mean()),
                rotate=float(v),rho=float(spearmanr(p,e).statistic) if np.ptp(p) else None)


def audit(rows,k,m,target):
    pairs=[]
    for r in rows:
        a=r["ok"]&(r["y"]==target)&np.isfinite(r["chin"])
        z=contrast(score(m,r[k][a]),r["chin"][a])
        if z is not None:
            pairs.append(z)
    return dict(records=len(pairs),**{n:sum(a[n] for a in pairs) for n in ["n","low","high","low_W","high_W"]},
                **{n:ci([v[n] for v in pairs if v[n] is not None]) for n in ["change","rate_change","rotate","rho"]})


def coverage(rows):
    return dict(records=len(rows),possible=sum(len(r["y"]) for r in rows),
        unscored=sum(int((r["y"]<0).sum()) for r in rows),
        rejected_with_reference=sum(int(((r["y"]>=0)&~r["ok"]).sum()) for r in rows),
        matched_chin=sum(int(((r["y"]>=0)&r["ok"]&np.isfinite(r["chin"])).sum()) for r in rows))


def evaluate(root):
    models=frozen(root)
    rows=load_psg(root,"assessment")
    out=dict(clinical_output="abstain",study=hashed(root/"rest/lock.json"),
             assessment=hashed(root/"psg/assessment.json"),coverage=coverage(rows),models={})
    for k,m in models.items():
        x,y,g=design(rows,k)
        p=score(m,x)
        z=np.c_[1-p,p]
        stage=np.concatenate([r["y"][r["ok"]&(r["y"]>=0)] for r in rows])
        stage_counts={name:[int((stage==j).sum()),int(((stage==j)&(p>=.5)).sum())] for j,name in enumerate(STAGES)}
        d=dict(pooled=metrics(y,z),interval=interval(y,z,g),stage_support_and_W=stage_counts,
               W=audit(rows,k,m,0),N2=audit(rows,k,m,2))
        out["models"][k]=d
        print(k,d["pooled"]["cm"],d["W"],flush=True)
    write(root/"sleep.json",out)


if __name__=="__main__":
    os.umask(0o077)
    {"fit":freeze,"assess":evaluate}[sys.argv[1]](private(sys.argv[2]))
