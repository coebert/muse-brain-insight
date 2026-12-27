"""Separate retrospective study on NMT-Events. Analysis-only recordings, no diagnosis."""
from collections import Counter
from pathlib import Path
import sys
import json
import numpy as np
from records04 import private,write,sha,ledgers,pin
from routine04 import inventory,CENTRAL,SPLITS,LEADS,labels,clock,mapped
from sequence04 import SEED,binary,metrics,calibrate,prob,trees,raw,hashed
from scoring import interval
from sklearn.metrics import average_precision_score
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier

STUDIES=("record","marked","shape","bounded_marked","bounded_shape")
HERE=Path(__file__).resolve().parent


def integrity(root):
    from extract import HERE as general
    import os
    app=Path(os.environ.get("MG_APP_ROOT",HERE.parents[1]))
    return dict(source=CENTRAL,plan=hashed(root/"planN.json"),development=hashed(root/"Ndevelopment.json"),
                code={n:hashed(HERE/n) for n in ["routine04.py","nmt04.py","ROUTINE.md","sequence04.py","records04.py"]},
                general={n:hashed(general/n) for n in ["cohorts.py","extract.py","compat.mjs","scoring.py","history_model.py"]},
                harmonization=hashed(app/"src/lib/eeg/harmonization.ts"))


def read(root,stage):
    if hashed(root/"planN.json")!="a0556cd6ea1147f59051ab1e2ac2d4d5ff32df1b6a43e54c0d1224fe588115da":
        raise ValueError("NMT roster mismatch")
    plan=json.loads((root/"planN.json").read_text())
    part=[v for v in plan if (v["split"]=="test")==(stage=="test")]
    data=json.loads((root/("N"+stage+".json")).read_text())
    accepted=[v for v in data["records"] if "rejected" not in v]
    if (data["reader"]!=pin() or data["harmonization"]!=ledgers(accepted)
            or [v["row"] for v in data["records"]]!=part):
        raise ValueError("NMT source or split changed")
    if len(set(v["id"] for v in plan))!=226 or len(plan)!=226:
        raise ValueError("invalid NMT participants")
    source=hashed(HERE/"routine04.py")
    for v in data["records"]:
        if v["token"]!=sha(json.dumps([pin(),source,v["row"],CENTRAL],sort_keys=True).encode()):
            raise ValueError("NMT extraction mismatch")
    return data["records"]


def validate(rows):
    for k in ("digest","signal"):
        digests=[v[k] for v in rows if k in v]
        if len(set(digests))!=len(digests):
            raise ValueError("duplicated EEG")


def bounds(s):
    """Union bounds for abbreviated decimal seconds and unpadded millisecond integers."""
    fields=s.split(":")
    if len(fields)==3 or (len(fields)==4 and len(fields[3])==3):
        value=clock(s)
        return value,value
    if len(fields)!=4 or len(fields[3]) not in (1,2) or not fields[3].isdigit():
        raise ValueError("time format")
    left=clock(":".join(fields[:3]+[fields[3].zfill(3)]))
    right=clock(":".join(fields[:3]+[fields[3].ljust(3,"0")]))
    return left,right


def conservative(rows,n):
    """Minimise overlap for inclusion, maximise overlap to exclude uncertain neighbours."""
    unknown=np.full(n,-1)
    if not rows or not rows[0]["File Start"] or sum(bool(r["File Start"]) for r in rows)!=1:
        return unknown
    t=np.arange(n)*2000
    possible=np.zeros((3,n),bool)
    certain=np.zeros((3,n),bool)
    try:
        a0,a1=bounds(rows[0]["File Start"])
        for r in rows:
            l,h=bounds(r["Start time"])
            p,q=bounds(r["End time"])
            start_lo,start_hi=l-a1,h-a0
            end_lo,end_hi=p-a1,q-a0
            if start_lo<0 or end_hi>n*2000+1999 or end_hi<=start_lo:
                return unknown
            cls=max(0,mapped(r))
            possible[cls]|=np.minimum(t+2000,end_hi)>np.maximum(t,start_lo)
            certain[cls]|=np.minimum(t+2000,end_lo)-np.maximum(t,start_hi)>=500
    except ValueError:
        return unknown
    out=unknown.copy()
    out[possible.sum(0)==0]=0
    for k in (1,2):
        out[certain[k] & (possible.sum(0)==1)]=k
    return out


def intervals(root,rows):
    # Keep only interval arrays in temporary memory. Pin the CSV roster and annotation bytes.
    plan,_,_,ann,_=inventory()
    if [plan[i] for i in sorted(plan)]!=json.loads((root/"planN.json").read_text()):
        raise ValueError("annotation hash mismatch")
    return {v["row"]["id"]:conservative(ann[v["row"]["id"]],v["windows"])
            for v in rows if v["row"]["abnormal"] and "rejected" not in v}


def aggregate(root,rows,part,robust):
    out={k:[] for k in STUDIES}
    quality=Counter()
    coverage=Counter()
    annotation=Counter()
    shifts={"marked":[],"bounded_marked":[]}
    checks=[]
    for v in rows:
        r=v["row"]
        if r["split"]!=part:
            continue
        uid=r["id"]
        if "rejected" in v:
            quality[v["rejected"]]+=1
            continue
        path=root/"ratio_features"/f"{uid}.npz"
        if hashed(path)!=v["hash"]:
            raise ValueError("NMT feature hash")
        with np.load(path,allow_pickle=False) as f:
            x=f["X"]
            ok=f["clean"]
            labels=f["y"]
        if (x.shape!=(len(ok),66) or not np.array_equal(np.isfinite(x).all(1),ok) or
              len(labels)!=len(x) or int(ok.sum())!=v["clean"] or len(x)!=v["windows"]):
            raise ValueError("NMT shape")
        coverage.update(records=1,windows=len(x),usable=int(ok.sum()),abnormal=r["abnormal"])
        # Every record contributes one observation with the same weight.
        signal=x[ok]
        summary=np.r_[np.median(signal,axis=0),np.quantile(signal,.9,axis=0),
                      np.quantile(signal,.1,axis=0),signal.std(0)]
        out["record"].append((uid,summary[None],np.array([r["abnormal"]])))
        checks.append((int(ok.sum()),len(x),r["abnormal"]))
        annotation[v["timing"]]+=1
        if v["clock_match"] is not None:
            coverage["clock_agree"]+=int(v["clock_match"])
        if not r["abnormal"]:
            continue
        coverage["csv_annotations"]+=v["spans"]
        for prefix,reference in (("",labels),("bounded_",robust[uid])):
            if not np.any(reference>0):
                continue
            for k,mask in (("marked",ok&(reference>=0)),("shape",ok&(reference>0))):
                if not mask.any():
                    continue
                y=(reference[mask]>0).astype(int) if k=="marked" else (reference[mask]==1).astype(int)
                out[prefix+k].append((uid,x[mask],y))
                if k=="marked":
                    shifts[prefix+k].append(np.roll(y,len(y)//2))
    details=dict(accounting=dict(coverage),rejected=dict(quality),annotation_files=dict(annotation))
    features={}
    for k,units in out.items():
        if not units:
            continue
        X=np.concatenate([v[1] for v in units])
        y=np.concatenate([v[2] for v in units])
        ids=np.concatenate([np.repeat(v[0],len(v[2])) for v in units])
        features[k]=(X,y,ids)
        details[k]=dict(people=len(units),classes=np.bincount(y,minlength=2).tolist(),
                        people_per_class=[len(set(ids[y==j])) for j in (0,1)])
    return features,details,{k:np.concatenate(a) for k,a in shifts.items() if a},np.array(checks)


def raw_score(model,x):
    if "trees" in model:
        return raw(model["trees"],x)[:,1]
    return x@np.asarray(model["coef"])+model["bias"]


def design(data,scale):
    x,y,ids=data
    z=(x-np.asarray(scale["centre"]))/np.asarray(scale["scale"])
    return np.clip(z,-8,8),y,ids,(np.abs(z)>6).mean(1)


def comparable(part):
    return part is not None and len(set(part[1]))==2 and all(len(set(part[2][part[1]==k]))>=2 for k in (0,1))


def models(data,choice,calibration):
    x,y,ids=data
    scale=dict(centre=x.mean(0,dtype=np.float64).tolist(),scale=x.std(0,dtype=np.float64).clip(min=1e-5).tolist())
    x,y,ids,_=design(data,scale)
    sx,sy,_,_=design(choice,scale)
    cx,cy,_,_=design(calibration,scale)
    # Equal participant total weight before class weighting.
    inv,counts=np.unique(ids,return_inverse=True,return_counts=True)[1:]
    weight=1/counts[inv]
    weight/=np.sqrt(np.bincount(y,weights=weight)[y])
    weight/=weight.mean()
    logit=LogisticRegression(C=.04,max_iter=1500,random_state=SEED).fit(x,y,sample_weight=weight)
    if logit.n_iter_.max()>=1500:
        raise ValueError("NMT optimisation")
    boost=HistGradientBoostingClassifier(max_iter=70,max_leaf_nodes=8,max_bins=64,min_samples_leaf=8,
          learning_rate=.06,l2_regularization=2.,early_stopping=False,random_state=SEED).fit(x,y,sample_weight=weight)
    weights={"logistic":dict(coef=logit.coef_[0].tolist(),bias=float(logit.intercept_[0])),
             "boost":dict(trees=trees(boost))}
    ap={}
    for name,w in weights.items():
        logits=raw_score(w,sx)
        if not np.allclose(logits,(logit if name=="logistic" else boost).decision_function(sx),atol=1e-8):
            raise ValueError("model round trip")
        ap[name]=float(average_precision_score(sy,logits))
    chosen="logistic" if ap["logistic"]>=ap["boost"]-.01 else "boost"
    params={name:calibrate(binary(raw_score(w,cx)),cy) for name,w in weights.items()}
    return dict(scale=scale,weights=weights),dict(chosen=chosen,selection_ap=ap,calibration=params)


def train(root):
    frozen=root/"nfreeze"
    rows=read(root,"development")
    validate(rows)
    lock=dict(inputs=integrity(root),version="nmt-events-04",clinical_output="abstain",
              models={},samples={},arm="amplitude-unverified")
    datasets=[]
    robust=intervals(root,rows)
    for part in SPLITS[:3]:
        data,info,_,_=aggregate(root,rows,part,robust)
        datasets.append(data)
        lock["samples"][part]=info
        print(part,info,flush=True)
    frozen.mkdir(exist_ok=False)
    for task in STUDIES:
        d=[a.get(task) for a in datasets]
        if not all(comparable(v) for v in d):
            lock["models"][task]={"withheld":"fewer than two supporting participants in either class in development"}
            continue
        weights,stats=models(*d)
        file=frozen/(task+".json")
        write(file,weights)
        lock["models"][task]=dict(sha256=hashed(file),**stats)
        print(task,stats["chosen"],stats["selection_ap"],flush=True)
    write(frozen/"lock.json",lock)
    digest=hashed(frozen/"lock.json")
    (frozen/"lock.sha256").write_text(digest+"\n")
    print("locked",digest,flush=True)


def verify(root):
    folder=root/"nfreeze"
    digest=hashed(folder/"lock.json")
    lock=json.loads((folder/"lock.json").read_text())
    if (digest!=(folder/"lock.sha256").read_text().strip() or integrity(root)!=lock["inputs"]
        or lock["clinical_output"]!="abstain"):
        raise ValueError("changed NMT model inputs")
    for task,entry in lock["models"].items():
        if "sha256" in entry and hashed(folder/(task+".json"))!=entry["sha256"]:
            raise ValueError("changed NMT weights")
    return lock,digest


def evaluate(root):
    lock,digest=verify(root)
    test=read(root,"test")
    validate(read(root,"development")+test)
    d,info,shift,checks=aggregate(root,test,"test",intervals(root,test))
    print("test",info,flush=True)
    report=dict(lock=digest,assessment=hashed(root/"Ntest.json"),clinical_output="abstain",
                sample=info,results={})
    for task,entry in lock["models"].items():
        if "withheld" in entry or not comparable(d.get(task)):
            report["results"][task]={"withheld":entry.get("withheld","insufficient test participants")}
            continue
        weights=json.loads((root/"nfreeze"/(task+".json")).read_text())
        X,y,subjects,ood=design(d[task],weights["scale"])
        result={"chosen":entry["chosen"]}
        for name,w in weights["weights"].items():
            p=prob(binary(raw_score(w,X)),entry["calibration"][name])
            result[name]=metrics(y,p)
            if name!=entry["chosen"]:
                continue
            result["cluster_ci"]=interval(y,p,subjects)
            screen=(p.max(1)<.65)|(ood>.05)
            result["screen"]=dict(abstentions=int(screen.sum()),fraction=float(screen.mean()),
                                  retained=metrics(y[~screen],p[~screen]))
            if task.endswith("marked"):
                result["rotated_labels"]=metrics(shift[task],p)
            if task=="record":
                # Diagnostics only. Length and quality never enter the classifiers.
                result["validity_control"]={}
                for key,x in (("clean_fraction",checks[:,0]/checks[:,1]),("duration",checks[:,1]/checks[:,1].max())):
                    result["validity_control"][key]=metrics(y,np.column_stack([1-x,x]))["auroc"]
            if task!="record":
                valid=[i for i in set(subjects) if len(set(y[subjects==i]))==2]
                auc=[metrics(y[subjects==i],p[subjects==i])["auroc"] for i in valid]
                result["within_record"]=dict(people=len(auc),mean_auroc=float(np.mean(auc)) if auc else None)
        report["results"][task]=result
        value=result[result["chosen"]]
        print(task,value["cm"],value["auroc"],value["ap"],flush=True)
    write(root/"routine-results.json",report)


if __name__=="__main__":
    {"train":train,"evaluate":evaluate}[sys.argv[1]](private(Path(sys.argv[2])))
