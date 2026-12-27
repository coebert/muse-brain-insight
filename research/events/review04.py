"""Portable study overview from aggregate summaries. No resources, scripts or tracking."""
from html import escape

CSS="""*{box-sizing:border-box}body{margin:0;background:#eff4f5;color:#183843;font:16px/1.55 system-ui,sans-serif}
main{width:min(1050px,94%);margin:auto;padding:3em 0}header,article{background:#fff;border-radius:14px;padding:clamp(16px,3vw,32px);margin-bottom:16px}
header{background:#123743;color:#f5fbfc}small,.key{font-size:13px;font-weight:650;letter-spacing:.08em}header small{color:#abded7}
h1,h2,h3{line-height:1.22;margin:.5em 0}h1{font-size:clamp(27px,4.3vw,44px);letter-spacing:-.035em}
h2{font-size:clamp(21px,3vw,30px)}h3{font-size:18px;margin-top:1.3em}p{max-width:82ch;margin:.7em 0}
.key{color:#00776e}aside{border-left:4px solid #cc7d26;background:#fff2dd;padding:14px;margin:1em 0;color:#523813}
.tiles{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:1.2em 0 0}
.tiles div{padding:15px;background:#215260;border-radius:9px}
.tiles b{display:block;font-size:28px;line-height:1.15;margin-bottom:6px}.roll{overflow:auto}
table{width:100%;border-collapse:collapse;white-space:nowrap;font-size:15px;font-variant-numeric:tabular-nums}
td,th{padding:10px;text-align:right;border-bottom:1px solid #dce5e9}td:first-child,th:first-child{text-align:left}
th{background:#edf4f5;color:#2b5664;font-size:13px}details{margin-top:16px}summary{cursor:pointer;color:#006a61;font-weight:650;padding:.6em 0}
summary:hover,summary:focus{text-decoration:underline}.meter{display:grid;grid-template-columns:160px 1fr 80px;gap:12px;align-items:center;margin:7px 0}
.track{background:#e9eeee;height:16px;border-radius:3px;overflow:hidden}.track i{display:block;height:100%;background:#007e72}
b{font-variant-numeric:tabular-nums}.muted,footer{color:#466470;font-size:14px}svg{width:100%;height:auto}
@media(max-width:650px){main{padding:1em 0}.tiles{grid-template-columns:1fr}.meter{grid-template-columns:94px 1fr 61px;font-size:14px}.tiles b{display:inline;font-size:20px;margin-right:10px}}
@media print{body{background:white}main{width:100%}article{border-top:1px solid #aac0c3}details>*{display:block}table{font-size:12px}}"""


def table(head,rows):
    return '<div class="roll" tabindex="0"><table><thead><tr>'+"".join("<th>"+escape(str(c))+"</th>" for c in head)+'</tr></thead><tbody>'+"".join(
        "<tr>"+"".join("<td>"+escape(str(c))+"</td>" for c in row)+"</tr>" for row in rows)+"</tbody></table></div>"


def pct(x):
    return "—" if x is None else f"{100*x:.1f}%"


def f3(x):
    return "—" if x is None else f"{x:.3f}"


def meter(label,v,den,color="#007e72"):
    return f'<div class="meter"><span>{escape(label)}</span><div class="track"><i style="width:{100*v/den:.1f}%;background:{color}"></i></div><b>{v} / {den}</b></div>'


def curve(values,name):
    lo,hi=min(values),max(values)
    path=" ".join(f"{i*500/(len(values)-1):.1f},{70-65*(v-lo)/max(hi-lo,1e-10):.1f}" for i,v in enumerate(values))
    return f'<p>{name} · {values[0]:.3f} → {values[-1]:.3f}</p><svg role="img" aria-label="{name} training loss" viewBox="-4 0 508 78"><polyline fill="none" stroke-width="3" stroke="#007c70" points="{path}"/></svg>'


def render(a,b,d,g,m,n):
    full=a["subsets"]["all"]
    prev=full["models"]["history03"]["original"]
    now=full["models"][a["chosen"]]["primary"]
    html=f"""<!doctype html><html lang="en-GB"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';base-uri 'none';form-action 'none'">
<title>MindGuard · EEG studies 04</title><style>{CSS}</style><main>
<header><small>MINDGUARD &nbsp; / &nbsp; EEG RESEARCH 04 &nbsp; / &nbsp; 27 DEC 2026</small>
<h1>What changed on longer recordings?</h1>
<p>Research only. No clinical alerts, diagnosis, dosing or assessment of consciousness. Awake paralysis remains untested.</p>
<div class="tiles"><div><b>{now['hours']:.1f} h</b>Seizure study · five people</div>
<div><b>{now['hits']} / {now['events']}</b>Seizures detected</div>
<div><b>{b['sample']['accounting']['records']}</b>Routine EEG test records</div></div></header>
<article><span class="key">01 &nbsp; SEIZURE DETECTION · CHB-MIT</span>
<h2>One more event detected, eleven more false starts</h2>
<p>The selected model failed the improvement criterion. The same five participants contributed both sets of test files. Additional files provide longer observation within those participants.</p>"""
    for name,title in (("previous","Original 14 files"),("additional","96 additional files"),("all","All eligible files")):
        v=a["subsets"][name]["models"]
        r,s=v["history03"]["original"],v["boost"]["primary"]
        html+=f"<h3>{title}</h3>"+meter("Previous",r["hits"],r["events"],"#497286")+meter("Selected",s["hits"],s["events"])
        html+=f'<p class="muted">False starts rose from {r["false_starts"]} to {s["false_starts"]} in {r["background_hours"]:.2f} hours of background.</p>'
    html+="<h3>How did the cut-off change detection?</h3>"
    rows=[]
    for key,label,rule in [("history03","Previous history","original"),("boost","Selected booster","primary"),
                           ("boost","Stricter booster","strict"),("temporal","Temporal network","primary"),
                           ("pretrained","Pretrained network","primary"),("blend","Combined scores","primary")]:
        v=full["models"][key][rule]
        if v:
            rows.append([label,f3(v["threshold"]),f'{v["hits"]} / {v["events"]}',pct(v["sensitivity"]),
                         v["false_starts"],f3(v["false_per_hour"]),str(v["median_delay_detected_s"])+" s"])
    html+=table(["Model","Cut","Detected","Sensitivity","False starts","Per hour","Delay¹"],rows)
    html+='<p class="muted">¹ Median delay among detected events. The stricter rule and alternative models are comparisons. Selection preceded testing. Rates refer to recorded background time.</p>'
    html+=f"""<aside>Participant resampling gives a wide sensitivity interval of {pct(now['sensitivity_ci'][0])} to {pct(now['sensitivity_ci'][1])}.
    The two-window rule missed {d['misses']['isolated']} events with only isolated qualifying scores. In {d['misses']['never_above']} others no eligible score crossed the threshold. Rejected periods can contribute to misses.</aside>
    <details><summary>Signal quality and sensitivity to feature changes</summary>
    <p>Quality checks removed {full['sample']['poor_labelled']:,} of {full['sample']['windows']:,} windows. With an additional confidence and feature-shift screen, {pct(full['screen']['total_with_qc'])} were withheld overall and {full['screen']['after']['hits']} events were detected.</p>"""
    html+=table(["Features set to fitting means","Hits","False starts"],[[label,d["occlusions"][k]["hits"],d["occlusions"][k]["false_starts"]] for k,label in
        (("amplitude_and_shape","Amplitude and shape"),("beta_fractions","Higher band fractions"),("alpha_delta","Alpha and delta features"))])
    html+="<p>These interventions can produce implausible combinations of features. They cannot simulate paralysis or separate brain and muscle activity.</p></details>"
    html+='<details><summary>Selection and training curves</summary>'
    html+=table(["Model","Selection AP","Test AP","Test AUROC"],[[k,f3(v),f3(full["models"][k]["ap"]),f3(full["models"][k]["auroc"])] for k,v in m["selection_ap"].items()])
    html+='<p class="muted">Average precision (AP) depends on event prevalence. Loss curves use independent scales and measure optimisation only.</p>'
    for k,v in m["curves"].items():
        for phase,values in v.items():
            if values:
                html+=curve(values,k.capitalize()+" · "+phase)
    html+="</details></article>"
    html+='<article><span class="key">02 &nbsp; ROUTINE EEG · NMT-EVENTS</span><h2>Whole records and annotated intervals</h2>'
    html+="<p>Each record has a neurologist-assigned reference. The second analysis uses elapsed time from the annotation file and is conditional on correct alignment. Absolute EEG amplitude was excluded.</p>"
    if "chosen" in b["results"]["marked"]:
        strict=b["results"]["marked"]
        observed=strict[strict["chosen"]]["cm"][1]
        html+=f'<aside><b>Strict timing check</b><br>The detector found {observed[1]} of {sum(observed)} marked two-second windows at the 0.5 cut. Too few participants qualified to train the strict waveform comparison. The two interval analyses below use the supplementary timestamp bounds.</aside>'
    for key,label,negative,positive in (("record","Whole-record classification","Normal","Abnormal"),
          ("bounded_marked","Annotated versus unmarked time","Unmarked","Annotated"),
          ("bounded_shape","Waveform type within annotated time","Delta waves","Spike / sharp")):
        out=b["results"][key]
        html+=f"<h3>{label}</h3>"
        if "withheld" in out:
            html+="<p>Withheld due to insufficient participant support.</p>"
            continue
        value=out[out["chosen"]]
        ci=out["cluster_ci"].get("auroc")
        html+=f'<p>{b["sample"][key]["people"]} participants · {out["chosen"]} · {value["n"]:,} observations · AUROC <b>{f3(value["auroc"])}</b>'
        if ci:
            html+=f' (95% interval {f3(ci[0])}–{f3(ci[1])})'
        html+='</p>'
        html+=table(["Reference ↓ / prediction →",negative,positive],[[negative,*value["cm"][0]],[positive,*value["cm"][1]]])
        html+=f'<p class="muted">Sensitivity {pct(value["sensitivity"])} · specificity {pct(value["specificity"])} · average precision {f3(value["ap"])} · Brier {f3(value["brier"])} · uncertainty screen withholds {pct(out["screen"]["fraction"])}.</p>'
        if "rotated_labels" in out:
            html+=f'<p>Rotating labels within each recording still gave AUROC {f3(out["rotated_labels"]["auroc"])}. This suggests that differences between participants may inflate the pooled result. Mean within-record AUROC before rotation was {f3(out["within_record"]["mean_auroc"])}.</p>'
        if key=="bounded_shape":
            html+=f'<p>This measures classification once the interval is supplied. Both types occurred in {out["within_record"]["people"]} test records. Mean AUROC within those records was {f3(out["within_record"]["mean_auroc"])}.</p>'
    html+='<aside>Eligibility depended on the recording format. Short fractional timestamps were bounded under two interpretations. Unknown and conflicting annotations were excluded. No diagnosis, seizure count or clinical assurance follows from these results.</aside>'
    html+='<details><summary>Data coverage by analysis</summary>'
    rows=[]
    for name,info in [*n["samples"].items(),("test",b["sample"])]:
        q=info["accounting"]
        rows.append([name,q["records"],q["abnormal"],q["usable"],q["windows"],info.get("bounded_marked",{}).get("people",0)])
    html+=table(["Group","Accepted","Abnormal","Usable windows","All windows","Interval subjects"],rows)
    html+='<p>Only the marked cohorts with eligible recorded intervals contribute to interval classification. No training label was inferred from a diagnosis.</p></details></article>'
    html+=f"""<footer>Models remain offline. PyTorch and ONNX agreed at the selected threshold on {g['n']:,} eligible inputs. Numeric agreement cannot establish clinical performance.
    Derived research summaries from Guttag, CHB-MIT via PhysioNet (10.13026/C2K01R, ODC-By 1.0) and Alqarni et al., NMT-Events (10.5281/zenodo.21630052, CC BY 4.0). No source author endorsement.</footer></main></html>"""
    return html
