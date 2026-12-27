"""Post hoc unsupervised warning. Calibration only. Never changes clinical abstention."""
import os,sys,json
from pathlib import Path
import numpy as np
import torch
from sklearn.covariance import LedoitWolf
from read08 import load,previous,write,private,require,hashed,BANDS,NAMES
from response08 import load_task
from fit08 import frozen
from reliability08 import probe
from evaluate07 import estimate


def split(rows):
    a,b=[],[]
    for label in BANDS:
        members=[r for r in rows if r["group"]==label]
        require(len(members)==20,"missing calibration nights")
        a.extend(members[:10])
        b.extend(members[10:])
    require(len({r["id"] for r in a+b})==60,"overlap")
    return a,b


def distance(x,w):
    require(np.isfinite(x).all() and x.ndim==2 and x.shape[1]==24,"invalid distance input")
    u=(x-w["centre"])/w["scale"]
    return ((u@np.asarray(w["precision"]))*u).sum(1)


def matrix(rows):
    return np.concatenate([r["wide"][r["ok"]] for r in rows])


def fit(rows):
    a,b=split(rows)
    x,y=matrix(a),matrix(b)
    c,s=x.mean(0),x.std(0)
    require((s>0).all(),"constant descriptor")
    estimator=LedoitWolf(assume_centered=True).fit((x-c)/s)
    w=dict(centre=c.tolist(),scale=s.tolist(),precision=estimator.precision_.tolist(),
           shrinkage=float(estimator.shrinkage_),counts=[len(x),len(y)])
    v=distance(y,w)
    w["cut"]=float(np.quantile(v,.95,method="higher"))
    require((v>w["cut"]).mean()<=.05 and w["cut"]>0,"warning criterion")
    return w


def run(root):
    torch.set_num_threads(2)
    doc=frozen(root)
    m,nets,_=previous(root)
    args=m["causal"],nets["causal"],doc["models"]["causal"]
    cfg=args[2]
    w=fit(load(root,"calibration"))
    scope=dict(clinical_use=False,clinical_output="abstain",post_hoc=True,lock=hashed(root/"model/lock.json"),
               analysis=hashed(Path(__file__)),plan=hashed(Path(__file__).with_name("SHIFT.md")))
    file=root/"model/distance.json"
    expected=scope|dict(warning=w,features=NAMES)
    if file.exists():
        require(json.loads(file.read_text())==expected,"warning already frozen")
    else:
        write(file,expected)
    data=scope|dict(inputs={k:hashed(root/(k+".json")) for k in ("assessment","responses")},warning=hashed(file))
    means={}
    for name,rows in [("sleep",load(root,"assessment")),("task",load_task(root)[0])]:
        totals=[]
        subset=[]
        for r in rows:
            x=r["wide"]
            ok=r["ok"].copy()
            if name=="task":
                ok&=r["counts"]>0
            if not ok.any():
                continue
            z=distance(x[ok],w)
            warn=z>w["cut"]
            p=probe(r,*args)[0][ok]
            called_sleep=p<=cfg["cut"]
            positive=(r["y"][ok]==0) if name=="sleep" else np.ones(len(p),bool)
            negative=(r["y"][ok]>0) if name=="sleep" else np.zeros(len(p),bool)
            if positive.any():
                subset.append(x[ok][positive].mean(0))
            miss=positive&called_sleep
            totals.append([len(z),warn.sum(),positive.sum(),(positive&warn).sum(),negative.sum(),(negative&warn).sum(),
                miss.sum(),(miss&warn).sum(),(miss&~warn&(p<=.10)).sum(),(positive&~called_sleep&warn).sum()])
        arr=np.array(totals)
        means[name]=np.mean(subset,axis=0)
        fields="total warnings positive positive_warn sleep sleep_warn missed missed_warn low_unflagged positive_hits_warn".split()
        data[name]=dict(zip(fields,arr.sum(0).tolist()))|dict(people=len(arr),people_warn=int((arr[:,1]>0).sum()),
            people_unflagged_miss=int((arr[:,6]>arr[:,7]).sum()),warning_rate=estimate(arr[:,1]/arr[:,0]),
            contributing_means=len(subset))
    v=(means["task"]-means["sleep"])/w["scale"]
    data["descriptive_shift"]=[dict(feature=NAMES[i],change=float(v[i])) for i in np.argsort(-abs(v))[:5]]
    print(data["sleep"],data["task"],data["descriptive_shift"])
    write(root/"shift.json",data)


if __name__=="__main__":
    os.umask(0o077)
    run(private(sys.argv[1]))
