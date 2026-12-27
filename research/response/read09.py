"""Toulouse n-back only. Private derived windows and aggregate evidence."""
from urllib.request import urlopen
import csv,hashlib,http.client,io,json,os,re,subprocess,sys,time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
import numpy as np
from scipy.io import loadmat

HERE=Path(__file__).resolve().parent
if (HERE.parent/"specificity").is_dir():
    sys.path.insert(0,str(HERE.parent/"specificity"))
from read08 import private,write,require,sha,hashed
from response08 import tsv

BASE="https://data.nemar.org/on004350/v1.0.0/"
RELEASE="9e89d9785f4e3f33721d726439e912527cc23aa4e78bffc10e4950f09d2e783d"
LEADS=("F3","F4","Fz","Cz","Pz","O1","O2","Oz")
PROXY=("C3","C4")
STAGES=("train","choice","cal","test")
FS=256
NEEDED=("channels.tsv","eeg.json","events.tsv","eeg.set")


def gate(source,channels,bands=("theta","alpha","beta")):
    payload=[dict(source=source|dict(channel=ch),bands=list(bands)) for ch in channels]
    log=subprocess.run(["node","--experimental-strip-types",str(HERE/"compat09.mjs")],
        input=json.dumps(payload),capture_output=True,text=True,check=True)
    return json.loads(log.stdout)


def montage():
    return gate(dict(reference="average",lowHz=1.,highHz=None,sampleRateHz=256,
        note="README reports average reference after 1 Hz high pass. Sidecar reports BioSemi CMS/DRL at acquisition. Recompute eight-lead mean from measured channels. No voltage features."),LEADS)


def asset(name,e=None):
    if e:
        require(e["path"]==name and e["bytes_url"]==BASE+name and e["size"]<=50000000,"unexpected asset")
    for j in range(4):
        try:
            with urlopen(BASE+name,timeout=80) as f:
                b=f.read(50000001)
            if e is None:
                require(sha(b)==RELEASE,"wrong NEMAR snapshot")
            else:
                alg=e["checksum_algorithm"]
                require(alg in ("git","sha256","md5"),"unknown digest")
                digest=hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest() if alg=="git" else hashlib.new(alg,b).hexdigest()
                if digest!=e["checksum"] or len(b)!=e["size"]:
                    raise OSError("wrong length or digest")
            return b
        except (OSError,http.client.IncompleteRead):
            if j==3:
                raise
            time.sleep(2**j)


def partition(ids):
    require(len(ids)==len(set(ids))==24 and set(ids)=={f"sub-{j:03d}" for j in range(1,25)},"participant keys")
    keys=["sub-001"]+sorted(set(ids)-{"sub-001"},key=lambda s:sha(("response09|"+s).encode()))
    return dict(zip(keys,["train"]*12+["choice"]*3+["cal"]*3+["test"]*6,strict=True))


def stem(k,visit,task):
    return f"{k}/ses-{visit}/eeg/{k}_ses-{visit}_task-NB{task}_"


def inventory(root):
    p=root/"source.json"
    if not p.exists():
        manifest=json.loads(asset("manifest.json"))
        # Retain only the coded BIDS subset. No source EEG paths or free text.
        entries={v["path"]:v for v in manifest if re.fullmatch(
            r"sub-\d{3}/ses-(pre|post)/eeg/sub-\d{3}_ses-(pre|post)_task-NB[23]_(eeg\.set|eeg\.json|channels\.tsv|events\.tsv)",v["path"])
            or v["path"] in ("participants.tsv","dataset_description.json")}
        require(json.loads(asset("dataset_description.json",entries["dataset_description.json"]))["License"]=="CC0","licence")
        parts=partition([r["participant_id"] for r in tsv(asset("participants.tsv",entries["participants.tsv"]))])
        expected=[stem(k,v,t)+j for k in parts for v in ("pre","post") for t in (2,3) for j in NEEDED]
        require(len(entries)==386 and all(f in entries for f in expected),"file roster")
        require(len({entries[n]["checksum"] for n in expected if n.endswith(".set")})==96,"possible duplicate")
        write(p,dict(release=RELEASE,parts=parts,entries=entries))
        (root/"private.salt").write_bytes(os.urandom(32))
        (root/"source.sha256").write_text(hashed(p))
    doc=json.loads(p.read_text())
    require(hashed(p)==(root/"source.sha256").read_text() and doc["release"]==RELEASE
        and doc["parts"]==partition(doc["parts"]),"roster changed")
    return doc


def provenance(root):
    app=Path(os.environ.get("MG_APP_ROOT",HERE.parents[1]))
    return dict(reader=hashed(HERE/"read09.py"),plan=hashed(HERE/"PLAN.md"),amendment=hashed(HERE/"DUPLICATES.md"),release=RELEASE,
      source=hashed(root/"source.json"),gate=hashed(HERE/"compat09.mjs"),
      compatibility=hashed(app/"src/lib/eeg/harmonization.ts"),montage=montage())


def align(events,rows,n):
    require(len(rows)==len(events) and len(rows)>10,"event count")
    times=[]
    for r,e in zip(rows,events):
        t=float(r["sample"])
        require(np.isfinite(t) and abs(float(r["onset"])*256-t)<.001 and 0<=t<n and
          abs(float(e["latency"])-1-t)<.001 and str(e["type"]).strip()==r["value"],"event clock")
        times.append(t)
    require(np.all(np.diff(times)>=0),"order")
    return np.array(times)


def trials(rows,times,task):
    """Author-coded targets only. The cue sequence, hit marker and time must agree."""
    values=[r["value"] for r in rows]
    idx=[i for i,v in enumerate(values) if v in ("A","B","C","D")]
    buttons=times[np.array(values)=="rt"]
    out=[]
    audit=Counter()
    for j,i in enumerate(idx):
        r=rows[i]
        if r["stimulus"]!="target":
            continue
        audit["targets"]+=1
        t=times[i]
        if j<task or values[idx[j-task]]!=values[i]:
            audit["sequence"]+=1
            continue
        if j+1==len(idx) or t<320 or not 384<=times[idx[j+1]]-t<=450 or not 384<=t-times[idx[j-1]]<=450:
            audit["irregular_or_end"]+=1
            continue
        if any(v not in ("A","B","C","D","rt") for v in values[idx[j-task]:idx[j+1]]):
            audit["irregular_or_end"]+=1
            continue
        markers=buttons[(buttons>=t)&(buttons<times[idx[j+1]])]
        y=r["response_type"]
        if y=="hit":
            if len(markers)!=1 or i+1>=len(rows) or values[i+1]!="rt" or rows[i+1]["response_type"]!="hit":
                audit["press_mismatch"]+=1
                continue
            rt=(markers[0]-t)*1000/256
            if not 150<=rt<=1500 or any(u["response_time"]=="n/a" or abs(float(u["response_time"])-rt)>.01
                      for u in (r,rows[i+1])):
                audit["latency_mismatch"]+=1
                continue
        elif y=="miss" and not len(markers) and r["response_time"]=="n/a":
            rt=0.
        else:
            audit["ambiguous_or_late"]+=1
            continue
        if np.any((buttons>=t-320)&(buttons<t)):
            audit["previous_press"]+=1
            continue
        out.append((int(np.floor(t)),int(y=="hit"),rt,j))
        audit["confirmed"]+=1
    require(audit["targets"]==sum(audit.values())-audit["targets"],"trial accounting")
    return out,dict(audit)


def crop(data,times,mode):
    end={"pre":-16,"early":64}[mode]
    require(data.ndim==2 and data.shape[0]==10 and np.all(times>=320) and np.all(times+64<len(data.T)),"bounds")
    return data[:,times[:,None]+np.arange(end-256,end)].transpose(1,0,2).astype(np.float64)


def process(x):
    require(x.shape[1:]==(10,256),"eight EEG and two proxy channels")
    raw=x[:,:8]
    ok=np.isfinite(raw).all((1,2))&(raw.std(-1).min(1)>0)&((np.diff(raw,axis=-1)!=0).sum(-1).min(1)>30)
    raw=np.where(ok[:,None,None],raw,0.)
    raw-=raw.mean(-1,keepdims=True)
    z=raw/np.maximum(raw.std(-1,keepdims=True),1e-15)
    duplicate=(np.abs(z@z.transpose(0,2,1)/256-np.eye(8)).max((1,2))>.999999)
    ref=raw-raw.mean(1,keepdims=True)
    ref-=ref.mean(-1,keepdims=True)
    std=ref.std(-1,keepdims=True)
    z=ref/np.maximum(std,1e-15)
    ok&=(std.min((1,2))>0)&(abs(z).max((1,2))<10)&~duplicate
    # Fixed single-epoch transform. No samples outside the crop.
    fourier=np.fft.rfft(z*np.hanning(256),axis=-1)
    fourier[:,:,:4]=0
    fourier[:,:,30:]=0
    v=np.fft.irfft(fourier,n=128,axis=-1)
    dev=v.std(-1,keepdims=True)
    ok&=(dev.min((1,2))>1e-8)
    v=v/np.maximum(dev,1e-12)
    pr=x[:,8]-x[:,9]
    f=abs(np.fft.rfft((pr-pr.mean(-1,keepdims=True))*np.hanning(256)))**2
    proxy=(f[:,35:45].sum(1)+f[:,55:76].sum(1))/np.maximum(f[:,4:76].sum(1)-f[:,45:55].sum(1),1e-15)
    proxy[(~np.isfinite(pr).all(1))|(pr.std(1)<=0)]=np.nan
    return v.astype("<f4"),ok,proxy


def unpack(b,k,t,salt):
    info=json.loads(b["eeg.json"])
    require(info["EEGChannelCount"]==64 and info["SamplingFrequency"]==256 and info["RecordingType"]=="continuous"
        and info["EEGReference"]=="BIOSEMI CMS/DRL" and info["TaskName"]==f"NB{t}","sidecar")
    columns=tsv(b["channels.tsv"])
    a=loadmat(io.BytesIO(b["eeg.set"]),simplify_cells=True,
      variable_names="subject nbchan pnts srate trials data chanlocs event xmin".split())
    # Compare coded study tokens across visits privately. Never save a literal token.
    tag=str(a["subject"])
    require(re.fullmatch(r"[A-Za-z0-9_-]{1,12}",tag),"unexpected subject field")
    n=int(a["pnts"])
    require(a["srate"]==256 and a["trials"]==1 and a["xmin"]==0 and a["data"].shape==(64,n)
       and a["nbchan"]==64 and abs(info["RecordingDuration"]*256-n)<=1.01,"layout")
    names=[r["labels"] for r in a["chanlocs"]]
    require(len(set(names))==64 and names==[r["name"] for r in columns] and set(LEADS+PROXY)<=set(names)
            and all(c["type"]=="EEG" and c["units"]=="uV" for c in columns if c["name"] in LEADS+PROXY),"montage")
    rows=tsv(b["events.tsv"])
    times=align(a["event"],rows,n)
    valid,audit=trials(rows,times,t)
    require(len(valid)>0,"zero targets")
    cue,y,rt,order=np.array(valid).T
    cue=cue.astype(int)
    x=a["data"][[names.index(lead) for lead in LEADS+PROXY]]
    arr=dict(y=y.astype(int),rt=rt,order=order.astype(int),cue=cue)
    for mode in ("pre","early"):
        v,ok,hf=process(crop(x,cue,mode))
        if mode=="early":
            ok&=(rt==0)|(rt>=375)
        v[~ok]=0
        arr.update({mode:v,mode+"_ok":ok,mode+"_proxy":hf})
    return arr,dict(audit=audit,unit=[sha(a.tobytes()) for a in arr["pre"][arr["pre_ok"]]],alias=sha(salt+tag.encode()),signal=sha(x.astype("<f4").tobytes()),
                    leads=[sha(v.astype("<f4").tobytes()) for v in x[:8]])


def unique(rows):
    units=[h for r in rows for h in r.get("unit",[])]
    require(len(set(units))==len(units),"duplicate exact EEG windows")
    ids={}
    for r in rows:
        if "alias" in r:
            ids.setdefault(r["id"],set()).add(r["alias"])
    require(all(len(v)==1 for v in ids.values()) and len(ids)==len(set().union(*ids.values())),"participant aliases")
    for key in ("signal","name"):
        values=[r[key] for r in rows if key in r]
        require(len(set(values))==len(values),"duplicated recording")
    leads=[h for r in rows for h in r.get("leads",[])]
    require(len(set(leads))==len(leads),"repeated EEG channel")


def quarantine(doc):
    # The release has two duplicate pre-NB2 event pairs despite distinct SET file hashes.
    by_digest={}
    for k in doc["parts"]:
        for v in ("pre","post"):
            for t in (2,3):
                key=doc["entries"][stem(k,v,t)+"events.tsv"]["checksum"]
                by_digest.setdefault(key,[]).append(k)
    return {k for v in by_digest.values() if len(v)>1 for k in v}


def jobs(doc,phase):
    return [dict(id=k,visit=v,task=t,split=s,name=f"{k}_{v}_{t}") for k,s in sorted(doc["parts"].items())
         if (s=="test")== (phase=="test") for v in ("pre","post") for t in (2,3)]


def collect(root,phase):
    require(phase in ("dev","test"),"phase")
    if phase=="test":
        from fit09 import frozen
        frozen(root)
    doc=inventory(root)
    stamp=provenance(root)
    rows=jobs(doc,phase)
    cache=private(root/"cache")
    salt=(root/"private.salt").read_bytes()
    def one(r):
        n=r["name"]
        p=cache/(n+".npz")
        j=p.with_suffix(".json")
        fingerprint=sha(json.dumps([stamp,r],sort_keys=True).encode())
        if j.exists():
            v=json.loads(j.read_text())
            require(v["token"]==fingerprint and ("exclude" in v or hashed(p)==v["hash"]),"stale cache")
            return v
        if r["id"] in quarantine(doc):
            return r|dict(exclude="duplicate_event_participant")
        if n=="sub-011_pre_2":
            return r|dict(exclude="author_flag")
        se=stem(r["id"],r["visit"],r["task"])
        payload={k:asset(se+k,doc["entries"][se+k]) for k in NEEDED}
        a,m=unpack(payload,r["id"],r["task"],salt)
        np.savez_compressed(p,**a)
        v=r|m|dict(token=fingerprint,hash=hashed(p))
        write(j,v)
        return v
    found={}
    fails=[]
    with ThreadPoolExecutor(4) as pool:
        for i,f in enumerate(as_completed([pool.submit(one,r) for r in rows]),1):
            try:
                r=f.result()
                found[r["name"]]=r
            except Exception as e:
                print(type(e).__name__,str(e)[:50],flush=True)
                fails.append(e)
            if i%5==0 or i==1:
                print(phase,i,len(rows),len(fails),flush=True)
    if fails:
        raise fails[0]
    picked=[found[r["name"]] for r in rows]
    unique(picked+(json.loads((root/"dev.json").read_text())["rows"] if phase=="test" else []))
    p=root/(phase+".json")
    out=dict(stamp=stamp,rows=picked)
    if p.exists():
        require(json.loads(p.read_text())==out,"inventory drift")
    else:
        write(p,out)
    print("Verified",phase,flush=True)


def load(root,phase):
    require(phase in ("dev","test"),"phase")
    doc=inventory(root)
    header=json.loads((root/(phase+".json")).read_text())
    rows=header["rows"]
    require(header["stamp"]==provenance(root) and all(r.items()<=v.items() for r,v in zip(jobs(doc,phase),rows,strict=True)),
            "manifest mismatch")
    unique(rows+(json.loads((root/"dev.json").read_text())["rows"] if phase=="test" else []))
    result=[]
    for r in rows:
        if "exclude" in r:
            continue
        p=root/"cache"/(r["name"]+".npz")
        require(hashed(p)==r["hash"],"window integrity")
        with np.load(p,allow_pickle=False) as d:
            result.append(dict(d)|r)
    return result


if __name__=="__main__":
    os.umask(0o077)
    collect(private(sys.argv[1]),sys.argv[2])
