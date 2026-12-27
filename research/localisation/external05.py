"""Restricted retrieval of two public BIDS studies, cropped to prespecified tasks."""
import csv
import hashlib
import io
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
from urllib.request import Request,urlopen
import numpy as np
from scipy.signal import resample_poly
from acquire05 import LEADS,sha,private,write,hashed,header,metadata,ledgers

MOTOR="nm001677"
REST="nm000179"
PINS={MOTOR:"429ba43c6ab29eeeaf048b23e31d92b88253e26d93e5ff8032685aaa126d4b8e",
      REST:"2dafdfb1058a33c29bfe7cfd81a9f399d6c4f44186b6db9325ce9d9d87007dc7"}
MPI="https://ftp.gwdg.de/pub/misc/MPI-Leipzig_Mind-Brain-Body-LEMON/"
INFO={"Behavioural_Data_MPILMBB_LEMON/META_File_IDs_Age_Gender_Education_Drug_Smoke_SKID_LEMON.csv":
      "31a85f8723f2d2be63303dbeabd35aef8e762c4f1155750fdd849030cd68a07c",
      "EEG_MPILMBB_LEMON/EEG_Info":"7c4c42e99046a253f59dfe0c97c6e512aac49c0c50e39273d60298a0c0984b02"}
MUSE=["AF7","AF8","TP9","TP10"]
MODERN=[dict(T3="T7",T4="T8",T5="P7",T6="P8").get(k,k) for k in LEADS]


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def request(url,start=None,end=None,size=None):
    headers={} if start is None else {"Range":f"bytes={start}-{end-1}"}
    for trial in range(4):
        try:
            with urlopen(Request(url,headers=headers),timeout=55) as r:
                if start is not None:
                    require(r.status==206 and r.getheader("Content-Range")==f"bytes {start}-{end-1}/{size}","byte bounds")
                b=r.read()
                require(len(b)==(size if start is None else end-start) or size is None,"length")
                return b
        except OSError:
            if trial==3:
                raise
            time.sleep(1+trial)


def pinned(url,token):
    b=request(url)
    require(sha(b)==token,"changed source")
    return b


def index(db):
    stem=f"https://data.nemar.org/{db}/v1.0.0/"
    files=json.loads(pinned(stem+"manifest.json",PINS[db]))
    f={e["path"]:e for e in files}
    require(len(f)==len(files) and all(x["url"].startswith(stem) for x in files),"manifest")
    return f


def read(m):
    b=request(m["url"],size=m["size"])
    a=m["checksum_algorithm"]
    token=(hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest() if a=="git"
           else hashlib.new(a,b).hexdigest())
    require(token==m["checksum"],"file checksum")
    return b


def tsv(m):
    return list(csv.DictReader(io.StringIO(read(m).decode("utf-8-sig")),delimiter="\t"))


def assignments(db,f):
    subjects=sorted({p.split("/")[0] for p in f if p.startswith("sub-")})
    key=lambda k:sha((db+"|05|"+k).encode())
    jobs=[]
    if db==MOTOR:
        order=["sub-01"]+sorted(set(subjects)-{"sub-01"},key=key)
        require(len(order)==30,"motor participants")
        for i,k in enumerate(order):
            for d in ("DSI","Muse2"):
                for t in ("BT","EB"):
                    path=f"{k}/eeg/{k}_task-{t}_acq-{d}"
                    present=path+"_eeg.edf" in f
                    expected=d=="DSI" or k not in ("sub-05","sub-06","sub-07","sub-24")
                    require(expected==present,"motor inventory")
                    if present:
                        jobs.append(dict(path=path,id=k,task=t,device=d,group="19-27",split=("fit" if i<16 else "calibration" if i<20 else "test")))
    else:
        b,info=[pinned(MPI+s,v) for s,v in INFO.items()]
        require(b"200" in info and b"210" in info,"missing protocol")
        bands={r["ID"]:r["Age"] for r in csv.DictReader(io.StringIO(b.decode("utf8","replace")))}
        require(len(subjects)==215 and not set(subjects)-set(bands),"age link")
        for name,ages in [("20-35",["20-25","25-30","30-35"]),("60-80",["60-65","65-70","70-75","75-80"])]:
            order=sorted([k for k in subjects if k!="sub-010002" and bands[k] in ages],key=key)
            require(len(order)>=24,"age coverage")
            for i,k in enumerate(order[:24]):
                jobs.append(dict(path=f"{k}/eeg/{k}_task-resting",id=k,task="eyes",group=name,age=bands[k],
                                 device="BrainVision",split="fit" if i<16 else "test"))
    return jobs


def sensors(ch,names,fs):
    source={}
    for name in names:
        a=[e for e in ch if e["name"].upper()==name]
        require(len(a)==1,"montage")
        x=a[0]
        require(x["status"]=="good" and x["units"].replace("µ","u")=="uV" and x["type"]=="EEG"
                and float(x["sampling_frequency"])==fs,"channel quality")
        filters=("HP:"+x["low_cutoff"]+"Hz LP:"+x["high_cutoff"]+"Hz") if fs in (1000,2500) else ""
        m=metadata(x["name"],fs,filters)
        m["note"]=("BIDS channel table. Reference FCz, no rereferencing." if fs in (1000,2500)
                   else "Sidecar units only. No confirmed EDF gain, reference or bandwidth.")
        source[sha(json.dumps(m,sort_keys=True).encode())]=m
    return source


def motor_starts(events,fs,n):
    expected=[("experiment_start",1),("task_start",61)]+[("task_performing_beep",t) for t in range(64,124,3)]
    expected.extend([("task_end",124),("experiment_end",184)])
    require(len(events)==len(expected) and n>=184,"schedule size")
    for e,(label,t) in zip(events,expected):
        require(e["trial_type"]==label and float(e["onset"])==t and int(e["sample"])==fs*t,"schedule")
    return [t+3*j for t in (1,64,124) for j in range(20)]


def motor(f,job):
    path=job["path"]
    b=read(f[path+"_eeg.edf"])
    require(b[8:88].strip().lower() in (b"",b"unknown",b"x",b"x x x x",b"anonymous"),"identifier guard")
    fields,c,n,dt,h=header(b)
    names,fs=(LEADS,300) if job["device"]=="DSI" else (MUSE,256)
    source=sensors(tsv(f[path+"_channels.tsv"]),names,fs)
    require(dt==1 and fields[0][-1]=="EDF Annotations" and b[192:197]==b"EDF+C","continuity")
    frame=np.frombuffer(b,offset=h,dtype="<i2").reshape(n,int(c.sum()))
    for j,rec in enumerate(frame[:,-c[-1]:]):
        require(rec.tobytes().startswith(f"+{j}\x14\x14".encode()),"EDF+ clock")
    times=motor_starts(tsv(f[path+"_events.tsv"]),fs,n)
    cols=[s.upper() for s in fields[0]]
    data=[]
    rails=[]
    for name in names:
        require(cols.count(name)==1,"EDF montage")
        j=cols.index(name)
        a=int(c[:j].sum())
        require(c[j]==fs,"EDF rate")
        x=np.stack([frame[t:t+2,a:a+fs].ravel() for t in times])
        lo,hi=int(fields[5][j]),int(fields[6][j])
        require(-32768<=lo<hi<=32767,"rails")
        rails.append(((x<=lo)|(x>=hi)).any(-1))
        data.append(x)
    x=np.stack(data,1).astype(float)
    y=np.repeat([0,1,0],20)
    return resample_poly(x-x.mean(-1,keepdims=True),200,fs,axis=-1,padtype="line"),np.stack(rails,1),y,source,[sha(b)]


def block(events,code,fs):
    for i in range(len(events)-25):
        seq=events[i:i+26]
        if not all(q["trial_type"]=="Stimulus/S"+code for q in seq):
            continue
        a=np.array([int(q["sample"]) for q in seq])
        if np.any(abs(np.diff(a)-2*fs)>3):
            continue
        require(all(abs(float(e["onset"])*fs-t)<.51 for e,t in zip(seq,a)),"marker disagreement")
        require(a[4]>=0 and a[4]+40*fs<a[25],"block bounds")
        return int(a[4])
    raise ValueError("no stable 40 s block")


def resting(f,job):
    p=job["path"]
    desc=json.loads(read(f[p+"_eeg.json"]))
    fs=int(desc["SamplingFrequency"])
    require(fs in (1000,2500) and desc["SamplingFrequency"]==fs and desc["EEGReference"]=="FCz","acquisition")
    h=read(f[p+"_eeg.vhdr"]).decode("utf-8-sig","replace")
    pairs=dict(s.strip().split("=",1) for s in h.splitlines() if "=" in s)
    require(pairs["DataOrientation"]=="MULTIPLEXED" and pairs["BinaryFormat"]=="IEEE_FLOAT_32"
            and int(pairs["NumberOfChannels"])==62 and float(pairs["SamplingInterval"])==1e6/fs,"BrainVision settings")
    labels=[pairs[f"Ch{i+1}"].split(",")[0].upper() for i in range(62)]
    require(len(set(labels))==62,"nonunique channel")
    ix=[labels.index(j) for j in MODERN]
    src=sensors(tsv(f[p+"_channels.tsv"]),MODERN,fs)
    events=tsv(f[p+"_events.tsv"])
    m=f[p+"_eeg.eeg"]
    digests=[]
    out=[]
    for code in ("200","210"):
        i=block(events,code,fs)
        a=i*62*4
        b=request(m["url"],a,a+40*fs*62*4,m["size"])
        digests.append(dict(sample=i,sha256=sha(b)))
        z=np.frombuffer(b,dtype="<f4").reshape(-1,62)[:,ix].T.reshape(19,20,2*fs).transpose(1,0,2)
        require(np.isfinite(z).all(),"nonfinite data")
        out.append(resample_poly(z.astype(float)-z.mean(-1,keepdims=True,dtype=float),200,fs,axis=-1,padtype="line"))
    return np.concatenate(out),np.zeros((40,19),bool),np.repeat([0,1],20),src,digests


def collect(root,db):
    base=private(root/db)
    f=index(db)
    jobs=assignments(db,f)
    write(base/"plan.json",jobs)
    def one(job):
        dest=base/(job["path"].split("/")[-1])
        saved=dest.with_suffix(".npz")
        info=dest.with_suffix(".json")
        if info.exists():
            m=json.loads(info.read_text())
            require(m["job"]==job and hashed(saved)==m["hash"],"changed cache")
            return m
        try:
            x,clip,y,src,hashes=(motor if db==MOTOR else resting)(f,job)
        except ValueError as e:
            return dict(job=job,rejected=str(e))
        require(x.shape==(len(y),clip.shape[1],400) and np.isfinite(x).all(),"shape")
        z=(x-x.mean(-1,keepdims=True))/np.maximum(x.std(-1,keepdims=True),1e-15)
        np.savez(saved,x=z.astype("<f4"),clip=clip,y=y)
        meta=dict(job=job,hash=hashed(saved),source_hashes=hashes,sources=src,signal=sha(z.astype("<f4").tobytes()))
        write(info,meta)
        return meta
    results=[]
    with ThreadPoolExecutor(5 if db==MOTOR else 3) as pool:
        tasks=[pool.submit(one,j) for j in jobs]
        for fut in as_completed(tasks):
            m=fut.result()
            results.append(m)
            if "rejected" in m:
                print(m["job"]["device"],m["rejected"],flush=True)
            if len(results)%10==0:
                print(db,len(results),flush=True)
    ok=[v for v in results if "rejected" not in v]
    require(ok and len({v["signal"] for v in ok})==len(ok),"unique signals")
    write(base/"index.json",dict(pin=PINS[db],records=sorted(results,key=lambda q:q["job"]["path"]),gate=ledgers(ok)))
    print(db,"accepted",len(ok),"/",len(jobs))


if __name__=="__main__":
    os.umask(0o077)
    collect(private(sys.argv[1]),sys.argv[2])
