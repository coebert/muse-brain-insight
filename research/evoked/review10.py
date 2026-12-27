"""Static, aggregate-only study viewer. Never reads patient files."""
import os,sys,json
from read10 import private,hashed,require
from package07 import check

PAGE=r'''<!doctype html>
<html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>MindGuard · Auditory responses | Study 10</title>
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
</style></head><body>
<header><div class="wrap"><div class="brand"><b>MindGuard &nbsp; / &nbsp; EEG research</b><span class="tag">Study 10 · Research only</span></div>
<h1>What does the EEG tell us after a tone?</h1>
<p>The model predicted a keypress on every eligible target at its default threshold. A separate result for selective attention was strongly affected by the sequence of sounds and images.</p>
<nav><a href="#responses">Responses</a><a href="#attention">Hear or Look</a><a href="#signals">EEG traces</a><a href="#warnings">Warnings</a><a href="#audit">Verification</a></nav></div></header>
<main>
<div class="warn"><b>Clinical output withheld in every case.</b> A recorded keypress is evidence of a response at that moment. An absent keypress cannot establish loss of consciousness. No eligible awake-paralysis data were available for this experiment.</div>
<section id="responses"><small>01 &nbsp; / &nbsp; Auditory targets</small><h2>Could the model predict a recorded press?</h2>
<p>In San Diego, people pressed a button after the higher tone when asked to attend to sounds. The transfer study in Rishikesh used a different pitch contrast with eyes closed. The reference is a single qualifying press between 260 and 800 ms versus no press during 800 ms. Early, ambiguous and interrupted examples were excluded.</p>
<div class="controls"><label>Assessment<select id="site"><option value="press">San Diego · through 160 ms</option><option value="late">San Diego · through 300 ms</option><option value="india">Rishikesh · transfer</option></select></label><label>Threshold<select id="rule"><option value="fixed">Default · 0.50</option><option value="at_cut">Calibration · fifth percentile</option><option value="balanced">Calibration · Youden index</option></select></label></div>
<div id="outcome" aria-live="polite"></div>
<details open><summary>Compare models and controls</summary><div id="choices"></div></details>
<details><summary>Age, context and signal checks</summary><div id="groups"></div></details>
<details><summary>Calibration and sample counts</summary><div id="cal"></div></details>
</section>
<section id="attention"><small>02 &nbsp; / &nbsp; A separate question</small><h2>Could the model tell “Hear” from “Look”?</h2>
<p>These ordinary 500 Hz tones required no button press. Each qualifying cue period contained a separate verified response. The label here is the requested focus of attention. Neither class means the participant was unresponsive.</p>
<div id="story"></div>
<div class="controls"><label>Cue periods per average<select id="size"><option>1</option><option>4</option><option>8</option><option>16</option></select></label></div><div id="grouped" aria-live="polite"></div>
<details><summary>How the matching changed the comparison</summary><div id="pairs"></div></details>
<details><summary>Attention controls and model comparisons</summary><div id="ctls"></div></details>
</section>
<section id="signals"><small>03 &nbsp; / &nbsp; Time-locked EEG</small><h2>Inspect the response to the sound</h2>
<div class="controls"><label>San Diego task<select id="view"><option value="press">Press · through 160 ms</option><option value="late">Slower responses · 300 ms</option><option value="focus">Instruction · 160 ms</option></select></label><label>Electrode<select id="lead"></select></label></div>
<div id="curves"></div>
<details><summary>Effect of removing an EEG channel</summary><div id="influence"></div></details>
<details><summary>Training losses and model selection</summary><div id="training"></div></details>
</section>
<section id="warnings"><small>04 &nbsp; / &nbsp; Research warnings</small><h2>Would withholding unusual EEG solve the problem?</h2>
<p>We compared each observation’s band pattern with the training group and flagged distances above the calibration group’s 95th percentile. We also checked for scores between 0.40 and 0.60. This is an experimental warning, with no clinical safety guarantee.</p><div id="novel"></div>
</section>
<section id="audit"><small>05 &nbsp; / &nbsp; Provenance and reproducibility</small><h2>What went into this analysis?</h2><div id="roster"></div>
<details><summary>Verify exported graphs</summary><div id="graphs"></div></details>
<details><summary>Source credits and limitations</summary>
<p>San Diego. Westerfield, Makeig, Truong, Robbins and Delorme. Auditory-Visual Shift Study. CC0. NEMAR on002893 v1.0.0, OpenNeuro ds002893 v2.0.0. Ceponiene et al., Brain Research 1215, 53–68 (2008), DOI 10.1016/j.brainres.2008.02.010.</p>
<p>Rishikesh. Delorme, A. (2020). EEG data from an auditory oddball task. CC0. OpenNeuro DOI 10.18112/openneuro.ds003061.v1.0.0. NEMAR on003061 v1.0.0 and v2.0.0 checked. No endorsement by investigators is implied.</p>
<p>Clinical comparisons, awareness, anaesthetic depth, pharmacological exposure and performance during neuromuscular blockade were not evaluated. The companion model card documents exclusions, protocols and post hoc checks.</p></details>
</section><footer>MindGuard · 27 December 2026 · Aggregate results · No external connections or patient input</footer></main>
<script>
const D=__STUDY__, $=s=>document.getElementById(s), n=x=>x.toLocaleString('en-GB'), pc=x=>x==null?'—':(100*x).toFixed(1)+'%', f=x=>x==null?'—':x.toFixed(3), pp=x=>(x>=0?'+':'')+(x*100).toFixed(1), ci=(v,fmt=f)=>v?v.map(fmt).join(' to '):'Unavailable'
const table=(head,rows)=>'<div class="scroll"><table><thead><tr>'+head.map(x=>'<th scope="col">'+x+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr'+(r[0]==='1D CNN'?' class="em"':'')+'>'+r.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'
const grid=vs=>'<div class="grid">'+vs.map(a=>'<div class="card">'+a[0]+'<strong>'+a[1]+'</strong>'+a[2]+'</div>').join('')+'</div>'
const bar=(g,v)=>'<div class="labelbar"><span>'+g+'</span><div class="rail"><i style="width:'+pc(v)+'"></i></div><b>'+pc(v)+'</b></div>'
const keys={erp:'Time course',prior:'Pre-tone time course',wave:'1D CNN',spectrum:'Pre-tone spectral',sequence:'Prior events only',ocular:'Eye channels',prevalence:'Constant',history:'Two-second CNN',rotated:'Misaligned CNN'}
const groups={lower_band:'Low 35–45 Hz proxy',upper_band:'High 35–45 Hz proxy',older:'Older cohort',younger:'Younger cohort',shifting:'Instruction switches',fixed:'Fixed instructions',clear_history:'No recent key or cue',without_example:'Without format example'}
const tab=v=>table(['Candidate','Within person','Pooled AUROC','Avg. precision','Brier','Cal. error'],Object.entries(v).map(([k,p])=>[keys[k],f(p.within),f(p.auroc),f(p.ap),f(p.brier),f(p.ece)]))
const bins=v=>table(['Model score','Observations','Mean estimate','Response rate'],v.map(x=>[10*x.bin+'–'+(10*x.bin+10)+'%',n(x.n),pc(x.p),pc(x.rate)]))
const matrix=m=>'<div class="cardsm">'+[[m[1][1],'Responses detected'],[m[1][0],'Responses missed'],[m[0][0],'Omissions detected'],[m[0][1],'Omissions missed']].map(([x,l],i)=>'<div class="'+(i%2?'bad':'')+'"><strong>'+n(x)+'</strong>'+l+'</div>').join('')+'</div>'
function path(a,w,h,low,high){return a.map((x,i)=>(i?'L':'M')+(48+i*w/(a.length-1)).toFixed(1)+' '+(18+h*(high-x)/(high-low)).toFixed(1)).join(' ')}
function chart(a,b,from,to,marker,title){
 const lo=Math.min(...a,...b,0),hi=Math.max(...a,...b,.00001),w=642,h=150,x=48+w*(marker-from)/(to-from)
 const red='#a65119',green='#086556'
 return '<svg class="chart" role="img" aria-label="'+title+'" viewBox="0 0 712 207"><g fill="#42606b" font-size="15">'+[0,.5,1].map(j=>'<line x1="48" y1="'+(18+150*j)+'" x2="690" y2="'+(18+150*j)+'" stroke="#c4d8d5"/><text x="43" text-anchor="end" y="'+(23+150*j)+'">'+(hi-j*(hi-lo)).toFixed(2)+'</text>').join('')+
 (x>=48&&x<=690?'<line x1="'+x+'" y1="14" x2="'+x+'" y2="171" stroke="#10363b" stroke-dasharray="5 4"/>':'')+
 '<text x="48" y="192">'+from+'</text><text x="365" y="192" text-anchor="middle">'+title+'</text><text x="690" text-anchor="end" y="192">'+to+'</text></g><path fill="none" stroke="'+green+'" stroke-width="2.5" d="'+path(a,w,h,lo,hi)+'"/><path fill="none" stroke="'+red+'" stroke-width="2.5" d="'+path(b,w,h,lo,hi)+'"/></svg>'
}
const r=D.results,a=r.assessment,s=D['graphs/spec'],m=D['model/lock'].tasks,focus=a.focus,match=D.match,overlap=D.overlap
const label={press:'Target response',focus:'Requested modality',late:'Later window',control:'Fixed instruction'}
const conf=w=>f(w.mean)+' ('+ci(w.ci)+')'
function update(){
 const id=$('site').value,q=$('rule').value,v=id==='india'?r.transfer:a[id],t=v.models.wave
 const threshold=q==='fixed'?0.5:q==='balanced'?v.cuts.balanced:v.cuts.fifth
 const z=q==='fixed'?t:t[q],int=q==='fixed'?'':'lower_',hint=k=>q==='balanced'?'Trial estimate':ci(t.intervals[int+k],pc)
 const summary=id==='india'?'The same frozen 160 ms model was used in India. Three people account for '+n(match.external.top_three)+' of '+match.external.omissions+' no-press trials. The pooled AUROC is '+f(t.auroc)+'. Pooling obscures weak discrimination within participants.':
 id==='late'?'This analysis excludes responses faster than 400 ms and intervening stimuli. On '+n(a.timing.early.n)+' shared targets, AUROC changed by '+f(a.timing.gain.mean)+' ('+ci(a.timing.gain.ci)+'). The analysis uses future response timing.':
 'The within-person difference versus the pre-tone time-course model was '+f(v.gains.prior.mean)+' ('+ci(v.gains.prior.ci)+'). The EEG model did not beat the constant predictor on Brier loss.'
 $('outcome').innerHTML=grid([['Within-person AUROC',f(t.within),'95% interval '+ci(t.within_summary.ci)],['Presses detected',pc(z.sensitivity),hint('sensitivity')],['No-press trials detected',pc(z.specificity),hint('specificity')]])+
 '<div class="two"><div><h3>'+n(t.n)+' trials in '+t.people+' people · cut-off '+f(threshold)+'</h3>'+matrix(z.cm)+'</div><div><h3>What did the model add?</h3><p>'+summary+'</p></div></div>'+
 '<div class="spot">'+(z.cm[0][0]+z.cm[1][0]===0?'Every trial was classified as a press. This gives 100% sensitivity and zero specificity. Select another rule to see the trade-off.':'This rule missed '+n(z.cm[1][0])+' of '+n(t.hits)+' recorded presses and recognised '+n(z.cm[0][0])+' of '+n(t.n-t.hits)+' no-press trials.')+'</div>'+
 '<p class="muted">AUROC measures ranking across cut-offs. We calculated it inside runs and task conditions before averaging across people. Chance is 0.50. The rates count trials. Intervals resample people 5,000 times. Model training and selection uncertainty are additional.</p>'
 $('choices').innerHTML=tab(v.models)+'<p>Average precision summarises precision–recall. Smaller Brier loss and expected calibration error are better. The misalignment control rotates predictions by half a run within condition. The Indian data have no eye-channel or stimulus-history comparator here.</p>'
 $('groups').innerHTML=table(['Subset','People','Trials','Within person','Sensitivity','Specificity'],Object.entries(v.groups).map(([k,x])=>[groups[k],x.people,n(x.n),f(x.within),pc((q==='fixed'?x:x[q]).sensitivity),pc((q==='fixed'?x:x[q]).specificity)]))+
 '<p>The high-frequency comparison uses the bottom and top quarters of 35–45 Hz relative power in C3 minus C4 within each recording and condition. It has no direct EMG reference. A low value cannot establish paralysis.</p>'
 $('cal').innerHTML=bins(v.calibration)+'<p>Signal checks retained '+n(t.n)+' of '+n(v.support.eligible)+' eligible trials. Mean absolute calibration error across weighted bins was '+pc(t.ece)+'. The fifth-percentile and Youden thresholds came from six separate participants.</p>'
}
for(const k of ['site','rule'])$(k).onchange=update
update()
const e=overlap.events, o=overlap.comparisons.focus, fm=match.comparisons.focus
$('story').innerHTML=grid([['EEG alone',f(focus.models.wave.within),'Within-person AUROC'],['Prior events alone',f(focus.models.sequence.within),'No EEG input'],['Strictly matched pairs',n(o.kept),'Estimate withheld']])+
 '<h3>The sequence itself gave a clue</h3><p>While following the “Hear” cue, participants heard many more ordinary tones than when following “Look”. These counts cover the shifting task before filtering.</p>'+
 table(['Requested modality','Ordinary tones','Ordinary images','Rare tones','Rare images'],Object.entries(e).map(([k,v])=>[k,n(v.low_tone),n(v.dark_bar),n(v.high_tone),n(v.light_bar)]))+
 '<div class="warn">Averaging across known instructions can strengthen this bias. The results below cannot establish command following in an individual or identify awareness during paralysis.</div>'
function averages(){
 const k=$('size').value,v=focus.grouped[k],b=focus.irrelevant.grouped[k]
 $('grouped').innerHTML=bar('Shifting',v.summary.mean)+bar('Fixed',b.summary.mean)+
 '<p class="muted">AUROC shown as a percentage. For '+k+' cue period'+(k==='1'?'':'s')+' per average, shifting instructions contributed '+v.groups+' groups from '+v.summary.n+' people. The fixed-instruction control contributed '+b.groups+' groups from '+b.summary.n+' people. Each cue period counts once. The averaging requires the true instructions in advance.</p>'
}
$('size').onchange=averages
averages()
$('pairs').innerHTML='<p>After seeing the results, we matched the same two preceding event types with similar timing. A second check retained pairs whose prior-event scores differed by at most five percentage points. Estimates need at least 40 such pairs and 8 people. The scores below count the fraction of pairs ordered correctly per participant.</p>'+
 table(['Comparison','Initial pairs','EEG','Prior events','Strict pairs','Strict EEG'],Object.entries(match.comparisons).map(([k,v])=>{let t=overlap.comparisons[k];return [label[k],v.pairs,pc(v.scores.eeg['1'].summary.mean),pc(v.scores.history['1'].summary.mean),t.kept,t.adequate?pc(t.eeg.mean):'Withheld']}))+
 '<p>In the initial '+fm.pairs+' attention pairs, EEG concordance was '+pc(fm.scores.eeg['1'].summary.mean)+' ('+ci(fm.scores.eeg['1'].summary.ci,pc)+'). Event history still discriminated the instruction. Just '+o.kept+' pairs survived the second check.</p>'
$('ctls').innerHTML=tab(focus.models)+'<p>When participants were told to ignore the cue words and maintain one instructed modality per block, within-run AUROC was '+f(focus.irrelevant.block_focus.within)+' for the actual task and '+f(focus.irrelevant.cue_word.within)+' for the irrelevant word. The ocular model became constant after calibration.</p>'
$('lead').innerHTML=s.leads.map(l=>'<option>'+l+'</option>').join('')
$('lead').value='Cz'
function trace(){
 const k=$('view').value,v=a[k],x=v.curves,i=$('lead').selectedIndex,pos=k==='focus',late=k==='late',z=m[k].specs
 $('curves').innerHTML='<div class="legend"><b>━ '+(pos?'Hear':'Recorded press')+'</b><em>━ '+(pos?'Look':'No recorded press')+'</em><span class="chip">'+s.leads[i]+' · relative scale</span></div>'+
 chart(x['1'].mean[i],x['0'].mean[i],late?-500:-640,late?296:156,0,'ms relative to tone')+
 '<p class="muted">The dashed line marks the tone. We averaged standardised, filtered signals within each participant and then equally across participants with at least four qualifying trials per class. These curves cannot establish absolute amplitude or individual classification.</p>'
 $('influence').innerHTML=table(['Lead masked','Mean absolute score change','Decisions changed at 0.50','Within-person AUROC'],s.leads.map(k=>{let h=v.influence[k];return [k,f(h.absolute),h.switches,f(h.within)]}))+'<p>Masking a transformed input changes its distribution. This check cannot establish physiological causation.</p>'
 $('training').innerHTML=table(['Model','Selection AUROC','Calibration slope','Parameters'],Object.entries(z).map(([k,x])=>[keys[k],f(x.selection),f(x.mapping[0]),n(x.parameters)]))+
 '<div class="legend"><b>━ Short CNN</b>'+(z.history?'<em>━ Two-second CNN</em>':'')+'</div>'+chart(z.wave.training_loss,z.history?z.history.training_loss:[],1,14,-1,'Epoch · training loss')
}
$('view').onchange=trace
$('lead').onchange=trace
trace()
$('novel').innerHTML=table(['Site','Trials','Distance warnings','Scores near 0.50','Retained','Omissions detected at 0.50'],Object.entries(D.diagnostic.results).map(([k,v])=>[k==='intest'?'Rishikesh':'San Diego',n(v.n),v.warnings,v.uncertain,n(v.primary.retained),v.primary.at_half.cm[0][0]]))+
 '<p>None of the retained no-press trials were recognised. The model can be confidently wrong. Clinical outputs remain withheld even when no research warning is triggered.</p>'
$('roster').innerHTML=table(['Cohort','People','Runs','Targets','Eligible presses or omissions'],Object.entries({usdev:'Development',ustest:'Assessment',intest:'Transfer'}).map(([k,l])=>{const v=r.support[k];return [l,v.people,v.runs,n(v.trials.attended),n(v.trials.linked)]}))+
 '<p>Training, selection, calibration and assessment used 25, 6, 6 and 12 participants respectively. In India we excluded one recording flagged by a release correction and verified all '+D.release.compared+' EEG and metadata files for the remaining runs. The first code had been inspected for format. The result excluding it appears under the transfer subgroups.</p>'
$('graphs').innerHTML=table(['Graph','Comparisons','Maximum difference','Decisions changed'],Object.entries(s.graphs).map(([k,v])=>[k,n(v.input_rows),v.torch_onnx.toExponential(2),v.decision_differences]))+'<p>Comparisons reuse observations across models. Numerical agreement verifies the software only.</p>'
</script></body></html>'''


def run(root):
    names=("results","match","overlap","diagnostic","release","model/lock","graphs/spec")
    data={k:json.loads((root/(k+".json")).read_text()) for k in names}
    check(data)
    require(all(not v["clinical_use"] and v["clinical_output"]=="abstain" for v in data.values()),"unsafe scope")
    require(data["results"]["lock"]==data["graphs/spec"]["lock"]==hashed(root/"model/lock.json"),"model digest")
    payload=json.dumps(data,ensure_ascii=True,allow_nan=False,separators=(",",":")).replace("<",r"\u003c")
    out=root/"MindGuard-EEG-Review-10.html"
    out.write_text(PAGE.replace("__STUDY__",payload))
    print(out.stat().st_size,hashed(out))


if __name__=="__main__":
    os.umask(0o077)
    run(private(sys.argv[1]))
