"""Pre-score integrity amendment for the Indian release, no changes to fitted models."""
from read10 import *

FIX="f5626a97f952075e5d832c187cb4e3580a421f123bf1422ecab524dc2bf0980b"
OMIT="sub-012/eeg/sub-012_task-P300_run-1_"


def changed(old,new):
    keep=("eeg.set","eeg.json","events.tsv","channels.tsv")
    names=lambda d:{k for k in d if k.startswith("sub-") and k.endswith(keep)}
    require(names(old)==names(new) and len(names(old))==39*4,"release roster drift")
    diff={k for k in names(old) if (old[k]["checksum"],old[k]["size"])!=(new[k]["checksum"],new[k]["size"])}
    require(OMIT+"eeg.set" in diff and not diff-{OMIT+"eeg.set",OMIT+"eeg.json"},"additional changes")
    return len(diff)


def compare_versions(root):
    idx,_=inventory("in")
    base="https://data.nemar.org/on003061/v2.0.0/"
    with urlopen(base+"manifest.json",timeout=70) as r:b=r.read()
    require(sha(b)==FIX,"newer release changed")
    ls=json.loads(b)
    new={r["path"]:r for r in ls}
    require(len(ls)==len(new),"repeated asset")
    count=changed(idx,new)
    with urlopen(base+"dataset_description.json",timeout=40) as r:d=r.read()
    digest=hashlib.sha1(b"blob "+str(len(d)).encode()+b"\0"+d).hexdigest()
    require(digest==new["dataset_description.json"]["checksum"] and json.loads(d)["License"]=="CC0","terms")
    rows=load(root,"intest",False)
    kept=[r for r in rows if r["stem"]!=OMIT]
    require(len(kept)==38 and len(set(v["code"] for v in kept))==13,"release exclusion")
    write(root/"release.json",dict(version="10",clinical_use=False,clinical_output="abstain",old=PINS["in"][1],
          new=FIX,changed=count,retained=len(kept),excluded=1,compared=len(kept)*4,
          collection=hashed(root/"intest.json"),rule=hashed(HERE/"RELEASE.md"),script=hashed(HERE/"release10.py")))
    print("Excluded corrected run, verified",len(kept),"of",len(rows))


def verified(root,label,clips=False):
    rows=load(root,label,clips)
    if label!="intest":return rows
    r=json.loads((root/"release.json").read_text())
    require(r["new"]==FIX and r["old"]==PINS["in"][1] and r["script"]==hashed(HERE/"release10.py")
        and r["collection"]==hashed(root/"intest.json") and r["rule"]==hashed(HERE/"RELEASE.md"),"release verification")
    kept=[s for s in rows if s["stem"]!=OMIT]
    require(len(kept)==r["retained"]==38,"expected one quarantine")
    return kept


if __name__=="__main__":
    os.umask(0o077)
    compare_versions(private(sys.argv[1]))
