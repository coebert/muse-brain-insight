"""Stimulus and prior movement control. No EEG inputs, cue identity or future events."""
from read10 import *
from fit10 import assemble,frozen,provenance,calibrate,binary
from sklearn.linear_model import LogisticRegression
from scipy.special import expit


def context(cues,rows,hz):
    ts=clock(rows,True,hz)
    a=np.array([r["event_type"] for r in rows])
    show=np.isin(a,STIM+WORDS)
    mat=[]
    for t in cues:
        past=ts.searchsorted(t)
        lo=ts.searchsorted(t-1.84*hz)
        observed=a[lo:past]
        time=(t-ts[lo:past])/hz
        earlier=observed[show[lo:past]]
        vec=[float(t)/max(ts[-1],1),len(earlier)]
        for kinds in (("button_press",),WORDS,("high_tone",),("light_bar",),("low_tone",),("dark_bar",)):
            delays=time[np.isin(observed,kinds)]
            vec.extend((len(delays),float(delays.min()) if len(delays) else 2.))
        mat.append(vec)
    return np.array(mat)


def history(root,meta,d):
    x=np.full((len(d["y"]),14),np.nan)
    for i in np.unique(d["file"]//2):
        use=d["file"]//2==i
        m=metadata(root,meta[i])
        x[use]=context(d["cue"][use],m["markers"],m["hz"])
    require(np.isfinite(x).all(),"incomplete context")
    return x


def logit(x,model):
    return ((x-model["centre"])/model["scale"])@np.asarray(model["coef"])+model["intercept"]


def predict(x,model):
    a,b=model["mapping"]
    return expit(a*logit(x,model)+b)


def lock(root):
    require(not (root/"ustest_index.json").exists(),"control after assessment")
    l=frozen(root)
    rows=load(root,"usdev",False)
    params={}
    for task in ROLES:
        d,_=assemble(root,rows,"train",task)
        x=history(root,rows,d)
        a,b=x.mean(0),np.maximum(x.std(0),1e-5)
        reg=LogisticRegression(C=.05,max_iter=1000).fit((x-a)/b,d["y"])
        spec=dict(centre=a.tolist(),scale=b.tolist(),coef=reg.coef_[0].tolist(),intercept=float(reg.intercept_[0]))
        c,_=assemble(root,rows,"cal",task)
        spec["mapping"]=calibrate(binary(logit(history(root,rows,c),spec)),c["y"])
        params[task]=spec
        print("history control",task,len(x),flush=True)
    p=root/"model/control.json"
    write(p,dict(models=params,clinical_use=False,clinical_output="abstain",script=hashed(HERE/"context10.py"),
        research=hashed(root/"model/lock.json")))
    p.with_suffix(".sha256").write_text(hashed(p)+"\n")


def locked(root):
    p=root/"model/control.json"
    require(hashed(p)==p.with_suffix(".sha256").read_text().strip(),"control changed")
    doc=json.loads(p.read_text())
    require(doc["script"]==hashed(HERE/"context10.py") and doc["research"]==hashed(root/"model/lock.json"),"stale controls")
    return doc


if __name__=="__main__":
    os.umask(0o077)
    lock(private(sys.argv[1]))
