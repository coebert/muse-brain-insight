"""Evaluate frozen models offline. No routing into MindGuard, no diagnostic output."""
import argparse
import os
from collections import Counter
import json
from pathlib import Path
import numpy as np
import torch
from torch import nn
from scipy.stats import beta
from learn import (Batch,disjoint,verify_manifest,load,logits,probabilities,TASKS,K,sources,
                   hashed,standardize)
from scoring import metrics,interval,events
from cohorts import private,CLASSES,LEADS,SECONDS,RATE
from extract import write,FEATURES,VERSION


def verified(root):
    out=root/"frozen"
    digest=hashed(out/"lock.json")
    if digest!=(out/"lock.sha256").read_text().strip():
        raise ValueError("changed lock")
    lock=json.loads((out/"lock.json").read_text())
    if (lock["version"]!=VERSION or lock["code"]!=sources() or lock["partition"]!=hashed(root/"plan.json")
            or lock["development"]!=hashed(root/"develop.json")):
        raise ValueError("changed source, data or cohort")
    for t in TASKS:
        for kind,result in lock["tasks"][t]["models"].items():
            if hashed(out/(t+"-"+kind+".pt"))!=result["sha256"]:
                raise ValueError("model mismatch")
    return lock,digest


class Projection(nn.Module):
    def __init__(self,model,eyes):
        super().__init__()
        self.m=model
        self.eyes=eyes

    def forward(self,x):
        if self.eyes:
            z=self.m.scores(x.flatten(0,1)).reshape(x.shape[0],x.shape[1],2).mean(1)
            return torch.softmax(z*self.m.slope+self.m.offset,1)
        return self.m(x)


def parity(m,b,p,folder):
    import onnx
    import onnxruntime as ort
    t=b.task
    graph=Projection(m,t=="eyes").eval()
    path=folder/(t+".onnx")
    dims={0:"N"}
    if t=="eyes":
        dims[1]="valid_windows"
        inputs=[b.X[b.file_index==i][None] for i in range(len(b.files))]
        spec=["runs","3_to_6_valid_windows"]
    else:
        inputs=[b.X]
        spec=["windows"]
    torch.onnx.export(graph,torch.from_numpy(inputs[0][:2]),str(path),dynamo=False,opset_version=17,
                      input_names=["eeg_features"],output_names=["study_probabilities"],
                      dynamic_axes={"eeg_features":dims,"study_probabilities":{0:"N"}})
    onnx.checker.check_model(onnx.load(str(path)))
    o=ort.SessionOptions()
    o.intra_op_num_threads=2
    runtime=ort.InferenceSession(str(path),sess_options=o,providers=["CPUExecutionProvider"])
    q=np.concatenate([runtime.run(None,{"eeg_features":x})[0] for x in inputs])
    error=float(np.max(abs(p-q)))
    if p.shape!=q.shape or not np.isfinite(error) or error>1e-5:
        raise ValueError("inconsistent ONNX")
    io=dict(input=spec+[len(LEADS[t]),len(FEATURES)],dtype="float32",features=FEATURES,
            channels=LEADS[t],label_order=CLASSES[t],n=len(p),opset=17,seconds=SECONDS[t],hz=RATE[t],
            output=["N",K[t]],max_abs=error,changed_argmax=int((p.argmax(1)!=q.argmax(1)).sum()),
            sha256=hashed(path),clinical_use=False,preprocessor=hashed(Path(__file__).with_name("extract.py")),
            note="Study-specific descriptors only. Invalid windows excluded outside graph. Never use on a patient.")
    write(folder/(t+".io.json"),io)
    return io


def event_intervals(b,p,cut):
    rows=b.tracks(p)
    by_person=sorted(set(b.people))
    clusters=[]
    for k in by_person:
        d=events([r for r,id_ in zip(rows,b.people,strict=True) if id_==k],cut)
        clusters.append([d["events"],d["hits"],d["background_hours"],d["false_starts"]])
    w=np.random.default_rng(2703).multinomial(len(clusters),np.ones(len(clusters))/len(clusters),1000)
    a,h,hours,false=(w@np.array(clusters)).T
    d=events(rows,cut)
    for name,x,y in (("sensitivity_ci",h,a),("false_per_hour_ci",false,hours)):
        if np.any(y>0):
            d[name]=np.quantile(x[y>0]/y[y>0],[.025,.975]).tolist()
    return d


def subsets(b,p,info):
    if b.task!="sleep":
        return {}
    sets={"under_65":b.ages<65, "65_plus":b.ages>=65}
    if np.all(b.protocol=="cassette"):
        cut=info["fit_emg_median"]
        sets.update(chin_low=b.emg<=cut,chin_high=b.emg>cut)
    else:
        sets.update({a:b.protocol==a for a in ("placebo","temazepam")})
    out={}
    for key,mask in sets.items():
        people=len(set(b.ids[mask]))
        if people>=3:
            out[key]={"people":people,**metrics(b.y[mask],p[mask])}
    return out


def explain(m,b,p):
    """One-input-feature occlusion, using the training mean. No causal interpretation."""
    wrong=np.flatnonzero(p.argmax(1)!=b.units(logits(m,b.X))[0])
    selected=wrong[np.argsort(-p[wrong].max(1))[:8]]
    examples=[]
    for i in selected:
        if b.task=="eyes":
            ix=np.flatnonzero(b.file_index==i)
        else:
            ix=np.array([i])
        target=int(p[i].argmax())
        x=b.X[ix]
        ablated=np.repeat(x[None],len(FEATURES),axis=0)
        for j in range(len(FEATURES)):
            ablated[j,:,:,j]=m.centre.numpy()[None,:,j]
        scores=logits(m,ablated.reshape(-1,*x.shape[1:])).reshape(len(FEATURES),len(ix),-1).mean(1)
        change=p[i,target]-probabilities(m,scores)[:,target]
        fi=int(b.file_index[ix[0]])
        row,f=b.files[fi]
        examples.append(dict(local_file=fi,second=int(f["t"][f["selected"]][(b.file_index[:ix[0]]==fi).sum()]),
                             observed=int(b.y[ix[0]]),prediction=target,confidence=float(p[i,target]),
                             top=[(FEATURES[j],float(change[j])) for j in np.argsort(-abs(change))[:3]]))
    return examples


def evaluate_one(b,out,model_info,folder,main):
    report=dict(sample=b.info,models={},selected=model_info["selected"])
    t=b.task
    private_examples=[]
    for kind,record in model_info["models"].items():
        m=load(out,t,kind,record["sha256"])
        y,z,ids=b.units(logits(m,b.X))
        p=probabilities(m,z)
        score=metrics(y,p)
        if t=="ictal":
            score["fixed_events"]=event_intervals(b,p[:,1],.5)
            calibrated=record["episode"]
            score["calibration_events"]=event_intervals(b,p[:,1],calibrated["threshold"]) if calibrated else None
        report["models"][kind]=score
        if kind!=report["selected"]:
            continue
        report["conditional_95"]=interval(y,p,ids)
        report["subgroups"]=subsets(b,p,model_info)
        if main:
            report["graph"]=parity(m,b,p,folder)
        if t=="eyes":
            pairs=[float(p[(ids==i)&(y==1),1][0])>float(p[(ids==i)&(y==0),1][0]) for i in set(ids)]
            report["pairs_correct"]=sum(pairs)
            report["pairs"]=len(pairs)
            alpha=b.units(b.X[:,:,2].mean(1))[1]
            report["mean_alpha_auroc"]=metrics(y,np.c_[1-alpha,alpha])["auroc"]
        shifted=np.any(abs((b.X-m.centre.numpy())/m.scale.numpy())>6,axis=(1,2))
        if t=="eyes":
            shifted=np.array([np.any(shifted[b.file_index==i]) for i in range(len(b.files))])
        keep=(p.max(1)>=.65)&~shifted
        report["screen"]=dict(abstained=int((~keep).sum()),fraction=float((~keep).mean()),
                              shift=int(shifted.sum()),retained=metrics(y[keep],p[keep]))
        if t=="ictal":
            report["screen"]["fixed_events"]=events(b.tracks(np.where(keep,p[:,1],np.nan)),.5)
        raw=b.X.copy()
        raw[:,:,8:12]=m.centre.numpy()[None,:,8:12]
        q=probabilities(m,b.units(logits(m,raw))[1])
        report["amplitude_shape_ablation"]=dict(changes=int((p.argmax(1)!=q.argmax(1)).sum()),
                                                  median_abs=float(np.median(np.max(abs(p-q),axis=1))),
                                                  score=metrics(y,q))
        private_examples=explain(m,b,p)
    return report,private_examples


def run(root):
    torch.set_num_threads(2)
    lock,digest=verified(root)
    dev=verify_manifest(root,"develop")
    test=verify_manifest(root,"evaluate")
    disjoint(dev+test)
    out=root/"frozen"
    folder=root/"reports"
    folder.mkdir(mode=0o700,exist_ok=True)
    summary=dict(version=VERSION,lock=digest,inputs=hashed(root/"evaluate.json"),tasks={},
                 interface="abstain",awareness=None,awake_paralysis_rate=None)
    examples={}
    for t,split in [(t,"test") for t in TASKS]+[("sleep","transfer")]:
        b=Batch(root,test,t,split)
        k=t if split=="test" else "telemetry"
        r,ex=evaluate_one(b,out,lock["tasks"][t],folder,split=="test")
        summary["tasks"][k]=r
        examples[k]=ex
        print(k,r["selected"],r["models"][r["selected"]]["cm"],flush=True)
    write(folder/"aggregate.json",summary)
    write(folder/"local_errors.json",examples)


if __name__=="__main__":
    os.umask(0o077)
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("directory")
    args=ap.parse_args()
    run(private(args.directory))
