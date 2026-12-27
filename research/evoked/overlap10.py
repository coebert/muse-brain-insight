"""Descriptive common support and task frequency after observed residual imbalance."""
from read10 import *
from fit10 import frozen,restore,project
from context10 import locked
from match10 import prepare,match,patterns,concordance
from release10 import verified
from scipy.special import expit
import torch


def retain(d,pairs,history,score):
    kept=[(i,j) for i,j in pairs if abs(history[i]-history[j])<=.05]
    persons=len({d["person"][i] for i,j in kept})
    count=len(kept)
    valid=count>=40 and persons>=8
    return dict(initial=len(pairs),kept=count,people=persons,adequate=valid,
        history_gap=float(np.mean([history[i]-history[j] for i,j in kept])) if count else None,
        eeg=concordance(d,kept,score)["1"]["summary"] if valid else None,
        sequence=concordance(d,kept,history)["1"]["summary"] if valid else None)


def run(root):
    torch.set_num_threads(2)
    lock=frozen(root)
    controls=locked(root)
    primary=json.loads((root/"match.json").read_text())
    test=verified(root,"ustest")
    events={k:Counter() for k in MODES}
    for row in test:
        for e in metadata(root,row)["markers"]:
            if e["condition"]=="shift_attention" and e["event_type"] in STIM:
                events[e["focus_modality"]][e["event_type"]]+=1
    reports={}
    for name,task,part in [("press","press","test"),("focus","focus","test"),("control","focus","control"),("late","late","test")]:
        d=prepare(root,test,part,task,lock,controls)
        ij=match(d,patterns(root,test,d))
        require(len(ij)==primary["comparisons"][name]["pairs"],"unexpected matching change")
        scores=project(restore(root,task,"wave",lock),d["wave"])
        reports[name]=retain(d,ij,expit(d["inputs"][:,0]),scores)
    out=dict(version="10",clinical_use=False,clinical_output="abstain",exploratory=True,events=events,
        comparisons=reports,plan=hashed(HERE/"OVERLAP.md"),script=hashed(HERE/"overlap10.py"),
        source=hashed(root/"match.json"))
    write(root/"overlap.json",out)
    print(reports,events,flush=True)


if __name__=="__main__":
    os.umask(0o077)
    run(private(sys.argv[1]))
