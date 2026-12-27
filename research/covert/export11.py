"""Private, numerical research projections only. No inference API for patient data."""
from read11 import HERE,LEADS,hashed,write,private,require
from fit11 import (locked,split,group,subset,restore,design,project,TASKS,ALL)
from transfer11 import transfer
import numpy as np
import torch,sys
from export06 import compare

FEATURES={
 "ratio":"Hann log C3 minus C4 power and local Laplacian log power difference in 8 to <13 then 13 to <29 Hz.",
 "spatial":"Hann real cross-spectra summed over 8 to <13 then 13 to <29 Hz, divided by each band trace, row-major upper triangles incl diagonal.",
 "cnn":"Eighteen standardised EEG leads in order by 256 time points.",
 "prior":"Control only. Same as spatial, computed on fixation instead of cue.",
 "muscle":"Control only. Log of four forearm ratios in original order. No EEG."}

def run(root):
    torch.set_num_threads(2)
    lock=locked(root)
    folder=private(root/"graphs")
    reports={}
    d=split(root,"test")
    other,tally=transfer(root)
    for i,t in enumerate(TASKS):
        same=subset(d,group(d,t))
        cross=subset(d,group(d,TASKS[1-i]))
        us=subset(other,other["base"]&other["task"]&(other["mode"]==i))
        for k in ALL:
            net=restore(root,t,k,lock)
            group_x={"aligned":design(same,k)}
            if k!="muscle":
                group_x.update(alternate=design(cross,k),second_site=design(us,k))
            x=np.ascontiguousarray(np.concatenate(list(group_x.values())),dtype=np.float32)
            p=project(net,x)
            cuts=[(1,.5,False),(0,.70,False),(1,.70,False)]
            name=t+"_"+k
            result=compare(folder,name,net,x,np.c_[1-p,p],cuts,FEATURES[k],tolerance=1e-5)
            result.update(support={label:len(v) for label,v in group_x.items()},
                parameters=lock["tasks"][t]["specs"][k]["parameters"],outputs=["left cue","right cue"],
                output_type="float64",task=t,mode=k)
            reports[name]=result
    require(all(v["decision_differences"]==0 for v in reports.values()),"review thresholds")
    write(folder/"spec.json",dict(version="11",clinical_use=False,clinical_output="abstain",
       script=hashed(HERE/"export11.py"),lock=hashed(root/"model/lock.json"),graphs=reports,
       leads=LEADS,clock_hz=[512,160],rate_hz=128,offsets_seconds=[1,3],
       threshold_fields=["column","cut","strict if true"],
       order=["side at 0.50","select left at 0.70","select right at 0.70"],
       filters="Within-crop fourth order Butterworth 7–30 Hz, SOS forward and reverse, odd pad round(0.2*fs), resample_poly line, joint scaling.",
       method="Screen both windows before projection. See read11.preprocess, fit11.design and transfer11.parse. Score maps included. No clinical or patient use."))

if __name__=="__main__":
    run(private(sys.argv[1]))
