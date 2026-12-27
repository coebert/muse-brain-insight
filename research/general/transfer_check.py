"""Post-evaluation audit. Keep original full-file result and score time-aligned telemetry epochs separately."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import os
import re
import numpy as np
from cohorts import private, indexes, retrieve, sha, LEADS
from extract import header, stages, channel, metadata, descriptors, write, ledgers, HERE
from learn import hashed, Batch, load, logits, probabilities, verify_manifest
from history_model import raw, features, prob, scaler
from report import verified, subsets
from scoring import metrics, interval


def align(hyp,clock,total):
    # A terminal unlabelled tail is a missing observation, not evidence of wake.
    spans=re.findall(rb"\+(\d+)\x15(\d+)\x14([^\x14]+)\x14",hyp[header(hyp,True)[4]:])
    if not spans or any(int(a)%30 or int(n)%30 for a,n,_ in spans):
        raise ValueError("incomplete time grid")
    last=sum(int(v) for v in spans[-1][:2])
    if last>total or last<=0:
        raise ValueError("outside study recording")
    y=stages(hyp,clock,last//30)
    return np.pad(y,(0,total//30-len(y)),constant_values=-1)


def extract_one(root,index,row):
    db="sleep-edfx"
    hyp=retrieve(db,row["hyp"],index[db][row["hyp"]])
    source=retrieve(db,row["path"],row["digest"])
    f,c,n,period,h=header(source)
    frame=np.frombuffer(source,offset=h,dtype="<i2").reshape(n,int(c.sum()))
    if (period!=10 or f[0][-1]!="Marker" or f[2][-1]!="ID+M-E" or c[-1]!=100
            or [float(f[i][-1]) for i in range(3,7)]!=[-64.,63.,-64.,63.]):
        raise ValueError("unverified telemetry markers")
    y=align(hyp,source[168:184],n*10)
    count=len(y)
    meta={}
    clip=np.zeros(count,bool)
    bad_link=(frame[:count*3,-100:].reshape(count,-1)<0).any(1)
    x=[]
    for label in LEADS["sleep"]:
        s,rail,fil=channel(f,c,frame,period,label,100)
        m=metadata(label,100,fil)
        meta[sha(json.dumps(m,sort_keys=True).encode())]=m
        x.append(s[:count*3000].reshape(count,-1))
        clip |= rail[:count*3000].reshape(count,-1).any(1)
    voltage=np.stack(x,axis=1)
    arr,ok=descriptors(voltage,100,clip|bad_link|(y<0))
    out=root/"measurements"/(row["digest"]+".npz")
    np.savez(out,X=arr,y=y,clean=ok,mixed=np.zeros(count,bool),t=np.arange(count)*30,emg=np.full(count,np.nan))
    return dict(row=row,sources=meta,hash=hashed(out),windows=count,link_reject=int((bad_link&(y>=0)).sum()),
                signal=sha(b"".join(sha(v.astype("<f4").tobytes()).encode() for v in x)))


def run(root):
    lock,digest=verified(root)
    hist=root/"history"
    prior=json.loads((hist/"lock.json").read_text())
    if (hashed(hist/"lock.json")!=(hist/"lock.sha256").read_text().strip() or prior["main"]!=digest
            or hashed(HERE/"history_model.py")!=prior["code"]):
        raise ValueError("history provenance")
    development=verify_manifest(root,"develop")
    evaluation=verify_manifest(root,"evaluate")
    rows=[r["row"] for r in evaluation if r["row"]["split"]=="transfer"]
    if len(rows)!=12:
        raise ValueError("unexpected transfer cohort")
    folder=root/"timed"
    (folder/"measurements").mkdir(mode=0o700,parents=True,exist_ok=True)
    ix=indexes(root)
    with ThreadPoolExecutor(3) as pool:
        updated=list(pool.map(lambda r:extract_one(folder,ix,r),rows))
    signals=[r["signal"] for r in updated]
    prior_signals={r["signal"] for r in development+evaluation if "signal" in r and r["row"]["split"]!="transfer"}
    if len(set(signals))!=len(signals) or set(signals)&prior_signals:
        raise ValueError("duplicate acquisition")
    write(folder/"study.json",dict(harmonization=ledgers(updated),records=updated))
    b=Batch(folder,updated,"sleep","transfer")
    spec=lock["tasks"]["sleep"]
    obj=dict(main=digest,history_lock=hashed(hist/"lock.json"),reader=hashed(Path(__file__)),sample=b.info,
             telemetry_marker_exclusions=sum(r["link_reject"] for r in updated))
    for kind in ("linear","joint","history"):
        if kind=="history":
            settings=prior["tasks"]["sleep"]
            path=hist/"sleep.json"
            if hashed(path)!=settings["sha256"]:
                raise ValueError("altered model")
            z=raw(json.loads(path.read_text()),features(b,scaler(root,lock,"sleep")))
            p=prob(z,settings["params"])
        else:
            m=load(root/"frozen","sleep",kind,spec["models"][kind]["sha256"])
            p=probabilities(m,logits(m,b.X))
        obj[kind]=dict(**metrics(b.y,p),conditional_95=interval(b.y,p,b.ids),subgroups=subsets(b,p,spec))
    write(folder/"results.json",obj)
    print(obj["sample"],obj["telemetry_marker_exclusions"],obj["history"]["cm"])


if __name__=="__main__":
    os.umask(0o077)
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("directory")
    run(private(a.parse_args().directory))
