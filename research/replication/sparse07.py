"""Compare annotation-blind review priorities on previously analysed NMT recordings only."""
from pathlib import Path
from zipfile import ZipFile
from concurrent.futures import ThreadPoolExecutor
import io
import json
import os
import sys
import numpy as np
from scipy.stats import rankdata
import torch
from read07 import require,hashed,sha,private,write,ledgers,predecessor,HERE
from ingest06 import init,reduce,Blocks,fetch,check_unique
import context06
from context06 import Context,windows,logits,scaled,prob,binary
from evaluate06 import exact,ratio


def prioritise(scores,clock,mode,percent):
    require(scores.shape==(len(clock),3) and np.isfinite(scores).all() and len(clock)>0
            and np.all(np.diff(clock)>0) and mode in ("any","combined","spaced") and percent in (2,5,10),"rank inputs")
    n=int(np.ceil(len(clock)*percent/100))
    if mode=="any":
        order=np.argsort(-scores[:,0],kind="stable")
    else:
        ranks=rankdata(-scores,axis=0)
        order=np.lexsort((clock,ranks.sum(1),ranks.min(1)))
    take=np.zeros(len(clock),bool)
    if mode=="spaced":
        free=np.ones(len(clock),bool)
        for i in order:
            if free[i]:
                take[i]=True
                free[abs(clock-clock[i])<3]=False
            if take.sum()==n:
                break
    take[order[~take[order]][:n-take.sum()]]=True
    require(take.sum()==n,"review budget")
    return take


def extract(root):
    d=private(root/"nmt")
    plan,fs,end,ann,tail=init(private(d/"plan"))
    cases=[r for r in plan.values() if r["split"]=="test"]
    require(len(cases)==24 and all(r["abnormal"] for r in cases),"annotated comparison only")
    def one(row):
        k=row["id"]
        member=fs[k]
        lo=member.header_offset
        with ZipFile(Blocks(tail,fetch(lo,end[lo]),lo)) as z:
            raw=z.read(member.filename)
        require(len(raw)==row["size"],"source length")
        arr,info=reduce(raw,ann[k])
        return dict(row=row,**info),arr
    with ThreadPoolExecutor(2) as pool:
        pairs=list(pool.map(one,cases))
    meta=[r for r,_ in pairs]
    check_unique(meta)
    write(d/"manifest.json",dict(records=meta,compatibility=ledgers(meta)))
    return pairs


def summary(pairs,scores,mode,percent):
    values=[]
    for (meta,a),s in zip(pairs,scores,strict=True):
        keep=a["clean"]
        pick=np.zeros_like(keep)
        pick[keep]=prioritise(s,np.flatnonzero(keep),mode,percent)
        y=a["y"]
        known=(y>0)&keep
        sparse=a["sparse"]&known
        tags=[ix for k,ix in meta["hits"] if ix and keep[ix].any()]
        values.append([pick.sum(),keep.sum(),(pick&known).sum(),known.sum(),(pick&sparse).sum(),sparse.sum(),
                      sum(pick[v].any() for v in tags),len(tags),sum(pick&~np.r_[False,pick[:-1]]),
                      (pick&(y<0)).sum(),(pick&(y==1)).sum(),(pick&(y==2)).sum()])
    count,n,h,truth,sp,st,row,nr,episodes,unknown,sharp,delta=np.array(values,int).T
    pos=truth>0
    rare=pos&(truth/n<=.05)
    return dict(files=len(pairs),epochs=int(count.sum()),seconds=int(count.sum()*2),runs=int(episodes.sum()),
          captured=ratio(h,truth),sparse=ratio(sp,st),rows=ratio(row,nr),people=exact(int((h>0).sum()),int(pos.sum())),
          rare_people=exact(int((h[rare]>0).sum()),int(rare.sum())),rare_windows=ratio(h[rare],truth[rare]),
          uncertain=int(unknown.sum()),sharp=int(sharp.sum()),delta=int(delta.sum()))


def run(root):
    predecessor(root)
    with ZipFile(root/"study06.zip") as f:
        doc=json.loads(f.read("temporal/lock.json"))
        state=f.read("temporal/context.pt")
        require(sha(state)==doc["state"] and doc["code"]==hashed(Path(context06.__file__)),"locked CNN")
        net=Context()
        net.load_state_dict(torch.load(io.BytesIO(state),map_location="cpu",weights_only=True))
        net.eval()
    pairs=extract(root)
    scores=[]
    for _,a in pairs:
        mask=a["clean"]
        z=np.zeros_like(a["X"])
        z[mask]=scaled(a["X"][mask],doc["scale"])[0]
        u=logits(net,windows(z,mask))
        scores.append(np.column_stack([prob(binary(u[:,j]),cal)[:,1] for j,cal in enumerate(doc["calibration"])]))
    results={str(p):{m:summary(pairs,scores,m,p) for m in ("any","combined","spaced")} for p in (2,5,10)}
    c=results["5"]["any"]
    require((c["captured"]["count"],c["captured"]["n"],c["epochs"],c["sparse"]["n"])==(249,1473,780,13),"replication")
    write(root/"sparse.json",dict(results=results,clinical_output="abstain",script=hashed(Path(__file__)),
           protocol=hashed(HERE/"SPARSE.md"),manifest=hashed(root/"nmt/manifest.json"),study=hashed(root/"study06.zip")))
    for k,r in results["5"].items():
        print(k,r["captured"]["count"],r["sparse"]["count"],r["people"]["count"],r["rare_people"],r["runs"])


if __name__=="__main__":
    os.umask(0o077)
    torch.set_num_threads(2)
    run(private(sys.argv[1]))
