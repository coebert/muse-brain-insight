"""Static, aggregate-only study viewer. Never reads patient files."""
import os,sys,json
from read11 import private,hashed,require
from package07 import check

PAGE=r'''<!doctype html>
<html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>MindGuard · Instructions and muscle activity | Study 11</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f3f6f5;color:#18323a;font:16px/1.55 system-ui,-apple-system,sans-serif;font-variant-numeric:tabular-nums}header{background:#10363b;color:#fff;padding:26px 0 38px}main,.wrap{width:min(1070px,92%);margin:auto}
.brand,nav,.controls,.spread{display:flex;align-items:center;gap:14px;flex-wrap:wrap}.brand,.spread{justify-content:space-between}.brand{font-size:17px}.tag,small,label{font-size:12px;font-weight:700;letter-spacing:.07em;text-transform:uppercase}.tag{padding:5px 11px;color:#fff2d1;border:1px solid #e0b666;border-radius:30px}
h1,h2,h3,p{margin:0 0 .58em;line-height:1.3}h1{font-size:clamp(30px,4.2vw,52px);letter-spacing:-.04em;margin:32px 0 12px}p{max-width:82ch;line-height:1.56}header p{color:#d5ece7;font-size:17px}h2{font-size:clamp(23px,3vw,30px);letter-spacing:-.03em}h3{font-size:18px;margin:18px 0 8px}nav{margin-top:24px;gap:21px}a{color:#116961}header a{font-size:14px;color:#cdfff4;text-underline-offset:5px}
section{background:white;border:1px solid #d9e3e1;border-radius:17px;padding:clamp(16px,3vw,30px);margin:20px 0;scroll-margin-top:12px}small{display:block;color:#126d68;margin-bottom:7px}.warn{background:#fff1d7;border-left:4px solid #d68c2a;padding:14px 18px;margin:20px 0;color:#653f09;border-radius:4px;font-size:15px}.muted,details,footer{font-size:14px;color:#48626b}.controls{margin:20px 0;align-items:end}label{color:#45616a;flex:1;min-width:min(205px,100%)}select{display:block;margin-top:6px;width:100%;border-radius:7px;background:#f7fbfb;border:1px solid #adbfbe;min-height:43px;color:#17323a;padding:8px 5px;font:500 15px system-ui;text-transform:none;letter-spacing:0}select:focus-visible,summary:focus-visible,a:focus-visible{outline:3px solid #db8822}
.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:17px 0}.card{background:#eef6f4;border-radius:11px;padding:17px;color:#234c50;font-size:14px}.card strong{display:block;line-height:1.15;font-weight:650;font-size:clamp(24px,3vw,32px);letter-spacing:-.03em;color:#075d58;margin:5px 0 8px}.card:first-child{background:#fbf1e3}.card:first-child strong{color:#874a10}
.scroll{overflow:auto;max-width:100%;margin:14px 0}table{border-collapse:collapse;width:100%;font-size:14px}th,td{text-align:right;padding:10px 8px;border-bottom:1px solid #e0e8e6;white-space:nowrap}td:first-child,th:first-child{text-align:left}th{color:#46606a;background:#f3f7f6;font-size:13px}tr.em{background:#e4f3ef;font-weight:650}.labelbar{display:grid;grid-template-columns:minmax(75px,1fr) 4fr 70px;align-items:center;gap:10px;font-size:14px;margin:12px 0}.rail{background:#ecf1f0;height:14px;border-radius:3px;overflow:hidden}.rail i{display:block;height:100%;background:#208174}.labelbar b{text-align:right}.two{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:24px}.stamp{font-weight:600;color:#8c480b}.meta{color:#526569;font-size:14px}details{padding:14px 0 0;border-top:1px solid #dce6e4;margin-top:18px}summary{cursor:pointer;font-weight:700;color:#125e59}details p{margin-top:12px}footer{padding:8px 0 30px}code{font-size:14px}
@media(max-width:690px){.grid,.two{grid-template-columns:1fr;gap:8px}.card{padding:13px}.card strong{margin:1px 0;font-size:26px}nav{gap:14px}h1{margin-top:20px}.brand{gap:10px}.controls{gap:9px}th,td{padding:8px}section{margin:14px 0}.tag{font-size:10px}}
@media print{body{background:white;font-size:10pt}nav{display:none}section{padding:12px}.scroll{overflow:visible}td,th{font-size:9pt;padding:4px}.card,table{break-inside:avoid}}

:root{--o:#a65119;--g:#086556;--p:#253f70}
.card{text-wrap:balance}.card b{font-variant-numeric:tabular-nums}
.chart{width:100%;height:auto;display:block;border:1px solid #dde8e3;border-radius:12px;background:#f9fbfa;margin:14px 0}
.legend{display:flex;gap:14px;flex-wrap:wrap;align-items:center;margin:12px 0;font-size:14px}
.legend b{color:var(--g)}.legend em{color:var(--o);font-style:normal;font-weight:600}
.chip{background:#edf5f4;color:#12423f;border:1px solid #d0e5df;padding:6px 11px;border-radius:7px;font-size:14px}
#settings .controls{margin-bottom:8px}.spot{padding:12px 16px;border-radius:8px;background:#edf5f4;font-size:15px}
.cardsm{display:grid;grid-template-columns:1fr 1fr;gap:3px;margin:8px 0}
.cardsm div{padding:10px;font-size:14px;border-radius:4px;background:#e6f4ee}
.cardsm strong{display:block;font-size:25px}.cardsm div.bad{background:#f9e9d9;color:#76350e}
.card strong{letter-spacing:-.035em}.grid .card:first-child{background:#edf1f9;color:#334666}.grid .card:first-child strong{color:var(--p)}
@media(max-width:560px){.labelbar{grid-template-columns:75px 3fr 59px}.wrap{width:90%}.card{font-size:14px}main{width:94%}nav{gap:10px;line-height:1.8}body{font-size:15px}footer{padding:0 10px 24px}summary{padding:6px 0}}
.tracks{display:grid;grid-template-columns:minmax(92px,1.3fr) 3fr minmax(46px,.45fr);align-items:center;gap:10px;margin:10px 0;font-size:14px}.tracks strong{text-align:right}.strip{height:25px;position:relative;border-radius:5px;background:linear-gradient(90deg,#eff3f4 49.6%,#909d9d 49.6%,#909d9d 50.4%,#edf5f1 50.4%)}.interval{height:4px;position:absolute;top:10.5px;background:#146e62}.dot{background:#10363b;border:2px solid white;outline:1px solid #10363b;position:absolute;width:12px;height:12px;border-radius:50%;transform:translateX(-50%);top:6.5px}.em .dot{background:var(--o);outline:1px solid var(--o)}.em .interval{background:var(--o)}.tracks.em{font-weight:700;color:#824412}.labelbar{grid-template-columns:minmax(106px,1fr) 3fr 64px}.fold{padding:14px;background:#f4f6f9;border-radius:11px}select{max-width:100%;white-space:normal}.legend i{width:18px;height:4px;vertical-align:middle;display:inline-block;background:var(--g)}.legend i.gold{background:var(--o)}.cardsm strong{font-variant-numeric:tabular-nums}.tip{border-top:1px solid #dde4e6;padding-top:15px;margin-top:16px}h3{line-height:1.4}svg text{font-family:system-ui,sans-serif}header .tag{font-variant-numeric:normal}a{overflow-wrap:anywhere}p{max-width:85ch}.scroll:focus-visible{outline:2px solid #99611c}.labelbar i{min-width:0}.card{min-width:0}.plot{max-width:680px}.cardsm .bad strong{color:#823d0c}
.two>*{min-width:0}.cardsm>*{min-width:0}.cardsm{grid-template-columns:repeat(2,minmax(0,1fr))}select{min-width:0}
</style></head><body>
<header><div class="wrap"><div class="brand"><b>MindGuard &nbsp; / &nbsp; EEG research</b><span class="tag">Study 11 · Offline research</span></div>
<h1>Can EEG distinguish left from right<br>when forearm activity is low?</h1>
<p>The imagery network distinguished left and right instructions even after close matching on forearm activity. We do not know whether a person followed the instruction on any particular imagery trial.</p>
<nav><a href="#muscle">EMG matching</a><a href="#motor">Motor response</a><a href="#compare">Model comparison</a><a href="#signals">Signals</a><a href="#audit">Verification</a></nav></div></header>
<main>
<div class="warn"><b>Clinical output always withheld.</b> No eligible awake-paralysis trials. False reassurance during paralysis remains unmeasured. A quiet EMG, missing response or ambiguous score can never establish unconsciousness. No treatment decisions.</div>
<section id="muscle"><small>01 &nbsp; / &nbsp; Residual muscle activity</small><h2>Same person, closely matched forearm activity</h2>
<p>Two trials with opposite cues form a pair. For each trial, each forearm channel has a ratio of activity during the task to activity before it. We matched all four ratios without reusing a trial. A model succeeds if it assigns a higher right-side score to the right instruction.</p>
<div class="controls"><label>Maximum difference per EMG ratio<select id="limit"><option value="0">5% · closest match</option><option value="1">10%</option><option value="2">20%</option></select></label><span class="chip">Exploratory follow-up</span></div>
<div id="pairs" aria-live="polite"></div>
<p class="muted">These values are paired rankings, averaged equally over people. A tie receives half credit. Matching was added after seeing residual EMG information in the test set. Eye movements, cranial muscle, visual processing and movement below this screen remain possible explanations.</p>
<details><summary>How much did stricter screening change the result?</summary><div id="slices"></div><p>The first screen requires every forearm ratio to be at most 1.25, with the authors’ published flags removed. Tightening to 1.10 tests sensitivity to that definition. These are individual-trial AUROCs, a different measure from matched-pair ranking.</p></details></section>
<section id="motor"><small>02 &nbsp; / &nbsp; Evidence of a response</small><h2>What changes when the instruction stays the same?</h2>
<p>The original experiment recorded real finger movements first, followed by imagined movements. The cue specified left or right. We used a strong directional EMG increase on the expected side as evidence consistent with overt movement. There was no independent rating of intention or of the correctness of every movement.</p>
<div id="flow"></div>
<div class="two"><div><h3>Does EEG reflect a clearer muscle response?</h3><p>Among overt trials, compare the score for the instructed side when forearm EMG supports that direction versus when EMG is ambiguous. Hold both the person and the displayed side fixed.</p></div><div class="fold" id="control"></div></div>
<p class="warn">An ambiguous pattern can accompany a real response. The comparison estimates how well the EEG tracks a particular EMG definition. It cannot classify responsiveness, awareness or anaesthetic depth.</p>
<details><summary>Where did the reference come from?</summary><p>EMG channels 65–66 and 67–68 were treated as putative left and right pairs. That assignment was checked in the training data and never flipped per person. We required the larger channel ratio in the cued pair to be at least twice baseline and at least 1.5 times the opposite pair. The EMG control is circular on these selected overt trials. Imagery has no trial-level confirmation of compliance.</p><div id="same"></div></details></section>
<section id="compare"><small>03 &nbsp; / &nbsp; Frozen comparisons</small><h2>How well did each model identify the instructed side?</h2>
<p>The team at Gwangju recorded simultaneous EMG. The PhysioNet task has only target cues, and some of its participants contributed resting EEG to earlier MindGuard research. It is a transfer check. Choose a cohort and inspect missed right cues or false right calls below.</p>
<div class="controls"><label>Assessment<select id="site"><option value="overt">Cho · supported overt trials</option><option value="imagery">Cho · low-EMG imagery</option><option value="us_overt">PhysioNet · movement cues</option><option value="us_imagery">PhysioNet · imagery cues</option></select></label><label>Model<select id="choice"></select></label><label>Decision rule<select id="cut"><option value="forced">0.50 · score every eligible cue</option><option value="selective">0.70 · allow abstention</option></select></label></div>
<div id="scores"></div><div id="forest"></div><p class="muted">AUROC ranges from 0 to 1. The central line is chance. Dots show the mean across people and lines show 95% participant bootstrap intervals. The selected row is highlighted. Right is the positive class.</p><div id="modes"></div>
<div class="two"><div id="confusion"></div><div id="rates"></div></div>
<details><summary>Calibration, participant variation and paired comparisons</summary><div id="cal"></div><div id="variation"></div><div id="paired"></div><p>The models were chosen on separate participants by mean AUROC before calibration. A slope of zero makes scores constant. Calibration was fitted on six further people and never repeated in the second cohort. Controls use pre-cue EEG or EMG alone. Neither is an EEG candidate.</p></details>
</section>
<section id="signals"><small>04 &nbsp; / &nbsp; Electrode contributions</small><h2>Where does the model look?</h2>
<div class="controls"><label>Cho assessment<select id="view"><option value="imagery">Imagery network</option><option value="overt">Overt spatial model</option></select></label><label>Central lead<select id="lead"><option>C3</option><option>C4</option></select></label></div>
<div class="legend"><b><i></i> Left cue</b><em><i class="gold"></i> Right cue</em></div>
<div class="two"><div><h3>Mean filtered EEG</h3><div id="timeplot"></div></div><div><h3>Mean relative spectral power</h3><div id="frequency"></div></div></div>
<p class="muted">Participant-balanced averages, displayed in relative units. We filter each crop independently from 7 to 30 Hz. The average can hide activity that varies in phase. These displays contain no identifiable traces.</p>
<h3>Effect of swapping left and right electrode pairs</h3><div id="swap"></div>
<p class="muted">Mean absolute change in right-side score when only the indicated pair is exchanged. Swapping sensors creates unfamiliar inputs. A large effect shows model sensitivity and cannot localise a physiological source.</p>
</section>
<section id="audit"><small>05 &nbsp; / &nbsp; Reproducibility</small><h2>From source recordings to frozen models</h2>
<p>Cho provided 52 coded participants. We assigned 26 to fitting, six to model choice, six to calibration and 14 to testing before forming EEG windows. The imagery network and overt spatial model stayed frozen throughout the assessments and all matching analyses.</p>
<div id="quality"></div><div class="two"><div id="curves"></div><div id="paths"></div></div>
<details><summary>Training support and numerical agreement</summary><div id="selection"></div><div id="graphs"></div></details>
<details><summary>Sources and limitations</summary><p>Cho et al., GigaScience (2017), doi 10.1093/gigascience/gix034, original data doi 10.5524/100295 via NEMAR nm000245 v1.0.2, CC BY 4.0. Schalk et al., BCI2000 (2004), PhysioNet EEG Motor Movement/Imagery Dataset 1.0.0, doi 10.13026/C28G6P, ODC-By 1.0. We verified original file digests, extracted segments and created new analyses and aggregate figures.</p>
<p>Each EEG input requires 18 sensorimotor channels. Scores are retrospective at three seconds after cue onset. They cannot run on a frontal Muse montage. No age-specific, drug-specific, sedation, paralysis or anaesthetic interpretation is supported. No raw inputs or patient-level predictions are in this viewer. The accompanying package includes the model card, definitions and source register.</p></details>
</section><footer>MindGuard research &nbsp; / &nbsp; 27 December 2026 &nbsp; / &nbsp; Works offline · No patient input · No clinical use</footer>
</main><script>
"use strict";
const D=__STUDY__, $=s=>document.getElementById(s), R=D.results, L=D["model/lock"], M=D.match, G=D["graphs/spec"].graphs
const num=x=>x.toLocaleString("en-GB"), f=(x,n=3)=>x==null?"—":x.toFixed(n), pct=x=>x==null?"—":f(x*100,1)+"%", band=(x,format=f)=>x.ci?format(x.ci[0])+" to "+format(x.ci[1]):"unavailable", val=(x,format=f)=>format(x.mean)+" ("+band(x,format)+")"
const cards=a=>'<div class="grid">'+a.map(([n,v,t])=>'<div class="card">'+n+'<strong>'+v+'</strong>'+t+'</div>').join("")+'</div>'
const table=(h,b)=>'<div class="scroll" tabindex="0"><table><thead><tr>'+h.map(x=>'<th scope="col">'+x+'</th>').join("")+'</tr></thead><tbody>'+b.map(([a,...r])=>'<tr><td>'+a+'</td>'+r.map(x=>'<td>'+x+'</td>').join("")+'</tr>').join("")+'</tbody></table></div>'
const bar=(k,v,max,t)=>'<div class="labelbar"><span>'+k+'</span><div class="rail"><i style="width:'+(100*v/max)+'%"></i></div><b>'+t+'</b></div>'
const interval=(k,v,on)=>'<div class="tracks '+(on?'em':'')+'"><span>'+k+'</span><div class="strip"><span class="interval" style="left:'+100*v.ci[0]+'%;width:'+100*(v.ci[1]-v.ci[0])+'%"></span><span class="dot" style="left:'+Math.min(98.5,100*v.mean)+'%"></span></div><strong>'+f(v.mean)+'</strong></div>'
const label={cnn:"Imagery CNN",spatial:"Spatial EEG",ratio:"Mu / beta",prior:"Pre-cue EEG",muscle:"EMG only",cross:"Other training task",overt:"Overt model",imagery:"Imagery CNN"}
function line(label,series,loX,hiX,unit,top,bottom){
 const h=195,w=480,n=series[0].length,min=bottom??Math.min(...series.flat()),max=top??Math.max(...series.flat())
 const a=i=>46+i*415/(n-1), b=v=>18+(max-v)/(max-min)*130
 const text=(x,y,t,anchor="middle")=>'<text x="'+x+'" y="'+y+'" text-anchor="'+anchor+'" fill="#436369" font-size="13">'+t+'</text>'
 let s='<svg viewBox="0 0 480 195" class="chart" role="img" aria-label="'+label+'">'
 for(let j=0;j<=2;j++){let v=min+(max-min)*j/2;s+='<path d="M46 '+b(v)+' H461" stroke="#d8e1df"/>'+text(40,b(v)+4,f(v,max<.1?3:2),"end")}
 for(let j=0;j<=4;j++)s+=text(46+415*j/4,168,+f(loX+(hiX-loX)*j/4,2))
 return s+series.map((row,j)=>'<path d="'+row.map((v,i)=>(i?"L":"M")+f(a(i),2)+","+f(b(v),2)).join(' ')+'" stroke="'+(j?'#a65119':'#086556')+'" stroke-width="2" fill="none"/>').join("")+text(250,188,unit)+'</svg>'
}
function matching(){
 const v=M.scans[+$("limit").value], q=v.scores
 $("pairs").innerHTML=cards([["Opposite-cue pairs",num(v.pairs),v.people+" people · "+pct(2*v.pairs/v.eligible)+" of trials"],["EEG imagery network",pct(q.imagery.mean),"95% interval "+band(q.imagery,pct)],["EMG alone",pct(q.muscle.mean),"95% interval "+band(q.muscle,pct)]])+Object.keys(q).map(k=>interval(label[k],q[k],k==="imagery")).join("")+'<p class="spot">EEG minus EMG ranking difference in percentage points &nbsp; <b>'+f(v.diff.mean*100,1)+'</b> &nbsp; (95% interval '+band(v.diff,x=>f(x*100,1))+'). The central line is 50%.</p>'
}
function fixed(){
 const names={stricter:"Cap 1.10",main:"Cap 1.25",no_flags:"Cap 1.25 · flags retained",unflagged:"No cap · flags removed",unfiltered:"No cap · flags retained"}
 const i=R.cases.imagery.models
 $("slices").innerHTML=table(["Imagery screen","Trials","Imagery CNN","EMG only"],Object.keys(names).map(k=>{const a=R.slices[k]||{trials:i.cnn.trials,aucs:{imagery:i.cnn.auc,muscle:i.muscle.auc}};return [names[k],num(a.trials),val(a.aucs.imagery),val(a.aucs.muscle)]}))
 const o=R.support.overt, m=R.support.imagery
 $("flow").innerHTML=cards([["Supported overt trials",num(o.included)+" / "+num(o.total),num(o.total-o.eeg_pass)+" failed signal checks"],["Ambiguous EMG during movement",num(o.ambiguous),num(o.opposite)+" further trial favoured the other side"],["Low-EMG imagery",num(m.included)+" / "+num(m.total),num(m.published_flags)+" flagged among signal passes"]])
 const a=R.fixed_cue,b=M.fixed_cue
 $("control").innerHTML='<small>Within-cue AUROC · '+a.active_vs_ambiguous.n+' people</small><b>Overt model</b><p>'+val(a.active_vs_ambiguous)+'</p><b>Imagery model · exploratory</b><p>'+val(b.active_vs_ambiguous)+'</p><span class="muted">'+a.active+' supported and '+a.ambiguous+' ambiguous trials across '+a.eligible_sides+' comparable participant and side combinations.</span>'
 $("same").innerHTML='<p>When matching the person and the instructed side, the mean score assigned to that cue during supported movement minus imagery was '+val(a.overt_minus_imagery)+' for the overt model and '+val(b.overt_minus_imagery)+' for the imagery model. Task order and motor strategy differ.</p>'
}
function display(){
 const site=$("site").value, s=R.cases[site], q=s.models, k=$("choice").value, m=q[k], e=m[$("cut").value], z=e.confusion
 const task=site.replace("us_",""), isImg=task==="imagery"
 const names={...label,cnn:"Waveform CNN",cross:isImg?"Overt spatial model":"Imagery CNN"}
 $("scores").innerHTML=cards([["Eligible trials",num(m.trials),m.people+" people · "+num(m.right)+" right cues"],["Mean AUROC",f(m.auc.mean),"95% interval "+band(m.auc)],["Decisions",num(m.trials-e.abstained),pct(e.coverage.mean)+" coverage · "+num(e.abstained)+" withheld"]])
 $("forest").innerHTML=Object.entries(q).map(([j,v])=>interval(names[j],v.auc,j===k)).join("")
 $("modes").innerHTML='<p class="spot"><b>Frozen choice for this task</b> &nbsp; '+names[s.primary]+'. '+(site.startsWith("us_")?"Only the requested target is documented in this transfer cohort.":isImg?"Imagery instructions with low measured forearm activity. Compliance is unobserved.":"Overt trials were selected using EMG. The EMG-only score is circular here.")+'</p>'
 $("confusion").innerHTML='<h3>Instruction → model decision</h3><div class="cardsm">'+["Left → left","Left → right","Right → left","Right → right"].map((v,j)=>'<div class="'+(j===1||j===2?"bad":"")+'">'+v+'<strong>'+num(z[j])+'</strong></div>').join("")+'</div><p class="muted">'+num(e.mistakes)+' side errors among '+num(m.trials-e.abstained)+' decisions. Conditional rates exclude abstentions.</p>'
 if(m.trials-e.abstained<30)$("confusion").innerHTML+='<p class="warn">Very few decisions remain. The percentage correct is unstable and cannot establish reliability.</p>'
 $("rates").innerHTML='<h3>Decisions and coverage</h3>'+table(["Pooled trials","Estimate","95% interval"],[["Accuracy",e.accuracy],["Right sensitivity",e.sensitivity],["Left specificity",e.specificity],["Right precision",e.precision],["Abstention",e.abstention]].map(([a,b])=>[a,pct(b.mean),band(b,pct)]))
 $("cal").innerHTML=cards([["Average precision",f(m.ap.mean),band(m.ap)],["Brier score",f(m.brier.mean),band(m.brier)],["Calibration error",f(m.ece),"10 equal-width bins"]])+table(["Right-score bin","Trials","Mean right score","Right cue fraction"],m.bins.map(([n,p,y])=>[f(Math.floor(p*10)/10,1)+"–"+f(Math.floor(p*10)/10+.1,1),num(n),pct(p),pct(y)]))
 $("variation").innerHTML='<h3>People per AUROC range</h3>'+m.auc_histogram.map((a,j)=>bar(["Below 0.40","0.40 to <0.50","0.50 to <0.60","0.60 to <0.70","0.70 to <0.80","0.80 to <0.90","0.90 to 1.00"][j],a,Math.max(...m.auc_histogram),a)).join("")
 $("paired").innerHTML='<h3>Chosen EEG model minus comparator</h3>'+table(["Comparator","AUROC before calibration","After calibration","Paired difference (95% interval)"],Object.entries(q).map(([j,v])=>[names[j],f(v.uncalibrated_auc.mean),f(v.auc.mean),s.comparisons[j]?val(s.comparisons[j]):"Chosen"]))
}
function change(){
 const s=R.cases[$("site").value]
 $("choice").innerHTML=Object.keys(s.models).map(j=>'<option value="'+j+'">'+(j==="cnn"?"Waveform CNN":j==="cross"?(s.cross_model==="cnn"?"Imagery CNN":"Overt spatial model"):label[j])+(j===s.primary?" · chosen":"")+'</option>').join("")
 $("choice").value=s.primary
 display()
}
function signals(){
 const k=$("view").value, s=R.display[k], lead=$("lead").selectedIndex, a=R.swap[k]
 $("timeplot").innerHTML=line("Mean filtered EEG",[s.left.curve[lead],s.right.curve[lead]],1,3,"Seconds from cue")
 $("frequency").innerHTML=line("Relative spectral power",[s.left.spectrum[lead],s.right.spectrum[lead]],7,30,"Frequency (Hz)",undefined,0)
 $("swap").innerHTML=[...a.influence].sort((a,b)=>b.abs_change-a.abs_change).map(v=>bar(v.pair,v.abs_change,.30,pct(v.abs_change))).join("")+'<p class="spot">Exchanging all left and right channels changed AUROC from '+f(R.cases[k].models[R.cases[k].primary].auc.mean)+' to '+val(a.fully_swapped)+'.</p>'
}
function audit(){
 const all=Object.entries(L.tasks).flatMap(([k,v])=>Object.entries(v.specs).map(([a,b])=>[k,a,b,a===v.chosen]))
 const maxError=Math.max(...Object.values(G).map(a=>a.torch_onnx))
 $("quality").innerHTML=table(["Assessment","Source trials*","Eligible","People scored"],Object.keys(R.cases).map(k=>{
  const t=k.replace("us_",""), x=(k.startsWith("us_")?R.us_support:R.support)[t], c=R.cases[k]
  return [(k.startsWith("us_")?"PhysioNet":"Cho")+" · "+t,num(x.total),num(x.included),c.models[c.primary].people]
 }))+'<p class="muted">*PhysioNet totals count the 629 accepted recordings. A further 18 recordings failed the clock check, five had inconsistent event boundaries and two had unexpected trial counts. Each participant contributes equally to AUROC and average precision after averaging eligible runs. Brier, calibration and decision rates pool trials. Intervals resample people 5,000 times.</p>'
 $("curves").innerHTML='<h3>Training loss by epoch</h3>'+line("CNN binary cross-entropy",[L.tasks.overt.specs.cnn.training_loss,L.tasks.imagery.specs.cnn.training_loss],1,12,"CNN training epoch")+'<div class="legend"><b><i></i> Overt</b><em><i class="gold"></i> Imagery</em></div>'
 $("paths").innerHTML='<h3>ONNX verification</h3><p>All '+Object.keys(G).length+' projections passed. The largest absolute difference between PyTorch and ONNX Runtime was '+maxError.toExponential(3)+'. The three threshold checks gave '+Object.values(G).reduce((a,v)=>a+v.decision_differences,0)+' discrepancies.</p><p class="muted">Graphs expect verified inputs. The quality screen, event alignment, electrode checks and clinical abstention are outside the graphs.</p>'
 $("selection").innerHTML=table(["Training subset","People","Eligible overt","Eligible imagery"],Object.entries(L.support).map(([t,a])=>[t,a.people,num(a.overt.included),num(a.imagery.included)]))+table(["Training task","Candidate or control","Parameters","Choice AUROC","Calibration slope","Chosen"],all.map(([t,k,v,c])=>[t,k,num(v.parameters),f(v.selection),f(v.mapping[0]),c?"Yes":"—"]))
 $("graphs").innerHTML=table(["Graph","Rows checked","Largest difference","Threshold changes"],Object.entries(G).map(([k,v])=>[k,num(v.input_rows),v.torch_onnx.toExponential(2),v.decision_differences]))
}
$("limit").onchange=matching
$("site").onchange=change
$("choice").onchange=$("cut").onchange=display
$("view").onchange=$("lead").onchange=signals
matching();fixed();change();signals();audit()
</script></body></html>'''


def run(root):
    names=("results","match","model/lock","graphs/spec")
    data={k:json.loads((root/(k+".json")).read_text()) for k in names}
    check(data)
    require(all(not v["clinical_use"] and v["clinical_output"]=="abstain" for v in data.values()),"unsafe scope")
    require(data["results"]["lock"]==data["graphs/spec"]["lock"]==hashed(root/"model/lock.json"),"model digest")
    payload=json.dumps(data,ensure_ascii=True,allow_nan=False,separators=(",",":")).replace("<",r"\u003c")
    out=root/"MindGuard-EEG-Review-11.html"
    out.write_text(PAGE.replace("__STUDY__",payload))
    print(out.stat().st_size,hashed(out))


if __name__=="__main__":
    os.umask(0o077)
    run(private(sys.argv[1]))
