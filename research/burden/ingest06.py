"""Private streaming ingestion. Cache numeric descriptors only. No raw recording is persisted."""
import argparse
import json
import os
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
from threading import BoundedSemaphore
from zipfile import ZipFile
import numpy as np

HERE=Path(__file__).resolve().parent
if (HERE.parent/"localisation").is_dir():
    sys.path.insert(0,str(HERE.parent/"localisation"))
from acquire05 import (init,private,sha,hashed,write,LEADS,header,decoded,fetch,Blocks,ledgers,
                       conservative,pin,check_unique,CENTRAL)
from features05 import build,spatial
from fit05 import score
import acquire05
import features05

OLD="6f8c71aac5836dcd38777f449752018652e4c4e2915687c9b5912e50fa288d50"
SPLITS=("fit","selection","calibration","test")
LIMIT=BoundedSemaphore(2)


def require(ok,message):
    if not ok:
        raise ValueError(message)


def prior(root):
    p=root/"study05.zip"
    require(hashed(p)==OLD,"study 05 package")
    with ZipFile(p) as z:
        lock=json.loads(z.read("model/lock.json"))
        m={}
        for k in ("any","sharp","delta","lead"):
            b=z.read("model/"+k+".json")
            require(sha(b)==lock["models"][k],"prior weights")
            m[k]=json.loads(b)
        require(lock["clinical_output"]=="abstain" and lock["leads"]==LEADS,"prior scope")
    return m


def assign(used,eligible):
    order=sorted(set(eligible)-set(used),key=lambda k:sha(("normal06|"+str(k)).encode()))
    require(len(order)==801,"unused pool")
    out={k:r.copy() for k,r in used.items() if r["abnormal"]}
    codes=["fit"]*80+["selection"]*30+["calibration"]*60+["test"]*100+["sealed"]*531
    for k,group in zip(order,codes,strict=True):
        item=eligible[k]
        require("/Normal EDF Files/" in item.filename,"unexpected source")
        out[k]=dict(id=k,split=group,abnormal=0,crc=item.CRC,size=item.file_size)
    require(Counter(r["split"] for r in out.values())==dict(fit=145,selection=42,calibration=72,test=124,sealed=531),"allocation")
    return [out[k] for k in sorted(out)]


def make(root):
    history=private(root/"inherited")
    _,fs,end,ann,tail=init(history)
    # Study 05 roster contains the 113 abnormal and 48 additional controls.
    # Reconstruct ALL 04 exclusions, including its original 113 controls.
    from routine04 import assignments
    from acquire05 import roles
    old=assignments(fs,ann)
    used={**roles(old,fs),**old}
    for k,r in used.items():
        if r["abnormal"]:
            r.update(crc=fs[k].CRC,size=fs[k].file_size)
    plan=assign(used,fs)
    dest=root/"roster.json"
    if dest.exists():
        require(json.loads(dest.read_text())==plan,"roster changed")
    else:
        write(dest,plan)
    return plan,fs,end,ann,tail


def stage_rows(root,stage):
    require(stage in ("development","assessment"),"stage")
    plan=json.loads((root/"roster.json").read_text())
    require(len({r["id"] for r in plan})==len(plan)==914,"duplicate or missing allocation")
    groups=SPLITS[:3] if stage=="development" else ("test",)
    return [v for v in plan if v["split"] in groups]


def stamps(root):
    return dict(plan=hashed(root/"roster.json"),code=hashed(Path(__file__)),prior=hashed(root/"study05.zip"),
                directory=CENTRAL,extract=pin(),reader=hashed(Path(acquire05.__file__)),
                features=hashed(Path(features05.__file__)),protocol=hashed(HERE/"PLAN.md"))


def reduce(raw,rows):
    # Reject unsupported sample rates before measuring signal shape.
    f,c,n,period,h=header(raw)
    labels=[k.upper().strip(".") for k in f[0]]
    require(all(labels.count(k)==1 for k in LEADS),"missing or ambiguous lead")
    require(all(c[labels.index(k)]==period*200 for k in LEADS),"unsupported sampling rate")
    x,clip,sources=decoded(raw)
    d=build(x,clip)
    y=conservative(rows,len(x))
    tags,hits=spatial(rows,y)
    sparse=(tags>0)&(np.array([int(v).bit_count() for v in tags])<=4)&d["clean"]
    signal=sha("".join(sha(x[:,j].astype("<f4").tobytes()) for j in range(19)).encode())
    arrays=dict(X=d["X"],clean=d["clean"],y=y,tags=tags,sparse=sparse,lead=d["lead"][sparse])
    return arrays,dict(signal=signal,windows=len(x),clean=int(d["clean"].sum()),sources=sources,hits=hits)


def collect(root,stage,workers):
    if stage=="assessment":
        from fit06 import frozen
        frozen(root)
    prior(root)
    plan,fs,end,ann,tail=make(root)
    cache=private(root/"cache")
    rows=stage_rows(root,stage)
    inputs=stamps(root)
    def one(row):
        k=row["id"]
        path=cache/f"{k}.npz"
        meta=cache/f"{k}.json"
        token=sha(json.dumps([inputs,row],sort_keys=True).encode())
        if meta.exists():
            r=json.loads(meta.read_text())
            require(token==r["token"] and ("reject" in r or hashed(path)==r["hash"]),"stale cache")
            return r
        member=fs[k]
        lo=member.header_offset
        with ZipFile(Blocks(tail,fetch(lo,end[lo]),lo)) as z:
            raw=z.read(member.filename)
        require(len(raw)==row["size"],"uncompressed size")
        r=dict(row=row,token=token,digest=sha(raw))
        with LIMIT:
            try:
                arrays,info=reduce(raw,ann.get(k,[]))
            except ValueError as e:
                if str(e) not in ("unsupported sampling rate","unknown calibration or sample rate",
                         "insufficient clean epochs","missing or ambiguous lead","unverified format",
                         "unsupported acquisition band","invalid amplitude scale","duration"):
                    raise
                r.update(reject=str(e))
            else:
                np.savez(path,**arrays)
                r.update(**info,hash=hashed(path))
        write(meta,r)
        return r
    start=time.monotonic()
    print(stage,len(rows),"sealed",sum(v["split"]=="sealed" for v in plan),flush=True)
    out=[]
    errors=[]
    with ThreadPoolExecutor(workers) as pool:
        tasks={pool.submit(one,r):r for r in rows}
        for fut in as_completed(tasks):
            try:
                out.append(fut.result())
            except Exception as exc:
                errors.append((tasks[fut]["id"],type(exc).__name__,str(exc)[:65]))
                print("failure",errors[-1][1:],flush=True)
            if (len(out)+len(errors))%10==0:
                print("verified",len(out),"elapsed",round(time.monotonic()-start),flush=True)
    if errors:
        raise RuntimeError(errors)
    out.sort(key=lambda v:v["row"]["id"])
    check_unique(out+(json.loads((root/"development.json").read_text())["records"] if stage=="assessment" else []))
    valid=[v for v in out if "reject" not in v]
    write(root/(stage+".json"),dict(records=out,inputs=inputs,gate=ledgers(valid)))
    print(stage,"accepted",len(valid),"rejected",Counter(v["reject"] for v in out if "reject" in v))


def load(root,stage):
    doc=json.loads((root/(stage+".json")).read_text())
    inputs=stamps(root)
    require(inputs==doc["inputs"] and inputs["prior"]==OLD,"input hash mismatch")
    records=doc["records"]
    require([v["row"] for v in records]==stage_rows(root,stage),"changed partition")
    check_unique(records+(json.loads((root/"development.json").read_text())["records"] if stage=="assessment" else []))
    valid=[v for v in records if "reject" not in v]
    require(ledgers(valid)==doc["gate"],"compatibility")
    result=[]
    for v in valid:
        row=v["row"]
        path=root/"cache"/(str(row["id"])+".npz")
        require(v["token"]==sha(json.dumps([inputs,row],sort_keys=True).encode()) and hashed(path)==v["hash"],"descriptor digest")
        with np.load(path,allow_pickle=False) as q:
            r=dict(q)
        require(np.isfinite(r["X"]).all(1).tolist()==r["clean"].tolist() and int(r["clean"].sum())==v["clean"],"quality mismatch")
        require(row["abnormal"] or np.all(r["y"]==-1),"normal file labelled by epoch")
        result.append(dict(**row,**r,hits=v["hits"]))
    return result


if __name__=="__main__":
    os.umask(0o077)
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("stage",choices=("development","assessment"))
    ap.add_argument("root")
    ap.add_argument("--workers",type=int,choices=range(1,9),default=6)
    args=ap.parse_args()
    collect(private(args.root),args.stage,args.workers)
