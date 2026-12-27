"""Public waveform ingestion and shared features. The working folder is always private."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import Counter
from pathlib import Path
import io
import json
import os
import re
import subprocess
import sys
import numpy as np
from cohorts import (private, plans, indexes, retrieve, sha, LEADS, RATE, SECONDS,
                     STUDY, ORDER, CLASSES)

HERE = Path(__file__).resolve().parent
BANDS = [(.5,4),(4,8),(8,13),(13,16),(16,30)]
FEATURES = ["delta","theta","alpha","13–16 Hz","16–30 Hz","entropy","SEF95","peak Hz",
            "log RMS","relative line length","peak/RMS","log RMS range","alpha variability",
            "delta variability","log alpha/delta"]
VERSION = "general-03"


def pin():
    return {n:sha((HERE/n).read_bytes()) for n in ("cohorts.py","extract.py","compat.mjs")}


def write(path, obj):
    path.write_text(json.dumps(obj,sort_keys=True,indent=2,allow_nan=False)+"\n")


def header(raw,annotation=False):
    if len(raw)<256 or raw[:8].strip()!=b"0" or raw[192:197].strip() not in (b"",b"EDF+C"):
        raise ValueError("unsupported format or discontinuity")
    nc,h,n=int(raw[252:256]),int(raw[184:192]),int(raw[236:244])
    seconds=float(raw[244:252])
    if not (0<nc<100 and h==256+nc*256 and n>0 and (seconds>0 or annotation)):
        raise ValueError("invalid header")
    fields=[]
    pos=256
    for w in (16,80,8,8,8,8,8,80,8,32):
        fields.append([raw[pos+j*w:pos+(j+1)*w].decode("latin1").strip() for j in range(nc)])
        pos+=w*nc
    count=np.array(fields[8],int)
    if min(count)<1 or len(raw)!=h+2*n*int(count.sum()):
        raise ValueError("truncated or surplus bytes")
    return fields,count,n,seconds,h


def stages(raw, clock, length):
    f,c,n,sec,h=header(raw,True)
    if f[0]!=["EDF Annotations"] or raw[168:184]!=clock:
        raise ValueError("mismatched sleep clock")
    labels={"W":0,"1":1,"2":2,"3":3,"4":3,"R":4,"?":-1,"M":-1}
    out=np.full(length,-1,dtype=int)
    last=0
    for tal in raw[h:].split(b"\0"):
        if not tal or tal==b"+0\x14\x14":
            continue
        m=re.fullmatch(rb"\+(\d+)\x15(\d+)\x14(Sleep stage [W1234R?M]|Movement time)\x14",tal)
        if not m:
            raise ValueError("unknown stage annotation")
        a,d=int(m[1]),int(m[2])
        if a<last or d<=0:
            raise ValueError("overlapping stages")
        last=a+d
        code=m[3][-1:].decode() if m[3]!=b"Movement time" else "M"
        # Align to the PSG grid, never round across a stage transition.
        out[(a+29)//30:(a+d)//30]=labels[code]
    if last < length*30-30 or not np.any(out>=0):
        raise ValueError("incomplete hypnogram")
    return out


def ictal_labels(length,events):
    y=np.zeros(length,dtype=int)
    mixed=np.zeros(length,bool)
    t=np.arange(length)*4
    last=-1
    for a,b in events:
        if not last<=a<b<=length*4+3:
            raise ValueError("invalid seizure interval")
        last=b
        overlap=np.minimum(b,t+4)-np.maximum(a,t)
        y[overlap>=2]=1
        mixed |= (overlap>0)&(overlap<4)
    return y,mixed


def ledgers(records):
    unique={}
    for r in records:
        for k,m in r["sources"].items():
            if k in unique and unique[k]!=m:
                raise ValueError("inconsistent recording provenance")
            unique[k]=m
    ordered=sorted(unique)
    cmd=["node","--experimental-strip-types",str(HERE/"compat.mjs")]
    completed=subprocess.run(cmd,input=json.dumps([unique[k] for k in ordered]),text=True,
                             capture_output=True,check=True)
    return dict(zip(ordered,json.loads(completed.stdout),strict=True))


def channel(f,count,frame,seconds,name,fs):
    labels=[s.upper().strip(".") for s in f[0]]
    if labels.count(name)!=1:
        raise ValueError("missing or nonunique lead")
    i=labels.index(name)
    if f[2][i].replace("µ","u")!="uV" or count[i]!=seconds*fs:
        raise ValueError("unknown calibration or sample rate")
    lo,hi,dlo,dhi=[float(v[i]) for v in f[3:7]]
    if not np.all(np.isfinite([lo,hi,dlo,dhi])) or not (-32768<=dlo<dhi<=32767 and lo<hi):
        raise ValueError("invalid amplitude scale")
    a=count[:i].sum()
    source=frame[:,a:a+count[i]].reshape(-1)
    rail=(source<=dlo)|(source>=dhi)
    x=(source.astype(np.float32)-dlo)*((hi-lo)/(dhi-dlo))+lo
    return x,rail,f[7][i]


def metadata(name,rate,filters):
    def edge(pattern):
        v=re.search(pattern,filters)
        return float(v[1]) if v and float(v[1])>0 else None
    low, high=edge(r"HP:\s*([\d.]+)Hz"),edge(r"LP:\s*([\d.]+)Hz")
    hi=min(rate/2,high) if high else None
    if (low and low>.5) or (hi and hi<30):
        raise ValueError("unsupported acquisition band")
    return dict(channel=name, reference="unknown",lowHz=low,highHz=hi,sampleRateHz=rate,
                note="Original channel label preserved. EDF prefilter field "+(filters or "unreported")+
                     ". No reference conversion. Unknown analogue bandwidth remains a limitation.")


def descriptors(windows,fs,saturated):
    """Rows × native leads × samples. No response metadata. Never read past the crop."""
    x=np.asarray(windows,np.float32)
    if x.ndim!=3 or x.shape[2]%(fs*2) or len(x)!=len(saturated):
        raise ValueError("incomplete feature block")
    n,c,_=x.shape
    z=x.reshape(n,c,-1,fs*2)
    z=z-z.mean(-1,keepdims=True)
    rms=np.sqrt(np.mean(z*z,axis=-1))
    span=np.ptp(x,axis=-1)
    ok=(np.isfinite(x).all((1,2)) & (rms.min((1,2))>=.1) & (span.min(1)>1)
        & (span.max(1)<1500) & ~saturated)
    for j in range(c):
        for i in range(j):
            ok &= np.any(x[:,i]!=x[:,j],axis=1)
    tiny=1e-12
    f=np.fft.rfftfreq(2*fs,1/fs)
    spec=np.abs(np.fft.rfft(z*np.hanning(2*fs).astype('f'),axis=-1))**2
    keep=(f>=.5)&(f<30)
    b=spec[...,keep]
    p=b/np.maximum(b.sum(axis=-1,keepdims=True),tiny)
    frac=np.stack([p[...,(f[keep]>=a)&(f[keep]<e)].sum(-1) for a,e in BANDS],axis=-1)
    mean=p.mean(2)
    avg=frac.mean(2)
    ent=-(mean*np.log(np.maximum(mean,tiny))).sum(-1)/np.log(mean.shape[-1])
    edge=f[keep][np.argmax(np.cumsum(mean,axis=-1)>=.95,axis=-1)]/30
    peak=f[keep][np.argmax(mean,axis=-1)]/30
    lr=np.log(np.maximum(tiny,rms))
    ll=np.mean(np.abs(np.diff(z,axis=-1)),axis=-1)/np.maximum(tiny,rms)
    crest=np.max(abs(z),axis=-1)/np.maximum(tiny,rms)
    v=np.stack([ent,edge,peak,lr.mean(2),ll.mean(2),crest.max(2),np.ptp(lr,axis=2),
                frac[...,2].std(2),frac[...,0].std(2),np.log((avg[...,2]+tiny)/(avg[...,0]+tiny))],axis=2)
    feat=np.concatenate([avg,v],axis=2).astype(np.float32)
    ok &= np.isfinite(feat).all((1,2))
    feat[~ok]=np.nan
    return feat,ok


def decode(raw,row,hyp=None):
    task=row["task"]
    fs,secs=RATE[task],SECONDS[task]
    f,c,n,period,h=header(raw)
    data=np.frombuffer(raw,offset=h,dtype="<i2").reshape(n,int(c.sum()))
    shift=6 if task=="eyes" else 0
    length=int((period*n-shift)//secs)
    if task=="eyes":
        if length<6:
            raise ValueError("short baseline")
        length=6
    if length<=0:
        raise ValueError("no candidate windows")
    if task=="sleep":
        y=stages(hyp,raw[168:184],length)
    elif task=="eyes":
        y=np.full(length,row["target"])
    else:
        y,mixed=ictal_labels(length,row["events"])
    if task!="ictal":
        mixed=np.zeros(length,bool)
    anchors=np.arange(length)*secs+shift
    emg=np.full(length,np.nan)
    if task=="sleep":
        emg_fs=1 if row["protocol"]=="cassette" else 100
        em,clip,_=channel(f,c,data,period,"EMG SUBMENTAL",emg_fs)
        seg=em[:length*secs*emg_fs].reshape(length,-1)
        emg=np.sqrt(np.mean(seg**2,axis=1))
        emg[clip[:seg.size].reshape(length,-1).any(1)]=np.nan
    channels=[]
    saturated=np.zeros(length,bool)
    sources={}
    digest=[]
    for lead in LEADS[task]:
        x,rail,prefilter=channel(f,c,data,period,lead,fs)
        a,b=shift*fs,(shift+length*secs)*fs
        channel_data=x[a:b].reshape(length,-1)
        digest.append(sha(channel_data.astype("<f4",copy=False).tobytes()))
        channels.append(channel_data)
        saturated |= rail[a:b].reshape(length,-1).any(1)
        m=metadata(lead,fs,prefilter)
        sources[sha(json.dumps(m,sort_keys=True).encode())]=m
    chunks=[]
    for i in range(0,length,160):
        batch=np.stack([v[i:i+160] for v in channels],axis=1)
        chunks.append(descriptors(batch,fs,saturated[i:i+160]))
    X,ok=(np.concatenate(v) for v in zip(*chunks))
    return (dict(X=X,y=y,clean=ok,mixed=mixed,t=anchors,emg=emg),
            dict(sources=sources,signal=sha("".join(digest).encode()),windows=length,
                 quality_rejected=int((~ok).sum()),unlabelled=int((y<0).sum())))


def make(root,idx,r):
    task=r["task"]
    db=STUDY[task]
    cache=root/"measurements"
    path=cache/(r["digest"]+".npz")
    audit=path.with_suffix(".json")
    inputs=sha(json.dumps([r,pin()],sort_keys=True).encode())
    if audit.exists():
        record=json.loads(audit.read_text())
        if record["input"]!=inputs or sha(path.read_bytes())!=record["hash"]:
            raise ValueError("changed extraction")
        return record
    hyp=retrieve(db,r["hyp"],idx[db][r["hyp"]]) if "hyp" in r else None
    raw=retrieve(db,r["path"],r["digest"])
    try:
        a,info=decode(raw,r,hyp)
    except ValueError as err:
        return dict(rejected=str(err),input=inputs,row=r)
    np.savez(path,**a)
    record=dict(row=r,**info,input=inputs,hash=sha(path.read_bytes()))
    write(audit,record)
    return record


def prepare(root,stage,threads):
    (root/"measurements").mkdir(exist_ok=True)
    idx=indexes(root)
    rows=plans(root,idx)
    plan=root/"plan.json"
    if plan.exists() and json.loads(plan.read_text())!=json.loads(json.dumps(rows)):
        raise ValueError("assignment drift")
    if not plan.exists():
        write(plan,rows)
    if stage=="develop":
        todo=[r for r in rows if r["split"] in ORDER[:3]]
    elif stage=="evaluate":
        if not (root/"frozen/lock.sha256").is_file():
            raise ValueError("fit and freeze before extraction of test waveforms")
        todo=[r for r in rows if r["split"] in ("test","transfer")]
    else:
        todo=[next(r for r in rows if r["task"]==task and r["split"]=="fit") for task in STUDY]
    result=[]
    with ThreadPoolExecutor(threads) as pool:
        pending={pool.submit(make,root,idx,r):r for r in todo}
        for future in as_completed(pending):
            result.append(future.result())
            if len(result)%25==0:
                print("verified",len(result),flush=True)
    result.sort(key=lambda r:r["row"]["path"])
    accepted=[r for r in result if "rejected" not in r]
    led=ledgers(accepted)
    if len(set(r["signal"] for r in accepted))!=len(accepted):
        raise ValueError("duplicate selected voltages")
    write(root/(stage+".json"),dict(records=result,harmonization=led,source=pin()))
    for task in STUDY:
        rs=[r for r in accepted if r["row"]["task"]==task]
        print(task,len(rs),sum(r["windows"] for r in rs),sum(r["quality_rejected"] for r in rs),
              Counter(r["rejected"] for r in result if "rejected" in r and r["row"]["task"]==task))


if __name__=="__main__":
    os.umask(0o077)
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("stage",choices=["check","develop","evaluate"])
    ap.add_argument("directory")
    ap.add_argument("--threads",type=int,choices=range(1,5),default=3)
    a=ap.parse_args()
    prepare(private(a.directory),a.stage,a.threads)
