"""Post hoc NMT diagnostic. Do fixed time rotations leave a high pooled ranking?"""
import sys
from pathlib import Path
import json
import numpy as np
from scipy.stats import rankdata
from nmt04 import (private, verify, read, intervals, aggregate, raw_score, design,
                   binary, prob, write, hashed)


def shifts(y,scores,ids):
    # Rank sums with average ranks for ties. Each record is rotated independently.
    cases=[np.flatnonzero(ids==k) for k in sorted(set(ids))]
    mixed=[i for i in cases if len(set(y[i]))==2]
    pooled=rankdata(scores)
    within=[rankdata(scores[i]) for i in mixed]
    def auc(labels,rank):
        n=int(labels.sum())
        return (labels@rank-n*(n+1)/2)/(n*(len(labels)-n))
    def score(labels):
        return [auc(labels,pooled),np.mean([auc(labels[i],r) for i,r in zip(mixed,within,strict=True)])]
    if not mixed:
        raise ValueError("no mixed recordings")
    rng=np.random.default_rng(2704)
    stats=[]
    for _ in range(500):
        new=y.copy()
        for i in mixed:
            new[i]=np.roll(y[i],int(rng.integers(1,len(i))))
        stats.append(score(new))
    return dict(people=len(cases),mixed=len(mixed),observed=score(y),
                rotated_quantiles=np.quantile(stats,[.025,.5,.975],axis=0).tolist())


def main(root):
    lock,digest=verify(root)
    rows=read(root,"test")
    datasets=aggregate(root,rows,"test",intervals(root,rows))[0]
    result=dict(lock=digest,report=hashed(root/"routine-results.json"))
    for k in ("bounded_marked","bounded_shape"):
        params=lock["models"][k]
        model=json.loads((root/"nfreeze"/(k+".json")).read_text())
        x,y,ids,_=design(datasets[k],model["scale"])
        name=params["chosen"]
        p=prob(binary(raw_score(model["weights"][name],x)),params["calibration"][name])
        result[k]=shifts(y,p[:,1],ids)
    write(root/"timing-check.json",result)
    print(result)


if __name__=="__main__":
    main(private(Path(sys.argv[1])))
