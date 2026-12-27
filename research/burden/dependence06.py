"""Exploratory within-stage EMG penalty. No EMG input during scoring."""
import os
import json
import sys
from pathlib import Path
import numpy as np
from scipy.special import expit
from scipy.optimize import minimize
from sleep06 import (load_psg,HERE,private,require,write,hashed,STAGES,
                     frozen,balanced,score,raw,calibrate,binary,design,metrics,interval)
from fit05 import scale,scaled
from stress05 import ci


def quartiles(e):
    require(np.isfinite(e).all(),"EMG missing")
    if len(e)<20 or np.ptp(e)==0:
        return None
    low,high=np.quantile(e,[.25,.75])
    return (e<=low,e>=high) if low<high else None


def groups(rows,s):
    differences=[]
    for r in rows:
        for stage in range(len(STAGES)):
            a=r["ok"]&(r["y"]==stage)&np.isfinite(r["chin"])
            m=quartiles(r["chin"][a])
            if m is not None:
                x=scaled(r["wide"][a],s)[0]
                differences.append(x[m[0]].mean(0)-x[m[1]].mean(0))
    return np.stack(differences)


def estimate(x,y,w,d,strength):
    """The EEG slopes are discouraged from fitting the conditional chin contrast."""
    def objective(b):
        u=b[:-1]
        z=x@u+b[-1]
        gap=d@u
        n=len(y)
        loss=np.mean((np.logaddexp(0,z)-y*z)*w)+.5*(u@u)/(.03*n)+strength*np.mean(gap**2)
        err=(expit(z)-y)*w/n
        grad=x.T@err+u/(.03*n)+2*strength*(d.T@gap)/len(gap)
        return loss,np.r_[grad,err.sum()]
    fit=minimize(objective,np.zeros(x.shape[1]+1),method="L-BFGS-B",jac=True,
                 options=dict(maxiter=2000,ftol=1e-13,gtol=1e-8))
    require(fit.success and np.isfinite(fit.x).all(),"optimizer")
    return dict(coef=fit.x[:-1].tolist(),bias=float(fit.x[-1]))


def fit(root):
    existing=frozen(root)
    rows=load_psg(root,"development")
    f=[r for r in rows if r["split"]=="fit"]
    c=[r for r in rows if r["split"]=="calibration"]
    x,y,g=design(f,"wide")
    a,b,j=design(c,"wide")
    w=balanced(y,g)
    norm=scale(x,w)
    v=scaled(x,norm)[0]
    d=groups(f,norm)
    m=dict(chosen="logistic",weights=estimate(v,y,w,d,1.),scale=norm)
    m["calibration"]=calibrate(binary(raw(m,a)),b)
    # Confirm the no-penalty objective reproduces the previous regularised fit.
    control=dict(scale=norm,weights=estimate(v,y,w,d,0.))
    delta=float(np.max(abs(raw(existing["wide"],a)-raw(control,a))))
    require(delta<.005,"baseline not reproduced")
    variants=existing|dict(penalised=m)
    cuts={}
    for name,winner in variants.items():
        a,b,j=design(c,"narrow" if name=="narrow" else "wide")
        cuts[name]=float(np.quantile(score(winner,a)[b==1],.20,method="lower"))
    out=private(root/"penalty")
    require(not (out/"lock.sha256").exists(),"already locked")
    write(out/"penalised.json",m)
    write(out/"lock.json",dict(clinical_output="abstain",coefficient=1.,cuts=cuts,contrasts=len(d),
            control_error=delta,source=hashed(root/"rest/lock.json"),code=hashed(Path(__file__)),
            protocol=hashed(HERE/"SUPPLEMENT.md"),weights=hashed(out/"penalised.json")))
    (out/"lock.sha256").write_text(hashed(out/"lock.json")+"\n")


def locked(root):
    d=root/"penalty"
    require(hashed(d/"lock.json")== (d/"lock.sha256").read_text().strip(),"lock")
    doc=json.loads((d/"lock.json").read_text())
    require(doc["source"]==hashed(root/"rest/lock.json") and doc["weights"]==hashed(d/"penalised.json")
            and doc["protocol"]==hashed(HERE/"SUPPLEMENT.md") and doc["code"]==hashed(Path(__file__)),"source")
    return frozen(root)|dict(penalised=json.loads((d/"penalised.json").read_text())),doc


def sensitivity(rows,m,k,cut):
    a=[]
    for r in rows:
        mask=r["ok"]&(r["y"]==0)&np.isfinite(r["chin"])
        split=quartiles(r["chin"][mask])
        if split is None:
            continue
        lo,hi=split
        p=score(m,r[k][mask])
        a.append([lo.sum(),hi.sum(),(p[lo]>=cut).sum(),(p[hi]>=cut).sum(),p[lo].mean()-p[hi].mean(),
                  np.mean(p[lo]>=cut)-np.mean(p[hi]>=cut)])
    require(len(a)>=2,"insufficient matched nights")
    a=np.array(a)
    low,high,low_hits,high_hits=[int(v) for v in a[:,:4].sum(0)]
    def remaining(d):
        b=[float(np.delete(d,j).mean()) for j in range(len(d))]
        return [min(b),max(b)]
    return dict(nights=len(a),low=low,high=high,low_misses=low-low_hits,high_misses=high-high_hits,
                mean_p_difference=ci(a[:,4]),mean_hit_difference=ci(a[:,5]),
                leave_one_out_p=remaining(a[:,4]),leave_one_out_rate=remaining(a[:,5]),
                max_fraction=float(np.max(a[:,0])/low))


def assess(root):
    variants,lock=locked(root)
    rows=load_psg(root,"assessment")
    out={}
    for name,m in variants.items():
        k="narrow" if name=="narrow" else "wide"
        x,y,g=design(rows,k)
        p=score(m,x)
        out[name]=dict(pooled=metrics(y,np.c_[1-p,p]),ci=interval(y,np.c_[1-p,p],g))
        for mode,cut in (("fixed",.5),("calibrated_recall",lock["cuts"][name])):
            z=(p>=cut).astype(int)
            q=metrics(y,np.c_[1-z,z])
            out[name][mode]=dict(cut=cut,cm=q["cm"],sensitivity=q["sensitivity"],specificity=q["specificity"],
                                 chin=sensitivity(rows,m,k,cut))
        print(name,out[name]["fixed"]["cm"],out[name]["calibrated_recall"]["cm"],flush=True)
    write(root/"dependence.json",dict(clinical_output="abstain",model=hashed(root/"penalty/lock.json"),models=out))


if __name__=="__main__":
    os.umask(0o077)
    root=private(sys.argv[1])
    if not (root/"penalty/lock.sha256").is_file():
        fit(root)
    assess(root)
