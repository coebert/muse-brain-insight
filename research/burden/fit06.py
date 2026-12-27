"""Fit the prospective research comparison and freeze all cohort-dependent decisions."""
import json
import sys
import os
import math
from pathlib import Path
import numpy as np
from sklearn.metrics import average_precision_score
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from ingest06 import HERE,private,prior,load,require,hashed,write,score,SPLITS,stamps
from features05 import LABELS
from fit05 import scale,scaled,raw,raw_score
from history_model import trees,calibrate,prob
from sequence04 import binary

METHODS=("tail","max","linear","boost")
# Exclude file-centred versions of variables from the two fitted classifiers.
BASE=len(LABELS)//2
NAMES=[prefix+name for prefix in ("median_","p10_","p90_","sd_") for name in LABELS[:BASE]]
ALPHA=.10


def rank_cut(z,alpha=ALPHA):
    """Strict exceedance. Ties cannot cause extra alerts. No assessment calibration."""
    a=np.asarray(z,float)
    require(a.ndim==1 and np.isfinite(a).all() and 0<alpha<1,"invalid normal calibration")
    k=math.ceil((len(a)+1)*(1-alpha))
    require(1<=k<=len(a),"insufficient controls to set threshold")
    return float(np.sort(a)[k-1])


def summary(x):
    require(x.ndim==2 and x.shape[1]==len(LABELS) and len(x)>=30 and np.isfinite(x).all(),"unusable")
    x=x[:,:BASE]
    return np.r_[np.median(x,0),np.quantile(x,.1,axis=0),np.quantile(x,.9,axis=0),
                 x.std(0,dtype=float)]


def inputs(records,earlier):
    clean=[r["X"][r["clean"]] for r in records]
    scores=score(earlier,np.concatenate(clean))
    cuts=np.cumsum([len(x) for x in clean])[:-1]
    p=np.split(scores,cuts)
    v=np.array([summary(x) for x in clean])
    tail=np.array([np.sort(a)[-math.ceil(.05*len(a)):].mean() for a in p])
    peak=np.array([a.max() for a in p])
    return dict(features=v,tail=tail,max=peak,epochs=p)


def predict(m,q):
    if m["kind"] in ("tail","max"):
        z=(q[m["kind"]]-m["mean"])/m["sd"]
    else:
        z=raw(m,q["features"])
    require(np.isfinite(z).all(),"nonfinite predictions")
    return z


def labels(rows):
    return np.array([r["abnormal"] for r in rows],dtype=int)


def fit(q,y,key):
    if key in ("tail","max"):
        # Training-free rank. Centre on selection-free normal fit data only for the calibration scale.
        v=q[key][y==0]
        require(v.std()>0,"degenerate summary")
        return dict(kind=key,mean=float(v.mean()),sd=float(v.std()))
    require(key in ("linear","boost"),"candidate")
    w=len(y)/(2*np.bincount(y)[y])
    s=scale(q["features"],w)
    x=scaled(q["features"],s)[0]
    if key=="linear":
        model=LogisticRegression(alpha=100.,max_iter=2000,tol=1e-7,random_state=2706)
        model.fit(x,y,sample_weight=w)
        params=dict(coef=model.coef_[0].tolist(),bias=float(model.intercept_[0]))
    else:
        model=HistGradientBoostingClassifier(learning_rate=.07,max_iter=70,max_leaf_nodes=5,
                       min_samples_leaf=8,l2_regularization=3,early_stopping=False,random_state=2706)
        model.fit(x,y,sample_weight=w)
        params=dict(trees=trees(model))
    require(np.allclose(raw_score(params,x),model.decision_function(x),atol=1e-9,rtol=0),"export")
    return dict(kind=key,scale=s,weights=params)


def choose(ap):
    require(set(ap)==set(METHODS) and np.isfinite(list(ap.values())).all(),"incomplete selection")
    return next(k for k in METHODS if ap[k]>=max(ap.values())-.01)


def identity(root):
    import fit05,history_model,extract,features05,sequence04,nmt04,routine04
    app=Path(os.environ.get("MG_APP_ROOT",HERE.parents[1]))
    return dict(inputs=stamps(root),development=hashed(root/"development.json"),
        files={Path(m.__file__).name:hashed(Path(m.__file__)) for m in
          (fit05,history_model,extract,features05,sequence04,nmt04,routine04)},fit=hashed(Path(__file__)),
        gate=hashed(app/"src/lib/eeg/harmonization.ts"))


def freeze(root):
    dest=private(root/"record")
    require(not (root/"assessment.json").exists() and not (dest/"lock.sha256").exists(),"locked study")
    base=prior(root)["any"]
    data=load(root,"development")
    groups=[[r for r in data if r["split"]==s] for s in SPLITS[:3]]
    a,b,c=[inputs(g,base) for g in groups]
    y,t,u=map(labels,groups)
    support={key:np.bincount(z,minlength=2).tolist() for key,z in zip(SPLITS,(y,t,u))}
    print(support,flush=True)
    require(min(np.bincount(y,minlength=2))>=30 and min(np.bincount(t,minlength=2))>=5
            and sum(u==0)>=40 and sum(u==1)>=5,"underpowered split")
    models={k:fit(a,y,k) for k in METHODS}
    ap={k:float(average_precision_score(t,predict(m,b))) for k,m in models.items()}
    selected=choose(ap)
    print("selection",ap,selected,flush=True)
    lock=dict(version="review-06",clinical_output="abstain",selected=selected,selection_ap=ap,
              support=support,inputs=identity(root),models={},features=NAMES,epoch_cut=base["cut"],alpha=ALPHA)
    for key,m in models.items():
        z=predict(m,c)
        m["cut"]=rank_cut(z[u==0])
        m["calibration"]=calibrate(binary(z),u)
        m["calibration_positive_rate"]=float(u.mean())
        path=dest/(key+".json")
        write(path,m)
        lock["models"][key]=hashed(path)
    write(dest/"lock.json",lock)
    (dest/"lock.sha256").write_text(hashed(dest/"lock.json")+"\n")
    print("frozen",hashed(dest/"lock.json"),flush=True)


def frozen(root):
    dest=root/"record"
    p=dest/"lock.json"
    require(hashed(p)==(dest/"lock.sha256").read_text().strip(),"lock digest")
    lock=json.loads(p.read_text())
    require(lock["inputs"]==identity(root) and lock["selected"]==choose(lock["selection_ap"])
            and lock["clinical_output"]=="abstain" and set(lock["models"])==set(METHODS),"changed lock")
    out={}
    for k in METHODS:
        q=dest/(k+".json")
        require(hashed(q)==lock["models"][k],"coefficient digest")
        out[k]=json.loads(q.read_text())
    return lock,out


def review(z,cut,p,epoch_cut):
    require(np.isfinite(z) and np.isfinite(cut) and np.isfinite(p).all() and
        0<epoch_cut<1 and np.min(p)>=0 and np.max(p)<=1,"invalid offline evidence")
    return (z>cut)&(p>=epoch_cut)


def clinical(*args,**kwargs):
    return dict(action="abstain",depth=None,awareness=None,confidence=None,
                reason="This study has no clinical or dosing output.")


if __name__=="__main__":
    os.umask(0o077)
    freeze(private(sys.argv[1]))
