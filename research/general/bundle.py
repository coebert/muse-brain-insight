"""Build a research-only bundle of general-03 model parameters and aggregate reports."""
from pathlib import Path
import argparse
import json
import os
from zipfile import ZipFile,ZIP_DEFLATED
from hashlib import sha256
from cohorts import private,CLASSES
from review import generate

NOTICE="""MindGuard general-03 | 27 December 2026 | Offline research outputs
These frozen research models can process only the defined, verified study inputs.
Their outputs cannot establish awareness, anaesthetic depth, diagnosis, seizure absence,
treatment requirements or safety. No patient-care use. No alarms or automated actions.
The scored windows are conditional on signal quality and the populations studied.

See the model card, input contract and reproducible source on the isolated research branch
https://github.com/coebert/muse-brain-insight/tree/research/nmb-response-v1/research/general

The frozen directory contains six PyTorch state dictionaries. Load only with the
matching repository classes and weights_only=True. The reports directory contains
three experimental ONNX projections for the original frozen choices. These omit
waveform extraction, quality gates, context checks and abstention. They take verified
descriptor tensors, never arbitrary EEG. Follow the matching .io.json and source.
The separate history models use JSON decision trees, calibration parameters and the
corresponding linear checkpoint's training scales. They require the exact causal
feature calculation in history_model.py. Never substitute another montage.

The primary seizure classifier detected none of the held-out seizure episodes.
The additional history model missed half. Performance on stage 1 sleep was poor.
Awake paralysis is unmeasured. No anaesthesia, neonatal or brain-age weights included.

Contains information from the following PhysioNet databases under the Open Data
Commons Attribution License 1.0, https://opendatacommons.org/licenses/by/1-0/
Schalk G. EEG Motor Movement/Imagery Dataset 1.0.0. https://doi.org/10.13026/C28G6P
Schalk et al. BCI2000. IEEE Transactions on Biomedical Engineering 51, 1034–1043 (2004).
Kemp B. Sleep-EDF Database Expanded 1.0.0. https://physionet.org/content/sleep-edfx/1.0.0/
Kemp et al. Analysis of a sleep-dependent neuronal feedback loop. IEEE-BME 47, 1185–1194 (2000).
Guttag J. CHB-MIT Scalp EEG Database 1.0.0. https://doi.org/10.13026/C2K01R
Shoeb A. Application of machine learning to epileptic seizure onset detection and treatment.
MIT doctoral thesis (2009). https://hdl.handle.net/1721.1/54669
Pollard et al. PhysioNet as a global platform for biomedical research. Nature Health (2026).
https://doi.org/10.1038/s44360-026-00096-z
Transformations include waveform feature extraction, model fitting, calibration and
summary metrics. No author endorsement. This package contains no raw EEG or individual results.
"""


def outputs():
    paths=["frozen/lock.json","frozen/lock.sha256","history/lock.json","history/lock.sha256",
           "history/evaluation.json","reports/aggregate.json","timed/results.json"]
    for t in CLASSES:
        paths.extend([f"frozen/{t}-{kind}.pt" for kind in ("linear","joint")])
        paths.extend([f"reports/{t}.onnx",f"reports/{t}.io.json"])
        if t!="eyes":
            paths.append(f"history/{t}.json")
    return paths


def verify(bundle):
    with ZipFile(bundle) as z:
        expected=set(outputs())|{"SHA256SUMS","READ-FIRST.txt"}
        if len(z.namelist())!=len(expected) or set(z.namelist())!=expected or z.testzip():
            raise ValueError("unexpected content")
        def digest(n):
            return sha256(z.read(n)).hexdigest()
        listing={n:h for h,n in (line.split("  ") for line in z.read("SHA256SUMS").decode().splitlines())}
        if listing!={n:digest(n) for n in expected-{"SHA256SUMS"}}:
            raise ValueError("checksum mismatch")
        main=json.loads(z.read("frozen/lock.json"))
        hist=json.loads(z.read("history/lock.json"))
        results=json.loads(z.read("reports/aggregate.json"))
        transfer=json.loads(z.read("timed/results.json"))
        if (main["version"]!="general-03" or results["interface"]!="abstain" or
              results["awake_paralysis_rate"] is not None or not
              (digest("frozen/lock.json")==z.read("frozen/lock.sha256").decode().strip()==hist["main"]==
               results["lock"]==transfer["main"]) or not
              (digest("history/lock.json")==z.read("history/lock.sha256").decode().strip()==
               json.loads(z.read("history/evaluation.json"))["lock"]==transfer["history_lock"])):
            raise ValueError("invalid or mixed study results")
        for t in CLASSES:
            for name in ("linear","joint"):
                if digest(f"frozen/{t}-{name}.pt")!=main["tasks"][t]["models"][name]["sha256"]:
                    raise ValueError("model change")
            if t!="eyes" and digest(f"history/{t}.json")!=hist["tasks"][t]["sha256"]:
                raise ValueError("history change")
            io=json.loads(z.read(f"reports/{t}.io.json"))
            if (io!=results["tasks"][t]["graph"] or io["clinical_use"] is not False or
                    io["sha256"]!=digest(f"reports/{t}.onnx") or not 0<=io["max_abs"]<=1e-5):
                raise ValueError("projection change")
        for n in outputs():
            if n.endswith(".json") and any(x in z.read(n) for x in (b".edf",b'"person":',b'"local_file":',b'"subject":')):
                raise ValueError("record information in public-data outputs")
    return sha256(Path(bundle).read_bytes()).hexdigest()


def pack(root):
    # Use only internally generated, trusted run directories. Aliases, examples and recordings never enter this list.
    generate(root,False)
    dest=root/"MindGuard-EEG-Models-03.zip"
    files={p:(root/p).read_bytes() for p in outputs()}
    files["READ-FIRST.txt"]=NOTICE.encode()
    with ZipFile(dest,"x",ZIP_DEFLATED) as z:
        for k,v in files.items():
            z.writestr(k,v)
        z.writestr("SHA256SUMS","".join(sha256(data).hexdigest()+"  "+p+"\n" for p,data in files.items()))
    return verify(dest)


if __name__=="__main__":
    os.umask(0o077)
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("path",type=Path)
    a.add_argument("--verify",action="store_true")
    args=a.parse_args()
    print(verify(args.path) if args.verify else pack(private(args.path)))
