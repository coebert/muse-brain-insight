"""Additional probes of discordant scoring and masked history. No tuning."""
from pathlib import Path
import os,sys
import numpy as np
import torch
from read08 import private,write,hashed,require,previous,load
from fit08 import frozen,scores_at
from fit07 import scaled,project,logits
from response08 import load_task
from evaluate07 import masks,runs,estimate
from evaluate08 import weights,describe


def probe(r,m,net,cfg):
    ok=r["ok"]
    p=np.full(len(ok),np.nan)
    q=p.copy()
    flag=np.zeros_like(ok)
    if ok.any():
        x,z=project("causal",m,net,r)
        p[ok]=scores_at(z,cfg)
        x[:,:4]=0
        q[ok]=scores_at(logits(net,x),cfg)
        flag[ok]=scaled(r["wide"][ok],m["scale"])[1]>.10
        require(np.isfinite(q[ok]).all() and np.isfinite(p[ok]).all(),"probe coverage")
    return p,q,flag


def discordant(e,score,blank,warning,cut):
    require(np.isfinite(score[e]).all() and np.isfinite(blank[e]).all(),"invalid task selection")
    miss=e&(score<=cut)
    small=miss&(score<=.10)
    original=miss.sum()
    cold=e&(blank<=cut)
    n=int(e.sum())
    return dict(epochs=n,miss=int(original),low=int(small.sum()),unflagged=int((miss&~warning).sum()),
                low_unflagged=int((small&~warning).sum()),flagged=int((miss&warning).sum()),
                flags=int((e&warning).sum()),longest=max((b-a for a,b in runs(miss)),default=0),
                corrected=int((miss&~cold).sum()),introduced=int((~miss&cold).sum()),
                change=float((cold.sum()-original)/n) if n else None)


def task_test(root,m,net,cfg):
    values=[]
    boundary=dict(original=0,original_pre=0,original_positive=0,reflect_positive=0,line_positive=0,paired=0,
                  line_sleep=0,reflect_sleep=0,switched=0)
    for r in load_task(root)[0]:
        p,q,f=probe(r,m,net,cfg)
        test=r["counts"]>=1
        alt={"wide":r["line"],"ok":r["lok"]}
        lp,_,_=probe(alt,m,net,cfg)
        paired=test&r["ok"]&r["lok"]
        boundary["original"]+=int(r["first"].sum())
        boundary["original_pre"]+=int(r["first_pre"].sum())
        boundary["original_positive"]+=int((test&r["first"]).sum())
        boundary["line_positive"]+=int((test&r["lok"]).sum())
        boundary["reflect_positive"]+=int((test&r["ok"]).sum())
        boundary["paired"]+=int(paired.sum())
        a=p[paired]<=cfg["cut"]
        b=lp[paired]<=cfg["cut"]
        boundary["line_sleep"]+=int(b.sum())
        boundary["reflect_sleep"]+=int(a.sum())
        boundary["switched"]+=int((a!=b).sum())
        values.append(discordant(r["ok"]&(r["counts"]>=1),p,q,f,cfg["cut"]))
    stats={"padding":boundary}
    for k in ("epochs","miss","low","unflagged","low_unflagged","flagged","flags","corrected","introduced"):
        stats[k]=dict(count=sum(a[k] for a in values),people=sum(a[k]>0 for a in values))
    stats.update(longest_blocks=int(max(a["longest"] for a in values)),
          people_consecutive=int(sum(a["longest"]>=2 for a in values)),
          masked_minus_normal_sleep=estimate([a["change"] for a in values if a["change"] is not None]))
    return stats


def psg_test(rows,m,net,cfg):
    groups=[]
    diff=[]
    counts=[]
    cut=cfg["cut"]
    lost=gained=0
    for r in rows:
        p,q,_=probe(r,m,net,cfg)
        s=r["ok"]&(r["y"]>0)
        counts.append([s.sum(),(s&(p<=cut)).sum(),(s&(q<=cut)).sum()])
        pair=masks(r,"W")
        if pair is not None and s.any():
            low=pair[0]
            a,b=p[low]<=cut,q[low]<=cut
            diff.append(b.mean()-a.mean())
            gained+=int((a&~b).sum())
            lost+=int((~a&b).sum())
            groups.append(r["group"])
    x=np.array(counts)
    def change(x):
        return (x[...,2]-x[...,1])/x[...,0]
    return dict(n=len(diff),more_misses=lost,fewer_misses=gained,
          masked_minus_normal_low_chin_miss=describe(np.mean(diff),(weights(groups)@diff)/len(diff)) if diff else None,
          masked_minus_normal_specificity=describe(change(x.sum(0)),change(weights([r["group"] for r in rows])@x)))


def run(root):
    torch.set_num_threads(2)
    doc=frozen(root)
    m,nets,_=previous(root)
    args=m["causal"],nets["causal"],doc["models"]["causal"]
    data=dict(analysis=hashed(Path(__file__)),plan=hashed(Path(__file__).with_name("RELIABILITY.md")),
        lock=hashed(root/"model/lock.json"),clinical_use=False,clinical_output="abstain",
        inputs={k:hashed(root/(k+".json")) for k in ("assessment","responses")},task=task_test(root,*args),
        strict=psg_test(load(root,"assessment"),*args),edge=psg_test(load(root,"assessment",True),*args))
    write(root/"reliability.json",data)
    print(data["task"],data["strict"])


if __name__=="__main__":
    os.umask(0o077)
    run(private(sys.argv[1]))
