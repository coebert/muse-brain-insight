"""Build a self-contained aggregate-only review from the locked study outputs."""
import json
from pathlib import Path
import os
import sys
from acquire05 import private,hashed
from fit05 import frozen,TASKS
from stress05 import models


def number(x):
    return f"{x:.3f}"


def pc(x):
    return f"{100*x:.1f}%"


def rng(x,percent=False):
    fmt=pc if percent else number
    return fmt(x["mean"])+" <small>("+"–".join(map(fmt,x["ci"]))+")</small>"


def table(columns,rows):
    return ('<div class="scroll"><table><thead><tr>'+"".join(f"<th>{h}</th>" for h in columns)
            +'</tr></thead><tbody>'+''.join('<tr>'+''.join(f"<td>{v}</td>" for v in row)+'</tr>' for row in rows)
            +'</tbody></table></div>')


def bars(data):
    return "".join(f'<div class="bar"><span>{label}</span><div><i style="width:{100*value:.3f}%;background:{color}"></i></div><strong>{pc(value)}</strong></div>'
        for label,value,color in data)


def grid(cm):
    a,b=cm[0]
    c,d=cm[1]
    return f"""<div class="matrix"><span></span><small>Below cut</small><small>Review</small>
    <small>Unmarked</small><strong>{a:,}</strong><strong class="err">{b:,}</strong>
    <small>Marked</small><strong class="err">{c:,}</strong><strong>{d:,}</strong></div>"""


STYLE="""*{box-sizing:border-box}body{background:#f3f5f5;color:#163645;margin:0;font:16px/1.55 system-ui,sans-serif;font-variant-numeric:tabular-nums}
main,header>div{max-width:1070px;margin:auto;padding:22px 24px}header{background:#102f40;color:white;border-bottom:4px solid #0fa79b}
header p{color:#dceceb}h1{font-size:clamp(30px,5vw,47px);letter-spacing:-1.7px;line-height:1.1;margin:.55em 0 .3em}
h2,h3,p{margin:8px 0 12px}h2{font-size:24px;letter-spacing:-.55px}h3{font-size:17px}header small{letter-spacing:1px;color:#9eddd9}
nav{display:flex;gap:12px;flex-wrap:wrap;margin:0 0 18px}a{color:#006961}nav a{font-weight:650;font-size:14px;padding:4px 0}
section,article,details{background:white;border:1px solid #d9e2e2;border-radius:12px;padding:20px;margin:0 0 16px;min-width:0}
.cards,.cols{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}.cols{grid-template-columns:1fr 1fr}
.big{font-size:34px;line-height:1.25;letter-spacing:-1px;display:block;color:#007367}article b,summary{font-weight:680}
small,footer{font-size:13px;color:#486170}footer{padding:8px 4px 25px}.warn,.err{background:#fff1e5!important;color:#974016!important}
.warn{border-left:4px solid #c96134}.scroll{overflow-x:auto;margin:10px 0;max-width:100%}table{border-collapse:collapse;width:100%;font-size:14px;text-align:right}
th,td{border-bottom:1px solid #e1e9e9;padding:9px 11px;white-space:nowrap}th{background:#eef4f4;color:#405b66;font-size:13px}
td:first-child,th:first-child{text-align:left}summary{cursor:pointer;color:#006d66}details[open] summary{margin-bottom:14px}
details{padding:15px}section details{margin-top:14px;margin-bottom:0}.bar{display:grid;grid-template-columns:minmax(120px,1fr) 2fr 64px;gap:8px;align-items:center;margin:10px 0;font-size:14px}.bar>div{background:#edf1f3;border-radius:4px}
i{display:block;height:14px;border-radius:3px}.bar strong{text-align:right}.matrix{display:grid;grid-template-columns:90px 1fr 1fr;gap:4px;text-align:center;align-items:center}.matrix strong{padding:9px;background:#e1f5ef;color:#005d56}
@media(max-width:740px){.cols,.cards{grid-template-columns:1fr;gap:0}header>div,main{padding:14px}section,article{padding:14px}article{margin-bottom:9px}.big{font-size:27px}h2{font-size:21px}.bar{grid-template-columns:106px 1fr 54px;gap:4px;font-size:13px}}
@media print{body{font-size:11pt}nav{display:none}article,table{break-inside:avoid}.scroll{overflow:visible}th,td{font-size:9pt;padding:4px}header{color:black;background:white}header p,header small{color:black}}"""


def review(root):
    base=frozen(root)
    models(root)
    def read(p):
        return json.loads((root/(p+".json")).read_text())
    r,s,d,transfer,rate=map(read,["results","stress","diagnostics","transfer","rate"])
    if r["model"]!=hashed(root/"model/lock.json") or r["data"]!=hashed(root/"assessment.json"):
        raise ValueError("mismatched study")
    t=r["time"]
    q=t["any"]
    headings={"any":"Any eligible mark","sharp":"Spike or sharp wave","delta":"Delta slowing"}
    h=f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
    <title>MindGuard 05 · EEG research review</title><style>{STYLE}</style></head><body>
    <header><div><small>MINDGUARD &nbsp; / &nbsp; RESEARCH 05 &nbsp; · &nbsp; 27 DEC 2026</small>
    <h1>Finding marked EEG intervals</h1><p>Ranking improved within recordings. Frequent flags in normal recordings and weak spatial evidence prevent clinical use.</p></div></header>
    <main><nav><a href="#timing">Timing</a><a href="#normal">Normal controls</a><a href="#space">Electrodes</a>
    <a href="#devices">Movement</a><a href="#ages">Age groups</a><a href="#methods">Methods</a></nav>
    <section class="warn"><b>Awake paralysis remains untested</b><br>No new public recording qualified with a timed positive response and verified effective blockade.
    False reassurance remains unmeasured. Clinical output is withheld for every recording. No dosing, diagnosis or awareness conclusions.</section>
    <div class="cards"><article><b>Within-person average precision</b><strong class="big">{number(q['new']['macro']['ap']['mean'])}</strong>
    <small>Previously {number(q['old']['macro']['ap']['mean'])} · 16 mixed recordings</small></article>
    <article><b>Marked windows missed</b><strong class="big">{q['new']['review']['cm'][1][0]} / {q['support']['positive']:,}</strong>
    <small>Any-mark review cut · internal comparison</small></article>
    <article><b>Normal records flagged</b><strong class="big">{r['negative']['any']['any_review']} / {r['new_normal']['records']}</strong>
    <small>At least one review flag · new controls</small></article></div>
    <section id="timing"><h2>How well did the models rank time?</h2>
    <p>Study 04 and 05 used identical eligible windows from 20 of 24 previously assessed NMT recordings. The comparison within each person needs both marked and unmarked windows. Each person contributes equally.</p>"""
    h+=table(["Reference","People","04 AP","05 AP (95% CI)","04 AUROC","05 AUROC","Recall at 5%"],
             [[headings[k],t[k]["support"]["mixed"],number(t[k]["old"]["macro"]["ap"]["mean"]),
             rng(t[k]["new"]["macro"]["ap"]),number(t[k]["old"]["macro"]["auc"]["mean"]),
             number(t[k]["new"]["macro"]["auc"]["mean"]),pc(t[k]["new"]["macro"]["recall5"]["mean"])] for k in TASKS])
    h+="""<small>AP is average precision. The study 04 comparator scores any eligible mark, including for the two family-specific contrasts.
    Recall at 5% measures the fraction of positive windows found in the highest-scoring 5% of each eligible sequence. It differs from a fixed threshold.</small>"""
    h+='<div class="cols" style="margin-top:16px">'
    for key,title in (("old","04 · Any-mark review"),("new","05 · Any-mark review")):
        z=q[key]["review"]
        h+=f'<article><b>{title}</b>{grid(z["cm"])}<small>Cut {number(z["cut"])} · Sensitivity {pc(z["sensitivity"])} · Specificity {pc(z["specificity"])}</small></article>'
    h+="</div><p>Each review cut was set at the participant-weighted 95th percentile of unmarked calibration windows. The higher capture rate came with more flagged unmarked windows. Unmarked time may contain unannotated abnormalities.</p>"
    for k in TASKS:
        x=t[k]["new"]
        a=x["pooled"]
        w=d["warnings"][k]
        z=t[k]["rows"]
        h+=f"""<details><summary>{headings[k]} · errors and calibration</summary>
        <p>{t[k]['support']['positive']:,} positive windows out of {a['n']:,}. Pooled AUROC {number(a['auroc'])}, AP {number(a['ap'])}, Brier score {number(a['brier'])} and ten-bin calibration error {number(a['ece'])}.</p>
        <div class="cols"><article><b>Review cut {number(x['review']['cut'])}</b>{grid(x['review']['cm'])}</article>
        <article><b>Fixed cut 0.5</b>{grid(a['cm'])}</article></div>
        <p>The review rule captured {z['reviewed']} of {z['usable']} usable annotation rows. {z['family_rows_on_contributing_files']} matching rows were present on contributing files. One decision may cover multiple rows. These counts cannot measure spike onset accuracy.</p>
        <p>After excluding unusual features and scores within 0.05 of the cut, {w['missed_positive_without_warning']} positive windows were still missed without a warning. Half-rotated labels retained pooled AUROC {number(x['control']['half_pooled'])}. The median within-person AUROC after random rotations was {number(x['control']['null_within'][1])}.</p></details>"""
    h+="""</section><section id="normal"><h2>Normal recordings exposed a high review burden</h2><p>Of 48 previously unused same-source normal controls, 45 passed the original 200 Hz eligibility requirements. The bars show the share with at least one flag.</p>"""
    h+=bars([(name,r["negative"][key]["any_review"]/45,color) for name,key,color in
             [("04 any mark","old","#698197"),("05 any mark","any","#b6522e"),("05 sharp","sharp","#b6522e"),("05 delta","delta","#b6522e")]])
    h+=f"""<p>The mean share of windows flagged per normal recording was {pc(r['negative']['any']['review_fraction']['mean'])} for study 05 and {pc(r['negative']['old']['review_fraction']['mean'])} for study 04. The threshold was fitted to unmarked time in abnormal files.</p>
    <p>Two 100 Hz recordings were assessed separately. After resampling, {rate['alerts']['any']['windows']} of {rate['clean']:,} quality-passing windows were flagged. One further recording failed quality checks. File-level labels cannot verify individual false positives.</p></section>
    <section id="space"><h2>Electrode location remains uncertain</h2><p>Only {r['sparse']['any']['windows']} windows in three people had consistent tags for one to four electrodes.
    The top-ranked electrode matched {r['sparse']['any']['top1']} times. Only {r['sparse']['any']['both']} passed both the any-mark review and the electrode check.
    The two sparse spike or sharp windows came from one person. Neither was localised correctly.</p>"""
    h+=table(["Development checks","People","Windows","Top lead","Simple rule"],[[headings[t],v["ranker"]["people"],v["windows"],rng(v["ranker"],True),pc(v["baseline"]["mean"])]
        for t,v in (("any",d["spatial"]["all"]),("sharp",d["spatial"]["sharp"]),("delta",d["spatial"]["delta"]))])
    h+="<small>Supplementary leave-one-person-out ranking among development participants only. Simple rules use the annotated family. All 19 electrodes versus a few describes tagging practice. It cannot establish focal or generalised pathology.</small></section>"
    tasks=s["tasks"]
    h+='<section id="devices"><h2>Movement sensitivity across headsets</h2><p>A two-lead logistic model learned cued jaw clenching versus matched rest on the DSI-24. The same frozen model was tested on Muse 2 and on blink tasks.</p>'
    h+=table(["Held-out task","People","Rest flagged","Cue flagged","Pooled AUROC"],[
        [title,v["support"]["people"],pc(1-v["pooled"]["specificity"]),pc(v["pooled"]["sensitivity"]),number(v["pooled"]["auroc"])]
        for title,v in [(title,tasks[k]) for title,k in [("DSI jaw","DSI_BT"),("Muse jaw","Muse2_BT"),("DSI blink","DSI_EB"),("Muse blink","Muse2_EB")]]])
    a=d["paired"]["results"]
    h+=f"""<p>In nine people with both devices and matching cue numbers, the average difference in resting flags was {100*a['difference_rest']['mean']:.1f} percentage points. Sessions and lead positions differed. These are cues, without independent muscle recordings.</p>
    <details><summary>What changed after removing frequencies of 30 Hz and above?</summary>"""
    h+=bars([(title,a[k]["mean"],color) for title,k,color in [("DSI jaw","DSI_native_cue","#007c72"),("After removal","DSI_below30_cue","#778ba2"),
          ("Muse jaw","Muse2_native_cue","#007c72"),("After removal","Muse2_below30_cue","#778ba2")]])
    h+="""<small>Mean jaw-cue flag rate per person. Band removal also changes cortical signal. This experiment provides no evidence of resistance to neuromuscular blockade.</small></details></section>
    <section id="ages"><h2>Resting EEG across age bands</h2><p>The LEMON task used eyes-open and eyes-closed blocks. The new model uses relative features. We also applied the earlier EEGMMIDB model unchanged. Different inputs, quality gates and scoring units prevent direct comparisons.</p>"""
    h+=table(["Age band","05 people","05 windows","05 AUROC","03 usable runs","03 correct"],[[name,tasks[k]["support"]["people"],tasks[k]["pooled"]["n"],number(tasks[k]["pooled"]["auroc"]),
       transfer[k]["counts"]["n"],pc(transfer[k]["counts"]["accuracy"])] for name,k in [("20–35","20-35"),("60–80","60-80"),("All","all")]])
    h+="""<p>Two younger records missed the new quality requirement. The earlier model ordered all 15 usable pairs correctly but labelled 7 of 15 eyes-open runs as closed. The small groups cannot establish an age effect.</p></section>
    <section id="methods"><h2>What the experiment can establish</h2><p>Second-by-second timing depends on the release’s CSV origins. Header clocks disagree. The two-second epoch must include at least 500 ms of a mark under both allowed time interpretations. The full recording supplies robust feature centring, so prospective detection delay is unavailable.</p>
    <p>Results are conditional on quality, timing and selection. Bootstrap intervals resample people. The time and movement tasks do not estimate anaesthetic depth or seizures. No model receives brain-age scores, processed depth indices, drugs or clinical metadata.</p>"""
    h+=table(["Selection AP","Logistic","Boosted","Selected"],[[headings[k],number(base[k]["selection"]["logistic"]),number(base[k]["selection"]["boost"]),base[k]["chosen"]] for k in TASKS])
    h+="""<p>All three research graphs reproduced the numeric scores on 42,635 clean epochs with zero changed decisions at either cut. This tests software consistency only.</p>
    <p>For the private trace and spectrogram review, use the case viewer in the research branch after reproducing the study. This aggregate file contains no waveforms, participant keys or individual predictions.</p></section>
    <footer>Public EEG sources · Alqarni et al., NMT-Events 1.0 · Ahn &amp; Lee, NEMAR nm001677 · Babayan et al., LEMON nm000179 · PhysioNet EEGMMIDB via study 03. Attribution and changes are in sources.csv. Research only.</footer></main></body></html>"""
    out=root/"MindGuard-EEG-Review-05.html"
    out.write_text(h)
    return out


if __name__=="__main__":
    os.umask(0o077)
    review(private(sys.argv[1]))
