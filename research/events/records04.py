"""CHB-MIT 1.0.0 audit and four-second calibrated feature extraction for events-04."""
import argparse
import json
import os
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
if (HERE.parent/"general").is_dir():
    sys.path.insert(0, str(HERE.parent/"general"))
from cohorts import PINS, private, retrieve, seizure_times, sha
from extract import make, pin, ledgers, write

DB = "chbmit"
SPLITS = ("fit", "selection", "calibration", "test")
STAGES = {"development": SPLITS[:3], "assessment": ("test",)}


def roster(root):
    audit = root/"audit"
    audit.mkdir(exist_ok=True)
    lines = retrieve(DB, "SHA256SUMS.txt", PINS[DB], root/"chbmit.txt").decode().splitlines()
    idx = {n:h for h,n in (l.split() for l in lines)}
    if len(idx)!=len(lines) or not all(re.fullmatch(r"[0-9a-f]{64}",v) for v in idx.values()):
        raise ValueError("source manifest")
    def get(path):
        return retrieve(DB, path, idx[path], audit/path.replace("/","_"))
    listed = get("RECORDS").decode().split()
    marked = set(get("RECORDS-WITH-SEIZURES").decode().split())
    age = {a[0].lower():float(a[2]) for line in get("SUBJECT-INFO").decode().splitlines()[1:]
           if len(a:=line.split())==3}
    if len(listed)!=686 or set(listed)!={n for n in idx if n.endswith(".edf")}:
        raise ValueError("record inventory")
    sidecars = {n[:-9] for n in idx if n.endswith(".edf.seizures")}
    conflict = sorted(marked ^ sidecars)
    if conflict!=["chb07/chb07_18.edf", "chb07/chb07_19.edf"]:
        raise ValueError("changed index conflict")
    plan, excluded = [], {}
    for i in range(1,25):
        key = f"chb{i:02d}"
        group = "fit" if i<=12 else "selection" if i<=15 else "calibration" if i<=18 else "test"
        files = [n for n in listed if n.startswith(key+"/")]
        if i==21:
            excluded.update({p:"repeat admission of 01" for p in files})
            continue
        summary = get(key+"/"+key+"-summary.txt").decode("latin1")
        old = [n for n in files if n in marked][:2]+[n for n in files if n not in marked][:1]
        negatives = 0
        for path in files:
            name = Path(path).name
            if path in sidecars:
                try:
                    spans = seizure_times(get(path+".seizures"),summary,name)
                except ValueError as e:
                    if name!="chb24_21.edf" or str(e)!="annotation disagreement":
                        raise
                    excluded[path] = "conflicting onset and offset"
                    continue
                block = summary.split(name)[1].split("File Name",1)[0]
                count = re.findall(r"Number of Seizures in File:\s*(\d+)",block)
                if count!=[str(len(spans))] or not spans:
                    raise ValueError("positive count disagreement")
            else:
                if summary.count(name)!=1:
                    excluded[path] = "no unique summary entry"
                    continue
                block = summary.split(name)[1].split("File Name",1)[0]
                if (not re.search(r"Number of Seizures in File:\s*0\b",block)
                        or re.search(r"Seizure.*?(Start|End) Time:",block)):
                    raise ValueError("unverified background")
                if path in marked:
                    excluded[path] = "conflicting positive index for negative"
                    continue
                negatives += 1
                if group in ("fit","selection") and negatives>4:
                    excluded[path] = "additional unselected fitting or selection background"
                    continue
                spans = []
            plan.append(dict(task="ictal",person="ictal/"+key,split=group,path=path,digest=idx[path],
                             events=[list(z) for z in spans],age=age.get(key),previous=path in old))
    if len(set(v["digest"] for v in plan))!=len(plan) or len(excluded)+len(plan)!=len(listed):
        raise ValueError("overlap or incomplete inventory")
    return dict(rows=sorted(plan,key=lambda r:r["path"]),excluded=excluded,disagreement=conflict,
                source=PINS[DB]),idx


def inspect(plan):
    print(Counter(plan["excluded"].values()))
    for group in SPLITS:
        part = [r for r in plan["rows"] if r["split"]==group]
        print(group,len(part),"files",sum(len(r["events"]) for r in part),"events",
              sum(r["previous"] for r in part),"prior files",flush=True)


def check(root,stage):
    obj = json.loads((root/(stage+".json")).read_text())
    plan,_ = roster(root)
    if plan!=json.loads((root/"plan04.json").read_text()):
        raise ValueError("roster changed")
    rows = [r for r in plan["rows"] if r["split"] in STAGES[stage]]
    valid = [v for v in obj["records"] if "rejected" not in v]
    if (obj["reader"]!=pin() or [v["row"] for v in obj["records"]]!=rows or
            not valid or obj["harmonization"]!=ledgers(valid)):
        raise ValueError("incompatible provenance")
    for v in obj["records"]:
        if v["input"]!=sha(json.dumps([v["row"],pin()],sort_keys=True).encode()):
            raise ValueError("changed recording")
    return obj["records"]


def acquire(root,stage,threads):
    (root/"measurements").mkdir(exist_ok=True)
    plan,idx = roster(root)
    p = root/"plan04.json"
    if p.exists() and plan!=json.loads(p.read_text()):
        raise ValueError("changed assignments")
    if not p.exists():
        write(p, plan)
    inspect(plan)
    if stage=="audit":
        return
    if stage=="assessment" and not (root/"frozen04/lock.sha256").exists():
        raise ValueError("freeze before reading assessment EEG")
    todo = [r for r in plan["rows"] if r["split"] in STAGES[stage]]
    found, errors = [], []
    with ThreadPoolExecutor(threads) as pool:
        queue = {pool.submit(make,root,{DB:idx},r):r for r in todo}
        for f in as_completed(queue):
            try:
                found.append(f.result())
                if len(found)%10==0:
                    print(len(found),"verified",flush=True)
            except Exception as err:
                errors.append((queue[f]["path"],type(err).__name__,str(err)))
    if errors:
        raise RuntimeError(errors)
    rows = sorted(found,key=lambda r:r["row"]["path"])
    valid = [v for v in rows if "rejected" not in v]
    if len(set(r["signal"] for r in valid))!=len(valid):
        raise ValueError("repeated voltages")
    write(root/(stage+".json"),dict(records=rows,harmonization=ledgers(valid),reader=pin()))
    print("complete",len(valid),Counter(v["rejected"] for v in rows if "rejected" in v),flush=True)


if __name__=="__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=["audit",*STAGES])
    parser.add_argument("folder",type=Path)
    parser.add_argument("--threads",type=int,choices=range(1,5),default=3)
    args = parser.parse_args()
    acquire(private(args.folder),args.stage,args.threads)
