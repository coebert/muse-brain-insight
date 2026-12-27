"""PhysioNet PSG-IPA v1.0.0. De-identified, separately analysed muscle activity."""
import json
import sys
import os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import re
import time
from urllib.request import urlopen
import numpy as np
from ingest06 import HERE,sha,write,hashed,header,ledgers,private,require
from extract import channel,metadata

URL="https://physionet.org/files/psg-ipa/1.0.0/"
PIN="3a7af8542aa07417f027ba49d05185340f51abd051f2305cbf17a240dd111c52"
TASKS={"Resp_events":"fit","Limb_movements":"fit","EEG_arousals":"calibration","Sleep_stages":"test"}
STAGES=["W","N1","N2","N3","R"]
CHANNELS=["EEG F4-M1","EEG O2-M1","EMG chin"]
FS=256


def get(name,digest):
    require(re.fullmatch(r"[\w./-]+",name) and ".." not in name and not name.startswith("/"),"path")
    for trial in range(4):
        try:
            with urlopen(URL+name,timeout=100) as r:
                b=r.read()
            if sha(b)!=digest:
                raise OSError("file hash")
            return b
        except (OSError,EOFError):
            if trial==3:
                raise
            time.sleep(1+trial)


def inventory():
    files={v[1]:v[0] for v in (line.split() for line in get("SHA256SUMS.txt",PIN).decode().splitlines())}
    plan=[]
    for path in sorted(k for k in files if "/PSG/" in k):
        group=path.split("/")[0]
        key=Path(path).stem
        require(re.fullmatch(r"SN[1-5]_(LimbMovements|Respiration|EEGarousals|SleepStages)",key),"study key")
        annotations=[f"{group}/Annotations/manual/{key}_manual_scorer{i}.edf" for i in
                     range(1,13 if group=="Sleep_stages" else 3)]
        require(all(n in files for n in annotations),"missing unassisted annotations")
        plan.append(dict(id=key,path=path,split=TASKS[group],manual=annotations))
    require(len(plan)==len({r["id"] for r in plan})==len({files[r["path"]] for r in plan})==20,"roster")
    return files,plan


def mask(raw,key):
    expected=key.replace("EEGarousals","EEG arousals")
    require(raw[8:88].strip() in ((expected+" X X X").encode(),(key+" X X X").encode()),"unexpected identifier field")


def annotations(raw,key,clock,n):
    mask(raw,key)
    f,c,count,dt,h=header(raw,True)
    require(f[0]==["EDF Annotations"] and raw[168:184]==clock,"clock or scoring channel")
    entries=re.findall(rb"([+]\d+(?:\.\d+)?)\x15(\d+(?:\.\d+)?)\x14Sleep stage ([^\x14]+)\x14",raw[h:])
    require(len(entries)==raw[h:].count(b"Sleep stage ") and len(entries)>0,"unparsed stage")
    y=np.full(n,-1,int)
    seen=set()
    for a,d,v in entries:
        t=float(a)
        require(t%30==0 and float(d)==30 and t not in seen,"stage conflict")
        seen.add(t)
        if int(t//30)>=n:
            require(t==n*30,"stages beyond file")
            continue
        code=v.decode("ascii")
        require(code in STAGES+["?"],"unknown annotation")
        if code in STAGES:
            y[int(t//30)]=STAGES.index(code)
    return y


def consensus(votes,manual):
    if manual:
        require(len(votes)==12,"incomplete panel")
        a=np.stack([(votes==i).sum(0) for i in range(5)])
        return np.where(a.max(0)>=9,a.argmax(0),-1)
    require(len(votes)==2 and np.array_equal(votes[0],votes[1]),"inconsistent supplied stage")
    return votes[0]


def bands(x,high):
    # 15 complete two-second spectra. No power, amplitude or EMG inputs to the classifier.
    f=np.fft.rfftfreq(512,1/FS)
    use=(f>=.5)&(f<high)
    a=np.abs(np.fft.rfft(x*np.hanning(512),axis=-1)[...,use])**2
    p=a/np.maximum(a.sum(-1,keepdims=True),1e-15)
    freq=f[use]
    edges=[.5,4,8,13,16]+([30] if high==30 else [])
    pieces=[p[:,:,(freq>=l)&(freq<h)].sum(-1) for l,h in zip(edges,edges[1:])]
    frac=np.stack(pieces,axis=-1)
    entropy=-(p*np.log(p+1e-15)).sum(-1)/np.log(len(freq))
    edge=freq[np.argmax(p.cumsum(-1)>=.95,axis=2)]/high
    return np.column_stack([frac.mean(1),frac.std(1),entropy.mean(1),edge.mean(1)])


def descriptors(raw,job,files):
    key=job["id"]
    mask(raw,key)
    f,c,n,dt,h=header(raw)
    require(dt==1 and raw[192:197].strip()==b"" and 3600<=n<86400,"unexpected EDF")
    frames=np.frombuffer(raw,dtype="<i2",offset=h).reshape(n,int(c.sum()))
    length=n//30
    votes=np.stack([annotations(get(path,files[path]),key,raw[168:184],length) for path in job["manual"]])
    y=consensus(votes,job["split"]=="test")
    ok=np.ones(length,bool)
    sources={}
    hashes=[]
    features={16:[],30:[]}
    for name in CHANNELS:
        v,rail,filters=channel(f,c,frames,dt,name.upper(),FS)
        hashes.append(sha(v.astype("<f4").tobytes()))
        x=v[:length*30*FS].reshape(length,15,512).astype(float)
        x-=x.mean(-1,keepdims=True)
        dev=x.std(-1,keepdims=True)
        z=x/np.maximum(dev,1.e-15)
        valid=(np.isfinite(z).all((1,2))&(dev.min((1,2))>0)&
             (~rail[:length*30*FS].reshape(length,-1).any(1))&(abs(z).max((1,2))<12)
             &((np.diff(x,axis=-1)!=0).sum(-1).min(1)>40))
        if name=="EMG chin":
            f0=np.fft.rfftfreq(512,1/FS)
            power=np.abs(np.fft.rfft(x*np.hanning(512),axis=2)[:,:,(f0>=20)&(f0<45)])**2
            emg=np.median(power.sum(2),axis=1)
            # Only order within a recording is used. No absolute concentration or voltage.
            emg[~valid | (emg<=0)]=np.nan
        else:
            src=metadata(name,FS,filters)
            src["note"]+=" Recorded derivation "+name+". Relative spectra only."
            sources[sha(json.dumps(src,sort_keys=True).encode())]=src
            ok&=valid
            if name==CHANNELS[0]:
                first=z
            else:
                ok&=(np.max(abs((first*z).mean(2)),axis=1)<.999999)
            for cutoff in features:
                features[cutoff].append(bands(z,cutoff))
    from scipy.stats import rankdata
    ranks=rankdata(emg,nan_policy="omit")/max(1,np.isfinite(emg).sum())
    return dict(narrow=np.column_stack(features[16]),wide=np.column_stack(features[30]),y=y,ok=ok,chin=ranks),dict(
        sources=sources,signal=sha("".join(hashes).encode()),epochs=length,valid=int(ok.sum()),
        known=int((y>=0).sum()),usable=int((ok&(y>=0)).sum()))


def collect(root,stage):
    if stage=="assessment":
        from sleep06 import frozen
        frozen(root)
    files,plan=inventory()
    d=private(root/"psg")
    group=[v for v in plan if (v["split"]=="test")==(stage=="assessment")]
    if not (d/"roster.json").exists():
        write(d/"roster.json",plan)
    require(json.loads((d/"roster.json").read_text())==plan,"changed roster")
    def one(job):
        p=d/(job["id"]+".npz")
        meta=p.with_suffix(".json")
        token=sha(json.dumps([job,hashed(Path(__file__)),PIN],sort_keys=True).encode())
        if meta.exists():
            q=json.loads(meta.read_text())
            require(token==q["token"] and q["hash"]==hashed(p),"stale")
            return q
        raw=get(job["path"],files[job["path"]])
        data,info=descriptors(raw,job,files)
        np.savez(p,**data)
        entry=dict(job=job,token=token,hash=hashed(p),**info)
        write(meta,entry)
        print(stage,"complete",job["split"],flush=True)
        return entry
    with ThreadPoolExecutor(2) as pool:
        rows=list(pool.map(one,group))
    write(d/(stage+".json"),dict(records=rows,pin=PIN,gate=ledgers(rows),code=hashed(Path(__file__))))


def load_psg(root,stage):
    d=root/"psg"
    doc=json.loads((d/(stage+".json")).read_text())
    plan=json.loads((d/"roster.json").read_text())
    records=doc["records"]
    require(len(plan)==len({v["id"] for v in plan})==20 and [v["job"] for v in records]==
        [k for k in plan if (k["split"]=="test")==(stage=="assessment")],"sleep roster")
    signals=[r["signal"] for r in records]
    if stage=="assessment":
        signals+=[r["signal"] for r in json.loads((d/"development.json").read_text())["records"]]
    require(len(signals)==len(set(signals)) and doc["pin"]==PIN and doc["gate"]==ledgers(records)
            and hashed(Path(__file__))==doc["code"],"source changed or duplicate")
    out=[]
    for item in records:
        p=d/(item["job"]["id"]+".npz")
        require(hashed(p)==item["hash"],"cache")
        with np.load(p,allow_pickle=False) as a:
            out.append(dict(**item["job"],**dict(a)))
    return out


if __name__=="__main__":
    os.umask(0o077)
    if sys.argv[1] not in ("development","assessment"):
        raise ValueError("stage")
    collect(private(sys.argv[2]),sys.argv[1])
