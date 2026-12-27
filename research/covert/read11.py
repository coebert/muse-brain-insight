"""Pinned public, coded source files. All individual-level data stay in the private run."""
import csv,io,os,sys,json,hashlib,http.client,time,math
from urllib.request import urlopen
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
import numpy as np
from scipy.io import loadmat
from scipy.signal import butter,sosfiltfilt,resample_poly

HERE=Path(__file__).resolve().parent
if (HERE.parent/"response").is_dir():
    sys.path[:0]=[str(HERE.parent/k) for k in ("response","nmb")]
from read09 import private,sha,hashed,write,require,gate

BASE="https://data.nemar.org/nm000245/v1.0.2/"
PIN="728b254981ca39a5ff3dfa83f955bfd9d9ca06d15a936c20d403706dddc9437b"
LEADS=("C3","C4","FC3","FC4","CP3","CP4","C1","C2","FC1","FC2","CP1","CP2","C5","C6","FC5","FC6","CP5","CP6")
ROLES=("train","choice","cal","test")
FS=128

def compat(fs=512):
    return gate(dict(reference="unknown",lowHz=None,highHz=None,sampleRateHz=fs,
                note=("BioSemi CMS/DRL, offline reference uncertain." if fs==512 else "PhysioNet, offline reference unknown.")+
                " Relative features only. Recompute local mean over measured central leads."),LEADS,("alpha","beta"))

def fetch(base,name,entry=None,pin=PIN):
    if entry:
        require(entry["bytes_url"]==base+name and entry["path"]==name and entry["size"]<=320000000,"unexpected source")
    else:
        require(name=="manifest.json","manifest required")
    for i in range(4):
        try:
            with urlopen(base+name,timeout=110) as f:
                data=f.read((entry["size"] if entry else 20000000)+1)
            if entry:
                alg=entry["checksum_algorithm"]
                require(alg in ("git","sha256","md5"),"digest")
                h=hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest() if alg=="git" else hashlib.new(alg,data).hexdigest()
                if len(data)!=entry["size"] or h!=entry["checksum"]:
                    raise OSError("length or digest mismatch")
            else:
                require(sha(data)==pin,"snapshot changed")
            return data
        except (OSError,http.client.IncompleteRead):
            if i==3:
                raise
            time.sleep(2**i)

def partition():
    keys=[1]+sorted(range(2,53),key=lambda k:sha(f"covert11|{k:02d}".encode()))
    return dict(zip(keys,["train"]*26+["choice"]*6+["cal"]*6+["test"]*14,strict=True))

def roster():
    m={e["path"]:e for e in json.loads(fetch(BASE,"manifest.json"))}
    def get(n):
        return fetch(BASE,n,m[n])
    require(json.loads(get("dataset_description.json"))["License"]=="CC-BY-4.0","licence")
    chan=[n for n in m if n.endswith("_channels.tsv")]
    require(len(chan)==52 and len({m[n]["checksum"] for n in chan})==1,"unexpected montage")
    rows=list(csv.DictReader(io.StringIO(get(chan[0]).decode("utf-8-sig")),delimiter="\t"))
    names=[r["name"] for r in rows]
    require(len(set(names))==len(rows)==64 and all(r["type"]=="EEG" and float(r["sampling_frequency"])==512 for r in rows),"channel map")
    leads=[names.index(k) for k in LEADS]
    require(leads==[12,49,9,44,17,54,11,48,10,45,18,55,13,50,8,43,16,53],"BioSemi order")
    items={i:m[f"sourcedata/s{i:02d}.mat"] for i in partition()}
    require(len({e["checksum"] for e in items.values() if e["checksum_algorithm"]=="sha256"})==52,"duplicate files")
    return items,leads

def preprocess(data,fs):
    """Independent within-window operations. No context or absolute amplitude feature."""
    z=np.asarray(data,np.float64).copy()
    require(z.ndim==3 and z.shape[1]==len(LEADS) and fs in (160,512) and
            z.shape[-1] in (fs*2,fs*2-1),"missing leads or clock")
    valid=np.isfinite(z).all((1,2))
    z[~valid]=0
    z-=z.mean(-1,keepdims=True)
    sd=z.std(-1,keepdims=True)
    valid&=(sd.min((1,2))>0)&((np.diff(z,axis=-1)!=0).sum(-1).min(1)>32)
    norm=z/np.maximum(sd,1e-12)
    valid&=(abs(norm@norm.transpose(0,2,1)/z.shape[-1]-np.eye(len(LEADS))).max((1,2))<.99999)
    z-=z.mean(1,keepdims=True)
    valid&=(abs(z/np.maximum(z.std(-1,keepdims=True),1e-12)).max((1,2))<10)
    sos=butter(4,[7,30],fs=fs,btype="bandpass",output="sos")
    z=sosfiltfilt(sos,z,axis=-1,padtype="odd",padlen=round(.20*fs))
    z=resample_poly(z,FS,fs,axis=-1,padtype="line")
    require(z.shape[-1]==256,"duration")
    z-=z.mean(-1,keepdims=True)
    scale=z.std((1,2),keepdims=True)
    valid&=(scale[:,0,0]>0)&(z.std(-1).min(1)>.03*scale[:,0,0])
    z/=np.maximum(scale,1e-15)
    valid&=np.isfinite(z).all((1,2))&(abs(z).max((1,2))<12)
    z[~valid]=0
    return z.astype("<f4"),valid

def muscle(x):
    """Four parallel measures. Not model inputs. No gain or microvolt estimates."""
    require(x.ndim==3 and x.shape[1:]==(4,3584),"EMG layout")
    def power(s):
        a=s.astype(float)
        a-=a.mean(-1,keepdims=True)
        z=abs(np.fft.rfft(a*np.hanning(1023),n=1024))**2
        return np.sqrt(z[:,:,60:110].sum(2)+z[:,:,131:191].sum(2))
    baseline=power(x[:,:,:1023])
    task=power(x[:,:,1536:2559])
    ok=np.isfinite(baseline+task).all(1)&(np.minimum(task,baseline).min(1)>0)
    ratio=np.ones_like(task)
    ratio[ok]=task[ok]/baseline[ok]
    return ratio,ok

def direction(ratio):
    left,right=ratio.reshape(-1,2,2).max(2).T
    return np.where((left>=2)&(left>=1.5*right),0,np.where((right>=2)&(right>=1.5*left),1,-1))

def bad_indices(e,n):
    bad=np.zeros((2,n),bool)
    for field in ("bad_trial_idx_voltage","bad_trial_idx_mi"):
        flags=e["bad_trial_indices"][field]
        require(len(flags)==2,"flag layout")
        for i,a in enumerate(flags):
            idx=np.atleast_1d(a).astype(float).ravel()
            require(np.all((idx==idx.astype(int))&(idx>=1)&(idx<=n)),"flag range")
            bad[i,idx.astype(int)-1]=True
    return bad

def merge(ds):
    return {k:np.concatenate([d[k] for d in ds]) for k in ds[0]}

def decode(e,k,leads):
    require(e["srate"]==512 and np.array_equal(e["frame"],[-2000,5000]),"clock")
    require(str(e["subject"]).strip().lower()in (f"s{k:02d}",f"subject {k}"),"coded key mismatch")
    out=[]
    for mode,a in enumerate(["movement","imagery"]):
        n=int(e["n_"+a+"_trials"])
        require(n in ((20,) if mode==0 else (100,120)),"trial count")
        events=e[a+"_event"]
        require(len(events)==3584*n and np.array_equal(np.flatnonzero(events),np.arange(n)*3584+1023)
            and (events[events!=0]==1).all(),"event grid")
        flags=bad_indices(e,n) if mode else np.zeros((2,n),bool)
        for side,b in enumerate(["left","right"]):
            raw=e[a+"_"+b]
            require(raw.shape==(68,n*3584),"original EEG+EMG required")
            z=raw[leads+[64,65,66,67]].reshape(len(leads)+4,n,3584).transpose(1,0,2)
            x,task=preprocess(z[:,:-4,1535:2559],512)
            pre,base=preprocess(z[:,:-4,:1023],512)
            ratio,emg=muscle(z[:,-4:])
            out.append(dict(person=np.full(n,k),run=np.full(n,k),mode=np.full(n,mode),y=np.full(n,side),
                x=x,pre=pre,task=task,base=base,emg=emg,flag=flags[side],ratio=ratio,arm=direction(ratio),
                digest=np.array([sha(row[:2].astype("<f4").tobytes()) for row in z])))
    return merge(out)

def paths(root,k):
    return root/f"cho{k:02d}.npz",root/f"cho{k:02d}.json"

def stamp(k):
    return dict(reader=hashed(HERE/"read11.py"),plan=hashed(HERE/"PLAN.md"),release=PIN,part=partition()[k])

def load(root,k):
    p,r=paths(root,k)
    require(json.loads(r.read_text())==stamp(k)|dict(archive=hashed(p)),"clip lock changed")
    with np.load(p,allow_pickle=False) as z:
        d=dict(z)
    d["file"]=d.pop("run")
    require(np.all(d["person"]==k) and np.all(d["file"]==k),"participant")
    return d

def collect(root,assessment=False):
    if assessment:
        from fit11 import locked
        locked(root)
    compat()
    items,leads=roster()
    keys=[k for k,v in partition().items() if (v=="test")==assessment]
    def process(k):
        p,r=paths(root,k)
        if r.exists():
            load(root,k)
            return
        item=items[k]
        buf=io.BytesIO(fetch(BASE,item["path"],item))
        e=loadmat(buf,simplify_cells=True,variable_names=["eeg"])["eeg"]
        buf.close()
        d=decode(e,k,leads)
        np.savez(p,**d)
        write(r,stamp(k)|dict(archive=hashed(p)))
    errors=[]
    with ThreadPoolExecutor(2) as pool:
        tasks={pool.submit(process,k):k for k in keys}
        for i,f in enumerate(as_completed(tasks)):
            try:
                f.result()
            except Exception as exc:
                errors.append((tasks[f],type(exc).__name__,str(exc)[:95]))
                print("review",errors[-1],flush=True)
            if i%4==0:
                print(i+1,"of",len(keys),flush=True)
    require(not errors,"unresolved source files")
    distinct(root,assessment)

def distinct(root,assessment):
    seen=set()
    for k,role in partition().items():
        if role=="test" and not assessment:
            continue
        d=load(root,k)
        for v in d["digest"]:
            require(v not in seen,"repeated EEG clip")
            seen.add(v)
    return len(seen)

if __name__=="__main__":
    collect(private(sys.argv[1]),"--test" in sys.argv)
