"""Secondary locked transfer. Interpret only run-specific task codes. No response labels."""
from read11 import *
from fit11 import locked
from cohorts import PINS,retrieve
import re
from collections import Counter

ALT="https://data.nemar.org/on004362/v2.0.0/"
OTHER="5df76e8afaff0ccf0804090cd674f6ecba5e4075f4f2594f38d4e4a4af0a9d98"
RUNS=(3,4,7,8,11,12)

def files():
    m={v["path"]:v for v in json.loads(fetch(ALT,"manifest.json",pin=OTHER))}
    text=retrieve("eegmmidb","SHA256SUMS.txt",PINS["eegmmidb"]).decode().splitlines()
    official={s.split()[1]:s.split()[0] for s in text}
    items={}
    for i in range(1,110):
        for r in RUNS:
            name=f"S{i:03d}/S{i:03d}R{r:02d}.edf"
            e=m["sourcedata/rawdata/"+name]
            require(e["checksum_algorithm"]=="sha256" and official[name]==e["checksum"],"inconsistent PhysioNet mirror")
            items[i,r]=e
    require(len({v["checksum"] for v in items.values()})==654,"duplicate file")
    return items

def events(b):
    n=int(b[236:244])
    require(int(b[184:192])==16896 and b[192:197]==b"EDF+C" and float(b[244:252])==1 and int(b[252:256])==65,"header")
    def values(offset,width):
        a=256+65*offset
        return [b[k:k+width].decode("ascii").strip().strip(".").lower() for k in range(a,a+65*width,width)]
    labels=values(0,16)
    hz=list(map(int,values(216,8)))
    require(labels[-1]=="edf annotations" and len(set(labels))==65 and all(k.lower() in labels for k in LEADS),"montage")
    require(hz[:64]==[160]*64 and len(b)==16896+2*n*sum(hz),"sample clock")
    require(all(len(set(values(o,8)[:64]))==1 for o in [96,104,112,120,128]),"mixed conversions")
    rows=np.frombuffer(b,offset=16896,dtype="<i2").reshape(n,-1)
    events=[]
    for j,line in enumerate(rows[:,10240:]):
        blocks=line.tobytes().rstrip(b"\0").split(b"\0")
        require(blocks[0]==b"+"+str(j).encode()+b"\x14\x14","record clock")
        for block in blocks[1:]:
            match=re.fullmatch(rb"\+([0-9.]+)\x15([0-9.]+)\x14T([012])\x14",block)
            require(match is not None,"annotation format")
            t,d,y=map(float,match.groups())
            require(j<=t<j+1 and d>0 and abs(round(t*160)-t*160)<1e-6,"annotation time")
            events.append((t,d,int(y)))
    require(len(events) in (30,31) and sum(v[2]!=0 for v in events)==15,"trial count")
    require(all((y==0)==(i%2==0) for i,(_,_,y) in enumerate(events)),"trial order")
    require(all(abs((t+d)-u)<.01 for (t,d,y),(u,_,_) in zip(events,events[1:])),"event bounds")
    require(all(d>=(3 if y else 2) and t+d<=n+.01 for t,d,y in events),"short window")
    # Some recordings have a second, conflicting time scale despite nominal header frequency.
    require(115<=n<=136 and all(3.5<=d<=4.6 for _,d,y in events if y),"duration anomaly")
    a=rows[:,:10240].reshape(n,64,160)[:,[labels.index(k.lower()) for k in LEADS]].transpose(1,0,2).reshape(len(LEADS),-1)
    return a,[(round(t*160),y-1) for t,d,y in events if y]

def parse(b,i,r):
    require(r in RUNS and 1<=i<=109,"not unilateral")
    data,ev=events(b)
    z=np.stack([data[:,t-320:t+480] for t,_ in ev])
    x,q=preprocess(z[:,:,-320:],160)
    pre,ok=preprocess(z[:,:,:320],160)
    return dict(x=x,pre=pre,task=q,base=ok,y=np.array([y for _,y in ev]),
        mode=np.full(15,int(r%2==0)),person=np.full(15,i+1000),run=np.full(15,i*100+r),
        digest=np.array([sha(row[:2].astype("<f4").tobytes()) for row in z]))

def stamp_ext(root):
    return dict(script=hashed(HERE/"transfer11.py"),reader=hashed(HERE/"read11.py"),
        lock=hashed(root/"model/lock.json"),official=PINS["eegmmidb"],mirror=OTHER)

def external(root):
    locked(root)
    compat(160)
    out=private(root/"physio")
    items=files()
    def process(idx):
        i,r=idx
        e=items[idx]
        target=out/f"{i}_{r}.npz"
        log=target.with_suffix(".json")
        source=stamp_ext(root)|dict(source=e["checksum"])
        if not log.exists():
            raw=fetch(ALT,e["path"],e)
            try:
                d=parse(raw,i,r)
            except ValueError as err:
                allowed={"header","montage","sample clock","mixed conversions","record clock","annotation format",
                    "annotation time","trial order","event bounds","short window","trial count","duration anomaly"}
                if str(err) not in allowed:
                    raise
                write(log,source|dict(exclusion=str(err)))
            else:
                np.savez(target,**d)
                write(log,source|dict(archive=hashed(target)))
        doc=json.loads(log.read_text())
        require(all(doc[k]==v for k,v in source.items()),"transfer changed")
        if "archive" in doc:
            require(hashed(target)==doc["archive"],"transfer digest")
        return doc.get("exclusion","accepted")
    counts=Counter()
    with ThreadPoolExecutor(6) as pool:
        for j,status in enumerate(pool.map(process,items)):
            counts[status]+=1
            if j%100==99:
                print(j+1,dict(counts),flush=True)
    write(root/"us.json",stamp_ext(root)|dict(tally=dict(counts),content=identity(root)))
    print(dict(counts),flush=True)

def identity(root):
    files=sorted((root/"physio").glob("*.json"))
    require(len(files)==654,"missing transfer")
    return sha("".join(hashed(p) for p in files).encode())

def transfer(root):
    summary=json.loads((root/"us.json").read_text())
    require(stamp_ext(root)|dict(content=identity(root),tally=summary["tally"])==summary,"transfer evidence")
    rows=[]
    seen=set()
    for k in partition():
        seen.update(load(root,k)["digest"])
    for i in range(1,110):
        for r in RUNS:
            p=root/"physio"/f"{i}_{r}.npz"
            doc=json.loads(p.with_suffix(".json").read_text())
            if "exclusion" in doc:
                continue
            require(hashed(p)==doc["archive"],"unverified transfer inputs")
            with np.load(p,allow_pickle=False) as z:
                d=dict(z)
            require(np.all(d["person"]==i+1000) and np.all(d["run"]==i*100+r),"wrong run")
            d["file"]=d.pop("run")
            for h in d["digest"]:
                require(h not in seen,"duplicate task segment")
                seen.add(h)
            rows.append(d)
    require(len(rows)==summary["tally"]["accepted"],"run count")
    return merge(rows),summary["tally"]

if __name__=="__main__":
    external(private(sys.argv[1]))
