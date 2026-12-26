"""Select release members by study ID before touching signal samples or assessment rows."""
import csv,io,json,hashlib,zipfile,sys
from pathlib import Path
from collections import Counter

FILES={'data':'b98c8a81d2e866085f9e7ac75a950754','artifacts':'0c6cfbde3e1293fcdd59cca68cd4e69e',
       'metadata':'5c6292ff0bbb9bc92c92dc3aec44bf25','static':'1acb99f7b1c579a21a671f5dda3a14fe'}
HASH=lambda a:hashlib.sha256(a).hexdigest()
def verified(folder,k):
    file=folder/(k+'.zip')
    with file.open('rb') as f:
        if hashlib.file_digest(f,'md5').hexdigest()!=FILES[k]:raise ValueError('DOSE-I v2 integrity mismatch '+k)
    return zipfile.ZipFile(file)

def assign(ids):
    if len(ids)!=len(set(ids)) or len(ids)!=171: raise ValueError('ambiguous or incomplete IDs')
    ordered=sorted(ids,key=lambda x:HASH(('mg-study-2026v1|'+x).encode()))
    return dict(zip(ordered,['train']*80+['choose']*18+['calibrate']*18+['test']*30+['reserve']*25,strict=True))

def subjects(folder):
    with verified(folder,'static') as z:
        rows=list(csv.DictReader(io.TextIOWrapper(z.open('static/DOSE-I_static_data.csv'),encoding='utf-8-sig')))
    keys=[r['ID'] for r in rows]
    partition=assign(keys)
    return {r['ID']:dict(split=partition[r['ID']],age=int(r['age']),hand=r['handedness']) for r in rows}
def saveplan(folder,dest):
    dest.mkdir(exist_ok=True,parents=True,mode=0o700)
    plan={k:v['split'] for k,v in subjects(folder).items()}
    data=json.dumps(plan,sort_keys=True,indent=2)
    file=dest/'partition.json'
    if file.exists() and file.read_text()!=data:raise ValueError('split drift')
    file.write_text(data)
    print('partition',HASH(data.encode()),Counter(plan.values()))
    return plan
if __name__=='__main__':saveplan(Path(sys.argv[1]),Path(sys.argv[2]))
