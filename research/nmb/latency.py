"""Exploratory event alignment only. Run after the outcome models and split are locked."""
from pathlib import Path
import json,os,sys
import numpy as np
import pandas as pd
import torch
from analysis_data import write,load_dose
from models import restore,estimate
from dose import seconds,window,EEG
from safety import features
from cohort import verified,HASH
from export_onnx import verify
from statistics_nmb import detection_delay,exact

def replay(source,folder,run):
    os.umask(0o077)
    torch.set_num_threads(2)
    lock=verify(run)
    name=lock['outcomes']['transition']['selected']
    m=restore(run/('transition-'+name+'.pt'))
    rows,inv,_=load_dose(folder,['test'],['transition'])
    if len(inv)!=30 or inv!=json.loads((run/'test-inputs.json').read_text()):raise ValueError('test inputs changed')
    out={0:[],1:[]}
    with verified(source,'data') as z,verified(source,'artifacts') as ar:
        for case in inv:
            if case['reason']:continue
            key=case['id']
            events=sorted([r for r in rows if r['id']==key],key=lambda r:r['t'])
            fn='10-%03d'%int(key)
            d=pd.read_csv(z.open('data/'+fn+'.csv'),usecols=['Time',*EEG],low_memory=False)
            t=seconds(d.Time)
            channels=[]
            for ch in EEG:
                x=d[ch].to_numpy(float)
                ok=np.isfinite(x)
                channels.append((t[ok],x[ok]))
            art=pd.read_csv(ar.open('artifacts/artifacts/'+fn+'_artifacts.csv'))
            spans=np.column_stack((seconds(art.begin_idx),seconds(art.end_idx)))
            mask=spans[art.is_artifact.to_numpy(bool)]
            for i,e in enumerate(events):
                if e['quality']:continue
                a=e['t'];kind=e['y']
                end=min(a+56,events[i+1]['t'] if i+1<len(events) else t[-1],spans[-1,1])
                before=float(estimate(m,[e])[0])
                seq=[]
                for step in range(0,56,8):
                    if a+step+8>end:break
                    u,why=window(channels,a+step,a+step+8,mask)
                    r=None if why else features(u)
                    # Post-key model use is off-target. Only align the direction of scores.
                    p=None if not r or r['quality'] else float((estimate(m,[r])[0]>=.5)==kind)
                    seq.append((step,step+8,p))
                delay=detection_delay(seq,0,max(end-a,.00001),.5,2)
                out[kind].append(dict(agreed=(before>=.5)==kind,
                    observed=sum(p is not None for _,_,p in seq),
                    completed=any(v[2] is not None and w[2] is not None for v,w in zip(seq,seq[1:])),
                    **delay))
    def report(data):
        delays=[v['delay_s'] for v in data if v['delay_s'] is not None]
        return dict(events=len(data),with_two_usable=sum(v['completed'] for v in data),
              aligned=len(delays),right_censored=len(data)-len(delays),
              median_s=float(np.median(delays)) if delays else None,
              counts={str(n):delays.count(n) for n in range(16,57,8)})
    stats={}
    for y,tag in [(0,'ROC'),(1,'LOC')]:
        stats[tag]=dict(all=report(out[y]),previously_discordant=report([r for r in out[y] if not r['agreed']]))
    write(run/'latency.json',dict(lock=HASH((run/'lock.json').read_bytes()),directions=stats,
        true_detection_delay=None,nmb_detection_delay=None))
    print(stats)

if __name__=='__main__':replay(*(Path(x) for x in sys.argv[1:]))
