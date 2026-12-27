"""Post hoc late EEG sensitivity check, never read assessment or final raw files."""
import json,os,sys,io
from collections import Counter
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
import numpy as np
from scipy.io import loadmat
from read09 import (HERE,inventory,private,write,hashed,sha,require,stem,asset,LEADS,PROXY,
                    process,load,quarantine,montage)
from fit09 import develop,within,project,stats
from evaluate09 import contrast,estimate

MODES=("pre","early","late","posterior")


def split(ids):
    ordered=sorted(set(ids),key=lambda k:sha(("later09|"+k).encode()))
    require(len(ordered)==15,"development group size")
    return {k:i%3 for i,k in enumerate(ordered)}


def reread(root,doc,r):
    require(r["split"]!="test" and r["id"] not in quarantine(doc) and doc["parts"][r["id"]]!="test","development only")
    cache=private(root/"later")
    f=cache/(r["name"]+".npz")
    token=sha((hashed(Path(__file__))+r["hash"]).encode())
    j=f.with_suffix(".json")
    if j.exists():
        require(json.loads(j.read_text())==[token,hashed(f)],"stale late cache")
        return
    path=stem(r["id"],r["visit"],r["task"])+"eeg.set"
    b=asset(path,doc["entries"][path])
    a=loadmat(io.BytesIO(b),simplify_cells=True,variable_names=["data","chanlocs","srate"])
    cols=[v["labels"] for v in a["chanlocs"]]
    x=a["data"][[cols.index(ch) for ch in LEADS+PROXY]]
    require(sha(x.astype("<f4").tobytes())==r["signal"] and a["srate"]==256,"signal changed")
    z=x[:,r["cue"][:,None]+np.arange(-128,128)].transpose(1,0,2).astype(float)
    full,ok,_=process(z)
    # Posterior only. Duplicating the four measured channels would fail QC, so use the already checked
    # crop and compute the exact same transform on the four posterior channels directly.
    y=z[:,4:8]
    y-=y.mean(1,keepdims=True)
    y-=y.mean(2,keepdims=True)
    spec=np.fft.rfft(y*np.hanning(256),axis=-1)
    spec[:,:,:4]=0
    spec[:,:,30:]=0
    v=np.fft.irfft(spec,n=128,axis=-1)
    dev=v.std(-1,keepdims=True)
    ok&=(dev.min((1,2))>1e-9)
    posterior=np.zeros_like(full)
    posterior[:,4:8]=v/np.maximum(dev,1e-12)
    np.savez_compressed(f,late=full,posterior=posterior,valid=ok)
    write(j,[token,hashed(f)])


def run(root):
    doc=inventory(root)
    rec=load(root,"dev")
    plan=split([r["id"] for r in rec])
    montage()
    with ThreadPoolExecutor(4) as pool:
        for i,f in enumerate(as_completed([pool.submit(reread,root,doc,r) for r in rec]),1):
            f.result()
            if i%10==0:
                print(i,flush=True)
    data=[]
    allhits=0
    for ix,r in enumerate(rec):
        with np.load(root/"later"/(r["name"]+".npz"),allow_pickle=False) as z:
            ok=r["pre_ok"]&r["early_ok"]&z["valid"]&((r["rt"]==0)|(r["rt"]>=650))
            n=ok.sum()
            allhits+=int(r["y"][r["pre_ok"]].sum())
            data.append(dict(person=np.repeat(r["id"],n),fold=np.repeat(plan[r["id"]],n),file=np.repeat(ix,n),
               y=r["y"][ok],pre=r["pre"][ok],early=r["early"][ok],late=z["late"][ok],posterior=z["posterior"][ok]))
    d={k:np.concatenate([a[k] for a in data]) for k in data[0]}
    scores={}
    cases={}
    torch_threads()
    for k in MODES:
        p=np.full(len(d["y"]),np.nan)
        for fold in range(3):
            ix=d["fold"]==fold
            train=dict(person=d["person"][~ix],x=d[k][~ix],y=d["y"][~ix])
            require(not (set(train["person"])&set(d["person"][ix])),"fold overlap")
            model,_=develop("time",train)
            p[ix]=project(model,d[k][ix],"time")
        require(np.isfinite(p).all(),"fold coverage")
        cases[k]=within(d,p)
        scores[k]=dict(within=estimate(list(cases[k].values())),pooled=stats(d,p)["auroc"])
    out=dict(clinical_use=False,clinical_output="abstain",exploratory=True,
         plan=hashed(HERE/"DELAY.md"),script=hashed(Path(__file__)),source=hashed(root/"dev.json"),scores=scores,
         n=len(d["y"]),hits=int(d["y"].sum()),all_pre_hits=allhits,people=len(plan),
         late_minus_early=contrast(cases["late"],cases["early"]),late_minus_pre=contrast(cases["late"],cases["pre"]))
    write(root/"delay.json",out)
    print(out,flush=True)


def torch_threads():
    import torch
    torch.set_num_threads(2)


if __name__=="__main__":
    os.umask(0o077)
    run(private(sys.argv[1]))
