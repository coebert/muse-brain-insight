"""Deterministic packaging. No individual traces, scores, waveforms or keys."""
from importlib.metadata import version
from pathlib import Path
import sys
import os
import platform
import re
import json
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED
from read08 import previous,private,require,hashed,sha,OLD,HERE,ALL
from fit08 import frozen
from package07 import check
from response08 import token
DOCS=("README.md","MODEL_CARD.md","PLAN.md","BEHAVIOUR.md","RELIABILITY.md","PADDING.md","SHIFT.md","sources.csv")


def verify(value):
    check(value)
    require(not re.search(r"sub-AB\d+|patient_id|[.]set\b",json.dumps(value)),"private content")


def package(root):
    previous(root)
    lock=frozen(root)
    files={}
    def add(p,key):
        require(p.is_file() and not p.is_symlink() and key not in files,"unexpected member")
        files[key]=p.read_bytes()
        if key.endswith(".json"):
            v=json.loads(files[key])
            verify(v)
            return v
    for name in DOCS:
        add(HERE/name,name)
    for name in ("lock.json","lock.sha256","distance.json"):
        add(root/"model"/name,"model/"+name)
    with ZipFile(root/"study07.zip") as z:
        for k in ("models/reference.json","models/causal.json","control/lock.json","models/causal.pt","control/ordinary.pt"):
            b=z.read(k)
            if k.endswith(".json"):
                verify(json.loads(b))
            files["prior/"+k]=b
    require(json.loads((root/"responses.json").read_text())["stamp"]==token(root),"reader provenance")
    inputs={k:hashed(root/(k+".json")) for k in ("assessment","responses")}
    require(lock["clinical_output"]=="abstain" and lock["clinical_use"] is False,"scope")
    records={}
    for key,code in (("results","evaluate"),("graphs/spec","export"),("reliability","reliability"),("shift","shift")):
        obs=add(root/(key+".json"),key+".json")
        require(obs["clinical_output"]=="abstain" and not obs["clinical_use"] and obs["inputs"]==inputs
                and obs["lock"]==hashed(root/"model/lock.json") and obs["script" if code=="export" else "analysis"]
                ==hashed(HERE/(code+"08.py")),"source mismatch")
        if code in ("reliability","shift"):
            require(obs["plan"]==hashed(HERE/(code.upper()+".md")),"analysis plan")
        if code=="shift":
            require(obs["warning"]==hashed(root/"model/distance.json"),"warning mismatch")
        records[code]=obs
    spec=records["export"]
    require(set(spec["graphs"])==set(ALL),"missing graph")
    for k,v in spec["graphs"].items():
        name=k+".onnx"
        p=root/"graphs"/name
        require(v["file"]==name and v["sha256"]==hashed(p) and not v["decision_differences"] and
            v["input_rows"]==sum(spec["support"].values())>0 and max(v[k] for k in ("torch_onnx","torch_native","onnx_native"))
            < (1e-8 if k=="reference" else 1e-5),"parity")
        add(p,"graphs/"+name)
    d=records["evaluate"]
    x=d["task"]["during"]["causal"]["new"]["all"]
    require(x["sleep"]==records["shift"]["task"]["missed"]==records["reliability"]["task"]["miss"]["count"]
            and x["usable"]==records["shift"]["task"]["total"] and d["task"]["eeg_pass"]==spec["support"]["task"]
            and d["sleep"]["strict"]["counts"]["epochs"]-d["sleep"]["strict"]["counts"]["failed_all"]==spec["support"]["sleep"],
            "inconsistent audit")
    dash=root/"MindGuard-EEG-Review-08.html"
    require(not re.search(r"sub-AB\d+|tr\d+-\d+|https?://|/tmp/",dash.read_text()),"dashboard safety")
    env={s:version(s) for s in ("numpy","scipy","torch","scikit-learn","onnx","onnxruntime","xlrd","h5py")}
    study=dict(version="08",clinical_use=False,clinical_output="abstain",predecessor=OLD,
          source="https://github.com/coebert/muse-brain-insight/tree/research/nmb-response-v1/research/specificity",
          scripts={p.name:hashed(p) for p in HERE.glob("*.py")},system=platform.system(),machine=platform.machine(),
          python=platform.python_version(),environment=env,dashboard=hashed(root/"MindGuard-EEG-Review-08.html"))
    files["study.json"]=(json.dumps(study,sort_keys=True,indent=2)+"\n").encode()
    files["SHA256SUMS"]="".join(f"{sha(b)}  {k}\n" for k,b in sorted(files.items())).encode()
    out=root/"MindGuard-EEG-Models-08.zip"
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
