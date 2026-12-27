"""Public NMT-Events 1.0, interval checks and descriptive scalp features.
No EDF patient fields, absolute times or per-record results are exported.
"""
import csv
import io
import json
import os
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.request import Request,urlopen
from zipfile import ZipFile
import numpy as np
from records04 import private,write,sha
from extract import header,channel,metadata,ledgers,pin

SIZE=10283989823
URL="https://zenodo.org/records/21630052/files/NMT-Events.zip"
CENTRAL="4d1e96a713cb54736a19a0c2a704a86481179bf8ce59a6d9a8f41f0e972f8220"
LEADS="FP1 FP2 F3 F4 C3 C4 P3 P4 O1 O2 F7 F8 T3 T4 T5 T6 FZ PZ CZ".split()
SPLITS=("fit","selection","calibration","test")
SSW={"spike and wave","spike wave","spikes","polyspikes","polyspikes and wave","sharp waves","sharp wave"}
DELTA={"delta slow waves","delta waves"}


def fetch(start,end):
    if not 0<=start<end<=SIZE or end-start>135_000_000:
        raise ValueError("unsafe interval")
    for j in range(4):
        try:
            req=Request(URL,headers={"Range":f"bytes={start}-{end-1}","Accept-Encoding":"identity"})
            with urlopen(req,timeout=65) as f:
                if f.status!=206 or f.headers["Content-Range"]!=f"bytes {start}-{end-1}/{SIZE}":
                    raise OSError("incorrect range response")
                data=f.read(end-start+1)
                if len(data)!=end-start:
                    raise OSError("truncated source")
                return data
        except (OSError,EOFError):
            if j==3:
                raise
            time.sleep(2**j)


class Blocks(io.RawIOBase):
    """Exact byte slices only. ZipFile checks uncompressed lengths and CRC."""
    def __init__(self,tail,segment=b"",start=0):
        super().__init__()
        self.pos=0
        self.blocks=[(SIZE-len(tail),tail),(start,segment)]
    def tell(self):
        return self.pos
    def seekable(self):
        return True
    def seek(self,k,whence=0):
        self.pos=[0,self.pos,SIZE][whence]+k
        if self.pos<0:
            raise ValueError("negative index")
        return self.pos
    def read(self,n=-1):
        end=SIZE if n<0 else min(SIZE,self.pos+n)
        if end<=self.pos:
            return b""
        for a,block in self.blocks:
            if a<=self.pos and end<=a+len(block):
                left=self.pos-a
                self.pos=end
                return block[left:end-a]
        raise ValueError("read outside verified block")


def clock(s):
    m=re.fullmatch(r"(\d{1,2}):(\d{2}):(\d{2})(?::(\d{3}))?",s)
    if not m:
        raise ValueError("clock precision")
    h,minutes,sec,ms=map(int,m.groups(default="0"))
    if h>23 or minutes>59 or sec>59:
        raise ValueError("clock range")
    return ((h*60+minutes)*60+sec)*1000+ms


def mapped(row):
    label=row["Comment"].strip().lower()
    return 1 if label in SSW else 2 if label in DELTA else -1


def labels(rows,n):
    """Return timing hypotheses, never a diagnosis. An ambiguous time blocks that file's event analysis."""
    t=np.arange(n,dtype=np.int64)*2000
    if not rows:
        return np.zeros(n,int),"control"
    unknown=np.full(n,-1)
    if not rows[0]["File Start"] or sum(bool(r["File Start"]) for r in rows)!=1:
        return unknown,"missing or multiple starts"
    active=np.zeros((n,3),dtype=bool)
    edge=np.zeros(n,bool)
    try:
        base=clock(rows[0]["File Start"])
        for r in rows:
            a=clock(r["Start time"])-base
            b=clock(r["End time"])-base
            if not 0<=a<b<=n*2000+1999:
                return unknown,"outside recording"
            overlap=np.minimum(t+2000,b)-np.maximum(t,a)
            kind=mapped(r)
            edge|=overlap>0
            if kind<0:
                active[:,0]|=overlap>0
            else:
                active[:,kind]|=overlap>=500
    except ValueError as e:
        return unknown,str(e)
    result=np.zeros(n,dtype=int)
    result[edge]=-1
    for j in (1,2):
        result[active[:,j] & (active.sum(1)==1)]=j
    return result,"relative CSV only"


def assignments(fs,cs):
    if len(fs)!=1075 or len(cs)!=113 or set(cs)!={i for i,f in fs.items() if "/Abnormal EDF Files/" in f.filename}:
        raise ValueError("source association")
    if len(set((v.CRC,v.file_size) for v in fs.values()))!=len(fs):
        raise ValueError("duplicate member")
    out={}
    preflight=set(sorted(cs)[:4])
    for y,keys in enumerate((set(fs)-set(cs),set(cs))):
        ids=sorted(keys,key=lambda i:(i not in preflight,sha(f"nmt04|{i}".encode())))[:113]
        for code,subset in zip(ids,["fit"]*65+["selection"]*12+["calibration"]*12+["test"]*24,strict=True):
            if code in out:
                raise ValueError("subject overlap")
            out[code]=dict(id=code,split=subset,abnormal=y)
    return out


def inventory():
    tail=fetch(SIZE-600000,SIZE)
    with ZipFile(Blocks(tail)) as z:
        if sha(tail[z.start_dir-(SIZE-len(tail)):])!=CENTRAL:
            raise ValueError("source directory changed")
        fs={int(Path(f.filename).stem):f for f in z.infolist() if f.filename.endswith(".edf")}
        cs={int(Path(f.filename).stem):f for f in z.infolist() if f.filename.endswith(".csv")}
        offsets=sorted({f.header_offset for f in z.infolist()}|{z.start_dir})
        end=dict(zip(offsets[:-1],offsets[1:],strict=True))
    plan=assignments(fs,cs)
    raw=fetch(0,min(f.header_offset for f in fs.values()))
    annotations={}
    with ZipFile(Blocks(tail,raw)) as z:
        for k,f in cs.items():
            body=z.read(f.filename)
            annotations[k]=list(csv.DictReader(io.StringIO(body.decode("latin1"))))
            plan[k]["annotation_sha256"]=sha(body)
    for k,r in plan.items():
        f=fs[k]
        r.update(crc=f.CRC,size=f.file_size)
    return plan,fs,end,annotations,tail


def ratios(window,saturation):
    """Only shape and relative power. Do not calculate clinical amplitudes or impute a gain."""
    if window.ndim!=3 or window.shape[1:]!=(19,400) or not np.isfinite(window).all():
        raise ValueError("incompatible EEG")
    centered=window.astype(np.float64)-window.mean(-1,keepdims=True,dtype=np.float64)
    scale=centered.std(-1,keepdims=True)
    ok=~saturation & (scale.min((1,2))>0)
    z=centered/np.where(scale>0,scale,1)
    crest=np.max(abs(z),axis=-1)
    ok&=crest.max(1)<12
    ok&=(np.diff(window,axis=2)!=0).sum(-1).min(1)>40
    cov=(z@np.swapaxes(z,1,2))/400
    ok&=np.triu(abs(cov),k=1).max((1,2))<.999999
    f=np.fft.rfftfreq(400,1/200)
    valid=(f>=.5)&(f<30)
    band=f[valid]
    power=abs(np.fft.rfft(z*np.hanning(400),axis=-1)[...,valid])**2
    total=power.sum(-1,keepdims=True)
    ok&=total.min((1,2))>0
    p=power/np.maximum(total,1e-12)
    frac=[p[..., (band>=a)&(band<b)].sum(-1) for a,b in ((.5,4),(4,8),(8,13),(13,16),(16,30))]
    entropy=-(p*np.log(p+1e-12)).sum(-1)/np.log(len(band))
    edge=band[np.argmax(p.cumsum(-1)>=.95,axis=-1)]/30
    peak=band[p.argmax(-1)]/30
    variation=np.mean(abs(np.diff(z,axis=-1)),axis=-1)
    feat=np.stack([*frac,entropy,edge,peak,variation,crest,np.log((frac[2]+1e-12)/(frac[0]+1e-12))],axis=2)
    feat[~ok]=np.nan
    return feat.astype(np.float32),ok


def measure(raw,rows):
    fields,c,n,period,h=header(raw)
    # Only coded releases with the explicit anonymous name placeholder.
    if b"anonymous" not in raw[8:88].lower().split() or raw[192:197].strip():
        raise ValueError("unsupported de-identification or format")
    if period!=1 or not 10<=n<=18000:
        raise ValueError("duration")
    data=np.frombuffer(raw,offset=h,dtype="<i2").reshape(n,int(c.sum()))
    length=n//2
    y,timing=labels(rows,length)
    aligned=None
    if rows:
        try:
            aligned=clock(raw[176:184].decode().replace(".",":"))==clock(rows[0]["File Start"])
        except ValueError:
            aligned=False
    meta={}
    channels=[]
    sat=np.zeros(length,bool)
    dig=[]
    for lead in LEADS:
        x,rail,fil=channel(fields,c,data,period,lead,200)
        s=metadata(lead,200,fil)
        s["note"]+=" Amplitude calibration unverified. Relative shape only."
        meta[sha(json.dumps(s,sort_keys=True).encode())]=s
        v=x[:length*400].reshape(-1,400)
        dig.append(sha(v.astype("<f4",copy=False).tobytes()))
        sat|=rail[:v.size].reshape(-1,400).any(1)
        channels.append(v)
    results=[]
    for k in range(0,length,128):
        window=np.stack([v[k:k+128] for v in channels],axis=1)
        feat,ok=ratios(window,sat[k:k+128])
        paired=abs(feat[:,:16:2]-feat[:,1:16:2])
        agg=np.concatenate([feat.mean(1),feat.max(1),feat.min(1),feat.std(1),paired.max(1),
                            feat[:,[0,1,2,3,10,11]].mean(1)-feat[:,[6,7,8,9,14,15]].mean(1)],axis=1)
        results.append((agg,ok))
    X,ok=[np.concatenate(q) for q in zip(*results)]
    if not np.isfinite(X[ok]).all() or ok.sum()<30:
        raise ValueError("insufficient clean signal")
    return dict(X=X,clean=ok,y=y),dict(sources=meta,signal=sha("".join(dig).encode()),windows=length,
          clean=int(ok.sum()),timing=timing,clock_match=aligned,spans=len(rows))


def acquire(root,stage,workers):
    plan,fs,end,annotations,tail=inventory()
    p=root/"planN.json"
    order=[plan[i] for i in sorted(plan)]
    if p.exists() and json.loads(p.read_text())!=order:
        raise ValueError("changed NMT assignments")
    if not p.exists():
        write(p,order)
    if stage=="test" and not (root/"nfreeze/lock.sha256").exists():
        raise ValueError("freeze before assessment")
    cache=root/"ratio_features"
    cache.mkdir(exist_ok=True)
    def one(k):
        row=plan[k]
        token=sha(json.dumps([pin(),sha(Path(__file__).read_bytes()),row,CENTRAL],sort_keys=True).encode())
        path=cache/f"{k}.npz"
        info=cache/f"{k}.json"
        if info.exists():
            v=json.loads(info.read_text())
            if v["token"]!=token or ("rejected" not in v and sha(path.read_bytes())!=v["hash"]):
                raise ValueError("changed features")
            return v
        f=fs[k]
        lo,hi=f.header_offset,end[f.header_offset]
        with ZipFile(Blocks(tail,fetch(lo,hi),lo)) as z:
            raw=z.read(f.filename)
        if len(raw)!=row["size"]:
            raise ValueError("member length changed")
        result=dict(row=row,token=token,digest=sha(raw))
        try:
            d,desc=measure(raw,annotations.get(k,[]))
        except ValueError as e:
            result["rejected"]=str(e)
        else:
            np.savez(path,**d)
            result.update(desc,hash=sha(path.read_bytes()))
        write(info,result)
        return result
    keys=[k for k in plan if (plan[k]["split"]=="test")== (stage=="test")]
    out=[]
    errors=[]
    with ThreadPoolExecutor(workers) as pool:
        pending={pool.submit(one,i):i for i in sorted(keys,key=lambda i:fs[i].header_offset)}
        for f in as_completed(pending):
            try:
                out.append(f.result())
            except Exception as e:
                errors.append((pending[f],type(e).__name__,str(e)[:90]))
            if len(out)%10==0:
                print("NMT",len(out),Counter(d.get("rejected","accepted") for d in out),flush=True)
    if errors:
        raise RuntimeError(errors)
    out.sort(key=lambda r:r["row"]["id"])
    valid=[r for r in out if "rejected" not in r]
    if not valid or len(set(v["signal"] for v in valid))!=len(valid):
        raise ValueError("empty or repeated recordings")
    write(root/("N"+stage+".json"),dict(records=out,harmonization=ledgers(valid),reader=pin()))
    print("complete",len(valid),Counter(v["timing"] for v in valid))


if __name__=="__main__":
    os.umask(0o077)
    if sys.argv[1] not in ("development","test"):
        raise ValueError("invalid stage")
    acquire(private(Path(sys.argv[2])),sys.argv[1],int(sys.argv[3]) if len(sys.argv)>3 else 3)
