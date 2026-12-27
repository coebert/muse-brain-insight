"""Participant-level uncertainty, comparative controls and locked transfer."""
from read10 import *
from release10 import verified
from fit10 import (frozen,restore,project,only,design,stats,estimate,contrast,describe,calibration,subset,
                   assemble,within,rates,clinical)
from evaluate09 import uncertainty
from context10 import locked,history,predict
import torch


def paired(a,b):
    ids=sorted(set(a)&set(b))
    return estimate([a[k]-b[k] for k in ids])


def rotate(d,p):
    q=p.copy()
    for j in np.unique(d["file"]):
        ix=d["file"]==j
        q[ix]=np.roll(p[ix],ix.sum()//2)
    return q


def grouping(d,p):
    """Score disjoint chronological sets of cue periods, with one score per period."""
    results={}
    for size in (1,4,8,16):
        pooled=[]
        for g in np.unique(d["file"]):
            person=d["person"][d["file"]==g][0]
            for label in (0,1):
                m=(d["file"]==g)&(d["y"]==label)
                blocks,ix=np.unique(d["block"][m],return_inverse=True)
                if len(blocks)<size:continue
                prob=np.bincount(ix,weights=p[m])/np.bincount(ix)
                for v in prob[:len(prob)//size*size].reshape(-1,size):
                    pooled.append((person,g,label,np.mean(v)))
        if not pooled:continue
        reduced=dict(zip(("person","file","y","score"),map(np.asarray,zip(*pooled))))
        results[str(size)]=dict(groups=len(pooled),summary=estimate(list(within(reduced,reduced["score"]).values())))
    return results


def proxy(d):
    use=np.zeros(len(d["y"]),int)
    for g in np.unique(d["file"]):
        ix=np.where((d["file"]==g)&np.isfinite(d["hf"]))[0]
        if len(ix)<12:continue
        lo,hi=np.quantile(d["hf"][ix],[.25,.75])
        if lo<hi:
            use[ix[d["hf"][ix]<=lo]]=1
            use[ix[d["hf"][ix]>=hi]]=2
    return use


def summary(root,lock,rows,part,task):
    d,support=assemble(root,rows,part,task)
    cfg=lock["tasks"][task]
    name=cfg["chosen"]
    cuts=cfg["specs"][name]["cuts"]
    y=d["y"]
    pred={}
    reports={"prevalence":describe(d,np.full(len(y),cfg["prevalence"]))}
    if part=="test":
        x=history(root,rows,d)
        reports["sequence"]=describe(d,predict(x,locked(root)["models"][task]))
    for k,item in cfg["specs"].items():
        if k not in d:continue
        dd=only(d,k)
        net=restore(root,task,k,lock)
        prob=project(net,dd[k])
        pred[k]=prob
        reports[k]=describe(dd,prob,item["cuts"]["fifth"])
        reports[k].update(balanced=rates(dd["y"],prob>=item["cuts"]["balanced"]),
            uncalibrated=estimate(list(within(dd,project(net,dd[k],True)).values())))
    p=pred[name]
    base=within(d,p)
    result=reports[name]
    result["intervals"]=uncertainty(d,p,cuts["fifth"])
    shift=rotate(d,p)
    reports["rotated"]=describe(d,shift)
    change={k:paired(base,within(d,pred[k])) for k in pred if k!="ocular" and k!=name}
    change["rotated"]=paired(base,within(d,shift))
    if "ocular" in pred:
        eye=only(d,"ocular")
        change["ocular"]=paired(within(eye,p[d["eye_ok"]]),within(eye,pred["ocular"]))
    groups={}
    bands=proxy(d)
    filters={"lower_band":bands==1,"upper_band":bands==2}
    if part=="test":
        for g in ("younger","older"):filters[g]=d["group"]==g
        if task!="focus":
            filters.update(shifting=d["shift"]==1,fixed=d["shift"]==0)
            if task=="press":filters["clear_history"]=(x[:,2]==0)&(x[:,4]==0)
    else:filters["without_example"]=d["person"]!="sub-001"
    for k,mask in filters.items():
        if mask.sum():
            groups[k]=describe(subset(d,mask),p[mask],cuts["fifth"])
            groups[k]["balanced"]=rates(y[mask],p[mask]>=cuts["balanced"])
    passed=bool(change["prior"]["ci"] is not None and change["prior"]["ci"][0]>0 and
            result["brier"]<reports["prevalence"]["brier"])
    pts=dict(chosen=name,models=reports,support=support,groups=groups,gains=change,
          affected=len(set(d["person"][(p<.5)&(y==1)])),passes_comparison=passed,
          uncertain=int((np.abs(p-.5)<.05).sum()),calibration=calibration(d,p),cuts=cuts)
    if task=="focus":
        ctl,sp=assemble(root,rows,"control",task)
        z=project(restore(root,task,name,lock),ctl[name])
        pts["grouped"]=grouping(d,p)
        pts["irrelevant"]=dict(block_focus=describe(ctl,z),cue_word=describe(ctl|dict(y=ctl["word"]),z),
                         grouped=grouping(ctl,z),support=sp)
    if part=="test":
        # Aggregate normalised EEG over people first. Never expose an individual.
        series={}
        for lab in (0,1):
            v=[d["wave"][(d["person"]==g)&(y==lab)].mean(0) for g in np.unique(d["person"])
               if ((d["person"]==g)&(y==lab)).sum()>=4]
            if len(v)>=4:series[str(lab)]=dict(n=len(v),mean=np.mean(v,0).astype(float).round(5).tolist())
        pts["curves"]=series
        pts["influence"]=influence(d,restore(root,task,name,lock),name,p)
    print(part,task,name,result["n"],result["cm"],result["within_summary"],"gain",change["prior"],flush=True)
    return pts,d,p


def influence(d,net,k,p):
    """Transformed lead perturbation. Counterfactuals need valid inputs initially."""
    out={}
    for j,lead in enumerate(LEADS):
        x=d[k].copy()
        if k=="erp":x[:,j*25:(j+1)*25]=0
        else:x[:,j]=0
        z=project(net,x)
        out[lead]=dict(absolute=float(np.mean(abs(p-z))),switches=int(((p>=.5)!=(z>=.5)).sum()),
           within=stats(d,z)["within"])
    return out


def common(primary,late):
    a,p=primary
    b,q=late
    def keys(d):
        return list(zip(d["person"],d["file"],d["cue"]))
    lookup={k:i for i,k in enumerate(keys(a))}
    shared=[(lookup[k],i) for i,k in enumerate(keys(b)) if k in lookup]
    li,ri=map(np.array,zip(*shared))
    require(np.array_equal(a["y"][li],b["y"][ri]),"time-window conflict")
    use=subset(a,li)
    return dict(early=describe(use,p[li]),late=describe(use,q[ri]),
                gain=paired(within(use,q[ri]),within(use,p[li])))


def tally(rows):
    counts=sum((Counter(r["audit"]) for r in rows),Counter())
    ages={r["code"]:r["age"] for r in rows}
    have=[v for v in ages.values() if v>0]
    return dict(people=len(ages),runs=len(rows),age_known=len(have),age_range=[min(have),max(have)] if have else None,
        frequencies=dict(Counter(str(r["hz"]) for r in rows)),trials=dict(counts))


def evaluate(root):
    torch.set_num_threads(2)
    model=frozen(root)
    locked(root)
    sets={k:verified(root,k,False) for k in ("usdev","ustest","intest")}
    distinct(sum(sets.values(),[]))
    out={}
    pairs={}
    for task in ROLES:
        record,d,p=summary(root,model,sets["ustest"],"test",task)
        out[task]=record
        if task!="focus":pairs[task]=d,p
    out["timing"]=common(pairs["press"],pairs["late"])
    pairs.clear()
    india,d,p=summary(root,model,sets["intest"],"india","press")
    obj=dict(version="10",clinical_output="abstain",clinical_use=False,analysis=hashed(HERE/"evaluate10.py"),
         lock=hashed(root/"model/lock.json"),control=hashed(root/"model/control.json"),
         digests={k:hashed(root/(k+".json")) for k in sets},support={k:tally(v) for k,v in sets.items()},
         assessment=out,transfer=india)
    write(root/"results.json",obj)


if __name__=="__main__":
    os.umask(0o077)
    evaluate(private(sys.argv[1]))
