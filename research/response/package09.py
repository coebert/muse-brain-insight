"""Deterministic packaging. No individual traces, scores, waveforms or keys."""
from importlib.metadata import version
from pathlib import Path
import sys
import os
import platform
import json
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED
from read09 import private,sha,hashed,require,HERE
from fit09 import frozen,ORDER
import drowsy09 as gr
from package07 import check

DOCS=("PLAN.md","DUPLICATES.md","DELAY.md","GRANADA.md","MODEL_CARD.md","README.md","sources.csv")
RESULTS=("results","coimbra","audit","delay","granada")


def package(root):
    primary=frozen(root)
    drowsy,_=gr.frozen(root)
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
    locks={}
    states={}
    for family in ("model","drowsy"):
        for name in ("lock.json","lock.sha256"):
            add(root/family/name,family+"/"+name)
        locks[family]=hashed(root/family/"lock.json")
    for mode in ("pre","early"):
        for k in ORDER:
            name=mode+"_"+k
            states[name]=("model/"+name+".pt",primary["modes"][mode]["specs"][k]["state"])
    for k in gr.KINDS:
        states["drowsy_"+k]=("drowsy/"+k+".pt",drowsy["models"][k]["state"])
    for path,digest in states.values():
        add(root/path,path)
        require(sha(files[path])==digest,"state mismatch")
    spec=add(root/"graphs/spec.json","graphs/spec.json")
    require(set(spec["graphs"])==set(states) and spec["code"]==hashed(HERE/"export09.py")
            and spec["locks"]==locks and spec["leads"]==primary["leads"],"graph origins")
    for k,g in spec["graphs"].items():
        name=k+".onnx"
        p=root/"graphs"/name
        require(g["file"]==name and hashed(p)==g["sha256"] and g["decision_differences"]==0
                and g["input_rows"]>0 and max(g[n] for n in ("torch_onnx","torch_native","onnx_native"))<1e-5,"parity")
        add(p,"graphs/"+name)
    for k,digest in spec["sources"].items():
        require(k in ("test","transfer","results","coimbra","granada") and
                hashed(root/(k+".json"))==digest,"source mismatch")
    for k in RESULTS:
        d=add(root/(k+".json"),"aggregate/"+k+".json")
        if k!="delay":
            require(d["lock"]==locks["drowsy" if k=="granada" else "model"],"wrong model")
        if k=="results":
            require(d["analysis"]==hashed(HERE/"evaluate09.py") and d["test"]==spec["sources"]["test"],"evaluation")
        if k=="coimbra":
            require(d["source"]==spec["sources"]["transfer"],"external challenge")
        if k=="audit":
            require(d["analysis"]==hashed(HERE/"audit09.py") and d["source"]==spec["sources"]["results"]
                    and d["task"]==spec["sources"]["coimbra"],"audit")
        if k=="delay":
            require(d["script"]==hashed(HERE/"delay09.py") and d["source"]==primary["origin"]["manifest"]
                and d["plan"]==hashed(HERE/"DELAY.md") and d["exploratory"],"development-only comparison")
    env={s:version(s) for s in ("numpy","scipy","torch","scikit-learn","onnx","onnxruntime","xlrd","h5py")}
    study=dict(version="09",clinical_use=False,clinical_output="abstain",parent_revision="642d53072f79e55f4e2c97c2ef7a1b01d7bdee0a",
          source="https://github.com/coebert/muse-brain-insight/tree/research/nmb-response-v1/research/response",
          scripts={p.name:hashed(p) for p in HERE.iterdir() if p.suffix in {".py",".mjs"}},system=platform.system(),machine=platform.machine(),
          python=platform.python_version(),environment=env,dashboard=hashed(root/"MindGuard-EEG-Review-09.html"))
    files["study.json"]=(json.dumps(study,sort_keys=True,indent=2)+"\n").encode()
    files["SHA256SUMS"]="".join(f"{sha(b)}  {k}\n" for k,b in sorted(files.items())).encode()
    out=root/"MindGuard-EEG-Models-09.zip"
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
