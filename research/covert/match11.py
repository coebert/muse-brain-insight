"""Post-assessment sensitivity checks. No changes to models or classification rules."""
from evaluate11 import (score,samecue,contrast,subset,group,split,locked,estimate,require,
                        private,HERE,hashed,write,digest)
import numpy as np
from scipy.optimize import linear_sum_assignment
import torch,sys,json

def pairs(d,cap):
    z=d["ratio"]
    require(np.isfinite(z).all() and z.min()>0 and 1<cap<=1.2,"invalid ratios or cap")
    rows=[]
    for k in np.unique(d["person"]):
        left,right=[np.flatnonzero((d["person"]==k)&(d["y"]==i)) for i in (0,1)]
        if min(len(left),len(right))==0:
            continue
        delta=np.log(z[left])[:,None,:]-np.log(z[right])[None,:,:]
        valid=abs(delta).max(2)<=np.log(cap)+1e-12
        # Every valid cost <= 1. One invalid link costs more than the full valid assignment.
        cost=np.where(valid,(delta**2).mean(2)/np.log(cap)**2,min(valid.shape)+1.)
        i,j=linear_sum_assignment(cost)
        good=valid[i,j]
        if good.any():
            rows.append((k,left[i[good]],right[j[good]]))
    return rows

def summary(d,probs,cap):
    rows=pairs(d,cap)
    scores={k:{} for k in probs}
    gaps=[]
    for q,a,b in rows:
        gaps.extend(np.exp(abs(np.log(d["ratio"][a]/d["ratio"][b])).max(1)).tolist())
        for k,p in probs.items():
            scores[k][q]=float(((p[b]>p[a])+.5*(p[b]==p[a])).mean())
    require(not gaps or max(gaps)<=cap+1e-10,"unmatched ratios")
    return dict(cap=cap,pairs=len(gaps),people=len(rows),eligible=len(d["y"]),sufficient=len(rows)>=5,
                max_ratio=max(gaps,default=None),scores={k:estimate(list(v.values())) for k,v in scores.items()},
                diff=contrast(scores["imagery"],scores["muscle"]))

def run(root):
    torch.set_num_threads(2)
    lock=locked(root)
    base=json.loads((root/"results.json").read_text())
    require(base["lock"]==hashed(root/"model/lock.json") and base["assessment"]==digest(root,True),"stale assessment")
    d=split(root,"test")
    clean=subset(d,d["task"]&d["base"]&d["emg"])
    p=score(root,lock,"imagery",lock["tasks"]["imagery"]["chosen"],clean)[0]
    fixed=samecue(clean,p)
    e=subset(d,group(d,"imagery"))
    v={t:score(root,lock,t,lock["tasks"][t]["chosen"],e)[0] for t in ("imagery","overt")}
    for k in ("muscle","prior"):
        v[k]=score(root,lock,"imagery",k,e)[0]
    scans=[summary(e,v,c) for c in (1.05,1.10,1.20)]
    write(root/"match.json",dict(version="11",clinical_use=False,clinical_output="abstain",
        plan=hashed(HERE/"MATCH.md"),script=hashed(HERE/"match11.py"),source=hashed(root/"results.json"),
        fixed_cue=fixed,scans=scans))

if __name__=="__main__":
    run(private(sys.argv[1]))
