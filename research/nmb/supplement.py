"""Post-lock sensitivity checks. No refit or model selection. Aggregate outputs only."""
from pathlib import Path
from collections import defaultdict
import sys,os,json
import numpy as np
from scipy.special import expit
from scipy.stats import rankdata
from analysis_data import ROOT,load_dose,write,rows_for
from statistics_nmb import exact,paired_ci
from export_onnx import verify
from cohort import HASH

PINS={'src/lib/eeg/coebis-v2.ts':'bbfbeea18239a1aef69e6e41f93388fb3ecbac83790a09140fed974f4fe89219',
      'src/lib/eeg/dsp.ts':'092018cc3b3e8b629a2551a32bb872e2b435993e16b837912f0bcc5ab2b65b2a',
      'src/lib/eeg/coebis-v2-weights.json':'5602924bec0b82a33680506226f03acc43aeb4a925cae00887d1b68698eea581',
      'research/learning/results/propofol-research-weights.json':'27effa1d4a9d18e193537da58a30225a4baaf4f1c71fdad999cad3cc6364475a'}
def check_sources():
    for key,h in PINS.items():
        if HASH((ROOT.parent.parent/key).read_bytes())!=h:raise ValueError('incomplete or changed source: '+key)

def auc(y,p):
    n=y.sum()
    if n==0 or n==len(y):return np.nan
    return (rankdata(p)[y].sum()-n*(n+1)/2)/(n*(len(y)-n))

def contrast(y,a,b,g):
    # Conditional, paired comparisons, resampling entire IDs with replacement.
    y=np.asarray(y,bool);g=np.asarray(g)
    ids=[np.flatnonzero(g==k) for k in np.unique(g)]
    rng=np.random.default_rng(3409)
    diffs=[]
    for j in range(1000):
        i=np.concatenate([ids[k] for k in rng.integers(len(ids),size=len(ids))])
        diffs.append(auc(y[i],a[i])-auc(y[i],b[i]))
    return dict(delta=auc(y,a)-auc(y,b),interval=np.nanquantile(diffs,[.025,.975]))

def audit(folder,run):
    os.umask(0o077)
    check_sources()
    lock=verify(run)
    metrics=json.loads((run/'metrics.json').read_text())
    result={'lock':HASH((run/'lock.json').read_bytes()),'comparators':PINS}
    if metrics['lock']!=result['lock']:raise ValueError('model mismatch')
    rows,inv,_=load_dose(folder,['test'],['transition','moaas'])
    if inv!=json.loads((run/'test-inputs.json').read_text()):raise ValueError('wrong cohort')
    # Existing fitted research coefficients as a retrospective rank check only.
    # The original pooling of a participant's entire condition is intentionally unavailable.
    # Doing that here would require knowing that condition at test time.
    old=json.loads((ROOT.parent/'learning/results/propofol-research-weights.json').read_text())['models']['frontal']
    for end in ('transition','moaas'):
        cases=rows_for(rows,'test',end)
        data=json.loads((run/(end+'-examples.json')).read_text())
        if len(cases)!=len(data) or any((a['id'],round(a['t'],3),a['y'])!=(b['alias'],b['t'],b['y'])
                 for a,b in zip(cases,data)):raise ValueError('case misalignment')
        ids=np.asarray([r['id'] for r in cases])
        y=np.asarray([r['y'] for r in cases])
        p=np.asarray([r['score'] for r in data])
        x=np.stack([r['legacy'] for r in cases])
        original=(x-old['mean'])/old['scale']@np.asarray(old['coef'])+old['intercept']
        ranks=paired_ci(y,original,ids)
        summary={k:ranks[k] for k in ('n','auc','ap','participants')}
        summary['interval']={k:ranks['interval'][k] for k in ('auc','ap')}
        columns={k:np.array([d['scores'][k] for d in data]) for k in ['wave','spec','app','legacy']}
        columns['app']*=-1
        columns['prior']=original
        diffs={k:contrast(y,p,v,ids) for k,v in columns.items() if k!=metrics[end]['selected']}
        # Number of participants with any discordant documented response. Denominator is
        # test participants with a usable negative-class observation, never the NMB endpoint.
        at_risk=np.unique(ids[y==0])
        wrong=np.unique(ids[(y==0)&(p>=.5)])
        by_person=[auc(y[ids==s].astype(bool),p[ids==s]) for s in set(ids)]
        overlaps=0
        for s in set(ids):
            times=np.sort([r['start'] for r in cases if r['id']==s])
            overlaps+=int((np.diff(times)<8).sum())
        result[end]=dict(prior=summary,contrasts=diffs,participants_with_response=len(at_risk),
             any_error=len(wrong),exact_interval=exact(len(wrong),len(at_risk)),
             paired_subjects=int(np.isfinite(by_person).sum()),person_mean_auc=float(np.nanmean(by_person)),
             overlapping_successive_windows=overlaps,low_voltage_bins=sum(r['suppression']['low_voltage_fraction']>0 for r in cases),
             suppression_candidates=sum(r['suppression']['burst_suppression_candidate'] for r in cases))
        print(end, result[end])
    write(run/'sensitivity.json',result)
if __name__=='__main__':audit(*(Path(x) for x in sys.argv[1:]))
