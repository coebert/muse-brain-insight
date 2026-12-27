"""NMT-Events retrieval and blind waveform staging. Do not copy private study directories."""
import sys
import os
import json
from zipfile import ZipFile
from pathlib import Path
import argparse
from concurrent.futures import ThreadPoolExecutor,as_completed
from collections import Counter
import numpy as np

HERE=Path(__file__).resolve().parent
if (HERE.parent/"events").is_dir():
    sys.path[:0]=[str(HERE.parent/k) for k in ("events","general")]
from routine04 import (inventory,Blocks,fetch,LEADS,CENTRAL,metadata,ledgers,sha,pin,
                       header,channel,private,write,measure)
from nmt04 import conservative,bounds
from learn import hashed

PREVIOUS="92fda75c2cbc1afe277e370249995a2e5632e437bfe641bc5dc185977a70b96d"
OLD_ROSTER="a0556cd6ea1147f59051ab1e2ac2d4d5ff32df1b6a43e54c0d1224fe588115da"
SEED=2705


def roles(plan,fs):
    """Keep inherited groups. No previously considered normal record is eligible as a fresh negative."""
    new=sorted(set(fs)-set(plan),key=lambda k:sha(f"negative05|{k}".encode()))
    if len(new)!=849 or any("/Normal EDF Files/" not in fs[k].filename for k in new):
        raise ValueError("changed normal inventory")
    ids={k:row.copy() for k,row in plan.items() if row["abnormal"]}
    for k in new[:48]:
        ids[k]=dict(id=k,split="negative",abnormal=0,crc=fs[k].CRC,size=fs[k].file_size)
    if Counter(r["split"] for r in ids.values())!=dict(fit=65,selection=12,calibration=12,test=24,negative=48):
        raise ValueError("changed partition")
    return ids


def init(root):
    plan,fs,end,ann,tail=inventory()
    if sha((json.dumps([plan[k] for k in sorted(plan)],sort_keys=True,indent=2)+"\n").encode())!=OLD_ROSTER:
        raise ValueError("changed source roster")
    rows=roles(plan,fs)
    p=root/"roster.json"
    roster=[rows[k] for k in sorted(rows)]
    if p.exists() and json.loads(p.read_text())!=roster:
        raise ValueError("assignment mismatch")
    if not p.exists():
        write(p,roster)
    return rows,fs,end,ann,tail


def decoded(raw):
    f,c,n,period,h=header(raw)
    if b"anonymous" not in raw[8:88].lower().split() or raw[192:197].strip():
        raise ValueError("unverified format")
    if period!=1 or not 10<=n<=18000:
        raise ValueError("duration")
    frame=np.frombuffer(raw,offset=h,dtype="<i2").reshape(n,int(c.sum()))
    sources={}
    shape=[]
    rails=[]
    for name in LEADS:
        x,rail,filters=channel(f,c,frame,period,name,200)
        src=metadata(name,200,filters)
        src["note"]+=" No absolute amplitude outputs. Recorded gain not verified."
        sources[sha(json.dumps(src,sort_keys=True).encode())]=src
        length=n//2
        shape.append(x[:length*400].reshape(length,400))
        rails.append(rail[:length*400].reshape(length,400).any(1))
    return np.stack(shape,1),np.stack(rails,1),sources


def retrieve(root,stage,threads):
    # Keep digital readings only in the private local study cache. No original header fields.
    if stage!="development" and not (root/"model/lock.sha256").is_file():
        raise ValueError("freeze before evaluation")
    rows,fs,end,ann,tail=init(root)
    work=root/"waves"
    work.mkdir(mode=0o700,exist_ok=True)
    keys=sorted(k for k,v in rows.items() if (v["split"] in ("fit","selection","calibration"))==(stage=="development"))
    def one(k):
        item=rows[k]
        token=sha(json.dumps([item,sha(Path(__file__).read_bytes()),pin(),CENTRAL],sort_keys=True).encode())
        data=work/f"{k}.npz"
        meta=work/f"{k}.json"
        if meta.exists():
            r=json.loads(meta.read_text())
            if token!=r["input"] or ("rejected" not in r and hashed(data)!=r["hash"]):
                raise ValueError("staging mismatch")
            return r
        f=fs[k]
        lo,hi=f.header_offset,end[f.header_offset]
        with ZipFile(Blocks(tail,fetch(lo,hi),lo)) as z:
            raw=z.read(f.filename)
        if len(raw)!=item["size"]:
            raise ValueError("member size mismatch")
        record=dict(row=item,input=token,digest=sha(raw))
        try:
            x,clip,sources=decoded(raw)
            # Old, fixed quality screen and identical window grid.
            old,info=measure(raw,ann.get(k,[]))
        except ValueError as e:
            record.update(rejected=str(e))
        else:
            # Lossless digital codes plus verified source scaling parameters.
            # No patient fields, header dates, path strings, absolute clocks or free text.
            f,c,n,period,h=header(raw)
            frame=np.frombuffer(raw,offset=h,dtype="<i2").reshape(n,int(c.sum()))
            codes=[]
            scales=[]
            for name in LEADS:
                j=[s.upper().strip(".") for s in f[0]].index(name)
                a=int(c[:j].sum())
                codes.append(frame[:len(x)*2,a:a+200].reshape(len(x),400))
                scales.append([float(v[j]) for v in f[3:7]])
            nd=dict(codes=np.stack(codes,1),scales=np.array(scales),clip=clip,base=old["X"],
                    clean=old["clean"],y=conservative(ann.get(k,[]),len(x)))
            if not np.array_equal(restore(nd),x):
                raise ValueError("staging round trip")
            np.savez(data,**nd)
            record.update(sources=sources,signal=info["signal"],hash=hashed(data),
                          windows=len(x),clean=int(old["clean"].sum()))
        write(meta,record)
        return record
    out=[]
    errors=[]
    with ThreadPoolExecutor(threads) as pool:
        tasks={pool.submit(one,k):k for k in keys}
        for q in as_completed(tasks):
            try:
                out.append(q.result())
            except Exception as exc:
                errors.append((tasks[q],type(exc).__name__,str(exc)[:80]))
            if len(out)%10==0:
                print(stage,len(out),"verified",flush=True)
    if errors:
        raise RuntimeError(errors)
    out.sort(key=lambda r:r["row"]["id"])
    check_unique(out)
    valid=[v for v in out if "rejected" not in v]
    write(root/(stage+".json"),dict(records=out,gate=ledgers(valid),source=pin()))
    print("accepted",len(valid),"exclusions",Counter(v["rejected"] for v in out if "rejected" in v))


def restore(arr):
    data=[]
    for j,scale in enumerate(arr["scales"]):
        lo,hi,a,b=map(float,scale)
        if not np.isfinite(scale).all() or not (lo<hi and -32768<=a<b<=32767):
            raise ValueError("incompatible scaling")
        data.append((arr["codes"][:,j].astype(np.float32)-a)*((hi-lo)/(b-a))+lo)
    return np.stack(data,axis=1)


def check_unique(records):
    for name in ("digest","signal"):
        keys=[r[name] for r in records if name in r]
        if len(set(keys))!=len(keys):
            raise ValueError("repeated recordings")
    ids=[r["row"]["id"] for r in records]
    if len(set(ids))!=len(ids):
        raise ValueError("participant overlap")


if __name__=="__main__":
    os.umask(0o077)
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("stage",choices=("development","assessment"))
    ap.add_argument("root",type=Path)
    ap.add_argument("--threads",type=int,choices=range(1,7),default=5)
    args=ap.parse_args()
    retrieve(private(args.root),args.stage,args.threads)
