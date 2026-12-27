"""Exploratory history comparator fixed before test scoring. No use of future windows."""
import argparse
import json
from pathlib import Path
import os
import numpy as np
from scipy.special import softmax,logsumexp
from scipy.optimize import minimize
from sklearn.ensemble import HistGradientBoostingClassifier
from learn import Batch,load,verify_manifest,hashed,disjoint,SEED
from report import verified,event_intervals,subsets
from scoring import events,metrics,interval
from extract import write,HERE
from cohorts import private


def contextual(x,ok,task):
    # No labels are passed. History is reconstructed within each file only.
    result=[]
    lag={"ictal":(3.,30.), "sleep":(2.,6.)}[task]
    short=long=None
    for value,valid in zip(x,ok,strict=True):
        if not valid:
            short=long=None
            continue
        if short is None:
            short=long=value
        delta=value-long
        if task=="sleep":
            result.append(np.concatenate((value,short,long,delta),axis=1).ravel())
        else:
            a=np.concatenate((value,delta,short-long),axis=1)
            result.append(np.concatenate((a.mean(0),a.max(0),a.min(0))))
        short=short+(value-short)/lag[0]
        long=long+np.clip(delta,-2,2)/lag[1]
    return np.stack(result) if result else np.empty((0,0))


def features(batch,model):
    blocks=[]
    for _,q in batch.files:
        if not q["selected"].any():
            continue
        x=np.clip((q["X"]-model.centre.numpy())/model.scale.numpy(),-8,8)
        z=contextual(x,q["clean"],batch.task)
        blocks.append(z[q["selected"][q["clean"]]])
    out=np.concatenate(blocks)
    if not np.isfinite(out).all() or len(out)!=len(batch.y):
        raise ValueError("nonfinite or misaligned features")
    return out


def trees(m):
    def export(tree):
        a=tree.nodes
        if a["is_categorical"].any():
            raise ValueError("unsupported categorical split")
        return {key:a[key].tolist() for key in
                ("left","right","feature_idx","value","num_threshold","is_leaf")}
    return dict(bias=m._baseline_prediction.ravel().tolist(),
                estimators=[[export(t) for t in stage] for stage in m._predictors])


def raw(model,x):
    if not np.isfinite(x).all():
        raise ValueError("invalid context")
    z=np.tile(model["bias"],(len(x),1))
    for stage in model["estimators"]:
        for k,tree in enumerate(stage):
            a={key:np.asarray(value) for key,value in tree.items()}
            ix=np.zeros(len(x),dtype=int)
            for _ in range(len(a["left"])):
                idx=np.flatnonzero(a["is_leaf"][ix]==0)
                if not len(idx):
                    break
                v=ix[idx]
                go_left=x[idx,a["feature_idx"][v]]<=a["num_threshold"][v]
                ix[idx]=np.where(go_left,a["left"][v],a["right"][v])
            if not a["is_leaf"][ix].all():
                raise ValueError("invalid tree")
            z[:,k]+=a["value"][ix]
    return np.column_stack([np.zeros(len(x)),z]) if z.shape[1]==1 else z


def calibrate(z,y):
    def loss(a):
        t=z*a[0]+np.r_[0.,a[1:]]
        e=softmax(t,1)
        e[np.arange(len(y)),y]-=1
        r=a.copy()
        r[0]-=1
        value=(logsumexp(t,axis=1)-t[np.arange(len(y)),y]).sum()+.5*(r@r)
        return value,np.r_[(e*z).sum(),e.sum(0)[1:]]+r
    k=z.shape[1]
    result=minimize(loss,np.r_[1.,np.zeros(k-1)],jac=True,bounds=[(0.,8.)]+[(-15.,15.)]*(k-1))
    if not result.success:
        raise ValueError("context calibration failed")
    return result.x.tolist()


def prob(z,a):
    return softmax(z*a[0]+np.r_[0.,a[1:]],1)


def calibrate_cut(b,p):
    tracks=b.tracks(p[:,1])
    cuts=np.r_[np.geomspace(.0001,.01,50,endpoint=False),np.arange(1,101)/100]
    proposals=[events(tracks,float(x)) for x in cuts]
    good=[a for a in proposals if a["hits"] and a["false_per_hour"]<=.5 and a["background_alarm_fraction"]<=.05]
    return max(good,key=lambda v:(v["hits"],-v["false_starts"],-v["background_alarm_fraction"],v["threshold"])) if good else None


def scaler(root,lock,t):
    return load(root/"frozen",t,"linear",lock["tasks"][t]["models"]["linear"]["sha256"])


def train(root):
    lock,digest=verified(root)
    dev=verify_manifest(root,"develop")
    disjoint(dev)
    folder=root/"history"
    folder.mkdir(mode=0o700,exist_ok=False)
    meta=dict(main=digest,code=hashed(Path(__file__)),plan=hashed(HERE/"ADDITION.md"),tasks={})
    for t in ("ictal","sleep"):
        m=scaler(root,lock,t)
        b=Batch(root,dev,t,"fit")
        c=Batch(root,dev,t,"calibration")
        x=features(b,m)
        u=features(c,m)
        weights=np.sqrt(len(b.y)/np.bincount(b.y)[b.y])
        model=HistGradientBoostingClassifier(max_iter=70,max_leaf_nodes=12,learning_rate=.08,
             l2_regularization=1.,early_stopping=False,random_state=SEED)
        model.fit(x,b.y,sample_weight=weights/weights.mean())
        path=folder/(t+".json")
        write(path,trees(model))
        z=raw(json.loads(path.read_text()),u)
        if not np.allclose(softmax(z,axis=1),model.predict_proba(u),rtol=0,atol=1e-10):
            raise ValueError("tree round trip error")
        a=calibrate(z,c.y)
        p=prob(z,a)
        cut=calibrate_cut(c,p) if t=="ictal" else None
        meta["tasks"][t]=dict(calibration=metrics(c.y,p),cut=cut,params=a,sha256=hashed(path))
        print(t,meta["tasks"][t]["calibration"]["cm"],cut,flush=True)
    write(folder/"lock.json",meta)
    h=hashed(folder/"lock.json")
    (folder/"lock.sha256").write_text(h+"\n")
    print(h)


def evaluate(root):
    lock,digest=verified(root)
    folder=root/"history"
    file=folder/"lock.json"
    meta=json.loads(file.read_text())
    if (hashed(file)!=(folder/"lock.sha256").read_text().strip() or meta["main"]!=digest or
            meta["code"]!=hashed(Path(__file__)) or meta["plan"]!=hashed(HERE/"ADDITION.md")):
        raise ValueError("history lock failed")
    dev=verify_manifest(root,"develop")
    test=verify_manifest(root,"evaluate")
    disjoint(dev+test)
    result={}
    for t,s in (("ictal","test"),("sleep","test"),("sleep","transfer")):
        b=Batch(root,test,t,s)
        info=meta["tasks"][t]
        path=folder/(t+".json")
        if hashed(path)!=info["sha256"]:
            raise ValueError("changed trees")
        x=features(b,scaler(root,lock,t))
        p=prob(raw(json.loads(path.read_text()),x),info["params"])
        r=metrics(b.y,p)
        r.update(conditional_95=interval(b.y,p,b.ids),subgroups=subsets(b,p,lock["tasks"][t]))
        if t=="ictal":
            r["fixed_events"]=event_intervals(b,p[:,1],.5)
            r["calibration_events"]=event_intervals(b,p[:,1],info["cut"]["threshold"]) if info["cut"] else None
        result[t if s=="test" else "telemetry"]=r
        print(t,s,r["cm"])
    write(folder/"evaluation.json",dict(lock=hashed(file),results=result))


if __name__=="__main__":
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=["train","evaluate"])
    parser.add_argument("directory")
    args=parser.parse_args()
    (train if args.stage=="train" else evaluate)(private(args.directory))
