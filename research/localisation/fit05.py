"""Fit NMT time and spatial models. Freeze before collecting assessment waveforms."""
import json
import os
import sys
from pathlib import Path
from zipfile import ZipFile
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from acquire05 import HERE,private,write,hashed,sha,PREVIOUS,SEED,LEADS
from features05 import load,LABELS,NAMES,SIDE
from nmt04 import raw_score
from history_model import trees,calibrate,prob
from sequence04 import binary

TASKS=("any","sharp","delta")
RULE={"any":1,"sharp":1,"delta":2}
SPLITS=("fit","selection","calibration")
FEATURES={"time":LABELS,"lead":[k+v for k in ("","z_","diff_","zdiff_") for v in NAMES]}


def usable(r,task):
    y=r["y"]
    if task=="extent":
        counts=np.array([int(j).bit_count() for j in r["tags"]])
        return r["clean"] & (((counts>0)&(counts<=4))|(counts==19)),(counts==19).astype(int)
    if task not in TASKS:
        raise ValueError("unsupported")
    keep=(y>=0) if task=="any" else ((y==0)|(y==RULE[task]))
    return r["clean"]&keep,(y>0).astype(int)


def join(rows,task,both=False):
    blocks=[]
    for r in rows:
        keep,y=usable(r,task)
        if keep.any() and (not both or np.unique(y[keep]).size==2):
            blocks.append((r["X"][keep],y[keep],np.full(keep.sum(),r["id"])))
    if not blocks:
        raise ValueError("no comparable recordings")
    return [np.concatenate(b) for b in zip(*blocks)]


def balanced(y,g):
    # Equal people. Equal mass per observed class inside each person.
    w=np.zeros(len(y))
    for k in np.unique(g):
        ids=g==k
        labels=np.unique(y[ids])
        for v in labels:
            mask=ids&(y==v)
            w[mask]=1/(len(labels)*mask.sum())
    return w/w.mean()


def scale(x,w):
    mean=np.average(x,axis=0,weights=w)
    sd=np.sqrt(np.average((x-mean)**2,axis=0,weights=w))
    return dict(centre=mean.tolist(),scale=np.where(sd<1e-6,1,sd).tolist())


def scaled(x,s):
    if x.ndim!=2 or x.shape[1]!=len(s["centre"]) or not np.isfinite(x).all():
        raise ValueError("invalid descriptors")
    z=(x-s["centre"])/s["scale"]
    return np.clip(z,-8,8),(np.abs(z)>6).mean(1)


def train(x,y,w,mode):
    norm=scale(x,w)
    v=scaled(x,norm)[0]
    if mode=="logistic":
        estimator=LogisticRegression(C=.03,max_iter=1500,tol=1e-7,random_state=SEED).fit(v,y,sample_weight=w)
        params=dict(coef=estimator.coef_[0].tolist(),bias=float(estimator.intercept_[0]))
    elif mode=="boost":
        estimator=HistGradientBoostingClassifier(learning_rate=.07,max_iter=80,max_leaf_nodes=9,
                  min_samples_leaf=40,l2_regularization=4,early_stopping=False,random_state=SEED).fit(v,y,sample_weight=w)
        params=dict(trees=trees(estimator))
    else:
        raise ValueError("unknown family")
    if not np.allclose(estimator.decision_function(v),raw_score(params,v),atol=1e-9,rtol=0):
        raise ValueError("coefficient export")
    return dict(scale=norm,weights=params,chosen=mode)


def raw(m,x):
    return raw_score(m["weights"],scaled(x,m["scale"])[0])


def score(m,x):
    return prob(binary(raw(m,x)),m["calibration"])[:,1]


def macro_ap(y,z,g):
    stats=[]
    for k in np.unique(g):
        ix=g==k
        if len(np.unique(y[ix]))>1:
            stats.append(average_precision_score(y[ix],z[ix]))
    return float(np.mean(stats)) if stats else None


def quantile(z,g):
    # 95% of unmarked mass, giving each contributing record equal weight.
    order=np.argsort(z)
    w=balanced(np.zeros(len(g),int),g)[order]
    return float(z[order][np.searchsorted(np.cumsum(w),w.sum()*.95)])


def calibrate_model(m,x,y,g):
    if len(np.unique(y))<2:
        raise ValueError("insufficient calibration")
    z=raw(m,x)
    m["calibration"]=calibrate(binary(z),y)
    p=score(m,x)
    m["cut"]=quantile(p[y==0],g[y==0]) if m["calibration"][0]>1e-8 else None
    return m


def support(y,g):
    return dict(windows=len(y),positive=int(y.sum()),people=len(np.unique(g)),
                mixed=sum(int(len(np.unique(y[g==i]))==2) for i in np.unique(g)))


def task_fit(groups,task):
    spatial=task=="extent"
    a,b,c=[join(rows,task,both=i==0 and not spatial) for i,rows in enumerate(groups)]
    x,y,g=a
    w=balanced(y,g)
    candidates={}
    selection={}
    for name in (["logistic"] if spatial else ["logistic","boost"]):
        m=train(x,y,w,name)
        candidates[name]=m
        selection[name]=macro_ap(b[1],raw(m,b[0]),b[2])
    name="logistic"
    if not spatial:
        if any(v is None for v in selection.values()):
            raise ValueError("unidentified contrast")
        if selection["boost"]>selection["logistic"]+.01:
            name="boost"
    m=calibrate_model(candidates[name],*c)
    if spatial:
        m["cut"]=.5
    m.update(selection=selection,support={k:support(q[1],q[2]) for k,q in zip(SPLITS,[a,b,c])})
    return m


def marked(tags):
    return (tags[:,None]>>np.arange(19)&1).astype(int)


def lead_fit(rows):
    xx=[]
    yy=[]
    ww=[]
    for r in rows:
        mask=r["sparse"]
        n=int(mask.sum())
        if not n:
            continue
        y=marked(r["tags"][mask])
        xx.append(r["lead"].reshape(n*19,-1))
        yy.append(y.ravel())
        pos=y.sum(1,keepdims=True)
        ww.append((np.where(y,1/pos,1/(19-pos))/n).ravel())
    w=np.concatenate(ww)
    m=train(np.concatenate(xx),np.concatenate(yy),w/w.mean(),"logistic")
    m.update(people=len(xx),windows=len(w)//19)
    return m


def previous(root):
    p=root/"previous.zip"
    if hashed(p)!=PREVIOUS:
        raise ValueError("archive mismatch")
    with ZipFile(p) as z:
        info=json.loads(z.read("nfreeze/lock.json"))["models"]["bounded_marked"]
        data=z.read("nfreeze/bounded_marked.json")
        if sha(data)!=info["sha256"] or info["chosen"]!="boost":
            raise ValueError("unexpected previous model")
        m=json.loads(data)
    return dict(scale=m["scale"],weights=m["weights"]["boost"],calibration=info["calibration"]["boost"])


def integrity(root):
    import routine04,extract
    files=[HERE/n for n in ("PLAN.md","acquire05.py","features05.py","fit05.py")]
    files.extend(Path(routine04.__file__).parent/n for n in ("routine04.py","nmt04.py","sequence04.py","records04.py"))
    files.extend(Path(extract.__file__).parent/n for n in ("extract.py","compat.mjs","scoring.py","history_model.py","learn.py","cohorts.py"))
    app=Path(os.environ.get("MG_APP_ROOT",HERE.parents[1]))
    files.append(app/"src/lib/eeg/harmonization.ts")
    return dict(files={p.name:hashed(p) for p in files},data={p:hashed(root/p) for p in
            ("development.json","derived/development.json","roster.json","previous.zip")})


def freeze(root):
    out=root/"model"
    if (out/"lock.sha256").exists() or (root/"assessment.json").exists():
        raise ValueError("use a fresh study directory")
    out.mkdir(exist_ok=True)
    rows=load(root,"development")
    groups=[[v for v in rows if v["split"]==k] for k in SPLITS]
    lock=dict(version="localisation-05",clinical_output="abstain",models={},inputs=integrity(root),
              features=FEATURES,leads=LEADS,rule="retrospective 2 s epochs, relative shape only")
    old=previous(root)
    cal=groups[2]
    x,y,g=join(cal,"any")
    p=score(old,np.concatenate([r["base"][usable(r,"any")[0]] for r in cal]))
    lock["old_cut"]=quantile(p[y==0],g[y==0])
    for task in (*TASKS,"extent","lead"):
        m=lead_fit(groups[0]) if task=="lead" else task_fit(groups,task)
        print(task,m["chosen"],m.get("selection"),m.get("calibration"),m.get("support",{}),flush=True)
        write(out/(task+".json"),m)
        lock["models"][task]=hashed(out/(task+".json"))
    write(out/"lock.json",lock)
    (out/"lock.sha256").write_text(hashed(out/"lock.json")+"\n")


def frozen(root):
    out=root/"model"
    p=out/"lock.json"
    if hashed(p)!=(out/"lock.sha256").read_text().strip():
        raise ValueError("lock changed")
    lock=json.loads(p.read_text())
    if lock["inputs"]!=integrity(root) or lock["clinical_output"]!="abstain":
        raise ValueError("incompatible study inputs")
    models={}
    for t,h in lock["models"].items():
        p=out/(t+".json")
        if hashed(p)!=h:
            raise ValueError("changed coefficients")
        models[t]=json.loads(p.read_text())
    models["old"]=previous(root)
    models["old"]["cut"]=lock["old_cut"]
    return models


if __name__=="__main__":
    os.umask(0o077)
    freeze(private(sys.argv[1]))
