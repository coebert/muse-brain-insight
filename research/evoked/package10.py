"""Deterministic packaging. No individual traces, scores, waveforms or keys."""
from importlib.metadata import version
from pathlib import Path
import sys
import os
import platform
import json
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED
from read10 import private,sha,hashed,require,HERE
from fit10 import frozen
from context10 import locked
from release10 import verified
from package07 import check

DOCS=("PLAN.md","RULES.md","RELEASE.md","AUDIT.md","MATCH.md","OVERLAP.md","MODEL_CARD.md","README.md","sources.csv")


def package(root):
    primary=frozen(root)
    locked(root)
    verified(root,"intest")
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
    for part in ("lock","control"):
        for ext in (".json",".sha256"):
            name="model/"+part+ext
            add(root/name,name)
    lock=hashed(root/"model/lock.json")
    states={}
    for task in ("press","focus","late"):
        for kind,details in primary["tasks"][task]["specs"].items():
            name=task+"_"+kind
            states[name]=("model/"+name+".pt",details["state"])
    require(len(states)==16,"unexpected model count")
    for path,digest in states.values():
        add(root/path,path)
        require(sha(files[path])==digest,"state mismatch")
    spec=add(root/"graphs/spec.json","graphs/spec.json")
    require(set(spec["graphs"])==set(states) and spec["script"]==hashed(HERE/"export10.py")
            and spec["lock"]==lock and spec["leads"]==primary["leads"],"graph origins")
    for k,g in spec["graphs"].items():
        name=k+".onnx"
        p=root/"graphs"/name
        require(g["file"]==name and hashed(p)==g["sha256"] and g["decision_differences"]==0
                and g["input_rows"]==sum(g["support"].values())>0 and max(g[n] for n in ("torch_onnx","torch_native","onnx_native"))<1e-5,"parity")
        add(p,"graphs/"+name)
    aggregates={}
    for k in ("results","release","diagnostic","match","overlap"):
        aggregates[k]=add(root/(k+".json"),"aggregate/"+k+".json")
    d=aggregates["results"]
    require(d["analysis"]==hashed(HERE/"evaluate10.py") and d["lock"]==lock and
        d["control"]==hashed(root/"model/control.json"),"result mismatch")
    require(d["digests"]=={k:hashed(root/(k+".json")) for k in ("usdev","ustest","intest")},"sample digest")
    for k,doc,code in (("diagnostic","AUDIT","audit"),("match","MATCH","match"),("overlap","OVERLAP","overlap")):
        d=aggregates[k]
        require(d["plan"]==hashed(HERE/(doc+".md")) and d["script"]==hashed(HERE/(code+"10.py")) and
            d.get("source",d.get("reference"))==hashed(root/("match.json" if k=="overlap" else "results.json")),"audit provenance")
    web=(root/"MindGuard-EEG-Review-10.html").read_text()
    embedded=json.loads(web.split("const D=",1)[1].split(", $=s=>",1)[0])
    require(embedded==aggregates|{"model/lock":primary,"graphs/spec":spec},"dashboard evidence mismatch")
    env={s:version(s) for s in ("numpy","scipy","torch","scikit-learn","onnx","onnxruntime","xlrd","h5py")}
    study=dict(version="10",clinical_use=False,clinical_output="abstain",parent_revision="ec4aea465b340026b3e5084a6e2b79f6d0b202d1",
          source="https://github.com/coebert/muse-brain-insight/tree/research/nmb-response-v1/research/evoked",
          scripts={p.name:hashed(p) for p in HERE.iterdir() if p.suffix in {".py",".mjs"}},system=platform.system(),machine=platform.machine(),
          python=platform.python_version(),environment=env,dashboard=hashed(root/"MindGuard-EEG-Review-10.html"))
    files["study.json"]=(json.dumps(study,sort_keys=True,indent=2)+"\n").encode()
    files["SHA256SUMS"]="".join(f"{sha(b)}  {k}\n" for k,b in sorted(files.items())).encode()
    out=root/"MindGuard-EEG-Models-10.zip"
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
