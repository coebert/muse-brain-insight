"""Public sleep recording readers. Never use study keys, chin or demographics as EEG input."""
from pathlib import Path
import sys
import csv
import h5py
import io
import json
import os
import re
import time
import http.client
from urllib.request import urlopen
from zipfile import ZipFile
import numpy as np
from scipy.stats import rankdata

HERE=Path(__file__).resolve().parent
if (HERE.parent/"burden").is_dir():
    sys.path.insert(0,str(HERE.parent/"burden"))
import psg06
from ingest06 import hashed,sha,require,write,private,ledgers,header
from extract import channel,metadata,pin

OLD="35ebce7016714043989bac94b7ceb4dfc3d77cce4fa11305ddec55d005382bc6"
MANIFESTS={"nl":("hmc-sleep-staging/1.1","8089d591e654e8a312012c173a12173251929d522d7955064fa4cae223715db7"),
           "us":("challenge-2018/1.0.0","3af34948bcee480d4e34d6ed556f2e832e5234ddb17a4b0f964f0b28ddc47e8b")}
CODES=("wake","nonrem1","nonrem2","nonrem3","rem","undefined")
LEADS=("F4-M1","O2-M1","Chin1-Chin2")
PARTS={"development":("fit","selection","calibration"),"internal":("internal",),"external":("external",)}
NAMES=[f"{ch}_{field}" for ch in LEADS[:2] for field in
       [u+v for u in ("mean_","sd_") for v in ("delta","theta","alpha","sigma","beta")]+["entropy","relative_edge95"]]


def predecessor(root):
    p=root/"study06.zip"
    require(hashed(p)==OLD,"wrong predecessor")
    with ZipFile(p) as z:
        lock=json.loads(z.read("rest/lock.json"))
        dep=json.loads(z.read("penalty/lock.json"))
        require(lock["clinical_output"]==dep["clinical_output"]=="abstain" and lock["fs"]==256
            and lock["derivations"]==list(LEADS[:2]),"wrong scope")
        m={}
        for key in ("narrow","wide","penalised"):
            f=key=="penalised"
            raw=z.read(("penalty/" if f else "rest/")+key+".json")
            require(sha(raw)==(dep["weights"] if f else lock["models"][key]),"previous weights")
            m["old_"+key]=json.loads(raw)
        return m


def get(site,name,digest):
    require(re.fullmatch(r"[\w./-]+",name) and ".." not in name and not name.startswith("/"),"bad path")
    url="https://physionet.org/files/"+MANIFESTS[site][0]+"/"+name
    for trial in range(4):
        try:
            with urlopen(url,timeout=110) as response:
                if response.status!=200:
                    raise OSError("incomplete response")
                b=response.read()
            if sha(b)!=digest:
                raise OSError("release hash")
            return b
        except (OSError,EOFError,http.client.IncompleteRead):
            if trial==3:
                raise
            time.sleep(3*(trial+1))


def divide(nl,us):
    order=lambda k:sha(("chin07|"+k).encode())
    require(len(nl)==len(set(nl))==151 and "SN001" in nl and not {"SN014","SN064","SN135"}.intersection(nl),"Dutch roster")
    require(len(us)==len(set(us))==994 and "tr03-0005" in us,"US roster")
    a=["SN001"]+sorted(set(nl)-{"SN001"},key=order)
    b=sorted(set(us)-{"tr03-0005"},key=order)
    splits=["fit"]*70+["selection"]*20+["calibration"]*20+["internal"]*41+["external"]*80
    return [dict(id=k,site="nl" if k.startswith("SN") else "us",split=s)
            for k,s in zip(a+b[:80],splits,strict=True)]


def assets(row):
    k=row["id"]
    if row["site"]=="nl":
        stem="recordings/"+k
        return [stem+".edf",stem+"_sleepscoring.edf"]
    stem="training/"+k+"/"+k
    return [stem+".mat",stem+".hea",stem+"-arousal.mat"]


def inventory(root):
    files={}
    for s,(_,h) in MANIFESTS.items():
        p=root/(s+".sha")
        if not p.exists():
            p.write_bytes(get(s,"SHA256SUMS.txt",h))
        require(hashed(p)==h,"release changed")
        files[s]={v[1]:v[0] for v in (line.split() for line in p.read_text().splitlines())}
    n=[Path(k).stem for k in files["nl"] if re.fullmatch(r"recordings/SN\d{3}\.edf",k)]
    u=[Path(k).stem for k in files["us"] if re.fullmatch(r"training/(tr\d+-\d+)/\1\.hea",k)]
    plan=divide(n,u)
    sigs=[]
    for r in plan:
        r["hashes"]=[files[r["site"]][path] for path in assets(r)]
        sigs.append(r["hashes"][0])
    require(len(set(sigs))==len(sigs),"duplicate source")
    p=root/"allocation.json"
    if not p.exists():
        write(p,plan)
    require(json.loads(p.read_text())==plan,"assignment mismatch")
    return plan,files


def ages(files):
    b=get("us","age-sex.csv",files["us"]["age-sex.csv"])
    entries=list(csv.DictReader(b.decode().splitlines()))
    out={r["Record"]:int(r["Age"]) for r in entries if r["Record"].startswith("tr")}
    require(len(out)==994 and all(0<=v<=120 for v in out.values()),"demographic structure")
    return out


def features(z,fs,limit):
    if fs==256:
        return psg06.bands(z,limit)
    require(fs==200 and limit in (16,30) and z.shape[1:]==(15,400),"grid")
    freq=np.fft.rfftfreq(2*fs,1/fs)
    take=(freq>=.5)&(freq<limit)
    a=abs(np.fft.rfft(z*np.hanning(2*fs),axis=2)[:,:,take])**2
    p=a/np.maximum(a.sum(2,keepdims=True),1e-15)
    freq=freq[take]
    edges=[.5,4,8,13,16]+([30] if limit==30 else [])
    fractions=np.stack([p[:,:,(freq>=l)&(freq<r)].sum(2) for l,r in zip(edges,edges[1:])],axis=2)
    entropy=-(p*np.log(p+1e-15)).sum(2)/np.log(len(freq))
    edge=freq[(p.cumsum(2)>=.95).argmax(2)]/limit
    return np.column_stack([fractions.mean(1),fractions.std(1),entropy.mean(1),edge.mean(1)])


def descriptors(streams,fs,y):
    length=len(y)
    ok=np.ones(length,bool)
    out={16:[],30:[]}
    sources={}
    hashes=[]
    for j,(v,rail,pref) in enumerate(streams):
        require(v.ndim==1 and rail.shape==v.shape and len(v)//(30*fs)==length,"length mismatch")
        hashes.append(sha(v.astype("<f4").tobytes()))
        take=length*30*fs
        x=v[:take].reshape(length,15,2*fs).astype(float)
        x-=x.mean(-1,keepdims=True)
        dev=x.std(-1,keepdims=True)
        z=x/np.maximum(dev,1e-15)
        valid=(np.isfinite(z).all((1,2)) & (dev.min((1,2))>0) & (~rail[:take].reshape(length,-1).any(1))
            & (abs(z).max((1,2))<12) & ((np.diff(x,axis=-1)!=0).sum(-1).min(1)>40))
        if j<2:
            name=psg06.CHANNELS[j] if fs==256 else LEADS[j]
            src=metadata(name,fs,pref)
            src["note"]+=" Native "+LEADS[j]+". Relative spectra only."
            sources[sha(json.dumps(src,sort_keys=True).encode())]=src
            ok&=valid
            if j==0:
                first=z
            else:
                ok&=(np.max(abs((first*z).mean(2)),axis=1)<.999999)
            for cutoff in out:
                out[cutoff].append(features(z,fs,cutoff))
        else:
            freq=np.fft.rfftfreq(2*fs,1/fs)
            band=(freq>=20)&(freq<45)
            power=abs(np.fft.rfft(x*np.hanning(2*fs),axis=2)[:,:,band])**2
            emg=np.median(power.sum(2),axis=1)
            emg[~valid|(emg<=0)]=np.nan
    require(len(hashes)==3,"incomplete leads")
    ranks=rankdata(emg,nan_policy="omit")/max(1,np.isfinite(emg).sum())
    arrays=dict(narrow=np.column_stack(out[16]),wide=np.column_stack(out[30]),y=y,ok=ok,chin=ranks)
    info=dict(sources=sources,signal=sha("".join(hashes).encode()),lead_hashes=hashes,epochs=length,
              usable=int((ok&(y>=0)).sum()),unknown=int((y<0).sum()))
    return arrays,info


def dutch(raw,scoring,key):
    psg06.mask(raw,key)
    f,c,n,dt,h=header(raw)
    require(dt==1 and raw[192:197].strip()==b"" and 3600<=n<86400,"unexpected EDF")
    frames=np.frombuffer(raw,dtype="<i2",offset=h).reshape(n,int(c.sum()))
    y=psg06.annotations(scoring,key,raw[168:184],n//30)
    def streams():
        for name in psg06.CHANNELS:
            yield channel(f,c,frames,dt,name.upper(),256)
    return descriptors(streams(),256,y)


def epoch_labels(a):
    require(a.ndim==2 and len(a)==6 and a.shape[1]>=6000 and np.all((a==0)|(a==1)),"stage mask")
    n=a.shape[1]//6000
    full=a[:,:n*6000].reshape(6,n,6000)
    v=full.all(axis=2)
    usable=(full.any(axis=2).sum(0)==1)&(v.sum(0)==1)&~v[-1]
    return np.where(usable,v.argmax(0),-1)


def stages_us(content,n):
    with h5py.File(io.BytesIO(content),"r") as f:
        stages=f["data/sleep_stages"]
        require(set(stages)==set(CODES) and all(stages[k].shape==(1,n) for k in CODES),"US reference shape")
        return epoch_labels(np.stack([stages[k][0,:] for k in CODES]))


def fields_us(raw,key):
    lines=raw.decode("ascii").splitlines()
    head=lines[0].split()
    require(len(head)==4 and head[:3]==[key,"13","200"] and len(lines)==14,"US identifier or sampling rate")
    n=int(head[3])
    require(3600*200<=n<86400*200,"duration")
    fields=[line.split() for line in lines[1:]]
    require(all(len(a)==9 and a[0]==key+".mat" and a[1]=="16+24" for a in fields),"US header layout")
    channels=[]
    for ch in LEADS:
        matches=[j for j,f in enumerate(fields) if f[-1]==ch]
        require(len(matches)==1,"US montage")
        j=matches[0]
        require(fields[j][2:5]==["1/uV","16","0"],"US conversion")
        channels.append((j,int(fields[j][5]),int(fields[j][6])))
    return n,channels


def american(raw,info,scoring,key):
    n,lead_info=fields_us(info,key)
    require(len(raw)==24+26*n and np.frombuffer(raw,"<i4",5).tolist()==[30,13,n,0,4]
            and raw[20:24]==b"val\0","invalid signal matrix")
    frame=np.frombuffer(raw,dtype="<i2",offset=24).reshape(n,13)
    y=stages_us(scoring,n)
    def streams():
        for j,first,check in lead_info:
            x=frame[:,j]
            require(int(x[0])==first and int(x.sum())%65536==check%65536,"lead integrity")
            yield x.astype(np.float32),(x<=-32768)|(x>=32767),""
    return descriptors(streams(),200,y)


def stamp(root):
    app=Path(os.environ.get("MG_APP_ROOT",HERE.parents[1]))
    return dict(version="07",allocation=hashed(root/"allocation.json"),reader=hashed(Path(__file__)),
        plan=hashed(HERE/"PLAN.md"),old=hashed(root/"study06.zip"),grid=hashed(Path(psg06.__file__)),
        sets={s:m[1] for s,m in MANIFESTS.items()},shared=pin(),gate=hashed(app/"src/lib/eeg/harmonization.ts"))
