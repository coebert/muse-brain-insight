"""Deterministic packaging. No individual traces, scores, waveforms or keys."""
from importlib.metadata import version
from pathlib import Path
import sys
import os
import platform
import json
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED
from read11 import private,sha,hashed,require,HERE,distinct
from fit11 import locked,digest
from transfer11 import identity,stamp_ext
from package07 import check

DOCS=("PLAN.md","RULES.md","SPECIFICITY.md","MATCH.md","MODEL_CARD.md","README.md","sources.csv")
CODE=("read11.py","fit11.py","transfer11.py","evaluate11.py","match11.py","export11.py","review11.py",
      "run11.py","test_11.py","trial11.py","package11.py","check11.mjs")

def package(root):
    primary=locked(root)
    distinct(root,True)
    files={}
    def add(p,key):
        require(p.is_file() and not p.is_symlink() and key not in files,"unexpected member")
        files[key]=p.read_bytes()
        if key.endswith(".json"):
            v=json.loads(files[key])
            check(v)
            require(v["clinical_output"]=="abstain" and not v["clinical_use"],"invalid scope")
            return v
    for name in DOCS:
        add(HERE/name,name)
    for name in CODE:
        add(HERE/name,"code/"+name)
    for ext in (".json",".sha256"):
        name="model/lock"+ext
        add(root/name,name)
    lock=hashed(root/"model/lock.json")
    states={}
    for task,info in primary["tasks"].items():
        for kind,details in info["specs"].items():
            name=task+"_"+kind
            states[name]=("model/"+name+".pt",details["state"])
    require(len(states)==10,"unexpected model count")
    for path,digest_state in states.values():
        add(root/path,path)
        require(sha(files[path])==digest_state,"state mismatch")
    spec=add(root/"graphs/spec.json","graphs/spec.json")
    require(set(spec["graphs"])==set(states) and spec["script"]==hashed(HERE/"export11.py")
            and spec["lock"]==lock and spec["leads"]==primary["leads"],"graph origins")
    for k,g in spec["graphs"].items():
        name=k+".onnx"
        p=root/"graphs"/name
        require(g["file"]==name and hashed(p)==g["sha256"] and g["decision_differences"]==0
                and g["input_rows"]==sum(g["support"].values())>0 and max(g[n] for n in
                   ("torch_onnx","torch_native","onnx_native"))<1e-5,"parity")
        add(p,"graphs/"+name)
    aggregates={k:add(root/(k+".json"),"aggregate/"+k+".json") for k in ("results","match")}
    d=aggregates["results"]
    require(d["analysis"]==hashed(HERE/"evaluate11.py") and d["lock"]==lock and
        d["diagnostic"]==hashed(HERE/"SPECIFICITY.md") and d["assessment"]==digest(root,True) and
        d["transfer"]==hashed(root/"us.json") and d["false_reassurance_rate"] is None and
        d["eligible_awake_nmb"]==0,"evidence mismatch")
    require(json.loads((root/"us.json").read_text())==stamp_ext(root)|dict(content=identity(root),
        tally=d["us_tally"]),"transfer evidence mismatch")
    m=aggregates["match"]
    require(m["source"]==hashed(root/"results.json") and m["plan"]==hashed(HERE/"MATCH.md") and
        m["script"]==hashed(HERE/"match11.py"),"matching provenance")
    web=(root/"MindGuard-EEG-Review-11.html").read_text()
    embedded=json.loads(web.split("const D=",1)[1].split(", $=s=>",1)[0])
    require(embedded==aggregates|{"model/lock":primary,"graphs/spec":spec},"dashboard evidence mismatch")
    env={s:version(s) for s in ("numpy","scipy","torch","scikit-learn","onnx","onnxruntime","xlrd","h5py")}
    study=dict(version="11",clinical_use=False,clinical_output="abstain",parent_revision="19bbe0f25cb61c9402649214b96b43e3f5dbbf16",
          source="https://github.com/coebert/muse-brain-insight/tree/research/nmb-response-v1/research/covert",
          scripts={p.name:hashed(p) for p in HERE.iterdir() if p.suffix in {".py",".mjs"}},system=platform.system(),machine=platform.machine(),
          python=platform.python_version(),environment=env,dashboard=hashed(root/"MindGuard-EEG-Review-11.html"))
    files["study.json"]=(json.dumps(study,sort_keys=True,indent=2)+"\n").encode()
    files["SHA256SUMS"]="".join(f"{sha(b)}  {k}\n" for k,b in sorted(files.items())).encode()
    out=root/"MindGuard-EEG-Models-11.zip"
    tmp=out.with_suffix(".tmp")
    with ZipFile(tmp,"w") as z:
        for k,v in sorted(files.items()):
            zi=ZipInfo(k,(2026,12,27,0,0,0))
            zi.external_attr=0o600<<16
            z.writestr(zi,v,compress_type=ZIP_DEFLATED)
    with ZipFile(tmp) as z:
        require(sorted(z.namelist())==sorted(files) and all(z.read(k)==v for k,v in files.items()),"zip mismatch")
    os.replace(tmp,out)
    print(len(files),out.stat().st_size,hashed(out))


if __name__=="__main__":
    os.umask(0o077)
    package(private(sys.argv[1]))
