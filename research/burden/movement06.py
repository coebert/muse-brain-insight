"""Ahn and Lee transfer audit using the identical study 05 splits and frontal lead pairs."""
import os
import json
import sys
from pathlib import Path
from zipfile import ZipFile
import numpy as np
from ingest06 import HERE,private,hashed,write,prior,require
from stress05 import verify,MOTOR,frontal,matched,task_stats,HEADS
from history_model import calibrate
from fit05 import raw,train,score,binary

DEVICES=("DSI","Muse2")
OPTIONS=("clench","blink_control")


def data(root,stage):
    out=[]
    for r in verify(root,MOTOR):
        j=r["job"]
        if (j["split"]=="test")!=(stage=="test"):
            continue
        p=root/MOTOR/(j["path"].split("/")[-1]+".npz")
        require(hashed(p)==r["hash"],"movement data")
        with np.load(p,allow_pickle=False) as f:
            a,ok=frontal(f["x"][:,:2],f["clip"][:,:2])
            out.append(dict(**j,y=f["y"],X=a,clean=ok,keep=matched(ok)))
    return out


def assemble(rows,control):
    blocks=[]
    for r in rows:
        if r["task"]!="BT" and not control:
            continue
        good=r["keep"]
        if not good.any():
            continue
        x=r["X"][good]
        y=r["y"][good] if r["task"]=="BT" else np.zeros(good.sum(),int)
        blocks.append([x,y,np.repeat(r["id"],len(x)),np.repeat(r["device"],len(x))])
    return [np.concatenate(v) for v in zip(*blocks)]


def weights(y,g,d):
    w=np.zeros(len(y))
    for j in np.unique(g):
        for k in (0,1):
            keep=(g==j)&(y==k)
            ds=np.unique(d[keep])
            require(len(ds)>0,"missing class")
            for dev in ds:
                ids=keep&(d==dev)
                w[ids]=1/(len(ds)*ids.sum())
    return w/w.mean()


def provenance(root):
    import external05,stress05
    return dict(previous=hashed(root/"study05.zip"),plan=hashed(root/MOTOR/"plan.json"),manifest=hashed(root/MOTOR/"index.json"),
              reader=hashed(Path(external05.__file__)),features=hashed(Path(stress05.__file__)),
              protocol=hashed(HERE/"MOVEMENT.md"),script=hashed(Path(__file__)))


def fit(root):
    prior(root)
    dev=data(root,"development")
    target=private(root/"movement")
    require(not (target/"lock.sha256").exists(),"locked")
    lock=dict(clinical_output="abstain",inputs=provenance(root),models={},features=HEADS["jaw"],
        montage=dict(DSI=["FP1","FP2"],Muse2=["AF7","AF8"]),calibration={})
    for opt in OPTIONS:
        x,y,g,d=assemble([r for r in dev if r["split"]=="fit"],opt=="blink_control")
        m=train(x,y,weights(y,g,d),"logistic")
        m["fit"]=dict(people=len(set(g)),counts=np.bincount(y).tolist())
        m["device_calibration"]={}
        for name in DEVICES:
            a,b,j,_=assemble([r for r in dev if r["split"]=="calibration" and r["device"]==name],False)
            require(len(set(j))>=2 and np.unique(b).size==2,"insufficient calibration")
            lock["calibration"][name]=dict(people=len(set(j)),counts=np.bincount(b).tolist())
            m["device_calibration"][name]=calibrate(binary(raw(m,a)),b)
        dest=target/(opt+".json")
        write(dest,m)
        lock["models"][opt]=hashed(dest)
    write(target/"lock.json",lock)
    (target/"lock.sha256").write_text(hashed(target/"lock.json")+"\n")


def frozen(root):
    prior(root)
    d=root/"movement"
    require(hashed(d/"lock.json")== (d/"lock.sha256").read_text().strip(),"movement lock")
    lock=json.loads((d/"lock.json").read_text())
    require(lock["inputs"]==provenance(root),"movement inputs")
    with ZipFile(root/"study05.zip") as z:
        old=json.loads(z.read("tasks/jaw.json"))
    models={"previous":{name:old for name in DEVICES}}
    for opt in OPTIONS:
        p=d/(opt+".json")
        require(hashed(p)==lock["models"][opt],"coefficients")
        m=json.loads(p.read_text())
        models[opt]={name:m|{"calibration":m["device_calibration"][name]} for name in DEVICES}
    return models


def evaluate(root):
    models=frozen(root)
    rows=data(root,"test")
    result=dict(clinical_output="abstain",model=hashed(root/"movement/lock.json"),methods={})
    for key,variant in models.items():
        result["methods"][key]={}
        for device in DEVICES:
            for task in ("BT","EB"):
                group=[r for r in rows if r["device"]==device and r["task"]==task]
                stats=task_stats(variant[device],group)
                if key=="previous" and task=="BT":
                    require(stats["pooled"]["cm"]==([[368,0],[35,149]] if device=="DSI" else [[266,64],[50,115]]),"study 05 mismatch")
                result["methods"][key][device+"_"+task]=stats
                print(key,device,task,stats["pooled"]["cm"],round(stats["pooled"]["auroc"],3))
    write(root/"movement.json",result)


if __name__=="__main__":
    os.umask(0o077)
    root=private(sys.argv[1])
    if not (root/"movement/lock.sha256").exists():
        fit(root)
    evaluate(root)
