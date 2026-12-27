"""Aggregate-only interactive research report. No network, model endpoint or local file reader."""
from pathlib import Path
import json
import os
import sys
from html import escape
from ingest06 import require,private,hashed


def pct(p):
    return f"{100*p:.1f}%"


def frac(d):
    return f"{d['count']:,} / {d['n']:,}"


def table(headers,rows):
    head="".join(f"<th>{v}</th>" for v in headers)
    body="".join("<tr>"+"".join(f"<td>{v}</td>" for v in row)+"</tr>" for row in rows)
    return f'<div class="scroll" tabindex="0"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def bar(label,value,n,colour="teal"):
    return f'<div class="bar"><span>{label}</span><div><i class="{colour}" style="width:{value/n*100:.4f}%"></i></div><b>{value:,} / {n:,}</b></div>'


def curve(values,colour):
    maximum=max(values)*1.06
    xy=" ".join(f"{10+340*i/(len(values)-1):.3f},{104-90*v/maximum:.3f}" for i,v in enumerate(values))
    return f"""<svg viewBox="0 0 360 130" role="img" aria-label="Epochs 1 to 12, values {', '.join(f'{v:.3f}' for v in values)}">
    <rect width="3" x="318" y="5" height="100" fill="#ead3a9"/><path d="M10 54H350 M10 104H350" stroke="#d7e1df"/>
    <polyline points="{xy}" fill="none" stroke="{colour}" stroke-width="3.5" stroke-linejoin="round"/>
    <g font-size="11" fill="#49636b"><text x="10" y="120">1</text><text x="307" y="120">11</text><text x="340" y="120">12</text></g></svg>"""


STYLE="""*{box-sizing:border-box}body{margin:0;color:#173647;background:#eff4f4;font:16px/1.55 system-ui,sans-serif;font-variant-numeric:tabular-nums}
main,header>div{max-width:1110px;padding:26px;margin:auto}header{background:#102f40;color:white;border-bottom:5px solid #40bcaf}
header small{letter-spacing:.1em;color:#b7e5e6}h1{font-size:clamp(30px,4vw,46px);line-height:1.15;margin:.55em 0 .3em;letter-spacing:-.035em}
header p{max-width:850px;color:#e2eeee;margin-bottom:4px}h2,h3,p{margin:5px 0 12px}h2{font-size:25px;line-height:1.2;letter-spacing:-.02em}h3{font-size:17px}
section,article,details{background:white;padding:22px;border:1px solid #d8e3e2;border-radius:12px;margin-bottom:16px;min-width:0}
article{padding:17px}.cols,.trio{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.trio{grid-template-columns:repeat(3,minmax(0,1fr))}
.big{font-size:clamp(27px,3vw,36px);display:block;letter-spacing:-.04em;line-height:1.3;color:#076a64;margin:4px 0}
small,footer{font-size:13px;color:#47616a}.warn{border-left:5px solid #af4d33;background:#fff2e9;color:#813421}
nav{display:flex;flex-wrap:wrap;gap:14px;margin:0 0 20px}a{font-size:14px;color:#066962;text-decoration-thickness:1px;text-underline-offset:4px;font-weight:650}
.bar{display:grid;gap:9px;align-items:center;grid-template-columns:125px 1fr 94px;margin:12px 0;font-size:14px}
.bar>div{background:#e7edee}.bar i,.bar>div{height:14px;border-radius:4px}.bar i{display:block}.teal{background:#087670}.grey{background:#70889c}.rust{background:#b44c2a}
.bar b{text-align:right;font-size:13px}.scroll{overflow-x:auto;margin:12px 0;max-width:100%}table{border-collapse:collapse;text-align:right;width:100%;font-size:14px}
th,td{border-bottom:1px solid #dce5e6;padding:9px 12px;white-space:nowrap}th{background:#edf3f3;font-size:13px}th:first-child,td:first-child{text-align:left}
details{padding:14px;margin-bottom:4px}summary{cursor:pointer;color:#086b64;font-weight:670}details[open] summary{margin-bottom:12px}
select{border:1px solid #83a6aa;padding:8px 10px;border-radius:5px;color:#153442;font:inherit;background:#fff}
.controls{display:flex;flex-wrap:wrap;gap:15px;margin:12px 0}label{font-size:14px;font-weight:600}label select{display:block;margin-top:5px}
#live{background:#eff8f6;border-radius:9px;padding:17px;margin:10px 0}#live .bar{grid-template-columns:155px 1fr 120px}
figure{margin:0;min-width:0}svg{width:100%;display:block;max-height:168px}footer{padding:5px 0 30px}
@media(max-width:760px){.trio,.cols{grid-template-columns:1fr;gap:0}main,header>div{padding:14px}article,section{padding:14px;margin-bottom:12px}
h2{font-size:22px}.bar,#live .bar{grid-template-columns:100px 1fr 85px;gap:4px;font-size:12px}.bar b{font-size:12px}#live{padding:11px}
nav{gap:10px}select{max-width:100%}.controls{gap:9px}figure{margin:10px 0}}
@media print{body{font-size:10pt;background:white}header{color:black;background:white}header small,header p{color:#244c64}nav,.controls{display:none}.scroll{overflow:visible}
td,th{font-size:9pt;padding:4px}article,table,#live{break-inside:avoid}}"""


def review(root):
    def get(f):
        return json.loads((root/(f+".json")).read_text())
    p,t,q,s,d,v,g=[get(n) for n in ("primary","context","queue","sleep","dependence","movement","graphs/spec")]
    for entry in (p,t,q,s,d,v,g):
        require(entry["clinical_output"]=="abstain","wrong scope")
    require(p["chosen"]=="boost" and not p["point_targets_met"] and p["model"]==hashed(root/"record/lock.json"),"new result requires review")
    history=get("temporal/lock")["history"]
    names={"old":"05 interval rule","boost":"Boosted trees","linear":"Logistic","tail":"Upper 5% mean","max":"Maximum"}
    all_gates=dict(old=p["old"],**p["methods"])
    current=p["methods"][p["chosen"]]
    h=f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
    <title>MindGuard 06 · EEG research review</title><style>{STYLE}</style></head>
    <body><header><div><small>MINDGUARD &nbsp; / &nbsp; EEG RESEARCH 06 &nbsp; · &nbsp; 27 DEC 2026</small>
    <h1>What would fewer EEG flags cost?</h1>
    <p>The selected whole-record filter lost 443 of 477 previously detected marked windows. We rejected it and kept clinical inference disabled.</p></div></header>
    <main><nav><a href="#burden">File review</a><a href="#queue">Time budget</a><a href="#timing">Timing</a><a href="#emg">Muscle activity</a><a href="#device">Headsets</a><a href="#audit">Evidence</a></nav>
    <section class="warn"><b>Awake paralysis remains untested</b><br>No new public EEG met the requirements for verified effective blockade and timed positive communication. There is no estimate of false reassurance. None of these models can establish unconsciousness, rule out awareness or guide treatment.</section>
    <div class="trio"><article><b>Normal files flagged</b><strong class="big">{frac(current['files']['normal'])}</strong><small>Previously 90 / 93 · 7 more files ineligible</small></article>
    <article><b>Previous detections kept</b><strong class="big">{frac(current['time']['any']['retained'])}</strong><small>7.1% of the earlier hits · target ≥80%</small></article>
    <article><b>People still represented</b><strong class="big">{frac(current['time']['any']['retained_people'])}</strong><small>People with at least one correctly flagged mark</small></article></div>
    <section id="burden"><h2>Fewer flags also hid abnormal intervals</h2><p>Selection used a separate development group. We fixed the normal-record cut before assessing 100 new normal files and 24 previously studied abnormal files. All four approaches missed the retention targets.</p>"""
    h+=table(["Review method","Normal flagged","Abnormal flagged","Marked windows found","People with a hit"],[
        [names[k]+(" · selected" if k==p["chosen"] else ""),frac(v0["files"]["normal"]),frac(v0["files"]["abnormal"]),
         frac(v0["time"]["any"]["clean_capture"]),frac(v0["time"]["any"]["record_capture"])]
        for k in ("old","boost","linear","tail","max") for v0 in [all_gates[k]]])
    h+="""<small>The study 05 threshold is held fixed within each file. A flag anywhere in an abnormal recording can fall outside a labelled interval. Normal is a recording-level designation. No expert time labels exist inside these controls.</small>
    <details><summary>Selection, uncertainty and threshold definitions</summary><p>The selected score had the highest selection average precision. The threshold was set using 55 eligible normal calibration files. It leaves 4.3% of eligible normal assessment files flagged (exact 95% interval 1.2–10.6%). Clinical output is withheld for every file. A file below the threshold cannot be called normal.</p>"""
    h+=table(["Method","Selection AP","Assessment AUROC","AP","Brier","Calibration error"],
        [[names[k],f'{p["selection"][k]:.3f}',*[f'{r0[n]:.3f}' for n in ("auroc","ap","brier","ece")]]
         for k in ("boost","linear","tail","max") for r0 in [p["methods"][k]["pooled"]]])
    h+="""<p>AP means average precision. Scores describe the original file designation in an enriched sample. The highest assessment AP belongs to another candidate. Choosing it now would reuse the test set.</p></details></section>
    <section id="queue"><h2>Rank time within every recording</h2><p>This exploratory option keeps every file in view. It ranks all usable windows before looking at the marks. Adjust the time budget to compare how many people and how many marked intervals are represented.</p>
    <div class="controls"><label>Target<select id="target"><option value="any">Any eligible mark</option><option value="sharp">Sharp or spike family</option><option value="delta">Delta slowing</option></select></label>
    <label>Ranker<select id="ranker"><option value="cnn">Temporal CNN</option><option value="previous">Study 05</option></select></label>
    <label>Review budget<select id="budget"><option value="1">Top 1%</option><option value="2">Top 2%</option><option value="5" selected>Top 5%</option><option value="10">Top 10%</option></select></label></div>
    <div id="live" aria-live="polite"><b id="duration">26.0 minutes across all 24 abnormal files</b>
    <div class="bar"><span>People with a hit</span><div><i class="teal" id="people" style="width:93.75%"></i></div><b id="peopleN">15 / 16</b></div>
    <div class="bar"><span>Marks by window</span><div><i class="rust" id="windows" style="width:16.9%"></i></div><b id="windowsN">249 / 1,473</b></div>
    <div class="bar"><span>Annotation rows</span><div><i class="grey" id="rows" style="width:20.2%"></i></div><b id="rowsN">245 / 1,210</b></div>
    <span id="missed">1,224 positive windows missed.</span></div>
    <small>Figures here cover only the 24 reused abnormal files. Each clean two-second window is counted once. Budgets round up per file. Minutes are EEG duration, excluding reading time. One window may cover several annotation rows. Only 16 people contributed any clean positive windows. The queue cannot exclude disease.</small>
    <details><summary>Fixed comparison for the any-mark task</summary>"""
    h+=table(["Time per file","Study 05 hits","CNN hits","CNN people","CNN duration"],[
        [k+"%",frac(q["results"]["any"]["previous"][k]["captured"]),frac(row["captured"]),frac(row["people"]),f'{row["seconds"]/60:.1f} min']
        for k in ["1","2","5","10"] for row in [q["results"]["any"]["cnn"][k]]])
    h+="""</details></section><section id="timing"><h2>Five-window temporal model</h2><p>A small convolutional network used the centre window plus up to four neighbours. Its mean ranking performance for sharp or spike marks was almost unchanged. The possible improvement for delta slowing was uncertain.</p>"""
    h+=table(["Reference","Mixed cases","05 AP","CNN AP","Paired AP change (95%)","CNN normal files flagged"],[
      [label,a["macro"]["ap"]["people"],f'{a["previous"]["ap"]["mean"]:.3f}',f'{a["macro"]["ap"]["mean"]:.3f}',
       f'{c["mean"]:+.3f} ({c["ci"][0]:+.3f} to {c["ci"][1]:+.3f})',str(a["normal_flagged"])+" / 93"]
      for k,label in [("any","Any mark"),("sharp","Sharp or spike"),("delta","Delta")]
      for a in [t["tasks"][k]] for c in [a["change"]["ap"]]])
    h+="""<small>Within-person AP requires both marked and unmarked time. Flags use separate calibration cuts, without the rejected record filter. Header clocks disagreed with the CSV times. No exact spike-onset or prospective delay claim.</small>
    <details><summary>Training curves and localisation limits</summary><p>The gold line marks the best selection checkpoint at epoch 11. The network has 10,235 trainable parameters. The scales differ between plots.</p><div class="cols">"""
    for label,key,col in (("Weighted training loss","loss","#b74e29"),("Mean selection AP","mean_ap","#00796e")):
        values=[v0[key] for v0 in history]
        h+=f"<figure><b>{label}</b>{curve(values,col)}<figcaption>{values[0]:.3f} to {values[-1]:.3f} in 12 epochs</figcaption></figure>"
    h+="""</div><p>Only 13 sparse-tag windows were eligible. At the 5% budget, the CNN selected five and the earlier lead ranker matched only one of those. Sparse tags cannot establish focal pathology.</p></details></section>
    <section id="emg"><h2>When chin muscle activity was lower</h2><p>In expert-scored wake, the EEG-only models missed more wake epochs in the lower chin-activity quartile. This compares concurrent chin measurements within the same night. It cannot establish causation or reproduce paralysis.</p>
    <div class="cols"><article><h3>Wider band · wake labelled sleep</h3>"""
    a=d["models"]["wide"]["fixed"]["chin"]
    h+=bar("Low EMG",a["low_misses"],a["low"],"rust")+bar("High EMG",a["high_misses"],a["high"],"grey")
    h+="""</article><article><h3>After training penalty · wake labelled sleep</h3>"""
    a=d["models"]["penalised"]["fixed"]["chin"]
    h+=bar("Low EMG",a["low_misses"],a["low"],"rust")+bar("High EMG",a["high_misses"],a["high"],"grey")
    h+="""</article></div><p><b>Only three nights had sufficient paired data.</b> One supplied 145 of 187 low-activity epochs. The penalty reduced the score difference but increased overall wake misses. Five separate nights supplied the full sleep-stage assessment.</p>"""
    h+=table(["EEG model","Wake called sleep","Sleep called wake","Wake sensitivity","Specificity","AUROC"],
      [[title,f'{m["cm"][1][0]} / 1,001',f'{m["cm"][0][1]} / 3,056',pct(m["sensitivity"]),pct(m["specificity"]),f'{m["auroc"]:.3f}']
       for k,title in [("wide","0.5 to <30 Hz"),("narrow","0.5 to <16 Hz"),("penalised","Wider band + penalty")] for m in [d["models"][k]["pooled"]]])
    h+="""<small>Fixed 0.5 cut. F4-M1 and O2-M1 only. Reference requires agreement of at least 9 of 12 manual scorers on the exact stage. The original scoring process also used non-EEG signals. The penalty experiment reused this assessment group.</small></section>
    <section id="device"><h2>Movement flags on the two headsets</h2><p>Device-specific calibration reduced resting flags on Muse 2. It also missed more jaw-clench cues. The blink-control model additionally used blink sessions as negative examples.</p>"""
    h+=table(["Device","Model","Rest flagged","Jaw cue found","Blink cue flagged","Jaw AUROC"],
        [[dev,label,f'{a["cm"][0][1]} / {sum(a["cm"][0])}',f'{a["cm"][1][1]} / {sum(a["cm"][1])}',f'{b["cm"][1][1]} / {sum(b["cm"][1])}',f'{a["auroc"]:.3f}']
         for dev in ("Muse2","DSI") for key,label in [("previous","05 DSI only"),("clench","Both devices"),("blink_control","Blink control")]
         for e in [v["methods"][key]] for a,b in [(e[dev+"_BT"]["pooled"],e[dev+"_EB"]["pooled"])]])
    h+="""<small>Ten DSI and nine Muse 2 participants in the reused evaluation. Jaw and blink cues mark instructions. No EMG recording verifies compliance in this dataset. Sensors and sessions differ.</small></section>
    <section id="audit"><h2>What was eligible?</h2><p>Normal records from earlier studies were excluded. Of 801 unused NMT controls, 531 remain unopened. We rejected unsupported sampling rates and files with too little clean signal without replacing them.</p>"""
    h+=table(["Split","Normal eligible","Annotated eligible","Normal rate failures","Normal quality failures"],[
        [label,f'{z["accepted"]} / {z["assigned"]}',f'{u["accepted"]} / {u["assigned"]}',z["reasons"].get("unsupported sampling rate",0),z["reasons"].get("insufficient clean epochs",0)]
        for k,label in [("fit","Fit"),("selection","Selection"),("calibration","Calibration"),("test","Assessment")]
        for z,u in [(p["coverage"][k]["normal"],p["coverage"][k]["abnormal"])]])
    h+="""<p>In the five assessment nights, 891 of 5,126 epochs had no sufficient stage consensus. A further 178 failed EEG quality checks. Of 4,057 eligible epochs, 3,362 had measured chin activity that passed the quality screen.</p>
    <p>Ten ONNX projections were checked against PyTorch and native scores. No tested threshold changed. Numerical agreement cannot validate the underlying decisions.</p></section>
    <footer>MindGuard · Public EEG research. NMT-Events 1.0, Alvarez-Estevez PSG-IPA 1.0.0 and Ahn &amp; Lee NEMAR nm001677. See sources.csv in the research package for attribution and transformations. Aggregate results only. No network connection or waveform upload.</footer></main>"""
    h+="""<script>
    const Q=__DATA__,by=id=>document.getElementById(id);
    function draw(){
      const d=Q[by("target").value][by("ranker").value][by("budget").value];
      by("duration").textContent=(d.seconds/60).toFixed(1)+" minutes across all 24 abnormal files";
      for(const [k,v] of [["people",d.people],["windows",d.captured],["rows",d.annotation_rows]]){
        by(k).style.width=100*v.count/v.n+"%";
        by(k+"N").textContent=v.count.toLocaleString("en-GB")+" / "+v.n.toLocaleString("en-GB")
      }
      by("missed").textContent=(d.captured.n-d.captured.count).toLocaleString("en-GB")+" positive windows missed."
    }
    for(const key of ["target","ranker","budget"])by(key).addEventListener("change",draw);draw()
    </script></body></html>""".replace("__DATA__",json.dumps(q["results"],allow_nan=False,separators=(",",":")))
    dest=root/"MindGuard-EEG-Review-06.html"
    dest.write_text(h)
    return dest


if __name__=="__main__":
    os.umask(0o077)
    review(private(sys.argv[1]))
