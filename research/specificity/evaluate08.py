"""Paired assessment and separate response-only challenge. No fit or threshold selection."""
import json,os,sys
from pathlib import Path
import numpy as np
import torch
from read08 import previous,load,private,write,hashed,require,BANDS,ALL
from fit08 import frozen,scores_at,predict_logits
from fit07 import scaled
from evaluate07 import action,audit,calibration_bins,masks,estimate
from boundary07 import partial
from scoring import metrics
from response08 import GROUPS,load_task

DRAWS=5000


def weights(groups,seed=2808):
    rng=np.random.default_rng(seed)
    g=np.array(groups)
    w=np.zeros((DRAWS,len(g)),int)
    for k in sorted(set(groups)):
        j=np.where(g==k)[0]
        w[:,j]=rng.multinomial(len(j),np.ones(len(j))/len(j),size=DRAWS)
    return w


def ci(x):
    require(np.isfinite(x).all(),"invalid resamples")
    return np.quantile(x,[.025,.975]).tolist()


def describe(x,v):
    return dict(mean=float(x),ci=ci(v))


def decisions(pred,cut):
    return [np.isfinite(p)&(p>cut) for p in pred]


def age_profile(rows,d):
    values={k:{g:[] for g in BANDS} for k in ("wake","sustained","low","high","qc_loss","specificity")}
    for r,flag in zip(rows,d,strict=True):
        y,ok,g=r["y"],r["ok"],r["group"]
        w=(y==0)&ok
        stable=w&(np.convolve(w.astype(int),np.ones(5,int),mode="same")==5)
        for label,mask in [("wake",w),("sustained",stable)]:
            if mask.sum()>=20:
                values[label][g].append(flag[mask].mean())
        m=masks(r,"W")
        if m is not None:
            for k,idx in zip(("low","high"),m):
                values[k][g].append(flag[idx].mean())
        if (ok&(y>0)).any():
            values["specificity"][g].append(1-flag[ok&(y>0)].mean())
        values["qc_loss"][g].append(1-ok.mean())
    res={}
    for k,a in values.items():
        out={g:estimate(v) for g,v in a.items()}
        old,young=np.array(a[BANDS[-1]]),np.array(a[BANDS[0]])
        out["older_minus_younger"]=None
        if min(len(old),len(young))>1:
            v=weights(["o"]*len(old)+["y"]*len(young),3928)
            point=old.mean()-young.mean()
            out["older_minus_younger"]=describe(point,(v[:,:len(old)]@old)/len(old)-(v[:,len(old):]@young)/len(young))
        res[k]=out
    return res


def summary(rows,pred,rule):
    y=np.concatenate([r["y"] for r in rows])
    q=np.concatenate([r["ok"] for r in rows])&(y>=0)
    truth=(y[q]==0).astype(int)
    score=np.concatenate(pred)[q]
    point,_=action(rows,pred,rule["cut"],True)
    measures=metrics(truth,np.c_[1-score,score])
    point["calibration"]=calibration_bins(truth,score)
    point["discrimination"]={k:measures[k] for k in ["auroc","ap","ece","brier","positive_fraction"]}
    d=decisions(pred,rule["cut"])
    point["equal_night"]=age_profile(rows,d)
    # Reuse precomputed tie-adjusted Mann-Whitney pair counts for whole-night bootstrap.
    pair=[(p[r["ok"]&(r["y"]==0)],np.sort(p[r["ok"]&(r["y"]>0)])) for r,p in zip(rows,pred)]
    w=weights([r["group"] for r in rows])
    counts=np.array([[len(a),len(b),np.square(1-a).sum()+np.square(b).sum()] for a,b in pair])
    pos,neg,sse=(w@counts).T
    v=np.array([[.5*sum(b.searchsorted(a,side=t).sum() for t in ("left","right")) for _,b in pair] for a,_ in pair])
    require(abs(v.sum()/np.prod(counts.sum(0)[:2])-measures["auroc"])<1e-8,"rank mismatch")
    point["ci"].update(auroc=ci(((w@v)*w).sum(1)/(pos*neg)),brier=ci(sse/(pos+neg)))
    return point,d


def compare(rows,a,b,da,db):
    stats=[]
    groups=[]
    spec=[]
    for r,p,q,d,e in zip(rows,a,b,da,db,strict=True):
        sleep=r["ok"]&(r["y"]>0)
        spec.append([int(sleep.sum()),int((~d&sleep).sum()),int((~e&sleep).sum()),
                     int((d&~e&sleep).sum()),int((~d&e&sleep).sum())])
        idx=masks(r,"W")
        if idx is None or not sleep.any():
            continue
        low=idx[0]
        ix=np.r_[low,np.flatnonzero(sleep)]
        truth=~sleep[ix]
        stats.append([partial(truth,p[ix]),partial(truth,q[ix]),d[low].mean(),e[low].mean(),
                     (~d[low]&e[low]).sum(),(d[low]&~e[low]).sum(),len(low)])
        groups.append(r["group"])
    x=np.array(spec)
    def specificity(c):
        return (c[...,2]-c[...,1])/c[...,0]
    w=weights([r["group"] for r in rows])
    result=dict(n=len(stats),bands={g:groups.count(g) for g in BANDS},
        sleep=describe(specificity(x.sum(0)),specificity(w@x)),sleep_corrected=int(x[:,3].sum()),sleep_lost=int(x[:,4].sum()))
    if len(stats)<2:
        return result|dict(passed=False,checks={"support":False})
    a,b,c,d,g,l,n=np.array(stats).T
    w=weights(groups)
    def paired(v,u):
        return dict(reference=float(v.mean()),candidate=float(u.mean()),**describe((u-v).mean(),(w@(u-v))/len(u)))
    result.update(partial=paired(a,b),low=paired(c,d),gained=int(g.sum()),lost=int(l.sum()),epochs=int(n.sum()))
    tests=dict(support=len(stats)>=75 and min(result["bands"].values())>=20,
         ranking=result["partial"]["ci"][0]>0,low_recall=result["low"]["ci"][0]>0,
         sleep_specificity=result["sleep"]["ci"][0]>-.01)
    return result|dict(checks=tests,passed=all(tests.values()))


def us(root,doc,m,nets):
    main=load(root,"assessment")
    zs=predict_logits(main,m,nets)
    models=doc["models"]
    out={}
    for edge in (False,True):
        rows=load(root,"assessment",True) if edge else main
        require(all(a["id"]==b["id"] and np.array_equal(a["ok"],b["ok"]) and
                    np.array_equal(a["wide"],b["wide"],equal_nan=True) for a,b in zip(rows,main,strict=True)),"unpaired EEG")
        counts=audit(root,"assessment",rows)
        counts["extreme"]=sum(int((scaled(r["wide"][r["ok"]],m["reference"]["scale"])[1]>.10).sum()) for r in rows)
        results={}
        for k in ALL:
            configs={"new":models[k]}
            if "previous" in models[k]:
                configs["prior"]=models[k]["previous"]
            for label,cfg in configs.items():
                p=[scores_at(z[k],cfg) for z in zs]
                a,d=summary(rows,p,cfg)
                results.setdefault(k,{})[label]=a
                if label=="new":
                    if k=="reference":
                        rp,rd=p,d
                    else:
                        results[k]["change"]=compare(rows,rp,p,rd,d)
        outlabel="edge" if edge else "strict"
        out[outlabel]=dict(counts=counts,results=results)
        print(outlabel,results["causal"]["change"],flush=True)
    out["criteria_met"]=all(out[t]["results"]["causal"]["change"]["passed"] for t in ("strict","edge"))
    return out


def series(r,mode):
    if mode=="before":
        # Insert explicit quality gaps so no non-contiguous history can survive.
        n=len(r["pre"])
        x=np.zeros((2*n,24))
        ok=np.zeros(2*n,bool)
        x[::2],ok[::2]=r["pre"],r["pok"]
        return dict(wide=x,ok=ok),np.arange(0,2*n,2)
    return dict(wide=r["wide"],ok=r["ok"]),np.where(r["counts"]>=(2 if mode=="multiple" else 1))[0]


def task_counts(rows):
    out=dict(n=len(rows),intervals=sum(v[0] for v in rows),usable=sum(v[1] for v in rows),
             sleep=sum(v[2] for v in rows),warnings=sum(v[3] for v in rows))
    valid=[t for t in rows if t[1]>0]
    flags=[t[2]>0 for t in valid]
    out.update(assessable=len(valid),any_sleep=sum(flags),person_rate=estimate([v[2]/v[1] for v in valid]),
               person_any=estimate(flags))
    return out


def challenge(root,doc,m,nets):
    rows,excluded=load_task(root)
    require(len(rows)>0,"no synchronised recordings")
    out=dict(excluded=excluded,accepted=len(rows),ages={g:[min(a),max(a)] for g in GROUPS
          if (a:=[r["age"] for r in rows if r["group"]==g])},blocks=sum(len(r["ok"]) for r in rows),
          eeg_pass=sum(int(r["ok"].sum()) for r in rows),**{k:sum(r[k] for r in rows) for k in
          ("targets","presses","paired","same_block","tail")})
    for mode in ("during","multiple","before"):
        cases=[]
        for r in rows:
            sig,idx=series(r,mode)
            take=idx[sig["ok"][idx]]
            z=predict_logits([sig],m,nets)[0] if len(take) else None
            bad=int((scaled(sig["wide"][take],m["reference"]["scale"])[1]>.10).sum()) if len(take) else 0
            cases.append((r["group"],len(idx),take,z,bad))
        results={}
        for k,cfg in doc["models"].items():
            configs={"new":cfg}
            if "previous" in cfg:
                configs["prior"]=cfg["previous"]
            results[k]={}
            for label,c in configs.items():
                stats={g:[] for g in (*GROUPS,"all")}
                for g,n,idx,z,bad in cases:
                    sleep=int((scores_at(z[k][idx],c)<=c["cut"]).sum()) if z is not None else 0
                    for name in (g,"all"):
                        stats[name].append((n,len(idx),sleep,bad))
                results[k][label]={g:task_counts(v) for g,v in stats.items()}
        out[mode]=results
        print(mode,results["causal"]["new"]["all"],flush=True)
    return out


def run(root):
    torch.set_num_threads(2)
    doc=frozen(root)
    m,nets,_=previous(root)
    data=us(root,doc,m,nets)
    task=challenge(root,doc,m,nets)
    write(root/"results.json",dict(version="08",clinical_use=False,clinical_output="abstain",sleep=data,task=task,
        analysis=hashed(Path(__file__)),lock=hashed(root/"model/lock.json"),calibration=doc["support"],
        inputs={k:hashed(root/(k+".json")) for k in ("assessment","responses")}))


if __name__=="__main__":
    os.umask(0o077)
    run(private(sys.argv[1]))
