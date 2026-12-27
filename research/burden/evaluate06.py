"""Record alarm burden, paired mark capture and quality attrition on the locked split."""
from collections import Counter
import json
import os
import sys
from pathlib import Path
import numpy as np
from scipy.stats import binomtest
from fit06 import (private,require,prior,write,hashed,frozen,load,labels,inputs,predict,
                   review,prob,binary,METHODS,scaled)
from scoring import metrics,interval
from stress05 import ci


def exact(n,total):
    if not total:
        return dict(count=0,n=0,rate=None,ci=None)
    band=binomtest(int(n),int(total)).proportion_ci(.95,method="exact")
    return dict(count=int(n),n=int(total),rate=float(n/total),ci=[float(band.low),float(band.high)])


def ratio(hits,den):
    h,d=np.asarray(hits,dtype=int),np.asarray(den,dtype=int)
    require(h.shape==d.shape and (h>=0).all() and (h<=d).all(),"nested counts")
    if not d.sum():
        return dict(count=0,n=0,rate=None,ci=None)
    w=np.random.default_rng(2706).multinomial(len(h),np.full(len(h),1/len(h)),size=2000)
    a,b=w@h,w@d
    good=b>0
    return dict(count=int(h.sum()),n=int(d.sum()),rate=float(h.sum()/d.sum()),
          ci=np.quantile(a[good]/b[good],[.025,.975]).tolist() if (d>0).sum()>=2 else None)


def audit(root,stage):
    data=json.loads((root/(stage+".json")).read_text())["records"]
    out={}
    for key in set(v["row"]["split"] for v in data):
        out[key]={}
        for name in ("normal","abnormal"):
            group=[v for v in data if v["row"]["split"]==key and v["row"]["abnormal"]==(name=="abnormal")]
            ok=[v for v in group if "reject" not in v]
            out[key][name]=dict(assigned=len(group),accepted=len(ok),
                    reasons=dict(Counter(v["reject"] for v in group if "reject" in v)),
                    windows=sum(v["windows"] for v in ok),clean=sum(v["clean"] for v in ok))
    return out


def mark_capture(rows,flags,baseline,target):
    n=[]
    hits=[]
    old=[]
    unmarked=[]
    unmarked_flags=[]
    eligible=[]
    qr=[]
    confirmed=[]
    usable=[]
    row_hits=[]
    for r,p,b in zip(rows,flags,baseline,strict=True):
        if not r["abnormal"] or not (r["y"]>0).any():
            continue
        y=r["y"]
        a=(y>0) if target==0 else (y==target)
        keep=r["clean"]
        t=a[keep]
        require(len(t)==len(p)==len(b) and not np.any(p&~b),"unpaired")
        n.append(int(t.sum()))
        hits.append(int(p[t].sum()))
        old.append(int(b[t].sum()))
        eligible.append(int(a.sum()))
        qr.append(int((a&~keep).sum()))
        unmarked.append(int((y[keep]==0).sum()))
        unmarked_flags.append(int(p[y[keep]==0].sum()))
        track=np.zeros(len(y),bool)
        track[keep]=p
        tags=[ix for k,ix in r["hits"] if (target==0 or target==k) and ix]
        confirmed.append(len(tags))
        usable.append(sum(int(keep[ix].any()) for ix in tags))
        row_hits.append(sum(int(track[ix].any()) for ix in tags))
    pos=np.array(n)>0
    before=np.array(old)>0
    found=np.array(hits)>0
    return dict(clean_capture=ratio(hits,n),record_capture=exact(found.sum(),pos.sum()),
          pre_quality_capture=ratio(hits,eligible),marked_rejected=sum(qr),
          retained=ratio(hits,old),retained_people=exact(found.sum(),before.sum()),
          unmarked_flags=ratio(unmarked_flags,unmarked),precision=ratio(hits,np.array(hits)+unmarked_flags),
          rows_captured=ratio(row_hits,usable),rows_with_timing=sum(confirmed))


def workload(rows,flags):
    y=labels(rows)
    reviewed=np.array([p.any() for p in flags])
    v=dict(normal=exact(reviewed[y==0].sum(),(y==0).sum()),
           abnormal=exact(reviewed[y==1].sum(),(y==1).sum()))
    for label,num in [("normal",0),("abnormal",1)]:
        selected=[p for p,k in zip(flags,y) if k==num]
        hits=[int(np.sum(p)) for p in selected]
        times=[len(p) for p in selected]
        # Invalid time always breaks a contiguous review interval.
        episodes=0
        for r,p in zip(rows,flags):
            if r["abnormal"]!=num:
                continue
            a=np.zeros(len(r["clean"]),bool)
            a[r["clean"]]=p
            episodes+=int(np.count_nonzero(a&~np.r_[False,a[:-1]]))
        v[label+"_burden"]=dict(windows=ratio(hits,times),per_person=ci([a/b for a,b in zip(hits,times)]),
            sequences=episodes,sequences_per_clean_hour=episodes*1800/sum(times),
            flagged_minutes=sum(hits)/30,per_file_quantiles=np.quantile(hits,[0,.25,.5,.75,1.]).tolist())
    return v


def actions(rows,flags,baseline):
    return dict(files=workload(rows,flags),time={name:mark_capture(rows,flags,baseline,k)
           for k,name in enumerate(("any","sharp","delta"))})


def targets(record,cal_n):
    f,t=record["files"],record["time"]["any"]
    return dict(adequate_support=f["normal"]["n"]>=80 and f["abnormal"]["n"]>=20 and cal_n>=40,
                normal_file_limit=f["normal"]["rate"]<=.10,
                retains_marked_windows=(t["retained"]["rate"] or 0)>=.80,
                retains_people=(t["retained_people"]["rate"] or 0)>=.80)


def evaluate(root):
    lock,models=frozen(root)
    rows=load(root,"assessment")
    y=labels(rows)
    q=inputs(rows,prior(root)["any"])
    old=[a>=lock["epoch_cut"] for a in q["epochs"]]
    out=dict(model=hashed(root/"record/lock.json"),assessment=hashed(root/"assessment.json"),
            code=hashed(Path(__file__)),clinical_output="abstain",chosen=lock["selected"],
            selection=lock["selection_ap"],coverage=audit(root,"development")|audit(root,"assessment"),
            old=actions(rows,old,old),methods={})
    a=out["old"]["time"]["any"]
    require((a["clean_capture"]["count"],a["clean_capture"]["n"],a["unmarked_flags"]["count"],
          a["unmarked_flags"]["n"])==(477,1473,681,12237),"failed study 05 reproduction")
    for k,m in models.items():
        rank=predict(m,q)
        p=prob(binary(rank),m["calibration"])
        after=[review(s,m["cut"],e,lock["epoch_cut"]) for s,e in zip(rank,q["epochs"],strict=True)]
        r=actions(rows,after,old)
        r.update(cut=m["cut"],pooled=metrics(y,p),interval=interval(y,p,np.arange(len(y))),
                 accepted_by_threshold=int((rank>m["cut"]).sum()),
                 extreme=int((scaled(q["features"],m["scale"])[1]>.1).sum()) if "scale" in m else None)
        require(all(not (a&~b).any() for a,b in zip(after,old)),"additional alerts")
        delta=np.array([int(a.any())-int(b.any()) for a,b in zip(after,old)])
        r["paired_change_in_normal_flags"]=ci(delta[y==0])
        out["methods"][k]=r
        print(k, r["files"]["normal"],r["time"]["any"]["retained"],r["time"]["any"]["retained_people"],flush=True)
    chosen=out["methods"][out["chosen"]]
    out["checks"]=targets(chosen,lock["support"]["calibration"][0])
    out["point_targets_met"]=all(out["checks"].values())
    write(root/"primary.json",out)
    print(out["chosen"],out["checks"],flush=True)


if __name__=="__main__":
    os.umask(0o077)
    evaluate(private(sys.argv[1]))
