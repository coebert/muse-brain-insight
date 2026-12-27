"""Deterministic packaging. No individual traces, scores, waveforms or keys."""
from importlib.metadata import version
from pathlib import Path
import sys
import os
import platform
import re
import json
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED
from read07 import private,write,sha,hashed,require,OLD,HERE
from fit07 import frozen,MODELS
from control07 import control
from collect07 import load

DOCS=("PLAN.md","SPARSE.md","CONTROL.md","BOUNDARIES.md","MODEL_CARD.md","README.md","sources.csv")
RESULTS=("internal_results","external_results","internal_control","external_control","sparse","boundary")


def check(v):
    if isinstance(v,dict):
        require(not {"key","id","ids","subject","patient","participant","subjects","job","trace","matrix","filename","path",
                     "waveform","raw","times","signal","samples","stages_raw","birth","sex","start_time","records"}.intersection(v),"private data")
        if "recordings" in v:
            require(type(v["recordings"])==int,"roster")
        for k,a in v.items():
            check(k)
            check(a)
    if isinstance(v,list):
        for x in v:
            check(x)
    if isinstance(v,str):
        require(not re.search(r"tr\d+-\d+|SN\d\d\d|\.edf|/tmp/|/Users/|/home/|sub-0",v),"private key")


def package(root):
    lock,models,net=frozen(root)
    control(root)
    files={}
    def add(p,key):
        require(p.is_file() and not p.is_symlink() and key not in files,"unexpected member")
        files[key]=p.read_bytes()
        if key.endswith(".json"):
            v=json.loads(files[key])
            check(v)
            return v
    for name in DOCS:
        add(HERE/name,name)
    for k in ("models","control"):
        for name in ("lock.json","lock.sha256"):
            add(root/k/name,k+"/"+name)
    for name in MODELS:
        add(root/"models"/(name+".json"),"models/"+name+".json")
    for k in ("models/causal.pt","control/ordinary.pt"):
        add(root/k,k)
    spec=add(root/"graphs/spec.json","graphs/spec.json")
    require(not spec["clinical_use"] and spec["clinical_output"]=="abstain" and set(spec["graphs"])==set(MODELS)|{"ordinary"}
            and spec["script"]==hashed(HERE/"export07.py") and spec["model"]==hashed(root/"models/lock.json")
            and spec["control"]==hashed(root/"control/lock.json"),"unverified graph origins")
    for k,g in spec["graphs"].items():
        name=k+".onnx"
        p=root/"graphs"/name
        require(g["file"]==name and hashed(p)==g["sha256"] and not g["decision_differences"]
                and g["input_rows"]==sum(g["support"].values())>0 and max(g[n] for n in
                ("torch_onnx","torch_native","onnx_native"))<(1e-5 if k in ("ordinary","causal") else 1e-8),"parity")
        add(p,"graphs/"+name)
    for group in ("internal","external"):
        require(spec["release"][group]==hashed(root/(group+".json")),"release digests")
    for k in RESULTS:
        d=add(root/(k+".json"),"aggregate/"+k+".json")
        require(d["clinical_output"]=="abstain","scope")
        if k.endswith("_results"):
            group=k.split("_")[0]
            require(d["source"]==spec["release"][group] and d["model"]==spec["model"]
                    and d["assessment"]==hashed(HERE/"evaluate07.py"),"stale results")
        if k.endswith("_control"):
            require(d["assessment"]==spec["release"][k.split("_")[0]] and d["control"]==spec["control"],"control digest")
        if k=="boundary":
            require(d["script"]==hashed(HERE/"boundary07.py") and d["study"]==spec["model"]
                and d["plan"]==hashed(HERE/"BOUNDARIES.md") and d["source"]==spec["release"]["external"],"sensitivity results")
        if k=="sparse":
            require(d["study"]==OLD and d["script"]==hashed(HERE/"sparse07.py")
                and d["protocol"]==hashed(HERE/"SPARSE.md") and d["manifest"]==hashed(root/"nmt/manifest.json"),"mark study")
    env={s:version(s) for s in ("numpy","scipy","torch","scikit-learn","onnx","onnxruntime","xlrd","h5py")}
    study=dict(version="07",clinical_use=False,clinical_output="abstain",predecessor=OLD,
          source="https://github.com/coebert/muse-brain-insight/tree/research/nmb-response-v1/research/replication",
          scripts={p.name:hashed(p) for p in HERE.glob("*.py")},system=platform.system(),machine=platform.machine(),
          python=platform.python_version(),environment=env,dashboard=hashed(root/"MindGuard-EEG-Review-07.html"))
    files["study.json"]=(json.dumps(study,sort_keys=True,indent=2)+"\n").encode()
    files["SHA256SUMS"]="".join(f"{sha(b)}  {k}\n" for k,b in sorted(files.items())).encode()
    out=root/"MindGuard-EEG-Models-07.zip"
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
