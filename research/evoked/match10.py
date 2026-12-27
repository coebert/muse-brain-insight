"""Post hoc pairing and extra-information diagnostics. No parameter feedback."""
from read10 import *
from fit10 import frozen,restore,assemble,project,within,estimate
from context10 import history,logit,locked
from evaluate10 import paired
from release10 import verified
from collections import defaultdict
from scipy.special import expit
from sklearn.linear_model import LogisticRegression
import torch


def patterns(root,rows,d):
    bins=defaultdict(list)
    for g in np.unique(d["file"]):
        m=metadata(root,rows[g//2])
        hz=m["hz"]
        a=m["markers"]
        t=clock(a,True,hz)
        for ix in np.where(d["file"]==g)[0]:
            j=t.searchsorted(d["cue"][ix])
            if j<2 or not d["eye_ok"][ix]:continue
            prev=tuple(z["event_type"] for z in a[j-2:j])
            if not set(prev)<=set(STIM):continue
            dt=np.diff(t[j-2:j+1])/hz
            if dt.min()<.18 or dt.max()>.85:continue
            bins[g,prev].append((ix,dt))
    return bins


def match(d,bins,caliper=.080):
    out=[]
    candidates=[]
    for b in bins.values():
        for i,u in b:
            if d["y"][i]!=1:continue
            for j,v in b:
                if d["y"][j]!=0 or np.max(abs(u-v))>caliper:continue
                candidates.append((float(np.linalg.norm(u-v)),i,j))
    used=set()
    for _,i,j in sorted(candidates):
        left,right=[(d["file"][a],d["block"][a]) for a in (i,j)]
        if left==right or used.intersection({left,right}):continue
        used.update((left,right))
        out.append((i,j))
    return out


def concordance(d,ij,scores):
    result={}
    for size in (1,4,8,16):
        groups=defaultdict(list)
        for i,j in ij:
            require(d["file"][i]==d["file"][j] and d["person"][i]==d["person"][j] and
                    d["y"][i]==1 and d["y"][j]==0,"unpaired contrast")
            groups[(d["person"][i],d["file"][i])].append((i,j))
        values=defaultdict(list)
        for (sub,f),pairs in groups.items():
            for i in range(0,len(pairs)-size+1,size):
                a,b=map(np.array,zip(*sorted(pairs)[i:i+size]))
                delta=scores[a].mean()-scores[b].mean()
                values[sub].append(float(delta>0)+.5*float(delta==0))
        if sum(len(x) for x in values.values()) and len(values)>=4:
            result[str(size)]=dict(comparisons=sum(len(x) for x in values.values()),
                               summary=estimate([np.mean(x) for x in values.values()]))
    return result


def prepare(root,rows,part,task,lock,controls):
    d,_=assemble(root,rows,part,task)
    model=lock["tasks"][task]["chosen"]
    h=logit(history(root,rows,d),controls["models"][task])
    e=project(restore(root,task,model,lock),d[model],True)
    d["inputs"]=np.column_stack((h,e))
    return d


def gain(d,cal):
    x=cal["inputs"]
    y=cal["y"]
    std=np.maximum(x.std(0),1e-6)
    a=(x-x.mean(0))/std
    b=(d["inputs"]-x.mean(0))/std
    ps=[]
    for width in (1,2):
        model=LogisticRegression(C=1.,max_iter=500).fit(a[:,:width],y)
        ps.append(model.predict_proba(b[:,:width])[:,1])
    diff=(ps[0]-d["y"])**2-(ps[1]-d["y"])**2
    parts=[float(np.mean(diff[d["person"]==s])) for s in np.unique(d["person"])]
    return dict(earlier=estimate(list(within(d,ps[0]).values())),combined=estimate(list(within(d,ps[1]).values())),
        extra=paired(within(d,ps[1]),within(d,ps[0])),brier_improvement=estimate(parts))


def report(root):
    torch.set_num_threads(2)
    lock=frozen(root)
    controls=locked(root)
    test=verified(root,"ustest")
    dev=verified(root,"usdev")
    results={}
    for name,task,part in [("press","press","test"),("focus","focus","test"),("control","focus","control"),("late","late","test")]:
        d=prepare(root,test,part,task,lock,controls)
        cal=prepare(root,dev,"cal",task,lock,controls)
        ij=match(d,patterns(root,test,d))
        scores=dict(ocular=project(restore(root,task,"ocular",lock),d["ocular"],True),
           history=expit(d["inputs"][:,0]),eeg=project(restore(root,task,"wave",lock),d["wave"]))
        result=dict(pairs=len(ij),matched_fraction=2*len(ij)/len(d["y"]),
            scores={k:concordance(d,ij,v) for k,v in scores.items()},increment=gain(d,cal))
        print(name,len(ij),result["scores"]["eeg"].get("1"),result["increment"]["extra"],flush=True)
        results[name]=result
    ext=verified(root,"intest")
    d,_=assemble(root,ext,"india","press")
    misses=sorted([int((d["y"][d["person"]==k]==0).sum()) for k in np.unique(d["person"])],reverse=True)
    write(root/"match.json",dict(version="10",clinical_use=False,clinical_output="abstain",exploratory=True,
       external=dict(nonzero=int(np.count_nonzero(misses)),omissions=sum(misses),top_three=sum(misses[:3])),
       plan=hashed(HERE/"MATCH.md"),script=hashed(HERE/"match10.py"),source=hashed(root/"results.json"),comparisons=results))


if __name__=="__main__":
    os.umask(0o077)
    report(private(sys.argv[1]))
