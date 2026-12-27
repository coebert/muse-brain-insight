"""Assessment driver with explicit accounting of whole-record quality failures.

The first pass through stress05 raised on a held-out resting file with <30 clean
epochs before any predictions. Keep its fixed gate. Count rejected files and withhold
their scores. Neither the release, roster, inputs, cut nor fitted weights change.
"""
import os
import sys
import numpy as np
from pathlib import Path
from acquire05 import private,hashed,write
from stress05 import (MOTOR,REST,verify,models,matched,frontal,task_stats,build_rest,
                      external_stress,frozen,require)
from features05 import shape


def assess(root):
    base=frozen(root)
    m=models(root)
    rows=[]
    for db in (REST,MOTOR):
        for v in verify(root,db):
            job=v["job"]
            if job["split"]!="test":
                continue
            p=root/db/(job["path"].split("/")[-1]+".npz")
            require(hashed(p)==v["hash"],"changed data")
            with np.load(p) as a:
                x,clip,y=a["x"],a["clip"],a["y"]
            rejected=False
            try:
                feat,ok=build_rest(x,clip) if db==REST else frontal(x[:,:2],clip[:,:2])
            except ValueError as exc:
                if db!=REST or str(exc)!="insufficient clean epochs":
                    raise
                _,ok=shape(x,clip)
                rejected=True
                feat=None
            keep=matched(ok)&(not rejected)
            rows.append(dict(**job,clean=ok,y=y,X=feat,keep=keep,rejected=rejected))
    result={}
    groups={name:[r for r in rows if r["task"]=="eyes" and (name=="all" or r["group"]==name)]
            for name in ("all","20-35","60-80")}
    for d in ("DSI","Muse2"):
        for t in ("BT","EB"):
            groups[d+"_"+t]=[r for r in rows if r["task"]==t and r["device"]==d]
    for name,batch in groups.items():
        s=task_stats(m["eyes" if batch[0]["task"]=="eyes" else "jaw"],batch)
        s["rejected_records"]=sum(int(r["rejected"]) for r in batch)
        result[name]=s
        print(name,s["support"],s["pooled"]["auroc"],s["pooled"]["cm"],flush=True)
    write(root/"stress.json",dict(tasks=result,external=external_stress(root,base),
             clinical_output="abstain",driver=hashed(Path(__file__))))


if __name__=="__main__":
    os.umask(0o077)
    assess(private(sys.argv[1]))
