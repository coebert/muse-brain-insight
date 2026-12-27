"""Pinned research inputs only. Do not use these study transforms for clinical recordings."""
import hashlib,json,io,os,re,time,sys,csv,http.client
from pathlib import Path
from collections import Counter
from urllib.request import urlopen
from concurrent.futures import ThreadPoolExecutor,as_completed
import h5py
import numpy as np
from scipy.io import loadmat
from scipy.signal import resample_poly

HERE=Path(__file__).resolve().parent
if (HERE.parent/"response").is_dir():
    sys.path[:0]=[str(HERE.parent/k) for k in ("response","nmb")]
from read09 import private,sha,hashed,write,require,LEADS,gate,tsv
import read09

PINS={"us":("002893","7fbbf80d4f9c8bbac74e4821790f2a7697bb8e346ef2d701f9b0a2d2aa4308d4",49,52),
      "in":("003061","77d71d5c539b05c5032916e525b357bbdbf8a4f1b6209dca849773c7a9f190b2",13,39)}
AUX=("C3","C4","REye","LEye")
ACT=("high_tone","light_bar")
WORDS=("hear_word","look_word")
MODES=("auditory","visual")
STIM=ACT+("low_tone","dark_bar")
STAGES=("train","choice","cal","test")
ROLES=("press","focus","late")
SAMPLES={"pre":(-200,0),"evoked":(-160,40),"long":(-460,40),"late":(-125,75)}


def fetch(site,path,entry=None):
    ds,pin,_,_=PINS[site]
    url=f"https://data.nemar.org/on{ds}/v1.0.0/"+path
    if entry:
        require(entry["bytes_url"]==url and entry["path"]==path and entry["size"]<145000000,"unexpected release member")
    for attempt in range(4):
        try:
            with urlopen(url,timeout=100) as r:
                raw=r.read(145000001)
            if entry is None:
                require(path=="manifest.json" and sha(raw)==pin,"unexpected repository version")
            else:
                require(entry["checksum_algorithm"] in ("md5","git"),"unrecognised checksum")
                h=hashlib.md5(raw) if entry["checksum_algorithm"]=="md5" else hashlib.sha1(
                    b"blob "+str(len(raw)).encode()+b"\0"+raw)
                if h.hexdigest()!=entry["checksum"] or len(raw)!=entry["size"]:
                    raise OSError("release length or hash mismatch")
            return raw
        except (OSError,http.client.IncompleteRead):
            if attempt==3:
                raise
            time.sleep(2**attempt)


def split(groups):
    require(len(groups)==49 and Counter(groups.values())=={"younger":19,"older":30},"group counts")
    parts={}
    for group,sizes in (("younger",(10,2,2,5)),("older",(15,4,4,7))):
        names=sorted((k for k in groups if groups[k]==group),key=lambda k:(k!="sub-001",sha(("evoked10|"+k).encode())))
        parts.update(zip(names,np.repeat(STAGES,sizes).tolist(),strict=True))
    return parts


def inventory(site):
    ds,pin,count,runs=PINS[site]
    ls=json.loads(fetch(site,"manifest.json"))
    index={e["path"]:e for e in ls}
    require(len(index)==len(ls),"non-unique assets")
    get=lambda n:fetch(site,n,index[n])
    require(json.loads(get("dataset_description.json"))["License"]=="CC0","unrecognised terms")
    meta=tsv(get("participants.tsv"))
    keys=[r["participant_id"] for r in meta]
    require(len(meta)==len(set(keys))==count and all(re.fullmatch(r"sub-\d{3}",x) for x in keys),"coded rows")
    if site=="us":
        require(len({r["lab_id"] for r in meta})==count,"repeated study code")
        groups={r["participant_id"]:r["group"] for r in meta}
        parts=split(groups)
    else:
        groups=dict.fromkeys(keys,"other")
        parts={k:"example" if k=="sub-001" else "external" for k in keys}
    ages={r["participant_id"]:int(r["age"]) if r["age"].isdigit() else -1 for r in meta}
    require(all(v==-1 or 18<=v<=100 for v in ages.values()),"age information")
    prefixes=[n[:-10] for n in sorted(index) if n.startswith("sub-") and n.endswith("events.tsv")]
    require(len(prefixes)==runs and {x.split("/")[0] for x in prefixes}==set(keys),"release roster")
    for tail in ("events.tsv","eeg.set")+(("eeg.fdt",) if site=="us" else ()):
        require(len({index[p+tail]["checksum"] for p in prefixes})==runs,"duplicate release member")
    return index,[dict(stem=x,code=k,split=parts[k],group=groups[k],age=ages[k]) for x in prefixes for k in [x.split("/")[0]]]


def compatibility(site):
    source=dict(reference="unknown",sampleRateHz=250,lowHz=0.1 if site=="us" else None,highHz=60 if site=="us" else None,
        note=("Conflicting right versus averaged mastoid and 0.01 versus 0.1 Hz. Use conservative passband. "
              if site=="us" else "BioSemi CMS/DRL at 256 Hz. Crop then resample to 250 Hz. Unknown filters. ")+
              "Eight measured channels re-referenced. Unitless patterns only.")
    return gate(source,LEADS)


def identity(site):
    app=Path(os.environ.get("MG_APP_ROOT",HERE.parents[1]))
    return dict(release=PINS[site][1],reader=hashed(HERE/"read10.py"),plan=hashed(HERE/"PLAN.md"),
                adapter=hashed(Path(read09.__file__)),gate=hashed(Path(read09.__file__).with_name("compat09.mjs")),
                harmonization=hashed(app/"src/lib/eeg/harmonization.ts"),checks=compatibility(site))


def clock(rows,us=True,hz=250):
    require(249.5<=hz<=250.5 if us else hz==256,"unsupported clock")
    pos=np.array([int(r["sample"]) for r in rows])-(1 if us else 0)
    sec=np.array([float(r["onset"]) for r in rows])
    require(len(pos)>0 and pos.min()>=0 and np.all(np.diff(pos)>=0) and np.max(np.abs(sec*hz-pos))<.01,
            "BIDS event time mismatch")
    return pos


def manifest(root,site,phase):
    private(root/"metadata")
    idx,jobs=inventory(site)
    jobs=[j for j in jobs if ("dev" if j["split"] in STAGES[:3] else "test")==phase]
    def one(j):
        prefix=j["stem"]
        get=lambda n:fetch(site,prefix+n,idx[prefix+n])
        b=get("events.tsv")
        rows=tsv(b)
        side=json.loads(get("eeg.json"))
        cols=tsv(get("channels.tsv"))
        hz=side["SamplingFrequency"]
        times=clock(rows,site=="us",hz)
        names=[x["name"] for x in cols]
        require(side["RecordingType"]=="continuous" and
              side["EEGChannelCount"]==(33 if site=="us" else 64) and len(set(names))==len(names),"signal metadata")
        needed=LEADS+(AUX if site=="us" else AUX[:2])
        require(all(k in names for k in needed) and all(x["units"]=="microV" and x["type"]==
          ("EOG" if x["name"] in AUX[2:] else "EEG") for x in cols if x["name"] in needed),"channel type")
        name=site+"_"+sha(prefix.encode())[:16]
        info=dict(name=name,markers=rows,names=names,hz=hz,duration=side["RecordingDuration"],reference=side["EEGReference"])
        p=root/"metadata"/(name+".json")
        write(p,info)
        return j|dict(name=name,digest=hashed(p),events=sha(b),size=len(rows),reference=side["EEGReference"],nch=len(names))
    pairs=[]
    with ThreadPoolExecutor(5) as pool:
        futures={pool.submit(one,f):i for i,f in enumerate(jobs)}
        for f in as_completed(futures):
            try:pairs.append(f.result())
            except Exception as e:print("metadata error",futures[f],type(e).__name__,str(e)[:100],flush=True)
    require(len(pairs)==len(jobs),"unresolved metadata")
    pairs.sort(key=lambda a:a["stem"])
    write(root/(site+phase+"_index.json"),dict(rows=pairs,release=PINS[site][1]))
    print(site,phase,len(pairs),Counter(r["reference"] for r in pairs),Counter(r["nch"] for r in pairs))


def metadata(root,j):
    p=root/"metadata"/(j["name"]+".json")
    require(hashed(p)==j["digest"],"changed sidecar data")
    return json.loads(p.read_text())


def near(t,kind,hz,left,right):
    """Whether any sample in an ordered array sits in a closed time interval."""
    k=np.searchsorted(kind,t+hz*left)
    return k<len(kind) and kind[k]<=t+hz*right


def us_trials(rows,hz,n):
    t=clock(rows,True,hz)
    require(t[-1]<n,"events beyond recording")
    audit=Counter()
    marks=[];targets=[];gaps=[];shows=[];blocks={};standards=[]
    cue=None
    for i,(u,r) in enumerate(zip(t,rows)):
        typ=r["event_type"]
        cond=r["condition"]
        shift=cond=="shift_attention"
        if typ=="button_press":
            require(r["event_code"]=="201","button code")
            marks.append(u)
            continue
        if typ not in WORDS+STIM:
            gaps.append(u)
            cue=None
            continue
        shows.append(u)
        if typ in WORDS:
            cue=(u,typ,r["sub_block"],cond)
            continue
        focus=r["focus_modality"]
        relevant=(typ in ("high_tone","low_tone"))==(focus=="auditory")
        require(focus in MODES and r["attention_status"]==("attended" if relevant else "unattended") and
            cond in ("attend_"+focus,"shift_attention") and
            r["task_role"]==("infrequent_stimulus" if typ in ACT else "frequent_stimulus"),"task conflict")
        if (not cue or cue[2:]!=(r["sub_block"],cond) or
            (shift and (cue[1]=="hear_word")!=(focus=="auditory"))):
            gaps.append(u)
            if typ in ACT and relevant:targets.append(u)
            audit["missing_cue"]+=1
            continue
        if typ in ACT and relevant:
            targets.append(u)
            blocks[u]=(cue,typ,shift)
        elif typ=="low_tone":
            standards.append((u,cue,focus,shift))
    marks,targets,gaps,shows=[np.array(k,dtype=int) for k in (marks,targets,gaps,shows)]
    require(np.all(np.diff(marks)>0) and np.all(np.diff(shows)>0),"coincident markers")
    valid=set()
    out=[]
    def present(u,seconds):
        j=shows.searchsorted(u,side="right")
        return j<len(shows) and shows[j]-u>=seconds*hz and u+hz*.8<=min(n-1,shows[-1])
    for j,u in enumerate(targets):
        if u not in blocks:continue
        cue,typ,shift=blocks[u]
        def count(reason):
            if typ=="high_tone":audit[reason]+=1
        count("attended")
        if u<460 or not present(u,.16) or near(u,gaps,hz,-1.84,.8):
            count("boundary")
            continue
        if (j and u-targets[j-1]<=.8*hz) or (j+1<len(targets) and targets[j+1]-u<=.8*hz):
            count("competing")
            continue
        if near(u,marks,hz,-.8,-.0001):
            count("previous")
            continue
        events=marks[marks.searchsorted(u):marks.searchsorted(u+.8*hz,side="right")]
        if len(events)>1 or (len(events) and events[0]-u<.26*hz):
            count("ambiguous")
            continue
        response=int(bool(len(events)))
        rt=(events[0]-u)/hz if response else 0.
        if response:
            # Confirmation of the attention probe requires the response in the same cue period.
            nxt=np.searchsorted(t,events[0],side="right")
            if rows[nxt-1]["sub_block"]==cue[2] and rows[nxt-1]["condition"]==cue[3]:
                valid.add(cue[0])
        if typ=="high_tone":
            count("linked")
            out.append((u,"press",response,int(shift),rt,int(cue[1]=="hear_word"),cue[0],
                        present(u,.30) and (not response or rt>=.40)))
    for u,cue,focus,shift in standards:
        audit["ordinary"]+=1
        if (cue[0] not in valid or u<460 or u-cue[0]<hz*.8 or not present(u,.16)
           or near(u,gaps,hz,-1.84,.8) or near(u,targets,hz,-.6,.6) or near(u,marks,hz,-.6,.6)):
            continue
        audit["probe"]+=1
        out.append((u,"focus",int(focus=="auditory"),int(shift),0.,int(cue[1]=="hear_word"),cue[0],False))
    require(audit["attended"]==sum(audit[k] for k in ("boundary","competing","previous","ambiguous","linked")),"accounting")
    return sorted(out),dict(audit)


def india_trials(rows,n):
    t=clock(rows,False,256)
    require(t[-1]<n,"event boundary")
    labels=np.array([r["value"] for r in rows])
    responses=t[labels=="response"]
    targets=t[np.isin(labels,["oddball","oddball_with_reponse"])]
    gaps=t[~np.isin(labels,["oddball","oddball_with_reponse","response","standard","standard_with_reponse",
                           "noise","noise_with_reponse"])]
    shows=t[labels!="response"]
    audit=Counter()
    out=[]
    for i,r in enumerate(rows):
        if r["value"] not in ("oddball","oddball_with_reponse"):continue
        u=t[i]
        audit["attended"]+=1
        j=shows.searchsorted(u,side="right")
        if u<472 or j>=len(shows) or shows[j]-u<205 or near(u,gaps,256,-1.85,.80):
            audit["boundary"]+=1
            continue
        if near(u,targets,256,-.8,-.0001) or near(u,responses,256,-.8,-.0001):
            audit["previous"]+=1
            continue
        p=responses[responses.searchsorted(u):responses.searchsorted(u+.8*256,side="right")]
        if r["value"]=="oddball_with_reponse" and r["response_time"]!="n/a" and len(p)==1:
            rt=(p[0]-u)/256
            if rt<.26 or abs(rt*1000-float(r["response_time"]))>1.01:
                audit["timing"]+=1
                continue
        elif r["value"]=="oddball" and r["response_time"]=="n/a" and not len(p):
            rt=0.
        else:
            audit["ambiguous"]+=1
            continue
        audit["linked"]+=1
        out.append((u,"press",int(rt>0),0,rt,0,u,rt==0 or rt>=.4))
    return out,dict(audit)


def decode_us(b,info,j):
    rows=info["markers"]
    times=clock(rows,True,info["hz"])
    with h5py.File(io.BytesIO(b),"r") as f:
        def val(k):return float(f[k][0,0])
        def word(x):return "".join(map(chr,x[:].ravel()))
        def refs(k):return f[k][()].ravel()
        n=int(val("pnts"))
        require(val("trials")==1 and val("xmin")==0 and val("nbchan")==36 and
            abs(val("srate")-info["hz"])<1e-6 and abs(info["duration"]*info["hz"]-n)<1.01,"SET clock")
        require(word(f["data"])==j["stem"].split("/")[-1]+"eeg.fdt","unexpected data link")
        require([word(f[r]) for r in refs("chanlocs/labels")]==info["names"],"SET labels")
        lat=np.array([float(f[r][0,0]) for r in refs("event/latency")])
        require(len(lat)==len(rows) and abs(lat-1-times).max()<.01,"SET timing conflict")
        require(all(word(f[r])==y["event_type"] for r,y in zip(refs("event/type"),rows,strict=True)),"SET types")
    return n


def decode_india(b,m):
    a=loadmat(io.BytesIO(b),simplify_cells=True,variable_names="chanlocs pnts srate xmin trials nbchan data event".split())
    n=int(a["pnts"])
    require(a["srate"]==256 and a["trials"]==1 and a["xmin"]==0 and abs(m["duration"]*256-n)<=1.01 and
        a["data"].shape==(len(m["names"]),n) and [r["labels"] for r in a["chanlocs"]]==m["names"],"site mismatch")
    ts=clock(m["markers"],False,256)
    for e,u,r in zip(a["event"],ts,m["markers"],strict=True):
        require(abs(float(e["latency"])-1-u)<.01 and str(e["type"]).strip()==r["value"],"external event clock")
    return a["data"]


def sample(data,v,site):
    u,role,y,shift,rt,word,block,late=map(np.asarray,zip(*v))
    out=dict(cue=u,focus=role=="focus",y=y,shift=shift,rt=rt,word=word,block=block,late=late)
    if site=="us":
        x=data[:,u[:,None]+np.arange(-460,40)].transpose(1,0,2)
        out["base"]=x.copy()
        # Late clips are never built for trials failing the latency and interference rules.
        more=np.zeros((len(u),8,200),dtype="<f4")
        more[late]=data[:8,u[late,None]+np.arange(-125,75)].transpose(1,0,2)
        out["extra"]=more
    else:
        def warp(start,end,size):
            b=data[:,u[:,None]+np.arange(start,end)].transpose(1,0,2).astype(float)
            b-=b.mean(-1,keepdims=True)
            return resample_poly(b,size,end-start,padtype="reflect",axis=-1).astype("<f4")
        # Last sample precedes +160 ms. Polyphase filtering cannot see outside each crop.
        out["base"]=warp(-471,41,500)
        out["pre"]=warp(-205,0,200)
        out["evoked"]=warp(-164,41,200)
    return out


def distinct(rows):
    for k in ("events","stream","digest"):
        require(len({r[k] for r in rows})==len(rows),"duplicate recording or event stream")
    for k in ("channels","windows"):
        a=[s for r in rows for s in r[k]]
        require(len(set(a))==len(a),"duplicate channel or window")
    owners={}
    for r in rows:
        token=(r["site"],r["code"])
        require(owners.setdefault(token,r["split"])==r["split"],"split leakage")


def collect(root,site,phase):
    require((site,phase) in (("us","dev"),("us","test"),("in","test")),"unknown partition")
    if phase=="test":
        from fit10 import frozen
        frozen(root)
    p=root/(site+phase+"_index.json")
    if not p.is_file():
        manifest(root,site,phase)
    stamp=identity(site)
    idx,roster=inventory(site)
    meta=json.loads(p.read_text())
    jobs=meta["rows"]
    expected=[r for r in roster if (r["split"] in STAGES[:3])==(phase=="dev")]
    require(meta["release"]==PINS[site][1] and all(a.items()<=b.items() for a,b in zip(expected,jobs,strict=True)),"changed jobs")
    cache=private(root/"clips")
    def one(j):
        name=j["name"]
        path=cache/(name+".npz")
        sidecar=path.with_suffix(".json")
        z=sha(json.dumps([stamp,j],sort_keys=True).encode())
        if sidecar.exists():
            o=json.loads(sidecar.read_text())
            require(o["stamp"]==z and o["filehash"]==hashed(path),"cache drift")
            return o
        m=metadata(root,j)
        get=lambda s:fetch(site,j["stem"]+s,idx[j["stem"]+s])
        if site=="us":
            n=decode_us(get("eeg.set"),m,j)
            v,audit=us_trials(m["markers"],m["hz"],n)
            raw=np.frombuffer(get("eeg.fdt"),dtype="<f4").reshape(n,36).T
        else:
            raw=decode_india(get("eeg.set"),m)
            v,audit=india_trials(m["markers"],raw.shape[1])
        signals=raw[[m["names"].index(k) for k in LEADS+(AUX if site=="us" else AUX[:2])]].astype("<f4")
        require(len(v)>0 and np.isfinite(signals).all(),"empty or nonfinite source")
        clips=sample(signals,v,site)
        np.savez(path,**clips)
        result=j|dict(site=site,stamp=z,filehash=hashed(path),audit=audit,hz=m["hz"],
            stream=sha(signals.tobytes()),channels=[sha(w.tobytes()) for w in signals[:8]],
            windows=[sha(w[:8].tobytes()) for w in clips["base"]])
        write(sidecar,result)
        return result
    results={}
    errors=[]
    with ThreadPoolExecutor(3) as pool:
        fs={pool.submit(one,j):i for i,j in enumerate(jobs)}
        for f in as_completed(fs):
            try:results[fs[f]]=f.result()
            except Exception as e:
                print("Failed",fs[f],type(e).__name__,str(e)[:100],flush=True)
                errors.append(e)
            print(site,phase,len(results),len(jobs),flush=True)
    if errors:raise errors[0]
    rows=[results[i] for i in range(len(jobs))]
    past=[]
    if phase=="test":past.extend(load(root,"usdev",False))
    if site=="in":past.extend(load(root,"ustest",False))
    distinct(rows+past)
    write(root/(site+phase+".json"),dict(identity=stamp,rows=rows))


def load(root,label,clips=True):
    doc=json.loads((root/(label+".json")).read_text())
    require(doc["identity"]==identity(label[:2]),"reader drift")
    out=[]
    distinct(doc["rows"])
    for r in doc["rows"]:
        path=root/"clips"/(r["name"]+".npz")
        require(hashed(path)==r["filehash"],"clip drift")
        if clips:
            with np.load(path,allow_pickle=False) as f:out.append(r|dict(f))
        else:out.append(r)
    return out


if __name__=="__main__":
    os.umask(0o077)
    collect(private(sys.argv[1]),sys.argv[2],sys.argv[3])
