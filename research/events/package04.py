"""Package verified aggregate results and public-data study projections. No recording excerpts."""
from pathlib import Path
import json
import os
import sys
from zipfile import ZipFile,ZIP_DEFLATED,ZipInfo
from records04 import private,sha,write
from sequence04 import verified,hashed
from nmt04 import verify as n_verify,STUDIES

ZIP="MindGuard-EEG-Models-04.zip"
HTML="MindGuard-EEG-Review-04.html"
NOTICE="""MindGuard research 04 | 27 December 2026
Research measurements only. No clinical interpretation, seizure alarm, diagnosis,
treatment, negative assurance, awareness inference or anaesthetic use. Awake paralysis
remains unevaluated. No real patient inputs. No production model was replaced.
See the model card, instructions and exact code on the isolated research branch
https://github.com/coebert/muse-brain-insight/tree/research/nmb-response-v1/research/events

The CHB-MIT booster has a higher false-start rate than its predecessor at the primary
operating point. Most seizures were missed. Do not use its predictions to rule out
an event. The NMT exercises use a deliberately sampled cohort and unverified
amplitude scales. Events there are conditional on relative annotation timing.
NMT probability estimates are conditional on the selected group and may not transfer.

The ONNX graph accepts only the ordered 211 causal derived features for the selected
CHB-MIT study. It omits metadata, QC, waveform extraction, history, abstention and
the event confirmation rule. Input details in boost04.io.json and sequence04.py.
For the other CHB-MIT competitors use CPU PyTorch weights_only=True with the matching
Causal class and application of scale.json and calibrated parameters. NMT models use
numeric JSON weights, their own feature pipeline and the nfreeze/lock.json parameters.
No raw recordings or individual examples are included. Authenticate the archive
against the separately supplied SHA-256 before opening any weight file.

Contains derived information from the CHB-MIT Scalp EEG Database 1.0.0
(Guttag, J., PhysioNet, https://doi.org/10.13026/C2K01R), licensed under Open Data
Commons Attribution 1.0 https://opendatacommons.org/licenses/by/1-0/
Shoeb A. Application of machine learning to epileptic seizure onset detection
and treatment. MIT doctoral thesis (2009). https://hdl.handle.net/1721.1/54669
Pollard et al. PhysioNet as a global platform for biomedical research. Nature
Health (2026). https://doi.org/10.1038/s44360-026-00096-z

Contains derived information from Alqarni MA, Masood H, Khan HA, Kamboh AM,
Shafait S and Shafait F. NMT-Events, Zenodo 1.0, https://doi.org/10.5281/zenodo.21630052
Creative Commons Attribution 4.0 https://creativecommons.org/licenses/by/4.0/
Changes include signal checks, feature extraction, timing exclusions, models
and aggregate scoring. No author or data-provider endorsement.
"""


def load_report(root):
    main,digest=verified(root)
    routine,nd=n_verify(root)
    def get(n):
        return json.loads((root/n).read_text())
    a=get("results04.json")
    b=get("routine-results.json")
    d=get("audit04.json")
    g=get("boost04.io.json")
    if (a["lock"]!=digest or d["lock"]!=digest or b["lock"]!=nd or
        a["assessment"]!=hashed(root/"assessment.json") or b["assessment"]!=hashed(root/"Ntest.json")
        or d["main"]!=hashed(root/"results04.json") or g["sha256"]!=hashed(root/"boost04.onnx")
        or d["reader"]!=hashed(Path(__file__).with_name("diagnostics04.py"))):
        raise ValueError("mixed reports")
    return a,b,d,g,main,routine


def expected(nlock):
    return {"frozen04/"+k for k in ("lock.json","lock.sha256","scale.json","boost.json",
                  "temporal.pt","pretrained.pt")}|{"nfreeze/lock.json","nfreeze/lock.sha256",
                  "boost04.onnx","boost04.io.json","audit04.json","results04.json","routine-results.json"}|{
                  "nfreeze/"+n+".json" for n in STUDIES if nlock["models"][n].get("sha256")}


def verify(path):
    with ZipFile(path) as z:
        def get(n):
            return json.loads(z.read(n))
        def h(n):
            return sha(z.read(n))
        m,n=get("frozen04/lock.json"),get("nfreeze/lock.json")
        a,b=get("results04.json"),get("routine-results.json")
        g,d=get("boost04.io.json"),get("audit04.json")
        files=expected(n)|{"README.txt"}
        if (len(z.namelist())!=len(files)+1 or set(z.namelist())!=files|{"SHA256SUMS"}
                or z.testzip() or z.read("README.txt")!=NOTICE.encode()):
            raise ValueError("unexpected archive")
        if z.read("SHA256SUMS").decode()!="".join(f"{h(k)}  {k}\n" for k in sorted(files)):
            raise ValueError("checksum mismatch")
        if (a["clinical_output"]!=b["clinical_output"] or a["clinical_output"]!="abstain"
                or a["awake_paralysis"] is not None or m["clinical_use"] is not False
                or n["clinical_output"]!="abstain" or g["clinical_use"] is not False
                or a["lock"]!=h("frozen04/lock.json") or a["lock"]!=d["lock"]
                or b["lock"]!=h("nfreeze/lock.json") or d["main"]!=h("results04.json")
                or g["sha256"]!=h("boost04.onnx") or g["threshold_disagreements"]!=0
                or max(g["torch_onnx_max"],g["torch_tree_max"])>1e-7):
            raise ValueError("untrusted run")
        for prefix in ("frozen04","nfreeze"):
            if z.read(prefix+"/lock.sha256").decode().strip()!=h(prefix+"/lock.json"):
                raise ValueError("invalid lock")
        for name,v in m["models"].items():
            if h("frozen04/"+name)!=v:
                raise ValueError("changed model")
        for key,entry in n["models"].items():
            if entry.get("sha256") and h("nfreeze/"+key+".json")!=entry["sha256"]:
                raise ValueError("NMT mismatch")
        for name in files:
            if name.endswith(".json") and any(x in z.read(name) for x in (b".edf",b'"id":',
                    b'"person":',b'"row":',b'"subject":',b'"onset":',b'"File Start"')):
                raise ValueError("unapproved row information")
    return hashed(path)


def pack(root):
    from review04 import render
    reports=load_report(root)
    files={k:(root/k).read_bytes() for k in expected(reports[-1])}
    files["README.txt"]=NOTICE.encode()
    files["SHA256SUMS"]="".join(f"{sha(files[k])}  {k}\n" for k in sorted(files)).encode()
    path=root/ZIP
    with ZipFile(path,"x") as z:
        for k in sorted(files):
            info=ZipInfo(k,(2026,12,27,0,0,0))
            info.compress_type=ZIP_DEFLATED
            z.writestr(info,files[k])
    print(verify(path))
    (root/HTML).write_text(render(*reports))


if __name__=="__main__":
    os.umask(0o077)
    if sys.argv[1]=="--verify":
        print(verify(Path(sys.argv[2])))
    else:
        pack(private(Path(sys.argv[1])))
