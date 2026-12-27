"""Package allow-listed parameters, graph specifications and aggregate metrics only."""
from pathlib import Path
import json
import os
import sys
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED
from acquire05 import HERE,private,hashed,sha,PREVIOUS
from fit05 import TASKS,frozen
from stress05 import models
from transfer05 import EARLY


def package(root):
    frozen(root)
    models(root)
    files={}
    def add(p,name):
        if not p.is_file() or p.is_symlink() or name in files:
            raise ValueError("invalid member")
        files[name]=p.read_bytes()
    for base in ("model","tasks"):
        d=root/base
        lock=json.loads((d/"lock.json").read_text())
        names=lock["models" if base=="model" else "heads"]
        allowed=set(TASKS)|{"extent","lead"} if base=="model" else {"eyes","jaw"}
        if set(names)!=allowed:
            raise ValueError("unexpected model")
        for name in ["lock.json","lock.sha256"]+[k+".json" for k in sorted(allowed)]:
            add(d/name,f"{base}/{name}")
    for t in TASKS:
        d=root/"graphs"
        m=json.loads((d/(t+".io.json")).read_text())
        if (m["clinical_use"] or m["changed"] or m["weights"]!=hashed(root/"model"/(t+".json"))
            or m["study"]!=hashed(root/"model/lock.json") or m["sha256"]!=hashed(d/(t+".onnx"))):
            raise ValueError("unverified projection")
        for ext in ("io.json","onnx"):
            add(d/f"{t}.{ext}",f"graphs/{t}.{ext}")
    for name,key,source in [("results","code","results05"),("stress","driver","assess05"),("rate","script","rate05"),
                            ("diagnostics","script","diagnose05"),("transfer","script","transfer05")]:
        p=root/(name+".json")
        v=json.loads(p.read_text())
        if v.get("clinical",v.get("clinical_output"))!="abstain" or v[key]!=hashed(HERE/(source+".py")):
            raise ValueError("unexpected result")
        if name=="results" and v["model"]!=hashed(root/"model/lock.json"):
            raise ValueError("results mismatch")
        add(p,"aggregate/"+p.name)
    for name in ("MODEL_CARD.md","sources.csv","PLAN.md","README.md"):
        add(HERE/name,name)
    files["study.json"]=(json.dumps(dict(version="05",clinical_use=False,
           code={p.name:hashed(p) for p in HERE.glob("*.py")},predecessors=[EARLY,PREVIOUS],
           source="https://github.com/coebert/muse-brain-insight/tree/research/nmb-response-v1/research/localisation"),
           indent=2,sort_keys=True)+"\n").encode()
    files["SHA256SUMS"]="".join(f"{sha(v)}  {k}\n" for k,v in sorted(files.items())).encode()
    out=root/"MindGuard-EEG-Models-05.zip"
    with ZipFile(out,"w") as z:
        for k,v in sorted(files.items()):
            zi=ZipInfo(k,(2026,12,27,0,0,0))
            zi.external_attr=0o600<<16
            z.writestr(zi,v,compress_type=ZIP_DEFLATED)
    with ZipFile(out) as z:
        if sorted(z.namelist())!=sorted(files) or any(z.read(k)!=v for k,v in files.items()):
            raise ValueError("archive round trip")
    print(len(files),out.stat().st_size,hashed(out))


if __name__=="__main__":
    os.umask(0o077)
    package(private(sys.argv[1]))
