"""Summarise signal sensitivities without publishing traces or participant-level scores."""
import json,os,sys
from pathlib import Path
import numpy as np
import torch
from read09 import private,write,hashed,require,load,LEADS
from fit09 import frozen,combine,project,restore,stats,clinical
from transfer09 import load_task
from evaluate07 import estimate


def influence(x,model,k):
    """Per interval score changes on masking one transformed channel. No re-reference or refit."""
    require(x.ndim==3 and x.shape[1:]==(8,128) and np.isfinite(x).all(),"expected verified study transform")
    p=project(model,x,k)
    diffs=[]
    for j in range(8):
        masked=x.copy()
        masked[:,j,:]=0.
        diffs.append(p-project(model,masked,k))
    return np.column_stack(diffs)


def paired_brier(d,p,q):
    ids=np.unique(d["person"])
    y=d["y"]
    return estimate([float(np.mean(((p-y)**2-(q-y)**2)[d["person"]==k])) for k in ids])


def audit(root):
    torch.set_num_threads(2)
    doc=frozen(root)
    rows=load(root,"test")
    task=load_task(root)
    results={}
    for mode in ("pre","early"):
        spec=doc["modes"][mode]
        k=spec["chosen"]
        model=restore(root,mode,k,doc)
        d=combine(rows,mode)
        x,y=d["x"],d["y"]
        p=project(model,x,k)
        h=influence(x,model,k)
        changes={}
        for i,lead in enumerate(LEADS):
            removed=p-h[:,i]
            changes[lead]=dict(mean_abs=float(np.abs(h[:,i]).mean()),
                switches=int(((removed>=.5)!=(p>=.5)).sum()),within=stats(d,removed)["within"])
        # Across-person mean normalised time courses. No single participant leaves the workspace.
        curves={}
        for j in (0,1):
            g=[x[(d["person"]==i)&(y==j)].mean(0) for i in np.unique(d["person"]) if ((d["person"]==i)&(y==j)).sum()>=5]
            require(len(g)>=4,"insufficient aggregation")
            curves[str(j)]=dict(n=len(g),mean=np.mean(g,axis=0).astype(float).round(5).tolist())
        results[mode]=dict(influence=changes,curves=curves,
            brier_minus_load_only=paired_brier(d,p,np.array([spec["by_task"][str(t)] for t in d["task"]])),
            score_histogram={str(a):np.histogram(p[y==a],bins=np.linspace(0,1,41))[0].tolist() for a in (0,1)})
    k=doc["modes"]["pre"]["chosen"]
    model=restore(root,"pre",k,doc)
    cut=doc["modes"]["pre"]["specs"][k]["cut"]
    rates={g:[] for g in ("Young","Older")}
    for r in task:
        if len(r["x"]):
            p=project(model,r["x"],k)
            rates[r["group"]].append([np.mean(p<.5),np.mean(p<cut)])
    young,old=[np.array(rates[g]) for g in ("Young","Older")]
    rng=np.random.default_rng(9419)
    v=old[rng.integers(len(old),size=(5000,len(old)))].mean(1)-young[rng.integers(len(young),size=(5000,len(young)))].mean(1)
    difference=dict(mean=(old.mean(0)-young.mean(0)).tolist(),ci=np.quantile(v,[.025,.975],axis=0).T.tolist())
    print("Older minus younger",difference,flush=True)
    out=dict(version="09",clinical_use=False,clinical_output="abstain",source=hashed(root/"results.json"),
             task=hashed(root/"coimbra.json"),lock=hashed(root/"model/lock.json"),
             analysis=hashed(Path(__file__)),models=results,older_minus_younger=difference)
    write(root/"audit.json",out)


if __name__=="__main__":
    os.umask(0o077)
    audit(private(sys.argv[1]))
