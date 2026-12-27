"""Build an aggregate report with a fixed offline data table and no file picker or network."""
from pathlib import Path
import json
import os
import sys
from read07 import require,private,hashed

HTML="""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>MindGuard 07 · EEG and chin activity</title>
<style>
*{box-sizing:border-box}body{font:16px/1.5 system-ui,sans-serif;font-variant-numeric:tabular-nums;margin:0;color:#163246;background:#f1f6f7}
main,header>div{max-width:1140px;margin:auto;padding:24px}
header{background:#113146;color:white;border-bottom:6px solid #2da897}header p{color:#d9ebef;max-width:810px}
h1{font-size:clamp(29px,4vw,44px);letter-spacing:-.033em;line-height:1.1;margin:15px 0}
h2{font-size:23px;letter-spacing:-.024em;line-height:1.25;margin:0 0 12px}h3{font-size:18px;margin:4px 0 9px}p{margin:5px 0 12px}
.eyebrow{font-size:13px;font-weight:700;letter-spacing:.09em;color:#b3e4df}
nav{display:flex;gap:18px;flex-wrap:wrap;margin:0 0 18px}a,summary{color:#00685f;font-weight:650;cursor:pointer}
section,article,details{background:white;border-radius:14px;border:1px solid #d4e1e4;padding:22px;margin:0 0 16px;min-width:0}
article{margin:0;padding:16px}.grid,.two{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin-bottom:16px}.two{grid-template-columns:repeat(2,minmax(0,1fr))}
.flag{background:#fff3e8;color:#803a20;border-left:5px solid #ad542a;padding:13px 16px}
small,footer{font-size:14px;color:#516772}.big{font-size:clamp(25px,3vw,35px);display:block;color:#046c60;font-weight:750;margin:3px 0;letter-spacing:-.03em}
input,select{font:inherit;color:#153a4f;padding:9px;border:1px solid #89a5ad;border-radius:8px;display:block;max-width:100%;background:white}
.controls{display:flex;gap:16px;flex-wrap:wrap;align-items:end;margin:15px 0}.controls label{font-weight:600;font-size:14px;max-width:100%}
.panel{background:#eef7f6;border-radius:9px;padding:16px;margin:12px 0}.tbl{max-width:100%;overflow-x:auto;margin:10px 0}
table{width:100%;border-collapse:collapse;white-space:nowrap;text-align:right;font-size:14px}th,td{padding:9px;border-bottom:1px solid #d6e4e6}th{background:#f0f6f6}th:first-child,td:first-child{text-align:left}
.bar{display:grid;grid-template-columns:95px 1fr 132px;gap:8px;align-items:center;margin:8px 0;font-size:14px}.track{height:15px;background:#e6edee;border-radius:3px;overflow:hidden}.bar b{text-align:right}
i{display:block;height:100%;background:#087b72}.low i{background:#ba592e}svg{width:100%;max-height:220px;display:block}
summary{margin-bottom:4px}details{padding:16px}figure{margin:0}footer{margin-bottom:16px}.mono{font-family:ui-monospace,monospace}
@media(max-width:760px){.grid,.two{grid-template-columns:1fr;gap:10px}main,header>div{padding:14px}section,article{padding:14px}
label,select{width:100%}nav{gap:10px;font-size:14px}.bar{grid-template-columns:75px 1fr 111px;font-size:12px}h2{font-size:21px}.controls{gap:8px}}
@media print{body{background:white;font-size:10pt}main{padding:3px}header{background:white;color:#173249}header p,.eyebrow{color:#173249}
section,article,table{break-inside:avoid}nav{display:none}th,td{padding:3px;font-size:9pt}.tbl{overflow:visible}}
</style></head>
<body><header><div><div class="eyebrow">MINDGUARD  /  RESEARCH 07  /  27 DEC 2026</div>
<h1>Does quiet muscle activity hide wake?</h1><p>Two hospitals, two scalp EEG leads and a separate chin recording.
We asked how often an unchanged EEG classifier missed epochs scored as wake by sleep staff.</p></div></header>
<main><nav><a href="#pilot">Replication</a><a href="#explore">Explore models</a><a href="#control">Training controls</a><a href="#events">Rare events</a><a href="#checks">Checks</a></nav>
<section class="flag"><b>Clinical output withheld · No eligible awake-paralysis recordings added</b><br>W is a sleep-stage label. Scorers can use muscle, eye and EEG signals. Neither low chin activity nor a sleep label establishes blockade, unresponsiveness or absence of awareness.</section>
<section id="pilot"><h2>1 · Replication with the original model</h2><p>Lowest versus highest quarters of chin activity within each night during W. For the main comparison each recording gets one vote, even when one night has much more waking time. The study 06 wide model and 0.5 cut were unchanged.</p>
<div id="comparison" class="two"></div><p id="decision"></p>
<small>The bars pool epochs. The large number averages the difference in miss rates across recordings, with a 95% bootstrap interval. “pp” means percentage points. Analyses require at least 20 usable matched W epochs per recording.</small></section>
<section id="explore"><h2>2 · Explore performance</h2>
<div class="controls"><label>Assessment cohort<select id="site"><option value="external">Boston · external</option><option value="internal">The Hague · internal</option></select></label>
<label>EEG model<select id="model"><option value="causal">07 · Temporal CNN</option><option value="reference">07 · Logistic reference</option><option value="weighted">07 · Weighted logistic</option><option value="old_wide">06 · Wide</option><option value="old_narrow">06 · Narrow</option><option value="old_penalised">06 · Penalised</option></select></label>
<label>Decision rule<select id="rule"><option value="matched">Dutch calibration cut</option><option value="fixed">Fixed at 0.5</option></select></label></div>
<div id="live" aria-live="polite"></div>
<small>The Dutch calibration cut was chosen separately for each model from the 95th percentile of sleep scores. Observed specificity can differ between sites. A missed W epoch is a scoring error. It gives no direct information about awareness.</small>
</section>
<section id="control"><h2>3 · What helped the temporal model?</h2>
<p>Training used 70 Dutch nights, model selection 20 more and calibration another 20. The network uses the current EEG interval and up to four previous ones. A separate control repeats the network training without extra weight on low-chin W. No model receives chin activity as an input during prediction.</p>
<div id="controls"></div><div id="tradeoff"></div><div class="two" id="plots"></div>
<small>Each comparison uses the same held-out nights. A gain relative to logistic regression does not establish that weighting helped. Removing history changes the distribution of the network input and leaves the cut unchanged.</small></section>
<section id="events"><h2>4 · Rare EEG annotations</h2>
<p>Separate NMT-Events study using 24 previously analysed recordings. Ranking used all usable time before looking at the marks. The combined approach gave priority to high ranks on any, sharp or delta scores. The spaced approach preferred six seconds between review starts.</p>
<div class="controls"><label>Share of each file reviewed<select id="budget"><option value="5">5%</option><option value="2">2%</option><option value="10">10%</option></select></label></div><div id="review"></div>
<small>Rare cases have marks in at most 5% of usable time. Sparse marks involve one to four documented leads. The assessment cohort is known. There were no new data from the 531 reserved normal recordings.</small></section>
<section id="checks"><h2>5 · Coverage and numerical checks</h2><div id="coverage"></div><div id="clock"></div>
<details><summary>How to read these results</summary>
<p>HMC 1.1 includes 2018 recordings. It is the same Dutch centre as the 2019 pilot and unobserved return visits are possible. Boston contributed 80 keys selected by hash from the released annotated partition. The research team used no Boston results for fitting, calibration or model selection.</p>
<p>W means scored wake. Sleep combines N1, N2, N3 and REM. All epochs are 30 seconds. The US reference requires every sample within the epoch to agree. A conflict, undefined stage or missing reference prevents that interval contributing to performance. Quality failures prevent scoring. Chin quality is independent. Stable W requires two adjacent W intervals on either side. Rotation shifts chin ranks within W by half the sequence.</p>
<p>Intervals resample whole recordings. Confidence intervals for the primary differences use 5,000 resamples. Calibration uses ten equal-width bins. No clinical confidence estimate, automated alert, medication guidance or patient-facing output is available.</p>
</details>
<div id="graphs"></div>
</section><footer>MindGuard research · Offline aggregate data. HMC 1.1 and PSG-IPA by Alvarez-Estevez and collaborators, CC BY 4.0. Contains information from Ghassemi et al., PhysioNet Computing in Cardiology Challenge 2018 database, made available under the Open Data Commons Attribution License. NMT-Events by Alqarni et al., CC BY 4.0. Adapted for feature extraction, training and analysis. No endorsement implied.</footer>
</main>
<script>
"use strict";
const data=__STUDY__;
const el=id=>document.getElementById(id),sites=['external','internal'],place={external:'Boston',internal:'The Hague'};
const num=n=>n.toLocaleString('en-GB'),pct=x=>x==null?'—':(100*x).toFixed(1)+'%',pp=x=>x==null?'—':(x>0?'+':'')+(100*x).toFixed(1)+' pp',dec=x=>x==null?'—':x.toFixed(3);
const rng=(x,f=pp)=>x?f(x[0])+' to '+f(x[1]):'—',frac=(a,b)=>num(a)+' / '+num(b);
function table(head,rows){
 return '<div class="tbl" tabindex="0"><table><thead><tr>'+head.map(s=>'<th>'+s+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
}
function bar(tag,a,b,cls){if(!b)return '<p>Strict timing unavailable. No complete onset met the rule.</p>';return '<div class="bar '+cls+'"><span>'+tag+'</span><div class="track"><i style="width:'+pct(a/b)+'"></i></div><b>'+frac(a,b)+'</b></div>'}
function card(label,v,note){return '<article>'+label+'<span class="big">'+v+'</span><small>'+note+'</small></article>'}
function plot(v,name,first,last){
 const max=Math.max(...v,0.001)*1.05;
 const points=v.map((n,i)=>(18+312*i/(v.length-1))+','+(142-123*n/max)).join(' ');
 return '<figure><h3>'+name+'</h3><svg viewBox="0 0 350 170" role="img" aria-label="'+name+' '+v.map(dec).join(' ')+'"><path d="M18 25H330 M18 85H330 M18 142H330" stroke="#d0dfe2"/><polyline points="'+points+'" fill="none" stroke="#067c72" stroke-width="3.4"/><g font-size="12" fill="#496272"><text x="18" y="163">'+first+'</text><text x="330" y="163" text-anchor="end">'+last+'</text></g></svg></figure>'
}
el('comparison').innerHTML=sites.map(k=>{
 const a=data[k].models.old_wide.fixed.contrasts.W, q=a.miss_difference;
 return '<article><h3>'+place[k]+' · '+a.n+' recordings</h3>Extra missed W with lower chin activity<span class="big">'+pp(q.mean)+'</span><small>95% interval '+rng(q.ci)+'</small>'+bar('Low chin',a.low_called_sleep,a.low,'low')+bar('High chin',a.high_called_sleep,a.high,'')+'<small>Largest contribution to the low group '+pct(a.max_weight)+'</small></article>'
}).join('');
el('decision').textContent=data.external.results.replication_criterion?'The association met the prespecified external replication criterion. A causal effect of muscle activity remains unproven.':'The external comparison did not meet the prespecified replication criterion.';
function show(){
 const k=el('site').value,s=data[k],r=el('rule').value,m=s.models[el('model').value],a=m[r],b=m.metrics,t=a.timing,c=a.cm;
 let h='<p class="panel">'+place[k]+' · '+num(a.n)+' scored intervals · W score '+(a.strict?'above ':'at least ')+a.cut.toFixed(4)+'. Quality exclusions apply before classification.</p>';
 h+='<div class="grid">'+card('W sensitivity',pct(a.sensitivity),rng(a.ci.sensitivity,pct))+card('Sleep specificity',pct(a.specificity),rng(a.ci.specificity,pct))+card('W precision',pct(a.precision),rng(a.ci.precision,pct))+'</div>';
 const timing=t.episodes?bar('By 30 s',t.by_30s,t.episodes,'')+bar('By 60 s',t.by_60s,t.episodes,'')+bar('Missed',t.missed,t.episodes,'low'):'<p class="flag">No transition met the strict rule. Timing is unavailable. See the separate boundary check below.</p>';
 h+='<div class="two"><article><h3>Confusion matrix</h3>'+table(['Reference','Called W','Called sleep'],[['W',num(c[1][1]),num(c[1][0])],['Sleep',num(c[0][1]),num(c[0][0])]])+'<small>Counting failed quality as uncaptured, '+pct(a.unconditional_W_recall)+' of all reference W was detected.</small></article>';
 h+='<article><h3>Wake transitions</h3>'+timing+'<small>W runs of at least one minute following known sleep. Decisions occur at the end of each epoch. Timing is relative to the scored stage.</small></article></div>';
 h+='<h3>Muscle activity and scoring errors</h3>'+table(['Condition','Nights','Low called sleep','High called sleep','Mean gap','95% interval'],[['W','W'],['Stable W','stable'],['Rotated control','rotated'],['N2 control','N2']].map(([label,key])=>{
 const v=a.contrasts[key];return v.n?[label,v.n,pct(v.low_miss_rate),pct(v.high_miss_rate),pp(v.miss_difference.mean),rng(v.miss_difference.ci)]:[label,0,'—','—','—','—']}));
 h+='<small>Rates pool eligible epochs. Gaps weight each night equally. A sleep call in the N2 comparison is correct.</small>';
 h+='<h3 style="margin-top:20px">Discrimination and calibration</h3>'+table(['AUROC','95% interval','Average precision','Brier','Calibration error'],[[dec(b.auroc),rng(m.ci.auroc,dec),dec(b.ap),dec(b.brier),dec(b.ece)]]);
 h+='<details><summary>Calibration by predicted W score</summary>'+table(['Score band','Epochs','Mean score','Observed W'],m.bins.map(z=>[z.bin*10+'–'+(z.bin+1)*10+'%',num(z.n),pct(z.mean),pct(z.W)]))+'</details>';
 if(Object.keys(a.age).length)h+='<h3>Age groups</h3>'+table(['Years','Recordings','W sensitivity','Sleep specificity','W precision'],Object.entries(a.age).map(([key,z])=>[key,z.recordings,pct(z.sensitivity),pct(z.specificity),pct(z.precision)]))+'<small>Groups with fewer than five recordings are withheld. These estimates are descriptive.</small>';
 else h+='<p>Individual ages were unavailable for this comparison.</p>';
 h+='<p>Feature range warning on '+num(m.extreme)+' eligible signal intervals. Over a tenth of current descriptors exceeded six fitting standard deviations. This descriptive check is unvalidated.</p>';
 el('live').innerHTML=h;
}
const changes=[];
for (const k of sites){
 const v=data[k], comparisons=[['Logistic reference',v.results.changes.causal],['Unweighted CNN',data[k+'_control'].results.ordinary.primary_minus_control],['History removed',data[k+'_control'].results.no_history.primary_minus_control]];
 for (const [title,a] of comparisons)changes.push([place[k],title,pp(a.low.mean),rng(a.low.ci),pp(a.sensitivity??a.overall),pp(a.specificity)])
}
el('controls').innerHTML='<p>Temporal CNN minus each comparator at the calibration cuts. Only the logistic reference determines the progression check.</p>'+table(['Site','Comparator','Low-chin W','95% interval','All W','Specificity'],changes)+'<p class="panel">'+(data.external.results.candidate_criterion?'The CNN met the primary research criteria narrowly. The separate timing analysis crosses the specificity limit. No model was promoted.':'The candidate did not pass all prespecified external criteria. No model was promoted.')+'</p>';
const u=data.boundary.comparisons.external, counts=u.counts;
el('tradeoff').innerHTML='<h3>Boston · How much was gained or lost?</h3><p>Compared with the new logistic reference, the CNN recovered '+num(counts.recovered_W)+' W epochs and lost '+num(counts.lost_W)+'. It corrected '+num(counts.recovered_sleep)+' sleep epochs and misclassified '+num(counts.lost_sleep)+' others. Specificity changed by '+pp(data.external.results.changes.causal.specificity)+' (95% interval '+rng(u.specificity_change_ci)+').</p><p>In a secondary analysis over false-positive rates from 0 to 10%, mean low-chin W sensitivity changed by '+pp(u.low_partial.paired.mean)+' ('+rng(u.low_partial.paired.ci)+'). This leaves the advantage uncertain at comparable false-positive rates.</p>';
const v=data.boundary;
el('clock').innerHTML='<h3>Boston · Secondary timing analysis</h3><p>The primary comparison excludes '+num(v.excluded_strict)+' uncertain intervals. This separate analysis allows a disagreement on the first or last 5 ms sample only. It recovers '+num(v.recovered)+' references, leaving '+num(v.excluded_relaxed)+' uncertain. The specificity difference changes from '+(100*data.external.results.changes.causal.specificity).toFixed(2)+' to '+(100*(v.clock.causal.specificity-v.clock.reference.specificity)).toFixed(2)+' percentage points. This crosses the two-point research limit. The primary analysis remains unchanged.</p>'+table(['Model','W episodes','By 30 s','By 60 s','Missed','Low–high W miss gap'],[['old_wide','06 wide · 0.5'],['reference','07 logistic · calibrated'],['causal','07 CNN · calibrated']].map(([id,title])=>{const a=v.clock[id],t=a.timing;return [title,t.episodes,t.by_30s,t.by_60s,t.missed,pp(a.contrasts.W.miss_difference.mean)]}));
el('plots').innerHTML=plot(data.curve.map(q=>q.loss),'Training loss','Epoch 1','Epoch 8')+plot(data.curve.map(q=>q.ap),'Selection average precision','Epoch 1','Epoch 8');
function budget(){
 const rows=data.sparse[el('budget').value];
 el('review').innerHTML=table(['Method','Minutes','Marked time','Rare cases','Sparse marks','Rows hit','Review runs'],[['any','Any mark'],['combined','Combined'],['spaced','Spaced']].map(([k,name])=>{const v=rows[k];return [name,(v.seconds/60).toFixed(1),...[v.captured,v.rare_people,v.sparse,v.rows].map(a=>frac(a.count,a.n)),v.runs]}))
}
el('coverage').innerHTML=table(['Site','Accepted','Uncertain label','QC lost with label','Usable','Matched chin','Hours'],sites.map(k=>{const v=data[k].counts;return [place[k],frac(v.accepted,v.assigned),num(v.unknown),num(v.failed_with_label),num(v.usable),num(v.matched),v.usable_hours.toFixed(1)]}));
el('graphs').innerHTML='<h3>ONNX verification</h3>'+table(['Graph','QC-passing inputs','Largest absolute error','Changed decisions'],Object.entries(data.graphs).map(([name,g])=>[name,num(g.input_rows),Math.max(g.torch_native,g.torch_onnx,g.onnx_native).toExponential(2),g.decision_differences]));
for (let k of ['model','rule','site'])el(k).addEventListener('change',show);
el('budget').addEventListener('change',budget);show();budget()
</script></body></html>"""


def render(root):
    def get(k):
        return json.loads((root/(k+".json")).read_text())
    doc=get("models/lock")
    require(doc["chosen"]=="causal" and doc["clinical_output"]=="abstain","check changed selection")
    content={}
    for site in ("internal","external"):
        result=get(site+"_results")
        control=get(site+"_control")
        require(result["clinical_output"]==control["clinical_output"]=="abstain" and result["model"]==hashed(root/"models/lock.json")
                and result["source"]==control["assessment"]==hashed(root/(site+".json")),"wrong results")
        content[site]={k:result[k] for k in ("results","models","counts")}
        content[site+"_control"]=dict(results=control["results"])
    content.update(boundary=get("boundary"),sparse=get("sparse")["results"],graphs=get("graphs/spec")["graphs"],curve=get("models/causal")["curve"])
    text=json.dumps(content,separators=(",",":"),allow_nan=False,ensure_ascii=False).replace("<","\\u003c")
    dest=root/"MindGuard-EEG-Review-07.html"
    dest.write_text(HTML.replace("__STUDY__",text))
    print(dest.name,dest.stat().st_size,hashed(dest))


if __name__=="__main__":
    os.umask(0o077)
    render(private(sys.argv[1]))
