"""Data boundary for local development. The reserve has no reader in this module."""
import json,os,subprocess
from pathlib import Path
from collections import Counter
from scipy import signal
from scipy.special import entr
import numpy as np
from safety import features,BANDS,CFG
from cohort import HASH
from acquire import plan

ROOT=Path(__file__).resolve().parent
PROTO=json.loads((ROOT/'protocol.json').read_text())
def write(path,obj):
    def convert(x):
        if isinstance(x,np.ndarray):return x.tolist()
        if isinstance(x,np.generic):return x.item()
        raise TypeError(type(x).__name__)
    path.write_text(json.dumps(obj,allow_nan=False,sort_keys=True,indent=2,default=convert)+'\n')

def legacy(x,fs=125):
    """The same 13 summaries as learning/waveforms.py; no saved patient waveform model used."""
    spread=np.ptp(x,axis=1)
    b=signal.detrend(x.astype(float),axis=1)
    f,p=signal.welch(b,fs=fs,nperseg=2*fs)
    idx=(f>=.5)&(f<42)
    p=p[:,idx];f=f[idx]
    rel=p/p.sum(1,keepdims=True)
    rms=np.sqrt((b*b).mean(1))
    lag=round(fs/8)
    v=[np.log1p(rms)]+[rel[:,(f>=a)&(f<z)].sum(1) for a,z in BANDS]
    v+=[entr(rel).sum(1)/np.log(len(f)),f[(rel.cumsum(1)>=.95).argmax(1)],f[rel.argmax(1)],
        np.log1p(abs(np.diff(b)).mean(1)*fs),np.log1p(spread/rms),(b[:,:-lag]*b[:,lag:]).mean(1)/rms**2]
    return np.median(np.array(v,dtype='float32'),axis=1)

def coebis(waves,channels):
    # Offline rank comparator only. No device index is repurposed as a label.
    payload=''.join(json.dumps({'hz':125,'channels':channels,'samples':x.tolist()})+'\n' for x in waves)
    result=subprocess.run(['node','--no-warnings',str(ROOT/'incumbent.mjs')],input=payload,
                          text=True,check=True,capture_output=True)
    values=np.array([float(s) for s in result.stdout.splitlines()])
    if len(values)!=len(waves) or not np.isfinite(values).all():raise ValueError('comparator')
    return values

def register(seen,digest,id):
    if digest in seen and seen[digest]!=id:raise ValueError('cross-person duplicate')
    seen[digest]=id

def load_dose(folder,parts,kinds,seen=None):
    if not set(parts)<={'train','choose','calibrate','test'}:raise ValueError('sealed')
    if seen is None: seen={}
    raw=(folder/'partition.json').read_bytes()
    if HASH(raw)!=PROTO['partition_sha256']: raise ValueError('plan changed')
    manifest=json.loads(raw)
    rows=[]; exclusions=Counter(); inventory=[]
    for key,part in sorted(manifest.items()):
        if part not in parts:continue
        path=folder/(key+'.npz')
        with np.load(path,allow_pickle=False) as d:
            m=json.loads(str(d['meta']));r=m['record'];x=d['wave']
        if r['id']!=key or r['split']!=part or HASH(x.tobytes())!=m['wave_sha256'] or r['nmb']!='unknown':
            raise ValueError('identity, exposure or data mismatch')
        register(seen,r['sha256'],key)
        inventory.append(dict(**r,archive_hash=HASH(path.read_bytes())))
        for e in m['events']:
            if e['kind'] not in kinds: continue
            row={**r,**e,'raw':None,'quality':e['reason']}
            if e['reason'] is None:
                u=x[e['index']].astype(float)
                register(seen,HASH(u.astype('<f4').tobytes()),key)
                row['raw']=u
                row.update(features(u))
                if not row['quality']:row['legacy']=legacy(u)
            if row['quality']:exclusions[(part,e['kind'],row['quality'])]+=1
            rows.append(row)
    return rows,inventory,exclusions

def oslo(folder,seen):
    """Cross-protocol stress series, separate from every training loop."""
    wanted=plan()
    if json.loads((folder/'plan.json').read_text())!=wanted:raise ValueError('Oslo plan mismatch')
    rows=[]
    for e in wanted:
        path=folder/(e['subject']+'-'+e['condition']+'.npz')
        with np.load(path,allow_pickle=False) as d:
            m=json.loads(str(d['meta']));x=d['uv']
        if (any(m[k]!=v for k,v in e.items()) or m['fs']!=125 or x.shape!=(4,4000)
            or m['pairs']!=['FP1-F7','FP2-F8','P3-O1','P4-O2'] or HASH(x.tobytes())!=m['uv_sha256']):
            raise ValueError('study provenance')
        person='oslo-'+m['subject']
        register(seen,m['raw_sha256'],person)
        for site,indices in [('frontal',slice(0,2)),('posterior',slice(2,4))]:
            for i,u in enumerate(np.split(x[indices],4,axis=1)):
                a=features(u)
                if m['bad']:a['quality']='source flag'
                if not a['quality']:a['legacy']=legacy(u)
                register(seen,HASH(u.tobytes()),person)
                rows.append(dict(id=person,y=m['stage'],age=m['age'],start=m['offset_s']+8*i,
                                 condition=m['condition'],montage=site,raw=u,**a))
    return rows

def rows_for(rows,part,kind):
    return [r for r in rows if r['split']==part and r['kind']==kind and not r['quality']]

def check_disjoint(*groups):
    prev=set()
    for rows in groups:
        group={r['id'] for r in rows}
        if not group or group&prev:raise ValueError('empty or overlapping allocation')
        prev|=group
