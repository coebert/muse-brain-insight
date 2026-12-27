"""Public simple reaction-time EEG. Positive responses only. Do not impute missing EMG."""
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
from collections import Counter
from urllib.request import urlopen
import csv,hashlib,http.client,io,json,os,re,sys,time
import numpy as np
from scipy.io import loadmat
from scipy.signal import resample_poly
from read08 import HERE,private,require,write,sha,hashed,ledgers
from fit08 import frozen
from read07 import features,metadata

BASE="https://data.nemar.org/on003690/v1.0.0/"
PIN="177f5c2d24e189dc2f42afdfebfc109b0c54f93d55ee5fb9925daef8a9fdd7ab"
BLOCK=15000
GROUPS=("Young","Older")


def fetch(name,entry=None):
    url=BASE+name
    if entry:
        require(entry["path"]==name and entry["bytes_url"]==url and entry["size"]<150000000,"asset location")
    for i in range(4):
        try:
            with urlopen(url,timeout=90) as f:
                b=f.read(150000000)
            if not entry:
                require(sha(b)==PIN,"release changed")
            else:
                alg=entry["checksum_algorithm"]
                require(alg in ("git","md5"),"checksum method")
                digest=(hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b) if alg=="git" else hashlib.md5(b))
                if digest.hexdigest()!=entry["checksum"] or len(b)!=entry["size"]:
                    raise OSError("bad release file")
            return b
        except (OSError,http.client.IncompleteRead):
            if i==3:
                raise
            time.sleep(2**i)


def tsv(raw):
    return list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig")),delimiter="\t"))


def timed(events,table,n):
    clock=[]
    for r in events:
        s=str(r["type"]).strip()
        if s in {"1","2","3","4","5","6","7","9","10","11"}:
            t=float(r["latency"])-1
            require(t.is_integer() and 0<=t<n,"signal markers")
            clock.append((int(t),int(s)))
    listed=[]
    for r in table:
        t,k=int(r["sample"]),int(r["value"])
        require(0<=t<n and abs(float(r["onset"])*500-t)<1e-4,"BIDS clock")
        if k in (2,5):
            require(r["trial_type"].strip().replace("_"," ")=={2:"go",5:"button press"}[k],"response type")
        listed.append((t,k))
    select=lambda ar:[x for x in ar if x[1] in (1,2,5)]
    require(select(clock)==select(listed) and any(k==2 for _,k in clock)
        and all(a[0]<=b[0] for a,b in zip(clock,clock[1:])),"marker mismatch")
    return clock


def pair(clock,n):
    pairs=[]
    for i,(t,k) in enumerate(clock[:-1]):
        press,code=clock[i+1]
        if k!=2 or code!=5 or not 75<=press-t<=750:
            continue
        for _,next_code in clock[i+2:]:
            if next_code in (1,2,10):
                break
            if next_code in (5,6):
                press=None
                break
        if press is not None:
            pairs.append((t,press))
    counts=np.zeros(n//BLOCK,int)
    starts=[]
    for t,u in pairs:
        if t//BLOCK==u//BLOCK and u//BLOCK<len(counts):
            counts[t//BLOCK]+=1
        start=t-50-BLOCK
        if start>=0 and (not starts or start>=starts[-1]+BLOCK):
            starts.append(start)
    return counts,starts,dict(targets=sum(k==2 for t,k in clock),presses=sum(k==5 for t,k in clock),
                               paired=len(pairs),same_block=int(counts.sum()))


def compatibility():
    sources={}
    for lead in ("F4-M1","O2-M1"):
        s=metadata(lead,200,"")
        s["note"]="Neuroscan 500 Hz between Cz and CPz. Recorded M1 subtracted from "+lead[:2]+". Per-block DC subtraction and polyphase 2/5, reflection. Unknown analogue bandwidth. Relative spectra only."
        sources[sha(json.dumps(s,sort_keys=True).encode())]=s
    return ledgers([dict(sources=sources)])


def transform(x,starts,padding="reflect"):
    require(padding in ("reflect","constant","line"),"padding")
    if not len(starts):
        return np.zeros((0,24)),np.zeros(0,bool)
    blocks=np.stack([x[:,s:s+BLOCK] for s in starts]).astype(float)
    require(blocks.shape==(len(starts),3,BLOCK),"block bounds")
    valid=np.isfinite(blocks).all((1,2)) & (blocks.reshape(len(starts),3,15,1000).std(3).min((1,2))>0)
    diff=blocks[:,:2]-blocks[:,2:3]
    # Remove DC before interpolation. Even tiny polyphase gain ripple can matter on a DC-coupled device.
    # 'constant' deliberately replicates the failed first pass without centring.
    if padding!="constant":
        diff-=diff.mean(-1,keepdims=True)
    v=resample_poly(np.where(valid[:,None,None],diff,0.),2,5,axis=-1,padtype=padding)
    v=v.reshape(len(starts),2,15,400)
    v-=v.mean(-1,keepdims=True)
    dev=v.std(-1,keepdims=True)
    z=v/np.maximum(dev,1e-15)
    valid&=np.isfinite(z).all((1,2,3))&(dev.min((1,2,3))>0)&(abs(z).max((1,2,3))<12)
    valid&=((np.diff(v,axis=-1)!=0).sum(-1).min((1,2))>40)
    valid&=np.max(abs((z[:,0]*z[:,1]).mean(2)),axis=1)<.999999
    return np.column_stack([features(z[:,i],200,30) for i in range(2)]),valid


def parse(key,b):
    info=json.loads(b["eeg.json"])
    require(info["TaskName"]=="simpleRT" and info["RecordingType"]=="continuous"
            and info["EEGReference"]=="between_Cz_and_CPz" and info["SamplingFrequency"]==500
            and info.get("EMGChannelCount",0)==0,"setup")
    fields="nbchan trials pnts srate xmin data chanlocs event subject".split()
    a=loadmat(io.BytesIO(b["eeg.set"]),simplify_cells=True,variable_names=fields)
    who=a.get("subject",[])
    require(not np.size(who) or str(who)==key,"identity field")
    n=int(a["pnts"])
    require(a["trials"]==1 and a["srate"]==500 and a["xmin"]==0 and a["data"].shape==(a["nbchan"],n)
            and abs(info["RecordingDuration"]*500-n)<=1.01 and BLOCK<=n<=600000,"format or duration")
    names=[r["labels"] for r in a["chanlocs"]]
    ch=tsv(b["channels.tsv"])
    idx=[]
    for k in ("F4","O2","M1"):
        require(names.count(k)==1,"ambiguous montage")
        j=names.index(k)
        require(j<len(ch) and ch[j]["name"]==k and ch[j]["type"]=="EEG" and ch[j]["units"]=="uV","lead mismatch")
        idx.append(j)
    x=a["data"][idx]
    clock=timed(a["event"],tsv(b["events.tsv"]),n)
    counts,starts,info=pair(clock,n)
    grid=range(0,n-BLOCK+1,BLOCK)
    wide,ok=transform(x,grid)
    pre,pok=transform(x,starts)
    line,lok=transform(x,grid,"line")
    return dict(wide=wide,ok=ok,counts=counts,pre=pre,pok=pok,line=line,lok=lok,
                first=transform(x,grid,"constant")[1],first_pre=transform(x,starts,"constant")[1]),dict(info,signal=sha(x.astype("<f4").tobytes()),tail=n%BLOCK)


def token(root):
    return dict(release=PIN,amendment=hashed(HERE/"PADDING.md"),reader=hashed(Path(__file__)),plan=hashed(HERE/"BEHAVIOUR.md"),
                calibration=hashed(root/"model/lock.json"),compatibility=compatibility())


def collect(root,workers=3):
    frozen(root)
    cache=private(root/"behaviour")
    stamp=token(root)
    entries=json.loads(fetch("manifest.json"))
    index={e["path"]:e for e in entries}
    require(len(entries)==len(index),"duplicate names")
    get=lambda path:fetch(path,index[path])
    require(json.loads(get("dataset_description.json"))["License"]=="CC0","licence")
    subjects={r["participant_id"]:(r["group"],int(r["age"])) for r in tsv(get("participants.tsv"))}
    require(len(subjects)==75 and Counter(r[0] for r in subjects.values())=={"Young":36,"Older":39}
            and all(re.fullmatch(r"sub-AB\d{1,2}",k) and 18<=age<=100 for k,(_,age) in subjects.items()),"roster")

    def one(key):
        row=dict(id=key,group=subjects[key][0],age=subjects[key][1])
        p=cache/(key+".npz")
        j=p.with_suffix(".json")
        tag=sha(json.dumps([row,stamp],sort_keys=True).encode())
        if j.exists():
            r=json.loads(j.read_text())
            require(r["token"]==tag and ("exclude" in r or r["hash"]==hashed(p)),"stale response cache")
            return r
        stem=f"{key}/eeg/{key}_task-simpleRT_run-1_"
        files=("eeg.json","channels.tsv","events.tsv","eeg.set")
        row["token"]=tag
        if not all(stem+k in index for k in files):
            row["exclude"]="missing run"
        else:
            b={k:get(stem+k) for k in files}
            row["raw"]=sha(b["eeg.set"])
            try:
                arr,m=parse(key,b)
                np.savez_compressed(p,**arr)
                row.update(m,hash=hashed(p))
            except ValueError as e:
                if str(e) not in {"setup","identity field","format or duration","ambiguous montage","lead mismatch",
                                  "BIDS clock","signal markers","response type","marker mismatch"}:
                    raise
                row["exclude"]=str(e)
        write(j,row)
        return row
    done={}
    failures=[]
    with ThreadPoolExecutor(workers) as pool:
        for i,f in enumerate(as_completed([pool.submit(one,k) for k in subjects]),1):
            try:
                r=f.result()
                done[r["id"]]=r
            except Exception as e:
                failures.append(e)
                print("read failed",type(e).__name__,flush=True)
            if i%5==0 or i==1:
                print("response",i,dict(Counter(r["exclude"] for r in done.values() if "exclude" in r)),flush=True)
    if failures:
        raise failures[0]
    rows=[done[k] for k in sorted(done)]
    for key in ("raw","signal"):
        digests=[r[key] for r in rows if key in r]
        require(len(set(digests))==len(digests),"duplicate run")
    doc=dict(stamp=stamp,records=rows)
    p=root/"responses.json"
    if p.exists():
        require(json.loads(p.read_text())==doc,"response inventory changed")
    else:
        write(p,doc)


def load_task(root):
    doc=json.loads((root/"responses.json").read_text())
    require(doc["stamp"]==token(root) and len(set(r["id"] for r in doc["records"]))==75,"stale challenge")
    rows=[]
    for r in doc["records"]:
        if "exclude" in r:
            continue
        p=root/"behaviour"/(r["id"]+".npz")
        require(hashed(p)==r["hash"],"response digest")
        with np.load(p,allow_pickle=False) as z:
            rows.append(dict(z)|r)
    return rows,dict(Counter(r["exclude"] for r in doc["records"] if "exclude" in r))


if __name__=="__main__":
    os.umask(0o077)
    collect(private(sys.argv[1]))
