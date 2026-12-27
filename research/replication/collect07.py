"""Split before extraction. Keep verified derived descriptors in the private workspace only."""
import argparse
from concurrent.futures import ThreadPoolExecutor,as_completed
import os
import json
from pathlib import Path
import numpy as np
from read07 import (HERE,require,hashed,sha,write,private,predecessor,inventory,PARTS,stamp,ages,
                    get,assets,dutch,american,ledgers)


def distinct(rows):
    for field in ("signal",):
        values=[r[field] for r in rows if field in r]
        require(len(values)==len(set(values)),"duplicate waveform")
    ids=[r["row"]["id"] for r in rows]
    require(len(ids)==len(set(ids)),"duplicate allocation")
    for i in (0,1):
        vals=[r["lead_hashes"][i] for r in rows if "lead_hashes" in r]
        require(len(vals)==len(set(vals)),"duplicate EEG lead")


def preceding(root,stage):
    out=[]
    for part in PARTS:
        if part==stage:
            break
        out+=json.loads((root/(part+".json")).read_text())["records"]
    return out


def source(root):
    return stamp(root)|dict(collector=hashed(Path(__file__)))


def collect(root,stage,workers):
    predecessor(root)
    if stage!="development":
        from fit07 import frozen
        frozen(root)
    plan,files=inventory(root)
    age=ages(files) if stage=="external" else {}
    cases=[r for r in plan if r["split"] in PARTS[stage]]
    inputs=source(root)
    cache=private(root/"cache")
    def one(row):
        key=row["id"]
        p=cache/(key+".npz")
        m=cache/(key+".json")
        token=sha(json.dumps([row,inputs],sort_keys=True).encode())
        if m.exists():
            d=json.loads(m.read_text())
            require(d["token"]==token and d["row"]==row and ("exclude" in d or d["hash"]==hashed(p)),"cache")
            return d
        site=row["site"]
        paths=assets(row)
        payload=[get(site,path,digest) for path,digest in zip(paths,row["hashes"],strict=True)]
        entry=dict(row=row,token=token,age=age.get(key))
        try:
            arr,info=(dutch if site=="nl" else american)(*payload,key)
            entry.update(info)
            if info["usable"]<30:
                entry["exclude"]="insufficient usable time"
            else:
                np.savez_compressed(p,**arr)
                entry["hash"]=hashed(p)
        except ValueError as e:
            if str(e) not in {"unknown calibration or sample rate","unsupported acquisition band","missing or nonunique lead",
                              "US conversion","US montage","unknown annotation","clock or scoring channel",
                              "stage conflict","unparsed stage","stages beyond file","duration","unexpected EDF"}:
                raise
            entry["exclude"]=str(e)
        write(m,entry)
        return entry
    rows={}
    with ThreadPoolExecutor(workers) as pool:
        tasks={pool.submit(one,r):r for r in cases}
        for j,task in enumerate(as_completed(tasks),1):
            r=task.result()
            rows[r["row"]["id"]]=r
            if j==1 or j%5==0 or j==len(cases):
                print(stage,j,len(cases),"excluded",sum("exclude" in x for x in rows.values()),flush=True)
    records=[rows[r["id"]] for r in cases]
    distinct(records+preceding(root,stage))
    gate=ledgers([r for r in records if "exclude" not in r])
    doc=dict(inputs=inputs,records=records,gate=gate)
    dest=root/(stage+".json")
    if dest.exists():
        require(json.loads(dest.read_text())==doc,"frozen manifest")
    else:
        write(dest,doc)


def load(root,stage):
    plan,_=inventory(root)
    doc=json.loads((root/(stage+".json")).read_text())
    records=doc["records"]
    require(doc["inputs"]==source(root) and [r["row"] for r in records]==
            [r for r in plan if r["split"] in PARTS[stage]],"stale partition")
    distinct(records+preceding(root,stage))
    good=[r for r in records if "exclude" not in r]
    require(doc["gate"]==ledgers(good),"compatibility")
    data=[]
    for r in good:
        p=root/"cache"/(r["row"]["id"]+".npz")
        require(hashed(p)==r["hash"],"stale descriptors")
        with np.load(p,allow_pickle=False) as f:
            a=dict(f)
        n=len(a["y"])
        require(a["wide"].shape==(n,24) and a["narrow"].shape==(n,20)
                and np.isfinite(a["wide"][a["ok"]]).all() and np.isfinite(a["narrow"][a["ok"]]).all()
                and int((a["ok"]&(a["y"]>=0)).sum())==r["usable"],"quality changed")
        data.append(dict(**r["row"],**a,age=r["age"]))
    return data


if __name__=="__main__":
    os.umask(0o077)
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("stage",choices=list(PARTS))
    ap.add_argument("root")
    ap.add_argument("--workers",type=int,choices=[1,2,3],default=2)
    a=ap.parse_args()
    collect(private(a.root),a.stage,a.workers)
