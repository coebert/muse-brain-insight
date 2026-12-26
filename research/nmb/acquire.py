"""Rebuild only public Oslo study excerpts. No local recordings are sent anywhere."""
import configparser
import csv
import hashlib
import io
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / 'learning'))
import acquisitions

URL = 'https://s3.amazonaws.com/openneuro.org/ds005620/'
PAIRS = [('FP1','F7'),('FP2','F8'),('P3','O1'),('P4','O2')]
LABEL = {'awake_acq-EC':0, 'sed2_acq-rest_run-1':1, 'awake_acq-EO':-1}
SHA = lambda b: hashlib.sha256(b).hexdigest()

def plan():
    subjects = acquisitions.manifest()['subjects']
    ids = sorted([p for p,r in subjects.items() if not r['excluded']],
                 key=lambda p: SHA(('nmb-v1-oslo/'+p).encode()))
    if len(ids) != 20:
        raise ValueError('unexpected study size')
    return [{'subject':p,'fold':i%5,'condition':c,'stage':y}
            for c,y in LABEL.items() for i,p in enumerate(ids)]

def fetch(path, bounds=None):
    import requests
    headers = {'Range':'bytes=%d-%d'%bounds} if bounds else {}
    for attempt in range(4):
        try:
            with requests.get(URL+path, headers=headers, timeout=(15,70),stream=True) as r:
                r.raise_for_status()
                if bounds and (r.status_code!=206 or not r.headers.get('Content-Range','').startswith(
                        'bytes %d-%d/' % bounds) or int(r.headers['Content-Length'])!=bounds[1]-bounds[0]+1):
                    raise ValueError('unverified range')
                return r.content, r.headers.get('ETag','').strip('"')
        except (requests.RequestException,ValueError):
            if attempt==3: raise
            time.sleep(attempt+1)

def read_tsv(raw):
    return list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig')),delimiter='\t'))

def extract(dest,session,people):
    p = session['subject']
    c = session['condition']
    base = f'sub-{p}/eeg/sub-{p}_task-{c}'
    a = acquisitions.parse_source_path(base+'_eeg.vhdr')
    if not a or acquisitions.manifest_problem(a) or a['subject']!=p or c not in LABEL:
        raise ValueError('unexpected study acquisition')
    person = people[p]
    if person['excluded'].lower()!='false' or ('task-'+c) in person['bad_after_preprocessing']:
        raise ValueError('excluded')
    output=dest/f'{p}-{c}.npz'
    if output.exists():
        with np.load(output,allow_pickle=False) as test:
            if json.loads(str(test['meta']))['path']!=base: raise ValueError('cache mismatch')
        return
    vh,_=fetch(base+'_eeg.vhdr')
    cj,_=fetch(base+'_eeg.json')
    channels,_=fetch(base+'_channels.tsv')
    info=json.loads(cj.decode('utf-8-sig'))
    h=configparser.ConfigParser(interpolation=None,strict=False)
    h.read_string('[Common Infos]'+vh.decode('utf-8-sig').split('[Common Infos]')[1].split('[Comment]')[0])
    header=h['Common Infos']
    hz=1e6/header.getfloat('SamplingInterval')
    n=header.getint('NumberOfChannels')
    if (hz!=5000 or info['SamplingFrequency']!=hz or n not in (64,65) or n!=info["EEGChannelCount"] or
        header['DataOrientation']!='MULTIPLEXED' or h['Binary Infos']['BinaryFormat']!='IEEE_FLOAT_32'
        or header['DataFile']!=base.split('/')[-1]+'_eeg.eeg' or info['TaskName']!=a['task']):
        raise ValueError(f'unexpected acquisition format {hz} {n} {info["EEGChannelCount"]}')
    table=[h['Channel Infos'][f'Ch{i+1}'].split(',') for i in range(n)]
    names=[s[0].upper() for s in table]
    status={r['name'].upper():r['status'] for r in read_tsv(channels)}
    used=[k for pair in PAIRS for k in pair]
    if any(names.count(k)!=1 for k in used): raise ValueError('missing or ambiguous channel')
    indices=[names.index(k) for k in used]
    if any(table[i][3].replace('μ','µ')!='µV' for i in indices):
        raise ValueError('unrecognised unit')
    scale=np.array([float(table[i][2]) for i in indices])
    if not np.all(np.isfinite(scale)&(scale>0)): raise ValueError('invalid calibration')
    rawhash=hashlib.sha256()
    parts=[]
    tag=None
    for t in range(6,38,8):
        step=int(hz*n*4)
        data,etag=fetch(base+'_eeg.eeg',(t*step,(t+8)*step-1))
        if len(data)!=step*8 or not etag or (tag and tag!=etag): raise ValueError('inconsistent recording')
        tag=etag
        rawhash.update(data)
        parts.append(np.frombuffer(data,'<f4').reshape(-1,n)[:,indices]*scale)
    x=np.concatenate(parts).T
    # No concatenation across acquisitions. No spectrum-only reconstruction.
    x=resample_poly(x[::2]-x[1::2],1,40,axis=-1,padtype='line').astype('<f4')
    meta=dict(**session,path=base,raw_sha256=rawhash.hexdigest(),header_sha256=SHA(vh),info_sha256=SHA(cj),
              channels_sha256=SHA(channels),etag=tag,uv_sha256=SHA(x.tobytes()),fs=125,source_hz=hz,
              age=int(person['age']) if person['age'].isnumeric() else None,site='Oslo',drug='propofol' if LABEL[c]==1 else 'baseline',
              reference=info.get('EEGReference'),device=info.get('Manufacturer'),offset_s=6,
              nmb='unknown',response='no aligned command',emg_channel_count=info.get('EMGChannelCount'),
              pairs=['-'.join(q) for q in PAIRS],bad=[k for k in used if status.get(k)!='good'])
    np.savez_compressed(output,uv=x,meta=json.dumps(meta,sort_keys=True))
    print(p,c,'ok',flush=True)

def main(dest):
    dest.mkdir(parents=True,exist_ok=True,mode=0o700)
    sessions=plan()
    (dest/'plan.json').write_text(json.dumps(sessions,indent=2))
    data,_=fetch('participants.tsv')
    source=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\x00'+data).hexdigest()
    if source!='6ba77fca490b60c3cc341a66a68217e249ef9b8e':
        raise ValueError('participants.tsv differs from tag 1.0.0')
    people={r['participant_id'].split('_')[-1]:r for r in read_tsv(data)}
    def work(session):
        try: extract(dest,session,people)
        except Exception as e: print('ERROR',session['subject'],session['condition'],str(e)[:250],flush=True)
    with ThreadPoolExecutor(4) as pool: list(pool.map(work,sessions))
    if len(list(dest.glob('*.npz')))!=len(sessions): raise RuntimeError('incomplete release')
if __name__=='__main__': main(Path(sys.argv[1]))

