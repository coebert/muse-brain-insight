"""Assemble versioned reproduction materials. Explicit allow-list. No data or private runs."""
from pathlib import Path
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED
import json
import os
import sys
import platform
from importlib.metadata import version
from ingest06 import HERE,private,sha,hashed,require,prior,OLD
from fit06 import frozen
from movement06 import frozen as motor
from dependence06 import locked
from context06 import frozen as context


DOCS=("README.md","MODEL_CARD.md","sources.csv","PLAN.md","MUSCLE.md","SUPPLEMENT.md","MOVEMENT.md")
MODELS=dict(record=["tail.json","max.json","linear.json","boost.json"],temporal=["context.pt"],
            rest=["wide.json","narrow.json"],penalty=["penalised.json"],movement=["clench.json","blink_control.json"])
GRAPH={"record","interval05","context","sleep_narrow","sleep_wide","sleep_penalised",
       "clench_DSI","clench_Muse2","blink_control_DSI","blink_control_Muse2"}
AGGREGATES={"primary":("record","model"),"queue":("temporal","model"),"context":("temporal","model"),
            "sleep":("rest","study"),"dependence":("penalty","model"),"movement":("movement","model")}


def screen(x):
    if isinstance(x,dict):
        require(not {"id","ids","subject","participant","patient","job","path","recordings","signal","trace",
                     "signals","waveform","raw","file_start","traces","edf","samples"}.intersection(x),"private field")
        for v in x.values():
            screen(v)
    elif isinstance(x,list):
        for v in x:
            screen(v)
    elif isinstance(x,str):
        require(not any(i in x.lower() for i in ("/tmp/","/users/","/home/","sub-0",".edf")),"private string")


def package(root):
    prior(root)
    frozen(root)
    motor(root)
    locked(root)
    context(root)
    files={}
    def add(p,key):
        require(p.is_file() and not p.is_symlink() and key not in files,"member")
        b=p.read_bytes()
        files[key]=b
        if p.suffix==".json":
            d=json.loads(b)
            screen(d)
            return d
    for k in DOCS:
        add(HERE/k,k)
    for k,names in MODELS.items():
        d=root/k
        lock=add(d/"lock.json",k+"/lock.json")
        add(d/"lock.sha256",k+"/lock.sha256")
        require(lock["clinical_output"]=="abstain" and hashed(d/"lock.json")== (d/"lock.sha256").read_text().strip(),"model")
        for name in names:
            add(d/name,k+"/"+name)
            expected=lock["state"] if k=="temporal" else lock["weights"] if k=="penalty" else lock["models"][Path(name).stem]
            require(hashed(d/name)==expected,"model hash")
    with ZipFile(root/"study05.zip") as z:
        for name in ("any","sharp","delta","lead"):
            b=z.read("model/"+name+".json")
            screen(json.loads(b))
            files["study05/"+name+".json"]=b
        files["study05/lock.json"]=z.read("model/lock.json")
        screen(json.loads(files["study05/lock.json"]))
    for name,(group,field) in AGGREGATES.items():
        v=add(root/(name+".json"),"aggregate/"+name+".json")
        require(v["clinical_output"]=="abstain" and v[field]==hashed(root/group/"lock.json"),"result provenance")
        if name in ("primary","context"):
            require(v["assessment"]==hashed(root/"assessment.json"),"assessment hash")
        if name=="sleep":
            require(v["assessment"]==hashed(root/"psg/assessment.json"),"sleep assessment")
        if name=="queue":
            require(v["gate"]==hashed(root/"record/lock.json"),"gate")
    d=root/"graphs"
    spec=add(d/"spec.json","graphs/spec.json")
    require(set(spec["graphs"])==GRAPH and not spec["clinical_use"] and spec["clinical_output"]=="abstain"
            and spec["script"]==hashed(HERE/"export06.py"),"scope")
    for k,m in spec["graphs"].items():
        name=k+".onnx"
        require(m["file"]==name and hashed(d/name)==m["sha256"] and not m["decision_differences"]
                and m["input_rows"]>0 and max(m[q] for q in ("torch_onnx","torch_native","onnx_native"))<
                (1e-5 if k=="context" else 1e-8),"projection")
        add(d/name,"graphs/"+name)
    env={s:version(s) for s in ("numpy","scipy","torch","scikit-learn","onnx","onnxruntime","xlrd")}
    doc=dict(version="06",clinical_use=False,clinical_output="abstain",predecessor=OLD,
             source="https://github.com/coebert/muse-brain-insight/tree/research/nmb-response-v1/research/burden",
             code={p.name:hashed(p) for p in HERE.glob("*.py")},python=platform.python_version(),
             architecture=platform.machine(),os=platform.system(),packages=env)
    files["study.json"]=(json.dumps(doc,indent=2,sort_keys=True)+"\n").encode()
    files["SHA256SUMS"]="".join(f"{sha(v)}  {k}\n" for k,v in sorted(files.items())).encode()
    out=root/"MindGuard-EEG-Models-06.zip"
    temp=out.with_suffix(".tmp")
    with ZipFile(temp,"w") as z:
        for name,b in sorted(files.items()):
            info=ZipInfo(name,(2026,12,27,0,0,0))
            info.external_attr=0o600<<16
            z.writestr(info,b,compress_type=ZIP_DEFLATED)
    with ZipFile(temp) as z:
        require(sorted(z.namelist())==sorted(files) and all(z.read(k)==v for k,v in files.items()),"archive verification")
    os.replace(temp,out)
    print(len(files),out.stat().st_size,hashed(out))


if __name__=="__main__":
    os.umask(0o077)
    package(private(sys.argv[1]))
