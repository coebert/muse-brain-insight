"""Fit on train only. Select and calibrate on separate IDs. No test/holdback inputs."""
import sys,os,platform,hashlib,json
from dataclasses import asdict
from pathlib import Path
import numpy as np
import torch
import scipy
from analysis_data import load_dose,rows_for,write,PROTO,check_disjoint,ROOT
from safety import Config,NAMES
from statistics_nmb import summary
from cohort import HASH
from models import fit,estimate,calibrate,save_model,restore,inputs

VERSION='nmb-01'
ENDS=['transition','moaas']
KINDS=['delta','ratio','linear','legacy','wave','spec']
def choose(auc):
    order=PROTO['candidates']
    best=max(auc[k] for k in order)
    return next(k for k in order if auc[k]>=best-.01)

def run(dose,out,device):
    os.umask(0o077)
    out.mkdir(parents=True,exist_ok=True)
    if (out/'lock.json').exists():raise ValueError('use a fresh run directory')
    torch.set_num_threads(2)
    if device=='cpu':torch.use_deterministic_algorithms(True)
    rows,inventory,_=load_dose(dose,['train','choose','calibrate'],ENDS)
    write(out/'development.json',inventory)
    lock=dict(version=VERSION,protocol=HASH((ROOT/'protocol.json').read_bytes()),
              python=platform.python_version(),numpy=np.__version__,torch=str(torch.__version__),
              scipy=scipy.__version__,device=device,partition=PROTO['partition_sha256'],
              config=asdict(Config(channels=('EEG_1','EEG_2'))),outcomes={})
    for kind in ENDS:
        sets=[rows_for(rows,s,kind) for s in ['train','choose','calibrate']]
        train,tune,cal=sets
        check_disjoint(*sets)
        print(kind,[(len(r),len(set(v['id'] for v in r))) for r in sets],flush=True)
        v=inputs(train,'linear')
        outinfo=dict(ood=dict(mean=v.mean(0),scale=np.maximum(v.std(0),1e-6)),models={})
        models={}
        for name in KINDS:
            model,curve=fit(name,train,tune,device,PROTO['seed'],PROTO['epochs'])
            models[name]=model
            score=summary([r['y'] for r in tune],estimate(model,tune))
            outinfo['models'][name]=dict(choice=score,history=curve,parameters=sum(p.numel() for p in model.parameters()))
            print(kind,name,'choice AUROC',round(score['auc'],4),flush=True)
        chosen=choose({k:z['choice']['auc'] for k,z in outinfo['models'].items()})
        outinfo['selected']=chosen
        print('Selected on model-choice group:',chosen,flush=True)
        for name,model in models.items():
            params=calibrate(model,cal)
            path=out/(kind+'-'+name+'.pt')
            save_model(path,model)
            diff=abs(estimate(model,tune)-estimate(restore(path),tune))
            if diff.max()>1e-6:raise ArithmeticError('checkpoint parity')
            outinfo['models'][name].update(slope_offset=params,weights_sha256=HASH(path.read_bytes()))
        lock['outcomes'][kind]=outinfo
    lock['code']={f:HASH((ROOT/f).read_bytes()) for f in ('models.py','train.py','safety.py','dose.py','analysis_data.py','cohort.py','statistics_nmb.py','incumbent.mjs')}
    write(out/'lock.json',lock)
    (out/'lock.sha256').write_text(HASH((out/'lock.json').read_bytes())+'  lock.json\n')
    print('FROZEN',HASH((out/'lock.json').read_bytes()))

if __name__=='__main__':
    arg=sys.argv[3] if len(sys.argv)>3 else 'auto'
    if arg=='auto':arg='mps' if torch.backends.mps.is_available() else 'cpu'
    if arg not in ('mps','cpu'):raise ValueError('local device only')
    run(Path(sys.argv[1]),Path(sys.argv[2]),arg)
