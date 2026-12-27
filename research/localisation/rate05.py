"""Supplementary sensitivity check on previously excluded 100 Hz normal files only."""
from pathlib import Path
import json
import os
import sys
from zipfile import ZipFile
import numpy as np
from scipy.signal import resample_poly
from acquire05 import (init,private,write,hashed,LEADS,sha,header,metadata,ledgers,
                       channel,Blocks,fetch)
from features05 import build,records
from fit05 import frozen,TASKS,score


def run(root):
    models=frozen(root)
    _,files,ends,_,tail=init(root)
    out=[]
    for item in records(root,"assessment"):
        if item.get("rejected")!="unknown calibration or sample rate" or item["row"]["split"]!="negative":
            continue
        f=files[item["row"]["id"]]
        lo=f.header_offset
        with ZipFile(Blocks(tail,fetch(lo,ends[lo]),lo)) as z:
            b=z.read(f.filename)
        if sha(b)!=item["digest"] or b"anonymous" not in b[8:88].lower().split():
            raise ValueError("source")
        fields,c,n,dt,h=header(b)
        if dt!=1:
            raise ValueError("period")
        frame=np.frombuffer(b,offset=h,dtype="<i2").reshape(n,int(c.sum()))
        x=[]
        bad=[]
        src={}
        for name in LEADS:
            v,r,filters=channel(fields,c,frame,1,name,100)
            a=v[:(n//2)*200].reshape(-1,200)
            x.append(a)
            bad.append(r[:a.size].reshape(-1,200).any(1)|((np.diff(a,axis=1)!=0).sum(1)<=20))
            src[name]=metadata(name,100,filters)
        ledgers([dict(sources=src)])
        a=np.stack(x,axis=1).astype(float)
        d=build(resample_poly(a-a.mean(-1,keepdims=True),2,1,axis=2,padtype="line"),np.stack(bad,1))
        out.append(d)
    if len(out)!=2:
        raise ValueError("unexpected exclusions")
    r=dict(clinical_output="abstain",native_rate=100,epochs=sum(len(d["X"]) for d in out),
           recordings=len(out),clean=sum(int(d["clean"].sum()) for d in out),alerts={},
           script=hashed(Path(__file__)))
    for key in (*TASKS,"old"):
        m=models[key]
        p=[score(m,d["base" if key=="old" else "X"][d["clean"]]) for d in out]
        r["alerts"][key]=dict(windows=int((np.concatenate(p)>=m["cut"]).sum()),
                     files=sum(int((a>=m["cut"]).any()) for a in p))
    write(root/"rate.json",r)
    print(r)


if __name__=="__main__":
    os.umask(0o077)
    run(private(sys.argv[1]))
