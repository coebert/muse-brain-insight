"""Independent re-extraction of published Figure S3 using pdfplumber, not raw EEG."""
from pathlib import Path
import hashlib
import numpy as np
from scipy.special import expit
from statistics_nmb import exact,fit_lr

SOURCE='a0a9131f04a66a89a0c5cbcee55ff40c3800abbc4f27ae3b6e6e34e0f67fc307'
def markers(path):
    import pdfplumber
    if hashlib.sha256(Path(path).read_bytes()).hexdigest()!=SOURCE:
        raise ValueError('unverified supplement')
    with pdfplumber.open(path) as pdf:
        page=pdf.pages[5]
        if 'Figure S3' not in page.extract_text():raise ValueError('unexpected caption')
        ticks=sorted(q['top'] for q in page.lines if 435<q['x0']<445 and 4.6<q['width']<4.9 and q['height']<.001)
        points=sorted(((q['top']+q['bottom'])/2,q['x0']) for q in page.curves
            if q['non_stroking_color']==1 and 450<q['x0']<520 and 2.2<q['width']<2.5
            and abs(q['height']-q['width'])<.01)
        labels=[q['text'] for q in page.extract_words() if 420<q['x0']<440 and q['text'] in ('11','12','13')]
        if labels!=['11','12','13']*6 or len(ticks)!=18 or len(points)!=18: raise ValueError('invalid axes')
        result=[]
        for i in range(0,18,3):
            y=ticks[i:i+3]
            pts=sorted(points[i:i+3],key=lambda k:k[1])
            if np.ptp(np.diff(y))>.01 or min(np.diff([k[1] for k in pts]))<20:raise ValueError('ambiguous markers')
            result.append([-11-(t-y[0])/np.diff(y).mean() for t,x in pts])
        return np.array(result)

def trial(pdf):
    data=markers(pdf)
    output={}
    for name,x in [('absolute',data),('within',data-data[:,0:1])]:
        for include in [True,False]:
            for omit in [False,True]:
                vals=x[:-1] if omit else x
                pred=[]
                for i,row in enumerate(vals):
                    cols=[0,1,2] if include else [0,2]
                    a=np.delete(vals,i,axis=0)[:,cols].ravel()
                    y=np.tile(np.asarray(cols)==2,len(vals)-1)
                    b=fit_lr((a-a.mean())/a.std(),y,balanced=True)
                    pred.append(expit(b[0]+b[1]*(row-a.mean())/a.std()))
                p=np.array(pred)
                counts=(p>=.5).sum(0).tolist()
                expected=[0 if include else 1,1,5] if name=='absolute' else [0,1,6]
                if not omit and counts!=expected:raise ArithmeticError('frozen figure regression')
                output[name+('_included' if include else '_omitted')+('_exclude5' if omit else '')]={
                    'p':p.tolist(),'counts':counts,'exact':exact(counts[1],len(p))}
    return {'source_sha256':SOURCE,'alpha':data.tolist(),'fits':output}

if __name__=='__main__':
    import sys,json
    print(json.dumps(trial(sys.argv[1]),indent=2))
