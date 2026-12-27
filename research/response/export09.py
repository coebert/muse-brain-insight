"""Archive reproducible numerical projections. No clinical decision path."""
import os,sys,json
from pathlib import Path
import torch
import numpy as np
from read09 import private,write,require,hashed,load,LEADS
from fit09 import frozen,restore,project,design,combine,ORDER
from transfer09 import load_task,GROUPS
from evaluate07 import estimate
from export06 import compare
import drowsy09 as gr

NOTES={"wave":"Eight unit-scale signals, 128 samples each, for this interval only.",
       "spectral":"Eight leads by four log fractions, flattened in C order.",
       "time":"Eight leads by 32 means of four consecutive samples, flattened in C order.",
       "tiles":"Eight leads by 13 frequencies by seven overlapping frames. Log power."}


def task(rows,model,k,cut):
    store=[]
    for r in rows:
        if not len(r["x"]):
            store.append((r["group"],np.array([])))
            continue
        store.append((r["group"],project(model,r["x"],k)))
    report={}
    for label in ("all",*GROUPS):
        items=[p for g,p in store if (label=="all" or g==label) and len(p)]
        p=np.concatenate(items)
        report[label]=dict(people=len(items),n=len(p),below=int((p<.5).sum()),affected=sum(int((v<.5).any()) for v in items),
                 below_lower=int((p<cut).sum()),affected_lower=sum(int((v<cut).any()) for v in items),
                 standard=estimate([float((v<.5).mean()) for v in items]),lower=estimate([float((v<cut).mean()) for v in items]),
                 score_range=[float(p.min()),float(p.max())],weak=int((abs(p-.5)<.05).sum()))
    return report


def run(root):
    torch.set_num_threads(2)
    folder=private(root/"graphs")
    lock=frozen(root)
    test=load(root,"test")
    rows=load_task(root)
    extra=np.concatenate([r["x"] for r in rows])
    support={k:sum(r[k] for r in rows) for k in ("total","passed","pairs")}
    require(support["passed"]==len(extra),"response coverage")
    out={}
    trial={}
    def verify(name,net,x,p,cut,note):
        expected=np.c_[1-p,p]
        out[name]=compare(folder,name,net,np.ascontiguousarray(x,dtype=np.float32),expected,
           [[1,.5,False],[1,cut,False]],note,1e-5)
    for mode in ("pre","early"):
        cfg=lock["modes"][mode]
        d=combine(test,mode)
        for k in ORDER:
            net=restore(root,mode,k,lock)
            cut=cfg["specs"][k]["cut"]
            if mode=="pre":
                trial[k]=task(rows,net,k,cut)
            x=np.concatenate([d["x"],extra]) if mode=="pre" else d["x"]
            verify(mode+"_"+k,net,design(x,k),project(net,x,k),cut,NOTES[k])
    gran,models=gr.frozen(root)
    g,_=gr.build(gr.g.get_tables(root),"test")
    for k,net in models.items():
        x=g["x"]
        verify("drowsy_"+k,net,x,gr.predict(net,x),gran["models"][k]["cut"],
            "Two consecutive author EEG estimates, previous then current. Natural log central theta and occipital alpha.")
    require(all(v["decision_differences"]==0 for v in out.values()),"unresolved decision change")
    write(root/"coimbra.json",dict(version="09",clinical_output="abstain",clinical_use=False,support=support,models=trial,
          chosen=lock["modes"]["pre"]["chosen"],source=hashed(root/"transfer.json"),lock=hashed(root/"model/lock.json")))
    print("Coimbra",support,trial[lock["modes"]["pre"]["chosen"]]["all"],flush=True)
    write(folder/"spec.json",dict(version="09",clinical_use=False,clinical_output="abstain",
        code=hashed(Path(__file__)),locks={s:hashed(root/s/"lock.json") for s in ("model","drowsy")},
        sources={k:hashed(root/(k+".json")) for k in ("test","transfer","results","granada","coimbra")},
        graphs=out,leads=LEADS,outputs=["task omission","recorded button response"],thresholds=["column","cut","strict if true"],
        pre="Toulouse and Coimbra inputs. Coimbra evaluated separately as a positive-only check.",
        note="Research projections only. Inputs require the documented screening, filtering, feature extraction and quality gates."))


if __name__=="__main__":
    os.umask(0o077)
    run(private(sys.argv[1]))
