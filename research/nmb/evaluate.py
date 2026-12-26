"""Locked local-only analysis of deidentified research outcomes. No signal API."""
import sys,json,os
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np
from scipy.stats import spearmanr
import torch
from analysis_data import load_dose,oslo,coebis,legacy,register,write,ROOT
from models import estimate,restore,explain
from export_onnx import verify,export_one
from statistics_nmb import paired_ci,summary
from safety import features,inspect_recording
from cohort import HASH

def perturbed(row,kind):
    x=row['raw'].copy()
    if kind=='attenuate':
        z=np.fft.rfft(x)
        f=np.fft.rfftfreq(x.shape[-1],1/125)
        z[:,(f>=30)&(f<42)]=0
        x=np.fft.irfft(z,n=x.shape[1])
    elif kind=='swap': x=x[::-1]
    elif kind=='motion':x[0,450:457]+=750
    elif kind=='flat':x[1]=0
    elif kind=='muscle':x+=10*np.sin(np.arange(x.shape[1])*2*np.pi*35/125)
    else:raise ValueError('unknown perturbation')
    a=features(x)
    if not a['quality']:a['legacy']=legacy(x)
    return a

def paired_metrics(rows,p):
    return paired_ci([r['y'] for r in rows],p,[r['id'] for r in rows])

def compare(rows,models):
    result={}
    for k in ('attenuate','swap','motion','flat','muscle'):
        matches=[(r,perturbed(r,k)) for r in rows]
        filtered=[(r,a) for r,a in matches if not a['quality']]
        q={'usable':len(filtered),'excluded':len(rows)-len(filtered)}
        result[k]=q
        if not filtered:continue
        a,b=zip(*filtered)
        for name,m in models.items():
            p=estimate(m,a);v=estimate(m,b)
            q[name]=dict(median_abs=float(np.median(abs(v-p))),max_abs=float(max(abs(v-p))),
                         flips=int(((p>=.5)!=(v>=.5)).sum()),
                         toward_loss=int(((p<.5)&(v>=.5)).sum()),mean_shift=float(np.mean(v-p)))
    return result

def subgroup(rows,p):
    out={}
    bands=np.array([r['emg_proxy_db'] for r in rows])
    mid=float(np.median(bands))
    for key,condition in [
      ('Age under 50',lambda r:r['age']<50),('Age 50 to 64',lambda r:50<=r['age']<65),
      ('Age 65 and over',lambda r:r['age']>=65),('Mirrored',lambda r:r['hand']=='left'),
      ('Standard',lambda r:r['hand']=='right'),('Lower 30–42 Hz',lambda r:r['emg_proxy_db']<=mid),
      ('Higher 30–42 Hz',lambda r:r['emg_proxy_db']>mid),('Before propofol',lambda r:not r['propofol_before']),
      ('After recorded dose',lambda r:r['propofol_before'])]:
        idx=[i for i,r in enumerate(rows) if condition(r)]
        if not idx:continue
        out[key]=dict(**summary([rows[i]['y'] for i in idx],p[idx]),participants=len({rows[i]['id'] for i in idx}))
    return out,mid

def itemrows(rows,pred,chosen,model,ood):
    labels,values,unit=explain(model,rows)
    z=np.abs((np.stack([r['vec'] for r in rows])-ood['mean'])/ood['scale'])
    q=z.max(1)>4
    prob=pred[chosen]
    keep=np.array([not d and abs(p-.5)>.15 for d,p in zip(q,prob)])
    records=[]
    for i,r in enumerate(rows):
        scores={k:float(v[i]) for k,v in pred.items()}
        records.append(dict(alias=r['id'],t=round(r['t'],3),start=r['start'],y=r['y'],moaas=r['near_moaas'],
                    age_band='under 50' if r['age']<50 else ('50–64' if r['age']<65 else '65+'),
                    mirrored=r['hand']=='left',scores=scores,score=scores[chosen],
                    confidence=max(scores[chosen],1-scores[chosen]),ood=bool(q[i]),
                    screen=bool(keep[i]),drivers=dict(zip(labels,values[i].tolist())),units=unit,
                    emg=r['emg_proxy_db'],power=r['bands_uv2'],entropy=r['entropy'],edge=r['sef95_hz'],
                    suppression=r['suppression'],raw=np.round(r['raw'],3).tolist(),spec=r['spec'].mean(0).round(3).tolist()))
    screening=dict(total=len(rows),n=int(keep.sum()),abstention=1-keep.mean(),ood=int(q.sum()),
              retained_metrics=paired_metrics([r for r,ok in zip(rows,keep) if ok],prob[keep]) if keep.any() else None)
    return records,screening

def review(dose,run,oslodir):
    os.umask(0o077)
    torch.set_num_threads(2)
    from supplement import check_sources
    check_sources()
    lock=verify(run)
    checked={}
    for rec in json.loads((run/'development.json').read_text()):
        if HASH((dose/(rec['id']+'.npz')).read_bytes())!=rec['archive_hash']:raise ValueError('development input changed')
        register(checked,rec['sha256'],rec['id'])
        with np.load(dose/(rec['id']+'.npz'),allow_pickle=False) as s:
            for v in s['wave']:register(checked,HASH(v.tobytes()),rec['id'])
    rows,meta,excl=load_dose(dose,['test'],['transition','moaas','immediate'],checked)
    if len(meta)!=30:raise ValueError('test group size')
    write(run/'test-inputs.json',meta)
    panel={}
    for endpoint,result in lock['outcomes'].items():
        events=[r for r in rows if r['kind']==endpoint]
        usable=[r for r in events if not r['quality']]
        selected=result['selected']
        models={k:restore(run/(endpoint+'-'+k+'.pt')) for k in result['models']}
        pred={k:estimate(m,usable) for k,m in models.items()}
        metrics={k:paired_metrics(usable,p) for k,p in pred.items()}
        # Same 8-second crops and QC for the app comparator. Two independent channel runs.
        index=coebis([r['raw'] for r in usable],['FP2-FP1','FZ-F7'])
        app=paired_ci([r['y'] for r in usable],-index,[r['id'] for r in usable],-60)
        # This continuous index is not a probability. The AUROC and AP use its negative rank.
        metrics['app']={k:app[k] for k in ('n','participants','auc','ap')}
        metrics['app']['interval']={k:app['interval'][k] for k in ('auc','ap')}
        pred['app']=index
        p=pred[selected]
        sub,emg_mid=subgroup(usable,p)
        records,screen=itemrows(usable,pred,selected,models[selected],result['ood'])
        stress=compare(usable,{k:models[k] for k in set([selected,'wave','spec','legacy'])})
        exports=[export_one(run,endpoint,k,usable,lock) for k in dict.fromkeys([selected,'wave','spec'])]
        info=dict(selected=selected,metrics=metrics,choice=result['models'],screen=screen,stress=stress,groups=sub,
           emg_median=emg_mid,emg_spearman=float(spearmanr(p,[r['emg_proxy_db'] for r in usable]).statistic) if np.ptp(p)>0 else None,
           event_count=len(events),excluded=dict(Counter(r['quality'] for r in events if r['quality'])),
           class_coverage=[dict(total=sum(r['y']==y for r in events),usable=sum(r['y']==y for r in usable)) for y in [0,1]],
           ordinary_abstention=1.,clinical_status='abstain',exports=exports)
        if endpoint=='transition':
            later={(r['id'],r['t']):r for r in rows if r['kind']=='immediate' and not r['quality']}
            matched=[(r,later[r['id'],r['t']]) for r in usable if (r['id'],r['t']) in later]
            if matched:
                info['lag_comparison']={tag:paired_metrics(rr,estimate(models[selected],rr)) for tag,rr in zip(
                    ['guarded','immediate'],zip(*matched))}
        panel[endpoint]=info
        write(run/(endpoint+'-examples.json'),records)
        print(endpoint,selected,[(k,round(v['auc'],3)) for k,v in metrics.items()],flush=True)
    # External protocol projections, grouped per participant, no transfer of endpoint or calibration.
    extra=oslo(oslodir,checked)
    z=lock['outcomes']['transition']
    m=restore(run/('transition-'+z['selected']+'.pt'))
    o={}
    for montage in ['frontal','posterior']:
        group=[r for r in extra if r['montage']==montage]
        good=[r for r in group if not r['quality']]
        prob=estimate(m,good)
        subject=defaultdict(list)
        for p,r in zip(prob,good):subject[(r['id'],r['y'])].append(p)
        pool={k:float(np.median(v)) for k,v in subject.items() if len(v)>=3}
        points=[i for i in sorted({k[0] for k in pool}) if (i,0) in pool and (i,1) in pool]
        eye=[v for (i,y),v in pool.items() if y==-1]
        pairs=[(i,y) for i in points for y in (0,1)]
        o[montage]=dict(used_windows=len(good),total=len(group),pairs=len(points),
                baseline_count=sum(y==0 for i,y in pool),
                ec_above=sum(v>=.5 for (i,y),v in pool.items() if y==0),
                eo_above=sum(v>=.5 for v in eye),eo_count=len(eye),
                protocol_rank=paired_ci([y for i,y in pairs],[pool[k] for k in pairs],[i for i,y in pairs]) if points else None)
    panel['oslo']=o
    panel['lock']=HASH((run/'lock.json').read_bytes())
    panel['awake']={'eligible_verified_native':0,'scored':0,'false_reassurance_rate':None,'time_to_detection':None}
    write(run/'metrics.json',panel)
    print('Matched on local recordings. Clinical status withheld.',flush=True)

if __name__=='__main__':review(*(Path(x) for x in sys.argv[1:]))
