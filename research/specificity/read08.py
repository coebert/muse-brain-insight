"""Study 08. Reserve and public source pins before any novel waveform is processed."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
import argparse
import json
import os
import sys
from zipfile import ZipFile
import io
import h5py
import numpy as np

HERE=Path(__file__).resolve().parent
if (HERE.parent/"replication").is_dir():
    sys.path.insert(0,str(HERE.parent/"replication"))
import read07
from read07 import (private,sha,hashed,write,ledgers,require,get,assets,ages,CODES,NAMES,
                    MANIFESTS,american,pin)
from collect07 import distinct
from boundary07 import edges
import boundary07
from fit07 import Causal
import torch

OLD="aeb69fcbe36b9cf0bcb91ad3c3997ea8908f14b88874c60a2f0cb800f9a35af8"
BANDS=("18-39","40-64","65+")
BASIC=("reference","causal","ordinary")
ALL=BASIC+("blend",)


def previous(root):
    path=root/"study07.zip"
    require(hashed(path)==OLD,"prior archive mismatch")
    with ZipFile(path) as z:
        study=json.loads(z.read("study.json"))
        for name in ["read07","boundary07","fit07","collect07","evaluate07","control07"]:
            require(study["scripts"][name+".py"]==hashed(Path(read07.__file__).parent/(name+".py")),"prior code mismatch")
        lock=json.loads(z.read("models/lock.json"))
        ctrl=json.loads(z.read("control/lock.json"))
        require(lock["clinical_output"]==ctrl["clinical_output"]=="abstain" and lock["features"]==NAMES,"prior scope")
        m={k:json.loads(z.read("models/"+k+".json")) for k in ("reference","causal")}
        m["ordinary"]=ctrl["ordinary"]
        nets={}
        for k,w,h in [("causal","models/causal.pt",lock["state"]),("ordinary","control/ordinary.pt",ctrl["state"])]:
            raw=z.read(w)
            require(sha(raw)==h,"prior state")
            net=Causal()
            net.load_state_dict(torch.load(io.BytesIO(raw),map_location="cpu",weights_only=True))
            nets[k]=net.eval()
        return m,nets,lock["cuts"]|dict(ordinary=m["ordinary"]["cut"])


def band(age):
    require(isinstance(age,int) and 0<=age<=120,"age")
    if age<18:
        return None
    return BANDS[0] if age<40 else BANDS[1] if age<65 else BANDS[2]


def allocate(keys,age):
    require(len(keys)==len(set(keys))==994 and "tr03-0005" in keys and set(keys)==set(age),"source keys")
    old=sorted(set(keys)-{"tr03-0005"},key=lambda k:sha(("chin07|"+k).encode()))[:80]
    fresh=set(keys)-set(old)-{"tr03-0005"}
    plan=[]
    for label in BANDS:
        members=sorted((k for k in fresh if band(age[k])==label),key=lambda k:sha(("specificity08|"+k).encode()))
        require(len(members)>=60,"insufficient age support")
        for i,k in enumerate(members[:60]):
            plan.append(dict(id=k,age=age[k],group=label,site="us",split="calibration" if i<20 else "assessment"))
    require(len(plan)==len({r["id"] for r in plan})==180,"allocation")
    return plan,set(old)


def inventory(root):
    history=private(root/"origin")
    old,files=read07.inventory(history)
    p=history/"age-sex.csv"
    if not p.exists():
        p.write_bytes(get("us","age-sex.csv",files["us"]["age-sex.csv"]))
    require(hashed(p)==files["us"]["age-sex.csv"],"age hash")
    import csv
    a={r["Record"]:int(r["Age"]) for r in csv.DictReader(p.read_text().splitlines()) if r["Record"].startswith("tr")}
    plan,prior=allocate(list(a),a)
    require(prior=={r["id"] for r in old if r["site"]=="us"},"prior overlap")
    all_hashes=[files["us"][f"training/{k}/{k}.mat"] for k in a]
    require(len(set(all_hashes))==994,"duplicate source file")
    for r in plan:
        r["hashes"]=[files["us"][name] for name in assets(r)]
    roster=root/"allocation.json"
    if not roster.exists():
        write(roster,plan)
    require(json.loads(roster.read_text())==plan,"assignment changed")
    return plan


def provenance(root):
    app=Path(os.environ.get("MG_APP_ROOT",HERE.parents[1]))
    return dict(reader=hashed(Path(__file__)),prior=hashed(root/"study07.zip"),plan=hashed(HERE/"PLAN.md"),
                roster=hashed(root/"allocation.json"),release=MANIFESTS["us"][1],headers=pin(),
                source=hashed(Path(read07.__file__)),edge=hashed(Path(boundary07.__file__)),
                gate=hashed(app/"src/lib/eeg/harmonization.ts"))


def edge_labels(raw,y):
    with h5py.File(io.BytesIO(raw)) as f:
        group=f["data/sleep_stages"]
        before,after=edges(np.stack([group[k][0,:] for k in CODES]))
    require(np.array_equal(before,y),"stage disagreement")
    return after


def collect(root,stage,workers):
    previous(root)
    if stage=="assessment":
        from fit08 import frozen
        frozen(root)
    plan=inventory(root)
    chosen=[r for r in plan if r["split"]==stage]
    inputs=provenance(root)
    cache=private(root/"cache")
    def one(row):
        f=cache/(row["id"]+".npz")
        j=f.with_suffix(".json")
        token=sha(json.dumps([inputs,row],sort_keys=True).encode())
        if j.exists():
            d=json.loads(j.read_text())
            require(d["token"]==token and d["row"]==row and ("exclude" in d or d["hash"]==hashed(f)),"stale entry")
            return d
        payload=[get("us",path,digest) for path,digest in zip(assets(row),row["hashes"],strict=True)]
        r=dict(row=row,token=token)
        try:
            arr,meta=american(*payload,row["id"])
            arr["edge"]=edge_labels(payload[2],arr["y"])
            r.update(meta)
            if meta["usable"]>=30:
                np.savez_compressed(f,**arr)
                r["hash"]=hashed(f)
            else:
                r["exclude"]="insufficient usable epochs"
        except ValueError as e:
            if str(e) not in ("US montage","US conversion","duration","unsupported acquisition band"):
                raise
            r["exclude"]=str(e)
        write(j,r)
        return r
    present={}
    errors=[]
    with ThreadPoolExecutor(workers) as pool:
        tasks=[pool.submit(one,r) for r in chosen]
        for j,future in enumerate(as_completed(tasks),1):
            try:
                r=future.result()
                present[r["row"]["id"]]=r
            except Exception as exc:
                print("reader failure",type(exc).__name__,str(exc)[:58],flush=True)
                errors.append(exc)
            if j==1 or j%5==0:
                print(stage,j,"of",len(chosen),"exclusions",sum("exclude" in r for r in present.values()),flush=True)
    if errors:
        raise errors[0]
    rows=[present[r["id"]] for r in chosen]
    previous_rows=json.loads((root/"calibration.json").read_text())["records"] if stage=="assessment" else []
    distinct(rows+previous_rows)
    good=[r for r in rows if "exclude" not in r]
    doc=dict(inputs=inputs,records=rows,compatibility=ledgers(good))
    p=root/(stage+".json")
    if p.exists():
        require(json.loads(p.read_text())==doc,"manifest already frozen")
    else:
        write(p,doc)


def load(root,stage,edge=False):
    require(stage in ("calibration","assessment") and not (edge and stage=="calibration"),"phase")
    chosen=[r for r in inventory(root) if r["split"]==stage]
    doc=json.loads((root/(stage+".json")).read_text())
    rows=doc["records"]
    require(doc["inputs"]==provenance(root) and [r["row"] for r in rows]==chosen,"partition provenance")
    distinct(rows+(json.loads((root/"calibration.json").read_text())["records"] if stage=="assessment" else []))
    good=[r for r in rows if "exclude" not in r]
    require(ledgers(good)==doc["compatibility"],"compatibility changed")
    out=[]
    for r in good:
        p=root/"cache"/(r["row"]["id"]+".npz")
        require(hashed(p)==r["hash"],"cache digest")
        with np.load(p,allow_pickle=False) as z:
            a=dict(z)
        require(a["wide"].shape==(len(a["y"]),24) and np.isfinite(a["wide"][a["ok"]]).all()
                and int(((a["y"]>=0)&a["ok"]).sum())==r["usable"],"quality alignment")
        alt=a.pop("edge")
        if edge:
            a["y"]=alt
        out.append(r["row"]|a)
    return out


if __name__=="__main__":
    os.umask(0o077)
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("stage",choices=["calibration","assessment"])
    ap.add_argument("root")
    ap.add_argument("--workers",type=int,choices=[1,2,3,4],default=3)
    a=ap.parse_args()
    collect(private(a.root),a.stage,a.workers)
