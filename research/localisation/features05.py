"""Offline relative shape, time and channel hypotheses. No amplitude estimates."""
import json
import sys
import os
from pathlib import Path
import numpy as np
from scipy.ndimage import gaussian_filter1d
from acquire05 import (init,LEADS,sha,private,write,hashed,check_unique,HERE,restore,pin,
                       conservative,bounds,ledgers)
from routine04 import mapped,ratios

NAMES=["delta","theta","alpha","sigma","beta","entropy","edge","peak","variation","crest",
       "alpha_delta","turn15","turn35","turn75","turn150","local_delta","synchrony"]
SIDE=np.array([1,-1]*8+[0,0,0])
FRONT=[0,1,2,3,10,11]
BACK=[6,7,8,9,14,15]
LABELS=[prefix+"_"+k for prefix in ("mean","max","min","sd","asym","front_back",
        "zmean","zmax","zmin","zsd","zasym","zfront_back") for k in NAMES]


def pooled(r):
    return np.concatenate([r.mean(1),r.max(1),r.min(1),r.std(1),
            abs(r[:,:16:2]-r[:,1:16:2]).max(1),r[:,FRONT].mean(1)-r[:,BACK].mean(1)],axis=1)


def shape(x,clip):
    r,ok=ratios(x,clip.any(1))
    x=x.astype(np.float64)
    z=(x-x.mean(-1,keepdims=True))/np.maximum(x.std(-1,keepdims=True),1e-15)
    # Sharp coincident changes of slope at four scales. Smooth within an epoch only.
    smooth=gaussian_filter1d(z,1.35,axis=-1)
    turn=[]
    for lag in (3,7,15,30):
        mid=smooth[:,:,lag:-lag]
        a,b=mid-smooth[:,:,:-2*lag],mid-smooth[:,:,2*lag:]
        v=np.maximum(np.minimum(a,b),np.minimum(-a,-b))
        turn.append(v.max(-1))
    slow=gaussian_filter1d(z,9,axis=-1)
    sync=(np.abs(z@z.swapaxes(1,2)/400).sum(2)-1)/18
    f=np.concatenate((r,np.stack([*turn,slow.std(-1),sync],axis=2)),axis=2).astype('f')
    f[~ok]=np.nan
    return f,ok


def build(x,clip,minimum=30):
    if x.ndim!=3 or x.shape[1:]!=(19,400) or x.shape[:2]!=clip.shape or not len(x):
        raise ValueError("missing montage or incomplete 2 s block")
    results=[shape(x[i:i+64],clip[i:i+64]) for i in range(0,len(x),64)]
    f,ok=[np.concatenate(q) for q in zip(*results)]
    if ok.sum()<minimum:
        raise ValueError("insufficient clean epochs")
    # Fit the context on this file, without using labels or other people.
    a=f[ok]
    centre=np.median(a,axis=0)
    scale=1.4826*np.median(abs(a-centre),axis=0)
    scale=np.maximum(scale,np.maximum(.25*a.std(0),.0001))
    z=np.clip((f-centre)/scale,-10,10)
    out=np.concatenate([pooled(f),pooled(z)],axis=1)
    leads=np.concatenate([f,z,f-f.mean(1,keepdims=True),z-z.mean(1,keepdims=True)],axis=2)
    return dict(X=out,clean=ok,lead=leads,base=pooled(f[:,:,:11].copy()))


def mask(s):
    tokens=[t.upper() for t in s.strip().split()]
    if len(set(tokens))!=len(tokens) or not tokens or any(t not in LEADS for t in tokens):
        return 0
    return sum(1<<LEADS.index(t) for t in tokens)


def spatial(rows,y):
    # An uncertain concurrent event with a different tag invalidates localisation.
    tags=np.zeros(len(y),int)
    row_hits=[]
    if not (y>0).any():
        return tags,row_hits
    a0,a1=bounds(rows[0]["File Start"])
    t=np.arange(len(y))*2000
    conflict=np.zeros(len(t),bool)
    sure=np.zeros(len(t),bool)
    for r in rows:
        k=mapped(r)
        if k<=0:
            continue
        l,h=bounds(r["Start time"])
        p,q=bounds(r["End time"])
        possible=(y==k)&(np.minimum(t+2000,q-a0)>np.maximum(t,l-a1))
        definite=(y==k)&(np.minimum(t+2000,p-a1)-np.maximum(t,h-a0)>=500)
        row_hits.append([k,np.flatnonzero(definite).tolist()])
        m=mask(r["Channel names"])
        conflict|=possible & (((tags!=0)&(tags!=m))|(m==0))
        tags[possible]=m
        sure|=definite
    tags[conflict|~sure]=0
    return tags,row_hits


def records(root,stage):
    meta=json.loads((root/(stage+".json")).read_text())
    roster=json.loads((root/"roster.json").read_text())
    rows=[r for r in roster if (r["split"] in ("test","negative"))==(stage=="assessment")]
    data=meta["records"]
    check_unique(data)
    if meta["source"]!=pin() or [r["row"] for r in data]!=rows or ledgers([q for q in data if "sources" in q])!=meta["gate"]:
        raise ValueError("changed source")
    if stage=="assessment":
        check_unique(data+json.loads((root/"development.json").read_text())["records"])
    return data


def prepare(root,stage):
    if stage=="assessment" and not (root/"model/lock.sha256").exists():
        raise ValueError("freeze first")
    _,_,_,ann,_=init(root)
    base=private(root/"derived")
    out=[]
    for i,v in enumerate(records(root,stage)):
        if "rejected" in v:
            continue
        k=v["row"]["id"]
        path=root/"waves"/f"{k}.npz"
        if hashed(path)!=v["hash"]:
            raise ValueError("waveform changed")
        rows=ann.get(k,[])
        with np.load(path) as q:
            data=build(restore(q),q["clip"])
            if not np.array_equal(q["clean"],data["clean"]) or not np.allclose(q["base"],data["base"],atol=2e-6,equal_nan=True):
                raise ValueError("quality or feature mismatch")
            y=q["y"]
            if not np.array_equal(y,conservative(rows,len(y))):
                raise ValueError("annotation mismatch")
            tags,hits=spatial(rows,y)
            # Use original (bitwise) study 04 features for its benchmark.
            sparse=(tags>0)&(np.array([int(v).bit_count() for v in tags])<=4)&q["clean"]
            path=base/f"{k}.npz"
            np.savez(path,X=data["X"],clean=q["clean"],base=q["base"],lead=data["lead"][sparse],
                     sparse=sparse,tags=tags,y=y)
            out.append(dict(row=v["row"],sha256=hashed(path),hits=hits))
        if (i+1)%10==0:
            print("derived",i+1,flush=True)
    write(base/(stage+".json"),dict(records=out,inputs=hashed(root/(stage+".json")),code=hashed(HERE/"features05.py")))


def load(root,stage):
    valid=[r["row"] for r in records(root,stage) if "rejected" not in r]
    meta=json.loads((root/"derived"/(stage+".json")).read_text())
    if (meta["inputs"]!=hashed(root/(stage+".json")) or meta["code"]!=hashed(HERE/"features05.py")
        or [r["row"] for r in meta["records"]]!=valid):
        raise ValueError("stale features")
    out=[]
    for item in meta["records"]:
        row=item["row"]
        path=root/"derived"/(str(row["id"])+".npz")
        if hashed(path)!=item["sha256"]:
            raise ValueError("features changed")
        with np.load(path) as a:
            out.append(dict(**row,hits=item["hits"],**dict(a)))
    return out


if __name__=="__main__":
    os.umask(0o077)
    prepare(private(sys.argv[2]),sys.argv[1])
