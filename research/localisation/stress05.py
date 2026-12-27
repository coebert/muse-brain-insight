"""Two separate public task experiments and stress tests of frozen NMT scores."""
import json
import os
import sys
from pathlib import Path
import numpy as np
from scipy.stats import rankdata
from sklearn.metrics import roc_auc_score,average_precision_score
from acquire05 import private,hashed,write,ledgers,SEED
from features05 import build,NAMES
from external05 import MOTOR,REST,PINS,require
from fit05 import frozen,score,scaled,train,calibrate_model,balanced,support,TASKS
from scoring import metrics,interval

HEADS={"eyes":["posterior "+n for n in NAMES[:11]]+["central "+n for n in NAMES[:11]],
       "jaw":["paired frontal "+name for name in ["delta","theta","alpha","beta","30-45","edge","entropy",
                    "difference","crest","agreement","fast_asymmetry"]]}
ALL=(*TASKS,"old")


def ci(x):
    x=np.asarray(x,float)
    if not len(x):
        return dict(people=0,mean=None,ci=None)
    a=np.random.default_rng(SEED).choice(x,(2000,len(x)),replace=True).mean(1) if len(x)>1 else None
    return dict(people=len(x),mean=float(x.mean()),ci=np.quantile(a,[.025,.975]).tolist() if a is not None else None)


def frontal(x,clip):
    if x.shape[1:]!=(2,400) or clip.shape!=x.shape[:2]:
        raise ValueError("frontal pair required")
    a=x.astype(float)
    z=(a-a.mean(-1,keepdims=True))/np.maximum(a.std(-1,keepdims=True),1e-12)
    agreement=(z[:,0]*z[:,1]).mean(1)
    ok=(np.isfinite(z).all((1,2))&(~clip.any(1))&(np.max(abs(z),axis=(1,2))<12)&(abs(agreement)<.999999)
        &((np.diff(z,axis=2)!=0).sum(-1).min(1)>40))
    band=np.arange(1,90)*.5
    s=abs(np.fft.rfft(z*np.hanning(400),axis=2)[:,:,1:90])**2
    p=s/np.maximum(s.sum(2,keepdims=True),1e-12)
    fractions=[p[:,:,(band>=a)&(band<b)].sum(2) for a,b in ((.5,4),(4,8),(8,13),(16,30),(30,45))]
    edge=band[(p.cumsum(2)>=.95).argmax(2)]/45
    entropy=-(p*np.log(p+1e-12)).sum(2)/np.log(len(band))
    v=np.mean(abs(np.diff(z,axis=2)),axis=2)
    feats=np.column_stack([f.mean(1) for f in (*fractions,edge,entropy,v,np.max(abs(z),axis=2))]+
                          [agreement,abs(fractions[-1][:,0]-fractions[-1][:,1])])
    return feats,ok


def matched(ok):
    if len(ok) not in (40,60):
        raise ValueError("unmatched")
    return np.tile(np.all(ok.reshape(-1,20),axis=0),len(ok)//20)


def verify(root,db):
    path=root/db
    m=json.loads((path/"index.json").read_text())
    plan=json.loads((path/"plan.json").read_text())
    require(sorted(plan,key=lambda j:j["path"])==[r["job"] for r in m["records"]],"roster")
    require(m["pin"]==PINS[db] and ledgers(m["records"])==m["gate"],"study check")
    require(not any("rejected" in r for r in m["records"]),"missing study records")
    require(len({r["signal"] for r in m["records"]})==len(plan),"duplicate recordings")
    roles=set((j["id"],j["split"]) for j in plan)
    require(len(roles)==len({j["id"] for j in plan})==(48 if db==REST else 30),"participant overlap")
    if db==REST:
        # Divide the 16 reference participants per group, keeping eight assessment participants separate.
        for group in ("20-35","60-80"):
            fit=[j for j in plan if j["group"]==group and j["split"]=="fit"]
            require(len(fit)==16,"age partition")
            for j in fit[-4:]:
                j["split"]="calibration"
        for r in m["records"]:
            r["job"]=next(j for j in plan if j["path"]==r["job"]["path"])
    return m["records"]


def cohorts(root,stage):
    rows=[]
    for db in (MOTOR,REST):
        for item in verify(root,db):
            job=item["job"]
            if (job["split"]=="test")!=(stage=="test"):
                continue
            if stage!="test" and db==MOTOR and (job["device"]!="DSI" or job["task"]!="BT"):
                continue
            p=root/db/(job["path"].split("/")[-1]+".npz")
            require(hashed(p)==item["hash"],"source changed")
            with np.load(p) as a:
                x,clip,y=a["x"],a["clip"],a["y"]
            if db==REST:
                feat,ok=build_rest(x,clip)
            else:
                feat,ok=frontal(x[:,:2],clip[:,:2])
            keep=matched(ok)
            rows.append(dict(**job,clean=ok,y=y,X=feat,keep=keep))
    return rows


def build_rest(x,clip):
    r=build(x,clip)
    a=r["lead"][:,:,:11]
    return np.column_stack((a[:,[8,9,6,7]].mean(1),a[:,[4,5]].mean(1))),r["clean"]


def join(rows):
    a=[(r["X"][r["keep"]],r["y"][r["keep"]],np.repeat(r["id"],r["keep"].sum()))
       for r in rows if r["keep"].any()]
    return [np.concatenate(v) for v in zip(*a)]


def inputs(root):
    return dict(code=hashed(Path(__file__)),core=hashed(root/"model/lock.json"),
                manifests=[hashed(root/db/key) for db in (REST,MOTOR) for key in ("index.json","plan.json")])


def fit(root):
    frozen(root)
    p=root/"tasks"
    p.mkdir(exist_ok=False)
    lock=dict(inputs=inputs(root),heads={},features=HEADS,clinical_output="abstain")
    rows=cohorts(root,"fit")
    for task,key in (("eyes","eyes"),("BT","jaw")):
        a,b=[join([r for r in rows if r["task"]==task and r["split"]==k]) for k in ["fit","calibration"]]
        x,y,g=a
        m=calibrate_model(train(x,y,balanced(y,g),"logistic"),*b)
        m["support"]={k:support(q[1],q[2]) for k,q in zip(["fit","calibration"],[a,b])}
        write(p/(key+".json"),m)
        lock["heads"][key]=hashed(p/(key+".json"))
        print(key,m["support"],m["calibration"])
    write(p/"lock.json",lock)
    (p/"lock.sha256").write_text(hashed(p/"lock.json")+"\n")


def models(root):
    path=root/"tasks"
    lock=json.loads((path/"lock.json").read_text())
    require(hashed(path/"lock.json")== (path/"lock.sha256").read_text().strip() and inputs(root)==lock["inputs"],"lock")
    out={}
    for k,h in lock["heads"].items():
        p=path/(k+".json")
        require(hashed(p)==h,"weights")
        out[k]=json.loads(p.read_text())
    return out


def task_stats(m,rows):
    x,y,g=join(rows)
    p=score(m,x)
    probs=np.column_stack((1-p,p))
    ids=np.unique(g)
    means=np.array([[p[(g==j)&(y==c)].mean() for c in [0,1]] for j in ids])
    r=dict(planned=len(rows),planned_windows=sum(len(q["y"]) for q in rows),
           quality_pass=int(sum(q["clean"].sum() for q in rows)),support=support(y,g),
           paired_order=int((means[:,1]>means[:,0]).sum()),pooled=metrics(y,probs),interval=interval(y,probs,g),
           within=ci([roc_auc_score(y[g==i],p[g==i]) for i in ids]),
           fraction_rest=ci([np.mean(p[(g==j)&(y==0)]>=.5) for j in ids]),
           fraction_cue=ci([np.mean(p[(g==j)&(y==1)]>=.5) for j in ids]),
           extreme=float(np.mean(scaled(x,m["scale"])[1]>.1)))
    return r


def external_stress(root,base):
    sets={}
    for db in (MOTOR,REST):
        for item in verify(root,db):
            j=item["job"]
            if j["device"]=="Muse2":
                continue
            path=root/db/(j["path"].split("/")[-1]+".npz")
            require(hashed(path)==item["hash"],"record")
            with np.load(path) as q:
                x,y,clip=q["x"],q["y"],q["clip"]
            group=j["group"] if db==REST else j["task"]
            result=sets.setdefault(group,dict(planned=0,windows=0,qc=0,paired=0,scores={k:[] for k in ALL}))
            result["planned"]+=1
            result["windows"]+=len(y)
            try:
                d=build(x,clip)
            except ValueError as exc:
                if str(exc)!="insufficient clean epochs":
                    raise
                continue
            result["qc"]+=int(d["clean"].sum())
            keep=matched(d["clean"])
            if not keep.any():
                continue
            result["paired"]+=int(keep.sum())
            for name in ALL:
                m=base[name]
                a=d["base" if name=="old" else "X"][keep]
                p=score(m,a)
                warn=(scaled(a,m["scale"])[1]>.1)
                flags=p>=m["cut"]
                f0,f1=[float(flags[y[keep]==c].mean()) for c in (0,1)]
                result["scores"][name].append([f0,f1,f1-f0,float(warn.mean()),float((p>=.5).mean())])
    for d in sets.values():
        for t,v in d["scores"].items():
            d["scores"][t]={k:ci(a) for k,a in zip(("baseline","condition","change","extreme","half"),zip(*v))}
    return sets


def evaluate(root):
    base=frozen(root)
    m=models(root)
    rows=cohorts(root,"test")
    result={}
    for group in ["all","20-35","60-80"]:
        batch=[r for r in rows if r["task"]=="eyes" and (group=="all" or r["group"]==group)]
        result[group]=task_stats(m["eyes"],batch)
    for device in ("DSI","Muse2"):
        for t in ("BT","EB"):
            result[device+"_"+t]=task_stats(m["jaw"],[r for r in rows if r["task"]==t and r["device"]==device])
    for name,s in result.items():
        print(name,s["support"],s["pooled"]["auroc"],s["pooled"]["cm"],flush=True)
    write(root/"stress.json",dict(tasks=result,external=external_stress(root,base),clinical_output="abstain"))


if __name__=="__main__":
    os.umask(0o077)
    {"fit":fit,"evaluate":evaluate}[sys.argv[1]](private(sys.argv[2]))
