"""Supplementary test specified before inspecting LEMON outcomes.

Apply the unmodified EEGMMIDB eyes graph in the 16 held-out LEMON participants.
Use the same 40 s crops as the new experiment. Preserve native physical units for the
four leads ONLY when BrainVision header and sidecar agree. Hold back unverified gains.
Five 8 s crops per run, minimum three good. Use original decision cut. No adaptation.
"""
from pathlib import Path
import os
import json
import sys
from zipfile import ZipFile
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import onnxruntime as ort
from scipy.signal import resample_poly
from acquire05 import hashed,private,write,sha,ledgers
from external05 import REST,index,tsv,read,request,sensors,require,assignments
import extract
from scoring import metrics,interval

EARLY="f344b225bca8b626a681cdfdac0773c576142d28cb96b7c0b159651488983845"
CHANNELS=["O1","O2","P3","P4"]


def setup(root):
    p=root/"earlier.zip"
    require(hashed(p)==EARLY,"previous study")
    with ZipFile(p) as z:
        spec=json.loads(z.read("reports/eyes.io.json"))
        graph=z.read("reports/eyes.onnx")
    require(sha(graph)==spec["sha256"] and spec["preprocessor"]==hashed(Path(extract.__file__))
            and spec["channels"]==CHANNELS and spec["label_order"]==["open","closed"],"graph inputs")
    options=ort.SessionOptions()
    options.intra_op_num_threads=1
    return ort.InferenceSession(graph,sess_options=options,providers=["CPUExecutionProvider"])


def gain(h,labels):
    cols=[]
    for j in range(62):
        r=h[f"Ch{j+1}"].split(",")
        if r[0].upper() in labels:
            require(len(r)>=4 and r[3].replace("µ","u")=="uV" and r[2]=="0.1","unverified gain")
            cols.append((r[0].upper(),j,float(r[2])))
    require(len(cols)==4 and len(set(c[0] for c in cols))==4,"uncertain posterior leads")
    return [[(j,s) for name,j,s in cols if name==k][0] for k in labels]


def one(f,model,record):
    job=record["job"]
    if job["split"]!="test":
        raise ValueError("excluded")
    p=job["path"]
    m=f[p+"_eeg.eeg"]
    h=read(f[p+"_eeg.vhdr"]).decode("utf-8-sig")
    pairs=dict(s.strip().split("=",1) for s in h.splitlines() if "=" in s)
    fs=int(1.e6/float(pairs["SamplingInterval"]))
    require(fs in (1000,2500) and pairs["BinaryFormat"]=="IEEE_FLOAT_32"
            and pairs["DataOrientation"]=="MULTIPLEXED" and int(pairs["NumberOfChannels"])==62,"header")
    src=sensors(tsv(f[p+"_channels.tsv"]),CHANNELS,fs)
    ledgers([dict(sources=src)])
    cols=gain(pairs,CHANNELS)
    results=[]
    for y,item in enumerate(record["source_hashes"]):
        a=int(item["sample"])*62*4
        data=request(m["url"],a,a+fs*40*62*4,m["size"])
        require(sha(data)==item["sha256"],"segment mismatch")
        x=np.frombuffer(data,dtype="<f4").reshape(-1,62)
        posterior=np.stack([x[:,j]*scale for j,scale in cols]).astype(np.float64)
        # Resample individually to avoid bleeding from neighbouring 8 s windows.
        z=resample_poly(posterior.reshape(4,5,-1).transpose(1,0,2),160,fs,axis=-1,padtype="line")
        feat,ok=extract.descriptors(z,160,np.zeros(len(z),bool))
        pred=None
        if ok.sum()>=3:
            pred=float(model.run(None,{"eeg_features":feat[ok][None]})[0][0,1])
        results.append((job["group"],job["id"],y,int(ok.sum()),pred))
    return results


def run(root):
    model=setup(root)
    meta=json.loads((root/REST/"index.json").read_text())
    f=index(REST)
    records=[r for r in meta["records"] if r["job"]["split"]=="test"]
    require(sorted([r["job"]["id"] for r in records])==
            sorted([r["id"] for r in assignments(REST,f) if r["split"]=="test"]),"test roster")
    def safe(v):
        try:
            return one(f,model,v)
        except ValueError as ex:
            if str(ex)!="unverified gain":
                raise
            return [(v["job"]["group"],v["job"]["id"],y,0,None) for y in (0,1)]
    with ThreadPoolExecutor(3) as pool:
        rows=[v for pair in pool.map(safe,records) for v in pair]
    report={"source":EARLY,"clinical":"abstain","leads":CHANNELS,"script":hashed(Path(__file__))}
    for band in ("all","20-35","60-80"):
        planned=[v for v in rows if band=="all" or v[0]==band]
        use=[v for v in planned if v[-1] is not None]
        y=np.array([v[2] for v in use],int)
        p=np.array([v[4] for v in use])
        g=np.array([v[1] for v in use])
        probs=np.column_stack([1-p,p])
        paired=[float(q[1]>q[0]) for i in np.unique(g) if len(q:=p[g==i])==2]
        report[band]=dict(planned_runs=len(planned),valid_windows=sum(v[3] for v in planned),
            pairs=len(paired),ordered=int(sum(paired)),counts=metrics(y,probs),interval=interval(y,probs,g))
    write(root/"transfer.json",report)
    print(report["all"])


if __name__=="__main__":
    os.umask(0o077)
    run(private(sys.argv[1]))
