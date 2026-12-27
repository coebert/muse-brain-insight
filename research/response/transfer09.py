"""Run 2 in Coimbra. Only protocol-confirmed response positives, outside intended setting."""
import sys,os,json,io,re
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
from collections import Counter
import numpy as np
from scipy.io import loadmat
from scipy.signal import resample_poly
from read09 import LEADS,PROXY,gate,write,require,private,hashed,sha,tsv,process
from fit09 import frozen
import response08
from response08 import fetch,timed,pair,PIN,GROUPS


def targets(clock,n):
    markers=np.array([s for s,k in clock if k in (5,6)])
    out=[]
    for i,(t,k) in enumerate(clock[:-1]):
        p,c=clock[i+1]
        if k!=2 or c!=5 or not 75<=p-t<=750:
            continue
        if any(j in (5,6) for j in following(clock[i+2:])):
            continue
        if t>=625 and not np.any((markers>=t-625)&(markers<t)):
            out.append(t)
    require(len(out)<=pair(clock,n)[2]["paired"] and all(v-u>=500 for u,v in zip(out,out[1:])),"pair integrity")
    return np.array(out,dtype=int)


def following(seq):
    for _,k in seq:
        if k in (1,2,10):
            return
        yield k


def parse(key,b):
    info=json.loads(b["eeg.json"])
    require(info["TaskName"]=="simpleRT" and info["EEGReference"]=="between_Cz_and_CPz"
       and info["SamplingFrequency"]==500 and info["RecordingType"]=="continuous","Coimbra acquisition")
    a=loadmat(io.BytesIO(b["eeg.set"]),simplify_cells=True,
              variable_names="nbchan trials pnts srate xmin data chanlocs event subject".split())
    who=a.get("subject",[])
    n=int(a["pnts"])
    require((not np.size(who) or str(who)==key) and a["trials"]==1 and a["srate"]==500 and a["xmin"]==0
        and a["data"].shape==(a["nbchan"],n) and abs(info["RecordingDuration"]*500-n)<=1.01,"layout")
    names=[r["labels"] for r in a["chanlocs"]]
    ch=tsv(b["channels.tsv"])
    ids=[]
    for k in LEADS+PROXY:
        require(names.count(k)==1,"montage")
        j=names.index(k)
        require(ch[j]["name"]==k and ch[j]["type"]=="EEG" and ch[j]["units"]=="uV","lead mismatch")
        ids.append(j)
    clock=timed(a["event"],tsv(b["events.tsv"]),n)
    starts=targets(clock,n)
    raw=a["data"][ids]
    # Round 31.25 samples away from target. The final exclusive edge is 64 ms before the target.
    x=raw[:,starts[:,None]+np.arange(-532,-32)].transpose(1,0,2).astype(float)
    x-=x.mean(-1,keepdims=True)
    z=resample_poly(x,64,125,axis=-1,padtype="reflect")
    signal,ok,hf=process(z)
    valid=ok&(x[:,:8].std(-1).min(1)>0)
    return dict(x=signal[valid],hf=hf[valid]),dict(total=int(sum(k==2 for s,k in clock)),pairs=len(starts),
      passed=int(valid.sum()),signal=sha(raw.astype("<f4").tobytes()),leads=[sha(v.astype("<f4").tobytes()) for v in raw[:8]])


def identity(root):
    return dict(script=hashed(Path(__file__)),earlier=hashed(Path(response08.__file__)),manifest=PIN,
        model=hashed(root/"model/lock.json"),compatibility=gate(dict(reference="unknown",lowHz=None,highHz=None,
            sampleRateHz=256,note="Neuroscan, originally between Cz and CPz at 500 Hz. Within-window polyphase to 256 Hz. Eight-lead mean recomputed. Unknown passband."),LEADS))


def collect(root):
    frozen(root)
    cache=private(root/"transfer")
    stamp=identity(root)
    entries=json.loads(fetch("manifest.json"))
    index={e["path"]:e for e in entries}
    require(len(entries)==len(index),"duplicate paths")
    get=lambda k:fetch(k,index[k])
    require(json.loads(get("dataset_description.json"))["License"]=="CC0","licence")
    subjects={r["participant_id"]:r["group"] for r in tsv(get("participants.tsv"))}
    require(Counter(subjects.values())=={"Young":36,"Older":39} and
       all(re.fullmatch(r"sub-AB\d{1,2}",k) for k in subjects),"task roster")
    def one(k):
        p=cache/(k+".npz")
        j=p.with_suffix(".json")
        token=sha(json.dumps([stamp,k,subjects[k]],sort_keys=True).encode())
        if j.exists():
            row=json.loads(j.read_text())
            require(row["token"]==token and row["hash"]==hashed(p),"invalid task cache")
            return row
        stem=f"{k}/eeg/{k}_task-simpleRT_run-2_"
        arr,extra=parse(k,{name:get(stem+name) for name in ("events.tsv","channels.tsv","eeg.json","eeg.set")})
        np.savez_compressed(p,**arr)
        row=dict(id=k,group=subjects[k],hash=hashed(p),token=token,**extra)
        write(j,row)
        return row
    done=[]
    errors=[]
    with ThreadPoolExecutor(4) as pool:
        for i,f in enumerate(as_completed([pool.submit(one,k) for k in subjects]),1):
            try:
                done.append(f.result())
            except Exception as e:
                errors.append(e)
                print("failure",type(e).__name__,str(e)[:50])
            if i%10==0 or i==1:
                print(i,len(errors),flush=True)
    if errors:
        raise errors[0]
    previous=[v for stage in ("dev","test") for v in json.loads((root/(stage+".json")).read_text())["rows"]]
    hashes=[h for v in done+previous for h in v.get("leads",[])]
    require(len(set(hashes))==len(hashes),"cross-cohort duplicate")
    write(root/"transfer.json",dict(origin=stamp,rows=sorted(done,key=lambda r:r["id"])))


def load_task(root):
    doc=json.loads((root/"transfer.json").read_text())
    require(doc["origin"]==identity(root) and len(set(v["id"] for v in doc["rows"]))==75,"task drift")
    out=[]
    for r in doc["rows"]:
        p=root/"transfer"/(r["id"]+".npz")
        require(hashed(p)==r["hash"],"cache")
        with np.load(p,allow_pickle=False) as z:
            out.append(dict(z)|r)
    return out


if __name__=="__main__":
    os.umask(0o077)
    collect(private(sys.argv[1]))
