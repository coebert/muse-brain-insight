"""Create an aggregate review in a private folder, with optional private error examples."""
import argparse
import html
from pathlib import Path
import json
import os
from describe import PAGE,table
from cohorts import private,CLASSES
from hashlib import sha256


def read(path):
    return json.loads(path.read_text())


def count(v):
    return f"{v:,}"


def pct(v):
    return "—" if v is None else f"{v:.1%}"


def matrix(names,rows):
    return table(["Observed ↓ / predicted →"]+names,
                 [[n]+[count(a) for a in row] for n,row in zip(names,rows,strict=True)])


def intervals(values):
    return "–".join(pct(a) for a in values)


def bar(label,value,desc=""):
    return (f'<div class="bar"><span>{html.escape(label)}</span><div><b style="width:{value*100:.3f}%"></b></div>'
            +f'<strong>{pct(value)}</strong></div><small>{html.escape(desc)}</small>')


def graph(v):
    lo,hi=min(v),max(v)
    pts=" ".join(f"{15+370*i/(len(v)-1):.1f},{12+76*(hi-a)/max(hi-lo,1e-7):.1f}" for i,a in enumerate(v))
    return f'<svg viewBox="0 0 400 96" role="img" aria-label="Loss from {v[0]:.3f} to {v[-1]:.3f}"><polyline points="{pts}" stroke="#09736a" stroke-width="3" fill="none"/></svg><small>{v[0]:.3f} → {v[-1]:.3f}</small>'


def generate(root,show_private=False):
    lock=read(root/"frozen/lock.json")
    primary=read(root/"reports/aggregate.json")
    history=read(root/"history/evaluation.json")
    transfer=read(root/"timed/results.json")
    base=sha256((root/"frozen/lock.json").read_bytes()).hexdigest()
    extra=sha256((root/"history/lock.json").read_bytes()).hexdigest()
    if not (base==primary["lock"]==transfer["main"]==read(root/"history/lock.json")["main"]
            and extra==history["lock"]==transfer["history_lock"]):
        raise ValueError("mixed runs")
    studies=primary["tasks"]
    secondary=history["results"]
    eyes=studies["eyes"]
    e=eyes["models"]["linear"]
    q=secondary["ictal"]["calibration_events"]
    if q is None:
        raise ValueError("no comparison threshold in this run")
    body=PAGE+"""<style>
    .row{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
    .row article{background:#113b4c;color:white;border-radius:10px;padding:1em}
    .row article strong{display:block;font-size:1.85rem}
    article small{color:#cee9ed}.bar{display:grid;align-items:center;grid-template-columns:36% 1fr 70px;gap:10px;margin-top:10px}
    .bar div{height:14px;background:#dfe8ed;border-radius:5px;overflow:hidden}.bar b{height:100%;background:#0a796f;display:block}
    .bar strong{text-align:right}h2{margin-top:.6em}summary{color:#08655f}
    @media(max-width:630px){.row{grid-template-columns:1fr}.bar{font-size:.9em}section{padding:1em}}
    </style><h1>What can these EEG models recognise?</h1>
    <aside><b>Retrospective experiments only.</b> No clinical alerts, diagnoses or inference of awareness.
    The awake-paralysis error rate remains unknown. The clinical interface abstains.</aside>
    <p>27 December 2026 · Held-out results from public scalp EEG. The shared network and separate linear classifiers were compared first.
    The history model is an exploratory follow-up, frozen before testing after the first calibration results were seen.</p>"""
    body+=f"""<div class="row"><article>Eye condition<strong>{e['cm'][0][0]+e['cm'][1][1]} / {e['n']}</strong>
    <small>Correctly labelled resting runs</small></article><article>Sleep · history model<strong>{pct(secondary['sleep']['accuracy'])}</strong>
    <small>Accuracy in 14 home recordings</small></article><article>Seizures · history model<strong>{q['hits']} / {q['events']}</strong>
    <small>Events detected in five people</small></article></div>"""
    body+="<section><header>01 / EVENT DETECTION</header><h2>How many seizures were missed?</h2>"
    data=[]
    for label,r in [("Linear · selected",studies["ictal"]["models"]["linear"]["fixed_events"]),
                     ("Shared · 0.50",studies["ictal"]["models"]["joint"]["fixed_events"]),
                     ("History · 0.50",secondary["ictal"]["fixed_events"]),("History · calibration cut",q)]:
        data.append([label,f"{r['threshold']:.2f}",r["hits"],r["events"]-r["hits"],r["false_starts"],
                     "—" if r["median_delay_detected_s"] is None else f"{r['median_delay_detected_s']:g} s"])
    body+=table(["Model","Threshold","Detected","Missed","False starts","Median delay"],data)
    body+=f"""<p>History model at the calibration cut · {q['false_starts']} false starts in {q['background_hours']:.2f} background hours.
    The participant bootstrap interval for event sensitivity is {intervals(q['sensitivity_ci'])}. Delay covers detected events only.
    The selected classifier missed every event despite high window accuracy.</p>
    <small>CHB-MIT · 14 complete recordings selected for case mix. The sample includes seizure-enriched files. No estimate of ward alarm burden.</small></section>"""
    body+="<section><header>02 / SLEEP</header><h2>Performance fell on the second recording system</h2>"
    for label,r in (("Home · shared",studies["sleep"]["models"]["joint"]),("Home · history",secondary["sleep"]),
                    ("Telemetry · shared",transfer["joint"]),("Telemetry · history",transfer["history"])):
        body+=bar(label,r["accuracy"],f"{count(r['n'])} labelled epochs · macro F1 {r['macro_f1']:.3f}")
    body+="<h3>Fraction of each observed stage detected</h3>"
    body+=table(["Stage","Home · shared","Home · history","Telemetry · history"],
                [[label,pct(studies["sleep"]["models"]["joint"]["recall"][i]),pct(secondary["sleep"]["recall"][i]),
                  pct(transfer["history"]["recall"][i])] for i,label in enumerate(CLASSES["sleep"])])
    body+="""<p>Stage 1 remained difficult. Full recordings include long periods of wake. Macro F1 gives equal weight to stages.</p>
    <small>Sleep-EDF Expanded · original whole-file rule retained one telemetry participant. The supplementary transfer analysis
    retains only fully timed epochs with usable signals in all 12 participants. Different case mix, drugs and recording equipment can all affect the comparison.</small>"""
    for label,r in [("Home · selected",studies["sleep"]["models"]["joint"]),("Home · history",secondary["sleep"]),
                    ("Telemetry · history",transfer["history"])]:
        body+=f"<details><summary>{label} confusion matrix</summary>"+matrix(CLASSES["sleep"],r["cm"])+"</details>"
    body+="</section><section><header>03 / RESTING BACKGROUND</header><h2>Eyes open versus eyes closed</h2>"
    body+=matrix(CLASSES["eyes"],e["cm"])
    body+=f"""<p>The logistic classifier ranked the closed condition above open for {eyes['pairs_correct']} of {eyes['pairs']} pairs.
    AUROC {e['auroc']:.3f} versus {eyes['mean_alpha_auroc']:.3f} for mean posterior alpha alone.</p>
    <small>EEGMMIDB · baseline instructions always occurred in the same order. Eye condition cannot establish awareness.</small></section>"""
    body+="<section><header>04 / DEVELOPMENT</header><h2>Shared network training loss</h2><div class='row'>"
    for t,name in [("eyes","Rest"),("sleep","Sleep"),("ictal","Seizure")]:
        body+="<div><b>"+name+"</b>"+graph(lock["history"][t])+"</div>"
    body+="</div><p>Each curve spans 14 epochs with a separate vertical scale. Training loss measures optimisation only.</p>"
    if show_private:
        examples=read(root/"reports/local_errors.json")
        body+="<h3>Selected errors · private local file</h3><p>Changes show the effect on the predicted class when each feature is set to its fitting mean. No causal interpretation.</p>"
        for task in ("sleep","eyes","ictal"):
            rows=[]
            for ex in examples[task]:
                labels=CLASSES[task]
                effect=ex["top"][0]
                rows.append([ex["local_file"]+1,ex["second"],labels[ex["observed"]],labels[ex["prediction"]],
                             pct(ex["confidence"]),f"{effect[0]} {effect[1]:+.3f}"])
            body+="<details><summary>"+task.capitalize()+" · errors</summary>"+table(["File","Start s","Observed","Predicted","Probability","Largest change"],rows)+"</details>"
    body+="""</section><small>Contains aggregate information from Schalk, EEG Motor Movement/Imagery Dataset (10.13026/C28G6P),
    Kemp, Sleep-EDF Database Expanded (physionet.org/content/sleep-edfx/1.0.0/) and Guttag, CHB-MIT Scalp EEG Database
    (10.13026/C2K01R). Available from PhysioNet under the Open Data Commons Attribution License v1.0.
    Data were processed for these original analyses. No author endorsement.</small></main></html>"""
    return body


if __name__=="__main__":
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory",type=Path)
    parser.add_argument("--local-errors",action="store_true")
    args=parser.parse_args()
    root=private(args.directory)
    (root/("Private-errors.html" if args.local_errors else "MindGuard-EEG-Review-03.html")).write_text(generate(root,args.local_errors))
