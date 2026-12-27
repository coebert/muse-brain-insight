"""Post-assessment analyses. No retuning or promotion. No paralysis simulation."""
import json
import sys
import os
from pathlib import Path
import numpy as np
from sklearn.metrics import roc_auc_score,average_precision_score
from acquire05 import private,hashed,write,sha
from features05 import load,NAMES,SIDE
from fit05 import frozen,score,lead_fit,raw,marked,usable
from stress05 import models,verify,MOTOR,frontal,matched,ci,require
from results05 import group_mean


def motor_pairs(root,m):
    results={}
    for item in verify(root,MOTOR):
        j=item["job"]
        if j["split"]!="test" or j["task"]!="BT":
            continue
        p=root/MOTOR/(j["path"].split("/")[-1]+".npz")
        require(hashed(p)==item["hash"],"record")
        with np.load(p) as a:
            y=a["y"]
            x=a["x"][:,:2]
            clip=a["clip"][:,:2]
        f,ok=frontal(x,clip)
        # A severe band-removal sensitivity test confined to individual clean epochs.
        # This changes both muscle and neural signal, and is not evidence about NMB.
        freq=np.fft.rfftfreq(400,d=1/200)
        filtered=np.fft.irfft(np.fft.rfft(x,axis=-1)*(freq<30),n=400,axis=-1)
        a,valid=frontal(filtered,clip)
        results.setdefault(j["id"],{})[j["device"]]=(f,a,matched(ok&valid),y)
    measures=[]
    for pair in results.values():
        if len(pair)!=2:
            continue
        a,b=pair["DSI"],pair["Muse2"]
        # Same participant, cue number and phase in separate sessions, not simultaneous samples.
        keep=a[2]&b[2]
        if not keep.any():
            continue
        require(np.array_equal(a[3],b[3]),"phase mismatch")
        y=a[3][keep]
        d={"matched_windows":int(keep.sum())}
        for dev,(x,f,_,_) in pair.items():
            for k,v in (("native",x),("below30",f)):
                p=score(m,v[keep])
                for key,metric in (("rest",(p[y==0]>=.5).mean()),("cue",(p[y==1]>=.5).mean()),
                                   ("auroc",roc_auc_score(y,p))):
                    d[f"{dev}_{k}_{key}"]=float(metric)
        for k in ("cue","rest","auroc"):
            d["difference_"+k]=d["Muse2_native_"+k]-d["DSI_native_"+k]
        measures.append(d)
    return dict(people=len(measures),windows_per_device=sum(r["matched_windows"] for r in measures),
                results={n:ci([r[n] for r in measures]) for n in measures[0] if n!="matched_windows"})


def crossfit(rows):
    # Leave one development participant out. Never pool the test data or change the locked model.
    active=[r for r in rows if r["sparse"].any()]
    results=[]
    for case in active:
        train=[r for r in active if r["id"]!=case["id"]]
        ranker=lead_fit(train)
        z=case["lead"]
        n=len(z)
        s=raw(ranker,z.reshape(n*19,-1)).reshape(n,19)
        tag=marked(case["tags"][case["sparse"]])
        family=case["y"][case["sparse"]]
        rule=np.where((family==2)[:,None],z[:,:,0],z[:,:,NAMES.index("turn35")])
        hits=tag[np.arange(n),s.argmax(1)]
        simple=tag[np.arange(n),rule.argmax(1)]
        truth=tag@SIDE
        eligible=abs(truth)==tag.sum(1)
        side=np.sign(s[:,SIDE==1].max(1)-s[:,SIDE==-1].max(1))==np.sign(truth)
        results.append([family,hits,simple,tag.sum(1)/19,eligible,side,np.repeat(case["id"],n)])
    y,h,b,c,a,s,g=[np.concatenate(q) for q in zip(*results)]
    def summarize(m):
        return dict(windows=int(m.sum()),hits=int(h[m].sum()),ranker=group_mean(h[m],g[m]),
            baseline=group_mean(b[m],g[m]),chance=group_mean(c[m],g[m]),change=group_mean(h[m]-b[m],g[m]),
            side_windows=int((a&m).sum()),side=group_mean(s[a&m],g[a&m]))
    return {key:summarize((y>0) if i==0 else y==i) for i,key in enumerate(["all","sharp","delta"])}


def stress_gate(rows,m):
    # How much does abstaining for unusual features or a score near the cut protect against misses?
    results={}
    from fit05 import scaled
    for task in ("sharp","any","delta"):
        records=[]
        for r in rows:
            if not (r["y"]>0).any():
                continue
            ix,y=usable(r,task)
            if ix.any():
                x=r["X"][ix]
                p=score(m[task],x)
                records.append([y[ix],p,scaled(x,m[task]["scale"])[1]>.1])
        y,p,ood=[np.concatenate(a) for a in zip(*records)]
        cut=m[task]["cut"]
        warn=(abs(p-cut)<.05)|ood
        results[task]=dict(windows=len(y),warnings=int(warn.sum()),extreme=int(ood.sum()),
                   missed_positive_without_warning=int(((y==1)&(p<cut)&~warn).sum()),
                   positive=int(y.sum()),false_review_without_warning=int(((y==0)&(p>=cut)&~warn).sum()))
    return results


def run(root):
    a=models(root)
    m=frozen(root)
    d=dict(clinical_output="abstain",paired=motor_pairs(root,a["jaw"]),spatial=crossfit(load(root,"development")),
           warnings=stress_gate(load(root,"assessment"),m),script=hashed(Path(__file__)))
    write(root/"diagnostics.json",d)
    print(d["warnings"],flush=True)


if __name__=="__main__":
    os.umask(0o077)
    run(private(sys.argv[1]))
