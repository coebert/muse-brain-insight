"""Post hoc failure audit and numeric export of the frozen selected study projection."""
from collections import Counter
from pathlib import Path
import sys
import json
import numpy as np
import torch
from torch import nn
from records04 import private,write,check,sha
from sequence04 import (verified,hashed,Batch,prob,binary,disjoint,design,boost_x,
                        raw,predict,metrics,prior)
from scoring import events
from extract import LEADS,FEATURES


class TreeProjection(nn.Module):
    """Numeric inference on causal features only. Dataset and QC checks live outside the graph."""
    def __init__(self,trees,a):
        super().__init__()
        layers=[row[0] for row in trees["estimators"]]
        count=len(layers)
        width=max(len(t["left"]) for t in layers)
        # A leaf points to itself, allowing fixed-depth vectorised traversal.
        data={k:np.zeros((count,width),dtype=np.float64 if k in ("num_threshold","value") else np.int64)
              for k in ("feature_idx","num_threshold","left","right","value")}
        depths=[]
        for i,t in enumerate(layers):
            steps=np.zeros(len(t["left"]),int)
            for k,v in data.items():
                v[i,:len(steps)]=t[k]
            for j,leaf in enumerate(t["is_leaf"]):
                for key in ("left","right"):
                    if leaf:
                        data[key][i,j]=j
                    else:
                        child=t[key][j]
                        if not j<child<len(steps):
                            raise ValueError("tree order")
                        steps[child]=steps[j]+1
            depths.append(int(steps.max()))
        self.depth=max(depths)
        self.ntrees=count
        for k,v in data.items():
            self.register_buffer(k,torch.from_numpy(v))
        self.bias=float(trees["bias"][0])
        self.a,self.b=map(float,a)
    def forward(self,x):
        v=x.to(torch.float64)
        ix=torch.zeros_like(v[:,:1],dtype=torch.int64).expand(-1,self.ntrees)
        def pick(buffer,ix):
            return torch.gather(buffer.unsqueeze(0).expand(x.size(0),-1,-1),2,ix.unsqueeze(-1)).squeeze(-1)
        for _ in range(self.depth):
            observed=torch.gather(v,1,pick(self.feature_idx,ix))
            ix=torch.where(observed<=pick(self.num_threshold,ix),pick(self.left,ix),pick(self.right,ix))
        z=pick(self.value,ix).sum(1)+self.bias
        p=torch.sigmoid(z*self.a+self.b)
        return torch.stack((1-p,p),1)


def export(root,x,values,tree,params,cut):
    import onnx
    import onnxruntime as ort
    model=TreeProjection(tree,params).eval()
    dest=root/"boost04.onnx"
    if x.dtype!=np.float32 or not np.isfinite(x).all():
        raise ValueError("invalid derived input")
    torch.onnx.export(model,torch.from_numpy(x[:3]),str(dest),dynamo=False,opset_version=17,
            input_names=["causal_features"],output_names=["research_scores"],
            dynamic_axes={"causal_features":{0:"N"},"research_scores":{0:"N"}})
    onnx.checker.check_model(onnx.load(str(dest)))
    opts=ort.SessionOptions()
    opts.intra_op_num_threads=2
    rt=ort.InferenceSession(str(dest),sess_options=opts,providers=["CPUExecutionProvider"])
    err=ref=0.
    changed=0
    with torch.no_grad():
        for i in range(0,len(x),512):
            q=x[i:i+512]
            a=model(torch.from_numpy(q)).numpy()
            p=rt.run(None,{"causal_features":q})[0]
            if not np.isfinite(p).all() or not np.isfinite(a).all():
                raise ValueError("nonfinite graph")
            err=max(err,float(abs(a-p).max()))
            ref=max(ref,float(abs(a-values[i:i+len(q)]).max()))
            changed+=int(((p[:,1]>=cut)!=(values[i:i+len(q),1]>=cut)).sum())
    if max(err,ref)>1e-7 or changed:
        raise ValueError("numerical or threshold mismatch")
    return dict(sha256=hashed(dest),n=len(x),dtype="float32",shape=["N",x.shape[1]],output_dtype="float64",
        output=["background","annotated ictal"],opset=17,threshold_disagreements=changed,torch_onnx_max=err,
        torch_tree_max=ref,hz=256,seconds=4,channels=LEADS["ictal"],per_lead=FEATURES,
        specification="Use records04, general/extract, sequence04.design then boost_x in order. No raw waveform input. Requires valid history masks, scale.json, quality gates and external event rule.",
        note="Only the exported scores were compared. No independent validation. Abstain outside this protocol.",
        clinical_use=False)


def miss_audit(tracks,cut):
    detail=Counter()
    for t,p,spans in tracks:
        valid=np.isfinite(p)
        def pairs(flag):
            return flag & np.r_[False,flag[:-1]]
        fired=pairs(valid&(p>=cut))
        start=fired & ~np.r_[False,fired[:-1]]
        for a,b in spans:
            inside=(t+4>=a)&(t+4<b)&(t+4<t[-1]+4)
            if (inside&start).any():
                reason="detected"
            elif not (inside&pairs(valid)).any():
                reason="no_pair"
            elif (inside&fired).any():
                reason="ongoing_without_start"
            elif (inside&valid&(p>=cut)).any():
                reason="isolated"
            else:
                reason="never_above"
            detail[reason]+=1
    return dict(detail)


def analyze(root):
    torch.set_num_threads(2)
    lock,digest=verified(root)
    folder=root/"frozen04"
    if lock["selected"]!="boost":
        raise ValueError("this graph applies only to the frozen booster")
    dev=check(root,"development")
    test=check(root,"assessment")
    disjoint(dev+test)
    b=Batch(root,test,"ictal","test")
    z,design0=predict(folder,b)
    old=prior(root,b)["history03"][:,1]
    cut=lock["parameters"]["boost"]["primary"]["threshold"]
    params=lock["parameters"]["boost"]["calibration"]
    y=prob(binary(z["boost"]),params)
    tree=json.loads((folder/"boost.json").read_text())
    out=dict(lock=digest,assessment=hashed(root/"assessment.json"),main=hashed(root/"results04.json"),
             reader=hashed(Path(__file__)),misses=miss_audit(b.tracks(y[:,1]),cut),
             previous=miss_audit(b.tracks(old),.46),occlusions={})
    graph=export(root,boost_x(design0),y,tree,params,cut)
    print("projection",graph["n"],graph["torch_onnx_max"],flush=True)
    write(root/"boost04.io.json",graph)
    print(out["misses"],out["previous"],flush=True)
    scale=json.loads((folder/"scale.json").read_text())
    mu,sd=[np.array(scale[n],np.float32) for n in ("mu","sd")]
    del z,design0
    for name,inds in {"amplitude_and_shape":[8,9,10,11],"beta_fractions":[3,4],
                      "alpha_delta":[0,2,12,13,14]}.items():
        d=design(b,mu,sd,inds)
        pred=prob(raw(tree,boost_x(d)),params)
        a=events(b.tracks(pred[:,1]),cut)
        out["occlusions"][name]=dict(hits=a["hits"],false_starts=a["false_starts"],
               median_abs_score_change=float(np.median(abs(y[:,1]-pred[:,1]))))
        del d
    # Individual study examples for a private local inspection only. Never include these in the archive.
    examples=[]
    for i,(row,f) in enumerate(b.files):
        times,scores,intervals=b.tracks(y[:,1])[i]
        ok=np.isfinite(scores)
        fire=ok&(scores>=cut)
        confirmed=fire & np.r_[False,fire[:-1]]
        starts=(times[confirmed & ~np.r_[False,confirmed[:-1]]]+4)
        starts=starts[starts<times[-1]+4]
        for a,e in intervals:
            seen=(starts>=a)&(starts<e)
            near=(times+4>=a)&(times+4<e)&ok
            examples.append(dict(file=i+1,onset=a,end=e,found=bool(seen.any()),
                                 peak=float(scores[near].max()) if near.any() else None,
                                 delay=int(starts[seen][0]-a) if seen.any() else None))
    write(root/"private_errors04.json",examples)
    print(out["occlusions"],flush=True)
    write(root/"audit04.json",out)


if __name__=="__main__":
    analyze(private(Path(sys.argv[1])))
