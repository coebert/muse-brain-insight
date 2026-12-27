"""Private numerical exports. Graphs are projections, without input eligibility checks."""
from read10 import *
from release10 import verified
from fit10 import assemble,frozen,restore,only,project
from export06 import compare
from context10 import locked
import torch

DETAILS={"spectrum":"Prior 800 ms. Eight leads by four log band fractions, C order.",
         "prior":"Prior 800 ms. Eight leads by 25 successive averages of 8 samples.",
         "ocular":"Control only. REye LEye by 25 averages through 160 ms.",
         "erp":"Eight leads by 25 averages of 8 samples, C order.",
         "wave":"Eight standardised channels by 200 samples.",
         "history":"Eight standardised channels by 500 samples through 160 ms."}


def run(root):
    torch.set_num_threads(2)
    lock=frozen(root)
    locked(root)
    folder=private(root/"graphs")
    reports={}
    primary=verified(root,"ustest",False)
    other=verified(root,"intest",False)
    for task in ROLES:
        sets={"assessment":assemble(root,primary,"test",task)[0]}
        if task=="press":sets["transfer"]=assemble(root,other,"india",task)[0]
        if task=="focus":sets["focus_control"]=assemble(root,primary,"control",task)[0]
        for k,spec in lock["tasks"][task]["specs"].items():
            net=restore(root,task,k,lock)
            group={label:only(d,k)[k] for label,d in sets.items() if k in d}
            x=np.ascontiguousarray(np.concatenate(list(group.values())),dtype=np.float32)
            p=project(net,x)
            cuts=[(1,t,False) for t in (.5,spec["cuts"]["fifth"],spec["cuts"]["balanced"])]
            name=task+"_"+k
            result=compare(folder,name,net,x,np.c_[1-p,p],cuts,DETAILS[k],tolerance=1e-5)
            result.update(support={label:len(v) for label,v in group.items()},parameters=spec["parameters"],
                outputs=["visual task","auditory task"] if task=="focus" else ["no key in window","recorded key"],
                output_type="float64",task=task,mode=k)
            reports[name]=result
    require(all(v["decision_differences"]==0 for v in reports.values()),"decisions require review")
    write(folder/"spec.json",dict(version="10",clinical_use=False,clinical_output="abstain",script=hashed(HERE/"export10.py"),
        lock=hashed(root/"model/lock.json"),graphs=reports,rate_nominal=250,leads=LEADS,
        crops=SAMPLES,thresholds=["output column","cut","strict if true"],
        order=["0.50","fifth percentile of positive calibration trials","calibration Youden index"],
        filters="Within-crop third order Butterworth 2–28 Hz bandpass, SOS forward and reverse, odd pad 50.",
        quality="Use read10 and fit10. Screening and sensor transforms are outside graphs. No clinical or patient use."))


if __name__=="__main__":
    os.umask(0o077)
    run(private(sys.argv[1]))
