"""Local only. Read DOSE-I v2 real-time event keys, never processed parameters."""
from pathlib import Path
import json,sys,hashlib,os
import numpy as np
import pandas as pd
from collections import Counter
from cohort import verified,subjects,saveplan,HASH

FS=125
EEG=['Intellivue/EEG_1','Intellivue/EEG_2']
def seconds(column):
    # Common masked clock across waveforms and artefact table. Avoid epoch-float precision loss.
    ts=pd.to_datetime(column,format='ISO8601',errors='raise')
    if ts.isna().any(): raise ValueError('missing timestamps')
    return (ts-pd.Timestamp('2022-01-01')).dt.total_seconds().to_numpy()

def window(channels,a,b,mask):
    if (mask[:,0]<b).any() and np.any((mask[:,0]<b)&(mask[:,1]>a)): return None,'published mask'
    grid=a+np.arange(1000)/125
    out=[]
    for t,x in channels:
        i,j=np.searchsorted(t,[a-1e-7,b-1e-7])
        if j-i<990 or j-i>1010 or t[i]-a>.0121 or b-t[j-1]>.0161:return None,'coverage'
        if np.diff(t[i:j]).max()>.0161 or np.diff(t[i:j]).min()<=0:return None,'gap'
        if np.any(abs(x[i:j])>=187.49):return None,'saturation'
        # Only interpolate within the pre-marker interval. Endpoint hold bounded by one sample.
        out.append(np.interp(grid,t[i:j],x[i:j]))
    return np.array(out,dtype='<f4'),None

def classify(soc,event):
    if (soc,event)==(0,'LOC'):return 1
    if (soc,event)==(1,'ROC'):return 0
    raise ValueError('inconsistent event coding')

def read_case(key,info,z,art,meta):
    fn='10-%03d'%int(key)
    p='data/'+fn+'.csv'
    raw=z.read(p)
    import io
    columns=['Time',*EEG,'EVENT','SOC','MOAAS','Propofol','Midazolam','Misc']
    d=pd.read_csv(io.BytesIO(raw),usecols=columns,low_memory=False)
    time=seconds(d.Time)
    if np.any(np.diff(time)<0) or np.any(np.diff(time[d.SOC.notna()])<=0):raise ValueError('invalid clock')
    ma=pd.read_csv(art.open('artifacts/artifacts/'+fn+'_artifacts.csv'))
    if not set(ma.is_artifact.unique()).issubset({True,False}):raise ValueError('invalid artefact flag')
    spans=np.column_stack([seconds(ma.begin_idx),seconds(ma.end_idx)])
    if not len(spans) or (np.diff(spans,axis=1)<=0).any() or (spans[1:,0]!=spans[:-1,1]).any():
        raise ValueError('incomplete artefact chronology')
    mask=spans[ma.is_artifact.to_numpy(bool)]
    channels=[]
    for c in EEG:
        vals=d[c].to_numpy(float);avail=np.isfinite(vals)
        channels.append((time[avail],vals[avail]))
    events=np.flatnonzero(d.SOC.notna().to_numpy())
    if len(events)!=int(float(meta['SOC_trans'])):raise ValueError('event count disagreement')
    labels=[classify(d.SOC[i],d.EVENT[i]) for i in events]
    med=d.Propofol.to_numpy(float)
    drug=time[med>0]
    moa=d.MOAAS.to_numpy(float)
    mo=np.flatnonzero(np.isfinite(moa))
    if not set(moa[mo]).issubset({1,2,3,4,5}):raise ValueError('unknown MOAA/S bin')
    flags=str(meta['residual_errors'])
    reason=None
    if 'Completeness' in flags:reason='unresolved incomplete record'
    if (d.Midazolam.fillna(0)>0).any() or not len(drug):reason='drug uncertainty'
    if 'PARA' in str(meta['other_events']): reason='propofol extravasation'
    if any(u==v for u,v in zip(labels,labels[1:])) or labels[:1]!=[1]: reason='sequence uncertainty'
    common=dict(id=key,split=info['split'],age=info['age'],hand=info['hand'],sha256=HASH(raw),
                nmb='unknown',agent='propofol',site='Halle',residual=flags,
                lead_s=float(time[0]),length_s=float(time[-1]-time[0]),events=len(events),reason=reason)
    xs=[];obs=[]
    def add(i,y,task,lag):
        # No carrying forward sedative state or assuming a motor pathway during NMB.
        t=time[i];b=t-lag;a=b-8
        reject=reason
        if a<spans[0,0] or b>spans[-1,1]:reject=reject or 'mask boundary'
        previous=events[time[events]<t]
        if task!='moaas' and len(previous) and time[previous[-1]]>a:reject=reject or 'nearby transition'
        if task!='moaas' and (not len(drug) or drug[0]>a):reject=reject or 'unverified exposure'
        if task=='moaas' and np.any(abs(time[events]-t)<15):reject=reject or 'transition overlap'
        if reject: x=None
        else:x,reject=window(channels,a,b,mask)
        near=mo[np.argmin(abs(time[mo]-t))] if len(mo) else None
        m=int(moa[near]) if near is not None and abs(time[near]-t)<=5 else None
        # Timing of a motor challenge is not guaranteed to coincide with the annotation.
        obs.append(dict(t=float(t),start=float(a),y=int(y),kind=task,near_moaas=m,
                    propofol_before=bool(len(drug) and drug[0]<=a),reason=reject,
                    dose_recorded_mg=float(np.nansum(med[time<=a])),
                    index=None if x is None else len(xs)))
        if x is not None:xs.append(x)
    for i,y in zip(events,labels):
        add(i,y,'transition',6)
        add(i,y,'immediate',0)
    for i in mo:
        if moa[i] in (1,5): add(i,int(moa[i]==1),'moaas',6)
    return dict(record=common,events=obs),np.asarray(xs,dtype='<f4').reshape(-1,2,1000)

def process(folder,dest,parts):
    if not parts or not set(parts)<={'train','choose','calibrate','test'}:raise ValueError('reserve is sealed')
    plan=saveplan(folder,dest)
    info=subjects(folder)
    with verified(folder,'metadata') as md:
        tab=pd.read_csv(md.open('metadata/DOSE-I_metadata.csv'),index_col=0,keep_default_na=False)
        if not tab.index.is_unique or set(map(str,tab.index))!=set(plan):raise ValueError('metadata IDs')
    with verified(folder,'data') as z,verified(folder,'artifacts') as art:
        for archive,expected in [(z,['data/10-%03d.csv'%int(k) for k in plan]),
              (art,['artifacts/artifacts/10-%03d_artifacts.csv'%int(k) for k in plan])]:
            files=[k for k in archive.namelist() if k.endswith('.csv')]
            if sorted(files)!=sorted(expected):raise ValueError('duplicate or unknown file')
        for n,(key,part) in enumerate(plan.items()):
            if part not in parts: continue
            f=dest/(key+'.npz')
            if f.exists():continue
            try:
                m,x=read_case(key,info[key],z,art,tab.loc[int(key)])
            except Exception as e:
                print('STOP',n,key,e,flush=True)
                raise
            m['wave_sha256']=HASH(x.tobytes())
            temp=f.with_suffix('.tmp')
            with temp.open('wb') as out: np.savez_compressed(out,wave=x,meta=json.dumps(m,sort_keys=True))
            temp.replace(f)
            print(n,part,len(x),m['record']['events'],m['record']['reason'],flush=True)
if __name__=='__main__':
    os.umask(0o077)
    process(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3:])
