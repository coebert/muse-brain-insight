"""Supplementary warning and intervention checks. Always withhold clinical output."""
from read10 import *
from release10 import verified
from fit10 import frozen,restore,assemble,project,within,design,stats,subset,rates
from evaluate10 import paired
import torch


def distance(x,centre,scale):
    require(np.isfinite(x).all() and np.min(scale)>0,"invalid novelty input")
    return np.sqrt(np.mean(((x-centre)/scale)**2,axis=1))


def shape(d):
    return design(d["wave"],"spectrum").astype(float)


def model_distance(root,dev):
    a,_=assemble(root,dev,"train","press")
    c,_=assemble(root,dev,"cal","press")
    v=shape(a)
    centre,scale=v.mean(0),np.maximum(v.std(0),1e-6)
    cut=np.quantile(distance(shape(c),centre,scale),.95)
    return dict(centre=centre.tolist(),scale=scale.tolist(),threshold=float(cut))


def restriction(root,d,meta):
    keep=np.ones(len(d["y"]),bool)
    for s in np.unique(d["file"]//2):
        m=metadata(root,meta[s])
        events=m["markers"]
        t=clock(events,True,m["hz"])
        extra=np.array([u for u,r in zip(t,events) if r["event_type"] in WORDS+ACT])
        buttons=np.array([u for u,r in zip(t,events) if r["event_type"]=="button_press"])
        for j in np.where(d["file"]//2==s)[0]:
            u=d["cue"][j]
            if near(u,extra,m["hz"],.0001,.8) or (not d["y"][j] and
                (u+m["hz"]>t[-1] or near(u,buttons,m["hz"],.8,1.0))):
                keep[j]=False
    return keep


def retain(mask,y,p,cut):
    return dict(retained=int(mask.sum()),withheld=int((~mask).sum()),withheld_presses=int(y[~mask].sum()),
                at_half=rates(y[mask],p[mask]>=.5) if mask.any() else None,
                at_balanced=rates(y[mask],p[mask]>=cut) if mask.any() else None)


def audit(root,model,site,lock,dist):
    rows=verified(root,site,False)
    d,counts=assemble(root,rows,"test" if site=="ustest" else "india","press")
    k=lock["tasks"]["press"]["chosen"]
    cuts=lock["tasks"]["press"]["specs"][k]["cuts"]
    require(k in ("wave","history"),"update intervention for linear inputs")
    p=project(model,d[k])
    z=distance(shape(d),np.array(dist["centre"]),np.array(dist["scale"]))
    novel=z>dist["threshold"]
    clear=(p<.4)|(p>.6)
    agree=(p>=cuts["fifth"])==(p>=cuts["balanced"])
    out=dict(n=len(p),warnings=int(novel.sum()),uncertain=int((~clear).sum()),
          primary=retain(clear&~novel,d["y"],p,cuts["balanced"]),
          agreement=retain(clear&~novel&agree,d["y"],p,cuts["balanced"]))
    for part in ("hide_end","hide_front"):
        x=d[k].copy()
        if part=="hide_end":x[:,:,-40:]=0
        else:x[:,:4]=0
        v=project(model,x)
        out[part]=dict(loss=paired(within(d,p),within(d,v)),within=stats(d,v)["within"],
                       changed_at_balanced=int(((p>=cuts["balanced"])!=(v>=cuts["balanced"])).sum()))
    if site=="ustest":
        mask=restriction(root,d,rows)
        out["strict"]=stats(subset(d,mask),p[mask])
        out["strict"]["balanced"]=rates(d["y"][mask],p[mask]>=cuts["balanced"])
    return out


def run(root):
    torch.set_num_threads(2)
    lock=frozen(root)
    model=restore(root,"press",lock["tasks"]["press"]["chosen"],lock)
    diag=model_distance(root,verified(root,"usdev",False))
    reports={k:audit(root,model,k,lock,diag) for k in ("ustest","intest")}
    write(root/"diagnostic.json",dict(version="10",clinical_output="abstain",clinical_use=False,results=reports,
        diagnostic=diag,lock=hashed(root/"model/lock.json"),reference=hashed(root/"results.json"),
        script=hashed(HERE/"audit10.py"),plan=hashed(HERE/"AUDIT.md")))
    print("warnings",{k:[v["n"],v["warnings"]] for k,v in reports.items()})


if __name__=="__main__":
    os.umask(0o077)
    run(private(sys.argv[1]))
