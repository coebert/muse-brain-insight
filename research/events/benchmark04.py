"""Locked CHB-MIT comparison. Aggregate reports only, no clinical decisions."""
from pathlib import Path
import sys
import json
import numpy as np
import torch
from records04 import check,private,write
from sequence04 import (CANDIDATES,verified,predict,prior,binary,Batch,disjoint,
                        prob,hashed,metrics,events,SEED)
from scoring import interval
from report import event_intervals


def at(b,p,cut):
    if cut is None:
        return None
    v=event_intervals(b,p,float(cut))
    seconds=0
    delays=[]
    misses={"all_rejected":0,"some_rejected":0,"fully_observed":0}
    per=[]
    for t,s,spans in b.tracks(p):
        out=events([(t,s,spans)],cut)
        per.append([out["events"],out["hits"],out["false_starts"],out["background_hours"]])
        seen=np.isfinite(s)
        seconds+=4*int(seen.sum())
        active=seen & (s>=cut)
        confirmed=active & np.r_[False,active[:-1]]
        starts=t[confirmed & ~np.r_[False,confirmed[:-1]]]+4
        starts=starts[starts<t[-1]+4]
        for a,end in spans:
            within=np.maximum(0,np.minimum(t+4,end)-np.maximum(t,a))
            observed=int(within[seen].sum())
            seconds-=observed
            when=starts[(starts>=a)&(starts<end)]
            if len(when):
                delays.append(int(when[0]-a))
            else:
                key="all_rejected" if observed==0 else "some_rejected" if observed<end-a else "fully_observed"
                misses[key]+=1
    if sum(misses.values())+v["hits"]!=v["events"] or len(delays)!=v["hits"]:
        raise ValueError("event accounting")
    v.update(usable_background_hours=seconds/3600,
             false_per_usable_hour=v["false_starts"]*3600/seconds if seconds else None,
             misses=misses,delay_quartiles_s=np.quantile(delays,[.25,.5,.75]).tolist() if delays else None)
    return v


def cross(b,old,new):
    # Count people, not windows. Keep correlation in the paired resample.
    stats=[]
    for case in sorted(set(b.people)):
        result=[]
        for p,cut in (old,new):
            rows=[track for track,k in zip(b.tracks(p),b.people,strict=True) if k==case]
            s=events(rows,cut)
            result.append([s["events"],s["hits"],s["false_starts"],s["background_hours"]])
        a,c=result
        stats.append([a[0],a[1],c[1],a[2],c[2],a[3]])
    rng=np.random.default_rng(SEED)
    w=rng.multinomial(len(stats),np.ones(len(stats))/len(stats),size=5000)
    n,h0,h1,f0,f1,t=(w@np.array(stats)).T
    def ci(x,y):
        return np.quantile(x[y>0]/y[y>0],[.025,.975]).tolist() if (y>0).any() else None
    g=np.array(stats)
    return dict(detection_delta_ci=ci(h1-h0,n),false_rate_delta_ci=ci(f1-f0,t),
                more_hits_people=int((g[:,2]>g[:,1]).sum()),fewer_hits_people=int((g[:,2]<g[:,1]).sum()),
                more_false_starts_people=int((g[:,4]>g[:,3]).sum()),fewer_false_starts_people=int((g[:,4]<g[:,3]).sum()))


def evaluate(b,folder,lock,scores,shift):
    selected=lock["selected"]
    out=dict(sample=b.info,models={})
    for k,p in scores.items():
        info=lock["parameters"].get(k,{})
        value=metrics(b.y,p)
        value["half"]=at(b,p[:,1],.5)
        for name in ("primary","strict"):
            val=info.get(name)
            value[name]=at(b,p[:,1],val["threshold"] if val else None)
        if k=="history03":
            value["original"]=at(b,p[:,1],.46)
        if k in ("history03",selected):
            value["cluster_ci"]=interval(b.y,p,b.ids)
        out["models"][k]=value
    params=lock["parameters"][selected]
    primary=params["primary"]
    if primary is not None:
        q=scores[selected]
        cut=primary["threshold"]
        out["paired"]=cross(b,(scores["history03"][:,1],.46),(q[:,1],cut))
        # An additional uncertainty screen, never a parameter of the primary endpoint.
        excluded=shift | (q.max(1)<.65)
        out["screen"]=dict(excluded=int(excluded.sum()),fraction=float(excluded.mean()),
            feature_shift=int(shift.sum()),total_with_qc=1-float((~excluded).sum())/b.info["windows"],
            after=at(b,np.where(excluded,np.nan,q[:,1]),cut))
    return out


def run(root):
    torch.set_num_threads(2)
    lock,digest=verified(root)
    folder=root/"frozen04"
    dev=check(root,"development")
    test=check(root,"assessment")
    disjoint(dev+test)
    info=dict(lock=digest,assessment=hashed(root/"assessment.json"),clinical_output="abstain",
              awake_paralysis=None,chosen=lock["selected"],subsets={})
    for group,rows in [("all",test),("previous",[r for r in test if r["row"]["previous"]]),
                       ("additional",[r for r in test if not r["row"]["previous"]])]:
        b=Batch(root,rows,"ictal","test")
        z,d=predict(folder,b)
        scores={k:prob(binary(v),lock["parameters"][k]["calibration"]) for k,v in z.items()}
        scores.update(prior(root,b))
        result=evaluate(b,folder,lock,scores,d[2])
        result["sample"]["events_in_rejected_files"]=sum(len(r["row"]["events"]) for r in rows if "rejected" in r)
        if group=="previous":
            v=result["models"]["history03"]["original"]
            if (v["events"],v["hits"],v["false_starts"],b.info["eligible"])!=(14,7,2,14501):
                raise ValueError("cannot reproduce events-03")
        info["subsets"][group]=result
        print(group,b.info,flush=True)
        for k in ("history03",lock["selected"]):
            row=result["models"][k]
            print(k,[(n,(r["hits"],r["events"],r["false_starts"]) if (r:=row.get(n)) else None)
                    for n in ("half","primary","strict","original")],flush=True)
        del b,z,d,scores
    write(root/"results04.json",info)


if __name__=="__main__":
    run(private(Path(sys.argv[1])))
